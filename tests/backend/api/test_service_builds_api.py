"""D-73 (M54) endpoints: services run catalog builds through preview → save (409), their
warnings, the report reading builds, a build a service runs blocking its removal, and the
Local host category."""

from sqlalchemy import select
from test_builds_api import SLIM, _custom, _irrd, _python, _software
from test_inventory_api import change

from tps.db.models import ComponentProfileRow, ServiceInstanceRow

PREVIEW, SAVE = "/api/v1/changes/preview", "/api/v1/changes/save"
SLIM_15 = {
    "tag": "3.12.15-slim",
    "contents": [
        {"product_id": "python", "version": "3.12.15"},
        {"product_id": "debian", "version": "12", "distro": True},
    ],
}
IRRD_BUILDS = _irrd(
    _custom("2026.12.1", "3.12.16-slim", "4.2.9", "2026-12-01"),
    _custom("2026.11.3", "3.12.15-slim", "4.2.8", "2026-11-03"),
)


def _service(sea_tag: str | None = "2026.11.3") -> dict:
    return {
        "service_id": "irrd",
        "display_name": "IRRd",
        "component_profiles": [
            {
                "profile_id": "irrd-software",
                "display_name": "Default",
                "containers": [
                    {
                        "name": "irrd",
                        "image": {"product_id": "arin-irrd4", "tag": "2026.12.1"},
                    }
                ],
                "installations": [],
            }
        ],
        "instances": [
            {
                "instance_id": "irrd-iad-instance",
                "display_name": "IRRd IAD",
                "hosting_platform_id": "vm-host-vm",
                "component_profile_id": "irrd-software",
            },
            {
                "instance_id": "irrd-sea-instance",
                "display_name": "IRRd SEA",
                "hosting_platform_id": "vm-host-vm",
                "component_profile_id": "irrd-software",
                "container_builds": {"irrd": sea_tag} if sea_tag else {},
            },
        ],
    }


def _setup(save):
    _software(save)
    save("software_product", "python-image", _python(SLIM, SLIM_15))
    save("software_product", "arin-irrd4", IRRD_BUILDS)
    save(
        "platform",
        "vm-host-vm",
        {
            "platform_id": "vm-host-vm",
            "display_name": "VM host",
            "category": "vm",
            "platform_model": "layered",
        },
    )


def _codes(resp) -> set[tuple[str, str]]:
    body = resp.json()
    impacts = body["impacts"] if "impacts" in body else body["detail"]["preview"]["impacts"]
    return {(i["code"], i["severity"]) for i in impacts}


def test_service_builds_save_409_and_the_report(client, save, db):
    _setup(save)
    preview = client.post(PREVIEW, json=change("service", "irrd", _service()))
    assert preview.status_code == 200
    assert ("instance_older_build", "warning") in _codes(preview)
    saved = client.post(SAVE, json=change("service", "irrd", _service()))
    assert saved.status_code == 200, saved.text
    assert db.scalar(select(ComponentProfileRow.containers)) == [
        {"name": "irrd", "image": {"product_id": "arin-irrd4", "tag": "2026.12.1"}}
    ]
    rows = db.execute(select(ServiceInstanceRow.instance_id, ServiceInstanceRow.container_builds))
    tags = {r[0]: r[1] for r in rows}
    assert tags == {"irrd-iad-instance": {}, "irrd-sea-instance": {"irrd": "2026.11.3"}}
    stored = client.get("/api/v1/services/irrd").json()
    assert stored["instances"][1]["container_builds"] == {"irrd": "2026.11.3"}
    assert stored["meta"]["updated_by"] == "local-user"

    again = client.post(SAVE, json=change("service", "irrd", _service(), base=1))
    assert again.status_code == 200, again.text
    stale = client.post(SAVE, json=change("service", "irrd", _service(None), base=1))
    assert stale.status_code == 409

    detail = client.get("/api/v1/report/services/irrd").json()
    iad, sea = detail["service"]["instances"]
    assert (iad["containers"][0]["reference"], sea["containers"][0]["reference"]) == (
        "arin-irrd4:2026.12.1",
        "arin-irrd4:2026.11.3",
    )
    assert iad["software_group"] != sea["software_group"]
    versions = {i["product_id"]: i["recorded_version"] for i in sea["installations"]}
    assert versions == {"python": "3.12.15", "debian": "12", "irrd": "4.2.8"}
    irrd = next(i for i in sea["installations"] if i["product_id"] == "irrd")
    assert (irrd["build_origin"], irrd["image_reference"]) == (
        "added",
        "arin-irrd4:2026.11.3",
    )
    (ref,) = sea["base_images"]
    assert (ref["build"], ref["image_source"]) == (True, "custom")

    sw = client.get("/api/v1/report/overview/software").json()["rows"]
    assert "arin-irrd4" in {r["product_id"] for r in sw}


def test_build_not_in_catalog_blocks(client, save):
    _setup(save)
    blocked = client.post(SAVE, json=change("service", "irrd", _service("2025.1.1")))
    assert blocked.status_code == 422
    assert ("build_not_in_catalog", "blocking") in _codes(blocked)


def test_a_build_a_service_runs_cannot_be_removed(client, save):
    _setup(save)
    assert client.post(SAVE, json=change("service", "irrd", _service())).status_code == 200
    rev = client.get("/api/v1/products/arin-irrd4").json()["meta"]["revision"]
    fewer = _irrd(_custom("2026.12.1", "3.12.16-slim", "4.2.9", "2026-12-01"))
    blocked = client.post(SAVE, json=change("software_product", "arin-irrd4", fewer, base=rev))
    assert blocked.status_code == 422
    assert ("build_run_by_service", "blocking") in _codes(blocked)
    removal = client.post(
        PREVIEW, json=change("software_product", "arin-irrd4", op="remove", base=rev)
    )
    assert ("product_in_use", "blocking") in _codes(removal)


def test_local_host_platform(client):
    r = client.get(
        "/api/v1/ids/suggest",
        params={"kind": "platform", "name": "CI runner", "category": "local_host"},
    )
    assert r.json()["id"] == "ci-runner-local"
    payload = {
        "platform_id": "ci-runner-local",
        "display_name": "CI runner",
        "category": "local_host",
        "platform_model": "layered",
    }
    saved = client.post(SAVE, json=change("platform", "ci-runner-local", payload))
    assert saved.status_code == 200, saved.text
    assert client.get("/api/v1/platforms/ci-runner-local").json()["category"] == "local_host"


def test_upgrade_rules_for_builds(client, save):
    """M55: SEA's newer build is the image row's update, IRRd 4.2.9 comes with it (counted
    once), and the base under the build carries its own currency."""
    _setup(save)
    assert client.post(SAVE, json=change("service", "irrd", _service())).status_code == 200
    detail = client.get("/api/v1/report/services/irrd").json()["service"]
    iad, sea = detail["instances"]
    (ref,) = sea["base_images"]
    assert (ref["currency_band"], ref["update_to"], ref["tags_url"]) == (
        "amber",
        "2026.12.1",
        None,
    )
    assert ref["base"]["reference"] == "python:3.12.15-slim"
    assert ref["base"]["tags_not_checked"]  # no tags fetched in the test database
    assert iad["base_images"][0]["currency_band"] == "green"
    assert [(u["product_display_name"], u["update_to"]) for u in detail["updates"]] == [
        ("arin-irrd4", "2026.12.1")
    ]
    rows = client.get("/api/v1/report/overview/services").json()["rows"]
    (row,) = [r for r in rows if r["service_id"] == "irrd"]
    assert row["update_count"] == 1
    sw = client.get("/api/v1/report/overview/software", params={"upgrades": True}).json()
    assert "arin-irrd4" in {r["product_id"] for r in sw["rows"]}


def _charted(sid: str, platform: str = "iad-okd-primary-cluster") -> dict:
    return {
        "service_id": sid,
        "display_name": sid,
        "component_profiles": [
            {
                "profile_id": f"{sid}-set",
                "display_name": "Default",
                "chart_installations": [
                    {
                        "chart_installation_id": f"{sid}-chart",
                        "product_id": "rrdp-chart",
                        "chart_version": "1.0.0",
                        "release_name": "rrdp",
                        "namespace": "rrdp",
                    }
                ],
            }
        ],
        "instances": [
            {
                "instance_id": f"{sid}-instance",
                "display_name": sid,
                "hosting_platform_id": platform,
                "component_profile_id": f"{sid}-set",
            }
        ],
    }


def test_a_release_name_and_namespace_twice_on_one_cluster_blocks(client, save):
    """D-74: Helm keeps one release per name in a namespace, so a second service on the
    cluster with the same release blocks; on another cluster it saves."""
    chart = {"product_id": "rrdp-chart", "display_name": "rrdp", "purpose": "x"}
    save(
        "software_product",
        "rrdp-chart",
        chart
        | {
            "package_type": "helm-chart",
            "image_source": "custom",
            "chart_versions": [{"version": "1.0.0"}],
        },
    )
    for pid in ("iad-okd-primary-cluster", "sea-okd-primary-cluster"):
        save(
            "platform",
            pid,
            {
                "platform_id": pid,
                "display_name": pid,
                "category": "cluster",
                "platform_model": "layered",
            },
        )
    assert client.post(SAVE, json=change("service", "rrdp", _charted("rrdp"))).status_code == 200
    blocked = client.post(SAVE, json=change("service", "rrdp-2", _charted("rrdp-2")))
    assert blocked.status_code == 422
    assert ("helm_release_twice", "blocking") in _codes(blocked)
    other = _charted("rrdp-2", "sea-okd-primary-cluster")
    assert client.post(SAVE, json=change("service", "rrdp-2", other)).status_code == 200


def test_removing_a_set_and_its_instances_in_one_save(client, save):
    """M59: the dev data's "IRRd database" set and its instances removed in one save (the
    instances go before the set they point at)."""
    _setup(save)
    two = _service()
    two["component_profiles"].append(
        {
            "profile_id": "irrd-database",
            "display_name": "IRRd database",
            "installations": [],
        }
    )
    two["instances"].append(
        {
            "instance_id": "irrd-iad-database-instance",
            "display_name": "IRRd IAD database",
            "hosting_platform_id": "vm-host-vm",
            "component_profile_id": "irrd-database",
        }
    )
    assert client.post(SAVE, json=change("service", "irrd", two)).status_code == 200
    saved = client.post(SAVE, json=change("service", "irrd", _service(), base=1))
    assert saved.status_code == 200, saved.text
    stored = client.get("/api/v1/services/irrd").json()
    assert [p["profile_id"] for p in stored["component_profiles"]] == ["irrd-software"]


def test_software_page_sections_and_an_images_contents(client, save):
    """D-81 (M67): sections with counts, each row's section, an image usage's contents and
    the content that sets its support band."""
    _setup(save)
    assert client.post(SAVE, json=change("service", "irrd", _service())).status_code == 200
    body = client.get("/api/v1/report/overview/software").json()
    rows = {r["product_id"]: r for r in body["rows"]}
    groups = [r["kind_group"] for r in body["rows"]]
    assert groups == sorted(groups, key=["software", "helm-chart", "image"].index)
    assert body["kind_counts"] == {
        k: groups.count(k) for k in ("software", "image") if groups.count(k)
    }
    assert rows["arin-irrd4"]["kind_group"] == "image"
    iad = next(
        u
        for u in rows["arin-irrd4"]["installations"]
        if u["installation"]["recorded_version"] == "2026.12.1"
    )
    assert [(c["name"], c["version"]) for c in iad["contents"]] == [
        ("Python", "3.12.16"),
        ("Debian", "12"),
        ("IRRd", "4.2.9"),
    ]
    assert iad["installation"]["support_from"] is not None
    py = rows["python"]["installations"][0]
    assert py["contents"] == [] and py["installation"]["image_reference"].startswith("arin-irrd4:")
    only = client.get("/api/v1/report/overview/software", params={"kind": "image"}).json()
    assert only["kind_counts"] == body["kind_counts"]
    assert {r["kind_group"] for r in only["rows"]} == {"image"}
