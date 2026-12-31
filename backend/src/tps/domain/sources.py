"""Catalog evidence-source references: `provider[:key]` (D-25). Pure parsing and validation."""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from tps.domain.ids import slugify
from tps.schemas.common import EvidenceProvider as P
from tps.schemas.common import ImageSource, PackageType, label
from tps.schemas.evidence import (
    CheckedLine,
    LifecycleEvidence,
    ProviderOption,
    ReleaseEvidence,
    SourceCheck,
)
from tps.schemas.inventory import SoftwareProductDraft

SourceKind = Literal["lifecycle", "release"]

_SLUG = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
_GITHUB = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_GITLAB = re.compile(r"^[A-Za-z0-9_.-]+(/[A-Za-z0-9_.-]+)+$")
_DIGITS = re.compile(r"^[0-9]+$")

SOFTWARE = frozenset({PackageType.SOFTWARE})
CHART = frozenset({PackageType.HELM_CHART})


@dataclass(frozen=True)
class ProviderSpec:
    provider: P
    kinds: tuple[SourceKind, ...]
    key_pattern: re.Pattern[str] | None  # None: the reference takes no key
    key_hint: str
    description: str = ""  # one plain sentence for the catalog editor
    key_label: str = ""
    package_types: frozenset[PackageType] = SOFTWARE  # D-35: offered only for these
    fills: tuple[str, ...] = ()  # product fields the source provides itself (D-35)


SPECS: dict[P, ProviderSpec] = {
    P.ENDOFLIFE: ProviderSpec(
        P.ENDOFLIFE,
        ("lifecycle", "release"),
        _SLUG,
        "product, e.g. rhel",
        "Community-maintained support dates and releases for 400+ products. Use it when the "
        "product is listed.",
        "endoflife.date product",
    ),
    P.RGS: ProviderSpec(
        P.RGS,
        ("lifecycle",),
        _SLUG,
        "table, e.g. rke2-k3s",
        "Rancher Government's published lifecycle tables (K3s, RKE2, Rancher).",
        "Lifecycle table",
    ),
    P.MANUAL: ProviderSpec(
        P.MANUAL,
        ("lifecycle",),
        None,
        "",
        "You enter the support dates per version line yourself, from the vendor's documents.",
    ),
    P.K3S_CHANNELS: ProviderSpec(
        P.K3S_CHANNELS,
        ("release",),
        None,
        "",
        "K3s release channels and the k3s-io/k3s GitHub releases.",
    ),
    P.RKE2_CHANNELS: ProviderSpec(
        P.RKE2_CHANNELS,
        ("release",),
        None,
        "",
        "RKE2 release channels and the rancher/rke2 GitHub releases.",
    ),
    P.GITHUB: ProviderSpec(
        P.GITHUB,
        ("release",),
        _GITHUB,
        "owner/repo",
        "Releases published on a GitHub repository. Use only when endoflife.date and "
        "release-monitoring.org don't list the product.",
        "GitHub repository (owner/repo)",
    ),
    P.GITLAB: ProviderSpec(
        P.GITLAB,
        ("release",),
        _GITLAB,
        "group/project",
        "Releases published on a GitLab project. Use only when endoflife.date and "
        "release-monitoring.org don't list the product.",
        "GitLab project (group/project)",
    ),
    P.HELM: ProviderSpec(
        P.HELM,
        ("release",),
        None,
        "",
        "Chart versions from the chart repository's index (uses the chart repository URL and "
        "name). Use it when Artifact Hub doesn't list the chart.",
        package_types=CHART,
    ),
    P.ARTIFACTHUB: ProviderSpec(
        P.ARTIFACTHUB,
        ("release",),
        _GITHUB,
        "repository/chart, e.g. prometheus-community/kube-prometheus-stack",
        "Chart versions with dates from Artifact Hub, including charts hosted in OCI "
        "registries. Also flags a chart its publisher has deprecated, and lists the images "
        "each chart version installs.",
        "Artifact Hub package (repository/chart)",
        package_types=CHART,
        fills=("chart_repo_url", "chart_name"),
    ),
    P.ANITYA: ProviderSpec(
        P.ANITYA,
        ("release",),
        _DIGITS,
        "project ID, e.g. 22896",
        "Release tracking for projects on PyPI, npm, crates.io, GitHub and more. Versions "
        "with dates; no support dates.",
        "release-monitoring.org project ID",
    ),
}

# Fixed upstream repositories behind the K3s/RKE2 channel sources (repository fallback).
CHANNEL_REPOS = {P.K3S_CHANNELS: "k3s-io/k3s", P.RKE2_CHANNELS: "rancher/rke2"}
KUBERNETES_FALLBACK_KEY = "kubernetes"  # endoflife.date product used for the fallback


@dataclass(frozen=True)
class SourceRef:
    provider: P
    key: str | None

    def __str__(self) -> str:
        return self.provider.value if self.key is None else f"{self.provider.value}:{self.key}"


class InvalidSource(ValueError):
    pass


def parse(text: str, kind: SourceKind) -> SourceRef:
    raw = text.strip()
    name, sep, key = raw.partition(":")
    try:
        provider = P(name.strip())
    except ValueError:
        raise InvalidSource(f"Unknown evidence provider {name.strip()!r}.") from None
    spec = SPECS.get(provider)
    if spec is None or kind not in spec.kinds:
        raise InvalidSource(f"{label(provider)} cannot be a {kind} source.")
    key = key.strip()
    if spec.key_pattern is None:
        if sep and key:
            raise InvalidSource(f"{label(provider)} takes no key.")
        return SourceRef(provider, None)
    if not spec.key_pattern.match(key):
        raise InvalidSource(f"{label(provider)} needs a key ({spec.key_hint}).")
    return SourceRef(provider, key)


def problems(product: SoftwareProductDraft) -> tuple[list[str], list[str]]:
    """(blocking, advisory) messages for a product's evidence configuration."""
    blocking: list[str] = []
    advisory: list[str] = []
    refs: dict[SourceKind, SourceRef] = {}
    pairs: tuple[tuple[SourceKind, str | None], ...] = (
        ("lifecycle", product.lifecycle_source),
        ("release", product.release_source),
    )
    for kind, text in pairs:
        if not text or not text.strip():
            continue
        try:
            refs[kind] = parse(text, kind)
        except InvalidSource as exc:
            blocking.append(f"{kind.capitalize()} source: {exc}")
    if product.package_type == PackageType.IMAGE and not (product.image_repository or "").strip():
        blocking.append(
            "A container image needs its image name as in docker pull, such as postgres "
            "or bitnami/postgresql."
        )
    lines = [e.version_line.strip() for e in product.manual_lifecycle]
    if len(set(lines)) != len(lines):
        blocking.append("Manual lifecycle entries repeat a version line.")
    if product.newest_line_only:
        url = (product.newest_line_policy_url or "").strip()
        if not url:
            blocking.append("Newest release line only needs a link to the project's policy.")
        elif not url.startswith(("https://", "http://")):
            blocking.append("The support policy link must start with https:// or http://.")
    lc = refs.get("lifecycle")
    if lc and lc.provider == P.MANUAL and not product.manual_lifecycle:
        advisory.append("Lifecycle source is Manual but no manual entries are recorded.")
    rel = refs.get("release")
    if rel and product.package_type not in SPECS[rel.provider].package_types:
        blocking.append(
            f"{label(rel.provider)} needs package type "
            f"{' or '.join(label(t) for t in sorted(SPECS[rel.provider].package_types))}."
        )
    elif rel and rel.provider == P.HELM:
        if not (product.chart_repo_url and product.chart_name):
            blocking.append("Helm repository index needs the chart repository URL and name.")
        elif not product.chart_repo_url.startswith(("https://", "http://")):
            advisory.append(
                "Only HTTP(S) chart repositories can be refreshed; use Artifact Hub for OCI charts."
            )
    return blocking, advisory


# --- D-35: only the fields a choice needs ---

FIELD_LABELS = {
    "lifecycle_source": "Support dates source",
    "extended_support_purchased": "Extended support purchased",
    "old_lines_maintained": "Old release lines stay maintained without regular releases",
    "newest_line_only": "Supported: newest release line only",
    "newest_line_policy_url": "Support policy link",
    "manual_lifecycle": "Support dates per version line",
    "comparison_scope": "Update check",
    "chart_repo_url": "Chart repository URL",
    "chart_name": "Chart name",
    "candidate_product_ids": "Products this chart usually installs",
    "release_source": "Releases source",
    "image_repository": "Image repository",
    "orchestration": "Orchestration",
    "operating_system": "Operating system",
    "nvd_cpe": "Vulnerabilities from (NVD)",
}


def normalize(product: SoftwareProductDraft) -> tuple[SoftwareProductDraft, list[str]]:
    """Drop stored values the package type and sources no longer use (D-35). Returns the
    product and the fields removed, so the preview can list them; never silent."""
    lc = configured(product, "lifecycle")
    rel = configured(product, "release")
    chart = product.package_type == PackageType.HELM_CHART
    image = product.package_type == PackageType.IMAGE
    drop: dict[str, object] = {}
    if image:
        # D-65: a base image has no lifecycle of its own; its contents carry the evidence.
        for name in ("lifecycle_source", "release_source"):
            if getattr(product, name):
                drop[name] = None
        lc = rel = None
    elif product.image_repository:
        drop["image_repository"] = None
    if chart:
        if product.lifecycle_source:
            drop["lifecycle_source"] = None
            lc = None
        # D-76: a custom chart's newest version is the newest the catalog holds.
        if product.image_source == ImageSource.CUSTOM and product.release_source:
            drop["release_source"] = None
            rel = None
    if product.package_type != PackageType.SOFTWARE:
        # D-53, D-67: Orchestration and Operating system describe software only.
        for name in ("orchestration", "operating_system"):
            if getattr(product, name):
                drop[name] = False
        # D-89: image and chart products are not looked up; their contents are.
        if product.nvd_cpe:
            drop["nvd_cpe"] = None
    if not chart and (
        product.chart_repo_url or product.chart_name or product.candidate_product_ids
    ):
        drop |= {"chart_repo_url": None, "chart_name": None, "candidate_product_ids": []}
    if product.extended_support_purchased and not (lc and lc.provider == P.ENDOFLIFE):
        drop["extended_support_purchased"] = False
    if product.old_lines_maintained and rel is None:
        drop["old_lines_maintained"] = False  # D-36: shown only with a release source
    # D-44 point 8: lifecycle evidence entered by hand, only with releases and no lifecycle source.
    if lc is not None or rel is None:
        drop |= {"newest_line_only": False, "newest_line_policy_url": None}
    if product.manual_lifecycle and lc is None:
        drop["manual_lifecycle"] = []
    drop = {k: v for k, v in drop.items() if getattr(product, k) not in (None, [], False)}
    # D-39: the Update check is gone; a non-default value sent anyway is listed as removed.
    if product.comparison_scope is not None:
        if product.comparison_scope != "same-line":
            drop["comparison_scope"] = None
        else:
            product = product.model_copy(update={"comparison_scope": None})
    if not drop:
        return product, []
    return product.model_copy(update=drop), list(drop)


def removed_message(fields: Sequence[str]) -> str:
    names = ", ".join(FIELD_LABELS.get(f, f) for f in fields)
    return f"No longer used by this type or its sources, so removed: {names}."


def anitya_page(project_id: str | int) -> str:
    return f"https://release-monitoring.org/project/{project_id}/"


def releases_url(product: SoftwareProductDraft) -> str | None:
    """Where the product's releases are published, from its own source (D-34): a link for
    checking by hand when its chart gets no chart comparison. Information only."""
    for kind in ("release", "lifecycle"):
        ref = configured(product, kind)
        if ref is None or not ref.key:
            continue
        match ref.provider:
            case P.GITHUB:
                return f"https://github.com/{ref.key}/releases"
            case P.GITLAB:
                return f"https://gitlab.com/{ref.key}/-/releases"
            case P.ANITYA:
                return anitya_page(ref.key)
            case P.ENDOFLIFE:
                return f"https://endoflife.date/{ref.key}"
            case _:
                pass
    return None


def configured(product: SoftwareProductDraft, kind: SourceKind) -> SourceRef | None:
    """The product's valid source of `kind`, or None (invalid ones are blocked at save)."""
    text = product.lifecycle_source if kind == "lifecycle" else product.release_source
    if not text or not text.strip():
        return None
    try:
        return parse(text, kind)
    except InvalidSource:
        return None


def provider_options() -> list[ProviderOption]:
    return [
        ProviderOption(
            provider=spec.provider.value,
            label=label(spec.provider),
            kinds=list(spec.kinds),
            takes_key=spec.key_pattern is not None,
            key_hint=spec.key_hint,
            description=spec.description,
            key_label=spec.key_label,
            package_types=sorted(t.value for t in spec.package_types),
            fills=list(spec.fills),
            also_release=spec.kinds == ("lifecycle", "release"),
        )
        for spec in SPECS.values()
    ]


REPOSITORY_PROVIDERS = frozenset({P.GITHUB, P.GITLAB})


def endoflife_alternative(
    product: SoftwareProductDraft, ref: SourceRef, endoflife_names: Mapping[str, str]
) -> str | None:
    """The endoflife.date product to prefer over a GitHub/GitLab source (user convention,
    D-25), matched by product ID, repository name or display name. None if none matches."""
    if ref.provider not in REPOSITORY_PROVIDERS:
        return None
    candidates = [product.product_id, (ref.key or "").rsplit("/", 1)[-1]]
    try:
        candidates.append(slugify(product.display_name))
    except ValueError:
        pass
    for c in candidates:
        if name := endoflife_names.get(c.strip().casefold()):
            return name
    return None


def endoflife_advisory(product: SoftwareProductDraft, name: str) -> str:
    uses = "" if product.lifecycle_source else " for lifecycle dates and releases"
    return (
        f"endoflife.date lists {name!r}: prefer endoflife:{name}{uses} "
        f"over {product.release_source} for {product.display_name}."
    )


def artifacthub_advisory(product: SoftwareProductDraft, key: str) -> str:
    """D-34: a `helm` source for a chart Artifact Hub lists."""
    return (
        f"Artifact Hub lists this chart: prefer artifacthub:{key} over helm for "
        f"{product.display_name} (dates, deprecation and the chart upgrade signal)."
    )


@dataclass(frozen=True)
class AnityaProject:
    project_id: int
    name: str
    homepage: str | None = None
    backend: str | None = None
    ecosystem: str | None = None
    version: str | None = None
    version_url: str | None = None


def _repo_url(provider: P, key: str) -> str:
    host = "github.com" if provider == P.GITHUB else "gitlab.com"
    return f"https://{host}/{key}".casefold()


def _norm_url(url: str | None) -> str:
    u = (url or "").strip().casefold().removesuffix(".git").rstrip("/")
    return u.replace("http://", "https://").replace("://www.", "://")


def anitya_tracking(
    projects: Sequence[AnityaProject], provider: P, key: str
) -> AnityaProject | None:
    """The Anitya project whose homepage or version URL is this repository, if any."""
    want = _norm_url(_repo_url(provider, key))
    for p in projects:
        if want in {_norm_url(p.homepage), _norm_url(p.version_url)}:
            return p
        if p.version_url and _norm_url(f"https://github.com/{p.version_url}") == want:
            return p
    return None


def anitya_advisory(product: SoftwareProductDraft, project: AnityaProject) -> str:
    return (
        f"release-monitoring.org also tracks this ({project.name}, "
        f"anitya:{project.project_id}), outside the GitHub quota. Information only."
    )


def describe(text: str | None, kind: SourceKind) -> str | None:
    """Display text for a configured source, e.g. "endoflife.date · rhel"."""
    if not text or not text.strip():
        return None
    try:
        ref = parse(text, kind)
    except InvalidSource:
        return f"{text.strip()} (invalid)"
    return label(ref.provider) if ref.key is None else f"{label(ref.provider)} ({ref.key})"


# --- endoflife.date product search (catalog editor) ---


@dataclass(frozen=True)
class EndoflifeProduct:
    name: str
    label: str
    aliases: tuple[str, ...] = ()


def search_endoflife(
    products: Sequence[EndoflifeProduct], query: str, limit: int = 10
) -> list[EndoflifeProduct]:
    """Case-insensitive match on name, alias or label: exact, then prefix, then substring."""
    q = query.strip().casefold()
    if not q:
        return []
    q_slug = slugify(q)

    def rank(p: EndoflifeProduct) -> int | None:
        keys = [p.name.casefold(), *(a.casefold() for a in p.aliases)]
        text = p.label.casefold()
        if q in keys or q_slug in keys:
            return 0
        if any(k.startswith(q) or k.startswith(q_slug) for k in keys) or text.startswith(q):
            return 1
        if any(q in k for k in keys) or q in text:
            return 2
        return None

    scored = [(r, p) for p in products if (r := rank(p)) is not None]
    scored.sort(key=lambda x: (x[0], x[1].name))
    return [p for _, p in scored[:limit]]


# --- "Check source" summary (catalog editor; nothing is stored) ---

CHECK_LINES = 6


def check_summary(
    kind: SourceKind,
    source: str,
    lifecycle_items: Sequence[LifecycleEvidence] = (),
    release_items: Sequence[ReleaseEvidence] = (),
) -> SourceCheck:
    if kind == "lifecycle":
        lines = [
            CheckedLine(
                version_line=e.version_line,
                support_end_date=e.support_end_date,
                extended_end_date=e.extended_end_date,
                phase=e.phase,
            )
            for e in lifecycle_items[:CHECK_LINES]
        ]
        return SourceCheck(
            ok=True, source=source, kind=kind, line_count=len(lifecycle_items), lines=lines
        )
    stable = [r for r in release_items if not r.prerelease]
    stable.sort(key=lambda r: (r.released_on is not None, r.released_on), reverse=True)
    deprecated = any(r.chart_deprecated for r in release_items)
    return SourceCheck(
        ok=True,
        source=source,
        kind=kind,
        release_count=len(release_items),
        newest_releases=[r.version for r in stable[:CHECK_LINES]],
        message="Artifact Hub marks this chart deprecated." if deprecated else None,
    )
