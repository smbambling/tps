"""D-92: when the report's sources were read, and evidence the last refresh did not update.
Pure; display only (no thresholds, no change to bands, findings, counts or order).

- Read dates (§1): the latest evidence refresh, Refresh vulnerabilities and Jira import.
- Kept from (§2): a fact, no threshold. A source whose read failed in the last refresh that
  covered its product keeps its older items; those items are "kept from" their own read.
- The assessment date (§3): a failed rebuild keeps the previous snapshot with a warning.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from tps.domain.vulnerabilities import Stored
from tps.schemas.evidence import KeptEvidence, RefreshRun, SourceResult
from tps.schemas.report import ReadDates
from tps.schemas.snapshot import BuildWarning


@dataclass(frozen=True)
class StoredItem:
    """One stored evidence item, as the refresh wrote it."""

    product_id: str
    kind: str
    source: str
    retrieved_at: datetime


@dataclass(frozen=True)
class ProductName:
    display_name: str
    package_type: str


def _same_source(result: SourceResult, item: StoredItem) -> bool:
    """A `config` reading is stored per tag (`ref@tag`) and reported per reference."""
    if item.kind != result.kind:
        return False
    return item.source == result.source or (
        result.kind == "config" and item.source.startswith(f"{result.source}@")
    )


def kept_evidence(
    products: Mapping[str, ProductName],
    run: RefreshRun | None,
    stored: Iterable[StoredItem],
) -> list[KeptEvidence]:
    """Each (product, source) whose last read failed and still holds items read before that
    read, with the oldest kept item's time. A failed source with nothing stored (never read)
    keeps nothing, so it is not listed; products no longer in the catalog are left out.
    Ordered oldest kept first, then by product name and source."""
    if run is None:
        return []
    items = list(stored)
    out: list[KeptEvidence] = []
    for r in run.results:
        if r.ok:
            continue
        failed_at = r.refreshed_at or run.started_at
        for pid in r.product_ids:
            name = products.get(pid)
            if name is None:
                continue
            times = [
                i.retrieved_at
                for i in items
                if i.product_id == pid and _same_source(r, i) and i.retrieved_at < failed_at
            ]
            if times:
                out.append(
                    KeptEvidence(
                        product_id=pid,
                        display_name=name.display_name,
                        package_type=name.package_type,
                        kind=r.kind,
                        source=r.source,
                        kept_from=min(times),
                        failed_at=failed_at,
                        message=r.message,
                    )
                )
    out.sort(key=lambda k: (k.kept_from, k.display_name.casefold(), k.source))
    return out


def kept_from(kept: Sequence[KeptEvidence]) -> dict[str, datetime]:
    """Per product, the oldest evidence it kept (the Catalog's "Kept from")."""
    out: dict[str, datetime] = {}
    for k in kept:
        out[k.product_id] = min(k.kept_from, out.get(k.product_id, k.kept_from))
    return out


def vulnerabilities_read(vulns: Stored | None) -> datetime | None:
    """The latest Refresh vulnerabilities that finished, else (before any run is kept) the
    latest product read."""
    if vulns is None:
        return None
    if vulns.run is not None and vulns.run.finished_at is not None:
        return vulns.run.finished_at
    return max((r.read_at for r in vulns.reads.values()), default=None)


def read_dates(
    *,
    evidence_run: RefreshRun | None,
    vulns: Stored | None,
    jira_imported_at: datetime | None,
    build_warnings: Sequence[BuildWarning] = (),
) -> ReadDates:
    """§1 and §3. A successful build clears the snapshot's warnings, so any warning means the
    rebuilds since it failed; the latest is the one shown."""
    latest = max(build_warnings, key=lambda w: w.at, default=None)
    return ReadDates(
        evidence=evidence_run.finished_at if evidence_run else None,
        vulnerabilities=vulnerabilities_read(vulns),
        jira=jira_imported_at,
        rebuild_failed=latest is not None,
        rebuild_warning=latest.message if latest else None,
    )
