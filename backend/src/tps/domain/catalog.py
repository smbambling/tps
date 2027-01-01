"""Catalog list summary (D-29): usage and the last refresh outcome per product. Pure."""

from collections.abc import Sequence

from tps.domain import read_dates, report, sources
from tps.schemas.common import EvidenceProvider, PackageType
from tps.schemas.evidence import CatalogEntry, KeptEvidence, RefreshRun
from tps.schemas.inventory import SoftwareProduct
from tps.schemas.snapshot import ReportSnapshot


def _refresh(product: SoftwareProduct, run: RefreshRun | None) -> tuple[str, str | None]:
    if product.package_type == PackageType.IMAGE:
        return "from_contents", None  # D-65: its contents carry the evidence, never a gap
    if not (sources.configured(product, "lifecycle") or sources.configured(product, "release")):
        return "no_sources", None
    if run is None:
        return "not_refreshed", None
    mine = [r for r in run.results if product.product_id in r.product_ids]
    if not mine:
        return "not_refreshed", None
    failed = [r for r in mine if not r.ok]
    if failed:
        return "failed", "; ".join(r.message or r.source for r in failed)
    advisory = [r.advisory for r in mine if r.advisory]
    if advisory:
        return "advisory", "; ".join(advisory)
    return "ok", None


def _chart_reference(product: SoftwareProduct) -> str | None:
    """D-87: the chart's repository and name, else its Artifact Hub package."""
    if product.chart_repo_url and product.chart_name:
        return f"{product.chart_name} in {product.chart_repo_url}"
    ref = sources.configured(product, "release")
    if ref and ref.provider == EvidenceProvider.ARTIFACTHUB and ref.key:
        return f"Artifact Hub {ref.key}"
    return None


def summary(
    products: Sequence[SoftwareProduct],
    snap: ReportSnapshot,
    run: RefreshRun | None,
    kept: Sequence[KeptEvidence] = (),
) -> list[CatalogEntry]:
    """D-92 §2: `kept` (`read_dates.kept_evidence`) gives a failed product its "Kept from"."""
    kept_at = read_dates.kept_from(kept)
    usage = {r.product_id: r.installation_count for r in report.software_rows(snap, team_id=None)}
    facts = {p.product_id: p for p in snap.products}
    out: list[CatalogEntry] = []
    for p in sorted(products, key=lambda p: p.display_name.casefold()):
        refresh, message = _refresh(p, run)
        fact = facts.get(p.product_id)
        image = p.package_type == PackageType.IMAGE
        chart = p.package_type == PackageType.HELM_CHART
        out.append(
            CatalogEntry(
                product_id=p.product_id,
                display_name=p.display_name,
                package_type=p.package_type,
                lifecycle_source=sources.describe(p.lifecycle_source, "lifecycle"),
                release_source=sources.describe(p.release_source, "release"),
                usage_count=usage.get(p.product_id, 0),
                revision=p.meta.revision,
                refresh=refresh,  # type: ignore[arg-type]
                refresh_message=message,
                kept_from=kept_at.get(p.product_id) if refresh == "failed" else None,
                chart_deprecated=bool(fact and fact.chart_deprecated),
                chart_page_url=fact.chart_page_url if fact else None,
                operating_system=p.operating_system,
                # D-87: each section's middle columns; none for software. D-76: a chart's
                # External / Custom is the same field as an image's.
                image_source=p.image_source if image else None,
                image_repository=p.image_repository if image else None,
                build_count=len(p.builds) if image else 0,  # D-86: each copy of a tag counts
                chart_source=p.image_source if chart else None,
                chart_reference=_chart_reference(p) if chart else None,
                version_count=len(p.chart_versions) if chart else 0,
            )
        )
    return out
