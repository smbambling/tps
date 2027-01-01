import httpx

from evidence_recorded import recorded
from tps.services import evidence


def test_refresh_status_and_providers(client, save, monkeypatch):
    monkeypatch.setattr(
        evidence, "make_client", lambda: httpx.AsyncClient(transport=recorded())
    )
    assert client.get("/api/v1/evidence/status").json() is None
    save(
        "software_product",
        "rhel",
        {
            "product_id": "rhel",
            "display_name": "RHEL",
            "purpose": "",
            "lifecycle_source": "endoflife:rhel",
        },
    )
    run = client.post("/api/v1/evidence/refresh")
    assert run.status_code == 200 and run.json()["failed_count"] == 0
    assert (
        client.get("/api/v1/evidence/status").json()["run_id"] == run.json()["run_id"]
    )
    assert (
        client.get("/api/v1/report/status").json()["evidence_refreshed_at"] is not None
    )
    options = {
        o["provider"]: o for o in client.get("/api/v1/evidence/providers").json()
    }
    assert options["github"]["kinds"] == ["release"] and options["github"]["takes_key"]
    assert "kubernetes-fallback" not in options
    assert (
        client.get("/api/v1/labels").json()["EvidenceProvider"]["rgs"]
        == "Rancher Government"
    )


def test_invalid_source_blocks_save(client):
    body = {
        "target_type": "software_product",
        "target_id": "x",
        "operation": "upsert",
        "base_revision": 0,
        "payload": {
            "product_id": "x",
            "display_name": "X",
            "purpose": "",
            "release_source": "rgs:x",
        },
    }
    preview = client.post("/api/v1/changes/preview", json=body).json()
    assert [i["code"] for i in preview["impacts"]] == ["invalid_evidence_source"]
    assert client.post("/api/v1/changes/save", json=body).status_code == 422


def test_catalog_summary(client, seeded):
    rows = client.get("/api/v1/catalog/summary").json()
    pg = next(r for r in rows if r["product_id"] == "postgresql")
    assert pg["usage_count"] == 2 and pg["refresh"] == "no_sources"


def test_endoflife_search_and_check_source(client, monkeypatch):
    monkeypatch.setattr(
        evidence, "make_client", lambda: httpx.AsyncClient(transport=recorded())
    )
    evidence.clear_product_list_cache()
    found = client.get(
        "/api/v1/evidence/endoflife/search", params={"q": "redhat"}
    ).json()
    assert found == [{"name": "rhel", "label": "Red Hat Enterprise Linux"}]

    draft = {"product_id": "rhel", "display_name": "RHEL", "purpose": ""}
    ok = client.post(
        "/api/v1/evidence/check",
        json={
            "draft": {**draft, "lifecycle_source": "endoflife:rhel"},
            "kind": "lifecycle",
        },
    ).json()
    assert ok["ok"] and ok["line_count"] > 0 and ok["lines"][0]["version_line"]

    missing = client.post(
        "/api/v1/evidence/check",
        json={
            "draft": {**draft, "release_source": "github:nope/nope"},
            "kind": "release",
        },
    ).json()
    assert not missing["ok"] and missing["message"]

    unset = client.post(
        "/api/v1/evidence/check", json={"draft": draft, "kind": "release"}
    ).json()
    assert unset == {**unset, "ok": False, "message": "No release source is set."}


def test_endoflife_search_unavailable_is_502(client, monkeypatch):
    monkeypatch.setattr(
        evidence, "make_client", lambda: httpx.AsyncClient(transport=recorded({}))
    )
    evidence.clear_product_list_cache()
    assert (
        client.get("/api/v1/evidence/endoflife/search", params={"q": "x"}).status_code
        == 502
    )


def test_find_sources_endpoint(client, monkeypatch):
    monkeypatch.setattr(
        evidence, "make_client", lambda: httpx.AsyncClient(transport=recorded())
    )
    evidence.clear_product_list_cache()
    draft = {"product_id": "irrd", "display_name": "IRRd", "purpose": ""}
    body = client.post("/api/v1/evidence/find-sources", json={"draft": draft}).json()
    assert body == {
        "candidates": [],
        "unavailable": ["release-monitoring.org"],
    }  # unrecorded search: 404
    evidence.clear_product_list_cache()


def test_refresh_selected_products(client, save, monkeypatch):
    """M71: a body naming products refreshes only those; unknown or empty is 422."""
    monkeypatch.setattr(
        evidence, "make_client", lambda: httpx.AsyncClient(transport=recorded())
    )
    save(
        "software_product",
        "rhel",
        {
            "product_id": "rhel",
            "display_name": "RHEL",
            "purpose": "",
            "lifecycle_source": "endoflife:rhel",
        },
    )
    run = client.post("/api/v1/evidence/refresh", json={"product_ids": ["rhel"]})
    assert run.status_code == 200
    assert run.json()["product_ids"] == ["rhel"]
    assert [r["source"] for r in run.json()["results"]] == ["endoflife:rhel"]
    assert client.get("/api/v1/evidence/status").json()["product_ids"] == ["rhel"]
    unknown = client.post("/api/v1/evidence/refresh", json={"product_ids": ["nope"]})
    assert unknown.status_code == 422
    assert "nope" in str(unknown.json())
    assert client.post("/api/v1/evidence/refresh", json={"product_ids": []}).status_code == 422
    # No body: the whole catalog, as before.
    assert client.post("/api/v1/evidence/refresh").json()["product_ids"] is None


def test_a_failed_source_shows_kept_from_on_catalog_missing_data_and_summary(
    client, save, monkeypatch
):
    """D-92 (M81): evidence a failed refresh kept, and the read dates on Summary."""
    monkeypatch.setattr(evidence, "make_client", lambda: httpx.AsyncClient(transport=recorded()))
    save(
        "software_product",
        "rhel",
        {
            "product_id": "rhel",
            "display_name": "RHEL",
            "purpose": "",
            "lifecycle_source": "endoflife:rhel",
        },
    )
    first = client.post("/api/v1/evidence/refresh").json()
    assert first["failed_count"] == 0
    down = httpx.MockTransport(lambda req: httpx.Response(503, text="down"))
    monkeypatch.setattr(evidence, "make_client", lambda: httpx.AsyncClient(transport=down))
    second = client.post("/api/v1/evidence/refresh").json()
    assert second["failed_count"] == 1

    row = next(r for r in client.get("/api/v1/catalog/summary").json() if r["product_id"] == "rhel")
    assert row["refresh"] == "failed"
    assert row["kept_from"] is not None and row["kept_from"] < second["started_at"]
    kept = client.get("/api/v1/report/missing-data").json()["evidence_kept"]
    assert (kept["count"], kept["total"]) == (1, 1)
    item = kept["items"][0]
    assert (item["product_id"], item["source"]) == ("rhel", "endoflife:rhel")
    assert item["kind"] == "lifecycle"
    assert "503" in item["message"]
    assert client.get("/api/v1/report/missing-data", params={"q": "nginx"}).json()[
        "evidence_kept"
    ]["count"] == 0

    dates = client.get("/api/v1/report/home").json()["read_dates"]
    assert dates["evidence"] == second["finished_at"]
    assert (dates["vulnerabilities"], dates["jira"], dates["rebuild_failed"]) == (None, None, False)


def test_a_failed_rebuild_shows_on_summary(client, save, monkeypatch):
    """D-92 §3: the previous snapshot is kept with a build warning."""
    from tps.domain import evaluate

    save("team", "ops", {"team_id": "ops", "display_name": "Ops"})
    assert client.get("/api/v1/report/home").json()["read_dates"]["rebuild_failed"] is False

    def boom(**_):
        raise RuntimeError("bad data")

    monkeypatch.setattr(evaluate, "build_snapshot", boom)
    save("team", "web", {"team_id": "web", "display_name": "Web"})
    dates = client.get("/api/v1/report/home").json()["read_dates"]
    assert dates["rebuild_failed"] is True
    assert "bad data" in dates["rebuild_warning"]
