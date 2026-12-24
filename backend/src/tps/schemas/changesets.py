"""Preview → save (D-4). No server-side drafts: the preview is computed per request."""

from typing import Any, Literal

from pydantic import Field

from .common import StrictModel

TargetType = Literal["platform", "service", "software_product", "team"]
Operation = Literal["upsert", "remove"]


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


class SharedProfileChoice(StrictModel):
    """D-12: editing a shared component profile requires an explicit scope."""

    profile_id: str
    scope: Literal["all_instances", "this_instance"]
    instance_id: str | None = None


class ChangeRequest(StrictModel):
    target_type: TargetType
    target_id: str
    operation: Operation = "upsert"
    base_revision: int = Field(ge=0)  # 0 = new record
    payload: dict[str, Any] = Field(default_factory=dict)  # ignored for "remove"
    shared_profile_choices: list[SharedProfileChoice] = Field(default_factory=list)


class ChangePreview(StrictModel):
    target_type: TargetType
    target_id: str
    operation: Operation = "upsert"
    base_revision: int
    diffs: list[FieldDiff] = Field(default_factory=list)
    impacts: list[ImpactWarning] = Field(default_factory=list)

    @property
    def is_blocked(self) -> bool:
        return any(i.severity == "blocking" for i in self.impacts)


class SaveResult(StrictModel):
    target_type: TargetType
    target_id: str
    operation: Operation
    revision: int | None  # None after a removal
    preview: ChangePreview
