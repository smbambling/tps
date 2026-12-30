from datetime import date

import pytest
from report_fixtures import release

from tps.domain import currency, policy
from tps.schemas.common import LineDecisionStep

SAME, LATEST = True, False
PG = [release("pg", "15.20"), release("pg", "16.4"), release("pg", "17.0-rc1")]


@pytest.mark.parametrize(
    ("recorded", "scope", "line", "update", "latest"),
    [
        ("15.2", SAME, "15", True, "15.20"),  # PostgreSQL 15.2 → 15.20 (SPEC)
        ("15.20", SAME, "15", False, "15.20"),
        ("15.2", LATEST, "15", True, "16.4"),  # pre-releases never count
        ("16.4", LATEST, None, False, "16.4"),
        ("16.4", SAME, None, False, "16.4"),  # no lifecycle line → major.minor
        ("14.1", SAME, "14", None, None),  # nothing comparable in scope → Gray
        ("garbage", SAME, None, None, None),
        (None, SAME, None, None, None),
    ],
)
def test_compare(recorded, scope, line, update, latest):
    out = currency.compare(recorded, PG, line, same_line=scope)
    assert out.update_available is update
    assert (out.latest.version if out.latest else None) == latest


def test_line_not_matching_the_version_falls_back_to_major_minor():
    out = currency.compare(
        "1.24.3", [release("n", "1.24.9"), release("n", "1.26.0")], "2"
    )
    assert (out.update_available, out.latest.version) == (True, "1.24.9")


def test_k3s_distro_revisions_compare_within_line():
    rels = [release("k3s", "v1.30.4+k3s1"), release("k3s", "v1.30.4+k3s2")]
    assert currency.compare("v1.30.4+k3s1", rels).latest.version == "v1.30.4+k3s2"


def test_prerelease_flag_is_excluded():
    out = currency.compare("1.0.0", [release("x", "1.0.1", prerelease=True)])
    assert out.update_available is None


def test_minor_release_dates_use_earliest_stable_dated_release():
    rels = [
        release("k3s", "v1.31.1+k3s1", date(2024, 9, 20)),
        release("k3s", "v1.31.0+k3s1", date(2024, 8, 13)),
        release("k3s", "v1.31.0-rc1+k3s1", date(2024, 8, 1)),
        release("k3s", "v1.32.0+k3s1"),  # channel entry: no date
    ]
    assert currency.minor_release_dates(rels) == {(1, 31): date(2024, 8, 13)}


RHEL = [release("rhel", "7.9"), release("rhel", "8.10"), release("rhel", "10.3")]


@pytest.mark.parametrize(
    ("recorded", "line", "label", "in_line", "newest"),
    [
        ("7.9", "7", "7", None, "10.3"),  # current in 7.x, newer overall
        ("7.8", "7", "7", "7.9", "10.3"),
        ("10.3", "10", "10", None, None),
        ("15.2", None, "15.2", None, None),  # nothing comparable
        (None, None, None, None, None),
    ],
)
def test_other_releases_show_both_scopes(recorded, line, label, in_line, newest):
    rels = [*RHEL, release("rhel", "7.10-beta", prerelease=True)]
    out = currency.other_releases(recorded, rels, line)
    assert (out.line_label, out.latest_in_line, out.newest_stable) == (
        label,
        in_line,
        newest,
    )


# --- D-39: automatic update check per release line ---

D = date


def rels(pid, *items):
    return [release(pid, v, d) for v, d in items]


def test_lifecycle_evidence_decides_first():
    # RHEL: 8 is supported, so only 8.x counts; ended → newest overall.
    r = rels("rhel", ("8.10", D(2024, 5, 1)), ("10.3", D(2026, 11, 1)))
    ok = currency.line_decision("8.10", r, "8", lifecycle_supported=True)
    assert (ok.maintained, ok.step) == (True, LineDecisionStep.LIFECYCLE)
    assert ok.reason == "Lifecycle: 8 is supported, so only 8.x updates count"
    ended = currency.line_decision("8.10", r, "8", lifecycle_supported=False)
    assert (ended.maintained, ended.reason) == (
        False,
        "Lifecycle: 8 support has ended, so 10.3 is the update",
    )


def test_lts_line_with_its_own_history_is_maintained():
    r = rels(
        "irrd",
        ("4.2.7", D(2023, 1, 1)),
        ("4.4.0", D(2023, 6, 1)),  # successor of 4.2 among the lines present
        ("4.2.8", D(2023, 9, 1)),
        ("4.2.9", D(2024, 3, 12)),
        ("4.5.6", D(2026, 12, 14)),
    )
    out = currency.line_decision("4.2.7", r)
    assert (out.maintained, out.step) == (True, LineDecisionStep.LINE_HISTORY)
    assert (
        out.reason
        == "4.2 got 2 releases after 4.4 first shipped, so only 4.2.x updates count"
    )
    assert policy.LINE_MAINTAINED_MIN_RELEASES == 2


def test_single_backport_falls_to_the_product_pattern():
    # 1.0 got one backport after 1.1; 1.1 and 1.2 got none after their successors: 1 of 3.
    r = rels(
        "x",
        ("1.0.0", D(2020, 1, 1)),
        ("1.1.0", D(2021, 1, 1)),
        ("1.0.1", D(2021, 2, 1)),
        ("1.2.0", D(2022, 1, 1)),
        ("1.3.0", D(2023, 1, 1)),
    )
    out = currency.line_decision("1.0.0", r)
    assert (out.maintained, out.step) == (False, LineDecisionStep.PRODUCT_PATTERN)
    assert (
        out.reason
        == "Only 1 of 3 older lines got a patch after its successor, so 1.3.0 is the update"
    )
    cmp = currency.compare("1.0.0", r, same_line=out.maintained)
    assert cmp.latest.version == "1.3.0"


def test_parallel_products_are_maintained():
    # 3 of 4 older lines got patches after their successor (half or more).
    r = rels(
        "pg",
        ("12.0", D(2019, 10, 1)),
        ("13.0", D(2020, 9, 1)),
        ("12.5", D(2020, 11, 1)),
        ("14.0", D(2021, 9, 1)),
        ("13.5", D(2021, 11, 1)),
        ("15.0", D(2022, 10, 1)),
        ("14.6", D(2022, 11, 1)),
        ("16.0", D(2023, 9, 1)),
    )
    out = currency.line_decision("15.0", r, "15")
    assert (out.maintained, out.step) == (True, LineDecisionStep.PRODUCT_PATTERN)
    assert (
        out.reason
        == "3 of 4 older lines got patches after their successor, so only 15.x updates count"
    )


def test_newest_line_only_project_moves_to_the_newest_release():
    # Every line stops at its successor: 0 of 3 → not maintained.
    r = rels(
        "app",
        ("2.1.0", D(2021, 1, 1)),
        ("2.2.0", D(2022, 1, 1)),
        ("2.3.0", D(2023, 1, 1)),
        ("2.3.4", D(2023, 6, 1)),
        ("2.4.1", D(2024, 1, 1)),
    )
    out = currency.line_decision("2.3.4", r)
    assert out.maintained is False
    assert currency.compare("2.3.4", r, same_line=False).latest.version == "2.4.1"


def test_newest_line_needs_no_decision():
    out = currency.line_decision(
        "2.4.0", rels("app", ("2.3.0", D(2023, 1, 1)), ("2.4.1", None))
    )
    assert (out.maintained, out.step) == (True, LineDecisionStep.NEWEST_LINE)


@pytest.mark.parametrize(
    "r",
    [
        rels("x", ("1.0.0", None), ("1.1.0", None)),  # undated
        [
            release(
                "x", "1.0.0", D(2020, 1, 1), provider_name=currency.FEED_PROVIDER_NAME
            ),
            release(
                "x", "1.1.0", D(2021, 1, 1), provider_name=currency.FEED_PROVIDER_NAME
            ),
        ],
    ],
)
def test_thin_history_keeps_the_line(r):
    out = currency.line_decision("1.0.0", r)
    assert (out.maintained, out.step) == (True, LineDecisionStep.THIN_HISTORY)


def test_unparseable_version_has_no_decision():
    assert currency.line_decision("garbage", rels("x", ("1.0", None))) is None


def test_release_page_prefers_the_same_tag_and_skips_indexes():
    rels = [
        release(
            "k3s",
            "v1.31.0+k3s1",
            provider_name="K3s release channels",
            source_url="https://x/channels",
        ),
        release("k3s", "1.31.0+k3s1", source_url="https://gh/written-differently"),
        release("k3s", "v1.31.0+k3s1", source_url="https://gh/tag"),
    ]
    assert currency.release_page("v1.31.0+k3s1", rels) == "https://gh/tag"
    assert (
        currency.release_page("1.31.0+k3s1", rels) == "https://gh/written-differently"
    )
    assert currency.release_page("v1.32.0", rels) is None
    assert currency.release_page(None, rels) is None
    assert currency.release_page("v1.31.0+k3s1", [rels[0]]) is None
