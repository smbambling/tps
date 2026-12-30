from datetime import date

import pytest

from tps.auth import get_current_user
from tps.db.models import ReportSnapshotRow
from tps.domain import evaluate
from tps.reporting import snapshot_builder

USER = get_current_user()


def _rows(db):
    return db.query(ReportSnapshotRow).all()


def test_save_rebuilds_and_keeps_only_latest(db, seeded):
    (row,) = _rows(db)
    assert row.created_by == USER.id and row.build_warnings == []
    snap = snapshot_builder.load(db)
    assert {p.platform_id for p in snap.platforms} == {"sea-vm", "iad-vm"}
    assert [i.instance_id for i in snap.services[0].instances] == [
        "irrd-sea-instance",
        "irrd-iad-instance",
    ]


def test_removal_disappears_from_snapshot(db, seeded):
    seeded("service", "irrd", base=1, op="remove")
    snap = snapshot_builder.load(db)
    assert snap.services == []


def test_failed_rebuild_keeps_previous_snapshot_with_warning(db, seeded, monkeypatch):
    before = snapshot_builder.load(db)

    def boom(**_):
        raise RuntimeError("evidence exploded")

    monkeypatch.setattr(evaluate, "build_snapshot", boom)
    result = seeded("team", "net", {"team_id": "net", "display_name": "Network"})
    assert result.revision == 1  # the save stands

    after = snapshot_builder.load(db)
    assert after.snapshot_id == before.snapshot_id
    (warning,) = after.build_warnings
    assert "evidence exploded" in warning.message

    monkeypatch.undo()
    assert snapshot_builder.rebuild(db, USER).build_warnings == []
    assert snapshot_builder.load(db).build_warnings == []


def test_current_builds_when_missing_or_out_of_date(db):
    assert snapshot_builder.load(db) is None
    first = snapshot_builder.current(db, USER, on=date(2026, 6, 1))
    assert first.assessment_date == date(2026, 6, 1)
    same = snapshot_builder.current(db, USER, on=date(2026, 6, 1))
    assert same.snapshot_id == first.snapshot_id
    later = snapshot_builder.current(db, USER, on=date(2026, 6, 2))
    assert later.snapshot_id != first.snapshot_id and len(_rows(db)) == 1


def test_current_raises_when_nothing_can_be_built(db, monkeypatch):
    monkeypatch.setattr(evaluate, "build_snapshot", lambda **_: 1 / 0)
    with pytest.raises(snapshot_builder.SnapshotUnavailable):
        snapshot_builder.current(db, USER)


def test_a_snapshot_stored_in_an_older_format_is_rebuilt(db, seeded):
    (row,) = _rows(db)
    payload = dict(row.payload)
    payload["services"] = [
        {**s, "instances": [{**i, "environments": ["prod"]} for i in s["instances"]]}
        for s in payload["services"]
    ]
    row.payload = payload
    db.commit()
    assert snapshot_builder.load(db) is None
    snap = snapshot_builder.current(db, USER, on=snapshot_builder.today())
    assert [i.instance_id for i in snap.services[0].instances] == [
        "irrd-sea-instance",
        "irrd-iad-instance",
    ]


def test_a_snapshot_stored_before_update_links_is_rebuilt(db, seeded):
    """D-49: `update_to_url` is required, so a snapshot stored without it is rebuilt."""
    (row,) = _rows(db)
    payload = dict(row.payload)

    def drop(insts):
        return [{k: v for k, v in i.items() if k != "update_to_url"} for i in insts]

    payload["services"] = [
        {
            **s,
            "instances": [
                {**i, "installations": drop(i["installations"])} for i in s["instances"]
            ],
        }
        for s in payload["services"]
    ]
    assert payload["services"][0]["instances"][0]["installations"]
    row.payload = payload
    db.commit()
    assert snapshot_builder.load(db) is None
    snap = snapshot_builder.current(db, USER, on=snapshot_builder.today())
    assert snap.services[0].instances[0].installations[0].update_to_url is None
