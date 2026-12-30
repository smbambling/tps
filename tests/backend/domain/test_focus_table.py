"""Where to focus as a compact table (D-51): rows grouped by first rule, chips, the
oldest support end, other-rule tags and record counts. Display only: the rules are
tested in test_focus.py."""

from datetime import date

from report_fixtures import TODAY, inst, lifecycle, platform, service, snap, ticket

from tps.domain import focus, priorities, report
from tps.domain.evaluate import EvidenceIndex
from tps.schemas.common import FocusFactCode as F
from tps.schemas.common import FocusRule as R
from tps.schemas.report import Finding, FocusFact, FocusItem, FocusSuggestion

FULL = {
    "observability_coverage": "operational",
    "documentation_coverage": "operational",
    "staff_proficiency": "proficient",
    "single_point_of_failure": "no",
}
HIGH = {"business_criticality": "high", **FULL}
CRIT = {"business_criticality": "critical", **FULL}
EV = EvidenceIndex(
    lifecycle={
        "rhel": [lifecycle("rhel", "7", date(2024, 6, 30))],
        "postgresql": [lifecycle("postgresql", "10", date(2022, 11, 10))],
    }
)
OS = inst("os", "rhel", "7.9", is_os_layer=True)


def dev_like():
    """9 High+ records with lifecycle risk (RHEL 7.9 on 5 platforms), one record with a
    second rule (irrd: Heavy Jira activity) and gap-vm: Not assessed with RHEL 7.9, Other
    upgrade work (D-56) and no assessment rule (D-58)."""
    vms = [
        platform("vm1", [OS, inst("db", "postgresql", "10.4")], assessment=HIGH),
        # A version each, so no two fold into one row (D-57).
        *(
            platform(
                f"vm{n}",
                [inst("os", "rhel", f"7.{n}", is_os_layer=True)],
                assessment=HIGH,
            )
            for n in range(2, 6)
        ),
        platform("crit1", [inst("db", "postgresql", "10.4")], assessment=CRIT),
        platform("crit2", [inst("db", "postgresql", "10.5")], assessment=CRIT),
        platform("gap-vm", [OS]),
    ]
    services = [
        service(
            sid,
            {"shared": [inst("db", "postgresql", "10.4")]},
            [(f"{sid}-sea", "vm2", "shared"), (f"{sid}-ams", "vm3", "shared")],
            jira=sid,
            assessment=HIGH,
        )
        for sid in ("irrd", "mon")
    ]
    tickets = [ticket(f"OPS-{n}", ["irrd"], "unplanned", "ann") for n in range(5)]
    return snap(vms, services, evidence=EV, tickets=tickets)


def rows(view):
    return [r for g in view.focus_groups for r in g.rows]


def test_default_view_groups_nine_records_under_one_rule():
    s = dev_like()
    v = expanded(s, team_id=None)
    assert [(g.rule, g.record_count, len(g.rows)) for g in v.focus_groups] == [
        (R.CRITICAL_LIFECYCLE, 9, 9),
        (R.UPGRADE_WORK, 1, 1),  # D-56: the last group
    ]
    # Counts are records, matching the list pages' line (D-51).
    assert v.focus_count == 10
    assert report.home_focus_count(s, team_id=None) == 10
    assert (
        v.focus_page.page_size == priorities.FOCUS_PAGE_SIZE == 10
        and v.focus_page.total == 10
    )
    [gap] = v.focus_groups[1].rows
    assert (gap.item_id, gap.business_criticality, [c.label for c in gap.chips]) == (
        "gap-vm",
        "not_assessed",
        ["RHEL 7.9"],
    )
    assert [w.text for w in gap.why] == [
        "1 past end"
    ] and gap.likely_unsupported is None
    # Critical first, then High; irrd's unplanned tickets add no tag (D-59).
    assert [r.item_id for r in rows(v)][:2] == ["crit1", "crit2"]
    assert all(r.observability is None for r in rows(v)[:9])
    rhel = [
        r for r in rows(v)[:9] if any(c.label.startswith("RHEL 7.") for c in r.chips)
    ]
    assert len(rhel) == 5 and {r.business_criticality for r in rhel} == {"high"}


def test_chips_are_most_severe_then_earliest_with_the_sentence_and_oldest_end():
    v = expanded(dev_like(), team_id=None)
    vm1 = next(r for r in rows(v) if r.item_id == "vm1")
    assert [c.label for c in vm1.chips] == [
        "PostgreSQL 10.4",
        "RHEL 7.9",
    ]  # 2022 before 2024
    assert vm1.chips[1].text == "RHEL 7.9: Support ended (2024-06-30)"
    assert {c.support_ends_band for c in vm1.chips} == {"red"}
    assert (vm1.oldest_end_date, vm1.oldest_months, vm1.oldest_past) == (
        date(2022, 11, 10),
        42,
        True,
    )
    vm2 = next(r for r in rows(v) if r.item_id == "vm2")
    assert (vm2.oldest_end_date, vm2.oldest_months) == (date(2024, 6, 30), 23)
    irrd = next(r for r in rows(v) if r.item_id == "irrd")
    # Instance names included (D-46 wording).
    assert (
        irrd.chips[0].text
        == "PostgreSQL 10.4: Support ended (2022-11-10) on IRRD-SEA, IRRD-AMS"
    )


def test_every_rule_on_view_gives_columns_and_groups():
    """D-58: every rule on view; Not assessed criticality is Other upgrade work only.
    D-59: no Jira tags."""
    s = dev_like()
    v = expanded(s, team_id=None)
    assert [(g.rule, g.record_count) for g in v.focus_groups] == [
        (R.CRITICAL_LIFECYCLE, 9),
        (R.UPGRADE_WORK, 1),
    ]
    assert v.focus_count == 10
    irrd = next(r for r in rows(v) if r.item_id == "irrd")
    assert irrd.observability is None and irrd.documentation == "Operational"
    [gap] = v.focus_groups[1].rows
    assert gap.item_id == "gap-vm" and [c.label for c in gap.chips] == ["RHEL 7.9"]
    assert gap.likely_unsupported is None and gap.observability is None
    # Where to focus's "Why": the first rule's findings counted by kind (D-53).
    vm1 = next(r for r in rows(v) if r.item_id == "vm1")
    assert [(w.code, w.text, w.support_ends_band) for w in vm1.why] == [
        ("support_ended", "2 past end", "red")
    ]
    # The hover adds each version's upgrade target (D-54).
    assert vm1.why[0].versions == [
        f"{c.text}, no newer release known" for c in vm1.chips
    ]
    assert [w.text for w in gap.why] == ["1 past end"]


def test_paging_at_ten_keeps_group_totals_across_pages():
    s = snap(
        [
            platform(
                f"vm{n:02}",
                [inst("os", "rhel", f"7.{n}", is_os_layer=True)],
                assessment=HIGH,
            )
            for n in range(12)
        ],
        evidence=EV,
    )
    first = expanded(s, team_id=None)
    second = expanded(s, team_id=None, focus_page=2)
    assert [len(g.rows) for g in first.focus_groups] == [10]
    assert [len(g.rows) for g in second.focus_groups] == [2]
    assert (
        first.focus_groups[0].record_count == second.focus_groups[0].record_count == 12
    )
    assert {r.item_id for r in rows(first)}.isdisjoint(r.item_id for r in rows(second))


def test_a_future_end_counts_months_until_it():
    f = Finding(
        code="support_ends_soon",
        installation_id="os",
        product_id="rhel",
        product_display_name="RHEL",
        recorded_version="v9.4",
        lifecycle_status="supported",
        support_ends_band="amber",
        support_end_date=date(2026, 9, 15),
        support_end_rule="vendor",
        installation_count=3,
    )
    item = FocusItem(
        item_type="platform",
        item_id="p",
        display_name="P",
        business_criticality="critical",
        suggestions=[
            FocusSuggestion(
                rule=R.CRITICAL_LIFECYCLE,
                facts=[FocusFact(code=F.BUSINESS_CRITICALITY, value="Critical")],
                findings=[f],
            )
        ],
    )
    r = focus.row(item, TODAY)
    assert (r.oldest_months, r.oldest_past) == (3, False)
    assert r.chips[0].label == "RHEL 9.4"  # no leading v, major.minor
    assert r.chips[0].text == (
        "RHEL 9.4: Support ends within 6 months (2026-09-15) in 3 installations"
    )


def expanded(s, **kw):
    """Priorities' Where to focus with "Show all" on: every record, paged at 10 (D-53)."""
    return priorities.priorities_view(s, focus_expanded=True, **kw)
