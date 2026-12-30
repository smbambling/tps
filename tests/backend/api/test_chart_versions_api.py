"""D-76 (M61) endpoints: Discover proposes a chart version's images (saved to the catalog
through the chart product's preview → save, 409 when stale) and a service's own builds
(from imported values); the service picks the version; the report places the version's
images in the chart; a build or version in use can't be removed; Add component is gone."""

import base64

import httpx
from helm_archive import sample_chart
from test_helm_api import _setup, _transport
from test_inventory_api import change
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
            {"tag": t, "contents": [{"product_id": "irrd-app", "version": t}]}
            for t in tags
        ],
    }


def _blocking(resp) -> set[str]:
    return {
        i["code"]
        for i in resp.json()["detail"]["preview"]["impacts"]
        if i["severity"] == "blocking"
    }


def test_discover_adopt_saves_the_version_then_the_services_override(
    client, seeded, service_payload, monkeypatch
):
    monkeypatch.setattr(
        evidence, "make_client", lambda: httpx.AsyncClient(transport=_transport([]))
    )
    draft = _setup(seeded, service_payload)
    seeded("software_product", "irrd-image", _irrd_image("4.4.2", "4.4.3"))
    req = {"draft": draft, "profile_id": "sea", "chart_installation_id": "irrd-release"}
    archive = base64.b64encode(sample_chart()).decode()

    # The chart's defaults: irrd 4.4.2 goes into the catalog's 2.1.0.
    found = client.post(
        "/api/v1/helm/discover", json={**req, "archive_base64": archive}
    )
    assert found.status_code == 200, found.text
    irrd = next(c for c in found.json()["candidates"] if c["path"] == "image")
    assert irrd["product_ids"] == ["irrd-image"] and irrd["build_in_catalog"] is True
    assert (irrd["version"], irrd["provenance"]) == ("4.4.2", "chart-default")
    adopted = client.post(
        "/api/v1/helm/adopt",
        json={**req, "selections": [{"candidate": irrd, "product_id": "irrd-image"}]},
    )
    assert adopted.status_code == 200, adopted.text
    body = adopted.json()
    product, rev = body["product"], body["product_base_revision"]
    assert body["product_review_paths"] == ["chart_versions[2.1.0].images[irrd]"]
    assert product["chart_versions"] == [
        {
            "version": "2.1.0",
            "images": [
                {
                    "name": "irrd",
                    "build": {"product_id": "irrd-image", "tag": "4.4.2"},
                    "subchart": None,
                }
            ],
            "release_date": None,
        }
    ]
    # Saving the service before the version is in the catalog blocks.
    early = client.post(
        SAVE, json=change("service", draft["service_id"], body["draft"], base=1)
    )
    assert early.status_code == 422 and "chart_version_not_in_catalog" in _blocking(
        early
    )
    saved = client.post(
        SAVE, json=change("software_product", "irrd-chart", product, base=rev)
    )
    assert saved.status_code == 200, saved.text
    stale = client.post(
        SAVE, json=change("software_product", "irrd-chart", product, base=rev)
    )
    assert stale.status_code == 409
    ok = client.post(
        SAVE, json=change("service", draft["service_id"], body["draft"], base=1)
    )
    assert ok.status_code == 200, ok.text

    # Imported values pin 4.4.3: the service's own build.
    req["draft"] = client.get(f"/api/v1/services/{draft['service_id']}").json()
    req["draft"].pop("meta")
    found = client.post(
        "/api/v1/helm/discover", json={**req, "values_yaml": "image:\n  tag: 4.4.3\n"}
    ).json()
    irrd = next(c for c in found["candidates"] if c["path"] == "image")
    assert (irrd["version"], irrd["provenance"], irrd["existing_version"]) == (
        "4.4.3",
        "helm-values",
        "4.4.2",
    )
    body = client.post(
        "/api/v1/helm/adopt",
        json={**req, "selections": [{"candidate": irrd, "product_id": "irrd-image"}]},
    ).json()
    assert body["product"] is None
    (chart,) = [
        c for p in body["draft"]["component_profiles"] for c in p["chart_installations"]
    ]
    assert chart["image_builds"] == {
        "irrd": {"tag": "4.4.3", "provenance": "helm-values"}
    }
    saved = client.post(
        SAVE, json=change("service", draft["service_id"], body["draft"], base=2)
    )
    assert saved.status_code == 200, saved.text

    detail = client.get(f"/api/v1/report/services/{draft['service_id']}").json()
    inst = next(
        i for i in detail["service"]["instances"] if i["component_profile_id"] == "sea"
    )
    (ref,) = inst["base_images"]
    assert ref["installation_id"] == "chart:irrd-release:irrd:irrd-image:4.4.3"
    assert (ref["chart_image"], ref["chart_override"], ref["provenance"]) == (
        "irrd",
        True,
        "helm-values",
    )
    inside = [
        i
        for i in inst["installations"]
        if i["image_installation_id"] == ref["installation_id"]
    ]
    assert [(i["product_id"], i["recorded_version"]) for i in inside] == [
        ("irrd-app", "4.4.3")
    ]

    # Builds and versions in use stay: the version's default, the service's own, the version.
    rev = client.get("/api/v1/products/irrd-image").json()["meta"]["revision"]
    for keep in ("4.4.3", "4.4.2"):
        fewer = client.post(
            SAVE,
            json=change("software_product", "irrd-image", _irrd_image(keep), base=rev),
        )
        assert fewer.status_code == 422
    assert "build_in_chart_version" in _blocking(
        client.post(
            SAVE,
            json=change(
                "software_product", "irrd-image", _irrd_image("4.4.3"), base=rev
            ),
        )
    )
    chart_rev = client.get("/api/v1/products/irrd-chart").json()["meta"]["revision"]
    no_versions = {**product, "chart_versions": []}
    gone = client.post(
        SAVE, json=change("software_product", "irrd-chart", no_versions, base=chart_rev)
    )
    assert gone.status_code == 422 and "chart_version_in_use" in _blocking(gone)


def test_add_component_is_gone(client):
    assert client.post("/api/v1/helm/add-component", json={}).status_code in (404, 405)
