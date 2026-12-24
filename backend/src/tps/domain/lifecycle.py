"""Lifecycle evidence on an assessment date (D-5, D-25). Pure.

Dates are stored, not phases, so a phase never goes stale between refreshes. The
result feeds `policy.lifecycle_status` and `policy.support_ends_band`.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime

from tps.schemas.common import EvidenceProvider, LifecycleStatus, label
from tps.schemas.evidence import LifecycleEvidence
from tps.schemas.inventory import ManualLifecycleEntry


@dataclass(frozen=True)
class Effective:
    phase: LifecycleStatus | None
    support_end_date: date | None
    is_supported: bool | None


def effective(
    ev: LifecycleEvidence, *, assessment_date: date, extended_purchased: bool
) -> Effective:
    """Phase and applicable support end.

    - Extended support purchased and an extended end known: support ends then, and the
      version is Extended once normal support has ended.
    - Otherwise support ends at the normal end; past it is EOL (policy).
    - From `maintenance_from` on: Maintenance. Before: Supported.
    - A stated phase (manual or date-less source) wins over date-derived phases.
    """
    end = ev.support_end_date
    derived: LifecycleStatus | None = None
    if extended_purchased and ev.extended_end_date is not None:
        if end is not None and assessment_date > end:
            derived = LifecycleStatus.EXTENDED
        end = ev.extended_end_date
    if derived is None and (end is not None or ev.maintenance_from is not None):
        if ev.maintenance_from is not None and assessment_date >= ev.maintenance_from:
            derived = LifecycleStatus.MAINTENANCE
        else:
            derived = LifecycleStatus.SUPPORTED
    phase = ev.phase if ev.phase not in (None, LifecycleStatus.UNKNOWN) else derived
    return Effective(phase=phase, support_end_date=end, is_supported=ev.is_supported)


def manual_evidence(
    product_id: str, entries: Iterable[ManualLifecycleEntry], retrieved_at: datetime
) -> list[LifecycleEvidence]:
    return [
        LifecycleEvidence(
            product_id=product_id,
            version_line=e.version_line,
            maintenance_from=e.maintenance_from,
            support_end_date=e.support_end_date,
            phase=e.phase,
            provider_name=label(EvidenceProvider.MANUAL),
            source_url=e.source_url,
            retrieved_at=retrieved_at,
        )
        for e in entries
    ]


def _bare(version: str) -> str:
    v = version.strip().removesuffix(".x")
    return v[1:] if v[:1] in {"v", "V"} else v


def _longest(evidences: Iterable[LifecycleEvidence], v: str) -> LifecycleEvidence | None:
    best: LifecycleEvidence | None = None
    for ev in evidences:
        line = _bare(ev.version_line)
        if not line:
            continue
        if v == line or v.startswith((f"{line}.", f"{line}+", f"{line}-")):
            if best is None or len(line) > len(_bare(best.version_line)):
                best = ev
    return best


def match(
    evidences: Sequence[LifecycleEvidence],
    version: str | None,
    manual: Sequence[LifecycleEvidence] = (),
) -> LifecycleEvidence | None:
    """Longest dotted-prefix version line; manual → provider → fallback (D-25)."""
    if not version:
        return None
    v = _bare(version)
    tiers = (
        manual,
        [e for e in evidences if not e.is_fallback],
        [e for e in evidences if e.is_fallback],
    )
    for tier in tiers:
        found = _longest(tier, v)
        if found is not None:
            return found
    return None
