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
    chart = {
        "chart_installation_id": "irrd-release",
        "product_id": "irrd-chart",
        "chart_version": "2.1.0",
        "release_name": "irrd",
        "namespace": "irrd",
    }
    draft["component_profiles"].append(
        {
            "profile_id": "sea",
            "display_name": "SEA",
            "installations": [],
            "chart_installations": [chart],
        }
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
        "profile_id": "sea",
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
            "profile_id": "sea",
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

    new["component_profiles"][1]["chart_installations"][0]["chart_version"] = "2.0.0"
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
        "profile_id": "sea",
        "chart_installation_id": "irrd-release",
    }
    assert (
        client.post("/api/v1/helm/discover", json={**base, "values_yaml": "- x"}).status_code == 422
    )
    draft["component_profiles"][1]["chart_installations"][0]["chart_version"] = "9.9.9"
    resp = client.post("/api/v1/helm/discover", json=base)
    assert resp.status_code == 502 and "9.9.9" in resp.json()["detail"]
    wrong = {**base, "chart_installation_id": "nope"}
    assert client.post("/api/v1/helm/discover", json=wrong).status_code == 422


MON = "https://charts.example.test/mon"
MON_INDEX = yaml.safe_dump(
    {"entries": {"mon": [{"name": "mon", "version": "1.0.0", "urls": ["mon-1.0.0.tgz"]}]}}
)
AH = "https://artifacthub.io/api/v1/packages"


def _mon_transport():
    from helm_archive import chart

    archive = chart(
        "mon",
        "1.0.0",
        "1.0.0",
        {
            "server": {"image": {"repository": "quay.io/prometheus/prometheus", "tag": "v3.1.0"}},
            "reloader": {
                "image": {"repository": "quay.io/prometheus-operator/config-reloader", "tag": "1"}
            },
            "extra": {"image": {"repository": "ghcr.io/acme/exporter", "tag": "0.4.0"}},
        },
    )
    search = {"packages": [{"name": "mon", "repository": {"name": "acme", "url": MON}}]}
    declared = {
        "containers_images": [
            {"image": "quay.io/prometheus/prometheus:v3.1.0"},
            {"image": "quay.io/prometheus-operator/config-reloader:1"},
        ],
        "links": [],
    }
    eol = {"result": [{"name": "prometheus", "label": "Prometheus", "aliases": []}]}

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == f"{MON}/index.yaml":
            return httpx.Response(200, text=MON_INDEX)
        if url == f"{MON}/mon-1.0.0.tgz":
            return httpx.Response(200, content=archive)
        if url.startswith(f"{AH}/search?ts_query_web=mon&"):
            return httpx.Response(200, json=search)
        if url == f"{AH}/helm/acme/mon/1.0.0":
            return httpx.Response(200, json=declared)
        if url == "https://endoflife.date/api/v1/products":
            return httpx.Response(200, json=eol)
        return httpx.Response(404)

    return httpx.MockTransport(handler)


def test_discover_suggests_catalog_products_then_rematches(
    client, seeded, service_payload, monkeypatch
):
    monkeypatch.setattr(
        evidence, "make_client", lambda: httpx.AsyncClient(transport=_mon_transport())
    )
    chart_product = {
        "product_id": "mon-chart",
        "display_name": "Mon chart",
        "purpose": "",
        "package_type": "helm-chart",
        "chart_repo_url": MON,
        "chart_name": "mon",
    }
    seeded("software_product", "mon-chart", chart_product)
    draft = service_payload
    pid = draft["instances"][0]["component_profile_id"]
    profile = next(p for p in draft["component_profiles"] if p["profile_id"] == pid)
    profile["chart_installations"] = [
        {
            "chart_installation_id": "mon",
            "product_id": "mon-chart",
            "chart_version": "1.0.0",
            "release_name": "mon",
            "namespace": "mon",
        }
    ]
    req = {"draft": draft, "profile_id": pid, "chart_installation_id": "mon"}
    resp = client.post("/api/v1/helm/discover", json=req)
    assert resp.status_code == 200, resp.text
    found = resp.json()
    assert found["artifacthub"]["key"] == "acme/mon"
    by = {s["suggestion_id"]: s for s in found["suggestions"]}
    assert set(by) == {"prometheus", "configreloader", "exporter"}
    prom = by["prometheus"]
    assert prom["selected"] and prom["declared"] and prom["source"] == "endoflife"
    assert prom["draft"]["lifecycle_source"] == "endoflife:prometheus"
    assert not by["configreloader"]["selected"]  # helper
    exporter = by["exporter"]
    assert exporter["declared"] is False and not exporter["selected"]
    assert exporter["draft"]["release_source"] == "github:acme/exporter"

    # Add to catalog goes through the normal preview → save, one product at a time.
    body = {
        "target_type": "software_product",
        "target_id": "prometheus",
        "base_revision": 0,
        "payload": prom["draft"],
    }
    preview = client.post("/api/v1/changes/preview", json=body).json()
    assert not [i for i in preview["impacts"] if i["severity"] == "blocking"]
    client.post("/api/v1/changes/save", json=body).raise_for_status()

    again = client.post("/api/v1/helm/discover", json=req).json()
    server = next(c for c in again["candidates"] if c["name"] == "prometheus")
    assert server["status"] == "matched" and server["product_ids"] == ["prometheus"]
    assert "prometheus" not in {s["suggestion_id"] for s in again["suggestions"]}


def test_discover_without_artifacthub_says_so(client, seeded, service_payload, monkeypatch):
    monkeypatch.setattr(
        evidence, "make_client", lambda: httpx.AsyncClient(transport=_transport([]))
    )
    draft = _setup(seeded, service_payload)
    req = {
        "draft": draft,
        "profile_id": "sea",
        "chart_installation_id": "irrd-release",
    }
    found = client.post("/api/v1/helm/discover", json=req).json()
    assert found["artifacthub"] is None and "Artifact Hub" in found["artifacthub_note"]
    assert all(not s["selected"] for s in found["suggestions"])
