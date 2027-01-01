"""Preview → save (D-4). No server-side drafts: the preview is computed per request."""

from typing import Any, Literal

from pydantic import Field

from .common import StrictModel
from .inventory import ServiceDraft

TargetType = Literal["platform", "service", "software_product", "team"]
# D-96: risk acceptances go through `/changes` too, outside the inventory records.
ChangeTarget = TargetType | Literal["risk_acceptance"]
# Previews also cover settings edited outside the inventory pipeline (D-26).
PreviewTarget = ChangeTarget | Literal["jira_drivers", "jira_projects", "environments"]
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
    target_type: ChangeTarget
    target_id: str
    operation: Operation = "upsert"
    base_revision: int = Field(ge=0)  # 0 = new record
    payload: dict[str, Any] = Field(default_factory=dict)  # ignored for "remove"
    shared_profile_choices: list[SharedProfileChoice] = Field(default_factory=list)


class ChangePreview(StrictModel):
    target_type: PreviewTarget
    target_id: str
    operation: Operation = "upsert"
    base_revision: int
    diffs: list[FieldDiff] = Field(default_factory=list)
    impacts: list[ImpactWarning] = Field(default_factory=list)

    @property
    def is_blocked(self) -> bool:
        return any(i.severity == "blocking" for i in self.impacts)


class SaveResult(StrictModel):
    target_type: PreviewTarget
    target_id: str
    operation: Operation
    revision: int | None  # None after a removal
    preview: ChangePreview


class RemoveBatchRequest(StrictModel):
    """Catalog bulk removal: several removals previewed together and saved in one
    transaction, each with its own revision check (D-4). Removals only."""

    changes: list[ChangeRequest] = Field(min_length=1, max_length=500)


class RemoveBatchPreview(StrictModel):
    previews: list[ChangePreview]


class RemoveBatchResult(StrictModel):
    results: list[SaveResult]


# --- Duplicate (SPEC §2.4, D-24): the backend builds an unsaved draft for the editor. ---

DuplicateKind = Literal["platform", "service", "instance"]


class DuplicateRequest(StrictModel):
    kind: DuplicateKind
    source_id: str  # platform_id or service_id
    instance_id: str | None = None  # required for kind="instance"
    jira_component: Literal["shared", "separate"] = "shared"
    # kind="instance": copy from the editor's draft (unsaved or with unsaved changes)
    # instead of the saved service.
    draft: ServiceDraft | None = None


class DuplicateDraft(StrictModel):
    """An unsaved draft: opened in the editor, then saved via preview → save."""

    target_type: Literal["platform", "service"]
    target_id: str
    base_revision: int  # 0 for a new record; the service's revision for an instance copy
    draft: dict[str, Any]
    review_paths: list[str] = Field(default_factory=list)  # names and IDs to review
