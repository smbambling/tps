import httpx
import yaml

from helm_archive import sample_chart
from tps.services import evidence

REPO = "https://charts.example.test/irrd"
INDEX = yaml.safe_dump(
    {
        "apiVersion": "v1",
        "entries": {
            "irrd": [
                {"name": "irrd", "version": "2.1.0", "urls": ["archives/irrd-2.1.0.tgz"]},
                {"name": "irrd", "version": "2.0.0", "urls": ["archives/irrd-2.0.0.tgz"]},
            ]
        },
    }
)


def _transport(calls):
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        calls.append(url)
        if url == f"{REPO}/index.yaml":
            return httpx.Response(200, text=INDEX)
        if url == f"{REPO}/archives/irrd-2.1.0.tgz":
            return httpx.Response(200, content=sample_chart())
        return httpx.Response(404)

    return httpx.MockTransport(handler)


def _setup(save, service_payload):
    save(
        "software_product",
        "irrd-chart",
        {
            "product_id": "irrd-chart",
            "display_name": "IRRD chart",
            "purpose": "",
            "package_type": "helm-chart",
            "chart_repo_url": REPO,
            "chart_name": "irrd",
        },
    )
    save(
        "software_product",
        "irrd-app",
        {"product_id": "irrd-app", "display_name": "irrd", "purpose": ""},
    )
    draft = service_payload
    draft["instances"][0]["chart_installations"] = [
        {
            "chart_installation_id": "irrd-release",
            "product_id": "irrd-chart",
            "chart_version": "2.1.0",
            "release_name": "irrd",
            "namespace": "irrd",
        }
    ]
    draft["component_profiles"].append(
        {"profile_id": "sea", "display_name": "SEA", "installations": []}
    )
    draft["instances"][0]["component_profile_id"] = "sea"
    return draft


def test_discover_adopt_save_then_version_change_goes_stale(
    client, seeded, service_payload, monkeypatch
):
    calls: list[str] = []
    monkeypatch.setattr(
        evidence, "make_client", lambda: httpx.AsyncClient(transport=_transport(calls))
    )
    draft = _setup(seeded, service_payload)
    req = {
        "draft": draft,
        "instance_id": "irrd-sea-instance",
        "chart_installation_id": "irrd-release",
        "values_yaml": "postgresql:\n  image:\n    tag: 16.3.0\n",
    }
    resp = client.post("/api/v1/helm/discover", json=req)
    assert resp.status_code == 200, resp.text
    found = resp.json()
    assert found["archive_url"] == f"{REPO}/archives/irrd-2.1.0.tgz"
    assert found["chart_context"] == f"{REPO}|irrd|2.1.0"
    cands = {(c["source"], c["name"]): c for c in found["candidates"]}
    assert cands[("chart", "irrd")]["product_ids"] == ["irrd-app"]
    pg_image = cands[("image", "postgresql")]
    assert pg_image["provenance"] == "helm-values"
    assert pg_image["status"] == "ambiguous"  # subchart appVersion 16.2.0 vs values 16.3.0
    assert any("do not prove" in w for w in found["warnings"])

    adopt = client.post(
        "/api/v1/helm/adopt",
        json={
            "draft": draft,
            "instance_id": "irrd-sea-instance",
            "chart_installation_id": "irrd-release",
            "chart_context": found["chart_context"],
            "selections": [
                {"candidate": cands[("chart", "irrd")], "product_id": "irrd-app"},
                {"candidate": pg_image, "product_id": "postgresql", "version_override": "16.3.0"},
            ],
        },
    ).json()
    new = adopt["draft"]
    owned = {i["installation_id"]: i for i in new["component_profiles"][1]["installations"]}
    assert owned["irrd-app"]["provenance"] == "chart-default"
    assert owned["postgresql"]["provenance"] == "manual"
    assert adopt["review_paths"]

    saved = seeded("service", "irrd", new, base=1)
    assert not saved.preview.is_blocked

    new["instances"][0]["chart_installations"][0]["chart_version"] = "2.0.0"
    body = {"target_type": "service", "target_id": "irrd", "base_revision": 2, "payload": new}
    preview = client.post("/api/v1/changes/preview", json=body).json()
    stale = [i for i in preview["impacts"] if i["code"] == "chart_context_stale"]
    assert stale and stale[0]["affected_ids"] == ["irrd-app"]  # the manual override persists
    client.post("/api/v1/changes/save", json=body).raise_for_status()
    svc = client.get("/api/v1/report/overview/services").json()
    rows = [
        i
        for s in svc["rows"]
        for inst in s["instances"]
        for i in inst["installations"]
        if i["installation_id"] == "irrd-app"
    ]
    assert rows[0]["evidence_validity"] == "stale-chart-context"
    assert rows[0]["support_ends_band"] == "gray"


def test_discover_errors(client, seeded, service_payload, monkeypatch):
    monkeypatch.setattr(
        evidence, "make_client", lambda: httpx.AsyncClient(transport=_transport([]))
    )
    draft = _setup(seeded, service_payload)
    base = {
        "draft": draft,
        "instance_id": "irrd-sea-instance",
        "chart_installation_id": "irrd-release",
    }
    assert (
        client.post("/api/v1/helm/discover", json={**base, "values_yaml": "- x"}).status_code == 422
    )
    draft["instances"][0]["chart_installations"][0]["chart_version"] = "9.9.9"
    resp = client.post("/api/v1/helm/discover", json=base)
    assert resp.status_code == 502 and "9.9.9" in resp.json()["detail"]
    wrong = {**base, "chart_installation_id": "nope"}
    assert client.post("/api/v1/helm/discover", json=wrong).status_code == 422
