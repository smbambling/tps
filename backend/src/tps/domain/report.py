"""Report views over a snapshot (pure): team filter, rollups, Needs attention,
Software rows, Service matrix, Completed work, pagination."""

from collections.abc import Callable, Iterable, Sequence
from typing import Any, Literal, NamedTuple

from tps.domain import evaluate, focus, policy
from tps.schemas.common import (
    CurrencyBand,
    FindingCode,
    JiraWorkType,
    LifecycleStatus,
    SummaryStatus,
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
    FocusItem,
    HomeView,
    HostedInstance,
    MatrixInstance,
    MatrixService,
    Page,
    PlatformDetail,
    PlatformsView,
    ProductDetail,
    RecordStatus,
    RecordStatuses,
    ServiceDetail,
    ServiceMatrix,
    ServicesView,
    SnapshotMeta,
    SoftwareRow,
    SoftwareUsage,
    SoftwareView,
    SummaryCard,
    SummaryPart,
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
HOME_FOCUS_PAGE_SIZE = 10

RecordKind = Literal["platform", "service"]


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


def matches(q: str | None, *texts: str) -> bool:
    """Overview search: case-insensitive substring on names and IDs (no ranking)."""
    needle = (q or "").strip().casefold()
    return not needle or any(needle in t.casefold() for t in texts)


def _installation_texts(installations: Iterable[EvaluatedInstallation]) -> list[str]:
    return [t for i in installations for t in (i.product_display_name, i.product_id)]


def platform_texts(p: EvaluatedPlatform) -> list[str]:
    return [p.display_name, p.platform_id, p.team_name, *_installation_texts(p.installations)]


def service_texts(s: EvaluatedService) -> list[str]:
    texts = [s.display_name, s.service_id, s.team_name]
    for i in s.instances:
        texts += [i.display_name, i.instance_id, i.hosting_platform_name]
        texts += _installation_texts(i.installations)
    return texts


def software_texts(r: SoftwareRow) -> list[str]:
    texts = [r.display_name, r.product_id]
    for u in r.installations:
        texts += [u.owner_display_name, u.owner_id, u.service_display_name or ""]
    return texts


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


# --- Summary cards and the status filter (D-30) ---

SUMMARY_NAMES = 3
_BAND_STATUS = {
    SummaryStatus.RED: SupportEndsBand.RED,
    SummaryStatus.AMBER: SupportEndsBand.AMBER,
    SummaryStatus.GRAY: SupportEndsBand.GRAY,
}


class StatusRecord(NamedTuple):
    """What a summary card needs from one report record."""

    kind: Literal["platform", "service", "software"]
    name: str
    band: SupportEndsBand
    has_update: bool


def has_status(rec: StatusRecord, status: SummaryStatus) -> bool:
    if status is SummaryStatus.UPDATE:
        return rec.has_update
    return rec.band == _BAND_STATUS[status]


def platform_record(p: EvaluatedPlatform) -> StatusRecord:
    return StatusRecord("platform", p.display_name, p.support_ends_band, p.has_confirmed_update)


def service_record(s: EvaluatedService) -> StatusRecord:
    return StatusRecord("service", s.display_name, s.support_ends_band, s.has_confirmed_update)


def software_record(r: SoftwareRow) -> StatusRecord:
    """A product counts by its most-at-risk installation; an update by any installation."""
    return StatusRecord(
        "software",
        r.display_name,
        r.most_at_risk.support_ends_band,
        any(u.installation.currency_band == CurrencyBand.AMBER for u in r.installations),
    )


def summary_cards(records: Sequence[StatusRecord]) -> list[SummaryCard]:
    """One card per status (EOL, Ends soon, Updates available, Unknown), in report order.

    A record with an update also counts under its band, so cards can overlap; each
    card's share is of all records.
    """
    cards: list[SummaryCard] = []
    for status in (
        SummaryStatus.RED,
        SummaryStatus.AMBER,
        SummaryStatus.UPDATE,
        SummaryStatus.GRAY,
    ):
        hits = [r for r in records if has_status(r, status)]
        kinds: dict[Literal["platform", "service", "software"], int] = {}
        for r in hits:
            kinds[r.kind] = kinds.get(r.kind, 0) + 1
        cards.append(
            SummaryCard(
                status=status,
                count=len(hits),
                total=len(records),
                names=[r.name for r in hits[:SUMMARY_NAMES]],
                more=max(0, len(hits) - SUMMARY_NAMES),
                parts=[SummaryPart(kind=k, count=n) for k, n in kinds.items()],
            )
        )
    return cards


def filter_status[T](
    rows: Sequence[T], records: Sequence[StatusRecord], status: SummaryStatus | None
) -> list[T]:
    if status is None:
        return list(rows)
    return [row for row, rec in zip(rows, records, strict=True) if has_status(rec, status)]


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
    out: list[AttentionItem] = []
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
    out: list[AttentionItem] = []
    for s in sorted(services, key=lambda s: s.sort_key):
        grouped: dict[
            tuple[str, ...], tuple[EvaluatedInstallation, FindingCode, list[str], list[str]]
        ] = {}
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
                entry = grouped.setdefault(key, (i, code, [], []))
                entry[2].append(inst.instance_id)
                entry[3].append(inst.display_name)
        findings = [
            _finding(i, code, instance_ids=ids, instance_names=names)
            for i, code, ids, names in sorted(grouped.values(), key=lambda g: g[0].sort_key)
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
    out: list[AttentionItem] = []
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
    snap: ReportSnapshot,
    *,
    team_id: str | None,
    page: int,
    page_size: int,
    status: SummaryStatus | None = None,
    q: str | None = None,
) -> PlatformsView:
    platforms = [p for p in snap.platforms if _team_ok(p.team_id, team_id)]
    records = [platform_record(p) for p in platforms]
    shown = [p for p in filter_status(platforms, records, status) if matches(q, *platform_texts(p))]
    pg, rows = paginate(shown, page, page_size)
    lists = attention_lists(snap, team_id=team_id, kind="platform")
    return PlatformsView(
        meta=meta(snap),
        summary=summary_cards(records),
        status=status,
        platform_rollup=owner_rollup(platforms),
        installation_rollup=installation_rollup(i for p in platforms for i in p.installations),
        needs_attention_count=lists.finding_count,
        focus_count=lists.focus_count(show_all=False),
        page=pg,
        rows=rows,
    )


def services_view(
    snap: ReportSnapshot,
    *,
    team_id: str | None,
    page: int,
    page_size: int,
    status: SummaryStatus | None = None,
    q: str | None = None,
) -> ServicesView:
    services = [s for s in snap.services if _team_ok(s.team_id, team_id)]
    records = [service_record(s) for s in services]
    shown = [s for s in filter_status(services, records, status) if matches(q, *service_texts(s))]
    pg, rows = paginate(shown, page, page_size)
    lists = attention_lists(snap, team_id=team_id, kind="service")
    return ServicesView(
        meta=meta(snap),
        summary=summary_cards(records),
        status=status,
        service_rollup=owner_rollup(services),
        installation_rollup=installation_rollup(
            i for s in services for inst in s.instances for i in inst.installations
        ),
        needs_attention_count=lists.finding_count,
        focus_count=lists.focus_count(show_all=False),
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
    rows: list[SoftwareRow] = []
    for product_id, items in usages.items():
        items.sort(key=lambda u: (u.installation.sort_key, u.owner_display_name.casefold()))
        product = products.get(product_id)
        name = product.display_name if product else items[0].installation.product_display_name
        rows.append(
            SoftwareRow(
                product_id=product_id,
                display_name=name,
                package_type=product.package_type if product else "software",
                has_source=bool(product and product.has_source),
                chart_deprecated=bool(product and product.chart_deprecated),
                chart_page_url=product.chart_page_url if product else None,
                newest_line_policy_url=product.newest_line_policy_url if product else None,
                installation_count=len(items),
                most_at_risk=items[0].installation,
                installations=items,
            )
        )
    rows.sort(key=lambda r: (*r.most_at_risk.sort_key[:4], r.display_name.casefold()))
    return rows


def software_view(
    snap: ReportSnapshot,
    *,
    team_id: str | None,
    page: int,
    page_size: int,
    status: SummaryStatus | None = None,
    q: str | None = None,
) -> SoftwareView:
    rows = software_rows(snap, team_id=team_id)
    records = [software_record(r) for r in rows]
    shown = [r for r in filter_status(rows, records, status) if matches(q, *software_texts(r))]
    pg, page_rows = paginate(shown, page, page_size)
    # D-41: the way back links to Home with kind All, so the counts are Home's for all kinds.
    lists = attention_lists(snap, team_id=team_id, kind=None)
    return SoftwareView(
        meta=meta(snap),
        summary=summary_cards(records),
        status=status,
        installation_rollup=installation_rollup(
            u.installation for r in rows for u in r.installations
        ),
        needs_attention_count=lists.finding_count,
        focus_count=lists.focus_count(show_all=False),
        page=pg,
        rows=page_rows,
    )


# --- Service matrix ---


def service_matrix(snap: ReportSnapshot, *, team_id: str | None) -> ServiceMatrix:
    """Services × status: each instance's own status, its software rollup, and the
    most-at-risk installation of each product (no product columns, M11)."""
    services: list[MatrixService] = []
    for s in sorted(snap.services, key=lambda s: s.display_name.casefold()):
        if not _team_ok(s.team_id, team_id):
            continue
        instances: list[MatrixInstance] = []
        for inst in s.instances:
            software: dict[str, EvaluatedInstallation] = {}
            for i in sorted(inst.installations, key=lambda i: i.sort_key):
                software.setdefault(i.product_id, i)
            instances.append(
                MatrixInstance(
                    instance_id=inst.instance_id,
                    display_name=inst.display_name,
                    hosting_platform_id=inst.hosting_platform_id,
                    hosting_platform_name=inst.hosting_platform_name,
                    environment=inst.environment,
                    component_profile_id=inst.component_profile_id,
                    profile_shared_with=inst.profile_shared_with,
                    lifecycle_status=inst.lifecycle_status,
                    support_ends_band=inst.support_ends_band,
                    has_confirmed_update=inst.has_confirmed_update,
                    rollup=installation_rollup(software.values()),
                    updates=evaluate.update_items(software.values()),
                    software=list(software.values()),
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
    return ServiceMatrix(meta=meta(snap), services=services)


# --- Inventory status (M11) ---


def _record_status(r: EvaluatedPlatform | EvaluatedService) -> RecordStatus:
    return RecordStatus(
        lifecycle_status=r.lifecycle_status,
        support_ends_band=r.support_ends_band,
        earliest_support_end_date=r.earliest_support_end_date,
        has_confirmed_update=r.has_confirmed_update,
    )


def record_statuses(snap: ReportSnapshot) -> RecordStatuses:
    return RecordStatuses(
        meta=meta(snap),
        platforms={p.platform_id: _record_status(p) for p in snap.platforms},
        services={s.service_id: _record_status(s) for s in snap.services},
    )


# --- Completed work ---


def work_mix(summary: JiraWorkSummary | None) -> list[WorkMixEntry]:
    """Counts with integer percentages of the ticket total (facts only, D-14)."""
    s = summary
    counts: list[tuple[JiraWorkType | Literal["unspecified"], int]] = [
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
    record_type: Literal["service", "instance", "platform"],
    record_id: str,
    name: str,
    team_id: str,
    summary: JiraWorkSummary | None,
    instances: list[CompletedWorkRow] | None = None,
) -> CompletedWorkRow:
    return CompletedWorkRow(
        record_type=record_type,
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


_SORTS: dict[CompletedWorkSort, Callable[[CompletedWorkRow], tuple[Any, ...]]] = {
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
    rows: list[CompletedWorkRow] = []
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


# --- Home (D-29, D-41) ---


class AttentionLists(NamedTuple):
    """Home's two lists for one team and record kind; Overview counts come from here too."""

    platforms: list[EvaluatedPlatform]
    services: list[EvaluatedService]
    needs_attention: list[AttentionItem]
    where_to_focus: list[FocusItem]

    @property
    def finding_count(self) -> int:
        return sum(len(a.findings) for a in self.needs_attention)

    def focus_count(self, *, show_all: bool) -> int:
        return sum(len(i.suggestions) for i in focus.shown(self.where_to_focus, show_all=show_all))


def attention_lists(
    snap: ReportSnapshot, *, team_id: str | None, kind: RecordKind | None
) -> AttentionLists:
    platforms = [
        p for p in snap.platforms if kind in (None, "platform") and _team_ok(p.team_id, team_id)
    ]
    services = [
        s for s in snap.services if kind in (None, "service") and _team_ok(s.team_id, team_id)
    ]
    p_attention = platform_attention(platforms)
    s_attention = service_attention(services)
    work = focus.all_work(snap.work_summaries)
    return AttentionLists(
        platforms=platforms,
        services=services,
        needs_attention=p_attention + s_attention,
        where_to_focus=focus.focus(
            focus.platform_inputs(platforms, p_attention, work)
            + focus.service_inputs(services, s_attention, work)
        ),
    )


def home_view(
    snap: ReportSnapshot,
    *,
    team_id: str | None,
    kind: RecordKind | None = None,
    focus_page: int = 1,
    focus_all: bool = False,
) -> HomeView:
    lists = attention_lists(snap, team_id=team_id, kind=kind)
    platforms, services = lists.platforms, lists.services
    shown = focus.shown(lists.where_to_focus, show_all=focus_all)
    last = max(1, -(-len(shown) // HOME_FOCUS_PAGE_SIZE))
    pg, focus_rows = paginate(shown, min(focus_page, last), HOME_FOCUS_PAGE_SIZE)
    return HomeView(
        meta=meta(snap),
        kind=kind,
        summary=summary_cards(
            [platform_record(p) for p in platforms] + [service_record(s) for s in services]
        ),
        platform_rollup=owner_rollup(platforms),
        service_rollup=owner_rollup(services),
        installation_rollup=installation_rollup(
            [i for p in platforms for i in p.installations]
            + [i for s in services for inst in s.instances for i in inst.installations]
        ),
        focus_all=focus_all,
        focus_count=sum(len(i.suggestions) for i in shown),
        focus_page=pg,
        where_to_focus=focus_rows,
        needs_attention_count=lists.finding_count,
        needs_attention=lists.needs_attention,
    )


# --- Record detail pages (D-29) ---


def platform_detail(snap: ReportSnapshot, platform_id: str) -> PlatformDetail | None:
    p = next((p for p in snap.platforms if p.platform_id == platform_id), None)
    if p is None:
        return None
    work = focus.all_work(snap.work_summaries)
    attention = platform_attention([p])
    focus_items = focus.platform_focus([p], attention, work)
    hosted = [
        HostedInstance(
            service_id=s.service_id,
            service_display_name=s.display_name,
            instance_id=i.instance_id,
            instance_display_name=i.display_name,
            lifecycle_status=i.lifecycle_status,
            support_ends_band=i.support_ends_band,
        )
        for s in sorted(snap.services, key=lambda s: s.display_name.casefold())
        for i in s.instances
        if i.hosting_platform_id == platform_id
    ]
    return PlatformDetail(
        meta=meta(snap),
        platform=p,
        findings=attention[0].findings if attention else [],
        focus=focus_items[0].suggestions if focus_items else [],
        work=_work_row(
            "platform",
            p.platform_id,
            p.display_name,
            p.team_id,
            work.get(("platform", p.platform_id)),
        ),
        hosted=hosted,
    )


def service_detail(snap: ReportSnapshot, service_id: str) -> ServiceDetail | None:
    s = next((s for s in snap.services if s.service_id == service_id), None)
    if s is None:
        return None
    work = focus.all_work(snap.work_summaries)
    attention = service_attention([s])
    focus_items = focus.service_focus([s], attention, work)
    instances = [
        _work_row(
            "instance",
            i.instance_id,
            i.display_name,
            s.team_id,
            work.get(("instance", i.instance_id)),
        )
        for i in s.instances
    ]
    return ServiceDetail(
        meta=meta(snap),
        service=s,
        findings=attention[0].findings if attention else [],
        focus=focus_items[0].suggestions if focus_items else [],
        work=_work_row(
            "service",
            s.service_id,
            s.display_name,
            s.team_id,
            work.get(("service", s.service_id)),
            instances,
        ),
    )


def product_detail(snap: ReportSnapshot, product_id: str) -> ProductDetail | None:
    row = next((r for r in software_rows(snap, team_id=None) if r.product_id == product_id), None)
    if row is None:
        return None
    attention = software_attention([row])
    return ProductDetail(
        meta=meta(snap), product=row, findings=attention[0].findings if attention else []
    )
