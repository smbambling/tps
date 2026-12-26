from datetime import date

import pytest
from report_fixtures import release

from tps.domain import currency
from tps.schemas.common import ComparisonScope

SAME, LATEST = ComparisonScope.SAME_LINE, ComparisonScope.LATEST_STABLE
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
    out = currency.compare(recorded, PG, scope, line)
    assert out.update_available is update
    assert (out.latest.version if out.latest else None) == latest


def test_line_not_matching_the_version_falls_back_to_major_minor():
    out = currency.compare("1.24.3", [release("n", "1.24.9"), release("n", "1.26.0")], SAME, "2")
    assert (out.update_available, out.latest.version) == (True, "1.24.9")


def test_k3s_distro_revisions_compare_within_line():
    rels = [release("k3s", "v1.30.4+k3s1"), release("k3s", "v1.30.4+k3s2")]
    assert currency.compare("v1.30.4+k3s1", rels, SAME).latest.version == "v1.30.4+k3s2"


def test_prerelease_flag_is_excluded():
    out = currency.compare("1.0.0", [release("x", "1.0.1", prerelease=True)], SAME)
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
        ("7.9", "7", "7.x", None, "10.3"),  # current in 7.x, newer overall
        ("7.8", "7", "7.x", "7.9", "10.3"),
        ("10.3", "10", "10.x", None, None),
        ("15.2", None, "15.2.x", None, None),  # nothing comparable
        (None, None, None, None, None),
    ],
)
def test_other_releases_show_both_scopes(recorded, line, label, in_line, newest):
    rels = [*RHEL, release("rhel", "7.10-beta", prerelease=True)]
    out = currency.other_releases(recorded, rels, line)
    assert (out.line_label, out.latest_in_line, out.newest_stable) == (label, in_line, newest)
