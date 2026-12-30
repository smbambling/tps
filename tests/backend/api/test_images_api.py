"""Container image endpoints (D-73, replacing D-65's image platforms and D-68's copied
contents): image products, a service set running a build through preview → save (409),
refused image platforms, typed image rows and the image kind, report rows and Missing data's
distro group read from builds."""

import copy
import importlib.util
from pathlib import Path

from test_inventory_api import change


def test_image_product_needs_a_repository_and_drops_sources(client):
    bad = {"product_id": "py-image", "display_name": "python", "purpose": "x"}
    bad |= {"package_type": "image", "lifecycle_source": "endoflife:python"}
    impacts = client.post(
        "/api/v1/changes/preview", json=change("software_product", "py-image", bad)
    ).json()["impacts"]
    codes = {i["code"] for i in impacts}
    assert {"invalid_evidence_source", "fields_no_longer_apply"} <= codes


def test_a_repository_named_like_a_tag_warns(client):
    typed = {"product_id": "ng-image", "display_name": "nginx", "purpose": "x"}
    typed |= {"package_type": "image", "image_repository": "1.30.9"}
    preview = client.post(
        "/api/v1/changes/preview", json=change("software_product", "ng-image", typed)
    ).json()
    (w,) = preview["impacts"]
    assert (w["code"], w["severity"]) == ("image_repository_looks_like_tag", "warning")
    assert "ends in 1.30.9" in w["message"]
    typed["image_repository"] = "nginx"
    preview = client.post(
        "/api/v1/changes/preview", json=change("software_product", "ng-image", typed)
    ).json()
    assert preview["impacts"] == []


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
    bad = typed | {
        "product_id": "x-image",
        "image_repository": "https://hub.docker.com/search",
    }
    codes = [
        i["code"]
        for i in client.post(
            "/api/v1/changes/preview", json=change("software_product", "x-image", bad)
        ).json()["impacts"]
    ]
    assert "invalid_image_name" in codes


ALL = [{"profile_id": "shared", "scope": "all_instances"}]


def _service_running(tag: str, **extra) -> dict:
    # Not `from conftest import SERVICE`: in a full run `conftest` may be providers/'s.
    spec = importlib.util.spec_from_file_location(
        "backend_conftest", Path(__file__).parents[1] / "conftest.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    svc = copy.deepcopy(module.SERVICE)
    profile = svc["component_profiles"][0]
    profile["installations"] = [profile["installations"][1]]  # nginx
    profile["containers"] = [
        {"name": "app", "image": {"product_id": "postgres-image", "tag": tag}}
    ]
    return svc | extra


def _image_catalog(seeded, debian: dict | None = None) -> None:
    seeded(
        "software_product",
        "debian",
        {
            "product_id": "debian",
            "display_name": "Debian",
            "purpose": "x",
            **(debian or {}),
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
            "builds": [
                {
                    "tag": "16.4-bookworm",
                    "contents": [
                        {"product_id": "postgresql", "version": "16.4"},
                        {"product_id": "debian", "version": "12", "distro": True},
                    ],
                },
                {
                    "tag": "16.4",
                    "contents": [{"product_id": "postgresql", "version": "16.4"}],
                },
                {
                    "tag": "14.3-bullseye",
                    "contents": [
                        {"product_id": "postgresql", "version": "14.3"},
                        {"product_id": "debian", "version": "11", "distro": True},
                    ],
                },
            ],
        },
    )


def test_a_set_running_a_build_save_409_report_and_missing_data(client, seeded):
    _image_catalog(seeded)
    no_distro = _service_running("16.4")
    saved = client.post(
        "/api/v1/changes/save",
        json=change("service", "irrd", no_distro, base=1, choices=ALL),
    )
    assert saved.status_code == 200, saved.json()
    stored = client.get("/api/v1/services/irrd").json()
    assert stored["component_profiles"][0]["containers"] == [
        {"name": "app", "image": {"product_id": "postgres-image", "tag": "16.4"}}
    ]
    # Typed image rows are gone from the API: never stored, never shown.
    assert all(
        "base_image" not in i for i in stored["component_profiles"][0]["installations"]
    )
    assert stored["meta"]["updated_by"] == "local-user"

    missing = client.get("/api/v1/report/missing-data").json()["base_image_distro"]
    (m,) = missing["records"]
    assert (m["record_id"], m["product_id"], m["tag"], len(m["instance_names"])) == (
        "irrd",
        "postgres-image",
        "16.4",
        2,
    )
    stale = client.post(
        "/api/v1/changes/save",
        json=change("service", "irrd", no_distro, base=1, choices=ALL),
    )
    assert stale.status_code == 409

    ok = client.post(
        "/api/v1/changes/save",
        json=change(
            "service", "irrd", _service_running("16.4-bookworm"), base=2, choices=ALL
        ),
    )
    assert ok.status_code == 200, ok.json()
    inst = client.get("/api/v1/report/services/irrd").json()["service"]["instances"][0]
    ref = "build:app:postgres-image:16.4-bookworm"
    assert [b["reference"] for b in inst["base_images"]] == ["postgres:16.4-bookworm"]
    assert {
        i["installation_id"]: i["image_installation_id"] for i in inst["installations"]
    } == {
        f"{ref}/postgresql": ref,
        f"{ref}/debian": ref,
        "web": None,
    }
    assert (
        client.get("/api/v1/report/missing-data").json()["base_image_distro"]["total"]
        == 0
    )
    sw = client.get("/api/v1/report/overview/software").json()["rows"]
    pg_row = next(r for r in sw if r["product_id"] == "postgres-image")
    assert pg_row["installation_count"] == 2


def test_image_platforms_typed_rows_and_the_image_kind_are_refused(client, seeded):
    _image_catalog(seeded)
    plat = {
        "platform_id": "ops-age-image",
        "display_name": "ops-age",
        "category": "image",
        "platform_model": "layered",
        "team_id": "ops",
    }
    r = client.post(
        "/api/v1/changes/preview", json=change("platform", "ops-age-image", plat)
    )
    assert r.status_code == 422
    typed = [
        {
            "installation_id": "pg-image",
            "product_id": "postgres-image",
            "base_image": {"tag": "16.4-bookworm"},
        },
        {
            "installation_id": "pg",
            "product_id": "postgresql",
            "recorded_version": "16.4",
            "owner_image_installation_id": "pg-image",
        },
    ]
    vm = plat | {"platform_id": "x-vm", "category": "vm", "installations": typed}
    blocked = client.post("/api/v1/changes/save", json=change("platform", "x-vm", vm))
    assert blocked.status_code == 422
    codes = {i["code"] for i in blocked.json()["detail"]["preview"]["impacts"]}
    assert "image_row_not_build" in codes
    svc = _service_running("16.4-bookworm")
    svc["component_profiles"][0]["installations"] += typed
    blocked = client.post(
        "/api/v1/changes/save", json=change("service", "irrd", svc, base=1, choices=ALL)
    )
    assert blocked.status_code == 422
    codes = {i["code"] for i in blocked.json()["detail"]["preview"]["impacts"]}
    assert "image_row_not_build" in codes
    for path, params in (
        ("/api/v1/report/priorities", {"focus_kind": "image"}),
        ("/api/v1/report/completed-work", {"kind": "image"}),
    ):
        assert client.get(path, params=params).status_code == 422
    p = client.get("/api/v1/report/priorities").json()
    assert "images" not in p["roadmap"] and "upgrade_image_count" not in p
    assert "image_count" not in client.get("/api/v1/report/home").json()["summary"]


def test_findings_inside_a_build_name_it_and_its_target(client, seeded):
    """M52: record pages' findings, Where to focus's hover and Customer-facing exposure name
    the image; the upgrade target is the image's (tags not checked: none fetched)."""
    _image_catalog(
        seeded,
        {
            "lifecycle_source": "manual",
            "manual_lifecycle": [
                {"version_line": "11", "support_end_date": "2024-08-14"}
            ],
        },
    )
    svc = _service_running("14.3-bullseye", customer_facing="yes")
    ok = client.post(
        "/api/v1/changes/save", json=change("service", "irrd", svc, base=1, choices=ALL)
    )
    assert ok.status_code == 200, ok.json()

    detail = client.get("/api/v1/report/services/irrd").json()
    (debian,) = [f for f in detail["findings"] if f["product_id"] == "debian"]
    assert debian["image_reference"] == "postgres:14.3-bullseye"
    assert debian["image_target"] == "tags not checked"

    p = client.get("/api/v1/report/priorities").json()
    row = next(
        r for g in p["focus_groups"] for r in g["rows"] if r["item_id"] == "irrd"
    )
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
