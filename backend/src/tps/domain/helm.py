"""Helm rules (SPEC §3, D-27): chart context and staleness, discovery candidates, adoption.

Pure. Nothing here links or creates installations on its own: candidates are shown
for explicit selection, and `adopt` applies only what the user selected.
"""

import re
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from tps.domain import helm_catalog
from tps.domain.ids import unique_id
from tps.schemas.common import EvidenceValidity, PackageType, VersionProvenance
from tps.schemas.helm import (
    AdoptSelection,
    CandidateSource,
    CandidateStatus,
    ChartImage,
    DiscoveredChart,
    HelmCandidate,
)
from tps.schemas.inventory import (
    ChartInstallation,
    ComponentProfile,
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


def apply_staleness(
    draft: ServiceDraft, sources: Mapping[str, ChartSource]
) -> tuple[ServiceDraft, dict[str, list[str]]]:
    """Set each chart-owned installation's validity; returns chart ID → installations that
    became stale in this draft."""
    charts = service_charts(draft)
    newly: dict[str, list[str]] = defaultdict(list)
    profiles: list[ComponentProfile] = []
    for p in draft.component_profiles:
        items: list[SoftwareInstallation] = []
        for inst in p.installations:
            v = effective_validity(inst, charts, sources)
            if v == EvidenceValidity.STALE_CHART_CONTEXT != inst.evidence_validity:
                newly[inst.owner_chart_installation_id or ""].append(inst.installation_id)
            items.append(
                inst
                if v == inst.evidence_validity
                else inst.model_copy(update={"evidence_validity": v})
            )
        profiles.append(p.model_copy(update={"installations": items}))
    return draft.model_copy(update={"component_profiles": profiles}), dict(newly)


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
    chart: DiscoveredChart,
    chart_product: SoftwareProductDraft | None,
    products: Sequence[SoftwareProductDraft],
    owned: Sequence[SoftwareInstallation],
    manifest: Sequence[ChartImage] = (),
) -> list[HelmCandidate]:
    """Everything the chart (and imported documents) names, matched to the catalog.

    Ambiguous discoveries stay Unknown (`version` None): a name matching several
    products, or one product reported with different versions.
    """
    raws: list[_Raw] = []
    _walk(chart, raws)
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
    owned_by_product = {i.product_id: i for i in owned}

    out: list[HelmCandidate] = []
    for r in raws:
        m = matches[r.candidate_id]
        status: CandidateStatus = "matched"
        note = r.note
        version = r.version
        existing = owned_by_product.get(m[0]) if len(m) == 1 else None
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
        if existing is not None and existing.provenance == VersionProvenance.MANUAL:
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
                existing_installation_id=existing.installation_id if existing else None,
                existing_version=existing.recorded_version if existing else None,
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


# --- Adoption ---


class AdoptError(ValueError):
    pass


def adopt(
    draft: ServiceDraft,
    *,
    profile_id: str,
    chart_installation_id: str,
    chart_context: str | None,
    selections: Sequence[AdoptSelection],
    link_installation_ids: Sequence[str] = (),
    product_ids: Iterable[str] = (),
) -> tuple[ServiceDraft, list[str], list[str]]:
    """Apply the selected candidates and links to the chart's software set (D-42).

    Returns (draft, review paths, skipped messages). Selected candidates create or
    update an installation owned by the chart; a manual override is replaced only by an
    explicit Use discovered version (`use_discovered`, D-44 point 5).
    Links set only the owner of one existing independent installation.
    """
    pidx = next(
        (n for n, p in enumerate(draft.component_profiles) if p.profile_id == profile_id), None
    )
    if pidx is None:
        raise AdoptError(f"Software set {profile_id} is not in the draft.")
    if chart_installation_id not in {
        c.chart_installation_id for c in draft.component_profiles[pidx].chart_installations
    }:
        raise AdoptError(f"Chart installation {chart_installation_id} is not in {profile_id}.")
    if selections and not chart_context:
        raise AdoptError("The chart context of the discovery is required.")
    known = set(product_ids)
    profile = draft.component_profiles[pidx]
    items = list(profile.installations)
    prefix = f"component_profiles[{profile.profile_id}].installations"
    review: list[str] = []
    skipped: list[str] = []

    for iid in link_installation_ids:
        n = next((k for k, x in enumerate(items) if x.installation_id == iid), None)
        if n is None:
            raise AdoptError(f"Installation {iid} is not in profile {profile.profile_id}.")
        if items[n].owner_chart_installation_id not in (None, chart_installation_id):
            raise AdoptError(f"Installation {iid} already belongs to another chart.")
        items[n] = items[n].model_copy(
            update={"owner_chart_installation_id": chart_installation_id}
        )
        review.append(f"{prefix}[{iid}].owner_chart_installation_id")

    taken = {x.installation_id for x in items}
    for sel in selections:
        if known and sel.product_id not in known:
            raise AdoptError(f"Unknown catalog product {sel.product_id}.")
        typed = sel.version_override.strip() if sel.version_override else None
        manual = typed is not None and typed != sel.candidate.version
        version = typed if manual else sel.candidate.version
        provenance = VersionProvenance.MANUAL if manual else sel.candidate.provenance
        n = next(
            (
                k
                for k, x in enumerate(items)
                if x.owner_chart_installation_id == chart_installation_id
                and x.product_id == sel.product_id
            ),
            None,
        )
        fields: dict[str, Any] = {
            "recorded_version": version,
            "provenance": provenance,
            "chart_context": None if manual else chart_context,
            "evidence_validity": (
                EvidenceValidity.UNVERIFIED if manual else EvidenceValidity.VALID
            ),
        }
        if n is not None:
            if (
                items[n].provenance == VersionProvenance.MANUAL
                and not manual
                and not sel.use_discovered
            ):
                skipped.append(
                    f"{items[n].installation_id}: manual override {items[n].recorded_version} kept"
                )
                continue
            items[n] = items[n].model_copy(update=fields)
            review.append(f"{prefix}[{items[n].installation_id}].recorded_version")
            continue
        new_id = unique_id(sel.product_id, taken)
        taken.add(new_id)
        items.append(
            SoftwareInstallation(
                installation_id=new_id,
                product_id=sel.product_id,
                owner_chart_installation_id=chart_installation_id,
                **fields,
            )
        )
        review += [f"{prefix}[{new_id}].installation_id", f"{prefix}[{new_id}].recorded_version"]

    profiles = list(draft.component_profiles)
    profiles[pidx] = profile.model_copy(update={"installations": items})
    return draft.model_copy(update={"component_profiles": profiles}), review, skipped


# --- Add component (D-44 point 4) ---


def component_options(
    draft: ServiceDraft,
    *,
    profile_id: str,
    chart_installation_id: str,
    products: Sequence[SoftwareProductDraft],
) -> list[str]:
    """Catalog products Add component offers: software, or (M56) a container image with
    builds, never a Helm chart, that the chart doesn't already own."""
    profile = next((p for p in draft.component_profiles if p.profile_id == profile_id), None)
    owned = {
        i.product_id
        for i in (profile.installations if profile else ())
        if i.owner_chart_installation_id == chart_installation_id
    }
    return [
        p.product_id
        for p in products
        if (
            p.package_type == PackageType.SOFTWARE
            # M56 (D-73): a container image with builds: the chart deploys one of them.
            or (p.package_type == PackageType.IMAGE and p.builds)
        )
        and p.product_id not in owned
    ]


def add_component(
    draft: ServiceDraft,
    *,
    profile_id: str,
    chart_installation_id: str,
    product_id: str,
    version: str | None,
    products: Sequence[SoftwareProductDraft],
) -> tuple[ServiceDraft, list[str]]:
    """A component entered by hand: an installation of a catalog software product, owned
    by the chart, provenance `manual`. Returns (draft, review paths). Raises AdoptError."""
    pidx = next(
        (n for n, p in enumerate(draft.component_profiles) if p.profile_id == profile_id), None
    )
    if pidx is None:
        raise AdoptError(f"Software set {profile_id} is not in the draft.")
    profile = draft.component_profiles[pidx]
    if chart_installation_id not in {c.chart_installation_id for c in profile.chart_installations}:
        raise AdoptError(f"Chart installation {chart_installation_id} is not in {profile_id}.")
    product = next((p for p in products if p.product_id == product_id), None)
    if product is None:
        raise AdoptError(f"Unknown catalog product {product_id}; add it on the Catalog page.")
    if product.package_type == PackageType.HELM_CHART:
        raise AdoptError(f"{product.display_name} is a Helm chart: add it under Helm charts.")
    if product_id not in component_options(
        draft, profile_id=profile_id, chart_installation_id=chart_installation_id, products=products
    ):
        raise AdoptError(f"The chart already has {product.display_name} as a component.")
    typed = (version or "").strip() or None
    if product.package_type == PackageType.IMAGE and typed not in {
        b.tag.strip() for b in product.builds
    }:
        raise AdoptError(
            f"Pick one of {product.display_name}'s builds; add a new one on its Builds in the "
            "Catalog first."
        )
    new_id = unique_id(product_id, {i.installation_id for i in profile.installations})
    items = [
        *profile.installations,
        SoftwareInstallation(
            installation_id=new_id,
            product_id=product_id,
            recorded_version=typed,
            provenance=VersionProvenance.MANUAL,
            evidence_validity=EvidenceValidity.UNVERIFIED,
            owner_chart_installation_id=chart_installation_id,
        ),
    ]
    profiles = list(draft.component_profiles)
    profiles[pidx] = profile.model_copy(update={"installations": items})
    prefix = f"component_profiles[{profile_id}].installations[{new_id}]"
    return (
        draft.model_copy(update={"component_profiles": profiles}),
        [f"{prefix}.installation_id", f"{prefix}.recorded_version"],
    )
