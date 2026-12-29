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
                "image": {"product_id": "arin-irrd4", "tag": "2026.12.1"},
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
                "build_tag": sea_tag,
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
    assert db.scalar(select(ComponentProfileRow.image_build)) == {
        "product_id": "arin-irrd4",
        "tag": "2026.12.1",
    }
    rows = db.execute(select(ServiceInstanceRow.instance_id, ServiceInstanceRow.build_tag))
    tags = {r[0]: r[1] for r in rows}
    assert tags == {"irrd-iad-instance": None, "irrd-sea-instance": "2026.11.3"}
    stored = client.get("/api/v1/services/irrd").json()
    assert stored["instances"][1]["build_tag"] == "2026.11.3"
    assert stored["meta"]["updated_by"] == "local-user"

    again = client.post(SAVE, json=change("service", "irrd", _service(), base=1))
    assert again.status_code == 200, again.text
    stale = client.post(SAVE, json=change("service", "irrd", _service(None), base=1))
    assert stale.status_code == 409

    detail = client.get("/api/v1/report/services/irrd").json()
    iad, sea = detail["service"]["instances"]
    assert (iad["build_reference"], sea["build_reference"]) == (
        "arin-irrd4:2026.12.1",
        "arin-irrd4:2026.11.3",
    )
    versions = {i["product_id"]: i["recorded_version"] for i in sea["installations"]}
    assert versions == {"python": "3.12.15", "debian": "12", "irrd": "4.2.8"}
    irrd = next(i for i in sea["installations"] if i["product_id"] == "irrd")
    assert (irrd["build_origin"], irrd["image_reference"]) == ("added", "arin-irrd4:2026.11.3")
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
