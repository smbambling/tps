def test_duplicate_platform_draft_saves(client, seeded):
    resp = client.post(
        "/api/v1/changes/duplicate",
        json={"kind": "platform", "source_id": "sea-vm", "jira_component": "separate"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["target_type"] == "platform" and body["base_revision"] == 0
    assert body["target_id"] == body["draft"]["platform_id"]
    assert body["draft"]["platform_id"] not in {"sea-vm", "iad-vm"}
    assert "jira_component" in body["review_paths"]

    saved = client.post(
        "/api/v1/changes/save",
        json={
            "target_type": "platform",
            "target_id": body["target_id"],
            "base_revision": 0,
            "payload": body["draft"],
        },
    )
    assert saved.status_code == 200
    assert client.get("/api/v1/teams").status_code == 200


def test_duplicate_instance_targets_existing_service(client, seeded):
    resp = client.post(
        "/api/v1/changes/duplicate",
        json={"kind": "instance", "source_id": "irrd", "instance_id": "irrd-sea-instance"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["target_id"] == "irrd" and body["base_revision"] == 1
    assert len(body["draft"]["instances"]) == 3


def test_duplicate_service_and_errors(client, seeded):
    ok = client.post("/api/v1/changes/duplicate", json={"kind": "service", "source_id": "irrd"})
    assert ok.status_code == 200 and ok.json()["target_id"] == "irrd-2"
    missing = client.post(
        "/api/v1/changes/duplicate", json={"kind": "instance", "source_id": "irrd"}
    )
    assert missing.status_code == 422
    unknown = client.post(
        "/api/v1/changes/duplicate",
        json={"kind": "instance", "source_id": "irrd", "instance_id": "nope"},
    )
    assert unknown.status_code == 404
