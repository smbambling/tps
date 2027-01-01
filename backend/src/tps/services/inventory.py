"""ORM ↔ schema mapping and read queries for the inventory aggregates."""

from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Select, select
from sqlalchemy.orm import Session, selectinload

from tps.auth import CurrentUser
from tps.db.models import (
    ChartInstallationRow,
    ComponentProfileRow,
    ImageBuildRow,
    PlatformRow,
    RiskAcceptanceRow,
    ServiceInstanceRow,
    ServiceRow,
    SoftwareInstallationRow,
    SoftwareProductRow,
    TeamRow,
)
from tps.domain import builds, chart_versions, helm, ids, image_contents
from tps.domain.changes import ChangeContext
from tps.schemas.changesets import TargetType
from tps.schemas.common import (
    AuditMeta,
    CustomerFacing,
    EvidenceValidity,
    ImageSource,
    LifecycleStatus,
    PackageType,
    PlatformCategory,
    PlatformModel,
    VersionProvenance,
)
from tps.schemas.inventory import (
    UNASSIGNED_TEAM_ID,
    BuildRef,
    BuildSoftware,
    BuildStage,
    ChartImageOverride,
    ChartInstallation,
    ChartVersion,
    ComponentProfile,
    ImageBuild,
    ManualLifecycleEntry,
    OperationalAssessment,
    Platform,
    PlatformDraft,
    RuntimeDependency,
    Service,
    ServiceDraft,
    ServiceInstance,
    SetContainer,
    SoftwareInstallation,
    SoftwareProduct,
    SoftwareProductDraft,
    Team,
    TeamDraft,
)
from tps.services import environments
from tps.services.errors import NotFound

Root = TeamRow | SoftwareProductRow | PlatformRow | ServiceRow

ROW_TYPES: dict[TargetType, type[Root]] = {
    "team": TeamRow,
    "software_product": SoftwareProductRow,
    "platform": PlatformRow,
    "service": ServiceRow,
}

_LOAD = {
    "software_product": [selectinload(SoftwareProductRow.builds)],
    "platform": [selectinload(PlatformRow.installations)],
    "service": [
        selectinload(ServiceRow.component_profiles).selectinload(ComponentProfileRow.installations),
        selectinload(ServiceRow.component_profiles).selectinload(
            ComponentProfileRow.chart_installations
        ),
        selectinload(ServiceRow.instances),
    ],
}


# --- Row → schema ---


def _meta(row: Root) -> AuditMeta:
    return AuditMeta(
        revision=row.revision,
        created_by=row.created_by,
        created_at=row.created_at,
        updated_by=row.updated_by,
        updated_at=row.updated_at,
    )


def _installation(row: SoftwareInstallationRow) -> SoftwareInstallation:
    return SoftwareInstallation(
        installation_id=row.installation_id,
        product_id=row.product_id,
        recorded_version=row.recorded_version,
        provenance=VersionProvenance(row.provenance),
        evidence_validity=EvidenceValidity(row.evidence_validity),
        owner_chart_installation_id=row.owner_chart_installation_id,
        chart_context=row.chart_context,
        is_os_layer=row.is_os_layer,
        recorded_lifecycle_phase=(
            LifecycleStatus(row.recorded_lifecycle_phase) if row.recorded_lifecycle_phase else None
        ),
        runtime_dependencies=[
            RuntimeDependency.model_validate(d) for d in row.runtime_dependencies
        ],
        assessment=OperationalAssessment.model_validate(row.assessment),
    )


def team_schema(row: TeamRow) -> Team:
    return Team(team_id=row.team_id, display_name=row.display_name, meta=_meta(row))


def product_schema(row: SoftwareProductRow) -> SoftwareProduct:
    return SoftwareProduct(
        product_id=row.product_id,
        display_name=row.display_name,
        purpose=row.purpose,
        package_type=PackageType(row.package_type),
        lifecycle_source=row.lifecycle_source,
        release_source=row.release_source,
        extended_support_purchased=row.extended_support_purchased,
        old_lines_maintained=row.old_lines_maintained,
        newest_line_only=row.newest_line_only,
        newest_line_policy_url=row.newest_line_policy_url,
        orchestration=row.orchestration,
        operating_system=row.operating_system,
        manual_lifecycle=[ManualLifecycleEntry.model_validate(e) for e in row.manual_lifecycle],
        chart_repo_url=row.chart_repo_url,
        chart_name=row.chart_name,
        image_repository=row.image_repository,
        nvd_cpe=row.nvd_cpe,
        image_source=ImageSource(row.image_source),
        builds=[_build(b) for b in row.builds],
        chart_versions=[ChartVersion.model_validate(v) for v in row.chart_versions],
        version_variables=dict(row.version_variables or {}),
        candidate_product_ids=row.candidate_product_ids,
        meta=_meta(row),
    )


def _build(row: ImageBuildRow) -> ImageBuild:
    return ImageBuild(
        tag=row.tag,
        contents=[BuildSoftware.model_validate(c) for c in row.contents],
        base_build=BuildRef.model_validate(row.base_build) if row.base_build else None,
        added_software=[BuildSoftware.model_validate(c) for c in row.added_software],
        build_stages=[BuildStage.model_validate(s) for s in row.build_stages],
        build_date=row.build_date,
        digest=row.digest,
    )


def platform_schema(row: PlatformRow) -> Platform:
    return Platform(
        platform_id=row.platform_id,
        display_name=row.display_name,
        category=PlatformCategory(row.category),
        platform_model=PlatformModel(row.platform_model),
        team_id=row.team_id or UNASSIGNED_TEAM_ID,
        jira_component=row.jira_component,
        installations=[_installation(i) for i in row.installations],
        assessment=OperationalAssessment.model_validate(row.assessment),
        meta=_meta(row),
    )


def service_schema(row: ServiceRow) -> Service:
    return Service(
        service_id=row.service_id,
        display_name=row.display_name,
        team_id=row.team_id or UNASSIGNED_TEAM_ID,
        jira_component=row.jira_component,
        customer_facing=CustomerFacing(row.customer_facing),
        component_profiles=[
            ComponentProfile(
                profile_id=p.profile_id,
                display_name=p.display_name,
                containers=[SetContainer.model_validate(c) for c in p.containers],
                installations=[_installation(i) for i in p.installations],
                chart_installations=[
                    ChartInstallation(
                        chart_installation_id=c.chart_installation_id,
                        product_id=c.product_id,
                        chart_version=c.chart_version,
                        release_name=c.release_name,
                        namespace=c.namespace,
                        repo_url_override=c.repo_url_override,
                        image_builds={
                            name: ChartImageOverride.model_validate(o)
                            for name, o in c.image_builds.items()
                        },
                    )
                    for c in p.chart_installations
                ],
            )
            for p in row.component_profiles
        ],
        instances=[
            ServiceInstance(
                instance_id=i.instance_id,
                display_name=i.display_name,
                hosting_platform_id=i.hosting_platform_id,
                component_profile_id=i.component_profile_id,
                environment=i.environment,
                container_builds=dict(i.container_builds),
            )
            for i in row.instances
        ],
        assessment=OperationalAssessment.model_validate(row.assessment),
        meta=_meta(row),
    )


SCHEMA: dict[TargetType, Callable[[Any], Team | SoftwareProduct | Platform | Service]] = {
    "team": team_schema,
    "software_product": product_schema,
    "platform": platform_schema,
    "service": service_schema,
}


# --- Reads ---


def load_row(
    session: Session, target_type: TargetType, target_id: str, *, for_update: bool = False
) -> Root | None:
    row_type = ROW_TYPES[target_type]
    stmt = select(row_type).where(_pk(row_type) == target_id).options(*_LOAD.get(target_type, []))
    if for_update:
        stmt = stmt.with_for_update(of=row_type)
    return session.scalars(stmt).one_or_none()


def _pk(row_type: type[Root]) -> Any:
    return row_type.__mapper__.primary_key[0]


def list_records(session: Session, target_type: TargetType) -> list[Any]:
    row_type = ROW_TYPES[target_type]
    stmt = select(row_type).options(*_LOAD.get(target_type, [])).order_by(_pk(row_type))
    return [SCHEMA[target_type](r) for r in session.scalars(stmt)]


def get_record(session: Session, target_type: TargetType, target_id: str) -> Any:
    row = load_row(session, target_type, target_id)
    if row is None:
        raise NotFound(f"{target_type} {target_id} not found")
    return SCHEMA[target_type](row)


def build_context(
    session: Session, target_type: TargetType, target_id: str, *, target_exists: bool
) -> ChangeContext:
    """Everything the domain rules need to know about records other than the target."""
    other_service = target_id if target_type == "service" else None

    def foreign(stmt: Select[str, str]) -> frozenset[str]:
        return frozenset(r[0] for r in session.execute(stmt) if r[1] != other_service)

    hosted: dict[str, list[str]] = {}
    for inst_id, platform_id in session.execute(
        select(ServiceInstanceRow.instance_id, ServiceInstanceRow.hosting_platform_id)
    ):
        hosted.setdefault(platform_id, []).append(inst_id)

    usage: dict[str, set[str]] = {}
    for row in session.execute(
        select(
            SoftwareInstallationRow.product_id,
            SoftwareInstallationRow.runtime_dependencies,
            SoftwareInstallationRow.platform_id,
            ComponentProfileRow.service_id,
        ).outerjoin(
            ComponentProfileRow,
            SoftwareInstallationRow.profile_id == ComponentProfileRow.profile_id,
        )
    ):
        owner = row.platform_id or row.service_id
        for product_id in [row.product_id, *(d["product_id"] for d in row.runtime_dependencies)]:
            usage.setdefault(product_id, set()).add(owner)
    for product_id, service_id in session.execute(
        select(ChartInstallationRow.product_id, ComponentProfileRow.service_id).join(
            ComponentProfileRow
        )
    ):
        usage.setdefault(product_id, set()).add(service_id)

    # D-74: each container's image is in use by its service; each build by the services
    # running it (a container's default build, or an instance's own). D-86: by reference as
    # written, so the preview resolves it before and after an image's save.
    build_users: dict[builds.Key, set[str]] = {}
    defaults: dict[str, dict[str, builds.Key]] = {}  # set → container name → default build
    for profile_id, service_id, containers in session.execute(
        select(
            ComponentProfileRow.profile_id,
            ComponentProfileRow.service_id,
            ComponentProfileRow.containers,
        )
    ):
        for c in containers:
            ref = SetContainer.model_validate(c)
            usage.setdefault(ref.image.product_id, set()).add(service_id)
            defaults.setdefault(profile_id, {})[ref.name] = builds.ref_key(ref.image)
            if service_id != other_service:
                build_users.setdefault(builds.ref_key(ref.image), set()).add(service_id)
    for profile_id, service_id, own in session.execute(
        select(
            ServiceInstanceRow.component_profile_id,
            ServiceInstanceRow.service_id,
            ServiceInstanceRow.container_builds,
        )
    ):
        if service_id == other_service:
            continue
        for name, tag in own.items():
            default = defaults.get(profile_id, {}).get(name)
            if default is not None and tag.strip():
                build_users.setdefault(_own_ref(default[0], tag), set()).add(service_id)

    # D-76: each build a chart deploys: its catalog version's images, or the service's own.
    chart_cat = chart_catalog(session)
    version_users: dict[tuple[str, str], set[str]] = {}
    for product_id, version, own, service_id in session.execute(
        select(
            ChartInstallationRow.product_id,
            ChartInstallationRow.chart_version,
            ChartInstallationRow.image_builds,
            ComponentProfileRow.service_id,
        ).join(ComponentProfileRow)
    ):
        if service_id == other_service:
            continue
        version_users.setdefault((product_id, version.strip()), set()).add(service_id)
        cv = chart_cat.version(product_id, version)
        for i in cv.images if cv else []:
            o = own.get(i.name) or {}
            tag = (o.get("tag") or "").strip()
            k = _own_ref(i.build.product_id, tag) if tag else builds.ref_key(i.build)
            build_users.setdefault(k, set()).add(service_id)

    # D-74: other services' Helm releases, on each instance's hosting platform.
    helm_releases = [
        helm.Release(platform_id, release.strip(), namespace.strip(), service_id)
        for platform_id, release, namespace, service_id in session.execute(
            select(
                ServiceInstanceRow.hosting_platform_id,
                ChartInstallationRow.release_name,
                ChartInstallationRow.namespace,
                ServiceInstanceRow.service_id,
            ).join(
                ChartInstallationRow,
                ChartInstallationRow.profile_id == ServiceInstanceRow.component_profile_id,
            )
        )
        if service_id != other_service
    ]

    team_usage: dict[str, list[str]] = {}
    for model, pk in ((PlatformRow, PlatformRow.platform_id), (ServiceRow, ServiceRow.service_id)):
        for team_id, record_id in session.execute(
            select(model.team_id, pk).where(model.team_id.is_not(None)).order_by(pk)
        ):
            if team_id is None:
                continue
            team_usage.setdefault(team_id, []).append(record_id)

    return ChangeContext(
        team_ids=frozenset(session.scalars(select(TeamRow.team_id))),
        product_ids=frozenset(session.scalars(select(SoftwareProductRow.product_id))),
        platform_ids=frozenset(session.scalars(select(PlatformRow.platform_id))),
        foreign_child_ids={
            "profile": foreign(
                select(ComponentProfileRow.profile_id, ComponentProfileRow.service_id)
            ),
            "instance": foreign(
                select(ServiceInstanceRow.instance_id, ServiceInstanceRow.service_id)
            ),
            "chart_installation": foreign(
                select(
                    ChartInstallationRow.chart_installation_id, ComponentProfileRow.service_id
                ).join(ComponentProfileRow)
            ),
        },
        hosted_instances=hosted,
        product_usage={k: sorted(v) for k, v in usage.items()},
        team_usage=team_usage,
        target_exists=target_exists,
        environments=frozenset(environments.list_values(session)),
        chart_sources={
            pid: helm.ChartSource(url, name)
            for pid, url, name in session.execute(
                select(
                    SoftwareProductRow.product_id,
                    SoftwareProductRow.chart_repo_url,
                    SoftwareProductRow.chart_name,
                ).where(SoftwareProductRow.package_type == PackageType.HELM_CHART)
            )
        },
        product_names={
            pid: name
            for pid, name in session.execute(
                select(SoftwareProductRow.product_id, SoftwareProductRow.display_name)
            )
        },
        os_products=frozenset(
            session.scalars(
                select(SoftwareProductRow.product_id).where(
                    SoftwareProductRow.operating_system.is_(True)
                )
            )
        ),
        image_products=frozenset(
            session.scalars(
                select(SoftwareProductRow.product_id).where(
                    SoftwareProductRow.package_type == PackageType.IMAGE
                )
            )
        ),
        catalog_products=catalog_products(session),
        builds_catalog=builds_catalog(session),
        build_users={k: sorted(v) for k, v in build_users.items()},
        chart_catalog=chart_cat,
        chart_version_users={k: sorted(v) for k, v in version_users.items()},
        chart_build_users=chart_versions.build_users(
            product_schema(r)
            for r in session.scalars(
                select(SoftwareProductRow).where(
                    SoftwareProductRow.package_type == PackageType.HELM_CHART,
                    SoftwareProductRow.product_id
                    != (target_id if target_type == "software_product" else None),
                )
            )
        ),
        helm_releases=helm_releases,
        software_products=frozenset(
            session.scalars(
                select(SoftwareProductRow.product_id).where(
                    SoftwareProductRow.package_type == PackageType.SOFTWARE
                )
            )
        ),
        image_repositories={
            pid: repo
            for pid, repo in session.execute(
                select(SoftwareProductRow.product_id, SoftwareProductRow.image_repository).where(
                    SoftwareProductRow.package_type == PackageType.IMAGE,
                    SoftwareProductRow.image_repository.is_not(None),
                )
            )
            if repo
        },
    )


def chart_catalog(session: Session) -> chart_versions.ChartCatalog:
    """D-76: every Helm chart product's versions and source, as stored."""
    rows = session.scalars(
        select(SoftwareProductRow).where(SoftwareProductRow.package_type == PackageType.HELM_CHART)
    )
    return chart_versions.catalog(product_schema(r) for r in rows)


def _own_ref(product_id: str, text: str) -> builds.Key:
    """An instance's own build or a chart override as a reference (`tag` or `tag@digest`)."""
    tag, _, digest = text.strip().partition("@")
    return builds.Key(product_id, tag, builds.norm_digest(digest))


def builds_catalog(session: Session) -> builds.Catalog:
    """D-73: every stored image build with its product's source."""
    rows = session.scalars(
        select(SoftwareProductRow)
        .where(SoftwareProductRow.package_type == PackageType.IMAGE)
        .options(selectinload(SoftwareProductRow.builds))
    )
    return builds.catalog(product_schema(r) for r in rows)


def catalog_products(session: Session) -> list[image_contents.CatalogProduct]:
    """D-70: the catalog's software products, as a base image tag's proposals match them."""
    return [
        image_contents.CatalogProduct(pid, name, tuple(s for s in (lc, rel) if s), bool(os))
        for pid, name, lc, rel, os in session.execute(
            select(
                SoftwareProductRow.product_id,
                SoftwareProductRow.display_name,
                SoftwareProductRow.lifecycle_source,
                SoftwareProductRow.release_source,
                SoftwareProductRow.operating_system,
            )
            .where(SoftwareProductRow.package_type == PackageType.SOFTWARE)
            .order_by(SoftwareProductRow.product_id)
        )
    ]


IdKind = TargetType | str  # plus "instance", "profile", "jira_component"


def suggest_id(
    session: Session,
    kind: IdKind,
    name: str,
    category: PlatformCategory | None = None,
    package_type: PackageType | None = None,
) -> str:
    """SPEC §2.5: generated from the name, unique among existing IDs of that kind."""
    match kind:
        case "platform":
            if category is None:
                raise ValueError("category is required for platform IDs")
            existing = set(session.scalars(select(PlatformRow.platform_id)))
            return ids.platform_id(name, category, existing)
        case "instance":
            existing = set(session.scalars(select(ServiceInstanceRow.instance_id)))
            return ids.instance_id(name, existing)
        case "profile":
            return ids.plain_id(name, set(session.scalars(select(ComponentProfileRow.profile_id))))
        case "jira_component":
            return ids.jira_component(name)
        case "chart_installation":
            existing = set(session.scalars(select(ChartInstallationRow.chart_installation_id)))
            return ids.plain_id(name, existing)
        case "software_product":
            existing = set(session.scalars(select(SoftwareProductRow.product_id)))
            return ids.product_id(name, package_type, existing)
        case "risk_acceptance":  # D-96
            existing = set(session.scalars(select(RiskAcceptanceRow.acceptance_id)))
            return ids.plain_id(name, existing)
        case "service" | "team":
            row_type = ROW_TYPES[kind]
            return ids.plain_id(name, set(session.scalars(select(_pk(row_type)))))
    raise ValueError(f"unknown ID kind {kind!r}")


# --- Writes (schema → row) ---


def _sync[R](
    rows: list[R], items: Sequence[Any], key: str, make: Callable[[], R], fill: Callable[..., None]
) -> list[R]:
    """Update children in place by ID, add new ones, drop the rest (delete-orphan)."""
    existing = {getattr(r, key): r for r in rows}
    out: list[R] = []
    for pos, item in enumerate(items):
        row = existing.pop(getattr(item, key), None) or make()
        fill(row, item, pos)
        out.append(row)
    return out


def _fill_installation(row: SoftwareInstallationRow, item: SoftwareInstallation, pos: int) -> None:
    data = item.model_dump(mode="json")
    for field in (
        "installation_id",
        "product_id",
        "recorded_version",
        "provenance",
        "evidence_validity",
        "owner_chart_installation_id",
        "chart_context",
        "is_os_layer",
        "recorded_lifecycle_phase",
        "runtime_dependencies",
        "assessment",
    ):
        setattr(row, field, data[field])
    row.position = pos


def _sync_installations(
    rows: list[SoftwareInstallationRow], items: Sequence[SoftwareInstallation]
) -> list[SoftwareInstallationRow]:
    return _sync(rows, items, "installation_id", SoftwareInstallationRow, _fill_installation)


def _fill_chart(row: ChartInstallationRow, item: ChartInstallation, pos: int) -> None:
    for field, value in item.model_dump(mode="json").items():
        setattr(row, field, value)
    row.position = pos


def _fill_profile(row: ComponentProfileRow, item: ComponentProfile, pos: int) -> None:
    row.profile_id = item.profile_id
    row.display_name = item.display_name
    row.containers = [c.model_dump(mode="json") for c in item.containers]
    row.position = pos
    row.installations = _sync_installations(list(row.installations), item.installations)
    row.chart_installations = _sync(
        list(row.chart_installations),
        item.chart_installations,
        "chart_installation_id",
        ChartInstallationRow,
        _fill_chart,
    )


def _fill_instance(row: ServiceInstanceRow, item: ServiceInstance, pos: int) -> None:
    row.instance_id = item.instance_id
    row.display_name = item.display_name
    row.hosting_platform_id = item.hosting_platform_id
    row.component_profile_id = item.component_profile_id
    row.environment = item.environment
    row.container_builds = {
        name.strip(): tag.strip() for name, tag in item.container_builds.items() if tag.strip()
    }
    row.position = pos


def _team(team_id: str) -> str | None:
    return None if team_id == UNASSIGNED_TEAM_ID else team_id


def _sync_builds(
    rows: list[ImageBuildRow], items: Sequence[ImageBuild], user: CurrentUser | None
) -> list[ImageBuildRow]:
    """D-73: builds by tag (D-86: a copy of a repeated tag by its tag and digest, else by its
    tag); `created_by` / `updated_by` on each one added or changed."""
    left = list(rows)

    def take(item: ImageBuild) -> ImageBuildRow | None:
        same = [r for r in left if r.tag == item.tag]
        exact = [r for r in same if builds.norm_digest(r.digest) == builds.norm_digest(item.digest)]
        row = (exact or same or [None])[0]
        if row is not None:
            left.remove(row)
        return row

    now = datetime.now(UTC)
    who = user.id if user is not None else "system"
    out: list[ImageBuildRow] = []
    # Exact matches first, so a copy keeps its row when another copy of its tag is added.
    order = sorted(
        range(len(items)),
        key=lambda i: (
            not any(
                r.tag == items[i].tag
                and builds.norm_digest(r.digest) == builds.norm_digest(items[i].digest)
                for r in rows
            )
        ),
    )
    taken = {i: take(items[i]) for i in order}
    for pos, item in enumerate(items):
        data = item.model_dump(mode="json")
        row = taken[pos]
        if row is None:
            row = ImageBuildRow(created_by=who, created_at=now, updated_by=who, updated_at=now)
        elif _build(row) != item:
            row.updated_by = who
            row.updated_at = now
        for field in ("tag", "contents", "base_build", "added_software", "build_stages", "digest"):
            setattr(row, field, data[field])
        row.build_date = item.build_date
        row.position = pos
        out.append(row)
    return out


def write_draft(row: Root, draft: Any, user: CurrentUser | None = None) -> None:
    match (row, draft):
        case (TeamRow(), TeamDraft()):
            row.team_id = draft.team_id
            row.display_name = draft.display_name
        case (SoftwareProductRow(), SoftwareProductDraft()):
            for field, value in draft.model_dump(mode="json", exclude={"builds"}).items():
                setattr(row, field, value)
            row.builds = _sync_builds(list(row.builds), draft.builds, user)
        case (PlatformRow(), PlatformDraft()):
            row.platform_id = draft.platform_id
            row.display_name = draft.display_name
            row.category = draft.category.value
            row.platform_model = draft.platform_model.value
            row.team_id = _team(draft.team_id)
            row.jira_component = draft.jira_component
            row.assessment = draft.assessment.model_dump(mode="json")
            row.installations = _sync_installations(list(row.installations), draft.installations)
        case (ServiceRow(), ServiceDraft()):
            row.service_id = draft.service_id
            row.display_name = draft.display_name
            row.team_id = _team(draft.team_id)
            row.jira_component = draft.jira_component
            row.customer_facing = draft.customer_facing.value
            row.assessment = draft.assessment.model_dump(mode="json")
            row.component_profiles = _sync(
                list(row.component_profiles),
                draft.component_profiles,
                "profile_id",
                ComponentProfileRow,
                _fill_profile,
            )
            row.instances = _sync(
                list(row.instances),
                draft.instances,
                "instance_id",
                ServiceInstanceRow,
                _fill_instance,
            )
        case _:
            raise TypeError(f"{type(draft).__name__} does not fit {type(row).__name__}")


def stamp(row: Root, user: CurrentUser, *, created: bool) -> None:
    now = datetime.now(UTC)
    if created:
        row.revision = 1
        row.created_by = user.id
        row.created_at = now
    else:
        row.revision += 1
    row.updated_by = user.id
    row.updated_at = now


def unassign_team(session: Session, team_id: str, user: CurrentUser) -> None:
    """Removing a team leaves its platforms/services `unassigned` (and bumps their revision)."""
    for model in (PlatformRow, ServiceRow):
        for row in session.scalars(select(model).where(model.team_id == team_id).with_for_update()):
            row.team_id = None
            stamp(row, user, created=False)
