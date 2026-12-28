"""Support roadmap and Roadmap at a glance (D-53): domain/support_roadmap.py."""

from datetime import date

from report_fixtures import PRODUCTS, inst, lifecycle, platform, product, service, snap
from test_report_views import EV

from tps.domain import priorities, support_roadmap
from tps.domain.evaluate import EvidenceIndex

DOCKER = product("docker", "Docker", orchestration=True)
EVD = EvidenceIndex(
    lifecycle={**EV.lifecycle, "docker": [lifecycle("docker", "26.1", date(2027, 1, 20))]}
)


def _snap(team_id: str = "ops"):
    """a: RHEL 7.9 (past end) + Docker; b: RHEL 8.10 (ends 2026-09-30); c: Docker only;
    d: neither (Other platforms). IRRD runs on a (past end) with its own software only."""
    return snap(
        [
            platform(
                "a",
                [inst("os", "rhel", "7.9", is_os_layer=True), inst("dk", "docker", "26.1.4")],
            ),
            platform("b", [inst("os", "rhel", "8.10", is_os_layer=True)], team_id="net"),
            platform("c", [inst("dk", "docker", "26.1.2")]),
            platform("d", [inst("db", "postgresql", "10.4")]),
        ],
        [
            service(
                "irrd",
                {"p": [inst("db", "postgresql", "15.2"), inst("web", "nginx", "1.20.1")]},
                [("irrd-1", "a", "p"), ("irrd-2", "c", "p")],
                team_id=team_id,
            )
        ],
        evidence=EVD,
        products=[*PRODUCTS, DOCKER],
    )


def _cells(versions):
    return [(v.product_display_name, v.version, v.record_count) for v in versions]


def test_quarters_follow_the_assessment_quarter_and_cut_at_the_fifth():
    qs, later, label = support_roadmap.quarters(date(2026, 12, 28))
    assert [q.label for q in qs] == ["Q1 2027", "Q2 2027", "Q3 2027", "Q4 2027"]
    assert (qs[0].first_day, qs[-1].last_day) == (date(2027, 1, 1), date(2027, 12, 31))
    assert (later, label) == (date(2028, 1, 1), "2028+")
    qs, later, label = support_roadmap.quarters(date(2026, 6, 1))
    assert [q.label for q in qs] == ["Q3 2026", "Q4 2026", "Q1 2027", "Q2 2027"]
    assert (later, label) == (date(2027, 7, 1), "Q3 2027+")


def test_ends_later_in_the_current_quarter_fall_in_the_first_column():
    qs, *_ = support_roadmap.quarters(date(2026, 12, 28))
    assert support_roadmap.place(date(2026, 12, 30), qs) == 0
    assert support_roadmap.place(date(2027, 3, 31), qs) == 0
    assert support_roadmap.place(date(2027, 4, 1), qs) == 1
    assert support_roadmap.place(date(2027, 12, 31), qs) == 3
    assert support_roadmap.place(date(2028, 1, 1), qs) is None


def test_platforms_group_by_os_layer_then_orchestration_then_other():
    r = support_roadmap.support_roadmap(_snap(), team_id=None)
    assert [(row.kind, row.label, [x.record_id for x in row.records]) for row in r.platforms] == [
        ("os", "RHEL", ["a", "b"]),
        ("orchestration", "Docker", ["a", "c"]),
        ("other", "Other platforms", ["d"]),
    ]
    rhel, docker, other = r.platforms
    # A row describes all of its platforms' own software, a platform in two rows in both.
    assert (rhel.past_end_count, rhel.oldest_months_past_end) == (1, 23)
    assert _cells(rhel.past_end) == [("RHEL", "7.9", 1)]
    assert _cells(rhel.quarters[0]) == [("RHEL", "8.10", 1)]  # 2026-09-30: Q3 2026
    assert _cells(docker.past_end) == [("RHEL", "7.9", 1)]
    # Docker 26.1 on a and c, two patch versions: one version, two platforms (Q1 2027).
    assert _cells(docker.quarters[2]) == [("Docker", "26.1", 2)]
    assert docker.quarters[2][0].support_end_date == date(2027, 1, 20)
    assert (other.past_end_count, other.oldest_months_past_end) == (1, 42)
    assert r.platform_count == 4 and r.service_count == 1


def test_a_service_row_counts_only_its_own_software():
    [irrd] = support_roadmap.support_roadmap(_snap(), team_id=None).services
    assert (irrd.kind, irrd.key, irrd.label) == ("service", "irrd", "IRRD")
    assert irrd.business_criticality == "not_assessed"
    # Host a runs RHEL 7.9 (past end); never inherited.
    assert (irrd.past_end_count, irrd.oldest_months_past_end, irrd.no_date_count) == (0, None, 1)
    assert all(c == [] for c in irrd.quarters)
    # PostgreSQL 15 ends 2027-11-11: after Q2 2027. Two instances, one shared set.
    assert _cells(irrd.later) == [("PostgreSQL", "15.2", 2)]


def test_glance_counts_each_record_once_and_matches_the_roadmap():
    s = _snap()
    tiles = support_roadmap.glance(s, team_id=None)
    assert [(t.kind, t.label) for t in tiles] == [
        ("past_end", "Past end"),
        ("quarter", "Q3 2026"),
        ("quarter", "Q4 2026"),
        ("quarter", "Q1 2027"),
        ("quarter", "Q2 2027"),
        ("later", "Q3 2027+"),
    ]
    past, q3, q4, q1, q2, later = tiles
    # a sits in RHEL and Docker: counted once.
    assert (past.record_count, past.platform_count, past.service_count) == (2, 2, 0)
    assert _cells(past.versions) == [("PostgreSQL", "10.4", 1), ("RHEL", "7.9", 1)]
    assert (q3.record_count, q4.record_count, q1.record_count, q2.record_count) == (1, 0, 2, 0)
    assert (later.record_count, later.service_count) == (1, 1)
    # Each tile's versions are the roadmap's versions in the same column.
    r = support_roadmap.support_roadmap(s, team_id=None)
    rows = [*r.services, *r.platforms]

    def names(vs):
        return {(v.product_id, v.version) for v in vs}

    assert names(past.versions) == names(v for row in rows for v in row.past_end)
    for n, tile in enumerate((q3, q4, q1, q2)):
        assert names(tile.versions) == names(v for row in rows for v in row.quarters[n])
    assert names(later.versions) == names(v for row in rows for v in row.later)


def test_team_filter_narrows_rows_and_tiles():
    s = _snap(team_id="net")
    r = support_roadmap.support_roadmap(s, team_id="net")
    assert [row.label for row in r.platforms] == ["RHEL"]
    assert [x.record_id for x in r.platforms[0].records] == ["b"]
    assert [row.key for row in r.services] == ["irrd"]
    tiles = support_roadmap.glance(s, team_id="net")
    assert [t.record_count for t in tiles] == [0, 1, 0, 0, 0, 1]


def test_priorities_carries_the_roadmap():
    v = priorities.priorities_view(_snap(), team_id=None)
    assert [row.label for row in v.roadmap.platforms] == ["RHEL", "Docker", "Other platforms"]


def test_software_filter_on_the_list_pages():
    from tps.domain import report

    s = _snap()
    docker = report.software_filter(s, "docker", None)
    assert docker is not None and docker.product_display_name == "Docker"
    v = report.platforms_view(s, team_id=None, page=1, page_size=50, software=docker)
    assert [p.platform_id for p in v.rows] == ["a", "c"] and v.software == docker
    line = report.software_filter(s, "rhel", "8.10")
    v = report.platforms_view(s, team_id=None, page=1, page_size=50, software=line)
    assert [p.platform_id for p in v.rows] == ["b"]
    # A service's own software only: its hosts run Docker, the service does not.
    v = report.services_view(s, team_id=None, page=1, page_size=50, software=docker)
    assert v.rows == []
    pg = report.software_filter(s, "postgresql", "15.2")
    v = report.services_view(s, team_id=None, page=1, page_size=50, software=pg)
    assert [x.service_id for x in v.rows] == ["irrd"]
    assert report.software_filter(s, None, "1.0") is None


def test_versions_carry_their_band():
    rhel, docker, _ = support_roadmap.support_roadmap(_snap(), team_id=None).platforms
    assert rhel.past_end[0].support_ends_band == "red"
    assert rhel.quarters[0][0].support_ends_band == "amber"  # 2026-09-30, within 6 months
    assert docker.quarters[2][0].support_ends_band == "green"


def test_an_orchestration_product_as_the_os_layer_has_one_row():
    """An integrated platform records OpenShift as its OS layer: one OpenShift row."""
    s = snap(
        [
            platform("okd-a", [inst("os", "docker", "26.1.4", is_os_layer=True)]),
            platform(
                "vm", [inst("os", "rhel", "9.4", is_os_layer=True), inst("dk", "docker", "26.1.4")]
            ),
        ],
        evidence=EVD,
        products=[*PRODUCTS, DOCKER],
    )
    rows = support_roadmap.support_roadmap(s, team_id=None).platforms
    assert [(r.kind, r.label, [x.record_id for x in r.records]) for r in rows] == [
        ("os", "RHEL", ["vm"]),
        ("orchestration", "Docker", ["vm", "okd-a"]),  # the report's risk order
    ]
