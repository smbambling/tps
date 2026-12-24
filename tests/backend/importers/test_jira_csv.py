from datetime import UTC, datetime

import pytest

from tps.importers import jira_csv
from tps.schemas.common import JiraWorkType as W

HEADER = (
    "Issue key,Issue Type,Status,Resolved,Component/s,Component/s,Assignee,"
    "Custom field (Implementors),Custom field (Implementors),"
    "Custom field (Operations Portfolio Work Type),"
    "Custom field (Operations Portfolio Drivers),Custom field (Operations Portfolio Drivers)"
)


def csv(*rows: str, header: str = HEADER) -> str:
    return "\n".join([header, *rows]) + "\n"


def test_repeated_columns_are_merged_and_bom_tolerated():
    text = "\ufeff" + csv(
        "ops-1,Task,Done,24/Mar/26 3:15 PM,irrd,irrd-sea-vm,"
        "Ana,Ben,Ana,Maintenance,Security,Upgrade"
    )
    parsed = jira_csv.parse(text)
    assert parsed.file_errors == []
    assert parsed.row_count == 1
    (t,) = parsed.tickets
    assert t.key == "OPS-1"
    assert t.components == ["irrd", "irrd-sea-vm"]
    assert t.implementors == ["Ben", "Ana"]
    assert t.work_type == W.MAINTENANCE
    assert t.drivers == ["Security", "Upgrade"]
    assert t.resolved_at == datetime(2026, 3, 24, 15, 15, tzinfo=UTC)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("24/Mar/26 3:15 PM", datetime(2026, 3, 24, 15, 15, tzinfo=UTC)),
        ("05/Jan/2026 9:00 AM", datetime(2026, 1, 5, 9, 0, tzinfo=UTC)),
        ("2026-02-01 10:30", datetime(2026, 2, 1, 10, 30, tzinfo=UTC)),
        ("2026-02-01T10:30:00+00:00", datetime(2026, 2, 1, 10, 30, tzinfo=UTC)),
        ("yesterday", None),
    ],
)
def test_dates(raw, expected):
    assert jira_csv.parse_datetime(raw) == expected


def test_missing_required_column_is_a_file_error():
    parsed = jira_csv.parse("Issue key,Status\nOPS-1,Done\n")
    assert parsed.tickets == []
    assert any("Component/s" in e for e in parsed.file_errors)


def test_row_issues_duplicates_unknown_work_type_and_bad_dates():
    parsed = jira_csv.parse(
        csv(
            "OPS-1,Task,Done,bad date,irrd,,Ana,,,Maintenance,,",
            ",Task,Done,,irrd,,,,,,,",
            "OPS-2,Task,Done,,irrd,,,,,Chores,,",
            "ops-1,Task,Done,,dns,,Ana,,,Feature,,",
        )
    )
    assert [t.key for t in parsed.tickets] == ["OPS-2", "OPS-1"]
    ops1 = parsed.tickets[1]
    assert ops1.components == ["dns"] and ops1.work_type == W.FEATURE  # last row wins
    assert parsed.tickets[0].work_type is None
    messages = [(i.row, i.severity, i.message) for i in parsed.issues]
    assert any(r == 1 and "Resolved" in m for r, _, m in messages)
    assert any(r == 2 and s == "error" for r, s, _ in messages)
    assert any(r == 3 and "Chores" in m for r, _, m in messages)
    assert any(r == 4 and "more than once" in m for r, _, m in messages)


def test_plain_headers_and_missing_optional_columns():
    parsed = jira_csv.parse("Key,Components\nOPS-9,irrd\n")
    assert parsed.tickets[0].components == ["irrd"]
    assert {i.row for i in parsed.issues} == {0}  # no work type / resolved columns
