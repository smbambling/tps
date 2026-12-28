"""Upgrades due (D-53): domain/upgrades.py and the Software page's filter for it."""

from datetime import date

from report_fixtures import PRODUCTS, inst, platform, product, release, service, snap
from test_release_line import IRRD
from test_report_views import EV

from tps.domain import priorities, report, upgrades
from tps.domain.evaluate import EvidenceIndex

CRIT = {"business_criticality": "critical"}
HIGH = {"business_criticality": "high"}
LOW = {"business_criticality": "low"}

EVD = EvidenceIndex(
    lifecycle=EV.lifecycle,
    releases={
        "postgresql": [
            release("postgresql", "15.20", source_url="https://gh/pg/15.20"),
            release("postgresql", "16.4"),
        ],
        "irrd": IRRD,
    },
)


def _snap():
    """On 2026-06-01. RHEL 7 ended 2024-06-30, RHEL 8 ends 2026-09-30, PostgreSQL 10
    ended 2022-11-10, nginx 1.20 is EOL with no date, PostgreSQL 15.2 has 15.20, IRRd's
    4.2 line is Likely unsupported; RHEL 9.4 needs nothing."""
    return snap(
        [
            platform("old", [inst("os", "rhel", "7.9", is_os_layer=True)], assessment=CRIT),
            platform("old2", [inst("os", "rhel", "7.6", is_os_layer=True)], assessment=LOW),
            platform(
                "old3",
                [inst("os", "rhel", "v7.9", is_os_layer=True)],
                team_id="net",
                assessment=LOW,
            ),
            platform("pg10", [inst("db", "postgresql", "10.4")]),
            platform("soon", [inst("os", "rhel", "8.10", is_os_layer=True)]),
            platform("web", [inst("w", "nginx", "1.20.1")]),
            platform("ok", [inst("os", "rhel", "9.4", is_os_layer=True)]),
        ],
        [
            service(
                "billing",
                {"p": [inst("db", "postgresql", "15.2")]},
                [("billing-1", "old", "p"), ("billing-2", "soon", "p")],
                assessment=HIGH,
            ),
            service("irrd", {"q": [inst("irrd", "irrd", "4.2.7")]}, [("irrd-1", "ok", "q")]),
        ],
        evidence=EVD,
        products=[*PRODUCTS, product("irrd", "IRRd", release_source="anitya:22896")],
    )


def _rows(rows):
    return [(r.band, r.product_display_name, r.version) for r in rows]


def test_bands_and_order():
    rows = upgrades.upgrade_rows(_snap(), team_id=None)
    assert _rows(rows) == [
        # Past end: the earliest end first, then the most critical record, undated last.
        ("past_end", "PostgreSQL", "10.4"),
        ("past_end", "RHEL", "7.9"),  # a Critical record
        ("past_end", "RHEL", "7.6"),  # Low only: same end, after 7.9
        ("past_end", "nginx", "1.20.1"),  # EOL phase, no date
        ("ends_soon", "RHEL", "8.10"),
        ("likely_unsupported", "IRRd", "4.2.7"),
        ("update", "PostgreSQL", "15.2"),
    ]
    pg10, rhel79, _, nginx, soon, irrd, pg15 = rows
    assert (pg10.support_end_date, pg10.months) == (date(2022, 11, 10), 42)
    assert (nginx.lifecycle_status, nginx.support_end_date, nginx.months) == ("eol", None, None)
    assert (soon.support_ends_band, soon.months) == ("amber", 3)
    assert irrd.release_line_chip == "4.2 line: no release in 14 months"
    assert (pg15.update_to, pg15.update_to_url) == ("15.20", "https://gh/pg/15.20")
    assert pg15.business_criticality == "high"
    # "v7.9" and "7.9" are one version, on two records of two teams.
    assert [r.record_id for r in rhel79.records] == ["old", "old3"]
    assert rhel79.business_criticality == "critical"


def test_a_shared_software_set_counts_once_and_hosts_never_count():
    rows = upgrades.upgrade_rows(_snap(), team_id=None)
    pg15 = next(r for r in rows if r.version == "15.2")
    # billing-1 and billing-2 share the set: one installation, one record.
    assert (pg15.installation_count, [r.record_id for r in pg15.records]) == (1, ["billing"])
    # billing's hosts run RHEL 7.9 and 8.10: those rows name platforms only.
    rhel = [r for row in rows if row.product_id == "rhel" for r in row.records]
    assert all(r.kind == "platform" for r in rhel)


def test_team_filter():
    rows = upgrades.upgrade_rows(_snap(), team_id="net")
    assert _rows(rows) == [("past_end", "RHEL", "v7.9")]
    assert rows[0].business_criticality == "low"


def test_priorities_shows_the_first_five_by_band_with_the_total():
    u = priorities.priorities_view(_snap(), team_id=None).upgrades
    assert u.count == 7
    assert [(g.band, g.count, len(g.rows)) for g in u.groups] == [
        ("past_end", 4, 4),
        ("ends_soon", 1, 1),
    ]


def test_software_page_filter_lists_the_same_installations():
    s = _snap()
    v = report.software_view(s, team_id=None, page=1, page_size=50, due=upgrades.is_due)
    assert v.upgrades
    by = {r.product_id: r for r in v.rows}
    assert set(by) == {"rhel", "postgresql", "nginx", "irrd"}
    # RHEL 9.4 on ok needs nothing: left out of the row; the row's worst is a due version.
    assert sorted(u.owner_id for u in by["rhel"].installations) == ["old", "old2", "old3", "soon"]
    assert by["rhel"].installation_count == 4 and by["rhel"].most_at_risk.recorded_version != "9.4"

    # Every listed installation is in an Upgrades due row, and every row's product is listed.
    def v_(x: str | None) -> str:
        return (x or "").removeprefix("v")

    due = {(r.product_id, v_(r.version)) for r in upgrades.upgrade_rows(s, team_id=None)}
    shown = {
        (r.product_id, v_(u.installation.recorded_version)) for r in v.rows for u in r.installations
    }
    assert shown == due
    # The summary cards still count every product; without the filter nothing is narrowed.
    full = report.software_view(s, team_id=None, page=1, page_size=50)
    assert not full.upgrades and v.summary == full.summary
    assert next(r for r in full.rows if r.product_id == "rhel").installation_count == 5
