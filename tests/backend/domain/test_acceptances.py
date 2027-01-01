"""Risk acceptance (D-96): domain/acceptances.py. Facts only; never a rule, order or count."""

from datetime import UTC, date, datetime

import pytest
from report_fixtures import NOW, PRODUCTS, inst, platform, service, team
from test_report_views import EV

from tps.domain import acceptances, priorities
from tps.domain.evaluate import build_snapshot
from tps.schemas.acceptances import (
    FindingKey,
    HistoryEntry,
    StoredAcceptance,
    StoredFinding,
)
from tps.schemas.changesets import ChangeRequest

ON = date(2026, 6, 1)  # report_fixtures.TODAY: RHEL 7 past end, RHEL 8 ends 2026-09-30


def _rhel(pid: str, version: str, team_id: str = "ops", **kw):
    return platform(pid, [inst("os", "rhel", version, is_os_layer=True)], team_id=team_id, **kw)


def _snap(platforms, services=(), on: date = ON):
    return build_snapshot(
        snapshot_id="s",
        assessment_date=on,
        generated_at=NOW,
        teams=[team("ops", "Ops"), team("net", "Network")],
        products=PRODUCTS,
        platforms=list(platforms),
        services=list(services),
        evidence=EV,
        tickets=[],
    )


def _key(rid: str, line: str, product: str = "rhel", kind="platform") -> FindingKey:
    return FindingKey(
        record_kind=kind, record_id=rid, finding_type="support", product_id=product, line=line
    )


def _acc(
    aid: str,
    keys,
    until: date = date(2026, 12, 31),
    *,
    accepted_as="support_ended",
    history=(),
) -> StoredAcceptance:
    at = datetime(2026, 5, 1, tzinfo=UTC)
    return StoredAcceptance(
        acceptance_id=aid,
        name=aid.replace("-", " ").title(),
        reason="Migration planned",
        accepted_until=until,
        revision=len(history) + 1,
        created_by="u",
        created_at=at,
        updated_by="u",
        updated_at=at,
        findings=[
            StoredFinding(
                key=k, accepted_as=accepted_as, record_name=k.record_id.upper(), label="x"
            )
            for k in keys
        ],
        history=list(history),
    )


def _rows(view):
    return [r for g in view.focus_groups for r in g.rows]


def test_a_findings_key_is_record_type_and_lifecycle_line():
    s = _snap([_rhel("a", "7.9")])
    (f,) = acceptances.acceptable(s).values()
    assert f.key == _key("a", "7")
    assert (f.code, f.label, f.record_name, f.team_id) == ("support_ended", "RHEL 7.9", "A", "ops")


def test_one_acceptance_several_findings_across_records_and_teams():
    s = _snap([_rhel("a", "7.9"), _rhel("b", "7.9"), _rhel("c", "7.9", team_id="net")])
    a = _acc("centos-7", [_key("a", "7"), _key("c", "7")])
    present = acceptances.acceptable(s)
    sm = acceptances.summary(a, present, acceptances.teams(s), ON)
    assert (sm.state, sm.present_count, sm.record_count, sm.team_ids) == (
        "active",
        2,
        2,
        ["net", "ops"],
    )
    v = priorities.priorities_view(s, team_id=None, focus_expanded=True, accepted=[a])
    (row,) = _rows(v)  # a, b and c fold into one row (D-57)
    (ra,) = row.acceptances
    assert ra.record_ids == ["a", "c"] and ra.text == "Accepted until 2026-12-31"
    assert ra.others == []
    # The team filter: the net team sees it too; an acceptance covering only ops does not.
    only_ops = _acc("ops-only", [_key("a", "7")])
    net = priorities.priorities_view(s, team_id="net", accepted=[a, only_ops])
    assert [r.acceptance_id for r in net.accepted_risk.rows] == ["centos-7"]


def test_ends_soon_turning_support_ended_stays_covered():
    soon = _snap([_rhel("a", "8.10")])
    (f,) = acceptances.acceptable(soon).values()
    assert f.code == "support_ends_soon" and f.key.line == "8"
    a = _acc("rhel-8", [f.key], until=date(2027, 3, 31), accepted_as="support_ends_soon")
    later = _snap([_rhel("a", "8.10")], on=date(2026, 10, 15))
    present = acceptances.acceptable(later)
    assert acceptances.state(a, present, date(2026, 10, 15)) == "active"
    (ra,) = _rows(priorities.priorities_view(later, team_id=None, accepted=[a]))[0].acceptances
    assert ra.covered == ["RHEL 8.10 (accepted while Ends soon)"]
    (fv,) = acceptances.findings_view(a, present)
    assert fv.code == "support_ended" and fv.accepted_while == "accepted while Ends soon"


def test_a_patch_keeps_it_an_upgrade_closes_it_another_line_past_end_is_unaccepted():
    a = _acc("rhel-7", [_key("a", "7")])
    patched = _snap([_rhel("a", "7.10")])
    assert acceptances.state(a, acceptances.acceptable(patched), ON) == "active"

    upgraded = _snap([_rhel("a", "9.4")])
    present = acceptances.acceptable(upgraded)
    assert acceptances.state(a, present, ON) == "closed"
    (fv,) = acceptances.findings_view(a, present)
    assert not fv.present and fv.text == "x on A: No longer needed"

    moved = _snap([_rhel("a", "8.10")])  # ends soon: a new finding nobody accepted
    assert acceptances.state(a, acceptances.acceptable(moved), ON) == "closed"
    (row,) = _rows(priorities.priorities_view(moved, team_id=None, accepted=[a]))
    assert row.acceptances == []


def test_a_new_finding_on_a_covered_record_is_not_covered():
    s = _snap(
        [
            platform(
                "a", [inst("os", "rhel", "7.9", is_os_layer=True), inst("db", "postgresql", "10.4")]
            )
        ]
    )
    a = _acc("rhel-7", [_key("a", "7")])
    (ra,) = _rows(priorities.priorities_view(s, team_id=None, accepted=[a]))[0].acceptances
    assert ra.covered == ["RHEL 7.9"]
    found = acceptances.for_records(acceptances.acceptable(s), [("platform", "a")], [a], ON)
    assert [(f.label, f.accepted_by) for f in found] == [
        ("RHEL 7.9", ["Rhel 7"]),
        ("PostgreSQL 10.4", []),
    ]


def test_a_service_finding_is_keyed_once_across_instances():
    s = _snap(
        [_rhel("h", "9.4")],
        [
            service(
                "irrd",
                {"p": [inst("db", "postgresql", "10.4")]},
                [("x", "h", "p"), ("y", "h", "p")],
            )
        ],
    )
    keys = [k for k in acceptances.acceptable(s) if k.record_kind == "service"]
    assert keys == [_key("irrd", "10", "postgresql", "service")]


def test_every_finding_gone_is_closed_and_left_out_of_the_panel():
    s = _snap([_rhel("a", "9.4"), _rhel("b", "7.9")])
    closed = _acc("gone", [_key("a", "7")])
    ended = _acc("ended", [_key("b", "7")], until=date(2026, 5, 31))
    present = acceptances.acceptable(s)
    assert acceptances.state(closed, present, ON) == "closed"
    assert acceptances.state(ended, present, ON) == "ended"
    p = acceptances.panel([closed, ended], present, acceptances.teams(s), ON, team_id=None)
    assert [(r.acceptance_id, r.column_key, r.text) for r in p.rows] == [
        ("ended", "ended", "Acceptance ended 2026-05-31")
    ]
    (row,) = _rows(priorities.priorities_view(s, team_id=None, accepted=[closed, ended]))
    assert [x.state for x in row.acceptances] == ["ended"]


def test_the_panel_places_by_end_date_ended_first():
    s = _snap([_rhel("a", "7.9")])
    k = [_key("a", "7")]
    accs = [
        _acc("later", k, date(2027, 9, 1)),
        _acc("q2", k, date(2026, 6, 30)),
        _acc("q1-next", k, date(2027, 2, 1)),
        _acc("ended", k, date(2026, 1, 1)),
    ]
    p = acceptances.panel(accs, acceptances.acceptable(s), acceptances.teams(s), ON, team_id=None)
    assert [c.key for c in p.columns] == [
        "ended",
        "2026-Q2",
        "2026-Q3",
        "2026-Q4",
        "2027-Q1",
        "later",
    ]
    assert [c.label for c in p.columns][0] == "Ended" and p.columns[-1].label == "Q2 2027+"
    assert [(r.acceptance_id, r.column_key) for r in p.rows] == [
        ("ended", "ended"),
        ("q2", "2026-Q2"),
        ("q1-next", "2027-Q1"),
        ("later", "later"),
    ]
    assert (p.active_count, p.ended_count) == (3, 1)


def test_renewals_count_saves_that_moved_the_end_later():
    at = datetime(2026, 1, 1, tzinfo=UTC)

    def h(rev: int, until: date) -> HistoryEntry:
        return HistoryEntry(
            revision=rev, accepted_until=until, reason="r", findings=[], saved_by="u", saved_at=at
        )

    a = _acc(
        "x",
        [_key("a", "7")],
        date(2027, 6, 30),
        history=[h(1, date(2026, 6, 30)), h(2, date(2026, 6, 30)), h(3, date(2026, 12, 31))],
    )
    assert acceptances.renewals(a) == 2
    assert [v.revision for v in acceptances.history_view(a)] == [3, 2, 1]


def test_an_acceptance_never_changes_rows_rules_groups_order_or_counts():
    s = _snap(
        [
            _rhel("a", "7.9", assessment={"business_criticality": "critical"}),
            _rhel("b", "8.10"),
            platform("c", [inst("db", "postgresql", "10.4")]),
        ]
    )
    accs = [
        _acc("one", [_key("a", "7"), _key("b", "8")]),
        _acc("two", [_key("c", "10", "postgresql")]),
    ]
    plain = priorities.priorities_view(s, team_id=None, focus_expanded=True)
    with_acc = priorities.priorities_view(s, team_id=None, focus_expanded=True, accepted=accs)
    assert any(r.acceptances for r in _rows(with_acc))

    def strip(v):
        d = v.model_dump()
        d.pop("accepted_risk")
        for g in d["focus_groups"]:
            for r in g["rows"]:
                r.pop("acceptances")
        return d

    assert strip(with_acc) == strip(plain)


# --- Preview rules ---


def _req(payload, *, op="upsert", base=0, target="centos-7"):
    return ChangeRequest(
        target_type="risk_acceptance",
        target_id=target,
        operation=op,
        base_revision=base,
        payload=payload,
    )


def _payload(keys, until="2026-12-31", aid="centos-7"):
    return {
        "acceptance_id": aid,
        "name": "CentOS 7",
        "reason": "Q2 migration",
        "accepted_until": until,
        "findings": [k.model_dump() for k in keys],
    }


def _codes(preview):
    return {(i.code, i.severity) for i in preview.impacts}


def test_create_blocks_an_end_date_not_after_the_assessment_date_and_unknown_findings():
    s = _snap([_rhel("a", "7.9")])
    present = acceptances.acceptable(s)
    ok = acceptances.evaluate(_req(_payload([_key("a", "7")])), None, present, ON)
    assert not ok.preview.is_blocked
    assert [f.accepted_as for f in ok.findings] == ["support_ended"]
    assert {d.path for d in ok.preview.diffs} >= {"name", "accepted_until", "findings"}

    bad = acceptances.evaluate(
        _req(_payload([_key("a", "7"), _key("a", "9")], until=ON.isoformat())), None, present, ON
    )
    assert {
        ("end_date_not_after_assessment", "blocking"),
        ("finding_not_in_snapshot", "blocking"),
    } <= _codes(bad.preview)
    none = acceptances.evaluate(_req(_payload([])), None, present, ON)
    assert ("no_findings", "blocking") in _codes(none.preview)
    taken = acceptances.evaluate(_req(_payload([_key("a", "7")])), None, present, ON, taken=True)
    assert ("id_taken", "blocking") in _codes(taken.preview)


def test_edit_warns_an_unticked_finding_and_keeps_a_gone_one():
    s = _snap([_rhel("a", "7.9"), _rhel("b", "7.9"), _rhel("c", "9.4")])
    present = acceptances.acceptable(s)
    current = _acc("centos-7", [_key("a", "7"), _key("b", "7"), _key("c", "7")])
    # b is unticked (still present: warned); c is gone (kept, no block).
    e = acceptances.evaluate(
        _req(_payload([_key("a", "7"), _key("c", "7")]), base=1), current, present, ON
    )
    assert _codes(e.preview) == {("finding_unaccepted", "warning")}
    assert "B" in e.preview.impacts[0].message
    assert [f.key.record_id for f in e.findings] == ["a", "c"]
    assert [(d.path, d.change_type) for d in e.preview.diffs if d.path.startswith("findings")] == [
        ("findings[platform:b/support/rhel/7]", "removed")
    ]
    removal = acceptances.evaluate(_req({}, op="remove", base=1), current, present, ON)
    assert _codes(removal.preview) == {("finding_unaccepted", "warning")}
    assert removal.preview.impacts[0].message.startswith("2 findings will no longer be accepted")


def test_a_finding_another_acceptance_covers_is_noted():
    s = _snap([_rhel("a", "7.9")])
    other = _acc("other", [_key("a", "7")])
    e = acceptances.evaluate(
        _req(_payload([_key("a", "7")])), None, acceptances.acceptable(s), ON, others=[other]
    )
    assert _codes(e.preview) == {("finding_also_accepted", "info")}


@pytest.mark.parametrize("field", ["name", "reason"])
def test_blank_name_or_reason_is_invalid(field):
    from pydantic import ValidationError

    p = _payload([_key("a", "7")])
    p[field] = "  "
    with pytest.raises(ValidationError):
        acceptances.evaluate(_req(p), None, {}, ON)
