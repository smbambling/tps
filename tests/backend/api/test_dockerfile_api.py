"""D-71: POST /images/dockerfile reads FROM lines against the catalog's container images."""


def test_dockerfile_read(client, save) -> None:
    save(
        "software_product",
        "python-image",
        {
            "product_id": "python-image",
            "display_name": "python",
            "purpose": "x",
            "package_type": "image",
            "image_repository": "python",
        },
    )
    text = "ARG PY=3.12.16\nFROM python:${PY}-slim-bookworm AS build\nFROM gcr.io/distroless/base\n"
    r = client.post("/api/v1/images/dockerfile", json={"text": text})
    assert r.status_code == 200, r.text
    build, final = r.json()["references"]
    assert (build["product_id"], build["tag"], build["role"], build["state"]) == (
        "python-image",
        "3.12.16-slim-bookworm",
        "build",
        "new",
    )
    assert final["state"] == "not_in_catalog" and final["role"] == "final"


def test_dockerfile_too_large(client) -> None:
    r = client.post("/api/v1/images/dockerfile", json={"text": "x" * 262145})
    assert r.status_code == 422
