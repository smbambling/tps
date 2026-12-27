from sqlalchemy import select

from tps.db.models import ServiceInstanceRow

BASE = "/api/v1/settings/environments"


def test_list_defaults_edit_and_conflict(client):
    current = client.get(BASE).json()
    assert current["values"] == ["production", "staging", "development", "test"]
    assert current["revision"] == 0
    change = {"base_revision": 0, "values": ["production", "staging", "qa"]}
    assert not client.post(f"{BASE}/preview", json=change).json()["impacts"]
    saved = client.post(f"{BASE}/save", json=change).json()
    assert saved["revision"] == 1
    assert client.get(BASE).json()["values"] == ["production", "staging", "qa"]
    assert client.post(f"{BASE}/save", json=change).status_code == 409


def test_instances_pick_from_the_list(client, seeded, service_payload):
    service_payload["instances"][0]["environment"] = "prod"
    body = {
        "target_type": "service",
        "target_id": "irrd",
        "base_revision": 1,
        "payload": service_payload,
    }
    preview = client.post("/api/v1/changes/preview", json=body).json()
    assert [i["code"] for i in preview["impacts"] if i["severity"] == "blocking"] == [
        "unknown_environment"
    ]
    service_payload["instances"][0]["environment"] = "production"
    client.post("/api/v1/changes/save", json=body).raise_for_status()
    got = client.get(BASE).json()
    assert got["in_use"][0]["value"] == "production"
    assert got["in_use"][0]["instances"][0]["instance_name"] == "IRRD SEA"
    # Removing a value an instance uses is blocked.
    change = {"base_revision": 0, "values": ["staging"]}
    assert client.post(f"{BASE}/save", json=change).status_code == 422


def test_replace_moves_unlisted_values_in_one_save(client, seeded, db):
    # Values from before the list (D-43 conversion) are stored as they were.
    for row in db.scalars(select(ServiceInstanceRow)):
        row.environment = "prod"
    db.commit()
    got = client.get(BASE).json()
    [use] = got["in_use"]
    assert (use["value"], use["on_list"], len(use["instances"])) == ("prod", False, 2)
    req = {
        "from_value": "prod",
        "to_value": "production",
        "service_revisions": {"irrd": got["service_revisions"]["irrd"] - 1},
    }
    assert client.post(f"{BASE}/replace/save", json=req).status_code == 409
    req["service_revisions"] = got["service_revisions"]
    preview = client.post(f"{BASE}/replace/preview", json=req).json()
    assert len(preview["diffs"]) == 2
    client.post(f"{BASE}/replace/save", json=req).raise_for_status()
    svc = client.get("/api/v1/services/irrd").json()
    assert {i["environment"] for i in svc["instances"]} == {"production"}
    assert svc["meta"]["revision"] == got["service_revisions"]["irrd"] + 1
    assert client.get(BASE).json()["in_use"][0]["on_list"] is True


def test_a_capitalisation_change_renames_the_value_on_its_instances(
    client, seeded, service_payload
):
    service_payload["instances"][0]["environment"] = "production"
    body = {
        "target_type": "service",
        "target_id": "irrd",
        "base_revision": 1,
        "payload": service_payload,
    }
    client.post("/api/v1/changes/save", json=body).raise_for_status()
    got = client.get(BASE).json()
    change = {
        "base_revision": 0,
        "values": ["Production", "staging", "development", "test"],
        "service_revisions": {"irrd": got["service_revisions"]["irrd"] - 1},
    }
    assert client.post(f"{BASE}/save", json=change).status_code == 409
    change["service_revisions"] = got["service_revisions"]
    preview = client.post(f"{BASE}/preview", json=change).json()
    assert [(i["code"], i["severity"]) for i in preview["impacts"]] == [
        ("environment_renamed", "warning")
    ]
    client.post(f"{BASE}/save", json=change).raise_for_status()
    svc = client.get("/api/v1/services/irrd").json()
    assert svc["instances"][0]["environment"] == "Production"
    assert svc["meta"]["revision"] == got["service_revisions"]["irrd"] + 1
    after = client.get(BASE).json()
    assert after["values"][0] == "Production" and after["in_use"][0]["on_list"] is True
