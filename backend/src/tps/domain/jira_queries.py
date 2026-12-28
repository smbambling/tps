"""The Jira page's JQL and setup facts (D-50). Pure: no I/O, no database.

TPS never connects to Jira (O-1). It writes the queries a user runs in Jira Data Center:
setup checks that make Jira name a component or option it doesn't have, data-quality
checks to run before exporting, and one completed-work export per calendar quarter of the
12 months Overview counts. Every value is quoted, so names with spaces, quotes or hyphens
are safe. A custom field is named by its `cf[NNNNN]` ID when Settings gives one, else by
its exact name.
"""

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date

from tps.domain import policy, work_months
from tps.domain.changes import diff
from tps.schemas.changesets import ChangePreview, ImpactWarning
from tps.schemas.common import JiraWorkType
from tps.schemas.evidence import JiraTicket
from tps.schemas.jira import (
    JiraComponentNeed,
    JiraExportQuery,
    JiraFieldIds,
    JiraFieldKey,
    JiraFieldNeed,
    JiraFieldValue,
    JiraGuide,
    JiraProject,
    JiraQuery,
    JiraSeen,
)

FIELD_NAMES: dict[JiraFieldKey, str] = {
    "work_type": "Operations Portfolio Work Type",
    "drivers": "Operations Portfolio Drivers",
    "implementors": "Implementors",
}
FIELD_TYPES: dict[JiraFieldKey, str] = {
    "work_type": "Select list (single choice)",
    "drivers": "Select list (multiple choices)",
    "implementors": "User picker (multiple users)",
}
# The option values as Jira shows them; the importer reads them case-insensitively.
WORK_TYPE_VALUES: tuple[str, ...] = tuple(w.value.capitalize() for w in JiraWorkType)
EXPORT_COLUMNS: tuple[str, ...] = (
    "Key",
    "Issue Type",
    "Status",
    "Resolved",
    "Component/s",
    "Assignee",
    FIELD_NAMES["implementors"],
    FIELD_NAMES["work_type"],
    FIELD_NAMES["drivers"],
)
QUARTER_START_MONTHS = (1, 4, 7, 10)

_PROJECT_KEY = re.compile(r"^[A-Z][A-Z0-9_]*$")
_FIELD_ID = re.compile(r"^(?:cf\[(\d+)\]|customfield_(\d+)|(\d+))$", re.IGNORECASE)


# --- Quoting ---


def quote(value: str) -> str:
    """A JQL string literal: double quotes, with backslashes and quotes escaped."""
    v = " ".join(value.split())
    return '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"'


def value_list(values: Iterable[str]) -> str:
    return "(" + ", ".join(quote(v) for v in values) + ")"


def normalize_key(key: str) -> str:
    return key.strip().upper()


def normalize_field_id(value: str | None) -> str | None:
    """`cf[12345]`, `customfield_12345` or `12345` → `cf[12345]`; blank → None; anything
    else is returned trimmed so the preview can block it."""
    v = (value or "").strip()
    if not v:
        return None
    m = _FIELD_ID.match(v)
    if not m:
        return v
    return f"cf[{next(g for g in m.groups() if g)}]"


def field_ref(field: JiraFieldKey, ids: JiraFieldIds) -> str:
    cf = normalize_field_id(getattr(ids, field))
    return cf if cf and _FIELD_ID.match(cf) else quote(FIELD_NAMES[field])


def project_clause(projects: Sequence[JiraProject]) -> str:
    return f"project in {value_list(p.key for p in projects)}"


# --- Dates: the 12 months Completed work by month counts, split at calendar quarters ---


def export_periods(on: date) -> list[tuple[date, date]]:
    """[first, end) per calendar quarter inside the 12 months up to the assessment month
    (work_months.window); the first and last may be part of a quarter."""
    first, last_month = work_months.window(on)
    end = policy.add_calendar_months(last_month, 1)
    periods: list[tuple[date, date]] = []
    start = first
    while start < end:
        nxt = policy.add_calendar_months(start, 1)
        while nxt < end and nxt.month not in QUARTER_START_MONTHS:
            nxt = policy.add_calendar_months(nxt, 1)
        periods.append((start, nxt))
        start = nxt
    return periods


def _resolved(first: date, end: date) -> str:
    return f'resolved >= "{first.isoformat()}" AND resolved < "{end.isoformat()}"'


# --- Queries ---


def _unique(values: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for v in values:
        v = " ".join(v.split())
        if v and v.casefold() not in seen:
            seen.add(v.casefold())
            out.append(v)
    return out


def setup_queries(
    projects: Sequence[JiraProject],
    ids: JiraFieldIds,
    components: Sequence[str],
    drivers: Sequence[str],
) -> list[JiraQuery]:
    """Queries Jira rejects, naming the value, when a component or option exists in none of
    the projects. A clean run proves each exists somewhere, not in every project."""
    if not projects:
        return []
    p = project_clause(projects)
    out: list[JiraQuery] = []
    if comps := sorted(_unique(components), key=str.casefold):
        out.append(
            JiraQuery(
                query_id="setup_components",
                title="Components",
                jql=f"{p} AND component in {value_list(comps)}",
            )
        )
    wt = field_ref("work_type", ids)
    out.append(
        JiraQuery(
            query_id="setup_work_types",
            title=FIELD_NAMES["work_type"],
            jql=f"{p} AND {wt} in {value_list(WORK_TYPE_VALUES)}",
        )
    )
    if values := _unique(drivers):
        out.append(
            JiraQuery(
                query_id="setup_drivers",
                title=FIELD_NAMES["drivers"],
                jql=f"{p} AND {field_ref('drivers', ids)} in {value_list(values)}",
            )
        )
    out.append(
        JiraQuery(
            query_id="setup_implementors",
            title=FIELD_NAMES["implementors"],
            jql=f"{p} AND {field_ref('implementors', ids)} is not EMPTY",
        )
    )
    return out


def quality_queries(
    projects: Sequence[JiraProject], ids: JiraFieldIds, components: Sequence[str], on: date
) -> list[JiraQuery]:
    """Done tickets in the export window that TPS would miscount; fix them before exporting."""
    if not projects:
        return []
    first, _ = export_periods(on)[0]
    end = export_periods(on)[-1][1]
    base = f"{project_clause(projects)} AND statusCategory = Done AND {_resolved(first, end)}"
    impl = field_ref("implementors", ids)
    out = [
        JiraQuery(
            query_id="quality_no_work_type",
            title="No work type",
            jql=f"{base} AND {field_ref('work_type', ids)} is EMPTY",
        ),
        JiraQuery(
            query_id="quality_no_component",
            title="No component",
            jql=f"{base} AND component is EMPTY",
        ),
        JiraQuery(
            query_id="quality_no_participant",
            title="No participant",
            jql=f"{base} AND assignee is EMPTY AND {impl} is EMPTY",
        ),
    ]
    known = sorted(_unique(components), key=str.casefold)
    unknown = f"{base} AND component is not EMPTY"
    if known:
        unknown += f" AND component not in {value_list(known)}"
    out.append(
        JiraQuery(
            query_id="quality_unknown_components", title="Components TPS doesn't know", jql=unknown
        )
    )
    return out


def export_queries(projects: Sequence[JiraProject], on: date) -> list[JiraExportQuery]:
    if not projects:
        return []
    p = project_clause(projects)
    out: list[JiraExportQuery] = []
    for first, end in export_periods(on):
        last_day = date.fromordinal(end.toordinal() - 1)
        out.append(
            JiraExportQuery(
                query_id=f"export_{first.isoformat()}",
                title=_period_title(first, last_day),
                first_day=first,
                last_day=last_day,
                jql=(
                    f"{p} AND component is not EMPTY AND statusCategory = Done "
                    f"AND {_resolved(first, end)} ORDER BY resolved ASC"
                ),
            )
        )
    return out


def _period_title(first: date, last_day: date) -> str:
    if first.month == last_day.month:
        return first.strftime("%b %Y")
    if first.year == last_day.year:
        return f"{first.strftime('%b')}–{last_day.strftime('%b %Y')}"
    return f"{first.strftime('%b %Y')}–{last_day.strftime('%b %Y')}"


# --- Setup facts: what Jira must have, and where imported tickets show it in use ---


def ticket_project(key: str) -> str:
    """The project key from an issue key (`OPS-12` → `OPS`)."""
    head, sep, _ = key.strip().upper().rpartition("-")
    return head if sep else key.strip().upper()


Seen = dict[str, dict[str, date | None]]  # casefolded value -> project -> last resolved date


def _note(seen: Seen, value: str, project: str, when: date | None) -> None:
    per = seen.setdefault(value.strip().casefold(), {})
    old = per.get(project)
    per[project] = when if old is None else (old if when is None else max(old, when))


def seen_values(tickets: Iterable[JiraTicket]) -> tuple[Seen, Seen]:
    """Components and driver values on imported tickets, by project, with the last date."""
    comps: Seen = {}
    drivers: Seen = {}
    for t in tickets:
        project = ticket_project(t.key)
        when = t.resolved_at.date() if t.resolved_at else None
        for c in t.components:
            if c.strip():
                _note(comps, c, project, when)
        for d in t.drivers:
            if d.strip():
                _note(drivers, d, project, when)
    return comps, drivers


def _seen(
    seen: Seen, value: str, projects: Sequence[JiraProject]
) -> tuple[list[JiraSeen], list[str]]:
    per = seen.get(value.strip().casefold(), {})
    rows = [JiraSeen(project=p, last_seen=d) for p, d in sorted(per.items())]
    return rows, [p.key for p in projects if p.key not in per]


@dataclass(frozen=True)
class RecordComponent:
    record_type: str  # "platform" | "service"
    record_id: str
    display_name: str
    jira_component: str | None


def guide(
    *,
    on: date,
    projects: Sequence[JiraProject],
    ids: JiraFieldIds,
    records: Sequence[RecordComponent],
    drivers: Sequence[str],
    tickets: Sequence[JiraTicket],
) -> JiraGuide:
    comps_seen, drivers_seen = seen_values(tickets)
    components: list[JiraComponentNeed] = []
    for r in sorted(records, key=lambda r: (r.record_type, r.display_name.casefold())):
        comp = (r.jira_component or "").strip() or None
        seen, not_seen = _seen(comps_seen, comp, projects) if comp else ([], [])
        components.append(
            JiraComponentNeed(
                record_type="platform" if r.record_type == "platform" else "service",
                record_id=r.record_id,
                display_name=r.display_name,
                jira_component=comp,
                seen=seen,
                not_seen_in=not_seen,
            )
        )

    def values(vs: Iterable[str], seen: Seen | None) -> list[JiraFieldValue]:
        out: list[JiraFieldValue] = []
        for v in _unique(vs):
            s, n = _seen(seen, v, projects) if seen is not None else ([], [])
            out.append(JiraFieldValue(value=v, seen=s, not_seen_in=n))
        return out

    fields = [
        JiraFieldNeed(
            field="work_type",
            name=FIELD_NAMES["work_type"],
            field_type=FIELD_TYPES["work_type"],
            jql_ref=field_ref("work_type", ids),
            values=values(WORK_TYPE_VALUES, None),
        ),
        JiraFieldNeed(
            field="drivers",
            name=FIELD_NAMES["drivers"],
            field_type=FIELD_TYPES["drivers"],
            jql_ref=field_ref("drivers", ids),
            values=values(drivers, drivers_seen),
        ),
        JiraFieldNeed(
            field="implementors",
            name=FIELD_NAMES["implementors"],
            field_type=FIELD_TYPES["implementors"],
            jql_ref=field_ref("implementors", ids),
        ),
    ]
    names = [c.jira_component for c in components if c.jira_component]
    return JiraGuide(
        assessment_date=on,
        projects=list(projects),
        components=components,
        fields=fields,
        setup_queries=setup_queries(projects, ids, names, drivers),
        quality_queries=quality_queries(projects, ids, names, on),
        export_queries=export_queries(projects, on),
        export_columns=list(EXPORT_COLUMNS),
    )


# --- The Jira projects setting: preview (D-4) ---


def normalize_projects(projects: Sequence[JiraProject]) -> list[JiraProject]:
    out: list[JiraProject] = []
    for p in projects:
        key = normalize_key(p.key)
        if not key:
            continue
        purpose = " ".join((p.purpose or "").split()) or None
        out.append(JiraProject(key=key, purpose=purpose))
    return out


def normalize_ids(ids: JiraFieldIds) -> JiraFieldIds:
    return JiraFieldIds(
        work_type=normalize_field_id(ids.work_type),
        drivers=normalize_field_id(ids.drivers),
        implementors=normalize_field_id(ids.implementors),
    )


def _dump(projects: Sequence[JiraProject], ids: JiraFieldIds) -> dict[str, object]:
    return {
        "projects": [p.model_dump() for p in projects],
        "field_ids": ids.model_dump(),
    }


def projects_preview(
    *,
    current: Sequence[JiraProject],
    current_ids: JiraFieldIds,
    proposed: Sequence[JiraProject],
    proposed_ids: JiraFieldIds,
    base_revision: int,
    ticket_counts: Mapping[str, int],
) -> ChangePreview:
    """Diff + impacts for a Jira projects edit. `ticket_counts`: stored tickets per project
    (from the issue key's prefix)."""
    projects = normalize_projects(proposed)
    ids = normalize_ids(proposed_ids)
    impacts: list[ImpactWarning] = []
    bad = [p.key for p in projects if not _PROJECT_KEY.match(p.key)]
    if bad:
        impacts.append(
            ImpactWarning(
                code="invalid_project_key",
                severity="blocking",
                message=(
                    "A project key starts with a letter and has only letters, digits "
                    "and underscores."
                ),
                affected_ids=bad,
            )
        )
    keys = [p.key for p in projects]
    dupes = sorted({k for k in keys if keys.count(k) > 1})
    if dupes:
        impacts.append(
            ImpactWarning(
                code="duplicate_project_key",
                severity="blocking",
                message="Each project key may appear once.",
                affected_ids=dupes,
            )
        )
    field_ids: list[tuple[JiraFieldKey, str | None]] = [
        ("work_type", ids.work_type),
        ("drivers", ids.drivers),
        ("implementors", ids.implementors),
    ]
    bad_ids = [f"{FIELD_NAMES[f]}: {v}" for f, v in field_ids if v and not _FIELD_ID.match(v)]
    if bad_ids:
        impacts.append(
            ImpactWarning(
                code="invalid_field_id",
                severity="blocking",
                message=(
                    "A custom field ID looks like cf[12345]; leave it blank to use "
                    "the field's name."
                ),
                affected_ids=bad_ids,
            )
        )
    kept = set(keys)
    for old in current:
        if old.key not in kept and ticket_counts.get(old.key):
            impacts.append(
                ImpactWarning(
                    code="project_has_tickets",
                    severity="info",
                    message=(
                        f"{ticket_counts[old.key]} stored tickets are in {old.key}. They stay "
                        "stored and counted; the Jira page's queries leave the project out."
                    ),
                    affected_ids=[old.key],
                )
            )
    if not projects:
        impacts.append(
            ImpactWarning(
                code="no_projects",
                severity="info",
                message="With no project key, the Jira page shows no queries.",
            )
        )
    return ChangePreview(
        target_type="jira_projects",
        target_id="jira_projects",
        base_revision=base_revision,
        diffs=diff(_dump(current, current_ids), _dump(projects, ids)),
        impacts=impacts,
    )
