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
        json={
            "kind": "instance",
            "source_id": "irrd",
            "instance_id": "irrd-sea-instance",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["target_id"] == "irrd" and body["base_revision"] == 1
    assert len(body["draft"]["instances"]) == 3


def test_duplicate_instance_from_an_unsaved_draft(client, seeded):
    """The editor sends its own draft, so an instance of a new service can be copied."""
    src = client.get("/api/v1/services/irrd").json()
    draft = {k: v for k, v in src.items() if k != "meta"}
    draft["service_id"], draft["display_name"] = "irrd-new", "IRRd new"
    draft["instances"] = [
        {**i, "instance_id": f"new-{i['instance_id']}"} for i in draft["instances"]
    ]
    resp = client.post(
        "/api/v1/changes/duplicate",
        json={
            "kind": "instance",
            "source_id": "irrd-new",
            "instance_id": "new-irrd-sea-instance",
            "draft": draft,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["target_id"] == "irrd-new" and body["base_revision"] == 0
    *_, copy = body["draft"]["instances"]
    assert copy["display_name"].endswith("(copy)") and copy["instance_id"] not in {
        i["instance_id"] for i in draft["instances"]
    }


def test_duplicate_service_and_errors(client, seeded):
    ok = client.post(
        "/api/v1/changes/duplicate", json={"kind": "service", "source_id": "irrd"}
    )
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
