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
        "read_from_image": [],
        "pin": None,
        "distro": None,
        "distro_note": None,
        "distro_note_hover": None,
        "image_read": None,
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


def test_the_builds_editor_offers_what_the_image_ships_and_a_pin(client, save, db):
    """D-84: the last reading of the tag's build steps, to tick; a more precise tag to pin."""
    from datetime import UTC, datetime

    from tps.db.models import EvidenceRecordRow

    save(
        "software_product", "bind9", {"product_id": "bind9", "display_name": "BIND", "purpose": "x"}
    )
    save(
        "software_product",
        "bind9-image",
        {
            "product_id": "bind9-image",
            "display_name": "bind9",
            "purpose": "x",
            "package_type": "image",
            "image_repository": "docker.io/internetsystemsconsortium/bind9",
        },
    )
    now = datetime(2026, 12, 31, tzinfo=UTC)
    tags = {
        "product_id": "bind9-image",
        "provider_name": "Docker Hub",
        "tags": [
            {"name": "9.18", "digest": "sha256:a"},
            {"name": "9.20", "digest": "sha256:b"},
            {"name": "9.20.32", "digest": "sha256:b"},
        ],
        "filters": [""],
        "retrieved_at": now.isoformat(),
    }
    reading = {
        "product_id": "bind9-image",
        "tag": "9.18",
        "digest": "sha256:a",
        "variables": [{"name": "BIND9_VERSION", "value": "9.18.50", "instruction": "ARG"}],
        "provider_name": "Docker Hub",
        "retrieved_at": now.isoformat(),
    }
    for kind, payload in (("tags", tags), ("config", reading)):
        db.add(
            EvidenceRecordRow(
                product_id="bind9-image",
                kind=kind,
                source="dockerhub:x",
                payload=payload,
                retrieved_at=now,
            )
        )
    db.commit()
    inside = [{"installation_id": "c0", "product_id": "bind9", "recorded_version": "9.18.20"}]
    out = client.post(
        "/api/v1/images/contents",
        json={"product_id": "bind9-image", "tag": "9.18", "contents": inside},
    ).json()
    assert not out["known"] and out["pin"] is None
    (p,) = out["read_from_image"]
    assert (p["product_name"], p["version"], p["variable"], p["state"], p["newer"]) == (
        "BIND",
        "9.18.50",
        "BIND9_VERSION",
        "differs",
        True,
    )
    assert p["reason"] == "ARG BIND9_VERSION=9.18.50 in 9.18's build steps, read 2026-12-31"
    # A draft naming another variable: the reading names nothing for it.
    named = client.post(
        "/api/v1/images/contents",
        json={
            "product_id": "bind9-image",
            "tag": "9.18",
            "contents": inside,
            "version_variables": {"bind9": "NAMED_VERSION"},
        },
    ).json()
    assert named["read_from_image"] == []
    # 9.20 with 9.20.32 listed: no reading, pin it.
    pin = client.post(
        "/api/v1/images/contents",
        json={
            "product_id": "bind9-image",
            "tag": "9.20",
            "contents": [
                {"installation_id": "c0", "product_id": "bind9", "recorded_version": "9.20.30"}
            ],
        },
    ).json()["pin"]
    assert pin["tag"] == "9.20.32" and "the same image" in pin["reason"]


def test_the_builds_editor_offers_the_distro_from_the_list_or_notes_a_difference(client, save, db):
    """D-85: python:3.12-slim's entry on the official-images list is Debian 13."""
    from datetime import UTC, datetime

    from tps.db.models import EvidenceRecordRow

    _catalog(save)
    save(
        "software_product",
        "python-image",
        {
            "product_id": "python-image",
            "display_name": "python",
            "purpose": "x",
            "package_type": "image",
            "image_repository": "docker.io/library/python",
        },
    )
    now = datetime(2026, 12, 31, tzinfo=UTC)
    tags = {
        "product_id": "python-image",
        "provider_name": "Docker Hub",
        "tags": [{"name": "3.12-slim", "digest": "sha256:a"}],
        "filters": ["slim"],
        "official_entries": [
            {
                "tags": ["3.12.16-slim-trixie", "3.12-slim-trixie", "3.12.16-slim", "3.12-slim"],
                "architectures": ["amd64"],
            }
        ],
        "retrieved_at": now.isoformat(),
    }
    db.add(
        EvidenceRecordRow(
            product_id="python-image",
            kind="tags",
            source="dockerhub:library/python",
            payload=tags,
            retrieved_at=now,
        )
    )
    db.commit()
    body = {"product_id": "python-image", "tag": "3.12-slim"}
    out = client.post("/api/v1/images/contents", json=body).json()
    d = out["distro"]
    assert (d["product_id"], d["version"], d["state"], d["source"]) == (
        "debian",
        "13",
        "new",
        "official_images",
    )
    assert "3.12.16-slim-trixie" in d["hover"] and out["distro_note"] is None
    marked = [
        {
            "installation_id": "os",
            "product_id": "debian",
            "recorded_version": "12",
            "is_os_layer": True,
        }
    ]
    out = client.post("/api/v1/images/contents", json=body | {"contents": marked}).json()
    assert out["distro"] is None
    assert out["distro_note"].startswith("You recorded Debian 12; the tag now ships Debian 13.")
    # Another digest recorded on the build: a note, never a suggestion.
    out = client.post("/api/v1/images/contents", json=body | {"digest": "sha256:old"}).json()
    assert out["distro"] is None and out["distro_note"].startswith("The tag now ships Debian 13.")
