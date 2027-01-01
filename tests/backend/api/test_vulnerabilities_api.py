"""D-89 (M77): the CPE field, Refresh vulnerabilities, the page and Find, against recorded
NVD, CISA KEV and EPSS responses (no live calls)."""

from datetime import UTC, datetime

import httpx
import pytest

from evidence_recorded import NVD_CVES, NVD_ROUTES, Recorded, recorded
from tps.db.models import VulnerabilityRunRow
from tps.providers import cisa_kev, nvd
from tps.services import vulnerabilities as service

CVES = NVD_CVES
ROUTES = NVD_ROUTES
BIND = {"product_id": "bind", "display_name": "BIND", "purpose": "DNS"}
HOST = {
    "platform_id": "dns-vm",
    "display_name": "dns-vm",
    "category": "vm",
    "platform_model": "layered",
    "team_id": "ops",
    "installations": [
        {"installation_id": "bind", "product_id": "bind", "recorded_version": "9.18.20"}
    ],
}


@pytest.fixture
def nvd_recorded(monkeypatch):
    routes = dict(ROUTES)
    monkeypatch.setattr(nvd, "PAGE_SIZE", 3)
    monkeypatch.setattr(
        service, "make_client", lambda: httpx.AsyncClient(transport=recorded(routes))
    )
    # The run reads on 2026-12-31: CVE-2015-5477 is kept for KEV, 2015-8461 is old.
    monkeypatch.setattr(service, "datetime", _Fixed)
    return routes


class _Fixed(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime(2026, 12, 31, 12, tzinfo=tz or UTC)


@pytest.fixture
def bind(seeded, save):
    save("software_product", "bind", BIND)
    save("platform", "dns-vm", HOST)
    return save


def _preview(client, payload, base):
    return client.post(
        "/api/v1/changes/preview",
        json={
            "target_type": "software_product",
            "target_id": payload["product_id"],
            "operation": "upsert",
            "base_revision": base,
            "payload": payload,
        },
    ).json()


def test_cpe_is_normalized_and_a_bad_one_blocks(client, bind):
    bad = _preview(client, {**BIND, "nvd_cpe": "bind"}, 1)
    assert [i["code"] for i in bad["impacts"] if i["severity"] == "blocking"] == ["nvd_cpe_invalid"]
    good = _preview(client, {**BIND, "nvd_cpe": "cpe:2.3:a:ISC:BIND:9.18.0:*:*:*:*:*:*:*"}, 1)
    assert not [i for i in good["impacts"] if i["severity"] == "blocking"]
    assert {d["path"]: d["new_value"] for d in good["diffs"]}["nvd_cpe"] == "isc:bind"
    # An image or chart is not looked up: its CPE is dropped, and the preview says so.
    image = _preview(
        client,
        {
            "product_id": "x-image",
            "display_name": "x",
            "purpose": "",
            "package_type": "image",
            "image_repository": "nginx",
            "nvd_cpe": "f5:nginx",
        },
        0,
    )
    assert any("Vulnerabilities from (NVD)" in i["message"] for i in image["impacts"])


def test_refresh_reads_keeps_and_shows(client, bind, nvd_recorded):
    page = client.get("/api/v1/vulnerabilities").json()
    assert page["rows"] == [] and "bind" in {n["product_id"] for n in page["not_checked"]}
    assert page["window_months"] == 12 and page["floor"] == "high" and page["run"] is None

    bind("software_product", "bind", {**BIND, "nvd_cpe": "isc:bind"}, base=1)
    run = client.post("/api/v1/vulnerabilities/refresh").json()
    assert run["status"] == "done" and run["failed_count"] == 0 and run["created_by"]
    by = {r["product_id"]: r for r in run["results"]}
    assert by["bind"]["status"] == "ok" and by["bind"]["read_count"] == 6
    assert by["nginx"]["status"] == "not_mapped"
    assert run["total"] == 1 and run["done"] == 1

    page = client.get("/api/v1/vulnerabilities").json()
    (row,) = page["rows"]
    assert row["platforms"] == ["dns-vm"] and row["read_at"]
    # D-90: BIND 9.18.20 is in NVD's range of two; the KEV one (9.1 to 9.10) is outside.
    assert [c["cve_id"] for c in row["cves"]] == ["CVE-2026-13321", "CVE-2026-1519"]
    assert (row["in_range_installations"], row["installation_count"]) == (1, 1)
    assert (row["outside_count"], row["kev_outside"]) == (2, ["CVE-2015-5477"])
    assert (row["advisory_count"], row["exploited_count"]) == (2, 0)
    (where,) = row["cves"][0]["installations"]
    assert (where["record"], where["version"], where["state"]) == (
        "dns-vm",
        "9.18.20",
        "in_range",
    )
    assert row["cves"][0]["ranges"] and page["outside_cves"] == 2 and page["exploited_rows"] == 0

    page = client.get("/api/v1/vulnerabilities", params={"outside": True}).json()
    (row,) = page["rows"]
    assert page["outside"]
    # KEV first (old, kept for KEV), then the highest score (NVD's 9.8), then newest.
    assert [c["cve_id"] for c in row["cves"]] == [
        "CVE-2015-5477",
        "CVE-2026-3593",
        "CVE-2026-13321",
        "CVE-2026-1519",
    ]
    assert (row["advisory_count"], row["exploited_count"], row["critical_count"]) == (
        4,
        1,
        1,
    )
    assert row["highest_severity"] == "critical" and row["newest"] == "2026-07-22"
    first = row["cves"][0]
    assert first["kev"]["date_added"] == "2026-10-08" and first["epss"]["probability"] > 0.9
    assert first["url"] == "https://nvd.nist.gov/vuln/detail/CVE-2015-5477"
    assert row["cves"][2]["affected"]
    assert row["cves"][0]["state"] == "outside"
    chips = client.get(
        "/api/v1/vulnerabilities",
        params={"exploited": True, "q": "bind", "outside": True},
    ).json()
    assert [r["product_id"] for r in chips["rows"]] == ["bind"]


def test_a_failed_read_keeps_the_stored_cves(client, bind, nvd_recorded):
    bind("software_product", "bind", {**BIND, "nvd_cpe": "isc:bind"}, base=1)
    client.post("/api/v1/vulnerabilities/refresh")
    nvd_recorded[CVES.format(start=0)] = Recorded(status=403, headers={"message": "Rate limit"})
    run = client.post("/api/v1/vulnerabilities/refresh", json={"product_ids": ["bind"]}).json()
    assert run["product_ids"] == ["bind"] and run["failed_count"] == 1
    assert "Rate limit" in run["results"][0]["message"]
    (row,) = client.get("/api/v1/vulnerabilities").json()["rows"]
    assert row["advisory_count"] == 2 and "Rate limit" in row["failed"]
    # Without the KEV catalog nothing is replaced.
    del nvd_recorded[cisa_kev.FEED]
    nvd_recorded[CVES.format(start=0)] = "nvd_bind_cves_p1.json"
    run = client.post("/api/v1/vulnerabilities/refresh").json()
    assert run["failed_count"] == 1 and "KEV" in run["note"]
    assert client.get("/api/v1/vulnerabilities").json()["rows"][0]["advisory_count"] == 2


def test_a_saved_version_change_shows_without_a_refresh(client, bind, nvd_recorded):
    bind("software_product", "bind", {**BIND, "nvd_cpe": "isc:bind"}, base=1)
    client.post("/api/v1/vulnerabilities/refresh")
    moved = {
        **HOST,
        "installations": [{**HOST["installations"][0], "recorded_version": "9.20.22"}],
    }
    bind("platform", "dns-vm", moved, base=1)
    (row,) = client.get("/api/v1/vulnerabilities").json()["rows"]
    assert [c["cve_id"] for c in row["cves"]] == ["CVE-2026-3593", "CVE-2026-13321"]
    assert row["cves"][0]["installations"][0]["version"] == "9.20.22"


def test_a_record_kept_before_ranges_were_stored_is_cant_tell(client, bind, nvd_recorded, db):
    from tps.db.models import VulnerabilityRecordRow

    bind("software_product", "bind", {**BIND, "nvd_cpe": "isc:bind"}, base=1)
    client.post("/api/v1/vulnerabilities/refresh")
    for r in db.query(VulnerabilityRecordRow):
        r.payload = {k: x for k, x in r.payload.items() if k != "ranges"}
    db.commit()
    (row,) = client.get("/api/v1/vulnerabilities").json()["rows"]
    assert row["advisory_count"] == 4 and row["outside_count"] == 0
    reason = row["cves"][0]["installations"][0]["reason"]
    assert {c["state"] for c in row["cves"]} == {"cant_tell"} and "Refresh" in reason


def test_refresh_scope_errors_and_one_at_a_time(client, bind, nvd_recorded, db):
    assert (
        client.post("/api/v1/vulnerabilities/refresh", json={"product_ids": []}).status_code == 422
    )
    out = client.post("/api/v1/vulnerabilities/refresh", json={"product_ids": ["bind", "nope"]})
    assert out.status_code == 422 and "nope" in str(out.json())
    now = datetime.now(UTC)
    db.add(
        VulnerabilityRunRow(
            run_id="r1",
            started_at=now,
            heartbeat_at=now,
            created_by="u",
            status="running",
            total=3,
            results=[],
        )
    )
    db.commit()
    assert client.post("/api/v1/vulnerabilities/refresh").status_code == 409
    assert client.get("/api/v1/vulnerabilities").json()["run"]["status"] == "running"


def test_cpe_candidates(client, bind, nvd_recorded):
    got = client.get("/api/v1/vulnerabilities/cpe-candidates", params={"product_id": "bind"}).json()
    # The purpose ("DNS") is searched too; it adds nothing recorded.
    assert got["query"] == "BIND or DNS" and got["candidates"][0]["cpe"] == "isc:bind"
    assert got["candidates"][0]["exact"] is True
    # Nothing recorded for another name: NVD's answer is the message, not an error.
    other = client.get(
        "/api/v1/vulnerabilities/cpe-candidates",
        params={"product_id": "new", "name": "Unbound"},
    ).json()
    assert other["candidates"] == [] and "HTTP 404" in other["message"]
    assert (
        client.get(
            "/api/v1/vulnerabilities/cpe-candidates", params={"product_id": "nope"}
        ).status_code
        == 404
    )


def _dns(bind):
    import copy

    from conftest import SERVICE

    dns = copy.deepcopy(SERVICE)
    dns.update(service_id="dns", display_name="DNS", customer_facing="no")
    dns["component_profiles"][0]["profile_id"] = "dns-set"
    dns["component_profiles"][0]["installations"] = [
        {"installation_id": "bind", "product_id": "bind", "recorded_version": "9.18.20"}
    ]
    dns["instances"] = [
        {
            "instance_id": "dns-a",
            "display_name": "DNS A",
            "hosting_platform_id": "dns-vm",
            "component_profile_id": "dns-set",
        }
    ]
    bind("service", "dns", dns)


def test_where_narrows_the_page_and_summary_counts_when_read(client, bind, nvd_recorded):
    _dns(bind)
    summary = client.get("/api/v1/report/home").json()
    (row,) = summary["internal_facing"]["rows"]
    # Before any read: the mapped-or-not state, never "0 in range".
    assert row["own_cves"]["status"] == "not_checked"
    assert row["own_cves"]["not_checked_names"] == ["BIND"]

    bind("software_product", "bind", {**BIND, "nvd_cpe": "isc:bind"}, base=1)
    assert (
        client.get("/api/v1/report/home").json()["internal_facing"]["rows"][0]["own_cves"]["status"]
        == "not_read"
    )
    client.post("/api/v1/vulnerabilities/refresh")
    (row,) = client.get("/api/v1/report/home").json()["internal_facing"]["rows"]
    # BIND 9.18.20 on the service and on its host: two in range each, KEV outside.
    own, host = row["own_cves"], row["host_cves"]
    assert (own["where"], own["status"], own["in_range"], own["exploited"]) == (
        "service:dns",
        "counted",
        2,
        0,
    )
    assert (host["where"], host["in_range"]) == ("hosts:dns", 2) and own["read_at"]

    page = client.get("/api/v1/vulnerabilities", params={"where": "service:dns"}).json()
    assert page["where"] == {
        "value": "service:dns",
        "kind": "service",
        "record_id": "dns",
        "label": "Service: DNS",
    }
    (r,) = page["rows"]
    assert r["services"] == ["DNS"] and r["platforms"] == []
    assert [i["record"] for i in r["cves"][0]["installations"]] == ["DNS"]
    assert (
        client.get("/api/v1/vulnerabilities", params={"where": "service:irrd"}).json()["rows"] == []
    )
    hosts = client.get("/api/v1/vulnerabilities", params={"where": "hosts:dns"}).json()
    assert hosts["where"]["label"] == "Hosts of DNS" and hosts["rows"][0]["platforms"] == ["dns-vm"]
    for bad in ("service:nope", "nope"):
        assert client.get("/api/v1/vulnerabilities", params={"where": bad}).status_code == 422


def test_a_services_os_is_left_out_of_its_counts_and_flagged_on_the_page(
    client, bind, nvd_recorded
):
    """D-95 (M83): BIND marked Operating system (after its read), on DNS's instance."""
    _dns(bind)
    bind("software_product", "bind", {**BIND, "nvd_cpe": "isc:bind"}, base=1)
    client.post("/api/v1/vulnerabilities/refresh")
    bind(
        "software_product",
        "bind",
        {**BIND, "nvd_cpe": "isc:bind", "operating_system": True},
        base=2,
    )
    (row,) = client.get("/api/v1/report/home").json()["internal_facing"]["rows"]
    own, host = row["own_cves"], row["host_cves"]
    assert (own["status"], own["in_range"], own["exploited"]) == ("counted", 0, 0)
    assert own["os_left_out"] == [
        {
            "product_id": "bind",
            "name": "BIND 9.18.20",
            "place": "instance",
            "read": True,
            "in_range": 2,
            "exploited": 0,
        }
    ]
    assert own["os_left_out_note"] == (
        "Not counted: BIND 9.18.20, the OS installed on an instance (2 in range)."
    )
    # The host's OS is its own layer: still counted.
    assert (host["in_range"], host["os_left_out"]) == (2, [])
    page = client.get("/api/v1/vulnerabilities", params={"where": "service:dns"}).json()
    (r,) = page["rows"]
    assert r["left_out_of_service"] and r["display_name"] == "BIND"
    assert page["left_out_note"].startswith("Summary and Where to focus leave BIND 9.18.20 out")
    hosts = client.get("/api/v1/vulnerabilities", params={"where": "hosts:dns"}).json()
    assert hosts["left_out_note"] is None and not hosts["rows"][0]["left_out_of_service"]


def test_priorities_counts_each_rows_own_cves_when_read(client, bind, nvd_recorded):
    """D-91 §4 (M80): the CVEs column, Exploited in range and the not-checked count."""
    thin = {"business_criticality": "critical", "observability_coverage": "none"}
    bind("platform", "dns-vm", {**HOST, "assessment": thin}, base=1)
    bind("software_product", "bind", {**BIND, "nvd_cpe": "isc:bind"}, base=1)
    client.post("/api/v1/vulnerabilities/refresh")
    p = client.get("/api/v1/report/priorities", params={"focus_expanded": "true"}).json()
    rows = [r for g in p["focus_groups"] for r in g["rows"]]
    assert "dns-vm" in {r["item_id"] for r in rows}
    for r in rows:
        assert r["cves"]["where"] == f"{r['item_type']}:{r['item_id']}"
    dns = next(r for r in rows if r["item_id"] == "dns-vm")["cves"]
    assert (dns["status"], dns["in_range"], dns["exploited"]) == ("counted", 2, 0)
    # No KEV CVE is In NVD's range here (CVE-2015-5477 is outside 9.18.20).
    assert (p["focus_exploited"], p["focus_exploited_count"]) == (False, 0)
    only = client.get("/api/v1/report/priorities", params={"focus_exploited": "true"}).json()
    assert only["focus_exploited"] and only["focus_count"] == 0 and only["focus_groups"] == []
    page = client.get("/api/v1/vulnerabilities").json()
    assert p["gaps"]["vulnerabilities_not_checked"] == len(page["not_checked"]) > 0
    # It is not a Missing data gap.
    gaps = p["gaps"]
    assert gaps["total"] == sum(
        gaps[k]
        for k in (
            "support_dates",
            "criticality",
            "other_dimensions",
            "jira_component",
            "base_image_distro",
        )
    )
