"""D-65 endpoints: image platforms with base images through preview → save (409), the
Platforms category filter, report rows and Missing data's base image group."""

from test_inventory_api import change

IMAGE = {
    "platform_id": "ops-age-image",
    "display_name": "ops-age",
    "category": "image",
    "platform_model": "layered",
    "team_id": "ops",
    "installations": [
        {
            "installation_id": "golang-image",
            "product_id": "golang-image",
            "base_image": {"tag": "1.23-alpine3.20", "role": "build", "stage_name": "builder"},
        },
        {
            "installation_id": "go",
            "product_id": "go",
            "recorded_version": "1.23.4",
            "owner_image_installation_id": "golang-image",
        },
        {
            "installation_id": "alpine-image",
            "product_id": "alpine-image",
            "base_image": {"tag": "3.20", "digest": "sha256:abc"},
        },
        {"installation_id": "age", "product_id": "age", "recorded_version": "1.2.1"},
    ],
}


def _products(save):
    save("team", "ops", {"team_id": "ops", "display_name": "Ops"})
    for pid, name in (("go", "Go"), ("age", "age"), ("alpine", "Alpine Linux")):
        save("software_product", pid, {"product_id": pid, "display_name": name, "purpose": "x"})
    for name in ("golang", "alpine"):
        save(
            "software_product",
            f"{name}-image",
            {
                "product_id": f"{name}-image",
                "display_name": name,
                "purpose": "x",
                "package_type": "image",
                "image_repository": f"docker.io/library/{name}",
            },
        )


def test_image_product_needs_a_repository_and_drops_sources(client):
    bad = {"product_id": "py-image", "display_name": "python", "purpose": "x"}
    bad |= {"package_type": "image", "lifecycle_source": "endoflife:python"}
    impacts = client.post(
        "/api/v1/changes/preview", json=change("software_product", "py-image", bad)
    ).json()["impacts"]
    codes = {i["code"] for i in impacts}
    assert {"invalid_evidence_source", "fields_no_longer_apply"} <= codes


def test_image_platform_save_409_report_and_missing_data(client, save):
    _products(save)
    saved = client.post("/api/v1/changes/save", json=change("platform", "ops-age-image", IMAGE))
    assert saved.status_code == 200, saved.json()
    assert saved.json()["preview"]["impacts"][0]["code"] == "base_image_distro_unknown"
    stored = client.get("/api/v1/platforms/ops-age-image").json()
    assert stored["installations"][2]["base_image"]["digest"] == "sha256:abc"
    assert stored["meta"]["created_by"] == "local-user"

    renamed = IMAGE | {"display_name": "ops age"}
    ok = client.post(
        "/api/v1/changes/save", json=change("platform", "ops-age-image", renamed, base=1)
    )
    assert ok.status_code == 200
    stale = client.post(
        "/api/v1/changes/save", json=change("platform", "ops-age-image", renamed, base=1)
    )
    assert stale.status_code == 409

    no_final = IMAGE | {"installations": IMAGE["installations"][:2]}
    blocked = client.post(
        "/api/v1/changes/save", json=change("platform", "ops-age-image", no_final, base=2)
    )
    assert blocked.status_code == 422
    codes = {i["code"] for i in blocked.json()["detail"]["preview"]["impacts"]}
    assert "image_final_stage" in codes

    rows = client.get("/api/v1/report/overview/platforms", params={"category": "image"}).json()
    assert rows["category"] == "image"
    (row,) = rows["rows"]
    assert [b["reference"] for b in row["base_images"]] == ["alpine:3.20", "golang:1.23-alpine3.20"]
    assert {i["installation_id"]: i["image_role"] for i in row["installations"]} == {
        "go": "build",
        "age": None,
    }
    assert (
        client.get("/api/v1/report/overview/platforms", params={"category": "vm"}).json()["rows"]
        == []
    )

    missing = client.get("/api/v1/report/missing-data").json()["base_image_distro"]
    assert missing["total"] == 2
    assert {m["reference"] for m in missing["records"]} == {"alpine:3.20", "golang:1.23-alpine3.20"}


def test_image_suffix_on_suggested_id(client):
    r = client.get(
        "/api/v1/ids/suggest", params={"kind": "platform", "name": "ops age", "category": "image"}
    )
    assert r.json()["id"] == "ops-age-image"


def test_images_as_their_own_kind_in_reports(client, save):
    """D-66: `focus_kind=image`, the roadmap's image group, Summary splits and Completed work
    `kind`."""
    _products(save)
    assert client.post(
        "/api/v1/changes/save", json=change("platform", "ops-age-image", IMAGE)
    ).is_success
    p = client.get("/api/v1/report/priorities", params={"focus_kind": "image"}).json()
    assert p["focus_kind"] == "image"
    assert {r["item_type"] for g in p["focus_groups"] for r in g["rows"]} <= {"image"}
    assert p["roadmap"]["platforms"] == [] and "images" in p["roadmap"]
    plats = client.get("/api/v1/report/priorities", params={"focus_kind": "platform"}).json()
    assert plats["focus_count"] == 0
    h = client.get("/api/v1/report/home").json()["summary"]
    assert (h["platform_count"], h["image_count"]) == (0, 1)
    w = client.get("/api/v1/report/completed-work", params={"kind": "image"}).json()
    assert w["kind"] == "image"
    assert [(r["record_type"], r["record_id"]) for r in w["rows"]] == [("image", "ops-age-image")]
    none = client.get("/api/v1/report/completed-work", params={"kind": "platform"}).json()
    assert none["rows"] == []
    assert client.get("/api/v1/report/completed-work", params={"kind": "x"}).status_code == 422
