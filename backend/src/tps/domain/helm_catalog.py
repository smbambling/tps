"""Catalog suggestions for discovered chart components that match no product (D-32). Pure.

Suggestions are shown for the user to confirm; nothing here creates a product. Each one
names a display name cleaned from the image, a source (endoflife.date preferred, else a
GitHub repository from the chart's links or the image path), whether Artifact Hub
declares the image for that chart version (D-33), a default tick and a name check.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher

from tps.domain import find_sources
from tps.domain.ids import slugify, unique_id
from tps.domain.sources import AnityaProject
from tps.schemas.common import EvidenceProvider, PackageType
from tps.schemas.helm import (
    ArtifactHubChart,
    CatalogSuggestion,
    HelmCandidate,
    SuggestedSource,
)
from tps.schemas.inventory import SoftwareProductDraft

# Images that only support a chart and have nothing worth tracking on their own.
HELPER_NAMES = frozenset(
    {
        "alpine",
        "bitnami-shell",
        "busybox",
        "config-reloader",
        "configmap-reload",
        "curl",
        "jq",
        "k8s-sidecar",
        "kube-webhook-certgen",
        "kubectl",
        "os-shell",
        "prometheus-config-reloader",
        "wait-for",
        "webhook-certgen",
    }
)
_INIT_PATH = re.compile(r"(^|[.:/])init[-_]?containers?([.:/\[]|$)", re.IGNORECASE)
_GITHUB_URL = re.compile(r"^https?://(?:www\.)?github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)")
_IMAGE_REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_GITHUB_REGISTRIES = ("ghcr.io/",)
_GUESS_REGISTRIES = ("docker.io/", "index.docker.io/", "quay.io/")
SIMILARITY = 0.8
MIN_CONTAINED = 4


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.casefold())


def image_name(repository: str) -> str:
    """`quay.io/prometheus/prometheus:v3` → `prometheus`."""
    path = repository.split("@", 1)[0]
    last = path.rsplit("/", 1)[-1]
    return last.split(":", 1)[0]


def _strip_registry(repository: str) -> tuple[str | None, str]:
    """(registry, path) for an image repository; Docker Hub when no registry is named."""
    path = repository.split("@", 1)[0]
    first, sep, rest = path.partition("/")
    if sep and ("." in first or ":" in first or first == "localhost"):
        host, _, _ = first.partition(":")
        repo = rest
        registry = f"{host}/"
    else:
        registry, repo = "docker.io/", path
    tail = repo.rsplit("/", 1)[-1]
    if ":" in tail:
        repo = repo[: len(repo) - len(tail)] + tail.split(":", 1)[0]
    return registry, repo.removeprefix("library/")


def repository_key(reference: str) -> str:
    """`quay.io/prometheus/prometheus:v3.18.0` and `docker.io/library/nginx` alike, without
    tag or digest, lower case, Docker Hub named (`docker.io/nginx`); for matching an image a
    chart names with a catalog image product's repository (D-73)."""
    registry, repo = _strip_registry(reference.strip())
    host = "docker.io/" if registry in (None, "index.docker.io/") else registry
    return f"{host}{repo}".casefold()


def display_name(name: str) -> str:
    """`kube-state-metrics` → `Kube State Metrics`."""
    words = [w for w in re.split(r"[-_.\s]+", name) if w]
    return " ".join(w[:1].upper() + w[1:] for w in words) or name


def is_helper(candidate: HelmCandidate) -> bool:
    return candidate.name.casefold() in HELPER_NAMES or bool(_INIT_PATH.search(candidate.path))


def endoflife_key(name: str, endoflife_names: Mapping[str, str]) -> str | None:
    tries = [name.casefold()]
    try:
        tries.append(slugify(name))
    except ValueError:
        pass
    tries.append(_norm(name))
    return next((endoflife_names[t] for t in tries if t in endoflife_names), None)


def github_repo(
    name: str, repository: str | None, links: Sequence[str]
) -> tuple[str, SuggestedSource] | None:
    """A GitHub `owner/repo` from the chart's links (repo named like the image), else from
    the image path (GHCR, Docker Hub, Quay), which is only a guess to check."""
    key = _norm(name)
    for link in links:
        m = _GITHUB_URL.match(link.strip())
        if m and _norm(m[2].removesuffix(".git")) == key:
            return f"{m[1]}/{m[2].removesuffix('.git')}", "chart-links"
    if repository:
        registry, path = _strip_registry(repository)
        if registry in (*_GITHUB_REGISTRIES, *_GUESS_REGISTRIES) and _IMAGE_REPO.match(path):
            return path, "image-path"
    return None


def declared_names(chart: ArtifactHubChart | None) -> set[str] | None:
    if chart is None:
        return None
    return {_norm(image_name(i)) for i in chart.images}


def similar_products(
    name: str, products: Sequence[SoftwareProductDraft]
) -> list[SoftwareProductDraft]:
    """Existing products whose name looks like `name` without being equal to it."""
    key = _norm(name)
    hits: list[SoftwareProductDraft] = []
    for p in products:
        for other in {_norm(p.product_id), _norm(p.display_name)}:
            if not other or other == key:
                continue
            contained = min(len(key), len(other)) >= MIN_CONTAINED and (
                key in other or other in key
            )
            if contained or SequenceMatcher(None, key, other).ratio() >= SIMILARITY:
                hits.append(p)
                break
    return hits


@dataclass(frozen=True)
class _Source:
    kind: SuggestedSource
    lifecycle: str | None
    release: str | None
    note: str


def _source(
    name: str, repository: str | None, links: Sequence[str], endoflife_names: Mapping[str, str]
) -> _Source:
    if key := endoflife_key(name, endoflife_names):
        return _Source(
            "endoflife",
            f"endoflife:{key}",
            f"endoflife:{key}",
            f"endoflife.date lists {key}: support dates and releases.",
        )
    if guess := github_repo(name, repository, links):
        repo, kind = guess
        note = (
            f"GitHub releases of {repo}, from the chart's source links."
            if kind == "chart-links"
            else f"GitHub releases of {repo}, guessed from the image path. Check it."
        )
        return _Source(kind, None, f"github:{repo}", note)
    return _Source("none", None, None, "No source found. Add one in the catalog later.")


def suggestions(
    *,
    candidates: Sequence[HelmCandidate],
    chart_name: str,
    chart_version: str,
    products: Sequence[SoftwareProductDraft],
    chart_links: Sequence[str] = (),
    artifacthub: ArtifactHubChart | None = None,
    endoflife_names: Mapping[str, str] | None = None,
) -> list[CatalogSuggestion]:
    """One suggestion per distinct unmatched name, in discovery order. The root chart's own
    appVersion is left out: the chart is already in the catalog."""
    names = endoflife_names or {}
    links = [*chart_links, *(artifacthub.source_links if artifacthub else ())]
    declared = declared_names(artifacthub)
    taken = {p.product_id for p in products}
    groups: dict[str, list[HelmCandidate]] = {}
    for c in candidates:
        if c.status != "unmatched" or c.source == "chart" or not _norm(c.name):
            continue
        groups.setdefault(_norm(c.name), []).append(c)

    out: list[CatalogSuggestion] = []
    for key, items in groups.items():
        first = next((c for c in items if c.repository), items[0])
        src = _source(first.name, first.repository, links, names)
        name = display_name(first.name)
        product_id = unique_id(slugify(first.name), taken)
        taken.add(product_id)
        similar = similar_products(first.name, products)
        is_declared = None if declared is None else key in declared

        note: str | None = None
        if all(is_helper(c) for c in items):
            note = "A helper image with nothing to track on its own."
        elif is_declared is None:
            note = "Artifact Hub doesn't list this chart, so nothing starts ticked."
        elif not is_declared:
            note = f"Artifact Hub doesn't declare this image for {chart_name} {chart_version}."
        elif src.kind == "none":
            note = "No source found to track it."
        elif similar:
            note = "Looks like a product already in the catalog."

        out.append(
            CatalogSuggestion(
                suggestion_id=key,
                candidate_ids=[c.candidate_id for c in items],
                found=first.repository or first.name,
                draft=SoftwareProductDraft(
                    product_id=product_id,
                    display_name=name,
                    purpose=f"Found by Discover in the {chart_name} {chart_version} chart.",
                    package_type=PackageType.SOFTWARE,
                    lifecycle_source=src.lifecycle,
                    release_source=src.release,
                ),
                source=src.kind,
                source_note=src.note,
                declared=is_declared,
                selected=note is None,
                selection_note=note,
                similar_product_ids=[p.product_id for p in similar],
                similar_note=(
                    f"{first.name}: did you mean "
                    + " or ".join(p.display_name for p in similar)
                    + "?"
                    if similar
                    else None
                ),
            )
        )
    return out


def repository_names(items: Sequence[CatalogSuggestion]) -> dict[str, str]:
    """Suggestion ID → name to search Anitya with, for suggestions with a GitHub source."""
    out: dict[str, str] = {}
    for s in items:
        src = s.draft.release_source or ""
        if s.source in ("chart-links", "image-path") and src.startswith("github:"):
            out[s.suggestion_id] = src.removeprefix("github:").rsplit("/", 1)[-1]
    return out


def with_anitya(
    items: Sequence[CatalogSuggestion], projects: Mapping[str, Sequence[AnityaProject]]
) -> list[CatalogSuggestion]:
    """Offer an Anitya ID (unticked) where a project's homepage is the suggested GitHub
    repository (D-34). Never replaces the suggested source by itself."""
    out: list[CatalogSuggestion] = []
    for s in items:
        found = projects.get(s.suggestion_id)
        repo = (s.draft.release_source or "").removeprefix("github:")
        match = (
            find_sources.anitya_for_repository(
                s.draft.display_name, EvidenceProvider.GITHUB, repo, found
            )
            if found and repo
            else None
        )
        if match is None:
            out.append(s)
            continue
        out.append(
            s.model_copy(
                update={
                    "anitya_source": f"anitya:{match.project_id}",
                    "anitya_note": f"release-monitoring.org tracks {repo} ({match.name}), "
                    "outside the GitHub quota.",
                }
            )
        )
    return out
