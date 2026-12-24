"""Jira CSV import (docs/JIRA.md, D-26) and the editable Drivers list (O-5)."""

from datetime import datetime
from typing import Literal

from pydantic import Field

from .common import StrictModel
from .evidence import JiraTicket

MAX_UPLOAD_CHARS = 5_000_000


class JiraUpload(StrictModel):
    """A CSV export sent as text; it is parsed and never stored as a file."""

    filename: str = Field(default="export.csv", max_length=300)
    content: str = Field(max_length=MAX_UPLOAD_CHARS)


class JiraRowIssue(StrictModel):
    row: int  # 1-based data row (the header is row 0)
    key: str | None = None
    severity: Literal["error", "warning"]
    message: str


class JiraCsvParse(StrictModel):
    """Parsed CSV: tickets (deduplicated by key, last row wins) and what went wrong."""

    row_count: int = 0
    tickets: list[JiraTicket] = Field(default_factory=list)
    file_errors: list[str] = Field(default_factory=list)
    issues: list[JiraRowIssue] = Field(default_factory=list)


class UnattributedTicket(StrictModel):
    key: str
    components: list[str]
    reason: Literal["no_components", "no_matching_component"]


class UnknownDriver(StrictModel):
    value: str
    ticket_count: int


class JiraImportReport(StrictModel):
    filename: str
    row_count: int
    ticket_count: int
    new_count: int = 0
    updated_count: int = 0
    unchanged_count: int = 0
    file_errors: list[str] = Field(default_factory=list)
    issues: list[JiraRowIssue] = Field(default_factory=list)
    unattributed: list[UnattributedTicket] = Field(default_factory=list)
    unknown_drivers: list[UnknownDriver] = Field(default_factory=list)

    @property
    def can_import(self) -> bool:
        return not self.file_errors and self.ticket_count > 0


class JiraImport(StrictModel):
    import_id: str
    imported_at: datetime
    created_by: str
    report: JiraImportReport


class JiraStatus(StrictModel):
    """Stored tickets checked against today's inventory and Drivers list."""

    ticket_count: int
    last_import: JiraImport | None = None
    unattributed: list[UnattributedTicket] = Field(default_factory=list)
    unknown_drivers: list[UnknownDriver] = Field(default_factory=list)


class JiraDrivers(StrictModel):
    values: list[str]
    revision: int = Field(ge=0)  # 0: the defaults, never saved
    updated_by: str | None = None
    updated_at: datetime | None = None


class JiraDriversChange(StrictModel):
    base_revision: int = Field(ge=0)
    values: list[str]
