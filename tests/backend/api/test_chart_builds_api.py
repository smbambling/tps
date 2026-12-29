"""D-73 (M56) endpoints: Helm discovery proposes builds from a chart's images, a chart's
builds save through preview → save (409), the report places them in the chart, and a build
a chart deploys can't be removed from the catalog."""

import base64

import httpx
from sqlalchemy import select
from test_helm_api import _setup, _transport
from test_inventory_api import change

from helm_archive import sample_chart
from tps.db.models import SoftwareInstallationRow
from tps.services import evidence

PREVIEW, SAVE = "/api/v1/changes/preview", "/api/v1/changes/save"


def _irrd_image(*tags: str) -> dict:
    return {
        "product_id": "irrd-image",
        "display_name": "irrd",
        "purpose": "",
        "package_type": "image",
        "image_repository": "ghcr.io/irrd/irrd",
        "builds": [
            {"tag": t, "contents": [{"product_id": "irrd-app", "version": t}]} for t in tags
        ],
    }


def test_discover_proposes_builds_then_the_chart_saves_and_reports_them(
    client, seeded, service_payload, monkeypatch
):
    monkeypatch.setattr(
        evidence, "make_client", lambda: httpx.AsyncClient(transport=_transport([]))
    )
    draft = _setup(seeded, service_payload)
    seeded("software_product", "irrd-image", _irrd_image("4.4.2", "4.4.3"))
    seeded(
        "software_product",
        "nginx-image",
        {
            "product_id": "nginx-image",
            "display_name": "nginx",
            "purpose": "",
            "package_type": "image",
            "image_repository": "docker.io/library/nginx",
        },
    )
    req = {"draft": draft, "profile_id": "sea", "chart_installation_id": "irrd-release"}
    found = client.post(
        "/api/v1/helm/discover",
        json={
            **req,
            "archive_base64": base64.b64encode(sample_chart()).decode(),
            "values_yaml": "image:\n  tag: 4.4.3\n",
        },
    )
    assert found.status_code == 200, found.text
    body = found.json()
    by_path = {c["path"]: c for c in body["candidates"] if c["source"] == "image"}
    irrd = by_path["image"]
    assert irrd["product_ids"] == ["irrd-image"] and irrd["build_in_catalog"] is True
    assert (irrd["version"], irrd["provenance"]) == ("4.4.3", "helm-values")
    nginx = by_path["sidecar.image"]
    assert nginx["status"] == "build-not-in-catalog" and nginx["build_in_catalog"] is False

    adopted = client.post(
        "/api/v1/helm/adopt",
        json={
            **req,
            "chart_context": body["chart_context"],
            "selections": [{"candidate": irrd, "product_id": "irrd-image"}],
        },
    )
    assert adopted.status_code == 200, adopted.text
    new = adopted.json()["draft"]
    preview = client.post(PREVIEW, json=change("service", new["service_id"], new, base=1))
    assert preview.status_code == 200
    assert not [i for i in preview.json()["impacts"] if i["severity"] == "blocking"]
    saved = client.post(SAVE, json=change("service", new["service_id"], new, base=1))
    assert saved.status_code == 200, saved.text
    row = client.get(f"/api/v1/services/{new['service_id']}").json()
    (owned,) = [
        i
        for p in row["component_profiles"]
        for i in p["installations"]
        if i["product_id"] == "irrd-image"
    ]
    assert (owned["recorded_version"], owned["provenance"]) == ("4.4.3", "helm-values")
    assert owned["owner_chart_installation_id"] == "irrd-release"
    stale = client.post(SAVE, json=change("service", new["service_id"], new, base=1))
    assert stale.status_code == 409

    detail = client.get(f"/api/v1/report/services/{new['service_id']}").json()
    inst = next(i for i in detail["service"]["instances"] if i["component_profile_id"] == "sea")
    (ref,) = inst["base_images"]
    assert (ref["owner_chart_installation_id"], ref["tag"], ref["provenance"]) == (
        "irrd-release",
        "4.4.3",
        "helm-values",
    )
    inside = [
        i for i in inst["installations"] if i["image_installation_id"] == ref["installation_id"]
    ]
    assert [(i["product_id"], i["recorded_version"]) for i in inside] == [("irrd-app", "4.4.3")]

    # The build the chart deploys can't leave the catalog.
    rev = client.get("/api/v1/products/irrd-image").json()["meta"]["revision"]
    fewer = _irrd_image("4.4.2")
    blocked = client.post(SAVE, json=change("software_product", "irrd-image", fewer, base=rev))
    assert blocked.status_code == 422
    codes = {i["code"] for i in blocked.json()["detail"]["preview"]["impacts"]}
    assert "build_run_by_service" in codes


def test_a_chart_build_not_in_the_catalog_blocks_and_add_component_picks_builds(
    client, seeded, service_payload, db
):
    draft = _setup(seeded, service_payload)
    seeded("software_product", "irrd-image", _irrd_image("4.4.2"))
    req = {"draft": draft, "profile_id": "sea", "chart_installation_id": "irrd-release"}
    bad = client.post(
        "/api/v1/helm/add-component", json={**req, "product_id": "irrd-image", "version": "9"}
    )
    assert bad.status_code == 422 and "Pick one of irrd's builds" in bad.json()["detail"]
    ok = client.post(
        "/api/v1/helm/add-component", json={**req, "product_id": "irrd-image", "version": "4.4.2"}
    )
    assert ok.status_code == 200, ok.text
    new = ok.json()["draft"]
    sid = new["service_id"]
    assert client.post(SAVE, json=change("service", sid, new, base=1)).status_code == 200
    assert (
        db.scalar(
            select(SoftwareInstallationRow.recorded_version).where(
                SoftwareInstallationRow.product_id == "irrd-image"
            )
        )
        == "4.4.2"
    )
    for row in new["component_profiles"][1]["installations"]:
        if row["product_id"] == "irrd-image":
            row["recorded_version"] = "9.9.9"
    blocked = client.post(SAVE, json=change("service", sid, new, base=2))
    assert blocked.status_code == 422
    codes = {i["code"] for i in blocked.json()["detail"]["preview"]["impacts"]}
    assert "chart_build_not_in_catalog" in codes
