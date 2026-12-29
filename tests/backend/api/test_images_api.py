"""D-65 endpoints: image platforms with base images through preview → save (409), the
Platforms category filter, report rows and Missing data's base image group."""

import importlib.util
from pathlib import Path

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


def test_image_product_takes_a_pull_name_or_docker_hub_link(client, save):
    typed = {"product_id": "pg-image", "display_name": "postgres", "purpose": "x"}
    typed |= {"package_type": "image", "image_repository": "postgres:15.20-trixie"}
    preview = client.post(
        "/api/v1/changes/preview", json=change("software_product", "pg-image", typed)
    ).json()
    assert [i["code"] for i in preview["impacts"]] == ["image_tag_not_stored"]
    assert "tag 15.20-trixie" in preview["impacts"][0]["message"]
    save("software_product", "pg-image", typed)
    stored = client.get("/api/v1/products/pg-image").json()
    assert stored["image_repository"] == "docker.io/library/postgres"

    linked = typed | {"product_id": "bn-image"}
    linked["image_repository"] = "https://hub.docker.com/r/bitnami/postgresql"
    save("software_product", "bn-image", linked)
    assert client.get("/api/v1/products/bn-image").json()["image_repository"] == (
        "docker.io/bitnami/postgresql"
    )
    bad = typed | {"product_id": "x-image", "image_repository": "https://hub.docker.com/search"}
    codes = [
        i["code"]
        for i in client.post(
            "/api/v1/changes/preview", json=change("software_product", "x-image", bad)
        ).json()["impacts"]
    ]
    assert "invalid_image_name" in codes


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


# --- D-68: container images on service software ---


ALL = [{"profile_id": "shared", "scope": "all_instances"}]


def _service_with_image(*, distro: bool) -> dict:
    # Not `from conftest import SERVICE`: in a full run `conftest` may be providers/'s.
    spec = importlib.util.spec_from_file_location(
        "backend_conftest", Path(__file__).parents[1] / "conftest.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    SERVICE = module.SERVICE

    profile = SERVICE["component_profiles"][0]
    items = [
        {
            "installation_id": "pg-image",
            "product_id": "postgres-image",
            "base_image": {"tag": "16.4-bookworm"},
        },
        {
            "installation_id": "db",
            "product_id": "postgresql",
            "recorded_version": "16.4",
            "owner_image_installation_id": "pg-image",
        },
        *(
            [
                {
                    "installation_id": "debian",
                    "product_id": "debian",
                    "recorded_version": "12",
                    "is_os_layer": True,
                    "owner_image_installation_id": "pg-image",
                }
            ]
            if distro
            else []
        ),
        profile["installations"][1],  # nginx
    ]
    return SERVICE | {"component_profiles": [profile | {"installations": items}]}


def test_service_container_image_save_409_report_and_missing_data(client, seeded):
    seeded(
        "software_product",
        "debian",
        {"product_id": "debian", "display_name": "Debian", "purpose": "x"},
    )
    seeded(
        "software_product",
        "postgres-image",
        {
            "product_id": "postgres-image",
            "display_name": "postgres",
            "purpose": "x",
            "package_type": "image",
            "image_repository": "docker.io/library/postgres",
        },
    )
    no_distro = _service_with_image(distro=False)
    saved = client.post(
        "/api/v1/changes/save",
        json=change("service", "irrd", no_distro, base=1, choices=ALL),
    )
    assert saved.status_code == 200, saved.json()["detail"]["preview"]["impacts"]
    assert "base_image_distro_unknown" in {i["code"] for i in saved.json()["preview"]["impacts"]}
    stored = client.get("/api/v1/services/irrd").json()
    pg = stored["component_profiles"][0]["installations"][0]
    assert pg["base_image"]["tag"] == "16.4-bookworm"
    assert stored["meta"]["updated_by"] == "local-user"

    missing = client.get("/api/v1/report/missing-data").json()["base_image_distro"]
    (m,) = missing["records"]
    assert (m["kind"], m["record_id"], len(m["instance_names"])) == (
        "service",
        "irrd",
        2,
    )

    stale = client.post(
        "/api/v1/changes/save",
        json=change("service", "irrd", no_distro, base=1, choices=ALL),
    )
    assert stale.status_code == 409

    staged = _service_with_image(distro=True)
    staged["component_profiles"][0]["installations"][0]["base_image"] |= {"role": "build"}
    blocked = client.post(
        "/api/v1/changes/save",
        json=change("service", "irrd", staged, base=2, choices=ALL),
    )
    assert blocked.status_code == 422
    codes = {i["code"] for i in blocked.json()["detail"]["preview"]["impacts"]}
    assert "container_image_stage" in codes

    ok = client.post(
        "/api/v1/changes/save",
        json=change("service", "irrd", _service_with_image(distro=True), base=2, choices=ALL),
    )
    assert ok.status_code == 200, ok.json()
    detail = client.get("/api/v1/report/services/irrd").json()
    inst = detail["service"]["instances"][0]
    assert [b["reference"] for b in inst["base_images"]] == ["postgres:16.4-bookworm"]
    assert {i["installation_id"]: i["image_installation_id"] for i in inst["installations"]} == {
        "db": "pg-image",
        "debian": "pg-image",
        "web": None,
    }
    assert client.get("/api/v1/report/missing-data").json()["base_image_distro"]["total"] == 0
    sw = client.get("/api/v1/report/overview/software").json()["rows"]
    pg_row = next(r for r in sw if r["product_id"] == "postgres-image")
    assert pg_row["installation_count"] == 2


def test_tag_typed_as_the_whole_image_name_keeps_only_the_tag(client, seeded):
    seeded(
        "software_product",
        "debian",
        {"product_id": "debian", "display_name": "Debian", "purpose": "x"},
    )
    seeded(
        "software_product",
        "postgres-image",
        {
            "product_id": "postgres-image",
            "display_name": "postgres",
            "purpose": "x",
            "package_type": "image",
            "image_repository": "docker.io/library/postgres",
        },
    )
    typed = _service_with_image(distro=True)
    ref = typed["component_profiles"][0]["installations"][0]["base_image"]
    ref["tag"] = "postgres:15.20-trixie"
    saved = client.post(
        "/api/v1/changes/save", json=change("service", "irrd", typed, base=1, choices=ALL)
    )
    assert saved.status_code == 200, saved.json()
    (note,) = [i for i in saved.json()["preview"]["impacts"] if i["code"] == "image_tag_split"]
    assert "postgres:15.20-trixie → 15.20-trixie" in note["message"]
    stored = client.get("/api/v1/services/irrd").json()
    assert stored["component_profiles"][0]["installations"][0]["base_image"]["tag"] == (
        "15.20-trixie"
    )

    ref["tag"] = "mysql:8.4"
    blocked = client.post(
        "/api/v1/changes/save", json=change("service", "irrd", typed, base=2, choices=ALL)
    )
    assert blocked.status_code == 422
    codes = {i["code"] for i in blocked.json()["detail"]["preview"]["impacts"]}
    assert "image_tag_other_image" in codes


def test_findings_inside_a_container_image_name_it_and_its_target(client, seeded):
    """M52: record pages' findings, Where to focus's hover and Customer-facing exposure name
    the image; the upgrade target is the image's (tags not checked: none fetched)."""
    seeded(
        "software_product",
        "debian",
        {
            "product_id": "debian",
            "display_name": "Debian",
            "purpose": "x",
            "lifecycle_source": "manual",
            "manual_lifecycle": [{"version_line": "11", "support_end_date": "2024-08-14"}],
        },
    )
    seeded(
        "software_product",
        "postgres-image",
        {
            "product_id": "postgres-image",
            "display_name": "postgres",
            "purpose": "x",
            "package_type": "image",
            "image_repository": "docker.io/library/postgres",
        },
    )
    svc = _service_with_image(distro=True)
    items = svc["component_profiles"][0]["installations"]
    items[0]["base_image"] = {"tag": "14.3-bullseye"}
    items[1]["recorded_version"] = "14.3"
    items[2]["recorded_version"] = "11"
    svc |= {"customer_facing": "yes"}
    ok = client.post(
        "/api/v1/changes/save", json=change("service", "irrd", svc, base=1, choices=ALL)
    )
    assert ok.status_code == 200, ok.json()

    detail = client.get("/api/v1/report/services/irrd").json()
    (debian,) = [f for f in detail["findings"] if f["product_id"] == "debian"]
    assert debian["image_reference"] == "postgres:14.3-bullseye"
    assert debian["image_target"] == "tags not checked"

    p = client.get("/api/v1/report/priorities").json()
    row = next(r for g in p["focus_groups"] for r in g["rows"] if r["item_id"] == "irrd")
    chip = next(c for c in row["chips"] if c["label"] == "Debian 11")
    assert chip["text"].startswith(
        "Debian 11 in postgres:14.3-bullseye: Support ended (2024-08-14)"
    )
    assert any(
        v.endswith(", tags not checked") and "in postgres:14.3-bullseye" in v
        for w in row["why"]
        for v in w["versions"]
    )

    home = client.get("/api/v1/report/home").json()
    (exposure,) = home["customer_facing"]["rows"]
    assert "Debian 11 in postgres:14.3-bullseye ended 2024-08-14" in {
        v["text"] for v in exposure["versions"]
    }
