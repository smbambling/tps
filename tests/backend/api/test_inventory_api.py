TEAM = {"team_id": "ops", "display_name": "Ops"}


def change(target_type, target_id, payload=None, *, base=0, op="upsert", choices=()):
    return {
        "target_type": target_type,
        "target_id": target_id,
        "operation": op,
        "base_revision": base,
        "payload": payload or {},
        "shared_profile_choices": list(choices),
    }


def test_preview_then_save_then_stale_409(client):
    preview = client.post("/api/v1/changes/preview", json=change("team", "ops", TEAM))
    assert preview.status_code == 200
    assert {d["path"] for d in preview.json()["diffs"]} == {"team_id", "display_name"}
    assert client.get("/api/v1/teams").json() == []

    saved = client.post("/api/v1/changes/save", json=change("team", "ops", TEAM))
    assert saved.status_code == 200 and saved.json()["revision"] == 1

    renamed = TEAM | {"display_name": "Operations"}
    ok = client.post(
        "/api/v1/changes/save", json=change("team", "ops", renamed, base=1)
    )
    assert ok.status_code == 200
    stale = client.post(
        "/api/v1/changes/save", json=change("team", "ops", renamed, base=1)
    )
    assert stale.status_code == 409
    assert stale.json()["detail"] == {
        "message": "This record changed. Reload it.",
        "current_revision": 2,
    }
    stale_preview = client.post(
        "/api/v1/changes/preview", json=change("team", "ops", renamed, base=1)
    )
    assert stale_preview.status_code == 409

    team = client.get("/api/v1/teams/ops").json()
    assert team["display_name"] == "Operations"
    assert team["meta"]["updated_by"] == "local-user"


def test_blocked_save_returns_422_with_preview(client, seeded):
    resp = client.post(
        "/api/v1/changes/save", json=change("platform", "sea-vm", op="remove", base=1)
    )
    assert resp.status_code == 422
    impacts = resp.json()["detail"]["preview"]["impacts"]
    assert impacts[0]["code"] == "platform_in_use"
    assert sorted(impacts[0]["affected_ids"]) == ["irrd-sea-instance"]


def test_invalid_payload_is_422(client):
    resp = client.post(
        "/api/v1/changes/preview", json=change("team", "ops", {"team_id": "ops"})
    )
    assert resp.status_code == 422
    assert resp.json()["detail"]["errors"]


def test_missing_record_is_404(client):
    assert client.get("/api/v1/platforms/nope").status_code == 404
    resp = client.post(
        "/api/v1/changes/preview", json=change("team", "nope", op="remove", base=1)
    )
    assert resp.status_code == 404


def test_reads_return_nested_service(client, seeded):
    services = client.get("/api/v1/services").json()
    assert [s["service_id"] for s in services] == ["irrd"]
    assert [i["instance_id"] for i in services[0]["instances"]] == [
        "irrd-sea-instance",
        "irrd-iad-instance",
    ]
    assert {p["product_id"] for p in client.get("/api/v1/products").json()} == {
        "nginx",
        "postgresql",
    }


def test_suggest_id(client, seeded):
    resp = client.get(
        "/api/v1/ids/suggest",
        params={"kind": "platform", "name": "IRRD SEA", "category": "vm"},
    )
    assert resp.json() == {"id": "irrd-sea-vm"}
    assert (
        client.get(
            "/api/v1/ids/suggest", params={"kind": "platform", "name": "x"}
        ).status_code
        == 422
    )
    # Jira components: simple names, never numbered (components may be shared).
    jira = client.get(
        "/api/v1/ids/suggest", params={"kind": "jira_component", "name": "SEA VM"}
    )
    assert jira.json() == {"id": "sea-vm"}
    image = client.get(
        "/api/v1/ids/suggest",
        params={
            "kind": "software_product",
            "name": "PostgreSQL",
            "package_type": "image",
        },
    )
    assert image.json() == {"id": "postgresql-image"}


def test_newest_line_policy_round_trips_and_needs_a_link(client):
    am = {
        "product_id": "alertmanager",
        "display_name": "Alertmanager",
        "purpose": "Alert routing",
        "release_source": "github:prometheus/alertmanager",
        "newest_line_only": True,
    }
    blocked = client.post(
        "/api/v1/changes/save", json=change("software_product", "alertmanager", am)
    )
    assert blocked.status_code == 422
    am["newest_line_policy_url"] = (
        "https://prometheus.io/docs/introduction/release-cycle/"
    )
    saved = client.post(
        "/api/v1/changes/save", json=change("software_product", "alertmanager", am)
    )
    assert saved.status_code == 200, saved.text
    got = client.get("/api/v1/products/alertmanager").json()
    assert got["newest_line_only"] is True
    assert got["newest_line_policy_url"] == am["newest_line_policy_url"]


def test_orchestration_flag_previews_saves_and_reaches_the_snapshot(client):
    """D-53: the catalog's Orchestration flag, preview -> save with a revision check."""
    docker = {"product_id": "docker", "display_name": "Docker", "purpose": "Containers"}
    assert client.post(
        "/api/v1/changes/save", json=change("software_product", "docker", docker)
    )
    docker["orchestration"] = True
    preview = client.post(
        "/api/v1/changes/preview",
        json=change("software_product", "docker", docker, base=1),
    ).json()
    assert [(d["path"], d["old_value"], d["new_value"]) for d in preview["diffs"]] == [
        ("orchestration", False, True)
    ]
    saved = client.post(
        "/api/v1/changes/save",
        json=change("software_product", "docker", docker, base=1),
    )
    assert saved.status_code == 200, saved.text
    stale = client.post(
        "/api/v1/changes/save",
        json=change("software_product", "docker", docker, base=1),
    )
    assert stale.status_code == 409
    got = client.get("/api/v1/products/docker").json()
    assert got["orchestration"] is True and got["meta"]["updated_by"] == "local-user"


def test_customer_facing_previews_saves_and_reaches_summary(client, seeded):
    """D-53: the service field Customer-facing, Not assessed by default, preview -> save
    with a revision check, then Summary's Customer-facing exposure lists the service."""
    irrd = client.get("/api/v1/services/irrd").json()
    assert irrd["customer_facing"] == "not_assessed"
    base = irrd.pop("meta")["revision"]
    irrd["customer_facing"] = "yes"
    preview = client.post(
        "/api/v1/changes/preview", json=change("service", "irrd", irrd, base=base)
    ).json()
    assert [(d["path"], d["old_value"], d["new_value"]) for d in preview["diffs"]] == [
        ("customer_facing", "not_assessed", "yes")
    ]
    saved = client.post(
        "/api/v1/changes/save", json=change("service", "irrd", irrd, base=base)
    )
    assert saved.status_code == 200, saved.text
    stale = client.post(
        "/api/v1/changes/save", json=change("service", "irrd", irrd, base=base)
    )
    assert stale.status_code == 409
    got = client.get("/api/v1/services/irrd").json()
    assert got["customer_facing"] == "yes" and got["meta"]["updated_by"] == "local-user"
    cf = client.get("/api/v1/report/home").json()["customer_facing"]
    assert [r["service_id"] for r in cf["rows"]] == ["irrd"]
    assert {h["platform_id"] for h in cf["rows"][0]["hosts"]} == {"sea-vm", "iad-vm"}
    irrd["customer_facing"] = "maybe"
    bad = client.post(
        "/api/v1/changes/preview",
        json=change("service", "irrd", irrd, base=got["meta"]["revision"]),
    )
    assert bad.status_code == 422
