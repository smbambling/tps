"""Jira Data Center CSV export ("Current fields") → `JiraTicket`s (docs/JIRA.md).

Multi-value fields arrive as repeated columns with the same header. Headers are
matched case-insensitively, with any `Custom field (…)` wrapper removed.
"""

import csv
import io
import re
from datetime import UTC, datetime

from tps.schemas.common import JiraWorkType
from tps.schemas.evidence import JiraTicket
from tps.schemas.jira import JiraCsvParse, JiraRowIssue

HEADERS: dict[str, str] = {
    "issue key": "key",
    "key": "key",
    "issue type": "issue_type",
    "status": "status",
    "resolved": "resolved",
    "component/s": "components",
    "components": "components",
    "assignee": "assignee",
    "implementors": "implementors",
    "operations portfolio work type": "work_type",
    "operations portfolio drivers": "drivers",
}
LIST_FIELDS = frozenset({"components", "implementors", "drivers"})
REQUIRED = {"key": "Issue key", "components": "Component/s"}
RECOMMENDED = {"work_type": "Operations Portfolio Work Type", "resolved": "Resolved"}

_CUSTOM = re.compile(r"^custom field \((.*)\)$")
_DATE_FORMATS = (
    "%d/%b/%y %I:%M %p",
    "%d/%b/%Y %I:%M %p",
    "%d/%b/%y %H:%M",
    "%d/%b/%Y %H:%M",
    "%d/%b/%y",
    "%d/%b/%Y",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%d %H:%M:%S",
)
_WORK_TYPES = {w.value: w for w in JiraWorkType}


def header_field(header: str) -> str | None:
    h = " ".join(header.strip().casefold().split())
    m = _CUSTOM.match(h)
    return HEADERS.get(m.group(1).strip() if m else h)


def parse_datetime(value: str) -> datetime | None:
    """Jira DC export dates (e.g. `24/Mar/26 3:15 PM`) or ISO; naive times are UTC."""
    v = " ".join(value.split())
    if not v:
        return None
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(v, fmt).replace(tzinfo=UTC)
        except ValueError:
            continue
    try:
        parsed = datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _unique(values: list[str]) -> list[str]:
    seen: set[str] = set()
    out = []
    for v in values:
        v = v.strip()
        if v and v.casefold() not in seen:
            seen.add(v.casefold())
            out.append(v)
    return out


def parse(content: str) -> JiraCsvParse:
    text = content.removeprefix("\ufeff")
    try:
        rows = list(csv.reader(io.StringIO(text)))
    except csv.Error as exc:
        return JiraCsvParse(file_errors=[f"Not a readable CSV file ({exc})."])
    if not rows:
        return JiraCsvParse(file_errors=["The file is empty."])

    columns = [(i, header_field(h)) for i, h in enumerate(rows[0])]
    present = {f for _, f in columns if f}
    missing = [label for f, label in REQUIRED.items() if f not in present]
    if missing:
        return JiraCsvParse(
            file_errors=[f"Missing column: {label}." for label in missing]
            + ["Export with Issue Navigator → Export → CSV (Current fields)."]
        )

    issues: list[JiraRowIssue] = [
        JiraRowIssue(row=0, severity="warning", message=f"No {label} column; values left empty.")
        for f, label in RECOMMENDED.items()
        if f not in present
    ]
    by_key: dict[str, JiraTicket] = {}
    row_count = 0
    for n, raw in enumerate(rows[1:], start=1):
        if not any(c.strip() for c in raw):
            continue
        row_count += 1
        values: dict[str, list[str]] = {}
        for i, field in columns:
            if field and i < len(raw) and raw[i].strip():
                values.setdefault(field, []).append(raw[i].strip())

        def one(field: str, values: dict[str, list[str]] = values) -> str | None:
            vs = values.get(field)
            return vs[0] if vs else None

        key = (one("key") or "").upper()
        if not key:
            issues.append(JiraRowIssue(row=n, severity="error", message="No issue key; skipped."))
            continue

        resolved = None
        if (raw_date := one("resolved")) is not None:
            resolved = parse_datetime(raw_date)
            if resolved is None:
                issues.append(
                    JiraRowIssue(
                        row=n,
                        key=key,
                        severity="warning",
                        message=f"Unreadable Resolved date {raw_date!r}; left empty.",
                    )
                )

        work_type = None
        if (raw_work := one("work_type")) is not None:
            work_type = _WORK_TYPES.get(raw_work.casefold())
            if work_type is None:
                issues.append(
                    JiraRowIssue(
                        row=n,
                        key=key,
                        severity="warning",
                        message=f"Unknown work type {raw_work!r}; counted as unspecified.",
                    )
                )

        if key in by_key:
            issues.append(
                JiraRowIssue(
                    row=n,
                    key=key,
                    severity="warning",
                    message="Key appears more than once; the last row is used.",
                )
            )
            del by_key[key]  # keep the order of the row that wins
        by_key[key] = JiraTicket(
            key=key,
            issue_type=one("issue_type"),
            status=one("status"),
            resolved_at=resolved,
            components=_unique(values.get("components", [])),
            assignee=one("assignee"),
            implementors=_unique(values.get("implementors", [])),
            work_type=work_type,
            drivers=_unique(values.get("drivers", [])),
        )
    return JiraCsvParse(row_count=row_count, tickets=list(by_key.values()), issues=issues)
