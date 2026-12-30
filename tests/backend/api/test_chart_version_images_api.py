"""D-76 (M62): an external chart version's images suggested for its catalog record, from
the chart archive (kept read) and Artifact Hub, matched to catalog image builds."""

import httpx
from test_helm_api import MON, _mon_transport
from tps.services import evidence

URL = "/api/v1/helm/version-images"


def _chart(**kw) -> dict:
    return {
        "product_id": "mon",
        "display_name": "Mon",
        "purpose": "",
        "package_type": "helm-chart",
        "chart_repo_url": MON,
        "chart_name": "mon",
        **kw,
    }


def _image(pid: str, repo: str, *tags: str) -> dict:
    return {
        "product_id": pid,
        "display_name": pid,
        "purpose": "",
        "package_type": "image",
        "image_repository": repo,
        "builds": [{"tag": t} for t in tags],
    }


def test_suggests_builds_then_lists_the_rest_apart(client, seeded, monkeypatch):
    monkeypatch.setattr(
        evidence, "make_client", lambda: httpx.AsyncClient(transport=_mon_transport())
    )
    seeded(
        "software_product",
        "prom-image",
        _image("prom-image", "quay.io/prometheus/prometheus", "v3.1.0"),
    )
    seeded(
        "software_product",
        "reloader-image",
        _image("reloader-image", "quay.io/prometheus-operator/config-reloader", "2"),
    )
    resp = client.post(URL, json={"product": _chart(), "version": "1.0.0"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["read"]["origin"] == "download"
    assert body["artifacthub_url"]
    rows = {s["name"]: s for s in body["suggestions"]}
    assert set(rows) == {"prometheus", "config-reloader", "exporter"}
    assert rows["prometheus"]["status"] == "ready" and rows["prometheus"]["selected"]
    assert (rows["prometheus"]["product_id"], rows["prometheus"]["tag"]) == ("prom-image", "v3.1.0")
    assert rows["prometheus"]["provenance"] == "chart-default"
    assert rows["config-reloader"]["status"] == "build-not-in-catalog"
    assert not rows["config-reloader"]["selected"]
    assert rows["exporter"]["status"] == "no-image" and rows["exporter"]["product_id"] is None

    # Already recorded with that build: muted, not ticked.
    recorded = _chart(
        chart_versions=[
            {
                "version": "1.0.0",
                "images": [
                    {"name": "prometheus", "build": {"product_id": "prom-image", "tag": "v3.1.0"}}
                ],
            }
        ]
    )
    again = client.post(URL, json={"product": recorded, "version": "1.0.0"}).json()
    prom = next(s for s in again["suggestions"] if s["name"] == "prometheus")
    assert prom["status"] == "recorded" and not prom["selected"]
    assert again["read"]["kept"] is True


def test_custom_and_non_chart_products_are_refused(client, seeded, monkeypatch):
    monkeypatch.setattr(
        evidence, "make_client", lambda: httpx.AsyncClient(transport=_mon_transport())
    )
    custom = client.post(URL, json={"product": _chart(image_source="custom"), "version": "1.0.0"})
    assert custom.status_code == 422
    software = {"product_id": "x", "display_name": "X", "purpose": ""}
    assert client.post(URL, json={"product": software, "version": "1"}).status_code == 422


def test_no_repository_says_why(client, seeded, monkeypatch):
    monkeypatch.setattr(
        evidence, "make_client", lambda: httpx.AsyncClient(transport=_mon_transport())
    )
    resp = client.post(
        URL, json={"product": _chart(chart_repo_url=None, chart_name=None), "version": "1.0.0"}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["read"] is None and "repository" in resp.json()["read_note"]
