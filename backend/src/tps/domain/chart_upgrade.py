"""Chart upgrade as the update signal for chart-owned components (D-34). Pure.

A component a chart installs can't be updated apart from its chart, so it compares with
the version the newest stable chart declares (Artifact Hub, read at refresh), not with
its upstream releases. A version pinned by values or entered by hand still compares with
the chart; the note names the pin. Charts Artifact Hub doesn't list get no comparison
(Gray) and, as information only, a link to where the component's releases are published.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from tps.domain import helm, helm_catalog, sources, versions
from tps.schemas.common import EvidenceProvider, VersionProvenance
from tps.schemas.evidence import ChartImagesEvidence
from tps.schemas.inventory import SoftwareProductDraft

Pin = Literal["values", "manual"]


@dataclass(frozen=True)
class ChartComparison:
    update_available: bool | None  # None: no chart comparison (Gray)
    chart_name: str
    chart_version: str | None = None  # the newest stable chart version compared with
    default_version: str | None = None  # what that chart declares for the component
    pin: Pin | None = None
    note: str = ""
    releases_url: str | None = None


def image_tag(image: str) -> str | None:
    """`quay.io/prometheus/prometheus:v3.18.0@sha256:…` → `v3.18.0`; None without a tag."""
    last = image.split("@", 1)[0].rsplit("/", 1)[-1]
    _, sep, tag = last.partition(":")
    return tag if sep and tag else None


def declared_version(
    product_id: str,
    chart: ChartImagesEvidence,
    products: Sequence[SoftwareProductDraft],
    preferred: Sequence[str] = (),
) -> str | None:
    """The tag the chart declares for this product, matched by image name as Discover
    does (D-32). None when no image matches, or matching images disagree."""
    tags: set[str] = set()
    for image in chart.images:
        name = helm_catalog.image_name(image)
        if helm.match_products(name, products, preferred) == [product_id]:
            if tag := image_tag(image):
                tags.add(tag)
    return tags.pop() if len(tags) == 1 else None


def _pin(provenance: str) -> Pin | None:
    if provenance == VersionProvenance.HELM_VALUES:
        return "values"
    if provenance == VersionProvenance.MANUAL:
        return "manual"
    return None


def compare(
    *,
    product_id: str,
    product_name: str,
    recorded: str | None,
    provenance: str,
    chart_product: SoftwareProductDraft | None,
    chart_evidence: ChartImagesEvidence | None,
    products: Sequence[SoftwareProductDraft],
) -> ChartComparison:
    chart_name = chart_product.display_name if chart_product else "the chart"
    component = next((p for p in products if p.product_id == product_id), None)
    link = sources.releases_url(component) if component else None

    if chart_evidence is None:
        ref = sources.configured(chart_product, "release") if chart_product else None
        why = (
            f"refresh evidence to read {chart_name} on Artifact Hub"
            if ref and ref.provider == EvidenceProvider.ARTIFACTHUB
            else f"Artifact Hub doesn't list {chart_name}"
        )
        return ChartComparison(
            None, chart_name, note=f"No chart comparison: {why}.", releases_url=link
        )

    cv = chart_evidence.chart_version
    preferred = chart_product.candidate_product_ids if chart_product else []
    default = declared_version(product_id, chart_evidence, products, preferred)
    if default is None:
        return ChartComparison(
            None,
            chart_name,
            chart_version=cv,
            note=f"No chart comparison: {chart_name} {cv} declares no single image for "
            f"{product_name}.",
            releases_url=link,
        )
    current, target = versions.parse(recorded), versions.parse(default)
    pin = _pin(provenance)
    if current is None or target is None:
        return ChartComparison(
            None,
            chart_name,
            chart_version=cv,
            default_version=default,
            pin=pin,
            note=f"No chart comparison: {recorded or 'no version'} can't be compared with "
            f"{default} from {chart_name} {cv}.",
            releases_url=link,
        )
    newer = target.key > current.key
    pinned = {
        "values": f"; your values pin {recorded}",
        "manual": f"; {recorded} recorded manually",
        None: "",
    }[pin]
    verb = "brings" if newer and pin is None else "defaults to"
    return ChartComparison(
        newer,
        chart_name,
        chart_version=cv,
        default_version=default,
        pin=pin,
        note=f"{chart_name} chart {cv} {verb} {default}{pinned}.",
    )
