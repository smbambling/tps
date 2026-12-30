"""D-74 (M60): POST /services/compose reads a compose file's services, read-only."""


def test_compose_read(client, save) -> None:
    save(
        "software_product",
        "postgresql-image",
        {
            "product_id": "postgresql-image",
            "display_name": "PostgreSQL image",
            "purpose": "x",
            "package_type": "image",
            "image_repository": "postgres",
            "builds": [{"tag": "14.3-bullseye"}],
        },
    )
    text = (
        "services:\n  postgres:\n    image: postgres:${PG_TAG:-14.3-bullseye}\n"
        "  app:\n    build: .\n"
    )
    r = client.post(
        "/api/v1/services/compose",
        json={
            "text": text,
            "containers": [
                {
                    "name": "postgres",
                    "image": {"product_id": "postgresql-image", "tag": "x"},
                }
            ],
        },
    )
    assert r.status_code == 200, r.text
    pg, app = r.json()["services"]
    assert (pg["product_id"], pg["tag"], pg["state"]) == (
        "postgresql-image",
        "14.3-bullseye",
        "differs",
    )
    assert app["state"] == "built_here"


def test_compose_too_large(client) -> None:
    r = client.post("/api/v1/services/compose", json={"text": "x" * 262145})
    assert r.status_code == 422
