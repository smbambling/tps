"""Missing data (D-48): what the report lacks, each item pointing to where it is fixed.

Built from the report snapshot so its counts match the report: installations with no
support end date (Overview's "N of M installations have support dates", each
installation once and a shared software set once), platforms and services with
business criticality Not assessed, High/Critical records with other dimensions Not
assessed, and records with no Jira component. Counts only.
"""

from collections.abc import Sequence

from tps.domain import focus, home, report
from tps.schemas.common import BusinessCriticality
from tps.schemas.report import (
    MissingAssessment,
    MissingAssessments,
    MissingDataView,
    MissingDatesVersion,
    MissingJira,
    MissingJiraComponents,
    MissingSupportDates,
    RecordRef,
)
from tps.schemas.snapshot import EvaluatedPlatform, EvaluatedService, ReportSnapshot

Record = EvaluatedPlatform | EvaluatedService
CRITICALITY = "Business criticality"  # focus.not_assessed's name for the dimension


def _kind(r: Record) -> home.Kind:
    return "platform" if isinstance(r, EvaluatedPlatform) else "service"


def _id(r: Record) -> str:
    return r.platform_id if isinstance(r, EvaluatedPlatform) else r.service_id


def _records(snap: ReportSnapshot) -> list[Record]:
    """Platforms then services, each in report order."""
    return [
        *sorted(snap.platforms, key=lambda p: p.sort_key),
        *sorted(snap.services, key=lambda s: s.sort_key),
    ]


# --- Installations with no support dates ---


def missing_dates(snap: ReportSnapshot) -> list[MissingDatesVersion]:
    """Grouped by product and version label (as Support ends), name order; records in
    report order."""
    where = home.placed(
        sorted(snap.platforms, key=lambda p: p.sort_key),
        sorted(snap.services, key=lambda s: s.sort_key),
    )
    sourced = {p.product_id for p in snap.products if p.has_source}
    groups: dict[tuple[str, str | None], list[home.Placed]] = {}
    for w in where:
        if w.installation.support_end_date is None:
            key = (w.installation.product_id, home.version_label(w.installation))
            groups.setdefault(key, []).append(w)
    out: list[MissingDatesVersion] = []
    for (product_id, version), items in groups.items():
        refs: dict[tuple[str, str], RecordRef] = {}
        for w in items:
            refs.setdefault(
                (w.kind, w.record_id),
                RecordRef(kind=w.kind, record_id=w.record_id, display_name=w.record_name),
            )
        out.append(
            MissingDatesVersion(
                product_id=product_id,
                product_display_name=items[0].installation.product_display_name,
                version=version,
                has_source=product_id in sourced,
                installation_count=len(items),
                records=list(refs.values()),
            )
        )
    return sorted(out, key=lambda v: (v.product_display_name.casefold(), v.version or ""))


def _version_texts(v: MissingDatesVersion) -> list[str]:
    return [
        v.product_display_name,
        v.product_id,
        v.version or "",
        *(t for r in v.records for t in (r.display_name, r.record_id)),
    ]


# --- Assessments and Jira components ---


def _assessment(r: Record, not_assessed: list[str]) -> MissingAssessment:
    return MissingAssessment(
        kind=_kind(r),
        record_id=_id(r),
        display_name=r.display_name,
        team_name=r.team_name,
        business_criticality=r.assessment.business_criticality,
        not_assessed=not_assessed,
    )


def criticality_missing(records: Sequence[Record]) -> list[MissingAssessment]:
    """Business criticality Not assessed, with the other dimensions also Not assessed."""
    return [
        _assessment(r, [d for d in focus.not_assessed(r.assessment) if d != CRITICALITY])
        for r in records
        if r.assessment.business_criticality == BusinessCriticality.NOT_ASSESSED
    ]


def other_dimensions_missing(records: Sequence[Record]) -> list[MissingAssessment]:
    """High or Critical records with other dimensions Not assessed (the dimensions
    Where to focus's Assessment incomplete rule names)."""
    return [
        _assessment(r, missing)
        for r in records
        if r.assessment.business_criticality in focus.HIGH_PLUS
        and (missing := focus.not_assessed(r.assessment))
    ]


def jira_missing(records: Sequence[Record]) -> list[MissingJira]:
    return [
        MissingJira(
            kind=_kind(r), record_id=_id(r), display_name=r.display_name, team_name=r.team_name
        )
        for r in records
        if not (r.jira_component or "").strip()
    ]


# --- The view ---


def _texts(a: MissingAssessment | MissingJira) -> list[str]:
    return [a.display_name, a.record_id, a.team_name]


def missing_data_view(snap: ReportSnapshot, *, q: str | None = None) -> MissingDataView:
    records = _records(snap)
    dates = missing_dates(snap)
    shown_dates = [v for v in dates if report.matches(q, *_version_texts(v))]
    crit = criticality_missing(records)
    other = other_dimensions_missing(records)
    jira = jira_missing(records)
    shown_crit = [a for a in crit if report.matches(q, *_texts(a))]
    shown_other = [a for a in other if report.matches(q, *_texts(a))]
    shown_jira = [a for a in jira if report.matches(q, *_texts(a))]
    return MissingDataView(
        meta=report.meta(snap),
        q=(q or "").strip() or None,
        support_dates=MissingSupportDates(
            count=len(shown_dates),
            total=len(dates),
            installation_count=sum(v.installation_count for v in shown_dates),
            installation_total=len(home.placed(snap.platforms, snap.services)),
            versions=shown_dates,
        ),
        criticality=MissingAssessments(count=len(shown_crit), total=len(crit), records=shown_crit),
        other_dimensions=MissingAssessments(
            count=len(shown_other), total=len(other), records=shown_other
        ),
        jira_component=MissingJiraComponents(
            count=len(shown_jira), total=len(jira), records=shown_jira
        ),
    )
