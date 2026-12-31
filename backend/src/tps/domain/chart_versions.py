"""D-76: chart versions in the catalog; services pick a version. Pure.

As an image product holds its builds (D-73), a Helm chart product holds its versions, each
naming the image builds it deploys by default (`ChartVersion.images`: a name in the chart,
a catalog build, the subchart it comes from). A chart on a service (`ChartInstallation`)
names one of those versions and may override any image's build (`image_builds`, the chart's
values overriding `image.tag`).

Expansion: each image of the picked version (or its override) becomes a reference row owned
by the chart, its ID naming the chart installation and the image
(`chart:<chart_installation_id>:<name>:<image>:<tag>`), so instances of one set share it and
count it once, and two services on one chart version each count it once per set.

A chart is External (published; its release source tracks newer versions, D-34) or Custom
(built by the team; its newest version is the newest the catalog holds, ordered as custom
image builds are: by version, then release date).
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from tps.domain import builds
from tps.domain.builds import Key
from tps.domain.currency import ImageCurrency
from tps.schemas.common import (
    CurrencyBand,
    EvidenceValidity,
    ImageSource,
    PackageType,
    VersionProvenance,
)
from tps.schemas.evidence import ImageTag
from tps.schemas.inventory import (
    ChartInstallation,
    ChartVersion,
    ServiceDraft,
    SoftwareInstallation,
    SoftwareProductDraft,
)

REF_PREFIX = "chart:"
CUSTOM_CHART_NOTE = (
    "Custom chart: its newest version is the newest the catalog holds; no registry is asked."
)


@dataclass(frozen=True)
class ChartCatalog:
    """Every Helm chart product's versions (by version string) and its source."""

    versions: Mapping[str, Mapping[str, ChartVersion]] = field(
        default_factory=dict[str, Mapping[str, ChartVersion]]
    )
    sources: Mapping[str, ImageSource] = field(default_factory=dict[str, ImageSource])

    def version(self, product_id: str, version: str) -> ChartVersion | None:
        return self.versions.get(product_id, {}).get(version.strip())

    def is_custom(self, product_id: str) -> bool:
        return self.sources.get(product_id) == ImageSource.CUSTOM


def catalog(products: Iterable[SoftwareProductDraft]) -> ChartCatalog:
    versions: dict[str, Mapping[str, ChartVersion]] = {}
    sources: dict[str, ImageSource] = {}
    for p in products:
        if p.package_type != PackageType.HELM_CHART:
            continue
        sources[p.product_id] = p.image_source
        versions[p.product_id] = {v.version.strip(): v for v in p.chart_versions}
    return ChartCatalog(versions, sources)


def is_custom(product: SoftwareProductDraft) -> bool:
    return product.package_type == PackageType.HELM_CHART and (
        product.image_source == ImageSource.CUSTOM
    )


# --- Which version is newer ---


def _facts(v: ChartVersion) -> builds.BuildFacts:
    return builds.BuildFacts(v.version.strip(), v.release_date)


def newer(a: ChartVersion, b: ChartVersion) -> bool | None:
    """Whether `a` is newer than `b`, as custom builds are ordered (M55): by version, then
    release date. None when they can't be ordered."""
    return builds.newer(_facts(a), _facts(b))


def newest(versions: Iterable[ChartVersion]) -> ChartVersion | None:
    """The newest version the catalog holds; versions that can't be ordered against the
    best so far are passed over."""
    best: ChartVersion | None = None
    for v in versions:
        if best is None or newer(v, best) is True:
            best = v
    return best


# --- Expansion ---


@dataclass(frozen=True)
class ChartImageRun:
    """An image a chart installation runs: its name in the chart, the build it runs (the
    version's default, or the service's own) and where that build came from."""

    name: str
    key: Key
    own: bool
    provenance: VersionProvenance
    subchart: str | None = None


def chart_images(
    chart: ChartInstallation, cv: ChartVersion | None, cat: builds.Catalog
) -> list[ChartImageRun]:
    """Each image of the picked version, in the version's order, with the build it runs (an
    override is a tag, D-86: or `tag@digest` for one copy of a repeated tag)."""
    if cv is None:
        return []
    out: list[ChartImageRun] = []
    for image in cv.images:
        own = chart.image_builds.get(image.name)
        k = (
            cat.at_text(image.build.product_id, own.tag)
            if own and own.tag.strip()
            else cat.resolve(image.build)
        )
        out.append(
            ChartImageRun(
                image.name,
                k,
                own is not None and bool(own.tag.strip()),
                own.provenance if own else VersionProvenance.CHART_DEFAULT,
                image.subchart,
            )
        )
    return out


def ref_id(chart_installation_id: str, name: str, k: Key) -> str:
    tail = f"{k[1]}@{k.digest}" if k.digest else k[1]
    return f"{REF_PREFIX}{chart_installation_id}:{name}:{k[0]}:{tail}"


def is_ref(installation_id: str) -> bool:
    return installation_id.startswith(REF_PREFIX)


def rows(
    chart: ChartInstallation, runs: Sequence[ChartImageRun], chart_context: str
) -> list[SoftwareInstallation]:
    """The chart's images as build rows owned by it, for evaluation only (never stored)."""
    return [
        SoftwareInstallation(
            installation_id=ref_id(chart.chart_installation_id, r.name, r.key),
            product_id=r.key[0],
            recorded_version=r.key[1],
            provenance=r.provenance,
            evidence_validity=EvidenceValidity.VALID,
            owner_chart_installation_id=chart.chart_installation_id,
            chart_context=chart_context,
        )
        for r in runs
    ]


# --- The chart's update ---


@dataclass(frozen=True)
class ChartUpdate:
    """A custom chart's version against the newest version the catalog holds."""

    update_available: bool | None
    target: str | None = None
    note: str = ""


def brings(
    installed: ChartVersion | None, target: ChartVersion, names: Mapping[str, str]
) -> list[str]:
    """`nginx 1.30.9`: each image whose default build the target version changes or adds."""
    before = {i.name: builds.ref_key(i.build) for i in installed.images} if installed else {}
    out: list[str] = []
    for i in target.images:
        k = builds.ref_key(i.build)
        if before.get(i.name) != k:
            out.append(f"{names.get(k[0], k[0])} {builds.label(k)}")
    return out


def brings_note(
    chart_name: str, installed: ChartVersion | None, target: ChartVersion, names: Mapping[str, str]
) -> str:
    what = brings(installed, target, names)
    if not what:
        return f"{chart_name} {target.version} is newer; its images are unchanged."
    return f"{chart_name} {target.version} brings {', '.join(what)}."


def custom_update(
    chart_name: str,
    version: str,
    versions: Mapping[str, ChartVersion],
    names: Mapping[str, str],
) -> ChartUpdate:
    """D-76: a custom chart's newest version is the newest the catalog holds."""
    installed = versions.get(version.strip())
    if installed is None:
        return ChartUpdate(None, note=f"{chart_name} {version} is not a version in the catalog.")
    best = newest(versions.values())
    if best is None or best.version.strip() == installed.version.strip():
        return ChartUpdate(
            False, note=f"{chart_name} {version} is the newest version in the catalog."
        )
    is_newer = newer(best, installed)
    if is_newer is None:
        return ChartUpdate(
            None,
            note=f"No comparison: {chart_name} {version} can't be ordered against "
            f"{best.version} in the catalog.",
        )
    if not is_newer:
        return ChartUpdate(
            False, note=f"{chart_name} {version} is the newest version in the catalog."
        )
    return ChartUpdate(True, best.version, brings_note(chart_name, installed, best, names))


def image_currency(
    *,
    run: ChartImageRun,
    target: ChartVersion,
    chart_name: str,
    names: Mapping[str, str],
    tags_url: str | None = None,
) -> ImageCurrency | None:
    """An image's build against the same-named image of the chart's newest version, read
    from the catalog ("RRDP 1.0.4 brings nginx:1.30.9"). None when that version has no image
    by this name (the caller falls back to Artifact Hub's declaration)."""
    image = next((i for i in target.images if i.name == run.name), None)
    if image is None:
        return None
    default = builds.ref_key(image.build)
    shown = names.get(default[0], default[0])
    provider = f"{chart_name} chart (catalog)"
    pinned = (
        {
            VersionProvenance.HELM_VALUES: f"; your values pin {run.key[1]}",
            VersionProvenance.HELM_MANIFEST: f"; your manifest names {run.key[1]}",
            VersionProvenance.MANUAL: f"; {run.key[1]} entered by hand",
        }.get(run.provenance, "")
        if run.own
        else ""
    )
    if default[0] != run.key[0]:
        return ImageCurrency(
            provider=provider,
            note=f"No chart comparison: {chart_name} {target.version} deploys {shown} for "
            f"{run.name}, another image.",
        )
    is_newer = (
        False
        if default[1] == run.key[1]
        else builds.newer(builds.BuildFacts(default[1]), builds.BuildFacts(run.key[1]))
    )
    if is_newer is None:
        return ImageCurrency(
            provider=provider,
            note=f"No chart comparison: {shown}:{run.key[1]} can't be compared with "
            f"{default[1]} from {chart_name} {target.version}.",
        )
    verb = "brings" if is_newer and not run.own else "defaults to"
    return ImageCurrency(
        band=CurrencyBand.AMBER if is_newer else CurrencyBand.GREEN,
        provider=provider,
        tags_url=tags_url,
        update_to=ImageTag(name=default[1]) if is_newer else None,
        note=f"{chart_name} {target.version} {verb} {shown}:{default[1]}{pinned}.",
    )


# --- A custom chart's images (D-78) ---


@dataclass(frozen=True)
class ImageFix:
    """Where a custom chart's image gets its newer tag (or build): the hover sentence, and
    the chart version of the chart's own update when that update already brings it."""

    note: str | None = None
    comes_with: str | None = None


def _brings_tag(v: ChartVersion, run: ChartImageRun, tag: str) -> bool:
    """The version's same-named image is this image at `tag` or a newer tag."""
    image = next((i for i in v.images if i.name == run.name), None)
    if image is None:
        return False
    k = builds.ref_key(image.build)
    if k[0] != run.key[0]:
        return False
    return k[1] == tag or builds.newer(builds.BuildFacts(k[1]), builds.BuildFacts(tag)) is True


def custom_image_fix(
    *,
    chart_name: str,
    run: ChartImageRun,
    newer_tag: str | None,
    installed: str,
    versions: Mapping[str, ChartVersion],
    chart_update: str | None,
) -> ImageFix:
    """D-78: a custom chart's image compares as a container's build does; this names the
    chart version that would bring its newer tag ("RRDP 1.0.5 brings 1.30.10.", or "No RRDP
    version brings 1.30.10 yet."). When the chart's own update (`chart_update`) brings it
    and the service runs the version's default (an override stays with the service), the
    image's update comes with the chart's and doesn't count on its own."""
    if not newer_tag:
        return ImageFix()
    current = versions.get(installed.strip())
    later = [
        v
        for v in versions.values()
        if (current is None or newer(v, current) is True) and _brings_tag(v, run, newer_tag)
    ]
    if not later:
        return ImageFix(f"No {chart_name} version brings {newer_tag} yet.")
    first = later[0]
    for v in later[1:]:
        if newer(first, v) is True:
            first = v
    note = f"{chart_name} {first.version} brings {newer_tag}."
    target = versions.get(chart_update.strip()) if chart_update else None
    if run.own or target is None or not _brings_tag(target, run, newer_tag):
        return ImageFix(note)
    return ImageFix(
        f"{note} It comes with the chart's update to {target.version}, so it isn't counted "
        "on its own.",
        target.version,
    )


# --- Preview rules ---


@dataclass(frozen=True)
class Problem:
    code: str
    message: str
    affected: tuple[str, ...] = ()
    blocking: bool = True


def service_problems(
    draft: ServiceDraft,
    charts: ChartCatalog,
    cat: builds.Catalog,
    names: Mapping[str, str],
    product_names: Mapping[str, str],
) -> list[Problem]:
    """A chart's version must be one the catalog holds (`chart_version_not_in_catalog`); an
    override must name an image of that version (`chart_image_unknown`) and a build of that
    image (`build_not_in_catalog`); nothing is owned by a chart any more (its images come
    from the version, `chart_owned_installation`). All blocking."""
    out: list[Problem] = []
    for p in draft.component_profiles:
        for c in p.chart_installations:
            if c.product_id not in charts.sources:
                continue  # not a chart product: the reference check reports it
            chart_name = product_names.get(c.product_id, c.product_id)
            cv = charts.version(c.product_id, c.chart_version)
            if cv is None:
                what = (
                    f"{chart_name} {c.chart_version.strip()} is not a version in the catalog"
                    if c.chart_version.strip()
                    else f"{chart_name} ({c.release_name or c.chart_installation_id}) has no "
                    "version"
                )
                out.append(
                    Problem(
                        "chart_version_not_in_catalog",
                        f"{what}. Run Discover components to add its images to the catalog, "
                        "or pick one of its versions.",
                        (c.chart_installation_id,),
                    )
                )
                continue
            known = {i.name: i for i in cv.images}
            for name, own in c.image_builds.items():
                image = known.get(name)
                if image is None:
                    out.append(
                        Problem(
                            "chart_image_unknown",
                            f"{chart_name} {cv.version} deploys no image named {name}. Remove "
                            "its build, or pick the version that has it.",
                            (c.chart_installation_id,),
                        )
                    )
                    continue
                k = cat.at_text(image.build.product_id, own.tag)
                if k not in cat.builds:
                    out.append(
                        Problem(
                            "build_not_in_catalog",
                            f"{builds.shown(k, names)} ({chart_name}, {name}) is not a build in "
                            "the catalog. Add it on the image's Builds in the Catalog first.",
                            (c.chart_installation_id,),
                        )
                    )
        owned = [i for i in p.installations if i.owner_chart_installation_id is not None]
        if owned:
            which = ", ".join(
                dict.fromkeys(product_names.get(i.product_id, i.product_id) for i in owned)
            )
            out.append(
                Problem(
                    "chart_owned_installation",
                    f"{which} is recorded as a component of a chart. A chart's images now "
                    "come from its catalog version: remove the row, or record the image on the "
                    "chart's version.",
                    tuple(i.installation_id for i in owned),
                )
            )
    return out


def override_checks(
    current: ServiceDraft, proposed: ServiceDraft, product_names: Mapping[str, str]
) -> list[Problem]:
    """D-76 (`chart_override_check`, a warning): a chart whose version changes keeps the
    overrides set for the old version; each one prompts a check."""
    old = {
        c.chart_installation_id: c
        for p in current.component_profiles
        for c in p.chart_installations
    }
    out: list[Problem] = []
    for p in proposed.component_profiles:
        for c in p.chart_installations:
            before = old.get(c.chart_installation_id)
            if before is None or before.chart_version.strip() == c.chart_version.strip():
                continue
            kept = [
                name
                for name, own in c.image_builds.items()
                if (was := before.image_builds.get(name)) is not None
                and was.tag.strip() == own.tag.strip()
            ]
            if not kept:
                continue
            chart_name = product_names.get(c.product_id, c.product_id)
            out.append(
                Problem(
                    "chart_override_check",
                    f"{chart_name} {c.chart_version.strip()}: check the build of "
                    f"{', '.join(kept)} (set for {before.chart_version.strip()}).",
                    (c.chart_installation_id,),
                    blocking=False,
                )
            )
    return out


def product_problems(
    current: SoftwareProductDraft | None,
    proposed: SoftwareProductDraft,
    cat: builds.Catalog,
    names: Mapping[str, str],
    product_names: Mapping[str, str],
    version_users: Mapping[tuple[str, str], Sequence[str]],
) -> list[Problem]:
    """A chart product's versions: each version once, each image name once per version,
    each image a catalog build (D-75: no software, no chart); a version removed that a
    service runs blocks; an external chart with no release source warns."""
    out: list[Problem] = []
    pid = proposed.product_id
    if proposed.package_type == PackageType.HELM_CHART:
        tags = [v.version.strip() for v in proposed.chart_versions]
        twice = sorted({t for t in tags if tags.count(t) > 1})
        if twice:
            out.append(
                Problem(
                    "chart_version_twice",
                    f"Each version is recorded once: {', '.join(twice)}.",
                    (pid,),
                )
            )
        for v in proposed.chart_versions:
            label = f"{proposed.display_name} {v.version.strip()}"
            seen = [i.name.strip() for i in v.images]
            dupes = sorted({n for n in seen if seen.count(n) > 1})
            if dupes:
                out.append(
                    Problem(
                        "chart_image_name_twice",
                        f"{label} names {', '.join(dupes)} more than once. Each image has its "
                        "own name in the chart.",
                        (pid,),
                    )
                )
            for i in v.images:
                k = cat.resolve(i.build)
                if cat.source(k[0]) is None:
                    what = product_names.get(k[0])
                    out.append(
                        Problem(
                            "chart_image_not_build",
                            f"{label} deploys {i.name} as "
                            + (f"{what}, which is not a container image" if what else k[0])
                            + ": record the image it runs, as one of a catalog image's builds.",
                            (pid, k[0]),
                        )
                    )
                elif k not in cat.builds:
                    out.append(
                        Problem(
                            "chart_image_not_build",
                            f"{label} deploys {builds.shown(k, names)} ({i.name}), which is not a "
                            "build in the catalog. Add it on the image's Builds first.",
                            (pid, k[0]),
                        )
                    )
        if not is_custom(proposed) and not proposed.release_source:
            out.append(
                Problem(
                    "chart_release_source_missing",
                    f"{proposed.display_name} is an external chart with no release source, so "
                    "its newer versions aren't checked. Add its Artifact Hub source, or mark it "
                    "Custom.",
                    (pid,),
                    blocking=False,
                )
            )
    if current is not None:
        kept = (
            {v.version.strip() for v in proposed.chart_versions}
            if proposed.package_type == PackageType.HELM_CHART
            else set[str]()
        )
        gone: list[str] = []
        who: set[str] = set()
        for v in current.chart_versions:
            users = list(version_users.get((pid, v.version.strip()), ()))
            if v.version.strip() not in kept and users:
                gone.append(
                    f"{current.display_name} {v.version.strip()} is run by {', '.join(users)}"
                )
                who |= set(users)
        if gone:
            out.append(
                Problem(
                    "chart_version_in_use",
                    f"{'; '.join(gone)}. Move those services to another version first.",
                    tuple(sorted(who)),
                )
            )
    return out


def build_named_by(gone: Mapping[Key, Sequence[str]], names: Mapping[str, str]) -> Problem | None:
    """Builds a save removes that a chart version still deploys (blocking): each removed
    build → the chart versions naming it."""
    hits = [(k, list(who)) for k, who in sorted(gone.items()) if who]
    if not hits:
        return None
    return Problem(
        "build_in_chart_version",
        "; ".join(f"{builds.shown(k, names)} is deployed by {', '.join(who)}" for k, who in hits)
        + ". Change those chart versions first.",
        tuple(sorted({k[0] for k, _ in hits})),
    )


def build_users(products: Iterable[SoftwareProductDraft]) -> dict[Key, list[str]]:
    """Each build reference, as written (`builds.ref_key`, D-86: unresolved) → the chart
    versions deploying it by default (`RRDP 1.0.3`)."""
    out: dict[Key, list[str]] = {}
    for p in products:
        if p.package_type != PackageType.HELM_CHART:
            continue
        for v in p.chart_versions:
            for i in v.images:
                out.setdefault(builds.ref_key(i.build), []).append(
                    f"{p.display_name} {v.version.strip()}"
                )
    return out
