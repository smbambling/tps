from datetime import date

import pytest
from report_fixtures import (
    TODAY,
    inst,
    lifecycle,
    platform,
    product,
    release,
    service,
    snap,
    ticket,
)

from tps.domain.evaluate import EvidenceIndex, match_lifecycle
from tps.schemas.common import WorkFilter


def test_no_evidence_is_gray_and_unknown_with_recorded_phase_fallback():
    s = snap(
        [
            platform(
                "a-vm",
                [inst("os", "rhel", "9.4", recorded_lifecycle_phase="maintenance")],
            )
        ]
    )
    i = s.platforms[0].installations[0]
    assert (i.lifecycle_status, i.support_ends_band, i.currency_band) == (
        "maintenance",
        "gray",
        "gray",
    )
    assert i.support_end_date is None and i.support_end_rule is None
    assert s.platforms[0].unknown_evidence_count == 1


@pytest.mark.parametrize(
    ("end", "band", "status"),
    [
        (date(2026, 5, 31), "red", "eol"),
        (date(2026, 12, 1), "amber", "supported"),
        (date(2029, 5, 31), "green", "supported"),
    ],
)
def test_lifecycle_evidence_sets_bands(end, band, status):
    ev = EvidenceIndex(
        lifecycle={"rhel": [lifecycle("rhel", "9", end, is_supported=True)]}
    )
    s = snap([platform("a-vm", [inst("os", "rhel", "9.4")])], evidence=ev)
    i = s.platforms[0].installations[0]
    assert (i.support_ends_band, i.lifecycle_status, i.support_end_rule) == (
        band,
        status,
        "vendor",
    )
    assert i.lifecycle_provider == "endoflife.date"


def test_longest_version_line_wins_and_prefix_is_dotted():
    evs = [lifecycle("pg", "1"), lifecycle("pg", "15"), lifecycle("pg", "15.2")]
    assert match_lifecycle(evs, "15.2.1").version_line == "15.2"
    assert match_lifecycle(evs, "v15.20").version_line == "15"
    assert match_lifecycle([lifecycle("pg", "1")], "15.2") is None
    assert match_lifecycle(evs, None) is None


def test_update_to_only_when_confirmed():
    ev = EvidenceIndex(
        lifecycle={"postgresql": [lifecycle("postgresql", "15")]},  # same line = 15.x
        releases={
            "postgresql": [
                release("postgresql", "15.20", source_url="https://gh/pg/15.20"),
                release("postgresql", "16.4"),
            ],
            "nginx": [release("nginx", "1.27.0"), release("nginx", "1.28.0-rc1")],
        },
    )
    s = snap(
        [
            platform(
                "a-vm", [inst("db", "postgresql", "15.2"), inst("w", "nginx", "1.27.0")]
            )
        ],
        evidence=ev,
    )
    by_id = {i.installation_id: i for i in s.platforms[0].installations}
    assert (by_id["db"].currency_band, by_id["db"].update_to) == ("amber", "15.20")
    assert (by_id["w"].currency_band, by_id["w"].update_to) == ("green", None)
    # D-49: the target's link from the stored evidence; none without an update.
    assert (by_id["db"].update_to_url, by_id["w"].update_to_url) == (
        "https://gh/pg/15.20",
        None,
    )
    assert by_id["db"].release_provider == "GitHub releases"
    assert s.platforms[0].has_confirmed_update


def test_k3s_uses_earlier_n_minus_2_date_and_incomplete_version_is_gray_currency():
    ev = EvidenceIndex(
        lifecycle={"k3s": [lifecycle("k3s", "1.28", date(2026, 10, 1))]},
        minor_release_dates={"k3s": {(1, 31): date(2026, 3, 1)}},
        releases={"k3s": [release("k3s", "v1.28.15+k3s1")]},
    )
    s = snap([platform("c", [inst("k", "k3s", "v1.28.5")])], evidence=ev)
    i = s.platforms[0].installations[0]
    assert (i.support_end_date, i.support_end_rule, i.support_ends_band) == (
        date(2026, 3, 1),
        "n-minus-2",
        "red",
    )
    assert not i.version_complete and i.currency_band == "gray"


def test_stale_chart_context_drops_dates():
    ev = EvidenceIndex(
        lifecycle={"nginx": [lifecycle("nginx", "1.24", date(2025, 1, 1))]}
    )
    s = snap(
        [
            platform(
                "a",
                [inst("w", "nginx", "1.24", evidence_validity="stale-chart-context")],
            )
        ],
        evidence=ev,
    )
    i = s.platforms[0].installations[0]
    assert (i.lifecycle_status, i.support_ends_band, i.support_end_date) == (
        "unknown",
        "gray",
        None,
    )


def test_platform_ranking_and_os_layer_and_not_inherited_from_services():
    ev = EvidenceIndex(
        lifecycle={
            "rhel": [
                lifecycle("rhel", "7", date(2024, 6, 30)),
                lifecycle("rhel", "9", date(2032, 5, 31)),
            ],
            "postgresql": [lifecycle("postgresql", "10", date(2022, 11, 10))],
        }
    )
    s = snap(
        [
            platform("ok-vm", [inst("os", "rhel", "9.4", is_os_layer=True)]),
            platform("old-vm", [inst("os", "rhel", "7.9", is_os_layer=True)]),
        ],
        [
            service(
                "irrd",
                {"p": [inst("db", "postgresql", "10.4")]},
                [("irrd-sea", "ok-vm", "p")],
            )
        ],
        evidence=ev,
    )
    assert [p.platform_id for p in s.platforms] == ["old-vm", "ok-vm"]
    ok = next(p for p in s.platforms if p.platform_id == "ok-vm")
    assert ok.support_ends_band == "green"  # the EOL PostgreSQL on it doesn't count
    assert s.services[0].support_ends_band == "red"
    assert s.platforms[0].expandable


def test_instances_evaluate_shared_profile_deps_and_charts():
    chart = {
        "chart_installation_id": "ing",
        "product_id": "ingress-nginx",
        "chart_version": "4.10.0",
        "release_name": "ing",
        "namespace": "ing",
    }
    app = inst(
        "app",
        "nginx",
        "1.24",
        runtime_dependencies=[
            {"dependency_id": "jre", "product_id": "openjdk", "recorded_version": "17"}
        ],
    )
    s = snap(
        [platform("sea"), platform("iad", model="integrated")],
        [
            service(
                "irrd",
                {"shared": [app]},
                [("sea-i", "sea", "shared", [chart]), ("iad-i", "iad", "shared")],
            )
        ],
    )
    sea, iad = s.services[0].instances
    assert [
        (i.installation_id, i.kind, i.parent_installation_id) for i in sea.installations
    ] == [
        ("app", "software", None),
        ("jre", "runtime_dependency", "app"),
        ("ing", "chart", None),
    ]
    # The chart belongs to the shared set, so IAD runs it too (D-42).
    assert [i.installation_id for i in iad.installations] == ["app", "jre", "ing"]
    assert sea.profile_shared_with == ["iad-i"] and sea.hosting_platform_name == "SEA"
    assert not next(p for p in s.platforms if p.platform_id == "iad").expandable


def test_unassigned_team_name_and_teams_list():
    s = snap([platform("a", team_id="unassigned")])
    assert s.platforms[0].team_name == "Unassigned"
    assert s.teams[-1].team_id == "unassigned"


def test_work_summaries_per_filter_attribute_instance_and_platform():
    s = snap(
        [platform("sea", jira="sea-vm"), platform("iad", jira="iad-vm")],
        [
            service(
                "irrd",
                {"p": []},
                [("irrd-sea", "sea", "p"), ("irrd-iad", "iad", "p")],
                jira="irrd",
            )
        ],
        tickets=[
            ticket("OPS-1", ["irrd", "sea-vm"], "maintenance", "ann"),
            ticket("OPS-2", ["irrd"], "unplanned", "bob", ["ann"]),
            ticket("OPS-3", ["irrd"], "feature", "cy"),
            ticket("ops-1", ["irrd", "sea-vm"], "maintenance", "ann"),  # duplicate key
        ],
    )

    def by(wf):
        return {(x.boundary_type, x.boundary_id): x for x in s.work_summaries[wf]}

    all_ = by(WorkFilter.ALL)
    assert all_[("service", "irrd")].ticket_count == 3
    assert all_[("service", "irrd")].shared_ticket_count == 2
    assert all_[("instance", "irrd-sea")].ticket_count == 1
    assert ("instance", "irrd-iad") not in all_
    assert all_[("platform", "sea")].ticket_count == 1
    mu = by(WorkFilter.MAINTENANCE_UNPLANNED)
    assert mu[("service", "irrd")].ticket_count == 2
    assert mu[("service", "irrd")].participants == ["ann", "bob"]
    assert by(WorkFilter.FEATURE)[("service", "irrd")].participants == ["cy"]


def test_snapshot_round_trips_through_json():
    s = snap([platform("a", [inst("os", "rhel", "9", is_os_layer=True)])])
    from tps.schemas.snapshot import ReportSnapshot

    assert ReportSnapshot.model_validate(s.model_dump(mode="json")) == s
    assert s.assessment_date == TODAY


def test_rhel_maintenance_is_green_and_extended_needs_opt_in():
    ev = EvidenceIndex(
        lifecycle={
            "rhel": [
                lifecycle(
                    "rhel",
                    "8",
                    date(2029, 5, 31),
                    maintenance_from=date(2024, 5, 31),
                    extended_end_date=date(2032, 5, 31),
                ),
                lifecycle(
                    "rhel", "7", date(2024, 6, 30), extended_end_date=date(2028, 6, 30)
                ),
            ]
        }
    )
    plats = [platform("a", [inst("r8", "rhel", "8.10"), inst("r7", "rhel", "7.9")])]

    def by_id(products):
        s = snap(plats, evidence=ev, products=products)
        return {i.installation_id: i for i in s.platforms[0].installations}

    base = by_id(None)
    assert (base["r8"].lifecycle_status, base["r8"].support_ends_band) == (
        "maintenance",
        "green",
    )
    assert (base["r7"].lifecycle_status, base["r7"].support_ends_band) == ("eol", "red")
    bought = by_id([product("rhel", "RHEL", extended_support_purchased=True)])
    assert (bought["r7"].lifecycle_status, bought["r7"].support_end_date) == (
        "extended",
        date(2028, 6, 30),
    )
    assert bought["r8"].support_end_date == date(2032, 5, 31)


def test_manual_entry_overrides_provider_and_fallback_is_labelled():
    ev = EvidenceIndex(
        lifecycle={
            "k3s": [
                lifecycle(
                    "k3s", "1.30", date(2027, 1, 1), provider_name="Rancher Government"
                ),
                lifecycle(
                    "k3s",
                    "1.29",
                    date(2026, 3, 1),
                    is_fallback=True,
                    provider_name="Kubernetes upstream (fallback)",
                ),
            ]
        }
    )
    manual = product(
        "k3s",
        "K3s",
        manual_lifecycle=[{"version_line": "1.30", "support_end_date": "2026-07-01"}],
    )
    s = snap(
        [
            platform(
                "c",
                [inst("a", "k3s", "v1.30.2+k3s1"), inst("b", "k3s", "v1.29.9+k3s1")],
            )
        ],
        evidence=ev,
        products=[manual],
    )
    by_id = {i.installation_id: i for i in s.platforms[0].installations}
    assert (by_id["a"].lifecycle_provider, by_id["a"].support_end_date) == (
        "Manual",
        date(2026, 7, 1),
    )
    assert by_id["b"].lifecycle_provider == "Kubernetes upstream (fallback)"


def test_n_minus_2_date_is_derived_from_dated_releases():
    ev = EvidenceIndex(
        lifecycle={"k3s": [lifecycle("k3s", "1.28", date(2026, 10, 1))]},
        releases={"k3s": [release("k3s", "v1.31.0+k3s1", date(2026, 3, 1))]},
    )
    i = snap(
        [platform("c", [inst("k", "k3s", "v1.28.5+k3s1")])], evidence=ev
    ).platforms[0]
    assert (
        i.installations[0].support_end_date,
        i.installations[0].support_end_rule,
    ) == (
        date(2026, 3, 1),
        "n-minus-2",
    )


def test_rollup_date_comes_from_the_band_setter_and_gray_has_no_date():
    from report_fixtures import release

    ev = EvidenceIndex(
        lifecycle={
            "rhel": [lifecycle("rhel", "9", date(2026, 10, 1))],  # Ends soon
            "postgresql": [
                lifecycle("postgresql", "15", date(2026, 9, 1))
            ],  # earlier, Ends soon
            "nginx": [
                lifecycle("nginx", "1.24", date(2026, 3, 1))
            ],  # EOL sets the band
        },
        releases={"postgresql": [release("postgresql", "15.20")]},
    )
    s = snap(
        [
            platform(
                "a", [inst("os", "rhel", "9.4"), inst("pg", "postgresql", "15.2")]
            ),
            platform("b", [inst("os2", "rhel", "9.4"), inst("ng", "nginx", "1.24.0")]),
            platform("c", [inst("k", "k3s", "v1.30.4+k3s1")]),
        ],
        evidence=ev,
    )
    by = {p.platform_id: p for p in s.platforms}
    assert (by["a"].support_ends_band, by["a"].earliest_support_end_date) == (
        "amber",
        date(2026, 9, 1),
    )
    assert (by["b"].support_ends_band, by["b"].earliest_support_end_date) == (
        "red",
        date(2026, 3, 1),
    )
    assert (by["c"].support_ends_band, by["c"].earliest_support_end_date) == (
        "gray",
        None,
    )
    assert by["a"].update_count == 1
    u = by["a"].updates[0]
    assert (u.product_display_name, u.recorded_version, u.update_to) == (
        "PostgreSQL",
        "15.2",
        "15.20",
    )
    assert by["b"].update_count == 0 and by["b"].updates == []
