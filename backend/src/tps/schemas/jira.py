"""Jira CSV import (docs/JIRA.md, D-26), the editable Drivers list (O-5), the Jira
projects setting and the Jira page's setup and export guidance (D-50)."""

from datetime import date, datetime
from typing import Any, Literal

from pydantic import Field, model_validator

from .common import StrictModel
from .evidence import JiraTicket

MAX_UPLOAD_CHARS = 5_000_000


MAX_UPLOAD_FILES = 12


class JiraUpload(StrictModel):
    """A CSV export sent as text; it is parsed and never stored as a file."""

    filename: str = Field(default="export.csv", max_length=300)
    content: str = Field(max_length=MAX_UPLOAD_CHARS)


class JiraUploadBatch(StrictModel):
    """Several CSV exports (e.g. one per quarter) previewed and imported together (D-50)."""

    files: list[JiraUpload] = Field(min_length=1, max_length=MAX_UPLOAD_FILES)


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


class JiraFileReport(StrictModel):
    """One file of an upload: its rows, tickets, and what went wrong in it."""

    filename: str
    row_count: int
    ticket_count: int
    file_errors: list[str] = Field(default_factory=list)
    issues: list[JiraRowIssue] = Field(default_factory=list)


class JiraImportReport(StrictModel):
    """One combined report for every file of an upload. Tickets are counted once across
    the files (the last file's row wins, as on import)."""

    files: list[JiraFileReport]
    row_count: int
    ticket_count: int
    new_count: int = 0
    updated_count: int = 0
    unchanged_count: int = 0
    unattributed: list[UnattributedTicket] = Field(default_factory=list)
    unknown_drivers: list[UnknownDriver] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def _one_file(cls, data: Any) -> Any:
        """Imports stored before D-50 held one file's fields at the top level."""
        if isinstance(data, dict) and "filename" in data and "files" not in data:
            d: dict[str, Any] = dict(data)
            d["files"] = [
                {
                    "filename": d.pop("filename"),
                    "row_count": d.get("row_count", 0),
                    "ticket_count": d.get("ticket_count", 0),
                    "file_errors": d.pop("file_errors", []),
                    "issues": d.pop("issues", []),
                }
            ]
            return d
        return data

    @property
    def can_import(self) -> bool:
        return all(not f.file_errors for f in self.files) and self.ticket_count > 0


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


# --- Jira projects (D-50): where tickets live, and custom field IDs when a name is ambiguous ---


class JiraProject(StrictModel):
    key: str = Field(max_length=255)  # upper-case, e.g. OPS
    purpose: str | None = Field(default=None, max_length=80)  # e.g. "Planned work"; a label only


class JiraFieldIds(StrictModel):
    """Optional `cf[NNNNN]` per custom field; a blank one writes the field's name."""

    work_type: str | None = Field(default=None, max_length=40)
    drivers: str | None = Field(default=None, max_length=40)
    implementors: str | None = Field(default=None, max_length=40)


class JiraProjects(StrictModel):
    projects: list[JiraProject]
    field_ids: JiraFieldIds
    revision: int = Field(ge=0)  # 0: never saved
    updated_by: str | None = None
    updated_at: datetime | None = None


class JiraProjectsChange(StrictModel):
    base_revision: int = Field(ge=0)
    projects: list[JiraProject] = Field(max_length=20)
    field_ids: JiraFieldIds = Field(default_factory=JiraFieldIds)


# --- The Jira page's guidance (D-50): every query and fact is built by the backend ---

JiraFieldKey = Literal["work_type", "drivers", "implementors"]


class JiraSeen(StrictModel):
    """A value seen on imported tickets of one project (the issue key's prefix)."""

    project: str
    last_seen: date | None  # the latest resolved date; None when no ticket has one


class JiraComponentNeed(StrictModel):
    record_type: Literal["platform", "service"]
    record_id: str
    display_name: str
    jira_component: str | None  # None: the record has none (Missing data)
    seen: list[JiraSeen] = Field(default_factory=list)
    not_seen_in: list[str] = Field(default_factory=list)  # configured projects without it


class JiraFieldValue(StrictModel):
    value: str
    seen: list[JiraSeen] = Field(default_factory=list)
    not_seen_in: list[str] = Field(default_factory=list)


class JiraFieldNeed(StrictModel):
    field: JiraFieldKey
    name: str  # the exact field name in Jira
    field_type: str  # e.g. "Select list (single choice)"
    jql_ref: str  # how the queries name it: "\"Operations Portfolio Work Type\"" or cf[12345]
    values: list[JiraFieldValue] = Field(default_factory=list)  # none for a user picker


class JiraQuery(StrictModel):
    query_id: str
    title: str
    jql: str


class JiraExportQuery(JiraQuery):
    first_day: date
    last_day: date  # inclusive


class JiraGuide(StrictModel):
    assessment_date: date
    projects: list[JiraProject]
    components: list[JiraComponentNeed]
    fields: list[JiraFieldNeed]
    # Empty until a project key is set in Settings: a query needs a project.
    setup_queries: list[JiraQuery] = Field(default_factory=list)
    quality_queries: list[JiraQuery] = Field(default_factory=list)
    export_queries: list[JiraExportQuery] = Field(default_factory=list)
    export_columns: list[str]
