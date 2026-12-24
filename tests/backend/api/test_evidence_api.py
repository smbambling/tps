import httpx

from evidence_recorded import recorded
from tps.services import evidence


def test_refresh_status_and_providers(client, save, monkeypatch):
    monkeypatch.setattr(evidence, "make_client", lambda: httpx.AsyncClient(transport=recorded()))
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
    assert client.get("/api/v1/evidence/status").json()["run_id"] == run.json()["run_id"]
    assert client.get("/api/v1/report/status").json()["evidence_refreshed_at"] is not None
    options = {o["provider"]: o for o in client.get("/api/v1/evidence/providers").json()}
    assert options["github"]["kinds"] == ["release"] and options["github"]["takes_key"]
    assert "kubernetes-fallback" not in options
    assert client.get("/api/v1/labels").json()["EvidenceProvider"]["rgs"] == "Rancher Government"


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
