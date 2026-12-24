from datetime import datetime
from typing import Any, Literal, Optional
from .common import StrictModel


class FieldDiff(StrictModel):
    path: str
    change_type: Literal["added", "modified", "removed"]
    old_value: Any = None
    new_value: Any = None


class ImpactWarning(StrictModel):
    code: str
    severity: Literal["info", "warning", "blocking"]
    message: str
    affected_ids: list[str] = Field(default_factory=list)


class DraftChangeset(StrictModel):
    changeset_id: str
    target_type: Literal["platform", "service", "software_product", "team"]
    target_id: str
    base_revision: int
    base_fingerprint: str
    proposed_payload: dict[str, Any]
    isolate_shared_profile_for_deployment_id: Optional[str] = None
    rationale: str
    diffs: list[FieldDiff] = Field(default_factory=list)
    impacts: list[ImpactWarning] = Field(default_factory=list)
    author: str
    created_at: datetime
