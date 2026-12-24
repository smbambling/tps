"""Report views over a snapshot (pure): team filter, rollups, Needs attention,
Software rows, Service matrix, Completed work, pagination."""

from collections.abc import Iterable, Sequence
from typing import Any

from tps.domain import focus, policy
from tps.schemas.common import (
    CurrencyBand,
    FindingCode,
    JiraWorkType,
    LifecycleStatus,
    SupportEndsBand,
    WorkFilter,
)
from tps.schemas.evidence import JiraWorkSummary
from tps.schemas.report import (
    AttentionItem,
    CompletedWorkRow,
    CompletedWorkSort,
    CompletedWorkView,
    Finding,
    MatrixColumn,
    MatrixInstance,
    MatrixService,
    Page,
    PlatformsView,
    ServiceMatrix,
    ServicesView,
    SnapshotMeta,
    SoftwareRow,
    SoftwareUsage,
    SoftwareView,
    WorkMixEntry,
)
from tps.schemas.snapshot import (
    EvaluatedInstallation,
    EvaluatedPlatform,
    EvaluatedService,
    ReportRollup,
    ReportSnapshot,
)

DEFAULT_PAGE_SIZE = 50


def meta(snap: ReportSnapshot) -> SnapshotMeta:
    return SnapshotMeta(
        snapshot_id=snap.snapshot_id,
        assessment_date=snap.assessment_date,
        generated_at=snap.generated_at,
        evidence_refreshed_at=snap.evidence_refreshed_at,
        build_warnings=snap.build_warnings,
        teams=snap.teams,
    )


def _team_ok(team_id: str, team_filter: str | None) -> bool:
    return team_filter is None or team_id == team_filter


def paginate[T](rows: Sequence[T], page: int, page_size: int) -> tuple[Page, list[T]]:
    start = (page - 1) * page_size
    return Page(page=page, page_size=page_size, total=len(rows)), list(
        rows[start : start + page_size]
    )


def installation_rollup(installations: Iterable[EvaluatedInstallation]) -> ReportRollup:
    items = list(installations)
    return policy.rollup(
        support_bands=(i.support_ends_band for i in items),
        currency_bands=(i.currency_band for i in items),
    )


def owner_rollup(owners: Iterable[EvaluatedPlatform | EvaluatedService]) -> ReportRollup:
    items = list(owners)
    return policy.rollup(
        support_bands=(o.support_ends_band for o in items),
        currency_bands=(
            CurrencyBand.AMBER if o.has_confirmed_update else CurrencyBand.GREEN for o in items
        ),
    )


# --- Needs attention ---


def finding_code(inst: EvaluatedInstallation) -> FindingCode | None:
    """The single most severe finding for an installation, or None.

    Red covers EOL with a date, so one installation never yields two findings.
    Update availability and Gray/Unknown are not Needs-attention findings.
    """
    if inst.support_ends_band == SupportEndsBand.RED:
        return FindingCode.SUPPORT_ENDED
    if inst.lifecycle_status == LifecycleStatus.EOL:
        return FindingCode.EOL
    if inst.support_ends_band == SupportEndsBand.AMBER:
        return FindingCode.SUPPORT_ENDS_SOON
    if inst.lifecycle_status == LifecycleStatus.EXTENDED:
        return FindingCode.EXTENDED
    return None


def _finding(inst: EvaluatedInstallation, code: FindingCode, **extra: Any) -> Finding:
    return Finding(
        code=code,
        installation_id=inst.installation_id,
        product_id=inst.product_id,
        product_display_name=inst.product_display_name,
        recorded_version=inst.recorded_version,
        lifecycle_status=inst.lifecycle_status,
        support_ends_band=inst.support_ends_band,
        support_end_date=inst.support_end_date,
        support_end_rule=inst.support_end_rule,
        **extra,
    )


def platform_attention(platforms: Iterable[EvaluatedPlatform]) -> list[AttentionItem]:
    out = []
    for p in sorted(platforms, key=lambda p: p.sort_key):
        findings = [
            _finding(i, code)
            for i in sorted(p.installations, key=lambda i: i.sort_key)
            if (code := finding_code(i)) is not None
        ]
        if findings:
            out.append(
                AttentionItem(
                    item_type="platform",
                    item_id=p.platform_id,
                    display_name=p.display_name,
                    findings=findings,
                )
            )
    return out


def service_attention(services: Iterable[EvaluatedService]) -> list[AttentionItem]:
    """One entry per service; a shared-profile finding is listed once with its instances."""
    out = []
    for s in sorted(services, key=lambda s: s.sort_key):
        grouped: dict[tuple, tuple[EvaluatedInstallation, FindingCode, list[str]]] = {}
        for inst in s.instances:
            for i in inst.installations:
                code = finding_code(i)
                if code is None:
                    continue
                source = (
                    ("instance", inst.instance_id)
                    if i.kind == "chart"
                    else ("profile", inst.component_profile_id)
                )
                key = (*source, i.parent_installation_id or "", i.installation_id)
                grouped.setdefault(key, (i, code, []))[2].append(inst.instance_id)
        findings = [
            _finding(i, code, instance_ids=ids)
            for i, code, ids in sorted(grouped.values(), key=lambda g: g[0].sort_key)
        ]
        if findings:
            out.append(
                AttentionItem(
                    item_type="service",
                    item_id=s.service_id,
                    display_name=s.display_name,
                    findings=findings,
                )
            )
    return out


def software_attention(rows: Iterable[SoftwareRow]) -> list[AttentionItem]:
    """One entry per product; one finding per affected version with its installation count."""
    out = []
    for row in rows:
        by_version: dict[str | None, tuple[EvaluatedInstallation, FindingCode, int]] = {}
        for usage in row.installations:  # already most-at-risk first
            i = usage.installation
            code = finding_code(i)
            if code is None:
                continue
            first, first_code, n = by_version.get(i.recorded_version, (i, code, 0))
            by_version[i.recorded_version] = (first, first_code, n + 1)
        findings = [
            _finding(i, code, installation_count=n)
            for i, code, n in sorted(by_version.values(), key=lambda g: g[0].sort_key)
        ]
        if findings:
            out.append(
                AttentionItem(
                    item_type="software",
                    item_id=row.product_id,
                    display_name=row.display_name,
                    findings=findings,
                )
            )
    return out


# --- Overview tabs ---


def platforms_view(
    snap: ReportSnapshot, *, team_id: str | None, page: int, page_size: int
) -> PlatformsView:
    platforms = [p for p in snap.platforms if _team_ok(p.team_id, team_id)]
    pg, rows = paginate(platforms, page, page_size)
    attention = platform_attention(platforms)
    return PlatformsView(
        meta=meta(snap),
        platform_rollup=owner_rollup(platforms),
        installation_rollup=installation_rollup(i for p in platforms for i in p.installations),
        needs_attention=attention,
        where_to_focus=focus.platform_focus(
            platforms, attention, focus.all_work(snap.work_summaries)
        ),
        page=pg,
        rows=rows,
    )


def services_view(
    snap: ReportSnapshot, *, team_id: str | None, page: int, page_size: int
) -> ServicesView:
    services = [s for s in snap.services if _team_ok(s.team_id, team_id)]
    pg, rows = paginate(services, page, page_size)
    attention = service_attention(services)
    return ServicesView(
        meta=meta(snap),
        service_rollup=owner_rollup(services),
        installation_rollup=installation_rollup(
            i for s in services for inst in s.instances for i in inst.installations
        ),
        needs_attention=attention,
        where_to_focus=focus.service_focus(
            services, attention, focus.all_work(snap.work_summaries)
        ),
        page=pg,
        rows=rows,
    )


def software_rows(snap: ReportSnapshot, *, team_id: str | None) -> list[SoftwareRow]:
    """Every installation of each product; the row shows only the most-at-risk one."""
    usages: dict[str, list[SoftwareUsage]] = {}
    for p in snap.platforms:
        if not _team_ok(p.team_id, team_id):
            continue
        for i in p.installations:
            usages.setdefault(i.product_id, []).append(
                SoftwareUsage(
                    owner_type="platform",
                    owner_id=p.platform_id,
                    owner_display_name=p.display_name,
                    team_id=p.team_id,
                    installation=i,
                )
            )
    for s in snap.services:
        if not _team_ok(s.team_id, team_id):
            continue
        for inst in s.instances:
            for i in inst.installations:
                usages.setdefault(i.product_id, []).append(
                    SoftwareUsage(
                        owner_type="instance",
                        owner_id=inst.instance_id,
                        owner_display_name=inst.display_name,
                        service_id=s.service_id,
                        service_display_name=s.display_name,
                        team_id=s.team_id,
                        installation=i,
                    )
                )

    products = {p.product_id: p for p in snap.products}
    rows = []
    for product_id, items in usages.items():
        items.sort(key=lambda u: (u.installation.sort_key, u.owner_display_name.casefold()))
        product = products.get(product_id)
        name = product.display_name if product else items[0].installation.product_display_name
        rows.append(
            SoftwareRow(
                product_id=product_id,
                display_name=name,
                package_type=product.package_type if product else "software",
                installation_count=len(items),
                most_at_risk=items[0].installation,
                installations=items,
            )
        )
    rows.sort(key=lambda r: (*r.most_at_risk.sort_key[:4], r.display_name.casefold()))
    return rows


def software_view(
    snap: ReportSnapshot, *, team_id: str | None, page: int, page_size: int
) -> SoftwareView:
    rows = software_rows(snap, team_id=team_id)
    pg, page_rows = paginate(rows, page, page_size)
    return SoftwareView(
        meta=meta(snap),
        installation_rollup=installation_rollup(
            u.installation for r in rows for u in r.installations
        ),
        needs_attention=software_attention(rows),
        page=pg,
        rows=page_rows,
    )


# --- Service matrix ---


def service_matrix(snap: ReportSnapshot, *, team_id: str | None) -> ServiceMatrix:
    columns: dict[str, str] = {}
    services = []
    for s in sorted(snap.services, key=lambda s: s.display_name.casefold()):
        if not _team_ok(s.team_id, team_id):
            continue
        instances = []
        for inst in s.instances:
            cells: dict[str, EvaluatedInstallation] = {}
            for i in sorted(inst.installations, key=lambda i: i.sort_key):
                cells.setdefault(i.product_id, i)
                columns.setdefault(i.product_id, i.product_display_name)
            instances.append(
                MatrixInstance(
                    instance_id=inst.instance_id,
                    display_name=inst.display_name,
                    hosting_platform_id=inst.hosting_platform_id,
                    hosting_platform_name=inst.hosting_platform_name,
                    environments=inst.environments,
                    component_profile_id=inst.component_profile_id,
                    profile_shared_with=inst.profile_shared_with,
                    lifecycle_status=inst.lifecycle_status,
                    support_ends_band=inst.support_ends_band,
                    has_confirmed_update=inst.has_confirmed_update,
                    cells=cells,
                )
            )
        services.append(
            MatrixService(
                service_id=s.service_id,
                display_name=s.display_name,
                team_id=s.team_id,
                team_name=s.team_name,
                instances=instances,
            )
        )
    return ServiceMatrix(
        meta=meta(snap),
        columns=[
            MatrixColumn(product_id=pid, display_name=name)
            for pid, name in sorted(columns.items(), key=lambda c: c[1].casefold())
        ],
        services=services,
    )


# --- Completed work ---


def work_mix(summary: JiraWorkSummary | None) -> list[WorkMixEntry]:
    """Counts with integer percentages of the ticket total (facts only, D-14)."""
    s = summary
    counts = [
        (JiraWorkType.FEATURE, s.feature_count if s else 0),
        (JiraWorkType.MAINTENANCE, s.maintenance_count if s else 0),
        (JiraWorkType.UNPLANNED, s.unplanned_count if s else 0),
        ("unspecified", s.unspecified_count if s else 0),
    ]
    total = s.ticket_count if s else 0
    return [
        WorkMixEntry(work_type=wt, count=n, percent=round(100 * n / total) if total else 0)
        for wt, n in counts
    ]


def _work_row(
    record_type: str,
    record_id: str,
    name: str,
    team_id: str,
    summary: JiraWorkSummary | None,
    instances: list[CompletedWorkRow] | None = None,
) -> CompletedWorkRow:
    return CompletedWorkRow(
        record_type=record_type,  # type: ignore[arg-type]
        record_id=record_id,
        display_name=name,
        team_id=team_id,
        ticket_count=summary.ticket_count if summary else 0,
        shared_ticket_count=summary.shared_ticket_count if summary else 0,
        work_mix=work_mix(summary),
        participant_count=summary.participant_count if summary else 0,
        participants=summary.participants if summary else [],
        driver_counts=summary.driver_counts if summary else {},
        instances=instances or [],
    )


def _matches(row: CompletedWorkRow, q: str) -> bool:
    needle = q.strip().casefold()
    if not needle:
        return True
    hay = [row.display_name, row.record_id, *row.participants]
    for inst in row.instances:
        hay += [inst.display_name, inst.record_id]
    return any(needle in h.casefold() for h in hay)


_SORTS = {
    "most_tickets": lambda r: (-r.ticket_count, r.display_name.casefold()),
    "fewest_tickets": lambda r: (r.ticket_count, r.display_name.casefold()),
    "name": lambda r: (r.display_name.casefold(), r.record_id),
}


def completed_work(
    snap: ReportSnapshot,
    *,
    q: str = "",
    sort: CompletedWorkSort = "most_tickets",
    work_type: WorkFilter = WorkFilter.ALL,
    team_id: str | None = None,
) -> CompletedWorkView:
    summaries = {
        (s.boundary_type, s.boundary_id): s for s in snap.work_summaries.get(work_type, [])
    }
    rows = []
    for s in snap.services:
        if not _team_ok(s.team_id, team_id):
            continue
        instances = [
            _work_row(
                "instance",
                i.instance_id,
                i.display_name,
                s.team_id,
                summaries.get(("instance", i.instance_id)),
            )
            for i in s.instances
        ]
        rows.append(
            _work_row(
                "service",
                s.service_id,
                s.display_name,
                s.team_id,
                summaries.get(("service", s.service_id)),
                instances,
            )
        )
    for p in snap.platforms:
        if _team_ok(p.team_id, team_id):
            rows.append(
                _work_row(
                    "platform",
                    p.platform_id,
                    p.display_name,
                    p.team_id,
                    summaries.get(("platform", p.platform_id)),
                )
            )
    rows = sorted((r for r in rows if _matches(r, q)), key=_SORTS[sort])
    return CompletedWorkView(meta=meta(snap), work_type=work_type, sort=sort, rows=rows)
