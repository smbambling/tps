"""D-73 (M56): Helm charts deploy builds, pure.

A chart's component may be a catalog build: an installation in the software set, owned by
the chart, whose product is a container image and whose recorded version is the build's tag
(`prometheus-image`, `v3.17.0`). It expands to the build's contents as a service's own build
does (`service_builds.expand`), under a reference row placed in the chart.

Which tag is its update (D-34 extended to builds): an external image under a chart Artifact
Hub lists compares with the tag the chart's newest stable version declares for that image
("kube-prometheus-stack chart 96.10.0 brings prometheus:v3.18.0"); its contents' newer
versions come with that chart upgrade. A pin (values or entered by hand) still compares
with the chart and the note names it. A custom image follows the team's builds, and a custom
chart's or an unlisted chart's external images their registry tags (D-44 point 2, D-72), as
a service's own build does.
"""

from collections.abc import Container
from dataclasses import dataclass
from typing import Literal

from tps.domain import builds, chart_upgrade, helm_catalog, sources
from tps.domain.builds import Key
from tps.domain.currency import ImageCurrency
from tps.schemas.common import CurrencyBand, EvidenceProvider, VersionProvenance
from tps.schemas.evidence import ChartImagesEvidence, ImageTag
from tps.schemas.inventory import SoftwareInstallation, SoftwareProductDraft

Pin = Literal["values", "manual"]


def is_build_row(inst: SoftwareInstallation, image_products: Container[str]) -> bool:
    """A chart component that names a catalog build (its product is a container image)."""
    return (
        inst.owner_chart_installation_id is not None
        and inst.base_image is None
        and inst.product_id in image_products
    )


def key(inst: SoftwareInstallation) -> Key:
    return (inst.product_id, (inst.recorded_version or "").strip())


def declared_tag(repository: str | None, image_name: str, chart: ChartImagesEvidence) -> str | None:
    """The tag the chart declares for this image: by repository (registry and `library/`
    normalized), else by the image's short name. None when none or several tags match."""
    want = helm_catalog.repository_key(repository) if repository else None
    by_repo: set[str] = set()
    by_name: set[str] = set()
    for image in chart.images:
        tag = chart_upgrade.image_tag(image)
        if tag is None:
            continue
        if want is not None and helm_catalog.repository_key(image) == want:
            by_repo.add(tag)
        if helm_catalog.image_name(image).casefold() == image_name.casefold():
            by_name.add(tag)
    found = by_repo or by_name
    return found.pop() if len(found) == 1 else None


def _pin(provenance: str) -> Pin | None:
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
    pin = _pin(provenance)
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


STALE_NOTE = (
    "Stale: the chart's version or repository changed since this build was discovered. "
    "Run Discover components again or pick the build."
)
