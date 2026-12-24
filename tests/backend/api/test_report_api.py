def test_labels_include_focus_rules(client):
    labels = client.get("/api/v1/labels").json()
    assert labels["FocusRule"]["critical_lifecycle"] == "Critical with lifecycle risk"
    assert labels["FocusFactCode"]["tickets"] == "Tickets"


def test_overview_tabs_matrix_and_completed_work(client, seeded):
    status = client.get("/api/v1/report/status").json()
    assert status["build_warnings"] == []
    assert [t["team_id"] for t in status["teams"]] == ["ops", "unassigned"]

    platforms = client.get("/api/v1/report/overview/platforms", params={"team_id": "ops"}).json()
    assert platforms["page"] == {"page": 1, "page_size": 50, "total": 2}
    assert platforms["needs_attention"] == []
    assert platforms["where_to_focus"] == []
    assert platforms["platform_rollup"]["gray_count"] == 2

    services = client.get("/api/v1/report/overview/services").json()
    (svc,) = services["rows"]
    assert isinstance(services["where_to_focus"], list)
    assert svc["service_id"] == "irrd" and len(svc["instances"]) == 2

    software = client.get("/api/v1/report/overview/software", params={"page_size": 1}).json()
    assert software["page"]["total"] == 2 and len(software["rows"]) == 1
    assert software["rows"][0]["installation_count"] == 2

    matrix = client.get("/api/v1/report/service-matrix").json()
    assert [c["product_id"] for c in matrix["columns"]] == ["nginx", "postgresql"]
    assert (
        matrix["services"][0]["instances"][0]["cells"]["postgresql"]["recorded_version"] == "15.2"
    )

    work = client.get(
        "/api/v1/report/completed-work",
        params={"sort": "name", "work_type": "maintenance_unplanned"},
    ).json()
    assert [r["record_id"] for r in work["rows"]] == ["iad-vm", "irrd", "sea-vm"]
    assert work["rows"][1]["ticket_count"] == 0


def test_rebuild_returns_new_snapshot(client, seeded):
    first = client.get("/api/v1/report/status").json()["snapshot_id"]
    rebuilt = client.post("/api/v1/report/rebuild")
    assert rebuilt.status_code == 200 and rebuilt.json()["snapshot_id"] != first


def test_bad_params_are_422(client):
    assert client.get("/api/v1/report/overview/platforms", params={"page": 0}).status_code == 422
    assert (
        client.get("/api/v1/report/overview/software", params={"page_size": 500}).status_code == 422
    )
    assert client.get("/api/v1/report/completed-work", params={"sort": "x"}).status_code == 422
    assert client.get("/api/v1/report/completed-work", params={"work_type": "x"}).status_code == 422


def test_labels_grouped_by_enum(client):
    labels = client.get("/api/v1/labels").json()
    assert labels["ObservabilityCoverage"]["basic"] == "Basic (up/down)"
    assert labels["WorkFilter"]["maintenance_unplanned"] == "Maintenance + unplanned"
