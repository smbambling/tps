"""Risk acceptance API (D-96): preview → save through /changes, reads, Priorities."""

from datetime import date, timedelta

from tps.reporting.snapshot_builder import today

API = "/api/v1"


def _setup(save):
    save("team", "ops", {"team_id": "ops", "display_name": "Ops"})
    save(
        "software_product",
        "centos",
        {
            "product_id": "centos",
            "display_name": "CentOS",
            "purpose": "x",
            "operating_system": True,
            "lifecycle_source": "manual",
            "manual_lifecycle": [{"version_line": "7", "support_end_date": "2024-06-30"}],
        },
    )
    for pid in ("cent-a", "cent-b"):
        save(
            "platform",
            pid,
            {
                "platform_id": pid,
                "display_name": pid.upper(),
                "category": "vm",
                "platform_model": "layered",
                "team_id": "ops",
                "installations": [
                    {
                        "installation_id": "os",
                        "product_id": "centos",
                        "recorded_version": "7.9",
                        "is_os_layer": True,
                    }
                ],
            },
        )


def _key(rid: str) -> dict:
    return {
        "record_kind": "platform",
        "record_id": rid,
        "finding_type": "support",
        "product_id": "centos",
        "line": "7",
    }


def _change(payload, *, base=0, op="upsert", target="q2-centos"):
    return {
        "target_type": "risk_acceptance",
        "target_id": target,
        "operation": op,
        "base_revision": base,
        "payload": payload,
    }


def _payload(keys, until: date, reason="Q2 CentOS migration"):
    return {
        "acceptance_id": "q2-centos",
        "name": "Q2 CentOS migration",
        "reason": reason,
        "accepted_until": until.isoformat(),
        "findings": keys,
    }


def _codes(preview) -> set[tuple[str, str]]:
    return {(i["code"], i["severity"]) for i in preview["impacts"]}


def test_create_read_and_priorities(client, save):
    _setup(save)
    until = today() + timedelta(days=90)
    found = client.get(
        f"{API}/acceptances/findings", params={"record": ["platform:cent-a", "platform:nope"]}
    ).json()
    assert [f["key"] for f in found["findings"]] == [_key("cent-a")]
    assert found["findings"][0]["label"] == "CentOS 7.9"
    assert found["unknown"] == ["platform:nope"]
    assert (
        client.get(f"{API}/ids/suggest", params={"kind": "risk_acceptance", "name": "Q2 CentOS"})
    ).json() == {"id": "q2-centos"}

    change = _change(_payload([_key("cent-a"), _key("cent-b")], until))
    preview = client.post(f"{API}/changes/preview", json=change).json()
    assert preview["target_type"] == "risk_acceptance" and not _codes(preview)
    saved = client.post(f"{API}/changes/save", json=change)
    assert saved.status_code == 200 and saved.json()["revision"] == 1

    listing = client.get(f"{API}/acceptances").json()
    (item,) = listing["items"]
    assert (item["state"], item["present_count"], item["record_count"], item["created_by"]) == (
        "active",
        2,
        2,
        "local-user",
    )
    assert client.get(f"{API}/acceptances", params={"state": "ended"}).json()["items"] == []
    assert client.get(f"{API}/acceptances", params={"q": "cent-b"}).json()["items"]
    assert client.get(f"{API}/acceptances", params={"team_id": "net"}).json()["total"] == 0

    detail = client.get(f"{API}/acceptances/q2-centos").json()
    assert [f["text"] for f in detail["findings"]] == [
        "CentOS 7.9: Support ended (2024-06-30) on CENT-A",
        "CentOS 7.9: Support ended (2024-06-30) on CENT-B",
    ]
    assert detail["history"] == [] and detail["renewals"] == 0
    assert client.get(f"{API}/acceptances/nope").status_code == 404

    p = client.get(f"{API}/report/priorities").json()
    (row,) = [r for g in p["focus_groups"] for r in g["rows"]]
    (ra,) = row["acceptances"]
    assert ra["text"] == f"Accepted until {until.isoformat()}"
    assert ra["record_ids"] == ["cent-a", "cent-b"]
    (panel_row,) = p["accepted_risk"]["rows"]
    assert p["accepted_risk"]["columns"][0] == {"key": "ended", "label": "Ended"}
    assert panel_row["acceptance_id"] == "q2-centos" and panel_row["state"] == "active"


def test_blocking_warnings_409_history_and_removal(client, save):
    _setup(save)
    until = today() + timedelta(days=90)
    client.post(
        f"{API}/changes/save", json=_change(_payload([_key("cent-a"), _key("cent-b")], until))
    )

    not_after = _change(_payload([_key("cent-a")], today()), base=1)
    blocked = client.post(f"{API}/changes/save", json=not_after)
    assert blocked.status_code == 422
    preview = blocked.json()["detail"]["preview"]
    assert ("end_date_not_after_assessment", "blocking") in _codes(preview)

    unknown = {**_key("cent-a"), "line": "8"}
    bad = client.post(
        f"{API}/changes/preview",
        json=_change(_payload([_key("cent-a"), unknown], until), base=1),
    ).json()
    assert ("finding_not_in_snapshot", "blocking") in _codes(bad)

    renewed = today() + timedelta(days=200)
    edit = _change(_payload([_key("cent-a")], renewed, reason="Slipped"), base=1)
    assert _codes(client.post(f"{API}/changes/preview", json=edit).json()) == {
        ("finding_unaccepted", "warning")
    }
    assert client.post(f"{API}/changes/save", json=edit).json()["revision"] == 2
    stale = client.post(f"{API}/changes/save", json=edit)
    assert stale.status_code == 409
    assert stale.json()["detail"]["message"] == "This record changed. Reload it."

    detail = client.get(f"{API}/acceptances/q2-centos").json()
    assert (detail["renewals"], detail["reason"], detail["finding_count"]) == (1, "Slipped", 1)
    (h,) = detail["history"]
    assert (h["revision"], h["accepted_until"], h["reason"]) == (
        1,
        until.isoformat(),
        "Q2 CentOS migration",
    )
    assert h["findings"] == ["CentOS 7.9 on CENT-A", "CentOS 7.9 on CENT-B"]

    removal = _change({}, base=2, op="remove")
    assert _codes(client.post(f"{API}/changes/preview", json=removal).json()) == {
        ("finding_unaccepted", "warning")
    }
    assert client.post(f"{API}/changes/save", json=removal).json()["revision"] is None
    assert client.get(f"{API}/acceptances").json()["items"] == []


def test_upgrading_one_marks_it_no_longer_needed(client, save):
    _setup(save)
    until = today() + timedelta(days=90)
    client.post(
        f"{API}/changes/save", json=_change(_payload([_key("cent-a"), _key("cent-b")], until))
    )
    platform = client.get(f"{API}/platforms/cent-a").json()
    payload = {k: v for k, v in platform.items() if k != "meta"}
    payload["installations"][0]["recorded_version"] = "9.4"
    save("platform", "cent-a", payload, base=platform["meta"]["revision"])
    detail = client.get(f"{API}/acceptances/q2-centos").json()
    assert (detail["state"], detail["present_count"], detail["no_longer_needed_count"]) == (
        "active",
        1,
        1,
    )
    assert [f["present"] for f in detail["findings"]] == [True, False]


def test_summary_is_unchanged(client, save):
    _setup(save)

    def home() -> dict:
        h = client.get(f"{API}/report/home").json()
        h.pop("meta")
        return h

    before = home()
    until = today() + timedelta(days=90)
    client.post(f"{API}/changes/save", json=_change(_payload([_key("cent-a")], until)))
    assert home() == before
