"""D-91 §4 (M80): Where to focus's CVE counts on each record's own software, the Exploited
in range narrowing with a rule chip, and the data gaps line's not-checked count."""

from dataclasses import replace
from datetime import UTC, datetime

from report_fixtures import inst, platform, service, snap
from test_report_views import EV
from test_vulnerability_ranges import _rec, rng

from tps.domain import priorities, report
from tps.domain import vulnerabilities as v
from tps.schemas.common import FocusRule

CRIT = {"business_criticality": "critical"}
READ_AT = datetime(2027, 1, 1, 9, tzinfo=UTC)
PY = "cpe:2.3:a:python:python:*:*:*:*:*:*:*:*"
RHEL = "cpe:2.3:o:redhat:enterprise_linux:*:*:*:*:*:*:*:*"


def _snap():
    """Three critical RHEL 7.9 platforms that fold (D-57), a moderate PostgreSQL 10.4 one
    (Other upgrade work), team net's 7.9, and IRRd on web-a running python and PostgreSQL 10."""
    rhel79 = [inst("os", "rhel", "7.9", is_os_layer=True)]
    return snap(
        [
            platform("web-a", rhel79, assessment=CRIT),
            platform("web-b", rhel79, assessment=CRIT),
            platform("web-c", rhel79, assessment=CRIT),
            platform(
                "db",
                [inst("db", "postgresql", "10.4")],
                assessment={"business_criticality": "moderate"},
            ),
            platform("net-a", rhel79, team_id="net", assessment=CRIT),
        ],
        [
            service(
                "irrd",
                {"p": [inst("py", "python", "3.12.16"), inst("pg", "postgresql", "10.4")]},
                [("irrd-a", "web-a", "p")],
                assessment=CRIT,
            )
        ],
        evidence=EV,
    )


def _stored(s, *, rhel_kev=True, cpes=None):
    scope = v.in_scope(report.software_rows(s, team_id=None))
    return v.Stored(
        scope,
        cpes
        if cpes is not None
        else {"python": "python:python", "rhel": "redhat:enterprise_linux", "postgresql": None},
        {
            "python": [_rec("CVE-2026-7210", [rng(PY, end_excluding="3.13.14")])],
            "rhel": [
                _rec("CVE-2026-5000", [rng(RHEL, end_excluding="8.0")], kev=rhel_kev),
                _rec("CVE-2026-5001", [rng(RHEL, end_excluding="8.0")]),
            ],
        },
        {
            "python": v.ProductRead("python:python", READ_AT, 0),
            "rhel": v.ProductRead("redhat:enterprise_linux", READ_AT, 0),
        },
    )


def _rows(view):
    return {r.item_id: r for g in view.focus_groups for r in g.rows}


def test_each_row_counts_its_own_software_only():
    s = _snap()
    view = priorities.priorities_view(s, team_id=None, focus_expanded=True, vulns=_stored(s))
    rows = _rows(view)
    irrd = rows["irrd"].cves
    # The service's python only: never its host's RHEL CVEs. PostgreSQL has no CPE.
    assert irrd and (irrd.where, irrd.in_range, irrd.exploited) == ("service:irrd", 1, 0)
    assert irrd.not_checked_names == ["PostgreSQL"]
    web = rows["net-a"]
    # The fold shows its first platform's counts: RHEL 7.9 on its own layers, never IRRd's python.
    assert [m.item_id for m in web.members] == ["net-a", "web-a", "web-b", "web-c"]
    assert web.cves and (web.cves.where, web.cves.in_range, web.cves.exploited) == (
        "platform:net-a",
        2,
        1,
    )
    assert rows["db"].cves and rows["db"].cves.status == "not_checked"
    # The counts never change a row's order, group or rule.
    plain = priorities.priorities_view(s, team_id=None, focus_expanded=True)
    assert [(g.rule, [r.item_id for r in g.rows]) for g in plain.focus_groups] == [
        (g.rule, [r.item_id for r in g.rows]) for g in view.focus_groups
    ]
    assert all(r.cves is None for g in plain.focus_groups for r in g.rows)


def test_platforms_fold_only_when_their_cves_read_the_same():
    s = _snap()
    stored = _stored(s)
    nginx = v.ScopedProduct(
        "nginx",
        "nginx",
        False,
        (),
        ("WEB-C",),
        (v.Installed("ng", "platform", "WEB-C", None, "1.27", platform_id="web-c"),),
    )
    stored = replace(stored, scope=[*stored.scope, nginx])
    view = priorities.priorities_view(s, team_id="ops", focus_expanded=True, vulns=stored)
    rows = _rows(view)
    # web-c runs nginx with no CPE: its CVEs column differs, so it leaves the fold.
    assert [m.item_id for m in rows["web-a"].members] == ["web-a", "web-b"]
    assert rows["web-c"].cves and rows["web-c"].cves.not_checked == 1


def test_exploited_in_range_narrows_and_combines_with_a_rule():
    s = _snap()
    stored = _stored(s)
    every = priorities.priorities_view(s, team_id=None, vulns=stored)
    # web-a, web-b, web-c and net-a run RHEL 7.9 with a KEV CVE in range; IRRd's python has none.
    assert (every.focus_exploited, every.focus_exploited_count) == (False, 4)
    only = priorities.priorities_view(
        s, team_id=None, focus_expanded=True, focus_exploited=True, vulns=stored
    )
    assert only.focus_exploited and only.focus_count == 4
    assert sorted(m.item_id for r in _rows(only).values() for m in r.members or [r]) == [
        "net-a",
        "web-a",
        "web-b",
        "web-c",
    ]
    upgrade = priorities.priorities_view(
        s, team_id=None, focus_rule=FocusRule.UPGRADE_WORK, focus_exploited=True, vulns=stored
    )
    # db (Other upgrade work) has no exploited CVE: the rule and the chip leave nothing.
    assert upgrade.focus_groups == [] and upgrade.focus_exploited_count == 0
    # The chip's count follows the team, Kind, search and rule on view.
    net = priorities.priorities_view(s, team_id="net", vulns=stored)
    assert net.focus_exploited_count == 1
    services = priorities.priorities_view(s, team_id=None, focus_kind="service", vulns=stored)
    assert services.focus_exploited_count == 0
    # Not read yet, or no KEV in range: nothing is exploited.
    unread = replace(stored, reads={})
    assert priorities.priorities_view(s, team_id=None, vulns=unread).focus_exploited_count == 0
    calm = priorities.priorities_view(s, team_id=None, vulns=_stored(s, rhel_kev=False))
    assert calm.focus_exploited_count == 0


def test_the_data_gaps_line_counts_products_not_checked_for_the_team():
    s = _snap()
    every = priorities.priorities_view(s, team_id=None, vulns=_stored(s))
    # PostgreSQL runs on db and in IRRd with no CPE; it is not a Missing data gap.
    assert every.gaps.vulnerabilities_not_checked == 1
    plain = priorities.priorities_view(s, team_id=None)
    assert every.gaps.total == plain.gaps.total and plain.gaps.vulnerabilities_not_checked == 0
    net = priorities.priorities_view(s, team_id="net", vulns=_stored(s))
    assert net.gaps.vulnerabilities_not_checked == 0
    none_mapped = priorities.priorities_view(s, team_id="net", vulns=_stored(s, cpes={}))
    assert none_mapped.gaps.vulnerabilities_not_checked == 1


def test_a_services_os_is_left_out_of_its_cves_and_exploited_in_range():
    """D-95 (M83): IRRd's image distro with a KEV CVE neither counts nor narrows it in."""
    s = _snap()
    stored = _stored(s)
    debian = v.ScopedProduct(
        "debian",
        "Debian",
        True,
        ("IRRD",),
        (),
        (v.Installed("deb", "instance", "IRRD", "irrd-a", "12", service_id="irrd", in_image=True),),
    )
    deb = "cpe:2.3:o:debian:debian_linux:12.0:*:*:*:*:*:*:*"
    stored = replace(
        stored,
        scope=[*stored.scope, debian],
        cpes={**stored.cpes, "debian": "debian:debian_linux"},
        records={**stored.records, "debian": [_rec("CVE-2026-9000", [rng(deb)], kev=True)]},
        reads={**stored.reads, "debian": v.ProductRead("debian:debian_linux", READ_AT, 0)},
    )
    view = priorities.priorities_view(s, team_id=None, focus_expanded=True, vulns=stored)
    irrd = _rows(view)["irrd"].cves
    assert irrd and (irrd.in_range, irrd.exploited) == (1, 0)
    assert irrd.os_left_out_note == (
        "Not counted: Debian 12, the OS of a container image (1 in range, 1 exploited)."
    )
    # Still the four RHEL platforms: IRRd's Debian KEV CVE does not narrow it in.
    assert view.focus_exploited_count == 4
