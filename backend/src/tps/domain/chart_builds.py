"""D-73 (M56), D-76: a chart image's tag against Artifact Hub's declaration, pure.

A chart deploys catalog builds (its version's images, `chart_versions`). When the catalog
doesn't hold the external chart's newest stable version, an external image compares with
the tag Artifact Hub declares for it in that version ("kube-prometheus-stack chart 96.10.0
brings prometheus:v3.18.0", D-34 extended to builds). A pin (values or entered by hand)
still compares with the chart and the note names it.
"""

from dataclasses import dataclass
from typing import Literal

from tps.domain import builds, helm_catalog, sources
from tps.domain.builds import Key
from tps.domain.currency import ImageCurrency
from tps.schemas.common import CurrencyBand, EvidenceProvider, VersionProvenance
from tps.schemas.evidence import ChartImagesEvidence, ImageTag
from tps.schemas.inventory import SoftwareProductDraft

Pin = Literal["values", "manual"]


def image_tag(image: str) -> str | None:
    """`quay.io/prometheus/prometheus:v3.18.0@sha256:…` → `v3.18.0`; None without a tag."""
    last = image.split("@", 1)[0].rsplit("/", 1)[-1]
    _, sep, tag = last.partition(":")
    return tag if sep and tag else None


def declared_tag(repository: str | None, image_name: str, chart: ChartImagesEvidence) -> str | None:
    """The tag the chart declares for this image: by repository (registry and `library/`
    normalized), else by the image's short name. None when none or several tags match."""
    want = helm_catalog.repository_key(repository) if repository else None
    by_repo: set[str] = set()
    by_name: set[str] = set()
    for image in chart.images:
        tag = image_tag(image)
        if tag is None:
            continue
        if want is not None and helm_catalog.repository_key(image) == want:
            by_repo.add(tag)
        if helm_catalog.image_name(image).casefold() == image_name.casefold():
            by_name.add(tag)
    found = by_repo or by_name
    return found.pop() if len(found) == 1 else None


def pin_of(provenance: str) -> Pin | None:
    if provenance == VersionProvenance.HELM_VALUES:
        return "values"
    if provenance == VersionProvenance.MANUAL:
        return "manual"
    return None


@dataclass(frozen=True)
class ChartBuildComparison:
    """The build's tag against its chart's newest version. `currency` fills the reference
    row; `chart_version` and `pin` name the chart and the pin in the hover."""

    currency: ImageCurrency
    chart_name: str
    chart_version: str | None = None
    pin: Pin | None = None


def uses_chart(
    chart_product: SoftwareProductDraft | None,
    chart_evidence: ChartImagesEvidence | None,
    *,
    chart_refreshed: bool,
) -> bool:
    """Whether the chart is the reference (D-34): Artifact Hub lists it, or it isn't refreshed
    yet. A custom chart (no release source) or a refreshed chart Artifact Hub doesn't list
    leaves its builds to their own image's tags or builds (D-44 point 2)."""
    if chart_evidence is not None:
        return True
    if chart_product is None:
        return False
    ref = sources.configured(chart_product, "release")
    if ref is None:
        return False
    return ref.provider == EvidenceProvider.ARTIFACTHUB or not chart_refreshed


def compare(
    *,
    k: Key,
    image_name: str,
    repository: str | None,
    provenance: str,
    chart_product: SoftwareProductDraft | None,
    chart_evidence: ChartImagesEvidence | None,
) -> ChartBuildComparison:
    """D-34 for a build: the tag the newest stable chart declares for this image is the
    update (Amber when newer); Gray when the chart isn't read yet, declares no single tag for
    the image, or the tags can't be ordered."""
    chart_name = chart_product.display_name if chart_product else "the chart"
    provider = f"{chart_name} chart (Artifact Hub)"
    shown = f"{image_name}:{k[1]}"
    if chart_evidence is None:
        return ChartBuildComparison(
            ImageCurrency(
                provider=provider,
                note=f"No chart comparison: refresh evidence to read {chart_name} on Artifact Hub.",
            ),
            chart_name,
        )
    cv = chart_evidence.chart_version
    default = declared_tag(repository, image_name, chart_evidence)
    pin = pin_of(provenance)
    if default is None:
        return ChartBuildComparison(
            ImageCurrency(
                provider=provider,
                note=f"No chart comparison: {chart_name} {cv} declares no single tag for "
                f"{image_name}.",
            ),
            chart_name,
            cv,
            pin,
        )
    newer = (
        False
        if default.strip() == k[1]
        else builds.newer(builds.BuildFacts(default), builds.BuildFacts(k[1]))
    )
    if newer is None:
        return ChartBuildComparison(
            ImageCurrency(
                provider=provider,
                note=f"No chart comparison: {shown} can't be compared with {default} from "
                f"{chart_name} {cv}.",
            ),
            chart_name,
            cv,
            pin,
        )
    pinned = {
        "values": f"; your values pin {k[1]}",
        "manual": f"; {k[1]} entered by hand",
        None: "",
    }[pin]
    verb = "brings" if newer and pin is None else "defaults to"
    return ChartBuildComparison(
        ImageCurrency(
            band=CurrencyBand.AMBER if newer else CurrencyBand.GREEN,
            provider=provider,
            tags_url=chart_evidence.source_url,
            update_to=ImageTag(name=default) if newer else None,
            note=f"{chart_name} chart {cv} {verb} {image_name}:{default}{pinned}.",
        ),
        chart_name,
        cv,
        pin,
    )
