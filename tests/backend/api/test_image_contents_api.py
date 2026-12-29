"""D-70 endpoint: contents proposed from an image's tag (filled into a build's contents)."""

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
