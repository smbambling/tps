from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from tps.auth import CurrentUser, get_current_user
from tps.db.session import get_session
from tps.domain import assessments, gaps, home, priorities, read_dates, report
from tps.domain import upgrades as upgrades_domain
from tps.reporting import snapshot_builder
from tps.schemas.common import (
    LABELS,
    BusinessCriticality,
    CustomerFacing,
    FocusRule,
    PackageType,
    PlatformCategory,
    SummaryStatus,
    UpdateLine,
    WorkFilter,
)
from tps.schemas.report import (
    AssessmentRating,
    AssessmentSort,
    AssessmentsView,
    CompletedWorkSort,
    CompletedWorkView,
    FocusKind,
    HomeView,
    MissingDataView,
    PlatformDetail,
    PlatformsView,
    PrioritiesView,
    ProductDetail,
    RecordStatuses,
    RoadmapSort,
    ServiceDetail,
    ServicesView,
    SnapshotMeta,
    SoftwareView,
)
from tps.schemas.snapshot import ReportSnapshot
from tps.services import acceptances, evidence, jira, vulnerabilities

router = APIRouter(tags=["report"])
SessionDep = Annotated[Session, Depends(get_session)]
UserDep = Annotated[CurrentUser, Depends(get_current_user)]
TeamQ = Annotated[str | None, Query()]
PageQ = Annotated[int, Query(ge=1)]
PageSizeQ = Annotated[int, Query(ge=1, le=200)]
StatusQ = Annotated[SummaryStatus | None, Query()]
SearchQ = Annotated[str | None, Query(max_length=200)]
CriticalityQ = Annotated[BusinessCriticality | None, Query()]
SoftwareQ = Annotated[str | None, Query(max_length=200)]
UpdatesQ = Annotated[UpdateLine | None, Query()]


def _snapshot(session: SessionDep, user: UserDep) -> ReportSnapshot:
    # Reads may build a missing or out-of-date snapshot (a derived cache).
    return snapshot_builder.current(session, user)


SnapshotDep = Annotated[ReportSnapshot, Depends(_snapshot)]


@router.get("/report/status", response_model=SnapshotMeta)
def status(snap: SnapshotDep) -> SnapshotMeta:
    return report.meta(snap)


@router.post("/report/rebuild", response_model=SnapshotMeta)
def rebuild(session: SessionDep, current_user: UserDep) -> SnapshotMeta:
    snapshot_builder.rebuild(session, current_user)
    return report.meta(snapshot_builder.current(session, current_user))


@router.get("/report/overview/platforms", response_model=PlatformsView)
def overview_platforms(
    snap: SnapshotDep,
    team_id: TeamQ = None,
    page: PageQ = 1,
    page_size: PageSizeQ = report.DEFAULT_PAGE_SIZE,
    status: StatusQ = None,
    q: SearchQ = None,
    criticality: CriticalityQ = None,
    software: SoftwareQ = None,
    version: SoftwareQ = None,
    upgrades: bool = False,
    category: Annotated[PlatformCategory | None, Query()] = None,
    updates: UpdatesQ = None,
) -> PlatformsView:
    """`upgrades`: Upgrades due only (D-54), the records Priorities lists. `category`:
    platforms of one category only (D-65), such as images. `updates` (D-80): records with
    an update in the installed release line, or a newer release line."""
    return report.platforms_view(
        snap,
        team_id=team_id,
        page=page,
        page_size=page_size,
        status=status,
        q=q,
        criticality=criticality,
        software=report.software_filter(snap, software, version),
        due=upgrades_domain.is_record_due if upgrades else None,
        category=category,
        updates=updates,
    )


@router.get("/report/overview/services", response_model=ServicesView)
def overview_services(
    snap: SnapshotDep,
    team_id: TeamQ = None,
    page: PageQ = 1,
    page_size: PageSizeQ = report.DEFAULT_PAGE_SIZE,
    status: StatusQ = None,
    q: SearchQ = None,
    criticality: CriticalityQ = None,
    software: SoftwareQ = None,
    version: SoftwareQ = None,
    upgrades: bool = False,
    updates: UpdatesQ = None,
    customer_facing: Annotated[CustomerFacing | None, Query()] = None,
) -> ServicesView:
    """`upgrades`: Upgrades due only (D-54), the records Priorities lists. `updates`
    (D-80): records with an update in the installed release line, or a newer one.
    `customer_facing`: services marked Yes, No or Not assessed (rows only)."""
    return report.services_view(
        snap,
        team_id=team_id,
        page=page,
        page_size=page_size,
        status=status,
        q=q,
        criticality=criticality,
        software=report.software_filter(snap, software, version),
        due=upgrades_domain.is_record_due if upgrades else None,
        updates=updates,
        customer_facing=customer_facing,
    )


@router.get("/report/overview/software", response_model=SoftwareView)
def overview_software(
    snap: SnapshotDep,
    team_id: TeamQ = None,
    page: PageQ = 1,
    page_size: PageSizeQ = report.DEFAULT_PAGE_SIZE,
    status: StatusQ = None,
    q: SearchQ = None,
    upgrades: bool = False,
    updates: UpdatesQ = None,
    kind: Annotated[PackageType | None, Query()] = None,
) -> SoftwareView:
    """`upgrades`: Upgrades due only (D-53): every version that needs upgrade work.
    `updates` (D-80): only the installations with an update in that line; `kind`: products
    of one kind (software, Helm charts, container images)."""
    return report.software_view(
        snap,
        team_id=team_id,
        page=page,
        page_size=page_size,
        status=status,
        q=q,
        due=upgrades_domain.is_due if upgrades else None,
        updates=updates,
        kind=kind,
    )


@router.get("/report/home", response_model=HomeView)
def home_page(session: SessionDep, snap: SnapshotDep, team_id: TeamQ = None) -> HomeView:
    """Summary (D-53); D-91: the exposure panels' CVE counts, computed when read."""
    vulns = vulnerabilities.stored(session, snap)
    dates = read_dates.read_dates(
        evidence_run=evidence.last_run(session),
        vulns=vulns,
        jira_imported_at=jira.last_imported_at(session),
        build_warnings=snap.build_warnings,
    )
    return home.home_view(snap, team_id=team_id, vulns=vulns, read=dates)


@router.get("/report/priorities", response_model=PrioritiesView)
def priorities_page(
    session: SessionDep,
    snap: SnapshotDep,
    team_id: TeamQ = None,
    focus_page: PageQ = 1,
    focus_expanded: bool = False,
    focus_page_size: PageSizeQ = priorities.FOCUS_PAGE_SIZE,
    focus_kind: FocusKind = "all",
    focus_q: Annotated[str, Query(max_length=200)] = "",
    focus_rule: FocusRule | None = None,
    roadmap_quarters: Annotated[str, Query(max_length=200)] = "",
    roadmap_sort: RoadmapSort = "default",
    focus_exploited: bool = False,
) -> PrioritiesView:
    """Priorities (D-53): data gaps, Support roadmap, Where to focus, Upgrades due.
    `focus_q` / `focus_rule` narrow Where to focus (D-61), `focus_exploited` to records with
    a KEV CVE In NVD's range on their own software (D-91 §4, with the CVE counts computed
    when read); `roadmap_quarters` (comma-separated column keys, unknown ones ignored) and
    `roadmap_sort` the Support roadmap (D-62). `focus_page_size` (10, 25 or 50, else 10) pages
    Where to focus once expanded (D-99). D-96: each row's risk acceptances and the
    Accepted risk panel (team only), which never change a row's place or counts."""
    return priorities.priorities_view(
        snap,
        team_id=team_id,
        focus_page=focus_page,
        focus_expanded=focus_expanded,
        focus_page_size=focus_page_size,
        focus_kind=focus_kind,
        focus_q=focus_q,
        focus_rule=focus_rule,
        roadmap_quarters=[k for k in roadmap_quarters.split(",") if k.strip()],
        roadmap_sort=roadmap_sort,
        focus_exploited=focus_exploited,
        vulns=vulnerabilities.stored(session, snap),
        accepted=acceptances.all_stored(session),
    )


def _found[T](value: T | None, what: str, record_id: str) -> T:
    if value is None:
        raise HTTPException(404, f"{what} {record_id} not found")
    return value


@router.get("/report/platforms/{platform_id}", response_model=PlatformDetail)
def platform_detail(snap: SnapshotDep, platform_id: str) -> PlatformDetail:
    return _found(report.platform_detail(snap, platform_id), "platform", platform_id)


@router.get("/report/services/{service_id}", response_model=ServiceDetail)
def service_detail(snap: SnapshotDep, service_id: str) -> ServiceDetail:
    return _found(report.service_detail(snap, service_id), "service", service_id)


@router.get("/report/products/{product_id}", response_model=ProductDetail)
def product_detail(snap: SnapshotDep, product_id: str) -> ProductDetail:
    return _found(report.product_detail(snap, product_id), "product", product_id)


@router.get("/report/inventory-status", response_model=RecordStatuses)
def inventory_status(snap: SnapshotDep) -> RecordStatuses:
    return report.record_statuses(snap)


@router.get("/report/completed-work", response_model=CompletedWorkView)
def completed_work(
    snap: SnapshotDep,
    q: Annotated[str, Query(max_length=200)] = "",
    sort: CompletedWorkSort = "most_tickets",
    work_type: WorkFilter = WorkFilter.ALL,
    team_id: TeamQ = None,
    kind: FocusKind = "all",
) -> CompletedWorkView:
    """`kind` narrows the table only, as the search does."""
    return report.completed_work(
        snap, q=q, sort=sort, work_type=work_type, team_id=team_id, kind=kind
    )


@router.get("/report/assessments", response_model=AssessmentsView)
def assessments_page(
    snap: SnapshotDep,
    team_id: TeamQ = None,
    kind: FocusKind = "all",
    criticality: CriticalityQ = None,
    q: Annotated[str, Query(max_length=200)] = "",
    rating: Annotated[AssessmentRating | None, Query()] = None,
    level: Annotated[str | None, Query(max_length=40)] = None,
    sort: AssessmentSort = "default",
    page: PageQ = 1,
    page_size: PageSizeQ = report.DEFAULT_PAGE_SIZE,
) -> AssessmentsView:
    """D-82: Coverage counts and the Records table. `rating` and `level` go together
    (Records filtered to "Observability: None"); a level outside the rating's scale is 422."""
    if (rating is None) != (level is None) or (
        rating is not None and level not in assessments.level_names(rating)
    ):
        raise HTTPException(422, "Give rating and level together, a level of that rating.")
    return assessments.assessments_view(
        snap,
        team_id=team_id,
        kind=kind,
        criticality=criticality,
        q=q,
        rating=rating,
        level=level,
        sort=sort,
        page=page,
        page_size=page_size,
    )


@router.get("/report/missing-data", response_model=MissingDataView)
def missing_data(session: SessionDep, snap: SnapshotDep, q: SearchQ = None) -> MissingDataView:
    """D-48: what the report lacks, from the snapshot so the counts match the report; D-92 §2:
    with the evidence the last refresh did not update."""
    return gaps.missing_data_view(snap, q=q, kept=evidence.kept(session))


@router.get("/labels")
def labels() -> dict[str, dict[str, str]]:
    return {enum.__name__: dict(values) for enum, values in LABELS.items()}
