"""Assessments (D-82): every platform's and service's ratings, and how much is still Not
assessed. Pure.

Coverage counts records per rating and level for the Kind, team, criticality and search
(every filter but the rating-and-level one, so a picked count keeps its number). Records
lists the same records narrowed by the rating and level: most critical first, then the
weakest ratings compared one at a time (Observability, Documentation, Proficiency, Single
point of failure; Not assessed after the rated levels), never a combined score; `assessed`
sorts the oldest assessment first, "Never" before any date. Proficiency is counted per
record, never rolled up per team (D-8, D-14). The thin levels are Where to focus's
(`focus.THIN_*`, D-60, D-63). Read-only: edits stay on each record's Assessment tab.
"""

from collections.abc import Callable, Sequence
from datetime import date
from enum import StrEnum
from typing import Any, Literal

from tps.domain import focus, home, report
from tps.schemas.common import (
    BusinessCriticality,
    DocumentationCoverage,
    ObservabilityCoverage,
    SinglePointOfFailure,
    StaffProficiency,
)
from tps.schemas.inventory import OperationalAssessment
from tps.schemas.report import (
    AssessmentRating,
    AssessmentRow,
    AssessmentSort,
    AssessmentsView,
    CoverageCell,
    CoverageRow,
    FocusKind,
)
from tps.schemas.snapshot import ReportSnapshot

RATINGS: tuple[AssessmentRating, ...] = ("observability", "documentation", "proficiency", "spof")

# Each rating's levels weakest first, Not assessed last (Coverage's columns, the row order).
LEVELS: dict[AssessmentRating, tuple[StrEnum, ...]] = {
    "observability": (
        ObservabilityCoverage.NONE,
        ObservabilityCoverage.BASIC,
        ObservabilityCoverage.OPERATIONAL,
        ObservabilityCoverage.COMPREHENSIVE,
        ObservabilityCoverage.NOT_ASSESSED,
    ),
    "documentation": (
        DocumentationCoverage.NONE,
        DocumentationCoverage.BASIC,
        DocumentationCoverage.OPERATIONAL,
        DocumentationCoverage.COMPLETE_AND_CURRENT,
        DocumentationCoverage.NOT_ASSESSED,
    ),
    "proficiency": (
        StaffProficiency.NONE,
        StaffProficiency.LEARNING,
        StaffProficiency.PROFICIENT,
        StaffProficiency.EXPERT,
        StaffProficiency.NOT_ASSESSED,
    ),
    "spof": (
        SinglePointOfFailure.YES,
        SinglePointOfFailure.NO,
        SinglePointOfFailure.NOT_ASSESSED,
    ),
}
# Coverage's columns for Single point of failure read No, Yes (D-82); the order of rows
# still puts Yes first as the weaker.
_COLUMNS: dict[AssessmentRating, tuple[StrEnum, ...]] = {
    **LEVELS,
    "spof": (
        SinglePointOfFailure.NO,
        SinglePointOfFailure.YES,
        SinglePointOfFailure.NOT_ASSESSED,
    ),
}


def level_names(rating: AssessmentRating) -> list[str]:
    """The rating's level values, for checking the `level` query parameter."""
    return [str(v) for v in LEVELS[rating]]


def _row(
    record_type: Literal["platform", "service"],
    record_id: str,
    name: str,
    team_id: str,
    team_name: str,
    a: OperationalAssessment,
) -> AssessmentRow:
    return AssessmentRow(
        record_type=record_type,
        record_id=record_id,
        display_name=name,
        team_id=team_id,
        team_name=team_name,
        business_criticality=a.business_criticality,
        observability=a.observability_coverage,
        documentation=a.documentation_coverage,
        proficiency=a.staff_proficiency,
        spof=a.single_point_of_failure,
        observability_thin=a.observability_coverage in focus.THIN_OBSERVABILITY,
        documentation_thin=a.documentation_coverage in focus.THIN_DOCUMENTATION,
        assessed_at=a.assessed_at,
    )


def records(snap: ReportSnapshot) -> list[AssessmentRow]:
    """Every platform and service, unordered."""
    return [
        *(
            _row("platform", p.platform_id, p.display_name, p.team_id, p.team_name, p.assessment)
            for p in snap.platforms
        ),
        *(
            _row("service", s.service_id, s.display_name, s.team_id, s.team_name, s.assessment)
            for s in snap.services
        ),
    ]


def row_value(r: AssessmentRow, rating: AssessmentRating) -> str:
    match rating:
        case "observability":
            return r.observability
        case "documentation":
            return r.documentation
        case "proficiency":
            return r.proficiency
        case "spof":
            return r.spof


def matches(r: AssessmentRow, q: str) -> bool:
    needle = q.strip().casefold()
    return not needle or any(
        needle in h.casefold() for h in (r.display_name, r.record_id, r.team_name)
    )


def _default_key(r: AssessmentRow) -> tuple[Any, ...]:
    return (
        home.CRITICALITY_ORDER.index(r.business_criticality),
        *([str(v) for v in LEVELS[rating]].index(row_value(r, rating)) for rating in RATINGS),
        r.display_name.casefold(),
        r.record_type,
        r.record_id,
    )


def _assessed_key(r: AssessmentRow) -> tuple[Any, ...]:
    return (r.assessed_at is not None, r.assessed_at or date.min, *_default_key(r))


_SORTS: dict[AssessmentSort, Callable[[AssessmentRow], tuple[Any, ...]]] = {
    "default": _default_key,
    "assessed": _assessed_key,
}


def coverage(rows: Sequence[AssessmentRow]) -> list[CoverageRow]:
    return [
        CoverageRow(
            rating=rating,
            cells=[
                CoverageCell(level=str(v), count=sum(1 for r in rows if row_value(r, rating) == v))
                for v in _COLUMNS[rating]
            ],
        )
        for rating in RATINGS
    ]


def assessments_view(
    snap: ReportSnapshot,
    *,
    team_id: str | None = None,
    kind: FocusKind = "all",
    criticality: BusinessCriticality | None = None,
    q: str = "",
    rating: AssessmentRating | None = None,
    level: str | None = None,
    sort: AssessmentSort = "default",
    page: int = 1,
    page_size: int = report.DEFAULT_PAGE_SIZE,
) -> AssessmentsView:
    """`rating` and `level` go together (the API checks them); they narrow Records only."""
    q = q.strip()
    base = [
        r
        for r in records(snap)
        if (team_id is None or r.team_id == team_id)
        and kind in ("all", r.record_type)
        and (criticality is None or r.business_criticality == criticality)
        and matches(r, q)
    ]
    picked = (
        [r for r in base if row_value(r, rating) == level]
        if rating is not None and level is not None
        else base
    )
    ordered = sorted(picked, key=_SORTS[sort])
    last = max(1, -(-len(ordered) // page_size))
    pg, page_rows = report.paginate(ordered, min(page, last), page_size)
    return AssessmentsView(
        meta=report.meta(snap),
        kind=kind,
        q=q,
        criticality=criticality,
        rating=rating if level is not None else None,
        level=level if rating is not None else None,
        sort=sort,
        record_count=len(base),
        coverage=coverage(base),
        page=pg,
        rows=page_rows,
    )
