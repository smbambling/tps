"""The managed Environments list and its use by instances (D-43)."""

from datetime import datetime

from pydantic import Field

from .common import StrictModel


class EnvironmentInstance(StrictModel):
    service_id: str
    service_name: str
    instance_id: str
    instance_name: str


class EnvironmentUse(StrictModel):
    """A value instances use, whether or not it is on the list."""

    value: str
    on_list: bool
    instances: list[EnvironmentInstance] = Field(default_factory=list)


class Environments(StrictModel):
    values: list[str]
    revision: int = Field(ge=0)  # 0: the defaults, never saved
    updated_by: str | None = None
    updated_at: datetime | None = None
    in_use: list[EnvironmentUse] = Field(default_factory=list)
    # service_id -> revision, for the services that use any environment (Replace's checks)
    service_revisions: dict[str, int] = Field(default_factory=dict)


class EnvironmentsChange(StrictModel):
    base_revision: int = Field(ge=0)
    values: list[str]
    # service_id -> revision the user saw, for a value whose capitalisation changes: the
    # save renames it on those services' instances too, and a changed service returns 409
    service_revisions: dict[str, int] = Field(default_factory=dict)


class EnvironmentReplace(StrictModel):
    """Move every instance using `from_value` to `to_value` (a list value)."""

    from_value: str
    to_value: str
    # service_id -> revision the user saw; a changed service returns 409
    service_revisions: dict[str, int] = Field(default_factory=dict)
