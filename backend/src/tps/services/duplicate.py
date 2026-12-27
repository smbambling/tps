"""Build an unsaved duplicate draft (D-24). Read-only: nothing is written."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from tps.db.models import (
    ChartInstallationRow,
    ComponentProfileRow,
    PlatformRow,
    ServiceInstanceRow,
    ServiceRow,
)
from tps.domain import duplicate
from tps.schemas.changesets import DuplicateDraft, DuplicateRequest
from tps.schemas.inventory import PlatformDraft, ServiceDraft
from tps.services import inventory
from tps.services.errors import InvalidPayload, NotFound


def _ids(session: Session, column) -> set[str]:
    return set(session.scalars(select(column)))


def build(session: Session, req: DuplicateRequest) -> DuplicateDraft:
    if req.kind == "platform":
        src = inventory.get_record(session, "platform", req.source_id)
        draft, review = duplicate.duplicate_platform(
            PlatformDraft.model_validate(src.model_dump(exclude={"meta"})),
            _ids(session, PlatformRow.platform_id),
            req.jira_component,
        )
        return DuplicateDraft(
            target_type="platform",
            target_id=draft.platform_id,
            base_revision=0,
            draft=draft.model_dump(mode="json"),
            review_paths=review,
        )

    if req.kind == "instance" and req.draft is not None:
        # The editor's own draft: the service may not be saved yet.
        exists = inventory.load_row(session, "service", req.source_id) is not None
        service = inventory.get_record(session, "service", req.source_id) if exists else None
        src = req.draft
    else:
        service = inventory.get_record(session, "service", req.source_id)
        src = ServiceDraft.model_validate(service.model_dump(exclude={"meta"}))
    existing = {
        "service": _ids(session, ServiceRow.service_id),
        "profile": _ids(session, ComponentProfileRow.profile_id),
        "instance": _ids(session, ServiceInstanceRow.instance_id),
        "chart_installation": _ids(session, ChartInstallationRow.chart_installation_id),
    }
    if req.kind == "service":
        draft, review = duplicate.duplicate_service(src, existing, req.jira_component)
        target_id, base = draft.service_id, 0
    else:
        if req.instance_id is None:
            raise InvalidPayload([{"loc": ["instance_id"], "msg": "required for an instance"}])
        try:
            draft, review = duplicate.duplicate_instance(src, req.instance_id, existing)
        except KeyError as exc:
            raise NotFound(f"instance {req.instance_id} not found") from exc
        target_id, base = src.service_id, service.meta.revision if service else 0
    return DuplicateDraft(
        target_type="service",
        target_id=target_id,
        base_revision=base,
        draft=draft.model_dump(mode="json"),
        review_paths=review,
    )
