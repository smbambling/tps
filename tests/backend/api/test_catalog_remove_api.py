"""Catalog bulk removal: preview → save in one transaction, a revision check per product."""

from test_inventory_api import change


def _batch(*items):
    return {
        "changes": [
            change("software_product", pid, op="remove", base=rev) for pid, rev in items
        ]
    }


def _add(save, *ids):
    for pid in ids:
        save(
            "software_product",
            pid,
            {"product_id": pid, "display_name": pid, "purpose": "x"},
        )


def test_catalog_rows_carry_their_revision(client, seeded):
    rows = client.get("/api/v1/catalog/summary").json()
    assert {r["product_id"]: r["revision"] for r in rows} == {
        "nginx": 1,
        "postgresql": 1,
    }


def test_preview_names_products_still_installed(client, seeded):
    _add(seeded, "redis", "valkey")
    resp = client.post(
        "/api/v1/changes/remove-batch/preview",
        json=_batch(("redis", 1), ("postgresql", 1), ("valkey", 1)),
    )
    assert resp.status_code == 200
    by_id = {
        p["target_id"]: [i["code"] for i in p["impacts"]]
        for p in resp.json()["previews"]
    }
    assert by_id == {"redis": [], "postgresql": ["product_in_use"], "valkey": []}


def test_save_removes_all_or_nothing(client, seeded):
    _add(seeded, "redis", "valkey")
    blocked = client.post(
        "/api/v1/changes/remove-batch/save",
        json=_batch(("redis", 1), ("postgresql", 1)),
    )
    assert blocked.status_code == 422
    assert blocked.json()["detail"]["preview"]["target_id"] == "postgresql"
    stale = client.post(
        "/api/v1/changes/remove-batch/save", json=_batch(("redis", 1), ("valkey", 9))
    )
    assert stale.status_code == 409
    ids = {p["product_id"] for p in client.get("/api/v1/products").json()}
    assert {"redis", "valkey"} <= ids  # nothing removed

    ok = client.post(
        "/api/v1/changes/remove-batch/save", json=_batch(("redis", 1), ("valkey", 1))
    )
    assert ok.status_code == 200
    assert [r["target_id"] for r in ok.json()["results"]] == ["redis", "valkey"]
    ids = {p["product_id"] for p in client.get("/api/v1/products").json()}
    assert ids == {"postgresql", "nginx"}


def test_only_product_removals_once_each(client, seeded):
    other = {"changes": [change("team", "ops", op="remove", base=1)]}
    assert (
        client.post("/api/v1/changes/remove-batch/save", json=other).status_code == 422
    )
    twice = _batch(("nginx", 1), ("nginx", 1))
    assert (
        client.post("/api/v1/changes/remove-batch/preview", json=twice).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/changes/remove-batch/save", json={"changes": []}
        ).status_code
        == 422
    )
