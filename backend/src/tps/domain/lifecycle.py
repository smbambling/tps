"""Lifecycle evidence on an assessment date (D-5, D-25). Pure.

Dates are stored, not phases, so a phase never goes stale between refreshes. The
result feeds `policy.lifecycle_status` and `policy.support_ends_band`.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime

from tps.domain import versions
from tps.schemas.common import EvidenceProvider, LifecycleStatus, label
from tps.schemas.evidence import LifecycleEvidence, ReleaseEvidence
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


NEWEST_LINE_PROVIDER = "Newest line only"


def _shown(version: str) -> str:
    return version[1:] if version[:1] in {"v", "V"} and version[1:2].isdigit() else version


def newest_line_evidence(
    product_id: str,
    releases: Iterable[ReleaseEvidence],
    policy_url: str | None,
    retrieved_at: datetime,
) -> list[LifecycleEvidence]:
    """D-44 point 8: the project supports only its newest release line (entered by hand
    with a link to its policy). Lines are major.minor of stable releases (as D-31). Each
    line's support ends on the date of the next line's first dated stable release; the
    newest line is supported. A line whose successor has no dated stable release gets no
    evidence (stays Unknown). Never uses release age (CLAUDE.md rule 4)."""
    lines: dict[tuple[int, ...], list[tuple[versions.Version, ReleaseEvidence]]] = {}
    for rel in releases:
        v = versions.parse(rel.version)
        if v is None or v.prerelease or rel.prerelease:
            continue
        ln = (v.numbers + (0, 0))[:2]
        lines.setdefault(ln, []).append((v, rel))
    ordered = sorted(lines)
    cite = f"{NEWEST_LINE_PROVIDER} ({policy_url})" if policy_url else NEWEST_LINE_PROVIDER
    out: list[LifecycleEvidence] = []
    for idx, ln in enumerate(ordered):
        name = ".".join(map(str, ln))
        end: date | None = None
        if idx == len(ordered) - 1:
            note = f"{cite}: {name} is the newest line, so it is supported"
        else:
            dated = [
                (rel.released_on, v.key, rel)
                for v, rel in lines[ordered[idx + 1]]
                if rel.released_on is not None
            ]
            if not dated:
                continue
            end, _, first = min(dated, key=lambda d: (d[0], d[1]))
            note = (
                f"{cite}: {name} support ended on {end.isoformat()}, "
                f"when {_shown(first.version)} was released"
            )
        out.append(
            LifecycleEvidence(
                product_id=product_id,
                version_line=name,
                support_end_date=end,
                phase=LifecycleStatus.SUPPORTED if end is None else None,
                is_supported=True if end is None else None,
                provider_name=NEWEST_LINE_PROVIDER,
                source_url=policy_url,
                retrieved_at=retrieved_at,
                note=note,
            )
        )
    return out


def _bare(version: str) -> str:
    v = version.strip().removesuffix(".x")
    return v[1:] if v[:1] in {"v", "V"} else v


def line_name(ev: LifecycleEvidence) -> str:
    """The evidence's version line as users read it ("7", "1.30"; no `.x`, no `v`)."""
    return _bare(ev.version_line)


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
    newest_line: Sequence[LifecycleEvidence] = (),
) -> LifecycleEvidence | None:
    """Longest dotted-prefix version line; manual → newest-line policy (D-44) → provider →
    fallback (D-25)."""
    if not version:
        return None
    v = _bare(version)
    tiers = (
        manual,
        newest_line,
        [e for e in evidences if not e.is_fallback],
        [e for e in evidences if e.is_fallback],
    )
    for tier in tiers:
        found = _longest(tier, v)
        if found is not None:
            return found
    return None
