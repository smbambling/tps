"""D-80: Updates available splits into same release line and newer release line."""

from datetime import date

from report_fixtures import inst, lifecycle, platform, release, service, snap

from tps.domain import currency, report, upgrades
from tps.domain.evaluate import EvidenceIndex
from tps.schemas.common import PackageType, SummaryStatus, UpdateLine

D = date
LTS = [
    release("irrd", "4.2.7", D(2023, 1, 1)),
    release("irrd", "4.3.0", D(2023, 6, 1)),
    release("irrd", "4.2.8", D(2024, 11, 2)),
    release("irrd", "4.2.9", D(2025, 3, 12)),
    release("irrd", "4.5.6", D(2026, 5, 14)),
]
EVIDENCE = EvidenceIndex(
    lifecycle={
        "rhel": [lifecycle("rhel", "8", D(2029, 5, 31))],
        "openjdk": [
            lifecycle("openjdk", "4.13", D(2025, 1, 1)),
            lifecycle("openjdk", "4.20", D(2028, 1, 1)),
        ],
    },
    releases={
        "irrd": LTS,
        "postgresql": [release("postgresql", "15.2.1"), release("postgresql", "15.2.4")],
        "rhel": [release("rhel", "8.10", D(2024, 5, 1)), release("rhel", "10.3")],
        "openjdk": [release("openjdk", v) for v in ("4.13.20", "4.13.22", "4.20.55")],
        "nginx": [release("nginx", "1.30.9")],
    },
)


def _row(pid: str, version: str):
    s = snap([platform("p", [inst("i", pid, version)])], evidence=EVIDENCE)
    (i,) = s.platforms[0].installations
    return s.platforms[0], i


def _lines(i):
    return (i.same_line_update, i.newer_line_update)


def test_in_line_arrow_with_parentheses_is_both():
    p, i = _row("irrd", "4.2.7")  # 4.2.7 → 4.2.9 (4.5.6)
    assert (i.update_to, i.newer_line_release) == ("4.2.9", "4.5.6")
    assert _lines(i) == (True, True)
    (item,) = p.updates
    assert (item.same_line, item.newer_line) == (True, True)


def test_in_line_arrow_alone_is_same_line_only():
    _, i = _row("postgresql", "15.2.1")  # 15.2.1 → 15.2.4
    assert (i.update_to, i.newer_line_release) == ("15.2.4", None)
    assert _lines(i) == (True, False)


def test_newer_line_in_parentheses_alone_is_newer_line_only_and_now_counted():
    p, i = _row("rhel", "8.10")  # 8.10 (10.3): no arrow
    assert (i.currency_band, i.update_to, i.newer_line_release) == ("green", None, "10.3")
    assert _lines(i) == (False, True)
    assert currency.has_update(i) and p.has_confirmed_update and p.update_count == 1
    (item,) = p.updates
    assert (item.update_to, item.newer_line_release) == (None, "10.3")
    assert (item.same_line, item.newer_line, item.unconfirmed) == (False, True, False)


def test_ended_line_updating_to_a_newer_line_with_a_newer_release_in_its_own_is_both():
    _, i = _row("openjdk", "4.13.20")  # 4.13.20 → 4.20.55, with 4.13.22 out
    assert (i.update_to, i.latest_in_line) == ("4.20.55", "4.13.22")
    assert _lines(i) == (True, True)


def test_newest_in_its_line_with_nothing_newer_is_neither():
    p, i = _row("nginx", "1.30.9")
    assert i.currency_band == "green" and _lines(i) == (False, False)
    assert p.update_count == 0 and not p.has_confirmed_update


def test_gray_is_neither():
    _, i = _row("irrd", "garbage")
    assert i.currency_band == "gray" and _lines(i) == (False, False)


def test_tag_lines_read_the_arrows_line_against_the_installed_tag():
    assert currency.tag_lines("15.20-trixie", "15.21-trixie", "19.0-trixie") == (True, True)
    assert currency.tag_lines("15.20-trixie", "15.21-trixie", None) == (True, False)
    assert currency.tag_lines("15.20-trixie", None, "19.0-trixie") == (False, True)
    # A custom build whose arrow leaves the line (no newer build in it): a newer line.
    assert currency.tag_lines("2026.11.3", "2027.1.0", None) == (False, True)
    assert currency.tag_lines("2026.11.3", "2026.11.4", "2026.12.1") == (True, True)
    assert currency.tag_lines("15.20-trixie", None, None) == (False, False)


# --- Cards, filters and Upgrades due ---


def _two_platforms_snap():
    return snap(
        [
            platform("a", [inst("a1", "irrd", "4.2.7")]),  # both
            platform("b", [inst("b1", "rhel", "8.10")]),  # newer line only
            platform("c", [inst("c1", "postgresql", "15.2.1")]),  # same line only
            platform("d", [inst("d1", "nginx", "1.30.9")]),  # none
        ],
        [
            service(
                "svc",
                {"prof": [inst("s1", "rhel", "8.10"), inst("s2", "postgresql", "15.2.1")]},
                [("svc-a", "a", "prof")],
            )
        ],
        evidence=EVIDENCE,
    )


def _update_card(view):
    return next(c for c in view.summary if c.status == SummaryStatus.UPDATE)


def test_platforms_card_parts_overlap_and_can_exceed_the_total():
    s = _two_platforms_snap()
    v = report.platforms_view(s, team_id=None, page=1, page_size=50)
    card = _update_card(v)
    assert (card.count, card.same_line_count, card.newer_line_count) == (3, 2, 2)
    assert card.same_line_count + card.newer_line_count > card.count
    others = [c for c in v.summary if c.status != SummaryStatus.UPDATE]
    assert all(c.same_line_count is None and c.newer_line_count is None for c in others)


def test_updates_filter_narrows_rows_never_the_cards():
    s = _two_platforms_snap()
    every = report.platforms_view(s, team_id=None, page=1, page_size=50)
    same = report.platforms_view(
        s, team_id=None, page=1, page_size=50, updates=UpdateLine.SAME_LINE
    )
    newer = report.platforms_view(
        s, team_id=None, page=1, page_size=50, updates=UpdateLine.NEWER_LINE
    )
    assert [r.platform_id for r in same.rows] == ["a", "c"]
    assert sorted(r.platform_id for r in newer.rows) == ["a", "b"]
    assert same.summary == every.summary == newer.summary
    assert same.updates == UpdateLine.SAME_LINE


def test_services_card_counts_records():
    s = _two_platforms_snap()
    v = report.services_view(s, team_id=None, page=1, page_size=50)
    card = _update_card(v)
    assert (card.count, card.same_line_count, card.newer_line_count) == (1, 1, 1)
    only_same = report.services_view(
        s, team_id=None, page=1, page_size=50, updates=UpdateLine.SAME_LINE
    )
    assert [r.service_id for r in only_same.rows] == ["svc"]


def test_software_counts_products_and_each_product_keeps_only_matching_installations():
    s = _two_platforms_snap()
    v = report.software_view(s, team_id=None, page=1, page_size=50)
    card = _update_card(v)
    # irrd (both), rhel (newer line), postgresql (same line); nginx none.
    assert (card.count, card.same_line_count, card.newer_line_count) == (3, 2, 2)
    newer = report.software_view(
        s, team_id=None, page=1, page_size=50, updates=UpdateLine.NEWER_LINE
    )
    assert sorted(r.product_id for r in newer.rows) == ["irrd", "rhel"]
    assert newer.summary == v.summary


def test_software_kind_filter_keeps_products_of_one_kind():
    s = _two_platforms_snap()
    v = report.software_view(
        s, team_id=None, page=1, page_size=50, kind=PackageType.HELM_CHART
    )
    assert v.rows == [] and v.kind == PackageType.HELM_CHART
    sw = report.software_view(s, team_id=None, page=1, page_size=50, kind=PackageType.SOFTWARE)
    assert {r.product_id for r in sw.rows} == {"irrd", "rhel", "postgresql", "nginx"}


def test_upgrades_due_lists_a_newer_line_only_version_on_software_not_on_services():
    s = _two_platforms_snap()
    due = report.software_view(s, team_id=None, page=1, page_size=50, due=upgrades.is_due)
    rhel = next(r for r in due.rows if r.product_id == "rhel")
    assert {u.installation.recorded_version for u in rhel.installations} == {"8.10"}
    assert upgrades.band(rhel.installations[0].installation) == "update"
    services = report.services_view(
        s, team_id=None, page=1, page_size=50, due=upgrades.is_record_due
    )
    assert services.rows == []
