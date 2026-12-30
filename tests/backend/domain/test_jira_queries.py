"""The Jira page's JQL and setup facts (D-50): pure, built from TPS data."""

from datetime import UTC, date, datetime

from tps.domain import jira_queries as q
from tps.schemas.evidence import JiraTicket
from tps.schemas.jira import JiraFieldIds, JiraProject

OPS = [JiraProject(key="OPS", purpose="Planned work"), JiraProject(key="OPSI")]
ON = date(2026, 12, 27)


def test_quoting_names_with_spaces_quotes_and_hyphens():
    assert q.quote("sea-okd-primary") == '"sea-okd-primary"'
    assert q.quote("Tech  debt") == '"Tech debt"'
    assert q.quote('say "hi"') == '"say \\"hi\\""'
    assert q.quote("back\\slash") == '"back\\\\slash"'
    assert q.value_list(["a b", "c-d"]) == '("a b", "c-d")'


def test_field_ids_win_over_names():
    names = JiraFieldIds()
    assert q.field_ref("work_type", names) == '"Operations Portfolio Work Type"'
    ids = JiraFieldIds(
        work_type="cf[10101]", drivers="customfield_10102", implementors="10103"
    )
    assert q.field_ref("work_type", ids) == "cf[10101]"
    assert q.field_ref("drivers", ids) == "cf[10102]"
    assert q.field_ref("implementors", ids) == "cf[10103]"
    # An invalid ID never reaches a query: the field's name is written instead.
    assert (
        q.field_ref("drivers", JiraFieldIds(drivers="Drivers"))
        == '"Operations Portfolio Drivers"'
    )


def test_setup_queries_two_projects_every_component_and_value():
    qs = {
        x.query_id: x.jql
        for x in q.setup_queries(
            OPS, JiraFieldIds(), ["irrd", "Sea OKD", "irrd"], ["Security", "Tech debt"]
        )
    }
    assert (
        qs["setup_components"]
        == 'project in ("OPS", "OPSI") AND component in ("irrd", "Sea OKD")'
    )
    assert qs["setup_work_types"].endswith(
        '"Operations Portfolio Work Type" in ("Feature", "Maintenance", "Unplanned")'
    )
    assert qs["setup_drivers"].endswith(
        '"Operations Portfolio Drivers" in ("Security", "Tech debt")'
    )
    assert (
        qs["setup_implementors"]
        == 'project in ("OPS", "OPSI") AND "Implementors" is not EMPTY'
    )
    assert q.setup_queries([], JiraFieldIds(), ["irrd"], ["Security"]) == []


def test_export_quarters_follow_overview_window():
    # Dec 2026: Jan–Dec 2026, four whole quarters.
    assert q.export_periods(ON) == [
        (date(2026, 1, 1), date(2026, 4, 1)),
        (date(2026, 4, 1), date(2026, 7, 1)),
        (date(2026, 7, 1), date(2026, 10, 1)),
        (date(2026, 10, 1), date(2027, 1, 1)),
    ]
    # Mid-quarter: Dec 2025 alone, three whole quarters, then Oct–Nov 2026.
    mid = q.export_periods(date(2026, 11, 15))
    assert mid[0] == (date(2025, 12, 1), date(2026, 1, 1))
    assert mid[-1] == (date(2026, 10, 1), date(2026, 12, 1))
    assert len(mid) == 5
    [first, *_, last] = q.export_queries(OPS, ON)
    assert first.title == "Jan–Mar 2026" and last.last_day == date(2026, 12, 31)
    assert first.jql == (
        'project in ("OPS", "OPSI") AND component is not EMPTY AND statusCategory = Done '
        'AND resolved >= "2026-01-01" AND resolved < "2026-04-01" ORDER BY resolved ASC'
    )


def test_quality_queries_include_unknown_components():
    ids = JiraFieldIds(work_type="cf[1]", implementors="cf[3]")
    qs = {x.query_id: x.jql for x in q.quality_queries(OPS, ids, ["irrd", "dns"], ON)}
    base = (
        'project in ("OPS", "OPSI") AND statusCategory = Done '
        'AND resolved >= "2026-01-01" AND resolved < "2027-01-01"'
    )
    assert qs["quality_no_work_type"] == f"{base} AND cf[1] is EMPTY"
    assert qs["quality_no_component"] == f"{base} AND component is EMPTY"
    assert (
        qs["quality_no_participant"]
        == f"{base} AND assignee is EMPTY AND cf[3] is EMPTY"
    )
    assert qs["quality_unknown_components"] == (
        f'{base} AND component is not EMPTY AND component not in ("dns", "irrd")'
    )


def _t(
    key: str, comps: list[str], drivers: list[str] = (), on: date | None = None
) -> JiraTicket:
    when = datetime(on.year, on.month, on.day, tzinfo=UTC) if on else None
    return JiraTicket(
        key=key, components=comps, drivers=list(drivers), resolved_at=when
    )


def test_setup_facts_last_seen_per_project():
    tickets = [
        _t("OPS-1", ["irrd"], ["Security"], date(2026, 3, 1)),
        _t("OPS-2", ["IRRD"], [], date(2026, 5, 1)),
        _t("OPSI-7", ["irrd"], ["security"], None),
    ]
    records = [
        q.RecordComponent("service", "irrd", "IRRd", "irrd"),
        q.RecordComponent("platform", "sea-vm", "SEA-VM", None),
        q.RecordComponent("platform", "iad-vm", "IAD-VM", "iad-vm"),
    ]
    g = q.guide(
        on=ON,
        projects=OPS,
        ids=JiraFieldIds(),
        records=records,
        drivers=["Security", "Incident"],
        tickets=tickets,
    )
    by = {c.record_id: c for c in g.components}
    assert [(s.project, s.last_seen) for s in by["irrd"].seen] == [
        ("OPS", date(2026, 5, 1)),
        ("OPSI", None),
    ]
    assert by["irrd"].not_seen_in == []
    assert by["iad-vm"].not_seen_in == ["OPS", "OPSI"]
    assert by["sea-vm"].jira_component is None and by["sea-vm"].seen == []
    drivers = {
        v.value: v for v in next(f for f in g.fields if f.field == "drivers").values
    }
    assert [s.project for s in drivers["Security"].seen] == ["OPS", "OPSI"]
    assert drivers["Incident"].not_seen_in == ["OPS", "OPSI"]
    setup = {x.query_id: x.jql for x in g.setup_queries}
    assert 'component in ("iad-vm", "irrd")' in setup["setup_components"]
    assert len(g.export_queries) == 4 and len(g.quality_queries) == 4
    empty = q.guide(
        on=ON, projects=[], ids=JiraFieldIds(), records=records, drivers=[], tickets=[]
    )
    assert empty.setup_queries == empty.export_queries == empty.quality_queries == []


def test_ticket_project_from_issue_key():
    assert q.ticket_project("ops-12") == "OPS"
    assert q.ticket_project("MY_PROJ-3") == "MY_PROJ"


def test_projects_preview_blocks_bad_keys_and_ids_and_notes_tickets():
    p = q.projects_preview(
        current=[JiraProject(key="OLD")],
        current_ids=JiraFieldIds(),
        proposed=[
            JiraProject(key=" ops "),
            JiraProject(key="OPS"),
            JiraProject(key="9X"),
        ],
        proposed_ids=JiraFieldIds(work_type="Work Type"),
        base_revision=0,
        ticket_counts={"OLD": 4},
    )
    codes = {i.code: i for i in p.impacts}
    assert codes["duplicate_project_key"].affected_ids == ["OPS"]
    assert codes["invalid_project_key"].affected_ids == ["9X"]
    assert codes["invalid_field_id"].severity == "blocking"
    assert codes["project_has_tickets"].severity == "info"
    assert p.is_blocked
    ok = q.projects_preview(
        current=[],
        current_ids=JiraFieldIds(),
        proposed=OPS,
        proposed_ids=JiraFieldIds(drivers="customfield_10102"),
        base_revision=0,
        ticket_counts={},
    )
    assert not ok.is_blocked and ok.diffs
