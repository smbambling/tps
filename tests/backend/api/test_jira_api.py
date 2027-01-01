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
    upload = {"files": [{"filename": "q1.csv", "content": CSV}]}
    preview = client.post("/api/v1/jira/imports/preview", json=upload).json()
    assert (preview["new_count"], preview["ticket_count"]) == (3, 3)
    assert [u["key"] for u in preview["unattributed"]] == ["OPS-3"]
    assert [d["value"] for d in preview["unknown_drivers"]] == ["Snacks"]
    assert (
        client.get("/api/v1/jira/status").json()["ticket_count"] == 0
    )  # nothing written

    done = client.post("/api/v1/jira/imports", json=upload)
    assert done.status_code == 200
    again = client.post("/api/v1/jira/imports", json=upload).json()["report"]
    assert (again["new_count"], again["unchanged_count"]) == (0, 3)  # upsert by key

    status = client.get("/api/v1/jira/status").json()
    assert status["ticket_count"] == 3
    assert status["last_import"]["report"]["files"][0]["filename"] == "q1.csv"
    assert len(client.get("/api/v1/jira/imports").json()) == 2
    # D-92 §1: Summary names the latest import's date.
    read = client.get("/api/v1/report/home").json()["read_dates"]["jira"]
    assert read == client.get("/api/v1/jira/imports").json()[0]["imported_at"]

    rows = {
        r["record_id"]: r
        for r in client.get("/api/v1/report/completed-work").json()["rows"]
    }
    irrd = rows["irrd"]
    assert irrd["ticket_count"] == 2 and irrd["shared_ticket_count"] == 1
    sea = {i["record_id"]: i for i in irrd["instances"]}["irrd-sea-instance"]
    assert sea["ticket_count"] == 1
    assert rows["sea-vm"]["ticket_count"] == 1
    assert irrd["participants"] == ["Ana", "Ben"]


def test_file_errors_block_import(client):
    bad = {"filename": "x.csv", "content": "Status\nDone\n"}
    good = {"filename": "q1.csv", "content": CSV}
    batch = {"files": [good, bad]}
    files = client.post("/api/v1/jira/imports/preview", json=batch).json()["files"]
    assert [(f["filename"], bool(f["file_errors"])) for f in files] == [
        ("q1.csv", False),
        ("x.csv", True),
    ]
    resp = client.post("/api/v1/jira/imports", json=batch)
    assert (
        resp.status_code == 422
        and resp.json()["detail"]["report"]["files"][1]["file_errors"]
    )
    assert (
        client.get("/api/v1/jira/status").json()["ticket_count"] == 0
    )  # one import, or none


def test_drivers_edit_flow_and_conflict(client):
    current = client.get("/api/v1/jira/drivers").json()
    assert current["revision"] == 0 and "Lifecycle/EOL" in current["values"]
    change = {"base_revision": 0, "values": [*current["values"], "Snacks"]}
    preview = client.post("/api/v1/jira/drivers/preview", json=change).json()
    assert preview["diffs"] and not any(
        i["severity"] == "blocking" for i in preview["impacts"]
    )
    saved = client.post("/api/v1/jira/drivers/save", json=change).json()
    assert saved["revision"] == 1
    assert client.get("/api/v1/jira/drivers").json()["values"][-1] == "Snacks"
    stale = client.post("/api/v1/jira/drivers/save", json=change)
    assert stale.status_code == 409
    dupes = {"base_revision": 1, "values": ["A", "a"]}
    assert client.post("/api/v1/jira/drivers/save", json=dupes).status_code == 422


def test_projects_edit_flow_conflict_and_guide(client, seeded, service_payload):
    seeded("service", "irrd", {**service_payload, "jira_component": "irrd"}, base=1)
    current = client.get("/api/v1/jira/projects").json()
    assert current["revision"] == 0 and current["projects"] == []
    assert (
        client.get("/api/v1/jira/guide").json()["export_queries"] == []
    )  # no project yet

    change = {
        "base_revision": 0,
        "projects": [{"key": "ops", "purpose": "Planned work"}, {"key": "OPSI"}],
        "field_ids": {"work_type": "customfield_10101"},
    }
    preview = client.post("/api/v1/jira/projects/preview", json=change).json()
    assert preview["target_type"] == "jira_projects" and preview["diffs"]
    saved = client.post("/api/v1/jira/projects/save", json=change).json()
    assert saved["revision"] == 1
    stored = client.get("/api/v1/jira/projects").json()
    assert [p["key"] for p in stored["projects"]] == ["OPS", "OPSI"]
    assert stored["field_ids"]["work_type"] == "cf[10101]"
    assert stored["updated_by"]
    assert client.post("/api/v1/jira/projects/save", json=change).status_code == 409
    bad = {**change, "base_revision": 1, "projects": [{"key": "9X"}]}
    assert client.post("/api/v1/jira/projects/save", json=bad).status_code == 422

    guide = client.get("/api/v1/jira/guide").json()
    setup = {q["query_id"]: q["jql"] for q in guide["setup_queries"]}
    assert (
        setup["setup_components"]
        == 'project in ("OPS", "OPSI") AND component in ("irrd")'
    )
    assert "cf[10101] in" in setup["setup_work_types"]
    assert len(guide["export_queries"]) == 4
    assert {c["record_id"]: c["jira_component"] for c in guide["components"]}[
        "irrd"
    ] == "irrd"
