"""Helm rules (SPEC §3, D-27): chart context and staleness, discovery candidates, adoption.

Pure. Nothing here links or creates installations on its own: candidates are shown
for explicit selection, and `adopt` applies only what the user selected.
"""

import re
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from tps.domain import helm_catalog
from tps.schemas.common import EvidenceValidity, PackageType, VersionProvenance
from tps.schemas.helm import (
    AdoptSelection,
    CandidateSource,
    CandidateStatus,
    ChartImage,
    DiscoveredChart,
    HelmCandidate,
    SuggestedChartImage,
    SuggestedImageSource,
    SuggestedImageStatus,
)
from tps.schemas.inventory import (
    BuildRef,
    ChartImageOverride,
    ChartInstallation,
    ChartVersion,
    ChartVersionImage,
    ServiceDraft,
    SoftwareInstallation,
    SoftwareProductDraft,
)

DERIVED = frozenset(
    {
        VersionProvenance.CHART_DEFAULT,
        VersionProvenance.HELM_VALUES,
        VersionProvenance.HELM_MANIFEST,
    }
)


def builds_key(ref: BuildRef) -> tuple[str, str]:
    """A chart image's build by (image, tag): discovery reads tags only, so a copy of a
    repeated tag (D-86) is matched by its tag."""
    return (ref.product_id, ref.tag.strip())


# --- Chart context and staleness ---


@dataclass(frozen=True)
class ChartSource:
    repo_url: str | None
    chart_name: str | None


def chart_sources(products: Iterable[SoftwareProductDraft]) -> dict[str, ChartSource]:
    return {
        p.product_id: ChartSource(p.chart_repo_url, p.chart_name)
        for p in products
        if p.package_type == PackageType.HELM_CHART
    }


def repo_url(chart: ChartInstallation, sources: Mapping[str, ChartSource]) -> str | None:
    src = sources.get(chart.product_id)
    return chart.repo_url_override or (src.repo_url if src else None)


def chart_name(chart: ChartInstallation, sources: Mapping[str, ChartSource]) -> str:
    src = sources.get(chart.product_id)
    return (src.chart_name if src else None) or chart.product_id


def chart_context(chart: ChartInstallation, sources: Mapping[str, ChartSource]) -> str:
    """`repo|chart|version`: changing any of them makes derived versions stale."""
    repo = (repo_url(chart, sources) or "").rstrip("/")
    return f"{repo}|{chart_name(chart, sources)}|{chart.chart_version}"


def effective_validity(
    inst: SoftwareInstallation,
    charts: Mapping[str, ChartInstallation],
    sources: Mapping[str, ChartSource],
) -> EvidenceValidity:
    """Derived versions of a chart's components are valid only for the chart context they
    were discovered from; manual overrides and independent installations are unchanged."""
    chart = charts.get(inst.owner_chart_installation_id or "")
    if chart is None or inst.provenance not in DERIVED:
        return inst.evidence_validity
    if inst.chart_context == chart_context(chart, sources):
        return EvidenceValidity.VALID
    return EvidenceValidity.STALE_CHART_CONTEXT


def service_charts(draft: ServiceDraft) -> dict[str, ChartInstallation]:
    return {
        c.chart_installation_id: c for p in draft.component_profiles for c in p.chart_installations
    }


@dataclass(frozen=True)
class Release:
    """D-74: a Helm release on a hosting platform: its name and namespace (Helm scopes a
    release name to its namespace and keeps its record there)."""

    platform_id: str
    release_name: str
    namespace: str
    service_id: str
    chart_installation_id: str | None = None  # the draft's own; None for another service's


def releases(draft: ServiceDraft) -> list[Release]:
    """Each release the draft's instances run: every chart of the instance's set, on the
    instance's hosting platform. A set shared by two instances on one platform runs each of
    its releases there twice."""
    sets = {p.profile_id: p for p in draft.component_profiles}
    out: list[Release] = []
    for inst in draft.instances:
        p = sets.get(inst.component_profile_id)
        for c in p.chart_installations if p else []:
            out.append(
                Release(
                    inst.hosting_platform_id,
                    c.release_name.strip(),
                    c.namespace.strip(),
                    draft.service_id,
                    c.chart_installation_id,
                )
            )
    return out


def releases_twice(draft: ServiceDraft, others: Sequence[Release]) -> list[tuple[str, list[str]]]:
    """D-74 (`helm_release_twice`): one release name and namespace twice on one hosting
    platform, within the draft (one set, a shared set on two instances there, two sets) or
    beside another service's. (message, the draft's chart IDs) per clash; a release with no
    name is left to the required-field check."""
    mine = releases(draft)
    by_key: dict[tuple[str, str, str], list[Release]] = defaultdict(list)
    for r in [*mine, *others]:
        if r.release_name:
            by_key[(r.platform_id, r.release_name, r.namespace)].append(r)
    out: list[tuple[str, list[str]]] = []
    for (platform_id, name, ns), rs in by_key.items():
        own = [r for r in rs if r.service_id == draft.service_id]
        if len(rs) < 2 or not own:
            continue
        foreign = sorted({r.service_id for r in rs if r.service_id != draft.service_id})
        also = f", and in {', '.join(foreign)}" if foreign else ""
        out.append(
            (
                f'Release "{name}" in namespace {ns or "(none)"} is on {platform_id} '
                f"{len(rs)} times{also}. Helm keeps one release per name in a namespace: "
                "rename one, or move it to another namespace.",
                list(dict.fromkeys(r.chart_installation_id or "" for r in own)),
            )
        )
    return out


def owner_problems(draft: ServiceDraft) -> list[str]:
    """Installations owned by a chart that is not in their own software set (D-42)."""
    return sorted(
        inst.installation_id
        for p in draft.component_profiles
        for inst in p.installations
        if inst.owner_chart_installation_id is not None
        and inst.owner_chart_installation_id
        not in {c.chart_installation_id for c in p.chart_installations}
    )


# --- Candidates ---


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.casefold())


def _image_name(repository: str) -> str:
    return repository.rsplit("/", 1)[-1]


def match_products(
    name: str, products: Sequence[SoftwareProductDraft], preferred: Sequence[str] = ()
) -> list[str]:
    """Catalog software (not chart) products whose ID or name equals `name`, ignoring case
    and punctuation. The chart product's `candidate_product_ids` are tried first."""
    key = _norm(name)
    if not key:
        return []
    software = [p for p in products if p.package_type == PackageType.SOFTWARE]
    hits = [p for p in software if key in {_norm(p.product_id), _norm(p.display_name)}]
    if preferred:
        first = [p.product_id for p in hits if p.product_id in preferred]
        if first:
            return sorted(first)
    return sorted(p.product_id for p in hits)


@dataclass(frozen=True)
class _Raw:
    candidate_id: str
    source: CandidateSource
    path: str
    name: str
    version: str | None
    provenance: VersionProvenance
    note: str | None
    repository: str | None = None


def _image_raw(
    img: ChartImage, source: CandidateSource, chart_path: str, app: str | None, off: str | None
) -> _Raw:
    note = off
    if img.tag is None:
        note = "No image tag" + (f"; charts usually default it to appVersion {app}" if app else "")
        if img.digest:
            note += f"; pinned by digest {img.digest[:19]}…"
        note = "; ".join(x for x in (note, off) if x)
    where = f"{chart_path}:{img.path}" if chart_path else img.path
    return _Raw(
        candidate_id=f"{source}:{where}",
        source=source,
        path=where,
        name=_image_name(img.repository),
        version=img.tag,
        provenance=img.provenance,
        note=note,
        repository=img.repository,
    )


def chart_links(chart: DiscoveredChart) -> list[str]:
    """Chart.yaml source and home links of the chart and every packaged subchart."""
    return [*chart.source_links, *(x for s in chart.subcharts for x in chart_links(s))]


def _walk(chart: DiscoveredChart, out: list[_Raw], disabled: str | None = None) -> None:
    is_root = chart.path == ""
    off = disabled
    if not chart.enabled:
        off = f"Disabled by values ({chart.condition})"
    if not is_root:
        out.append(
            _Raw(
                candidate_id=f"subchart:{chart.path}",
                source="subchart",
                path=chart.path,
                name=chart.name,
                version=chart.app_version,
                provenance=VersionProvenance.CHART_DEFAULT,
                note=off
                if chart.app_version
                else "; ".join(x for x in ("No appVersion in Chart.yaml", off) if x),
            )
        )
    elif chart.app_version:
        out.append(
            _Raw(
                candidate_id="chart:",
                source="chart",
                path="Chart.yaml",
                name=chart.name,
                version=chart.app_version,
                provenance=VersionProvenance.CHART_DEFAULT,
                note=None,
            )
        )
    for img in chart.images:
        out.append(_image_raw(img, "image", chart.path, chart.app_version, off))
    for sub in chart.subcharts:
        _walk(sub, out, off)


def candidates(
    *,
    chart_tree: DiscoveredChart,
    chart_product: SoftwareProductDraft | None,
    products: Sequence[SoftwareProductDraft],
    chart: ChartInstallation | None = None,
    catalog_version: ChartVersion | None = None,
    manifest: Sequence[ChartImage] = (),
) -> list[HelmCandidate]:
    """Everything the chart (and imported documents) names, matched to the catalog.

    Ambiguous discoveries stay Unknown (`version` None): a name matching several
    products, or one product reported with different versions. D-75: a chart deploys
    builds, so only an image matched to a catalog image product can be ticked; a match to a
    software product is listed apart (`not-image`). `catalog_version`: the chart's catalog version
    (its images' default builds); `chart`: the service's own builds (`image_builds`).
    """
    tree = chart_tree
    raws: list[_Raw] = []
    _walk(tree, raws)
    raws += [_image_raw(img, "manifest", "", None, None) for img in manifest]

    preferred = list(chart_product.candidate_product_ids) if chart_product else []
    # M56 (D-73): an image a catalog image product names is proposed as one of its builds.
    image_products = {p.product_id: p for p in products if p.package_type == PackageType.IMAGE}
    matches = {
        r.candidate_id: match_images(r.repository, image_products.values())
        or match_products(r.name, products, preferred)
        for r in raws
    }
    versions: dict[str, set[str]] = defaultdict(set)
    for r in raws:
        m = matches[r.candidate_id]
        if len(m) == 1 and r.version:
            versions[m[0]].add(r.version)
    defaults = (
        {i.name: builds_key(i.build) for i in catalog_version.images} if catalog_version else {}
    )
    overrides = dict(chart.image_builds) if chart else {}

    out: list[HelmCandidate] = []
    for r in raws:
        m = matches[r.candidate_id]
        status: CandidateStatus = "matched"
        note = r.note
        version = r.version
        own = overrides.get(r.name)
        default = defaults.get(r.name)
        existing = own.tag if own else default[1] if default else None
        if not m:
            status = "unmatched"
        elif len(m) > 1:
            status, version = "ambiguous", None
            note = "; ".join(x for x in (f"Matches {len(m)} catalog products", note) if x)
        elif len(versions[m[0]]) > 1:
            status, version = "ambiguous", None
            others = ", ".join(sorted(versions[m[0]]))
            note = "; ".join(x for x in (f"Different versions discovered ({others})", note) if x)
        image = image_products.get(m[0]) if len(m) == 1 else None
        in_catalog = (
            any(b.tag.strip() == (version or "").strip() for b in image.builds)
            if image is not None
            else None
        )
        if image is not None and not in_catalog and status == "matched":
            status = "build-not-in-catalog"
            note = "; ".join(
                x
                for x in (
                    f"{version or 'No tag'} is not a build of {image.display_name} in the "
                    "catalog; add it on the image's Builds first",
                    note,
                )
                if x
            )
        if image is None and status == "matched":
            status = "not-image"
            note = "; ".join(
                x
                for x in (
                    "Matches software, not a container image: a chart deploys builds, so add "
                    "its image in the Catalog",
                    note,
                )
                if x
            )
        if own is not None and own.provenance == VersionProvenance.MANUAL:
            status = "manual-override"
            note = "; ".join(x for x in ("Manual override is kept", note) if x)
        out.append(
            HelmCandidate(
                candidate_id=r.candidate_id,
                source=r.source,
                path=r.path,
                name=r.name,
                discovered_version=r.version,
                version=version,
                provenance=r.provenance,
                product_ids=m,
                status=status,
                note=note,
                existing_version=existing,
                repository=r.repository,
                build_in_catalog=in_catalog,
            )
        )
    return out


def match_images(
    repository: str | None, image_products: Iterable[SoftwareProductDraft]
) -> list[str]:
    """Catalog image products whose repository is this image's (registry and `library/`
    normalized, D-73)."""
    if not repository:
        return []
    want = helm_catalog.repository_key(repository)
    return sorted(
        p.product_id
        for p in image_products
        if p.image_repository and helm_catalog.repository_key(p.image_repository) == want
    )


# --- A catalog chart version's images (D-76, M62) ---


def _split_image(reference: str) -> tuple[str, str | None]:
    """`quay.io/prometheus/prometheus:v3.1` → (`quay.io/prometheus/prometheus`, `v3.1`)."""
    path = reference.strip().split("@", 1)[0]
    head, sep, tail = path.rpartition("/")
    name, colon, tag = tail.partition(":")
    return f"{head}{sep}{name}", (tag or None) if colon else None


def version_images(
    *,
    chart_tree: DiscoveredChart | None,
    declared: Sequence[str],
    products: Sequence[SoftwareProductDraft],
    current: ChartVersion | None,
) -> list[SuggestedChartImage]:
    """What a chart version deploys, for its catalog record (D-76): the images the chart
    archive's values name (`chart_tree`, chart defaults), then the ones Artifact Hub
    declares (`declared`) that the archive did not name. Each is matched to a catalog image
    by repository and to one of its builds by tag. Only a match to an existing build is
    `ready` (ticked unless its subchart is disabled, or already `recorded` with that build);
    an image with no such build is listed for New build…, one with no catalog image for
    adding it. Nothing is recorded here."""
    images = [p for p in products if p.package_type == PackageType.IMAGE]
    by_id = {p.product_id: p for p in images}
    recorded = {i.name: builds_key(i.build) for i in current.images} if current else {}
    raws: list[_Raw] = []
    if chart_tree is not None:
        _walk(chart_tree, raws)
    rows: list[
        tuple[SuggestedImageSource, _Raw | None, str, str | None]
    ] = []  # (source, raw, repo, tag)
    seen: set[tuple[str, str | None]] = set()
    for r in raws:
        if r.source != "image" or not r.repository:
            continue
        k = (helm_catalog.repository_key(r.repository), r.version)
        if k in seen:
            continue
        seen.add(k)
        rows.append(("chart", r, r.repository, r.version))
    named = {k[0] for k in seen}
    for ref in declared:
        repo, tag = _split_image(ref)
        k = (helm_catalog.repository_key(repo), tag)
        if not repo or k[0] in named or k in seen:
            continue
        seen.add(k)
        rows.append(("artifacthub", None, repo, tag))

    out: list[SuggestedChartImage] = []
    for source, raw, repo, tag in rows:
        m = match_images(repo, images)
        name = raw.name if raw else helm_catalog.image_name(repo)
        status: SuggestedImageStatus = "ready"
        note = raw.note if raw else "Declared on Artifact Hub; not named in the chart's values"
        pid = m[0] if len(m) == 1 else None
        if not m:
            status = "no-image"
        elif len(m) > 1:
            status = "ambiguous"
            note = "; ".join(x for x in (f"Matches {len(m)} catalog images", note) if x)
        elif not tag:
            status = "no-tag"
        elif tag not in {b.tag.strip() for b in by_id[m[0]].builds}:
            status = "build-not-in-catalog"
        elif recorded.get(name) == (m[0], tag):
            status = "recorded"
        disabled = bool(raw and raw.note and "Disabled by values" in raw.note)
        out.append(
            SuggestedChartImage(
                suggestion_id=f"{source}:{raw.path if raw else repo}",
                name=name,
                source=source,
                path=raw.path if raw else None,
                repository=repo,
                tag=tag,
                subchart=_subchart(raw.path) if raw else None,
                provenance=VersionProvenance.CHART_DEFAULT,
                product_id=pid,
                status=status,
                selected=status == "ready" and not disabled,
                note=note,
            )
        )
    return out


# --- Adoption (D-76) ---


class AdoptError(ValueError):
    pass


def _subchart(path: str) -> str | None:
    """`charts/grafana:image` → `grafana`; None for the root chart or a manifest."""
    where = path.split(":", 1)[0]
    parts = where.split("/")
    names = [parts[n + 1] for n, x in enumerate(parts[:-1]) if x == "charts"]
    return names[-1] if names else None


@dataclass(frozen=True)
class Adopted:
    """The service draft (its chart's own builds) and, when the catalog's version gains or
    changes images, the chart product to save through its own preview → save."""

    draft: ServiceDraft
    product: SoftwareProductDraft | None
    review: list[str]
    product_review: list[str]
    skipped: list[str]


def adopt(
    draft: ServiceDraft,
    *,
    profile_id: str,
    chart_installation_id: str,
    chart_product: SoftwareProductDraft,
    selections: Sequence[AdoptSelection],
    products: Sequence[SoftwareProductDraft],
) -> Adopted:
    """Apply the selected candidates (D-76): a chart default becomes an image of the chart's
    catalog version (added, or its build changed); a tag from imported values or a manifest,
    or one typed, becomes the service's own build of that image (an override), unless it is
    the version's default. A manual override is replaced only by an explicit Use discovered
    version (D-44 point 5). Only catalog image builds are accepted (D-75)."""
    pidx = next(
        (n for n, p in enumerate(draft.component_profiles) if p.profile_id == profile_id), None
    )
    if pidx is None:
        raise AdoptError(f"Software set {profile_id} is not in the draft.")
    profile = draft.component_profiles[pidx]
    cidx = next(
        (
            n
            for n, c in enumerate(profile.chart_installations)
            if c.chart_installation_id == chart_installation_id
        ),
        None,
    )
    if cidx is None:
        raise AdoptError(f"Chart installation {chart_installation_id} is not in {profile_id}.")
    chart = profile.chart_installations[cidx]
    version = chart.chart_version.strip()
    if not version:
        raise AdoptError("The chart needs a version first.")
    by_id = {p.product_id: p for p in products}
    versions = list(chart_product.chart_versions)
    vidx = next((n for n, v in enumerate(versions) if v.version.strip() == version), None)
    cv = versions[vidx] if vidx is not None else ChartVersion(version=version)
    images = list(cv.images)
    overrides = dict(chart.image_builds)
    vpath = f"chart_versions[{version}].images"
    cpath = (
        f"component_profiles[{profile_id}].chart_installations[{chart_installation_id}]"
        ".image_builds"
    )
    review: list[str] = []
    product_review: list[str] = []
    skipped: list[str] = []
    later: list[tuple[str, str, VersionProvenance, bool]] = []  # overrides, once images are in

    for sel in selections:
        image = by_id.get(sel.product_id)
        if image is None:
            raise AdoptError(f"Unknown catalog product {sel.product_id}.")
        if image.package_type != PackageType.IMAGE:
            raise AdoptError(
                f"{image.display_name} is not a container image: a chart deploys builds. Add "
                "its image in the Catalog, with the build the chart runs."
            )
        typed = sel.version_override.strip() if sel.version_override else None
        manual = typed is not None and typed != sel.candidate.version
        tag = typed if manual else (sel.candidate.version or "").strip()
        if not tag or tag not in {b.tag.strip() for b in image.builds}:
            raise AdoptError(
                f"{tag or 'No tag'} is not a build of {image.display_name}; add it on its "
                "Builds in the Catalog first."
            )
        name = sel.candidate.name
        provenance = VersionProvenance.MANUAL if manual else sel.candidate.provenance
        if provenance == VersionProvenance.CHART_DEFAULT and not sel.candidate.source == "manifest":
            n = next((k for k, i in enumerate(images) if i.name == name), None)
            ref = BuildRef(product_id=image.product_id, tag=tag)
            if n is None:
                images.append(
                    ChartVersionImage(name=name, build=ref, subchart=_subchart(sel.candidate.path))
                )
                product_review.append(f"{vpath}[{name}]")
            elif builds_key(images[n].build) != builds_key(ref):
                images[n] = images[n].model_copy(update={"build": ref})
                product_review.append(f"{vpath}[{name}].build")
            # The default now matches the chart: an override equal to it is dropped below.
            later.append((name, tag, provenance, sel.use_discovered))
            continue
        later.append((name, tag, provenance, sel.use_discovered))

    defaults = {i.name: builds_key(i.build) for i in images}
    for name, tag, provenance, use_discovered in later:
        default = defaults.get(name)
        if default is None:
            skipped.append(
                f"{name}: {tag} comes from your values, but {chart_product.display_name} "
                f"{version} records no image by that name. Discover without values first, so "
                "its default is recorded."
            )
            continue
        was = overrides.get(name)
        if (
            was is not None
            and was.provenance == VersionProvenance.MANUAL
            and provenance != VersionProvenance.MANUAL
            and not use_discovered
        ):
            skipped.append(f"{name}: manual override {was.tag} kept")
            continue
        if default[1] == tag:
            if was is not None and provenance != VersionProvenance.CHART_DEFAULT:
                del overrides[name]
                review.append(f"{cpath}.{name}")
            elif was is not None and use_discovered:
                del overrides[name]
                review.append(f"{cpath}.{name}")
            continue
        if provenance == VersionProvenance.CHART_DEFAULT:
            continue
        new = ChartImageOverride(tag=tag, provenance=provenance)
        if was != new:
            overrides[name] = new
            review.append(f"{cpath}.{name}")

    product: SoftwareProductDraft | None = None
    if product_review:
        cv = cv.model_copy(update={"images": images})
        if vidx is None:
            versions.append(cv)
        else:
            versions[vidx] = cv
        product = chart_product.model_copy(update={"chart_versions": versions})
    charts = list(profile.chart_installations)
    charts[cidx] = chart.model_copy(update={"image_builds": overrides})
    profiles = list(draft.component_profiles)
    profiles[pidx] = profile.model_copy(update={"chart_installations": charts})
    return Adopted(
        draft.model_copy(update={"component_profiles": profiles}),
        product,
        review,
        product_review,
        skipped,
    )
