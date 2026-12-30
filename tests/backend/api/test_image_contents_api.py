"""D-70 endpoint: contents proposed from an image's tag (filled into a build's contents)."""

PRODUCTS = {
    "postgresql": {
        "display_name": "PostgreSQL",
        "lifecycle_source": "endoflife:postgresql",
    },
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
            {
                "installation_id": "pg",
                "product_id": "postgresql",
                "recorded_version": "15.4",
            }
        ],
    }
    out = client.post("/api/v1/images/contents", json=body).json()
    assert out["known"] and out["repository"] == "docker.io/library/postgres"
    assert [
        (p["product_id"], p["version"], p["distro"], p["state"])
        for p in out["proposals"]
    ] == [
        ("postgresql", "15.20", False, "differs"),
        ("debian", "13", True, "new"),
    ]
    assert out["proposals"][1]["reason"] == "trixie is Debian 13"
    other = client.post(
        "/api/v1/images/contents", json={"product_id": "debian", "tag": "12"}
    )
    assert other.json() == {
        "repository": None,
        "tag": "12",
        "known": False,
        "proposals": [],
        "notes": [],
    }


def test_contents_from_the_draft_repository_before_the_first_save(client, save):
    # The create wizard's image is not saved yet: the typed repository is read instead.
    _catalog(save)
    body = {"product_id": "new-image", "repository": "postgres", "tag": "16.4-bookworm"}
    out = client.post("/api/v1/images/contents", json=body).json()
    assert out["known"]
    assert [(p["product_id"], p["version"]) for p in out["proposals"]] == [
        ("postgresql", "16.4"),
        ("debian", "12"),
    ]


def test_invalid_image_name_names_the_image_field(client):
    from test_inventory_api import change

    typed = {"product_id": "x-image", "display_name": "x", "purpose": "x"}
    typed |= {"package_type": "image", "image_repository": "nginx 1.30.9"}
    impacts = client.post(
        "/api/v1/changes/preview", json=change("software_product", "x-image", typed)
    ).json()["impacts"]
    (bad,) = [i for i in impacts if i["code"] == "invalid_image_name"]
    assert bad["message"].startswith("The Image field holds nginx 1.30.9:")
