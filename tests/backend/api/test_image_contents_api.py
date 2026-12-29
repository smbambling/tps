"""D-70 endpoints: contents proposed from a base image's tag, the image-tag provenance through
preview → save (409), and the warning when the tag changes under contents read from it."""

from test_inventory_api import change

PRODUCTS = {
    "postgresql": {"display_name": "PostgreSQL", "lifecycle_source": "endoflife:postgresql"},
    "debian": {"display_name": "Debian", "operating_system": True},
}


def _catalog(save):
    save("team", "ops", {"team_id": "ops", "display_name": "Ops"})
    for pid, extra in PRODUCTS.items():
        save("software_product", pid, {"product_id": pid, "purpose": "x"} | extra)
    save(
        "software_product",
        "postgresql-image",
        {
            "product_id": "postgresql-image",
            "display_name": "PostgreSQL",
            "purpose": "x",
            "package_type": "image",
            "image_repository": "postgres",
        },
    )


def _image(tag: str, pg: str = "15.20", deb: str = "13") -> dict:
    return {
        "platform_id": "db-image",
        "display_name": "db",
        "category": "image",
        "platform_model": "layered",
        "team_id": "ops",
        "installations": [
            {
                "installation_id": "pg-image",
                "product_id": "postgresql-image",
                "base_image": {"tag": tag},
            },
            {
                "installation_id": "postgresql",
                "product_id": "postgresql",
                "recorded_version": pg,
                "provenance": "image-tag",
                "owner_image_installation_id": "pg-image",
            },
            {
                "installation_id": "debian",
                "product_id": "debian",
                "recorded_version": deb,
                "provenance": "image-tag",
                "is_os_layer": True,
                "owner_image_installation_id": "pg-image",
            },
        ],
    }


def test_contents_from_the_tag(client, save):
    _catalog(save)
    body = {
        "product_id": "postgresql-image",
        "tag": "15.20-trixie",
        "contents": [
            {"installation_id": "pg", "product_id": "postgresql", "recorded_version": "15.4"}
        ],
    }
    out = client.post("/api/v1/images/contents", json=body).json()
    assert out["known"] and out["repository"] == "docker.io/library/postgres"
    assert [(p["product_id"], p["version"], p["distro"], p["state"]) for p in out["proposals"]] == [
        ("postgresql", "15.20", False, "differs"),
        ("debian", "13", True, "new"),
    ]
    assert out["proposals"][1]["reason"] == "trixie is Debian 13"
    other = client.post("/api/v1/images/contents", json={"product_id": "debian", "tag": "12"})
    assert other.json() == {
        "repository": None,
        "tag": "12",
        "known": False,
        "proposals": [],
        "notes": [],
    }


def test_image_tag_provenance_saved_and_tag_change_warns(client, save):
    _catalog(save)
    saved = client.post(
        "/api/v1/changes/save", json=change("platform", "db-image", _image("15.20-trixie"))
    )
    assert saved.status_code == 200, saved.json()
    stored = client.get("/api/v1/platforms/db-image").json()["installations"]
    assert [i["provenance"] for i in stored] == ["manual", "image-tag", "image-tag"]

    moved = _image("16.4-trixie")
    preview = client.post(
        "/api/v1/changes/preview", json=change("platform", "db-image", moved, base=1)
    ).json()
    (warn,) = [i for i in preview["impacts"] if i["code"] == "image_tag_contents_changed"]
    assert warn["severity"] == "warning" and warn["affected_ids"] == ["postgresql"]
    assert "15.20-trixie → 16.4-trixie" in warn["message"]

    ticked = _image("16.4-trixie", pg="16.4")
    codes = {
        i["code"]
        for i in client.post(
            "/api/v1/changes/preview", json=change("platform", "db-image", ticked, base=1)
        ).json()["impacts"]
    }
    assert "image_tag_contents_changed" not in codes
    assert (
        client.post(
            "/api/v1/changes/save", json=change("platform", "db-image", ticked, base=1)
        ).status_code
        == 200
    )
    stale = client.post("/api/v1/changes/save", json=change("platform", "db-image", ticked, base=1))
    assert stale.status_code == 409
