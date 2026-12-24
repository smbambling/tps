CSV = (
    "Issue key,Status,Resolved,Component/s,Component/s,Assignee,Custom field (Implementors),"
    "Custom field (Operations Portfolio Work Type),Custom field (Operations Portfolio Drivers)\n"
    "OPS-1,Done,24/Mar/26 3:15 PM,irrd,sea-vm,Ana,Ben,Maintenance,Security\n"
    "OPS-2,Done,25/Mar/26 9:00 AM,irrd,,Ana,,Unplanned,Snacks\n"
    "OPS-3,Done,25/Mar/26 9:00 AM,nowhere,,Cy,,Feature,\n"
)


def test_preview_import_and_completed_work(client, seeded, service_payload, db):
    seeded("service", "irrd", {**service_payload, "jira_component": "irrd"}, base=1)
    seeded(
        "platform",
        "sea-vm",
        {
            "platform_id": "sea-vm",
            "display_name": "SEA-VM",
            "category": "vm",
            "platform_model": "layered",
            "team_id": "ops",
            "jira_component": "sea-vm",
        },
        base=1,
    )
    upload = {"filename": "q1.csv", "content": CSV}
    preview = client.post("/api/v1/jira/imports/preview", json=upload).json()
    assert (preview["new_count"], preview["ticket_count"]) == (3, 3)
    assert [u["key"] for u in preview["unattributed"]] == ["OPS-3"]
    assert [d["value"] for d in preview["unknown_drivers"]] == ["Snacks"]
    assert client.get("/api/v1/jira/status").json()["ticket_count"] == 0  # nothing written

    done = client.post("/api/v1/jira/imports", json=upload)
    assert done.status_code == 200
    again = client.post("/api/v1/jira/imports", json=upload).json()["report"]
    assert (again["new_count"], again["unchanged_count"]) == (0, 3)  # upsert by key

    status = client.get("/api/v1/jira/status").json()
    assert status["ticket_count"] == 3 and status["last_import"]["report"]["filename"] == "q1.csv"
    assert len(client.get("/api/v1/jira/imports").json()) == 2

    rows = {r["record_id"]: r for r in client.get("/api/v1/report/completed-work").json()["rows"]}
    irrd = rows["irrd"]
    assert irrd["ticket_count"] == 2 and irrd["shared_ticket_count"] == 1
    sea = {i["record_id"]: i for i in irrd["instances"]}["irrd-sea-instance"]
    assert sea["ticket_count"] == 1
    assert rows["sea-vm"]["ticket_count"] == 1
    assert irrd["participants"] == ["Ana", "Ben"]


def test_file_errors_block_import(client):
    bad = {"filename": "x.csv", "content": "Status\nDone\n"}
    assert client.post("/api/v1/jira/imports/preview", json=bad).json()["file_errors"]
    resp = client.post("/api/v1/jira/imports", json=bad)
    assert resp.status_code == 422 and resp.json()["detail"]["report"]["file_errors"]


def test_drivers_edit_flow_and_conflict(client):
    current = client.get("/api/v1/jira/drivers").json()
    assert current["revision"] == 0 and "Lifecycle/EOL" in current["values"]
    change = {"base_revision": 0, "values": [*current["values"], "Snacks"]}
    preview = client.post("/api/v1/jira/drivers/preview", json=change).json()
    assert preview["diffs"] and not any(i["severity"] == "blocking" for i in preview["impacts"])
    saved = client.post("/api/v1/jira/drivers/save", json=change).json()
    assert saved["revision"] == 1
    assert client.get("/api/v1/jira/drivers").json()["values"][-1] == "Snacks"
    stale = client.post("/api/v1/jira/drivers/save", json=change)
    assert stale.status_code == 409
    dupes = {"base_revision": 1, "values": ["A", "a"]}
    assert client.post("/api/v1/jira/drivers/save", json=dupes).status_code == 422
