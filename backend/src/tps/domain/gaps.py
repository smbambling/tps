"""Missing data (D-48): what the report lacks, each item pointing to where it is fixed.

Built from the report snapshot so its counts match the report: installations with no
support end date (Overview's "N of M installations have support dates", each
installation once and a shared software set once), platforms and services with
business criticality Not assessed, High/Critical records with other dimensions Not
assessed, records with no Jira component, and services with Customer-facing Not assessed
(D-53), and base images with no known distro (D-65). Counts only. Priorities' data gaps
line (D-53) counts the same groups for one team (`gap_counts`), except Customer-facing,
which no Priorities panel uses.
"""

from collections.abc import Sequence

from tps.domain import focus, home, report
from tps.schemas.common import BusinessCriticality, CustomerFacing
from tps.schemas.report import (
    DataGaps,
    MissingAssessment,
    MissingAssessments,
    MissingBaseImage,
    MissingBaseImages,
    MissingCustomerFacing,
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


def _platforms(snap: ReportSnapshot, team_id: str | None) -> list[EvaluatedPlatform]:
    return sorted(
        (p for p in snap.platforms if team_id is None or p.team_id == team_id),
        key=lambda p: p.sort_key,
    )


def _services(snap: ReportSnapshot, team_id: str | None) -> list[EvaluatedService]:
    return sorted(
        (s for s in snap.services if team_id is None or s.team_id == team_id),
        key=lambda s: s.sort_key,
    )


def _records(snap: ReportSnapshot, team_id: str | None = None) -> list[Record]:
    """Platforms then services, each in report order; one team's when given."""
    return [*_platforms(snap, team_id), *_services(snap, team_id)]


# --- Installations with no support dates ---


def missing_dates(snap: ReportSnapshot, team_id: str | None = None) -> list[MissingDatesVersion]:
    """Grouped by product and version label (as Support ends), name order; records in
    report order."""
    where = home.placed(_platforms(snap, team_id), _services(snap, team_id))
    sourced = {p.product_id for p in snap.products if p.has_source}
    groups: dict[tuple[str, str | None], list[home.Placed]] = {}
    for w in where:
        if w.installation.support_end_date is None:
            key = (w.installation.product_id, report.version_label(w.installation))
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
    """High or Critical records with other dimensions Not assessed (D-58: Missing data
    owns these; Where to focus no longer names them)."""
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


def customer_facing_missing(services: Sequence[EvaluatedService]) -> list[MissingJira]:
    """Services with Customer-facing Not assessed (D-53): Summary's Customer-facing exposure
    lists only services marked Yes."""
    return [
        MissingJira(
            kind="service",
            record_id=s.service_id,
            display_name=s.display_name,
            team_name=s.team_name,
        )
        for s in services
        if s.customer_facing == CustomerFacing.NOT_ASSESSED
    ]


def base_image_distro_missing(
    platforms: Sequence[EvaluatedPlatform], services: Sequence[EvaluatedService] = ()
) -> list[MissingBaseImage]:
    """D-65: base images with no content marked as their distro, in report order: image
    platforms, then (D-68) services' container images, once per software set with the
    instances that run it. Saving is never blocked; the editor suggests pinning the codename."""
    out = [
        MissingBaseImage(
            record_id=p.platform_id,
            display_name=p.display_name,
            team_name=p.team_name,
            installation_id=b.installation_id,
            reference=b.reference,
            role=b.role,
            stage_name=b.stage_name,
        )
        for p in platforms
        for b in p.base_images
        if not b.distro_known
    ]
    for s in services:
        seen: dict[tuple[str, str], MissingBaseImage] = {}
        for inst in s.instances:
            for b in inst.base_images:
                if b.distro_known:
                    continue
                key = (inst.component_profile_id, b.installation_id)
                if key in seen:
                    seen[key].instance_names.append(inst.display_name)
                    continue
                seen[key] = MissingBaseImage(
                    kind="service",
                    record_id=s.service_id,
                    display_name=s.display_name,
                    team_name=s.team_name,
                    instance_names=[inst.display_name],
                    installation_id=b.installation_id,
                    reference=b.reference,
                    role=b.role,
                    stage_name=b.stage_name,
                )
        out.extend(seen.values())
    return out


# --- Priorities' data gaps line (D-53) ---


def gap_counts(snap: ReportSnapshot, *, team_id: str | None) -> DataGaps:
    """Missing data's group totals for one team (all teams when None)."""
    records = _records(snap, team_id)
    counts = (
        len(missing_dates(snap, team_id)),
        len(criticality_missing(records)),
        len(other_dimensions_missing(records)),
        len(jira_missing(records)),
        len(base_image_distro_missing(_platforms(snap, team_id), _services(snap, team_id))),
    )
    return DataGaps(
        support_dates=counts[0],
        criticality=counts[1],
        other_dimensions=counts[2],
        jira_component=counts[3],
        base_image_distro=counts[4],
        total=sum(counts),
    )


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
    facing = customer_facing_missing(_services(snap, None))
    shown_facing = [a for a in facing if report.matches(q, *_texts(a))]
    shown_crit = [a for a in crit if report.matches(q, *_texts(a))]
    shown_other = [a for a in other if report.matches(q, *_texts(a))]
    shown_jira = [a for a in jira if report.matches(q, *_texts(a))]
    distro = base_image_distro_missing(_platforms(snap, None), _services(snap, None))
    shown_distro = [
        b
        for b in distro
        if report.matches(
            q, b.display_name, b.record_id, b.team_name, b.reference, *b.instance_names
        )
    ]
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
        customer_facing=MissingCustomerFacing(
            count=len(shown_facing), total=len(facing), records=shown_facing
        ),
        base_image_distro=MissingBaseImages(
            count=len(shown_distro), total=len(distro), records=shown_distro
        ),
    )
