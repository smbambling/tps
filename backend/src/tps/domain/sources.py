"""Catalog evidence-source references: `provider[:key]` (D-25). Pure parsing and validation."""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from tps.domain.ids import slugify
from tps.schemas.common import EvidenceProvider as P
from tps.schemas.common import PackageType, label
from tps.schemas.evidence import ProviderOption
from tps.schemas.inventory import SoftwareProductDraft

SourceKind = Literal["lifecycle", "release"]

_SLUG = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
_GITHUB = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_GITLAB = re.compile(r"^[A-Za-z0-9_.-]+(/[A-Za-z0-9_.-]+)+$")


@dataclass(frozen=True)
class ProviderSpec:
    provider: P
    kinds: tuple[SourceKind, ...]
    key_pattern: re.Pattern[str] | None  # None: the reference takes no key
    key_hint: str


SPECS: dict[P, ProviderSpec] = {
    P.ENDOFLIFE: ProviderSpec(P.ENDOFLIFE, ("lifecycle", "release"), _SLUG, "product, e.g. rhel"),
    P.RGS: ProviderSpec(P.RGS, ("lifecycle",), _SLUG, "table, e.g. rke2-k3s"),
    P.MANUAL: ProviderSpec(P.MANUAL, ("lifecycle",), None, ""),
    P.K3S_CHANNELS: ProviderSpec(P.K3S_CHANNELS, ("release",), None, ""),
    P.RKE2_CHANNELS: ProviderSpec(P.RKE2_CHANNELS, ("release",), None, ""),
    P.GITHUB: ProviderSpec(P.GITHUB, ("release",), _GITHUB, "owner/repo"),
    P.GITLAB: ProviderSpec(P.GITLAB, ("release",), _GITLAB, "group/project"),
    P.HELM: ProviderSpec(P.HELM, ("release",), None, ""),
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
    lines = [e.version_line.strip() for e in product.manual_lifecycle]
    if len(set(lines)) != len(lines):
        blocking.append("Manual lifecycle entries repeat a version line.")
    lc = refs.get("lifecycle")
    if lc and lc.provider == P.MANUAL and not product.manual_lifecycle:
        advisory.append("Lifecycle source is Manual but no manual entries are recorded.")
    rel = refs.get("release")
    if rel and rel.provider == P.HELM:
        if product.package_type != PackageType.HELM_CHART:
            blocking.append("Helm repository index needs package type Helm chart.")
        elif not (product.chart_repo_url and product.chart_name):
            blocking.append("Helm repository index needs the chart repository URL and name.")
        elif not product.chart_repo_url.startswith(("https://", "http://")):
            advisory.append("Only HTTP(S) chart repositories can be refreshed (not OCI).")
    if product.extended_support_purchased and not (lc and lc.provider == P.ENDOFLIFE):
        advisory.append("Extended support dates come only from endoflife.date.")
    return blocking, advisory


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
