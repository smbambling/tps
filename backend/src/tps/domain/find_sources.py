"""Find sources (D-34): suggest evidence sources for a product, ranked. Pure.

The app suggests and the user confirms; nothing here sets a source. Order (D-25, D-34):
software: endoflife.date → Anitya (a project whose homepage is the product's known
repository first) → GitHub/GitLab from known links; Helm charts: Artifact Hub (the
product's chart repository first) → the repository index.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from tps.domain.sources import (
    AnityaProject,
    EndoflifeProduct,
    anitya_page,
    anitya_tracking,
    configured,
    search_endoflife,
)
from tps.schemas.common import EvidenceProvider as P
from tps.schemas.common import PackageType, label
from tps.schemas.evidence import SourceCandidate
from tps.schemas.inventory import SoftwareProductDraft

_GITHUB = re.compile(
    r"^https?://(?:www\.)?github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$"
)
MAX_PER_PROVIDER = 4


@dataclass(frozen=True)
class ArtifactHubPackage:
    key: str  # repository/chart
    name: str
    repo_url: str
    version: str | None = None
    app_version: str | None = None


def queries(product: SoftwareProductDraft) -> list[str]:
    """Names to search with: display name, ID, chart name, known repository name."""
    out: list[str] = []
    ref = configured(product, "release")
    repo = (
        ref.key.rsplit("/", 1)[-1]
        if ref and ref.key and ref.provider in (P.GITHUB, P.GITLAB)
        else None
    )
    for q in (product.display_name, product.product_id, product.chart_name, repo):
        q = (q or "").strip()
        if q and q.casefold() not in {x.casefold() for x in out}:
            out.append(q)
    return out


def _known_repo(product: SoftwareProductDraft) -> tuple[P, str] | None:
    ref = configured(product, "release")
    if ref and ref.key and ref.provider in (P.GITHUB, P.GITLAB):
        return ref.provider, ref.key
    return None


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.casefold())


def _endoflife(
    product: SoftwareProductDraft, products: Sequence[EndoflifeProduct]
) -> list[SourceCandidate]:
    seen: list[EndoflifeProduct] = []
    for q in queries(product):
        for p in search_endoflife(products, q, limit=MAX_PER_PROVIDER):
            # name/alias matches only: equal, or one is a prefix of the other
            keys = [_norm(p.name), *(_norm(a) for a in p.aliases), _norm(p.label)]
            if not any(k == _norm(q) or k.startswith(_norm(q)) for k in keys if k):
                continue
            if p not in seen:
                seen.append(p)
    return [
        SourceCandidate(
            provider=P.ENDOFLIFE.value,
            provider_label=label(P.ENDOFLIFE),
            key=p.name,
            lifecycle_source=f"endoflife:{p.name}",
            release_source=f"endoflife:{p.name}",
            title=p.label,
            read_from="endoflife.date",
            homepage=f"https://endoflife.date/{p.name}",
            note="Support dates and releases from one source.",
        )
        for p in seen[:MAX_PER_PROVIDER]
    ]


def _anitya(
    product: SoftwareProductDraft, projects: Sequence[AnityaProject]
) -> list[SourceCandidate]:
    names = {_norm(q) for q in queries(product)}
    unique: dict[int, AnityaProject] = {}
    for p in projects:
        if _norm(p.name) in names:
            unique.setdefault(p.project_id, p)
    known = _known_repo(product)
    first = anitya_tracking(list(unique.values()), *known) if known else None
    ordered = sorted(unique.values(), key=lambda p: (p is not first, p.project_id))
    out: list[SourceCandidate] = []
    for p in ordered[:MAX_PER_PROVIDER]:
        read_from = p.backend or p.ecosystem
        out.append(
            SourceCandidate(
                provider=P.ANITYA.value,
                provider_label=label(P.ANITYA),
                key=str(p.project_id),
                release_source=f"anitya:{p.project_id}",
                title=f"{p.name} ({read_from})" if read_from else p.name,
                read_from=read_from,
                homepage=p.homepage,
                source_url=anitya_page(p.project_id),
                latest_version=p.version,
                note=(
                    "Its homepage is this product's repository."
                    if p is first
                    else "Same name; check the homepage is this product."
                ),
            )
        )
    return out


def _repositories(
    product: SoftwareProductDraft, projects: Sequence[AnityaProject]
) -> list[SourceCandidate]:
    repos: list[tuple[P, str, str]] = []
    if known := _known_repo(product):
        repos.append((*known, "The product's current source."))
    names = {_norm(q) for q in queries(product)}
    for p in projects:
        m = _GITHUB.match((p.homepage or "").strip())
        if m and _norm(p.name) in names:
            key = f"{m[1]}/{m[2]}"
            if all(key.casefold() != r[1].casefold() for r in repos):
                repos.append(
                    (P.GITHUB, key, "The repository release-monitoring.org names as its homepage.")
                )
    return [
        SourceCandidate(
            provider=prov.value,
            provider_label=label(prov),
            key=key,
            release_source=f"{prov.value}:{key}",
            title=key,
            read_from=label(prov),
            homepage=f"https://{'github.com' if prov == P.GITHUB else 'gitlab.com'}/{key}",
            note=f"{note} Last resort: counts against the GitHub limit."
            if prov == P.GITHUB
            else note,
        )
        for prov, key, note in repos[:MAX_PER_PROVIDER]
    ]


def _url(u: str | None) -> str:
    return (u or "").strip().rstrip("/").casefold()


def _charts(
    product: SoftwareProductDraft, packages: Sequence[ArtifactHubPackage]
) -> list[SourceCandidate]:
    names = {_norm(q) for q in queries(product)}
    want = _url(product.chart_repo_url)
    hits = [p for p in packages if _norm(p.name) in names]
    hits.sort(key=lambda p: not (want and _url(p.repo_url) == want))  # else search order
    out = [
        SourceCandidate(
            provider=P.ARTIFACTHUB.value,
            provider_label=label(P.ARTIFACTHUB),
            key=p.key,
            release_source=f"artifacthub:{p.key}",
            title=p.key,
            read_from=p.repo_url,
            homepage=f"https://artifacthub.io/packages/helm/{p.key}",
            latest_version=p.version,
            note=(
                "Same chart repository as this product."
                if want and _url(p.repo_url) == want
                else "Same chart name; check the repository."
            ),
            fills={"chart_repo_url": p.repo_url, "chart_name": p.name},
        )
        for p in hits[:MAX_PER_PROVIDER]
    ]
    if product.chart_repo_url and product.chart_name:
        out.append(
            SourceCandidate(
                provider=P.HELM.value,
                provider_label=label(P.HELM),
                release_source="helm",
                title=f"{product.chart_name} in {product.chart_repo_url}",
                read_from=product.chart_repo_url,
                note="The chart repository's own index; use it when Artifact Hub doesn't "
                "list the chart.",
            )
        )
    return out


def candidates(
    product: SoftwareProductDraft,
    *,
    endoflife: Sequence[EndoflifeProduct] = (),
    anitya: Sequence[AnityaProject] = (),
    artifacthub: Sequence[ArtifactHubPackage] = (),
) -> list[SourceCandidate]:
    if product.package_type == PackageType.HELM_CHART:
        return _charts(product, artifacthub)
    if product.package_type == PackageType.IMAGE:
        return []  # D-65: an image's contents carry the evidence, never the image itself
    return [
        *_endoflife(product, endoflife),
        *_anitya(product, anitya),
        *_repositories(product, anitya),
    ]


def anitya_for_repository(
    name: str, provider: P, key: str, projects: Sequence[AnityaProject]
) -> AnityaProject | None:
    """D-34 Not in catalog: an Anitya project only on a clear repository match."""
    same = [
        p
        for p in projects
        if _norm(p.name) == _norm(name) or _norm(p.name) == _norm(key.rsplit("/", 1)[-1])
    ]
    return anitya_tracking(same, provider, key)
