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
    assert (platforms["needs_attention_count"], platforms["focus_count"]) == (0, 0)
    assert "needs_attention" not in platforms and "where_to_focus" not in platforms
    assert platforms["platform_rollup"]["gray_count"] == 2
    assert [c["status"] for c in platforms["summary"]] == ["red", "amber", "update", "gray"]
    gray = client.get(
        "/api/v1/report/overview/platforms", params={"team_id": "ops", "status": "gray"}
    ).json()
    assert gray["status"] == "gray" and gray["page"]["total"] == 2
    red = client.get("/api/v1/report/overview/platforms", params={"status": "red"}).json()
    assert red["rows"] == [] and red["page"]["total"] == 0

    services = client.get("/api/v1/report/overview/services").json()
    (svc,) = services["rows"]
    assert isinstance(services["focus_count"], int)
    assert svc["service_id"] == "irrd" and len(svc["instances"]) == 2
    found = client.get("/api/v1/report/overview/services", params={"q": "IRR"}).json()
    assert [r["service_id"] for r in found["rows"]] == ["irrd"]
    none = client.get("/api/v1/report/overview/services", params={"q": "zzz"}).json()
    assert none["rows"] == [] and len(none["summary"]) == 4

    software = client.get("/api/v1/report/overview/software", params={"page_size": 1}).json()
    assert software["page"]["total"] == 2 and len(software["rows"]) == 1
    assert software["rows"][0]["installation_count"] == 2

    matrix = client.get("/api/v1/report/service-matrix").json()
    assert "columns" not in matrix
    first = matrix["services"][0]["instances"][0]
    pg = next(i for i in first["software"] if i["product_id"] == "postgresql")
    assert pg["recorded_version"] == "15.2"
    assert set(first["rollup"]) >= {"red_count", "gray_count", "confirmed_update_count"}

    inv = client.get("/api/v1/report/inventory-status").json()
    assert set(inv["services"]) == {"irrd"}
    assert {p["platform_id"] for p in platforms["rows"]} <= set(inv["platforms"])
    assert inv["services"]["irrd"]["support_ends_band"] == svc["support_ends_band"]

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
    assert client.get("/api/v1/report/overview/services", params={"status": "x"}).status_code == 422
    assert client.get("/api/v1/report/completed-work", params={"work_type": "x"}).status_code == 422


def test_labels_grouped_by_enum(client):
    labels = client.get("/api/v1/labels").json()
    assert labels["ObservabilityCoverage"]["basic"] == "Basic (up/down)"
    assert labels["WorkFilter"]["maintenance_unplanned"] == "Maintenance + unplanned"


def test_record_detail_pages(client, seeded):
    p = client.get("/api/v1/report/platforms/sea-vm").json()
    assert p["platform"]["platform_id"] == "sea-vm"
    assert {h["service_id"] for h in p["hosted"]} == {"irrd"}
    s = client.get("/api/v1/report/services/irrd").json()
    assert s["service"]["service_id"] == "irrd" and len(s["work"]["instances"]) == 2
    sw = client.get("/api/v1/report/products/postgresql").json()
    assert sw["product"]["product_id"] == "postgresql"
    for path in ("platforms", "services", "products"):
        assert client.get(f"/api/v1/report/{path}/nope").status_code == 404


def test_home(client, seeded):
    h = client.get("/api/v1/report/home", params={"team_id": "ops"}).json()
    assert set(h) >= {
        "summary",
        "platform_rollup",
        "service_rollup",
        "where_to_focus",
        "needs_attention",
        "focus_page",
        "focus_count",
        "needs_attention_count",
    }
    assert h["focus_page"]["page_size"] == 10
    k = client.get(
        "/api/v1/report/home",
        params={"team_id": "ops", "kind": "service", "focus_page": 2, "focus_all": "true"},
    ).json()
    assert k["kind"] == "service" and k["focus_all"] is True
    assert all(i["item_type"] == "service" for i in k["needs_attention"])
    assert client.get("/api/v1/report/home", params={"kind": "software"}).status_code == 422
