def test_labels_include_focus_rules(client):
    labels = client.get("/api/v1/labels").json()
    assert labels["FocusRule"]["critical_lifecycle"] == "Critical with lifecycle risk"
    # D-60: users read versions, not lines.
    assert (
        labels["FocusRule"]["likely_unsupported"] == "Support unknown, version likely unsupported"
    )
    assert "jira_strain" not in labels["FocusRule"]  # D-59
    # D-63: a single point of failure is no longer a rule.
    assert labels["FocusRule"]["critical_observability"] == "Critical with thin observability"
    assert set(labels["FocusFactCode"]) == {
        "business_criticality",
        "observability_coverage",
        "release_line",
    }


HEAD = (
    "Issue key,Status,Resolved,Component/s,Assignee,Custom field (Operations Portfolio Work Type)\n"
)


def test_where_to_focus_cites_no_jira(client, seeded, service_payload):
    """D-59: 8 unplanned tickets, one participant and no documentation place no record and
    add no tag or fact, on Priorities or the record page."""
    seeded(
        "service",
        "irrd",
        {
            **service_payload,
            "jira_component": "irrd",
            "assessment": {
                "business_criticality": "low",
                "documentation_coverage": "none",
            },
        },
        base=1,
    )
    csv = HEAD + "".join(f"OPS-{n},Done,24/Mar/26 3:15 PM,irrd,Ana,Unplanned\n" for n in range(8))
    upload = {"files": [{"filename": "q1.csv", "content": csv}]}
    assert client.post("/api/v1/jira/imports", json=upload).status_code == 200
    p = client.get("/api/v1/report/priorities", params={"focus_expanded": "true"}).json()
    rows = [r for g in p["focus_groups"] for r in g["rows"]]
    assert "irrd" not in {r["item_id"] for r in rows}
    assert all("tags" not in r for r in rows)  # D-60: columns, no tags
    d = client.get("/api/v1/report/services/irrd").json()
    assert d["focus"] == [] and d["work"]["ticket_count"] == 8


def test_overview_tabs_and_completed_work(client, seeded):
    status = client.get("/api/v1/report/status").json()
    assert status["build_warnings"] == []
    assert [t["team_id"] for t in status["teams"]] == ["ops", "unassigned"]

    platforms = client.get("/api/v1/report/overview/platforms", params={"team_id": "ops"}).json()
    assert platforms["page"] == {"page": 1, "page_size": 50, "total": 2}
    assert platforms["focus_count"] == 0 and "needs_attention_count" not in platforms
    assert "needs_attention" not in platforms and "where_to_focus" not in platforms
    assert platforms["platform_rollup"]["gray_count"] == 2
    assert [c["status"] for c in platforms["summary"]] == [
        "red",
        "amber",
        "update",
        "gray",
    ]
    gray = client.get(
        "/api/v1/report/overview/platforms", params={"team_id": "ops", "status": "gray"}
    ).json()
    assert gray["status"] == "gray" and gray["page"]["total"] == 2
    red = client.get("/api/v1/report/overview/platforms", params={"status": "red"}).json()
    assert red["rows"] == [] and red["page"]["total"] == 0

    services = client.get("/api/v1/report/overview/services").json()
    (svc,) = services["rows"]
    assert isinstance(services["focus_count"], int)
    assert svc["service_id"] == "irrd" and len(svc["instances"]) == 2
    found = client.get("/api/v1/report/overview/services", params={"q": "IRR"}).json()
    assert [r["service_id"] for r in found["rows"]] == ["irrd"]
    none = client.get("/api/v1/report/overview/services", params={"q": "zzz"}).json()
    assert none["rows"] == [] and len(none["summary"]) == 4
    # Customer-facing chips: counts for every filter but it; the filter narrows rows only.
    assert services["customer_facing_counts"] == {svc["customer_facing"]: 1}
    other = "yes" if svc["customer_facing"] != "yes" else "no"
    narrowed = client.get(
        "/api/v1/report/overview/services", params={"customer_facing": other}
    ).json()
    assert narrowed["rows"] == [] and narrowed["customer_facing"] == other
    assert narrowed["customer_facing_counts"] == services["customer_facing_counts"]

    software = client.get("/api/v1/report/overview/software", params={"page_size": 1}).json()
    assert software["page"]["total"] == 2 and len(software["rows"]) == 1
    assert software["rows"][0]["installation_count"] == 2

    counts = services["software_counts"]["irrd"]
    assert set(counts["instances"]) == {i["instance_id"] for i in svc["instances"]}
    assert set(counts["service"]) >= {
        "red_count",
        "gray_count",
        "confirmed_update_count",
    }
    assert client.get("/api/v1/report/service-matrix").status_code == 404

    inv = client.get("/api/v1/report/inventory-status").json()
    assert set(inv["services"]) == {"irrd"}
    assert {p["platform_id"] for p in platforms["rows"]} <= set(inv["platforms"])
    assert inv["services"]["irrd"]["support_ends_band"] == svc["support_ends_band"]

    work = client.get(
        "/api/v1/report/completed-work",
        params={"sort": "name", "work_type": "maintenance_unplanned"},
    ).json()
    assert [r["record_id"] for r in work["rows"]] == ["iad-vm", "irrd", "sea-vm"]
    assert work["rows"][1]["ticket_count"] == 0


def test_rebuild_returns_new_snapshot(client, seeded):
    first = client.get("/api/v1/report/status").json()["snapshot_id"]
    rebuilt = client.post("/api/v1/report/rebuild")
    assert rebuilt.status_code == 200 and rebuilt.json()["snapshot_id"] != first


def test_bad_params_are_422(client):
    assert client.get("/api/v1/report/overview/platforms", params={"page": 0}).status_code == 422
    assert (
        client.get("/api/v1/report/overview/software", params={"page_size": 500}).status_code == 422
    )
    assert client.get("/api/v1/report/completed-work", params={"sort": "x"}).status_code == 422
    assert (
        client.get(
            "/api/v1/report/overview/services", params={"customer_facing": "maybe"}
        ).status_code
        == 422
    )
    assert client.get("/api/v1/report/overview/services", params={"status": "x"}).status_code == 422
    assert client.get("/api/v1/report/completed-work", params={"work_type": "x"}).status_code == 422


def test_labels_grouped_by_enum(client):
    labels = client.get("/api/v1/labels").json()
    assert labels["ObservabilityCoverage"]["basic"] == "Basic (up/down)"
    assert labels["WorkFilter"]["maintenance_unplanned"] == "Maintenance + unplanned"


def test_record_detail_pages(client, seeded):
    p = client.get("/api/v1/report/platforms/sea-vm").json()
    assert p["platform"]["platform_id"] == "sea-vm"
    assert {h["service_id"] for h in p["hosted"]} == {"irrd"}
    s = client.get("/api/v1/report/services/irrd").json()
    assert s["service"]["service_id"] == "irrd" and len(s["work"]["instances"]) == 2
    sw = client.get("/api/v1/report/products/postgresql").json()
    assert sw["product"]["product_id"] == "postgresql"
    for path in ("platforms", "services", "products"):
        assert client.get(f"/api/v1/report/{path}/nope").status_code == 404


def test_home(client, seeded):
    h = client.get("/api/v1/report/home", params={"team_id": "ops"}).json()
    assert set(h) == {
        "meta",
        "summary",
        "risk_by_criticality",
        "glance",
        "unplanned",
        "by_team",
        "customer_facing",
        "internal_facing",
        "read_dates",
    }
    assert set(h["unplanned"]) == {"latest", "previous"}
    # The team filter: By team holds that team alone.
    assert [r["team_id"] for r in h["by_team"]] == ["ops"]
    assert h["by_team"][0]["record_count"] == h["summary"]["record_count"]
    assert [s["status"] for s in h["summary"]["statuses"]] == [
        "red",
        "amber",
        "update",
        "gray",
    ]
    assert [t["kind"] for t in h["glance"]] == ["past_end", *["quarter"] * 4, "later"]
    # Nothing assessed: every record sits in the Not assessed row.
    risk = h["risk_by_criticality"]
    assert risk[-1]["business_criticality"] == "not_assessed"
    assert risk[-1]["count"] == h["summary"]["record_count"]
    # The record-kind filter left Home (D-46): the parameter is ignored.
    assert client.get("/api/v1/report/home", params={"kind": "software"}).status_code == 200


def test_priorities_and_the_chart_on_completed_work(client, seeded):
    p = client.get("/api/v1/report/priorities", params={"team_id": "ops"}).json()
    assert set(p) == {
        "meta",
        "record_count",
        "gaps",
        "focus_expanded",
        "focus_page_sizes",
        "focus_kind",
        "focus_q",
        "focus_rule",
        "focus_exploited",
        "focus_exploited_count",
        "focus_count",
        "focus_row_count",
        "focus_page",
        "focus_groups",
        "roadmap",
        "accepted_risk",
        "upgrade_platform_count",
        "upgrade_service_count",
    }
    assert len(p["roadmap"]["quarters"]) == 4
    assert p["accepted_risk"]["rows"] == []  # D-96
    assert p["focus_kind"] == "all"
    # D-57: every row carries its members (empty for one record).
    assert all("members" in r for g in p["focus_groups"] for r in g["rows"])
    # D-60: every row carries the columns, no tags or facts text.
    for r in (r for g in p["focus_groups"] for r in g["rows"]):
        assert {
            "why",
            "likely_unsupported",
            "spof",
            "observability",
            "resilience",
        } <= set(r)
        assert not {"tags", "facts_text"} & set(r)
    assert p["focus_page"]["page_size"] == 5 and p["focus_expanded"] is False
    assert p["gaps"]["criticality"] == 3 and p["gaps"]["total"] >= 3
    k = client.get(
        "/api/v1/report/priorities",
        params={"focus_page": 2, "focus_all": "true", "focus_expanded": "true"},
    ).json()
    # D-58: an old URL's focus_all is ignored.
    assert "focus_all" not in k and k["focus_page"]["page_size"] == 10
    w = client.get(
        "/api/v1/report/priorities", params={"focus_expanded": "true", "focus_page_size": 25}
    ).json()
    assert w["focus_page"]["page_size"] == 25  # D-99
    svc = client.get("/api/v1/report/priorities", params={"focus_kind": "service"}).json()
    assert svc["focus_kind"] == "service"
    assert {r["item_type"] for g in svc["focus_groups"] for r in g["rows"]} <= {"service"}
    bad = client.get("/api/v1/report/priorities", params={"focus_kind": "software"})
    assert bad.status_code == 422
    # D-61: search and a rule chip narrow Where to focus, echoed; a bad rule is 422.
    assert (p["focus_q"], p["focus_rule"]) == ("", None)
    f = client.get(
        "/api/v1/report/priorities",
        params={
            "team_id": "ops",
            "focus_q": " RHEL ",
            "focus_rule": "critical_lifecycle",
        },
    ).json()
    assert (f["focus_q"], f["focus_rule"]) == ("RHEL", "critical_lifecycle")
    assert {g["rule"] for g in f["focus_groups"]} <= {"critical_lifecycle"}
    assert f["focus_count"] <= p["focus_count"] and f["roadmap"] == p["roadmap"]
    bad = client.get("/api/v1/report/priorities", params={"focus_rule": "jira_strain"})
    assert bad.status_code == 422
    # D-62: quarter chips and the sort narrow the Support roadmap only; a bad sort is 422.
    chips = p["roadmap"]["chips"]
    assert len(chips) == 5 and chips[-1]["key"] == "later"
    assert not any(c["picked"] for c in chips) and p["roadmap"]["sort"] == "default"
    first = chips[0]["key"]
    r = client.get(
        "/api/v1/report/priorities",
        params={
            "team_id": "ops",
            "roadmap_quarters": f"{first},nope",
            "roadmap_sort": "soonest",
        },
    ).json()
    assert [q["key"] for q in r["roadmap"]["quarters"]] == [first]
    assert r["roadmap"]["later_shown"] is False and r["roadmap"]["sort"] == "soonest"
    assert [c["key"] for c in r["roadmap"]["chips"] if c["picked"]] == [first]
    assert r["focus_groups"] == p["focus_groups"]
    bad = client.get("/api/v1/report/priorities", params={"roadmap_sort": "latest"})
    assert bad.status_code == 422
    w = client.get("/api/v1/report/completed-work", params={"team_id": "ops"}).json()
    assert len(w["by_month"]["months"]) == 12 and len(w["by_month"]["quarters"]) == 4
    crit = client.get(
        "/api/v1/report/overview/platforms",
        params={"criticality": "not_assessed", "status": "green"},
    )
    assert crit.status_code == 200 and crit.json()["criticality"] == "not_assessed"
    bad = client.get("/api/v1/report/overview/platforms", params={"criticality": "x"})
    assert bad.status_code == 422


def test_software_filter_on_platforms_and_services(client, seeded):
    url = "/api/v1/report/overview/services"
    got = client.get(url, params={"software": "postgresql", "version": "15.2"}).json()
    assert got["software"] == {
        "product_id": "postgresql",
        "product_display_name": "PostgreSQL",
        "version": "15.2",
    }
    assert [r["service_id"] for r in got["rows"]] == ["irrd"]
    other = client.get(url, params={"software": "postgresql", "version": "9.6"}).json()
    assert other["rows"] == []
    # The hosts run none of it: a service's software never counts for its platforms.
    plats = client.get("/api/v1/report/overview/platforms", params={"software": "postgresql"})
    assert plats.json()["rows"] == [] and plats.json()["software"]["version"] is None
    assert client.get(url).json()["software"] is None


def test_upgrades_due_filter_on_software(client, seeded):
    url = "/api/v1/report/overview/software"
    full = client.get(url, params={"team_id": "ops"}).json()
    due = client.get(url, params={"team_id": "ops", "upgrades": "true"}).json()
    assert due["upgrades"] is True and full["upgrades"] is False
    assert {r["product_id"] for r in due["rows"]} <= {r["product_id"] for r in full["rows"]}


def test_upgrades_due_filter_on_platforms_and_services(client, seeded):
    p = client.get("/api/v1/report/priorities", params={"team_id": "ops"}).json()
    for page, kind in (("platforms", "platform"), ("services", "service")):
        url = f"/api/v1/report/overview/{page}"
        due = client.get(url, params={"team_id": "ops", "upgrades": "true"}).json()
        assert due["upgrades"] is True and client.get(url).json()["upgrades"] is False
        assert due["page"]["total"] == p[f"upgrade_{kind}_count"]


def test_missing_data(client, seeded):
    d = client.get("/api/v1/report/missing-data").json()
    h = client.get("/api/v1/report/home").json()["summary"]
    # No evidence: every installation lacks a date; the shared set counts once.
    assert d["support_dates"]["installation_total"] == h["installation_count"] == 2
    assert d["support_dates"]["installation_count"] == 2
    assert [v["product_id"] for v in d["support_dates"]["versions"]] == [
        "nginx",
        "postgresql",
    ]
    assert {r["record_id"] for r in d["criticality"]["records"]} == {
        "sea-vm",
        "iad-vm",
        "irrd",
    }
    assert d["jira_component"]["total"] == 3
    assert [r["record_id"] for r in d["customer_facing"]["records"]] == ["irrd"]
    found = client.get("/api/v1/report/missing-data", params={"q": "sea"}).json()
    assert [r["record_id"] for r in found["criticality"]["records"]] == ["sea-vm"]
    assert found["criticality"]["total"] == 3
    assert client.get("/api/v1/report/missing-data", params={"q": "x" * 201}).status_code == 422


def test_updates_and_kind_filters_on_the_list_pages(client, seeded):
    """D-80: `updates` on all three list pages, `kind` on Software; the cards never move."""
    for page in ("platforms", "services", "software"):
        url = f"/api/v1/report/overview/{page}"
        full = client.get(url).json()
        card = next(c for c in full["summary"] if c["status"] == "update")
        assert card["same_line_count"] is not None and card["newer_line_count"] is not None
        for line, key in (("same_line", "same_line_count"), ("newer_line", "newer_line_count")):
            got = client.get(url, params={"updates": line}).json()
            assert got["updates"] == line and got["summary"] == full["summary"]
            assert got["page"]["total"] == card[key]
        assert client.get(url, params={"updates": "x"}).status_code == 422
    url = "/api/v1/report/overview/software"
    charts = client.get(url, params={"kind": "helm-chart"}).json()
    assert charts["kind"] == "helm-chart"
    assert all(r["package_type"] == "helm-chart" for r in charts["rows"])
    assert client.get(url, params={"kind": "x"}).status_code == 422


def test_assessments_page(client, seeded):
    v = client.get("/api/v1/report/assessments").json()
    assert v["record_count"] == 3 and v["page"]["total"] == 3
    assert [r["rating"] for r in v["coverage"]] == [
        "observability",
        "documentation",
        "proficiency",
        "spof",
    ]
    spof = {c["level"]: c["count"] for c in v["coverage"][3]["cells"]}
    assert spof == {"no": 0, "yes": 0, "not_assessed": 3}
    assert {r["record_type"] for r in v["rows"]} == {"platform", "service"}
    assert all(r["assessed_at"] is None for r in v["rows"])
    picked = client.get(
        "/api/v1/report/assessments",
        params={"rating": "spof", "level": "not_assessed", "kind": "service", "sort": "assessed"},
    ).json()
    assert [r["record_id"] for r in picked["rows"]] == ["irrd"]
    assert (picked["rating"], picked["level"], picked["kind"]) == (
        "spof",
        "not_assessed",
        "service",
    )


def test_assessments_bad_values_are_422(client):
    for params in (
        {"rating": "spof"},
        {"level": "none"},
        {"rating": "spof", "level": "none"},
        {"rating": "x", "level": "none"},
        {"kind": "image"},
        {"sort": "x"},
        {"criticality": "x"},
        {"page": 0},
    ):
        assert client.get("/api/v1/report/assessments", params=params).status_code == 422, params
