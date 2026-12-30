"""Automatic update check per release line (D-39), through evaluation."""

from datetime import date

from report_fixtures import TODAY, lifecycle, release

from tps.domain.evaluate import EvidenceIndex, ProductConfig, evaluate_installation
from tps.schemas.common import EvidenceValidity, LineDecisionStep

D = date
# IRRd-like: 4.2 kept getting releases after 4.3 shipped (LTS), newest line 4.5.
LTS = [
    release("irrd", "4.2.7", D(2023, 1, 1)),
    release("irrd", "4.3.0", D(2023, 6, 1)),
    release("irrd", "4.2.8", D(2024, 11, 2)),
    release("irrd", "4.2.9", D(2025, 3, 12)),
    release("irrd", "4.5.6", D(2026, 5, 14)),
]
# Newest-line-only project: older lines never get a release after their successor.
NEWEST_ONLY = [
    release("app", "3.16.0", D(2024, 1, 1)),
    release("app", "3.17.0", D(2025, 1, 1)),
    release("app", "3.17.2", D(2025, 2, 1)),
    release("app", "3.18.0", D(2026, 1, 1)),
]


def _eval(product_id, version, evidence, **kw):
    args = {
        "installation_id": "i",
        "product_id": product_id,
        "product_name": product_id,
        "version": version,
        "provenance": "manual",
        "validity": EvidenceValidity.UNVERIFIED,
        "is_os_layer": False,
        "recorded_phase": None,
        "evidence": evidence,
        "assessment_date": TODAY,
    }
    return evaluate_installation(**(args | kw))


def test_maintained_line_updates_in_line_with_the_newer_line_in_parentheses():
    i = _eval("irrd", "4.2.7", EvidenceIndex(releases={"irrd": LTS}))
    assert (i.currency_band, i.update_to, i.newer_line_release) == (
        "amber",
        "4.2.9",
        "4.5.6",
    )
    assert (i.latest_in_line, i.newest_stable) == ("4.2.9", "4.5.6")  # both kept
    assert (i.line_maintained, i.update_step) == (True, LineDecisionStep.LINE_HISTORY)
    assert (
        i.update_reason
        and "4.2 got 2 releases after 4.3 first shipped" in i.update_reason
    )


def test_not_maintained_line_updates_to_the_newest_release_without_parentheses():
    i = _eval("app", "3.17.0", EvidenceIndex(releases={"app": NEWEST_ONLY}))
    assert (i.currency_band, i.update_to, i.newer_line_release) == (
        "amber",
        "3.18.0",
        None,
    )
    assert i.latest_in_line == "3.17.2" and i.line_maintained is False


def test_supported_lifecycle_line_newest_in_line_is_green_with_parentheses():
    # RHEL 8.10 on a supported 8 line: `8.10 (10.3)`, no arrow, no update.
    ev = EvidenceIndex(
        lifecycle={"rhel": [lifecycle("rhel", "8", D(2029, 5, 31))]},
        releases={
            "rhel": [release("rhel", "8.10", D(2024, 5, 1)), release("rhel", "10.3")]
        },
    )
    i = _eval("rhel", "8.10", ev)
    assert (i.currency_band, i.update_to, i.newer_line_release) == (
        "green",
        None,
        "10.3",
    )
    assert i.update_step == LineDecisionStep.LIFECYCLE
    assert i.update_reason == "Lifecycle: 8 is supported, so only 8.x updates count"


def test_ended_lifecycle_line_counts_the_newest_release_and_dates_are_unchanged():
    ev = EvidenceIndex(
        lifecycle={"rhel": [lifecycle("rhel", "7", D(2024, 6, 30))]},
        releases={"rhel": [release("rhel", "7.9"), release("rhel", "10.3")]},
    )
    i = _eval("rhel", "7.9", ev)
    assert (i.currency_band, i.update_to, i.line_maintained) == ("amber", "10.3", False)
    assert (i.lifecycle_status, i.support_ends_band, i.support_end_date) == (
        "eol",
        "red",
        D(2024, 6, 30),
    )


def test_decision_never_changes_support_lifecycle_or_line_activity():
    # Same release history, decided differently by lifecycle evidence: dates follow evidence only.
    ev = EvidenceIndex(releases={"app": NEWEST_ONLY})
    i = _eval("app", "3.16.0", ev)
    assert (i.lifecycle_status, i.support_ends_band, i.support_end_date) == (
        "unknown",
        "gray",
        None,
    )
    assert (
        i.release_line_activity is not None and i.release_line_activity.line == "3.16"
    )
    assert i.release_line_activity.tier == "likely_unsupported"  # D-36 unchanged


def test_gray_currency_shows_no_decision():
    i = _eval("app", "garbage", EvidenceIndex(releases={"app": NEWEST_ONLY}))
    assert i.currency_band == "gray"
    assert (i.line_maintained, i.update_reason, i.newer_line_release) == (
        None,
        None,
        None,
    )


# --- D-40: an ended or unmaintained line updates to the oldest supported/maintained line ---

OKD_LC = [
    lifecycle("openshift", "4.13", D(2024, 11, 17)),
    lifecycle("openshift", "4.14", D(2025, 5, 1), extended_end_date=D(2025, 10, 31)),
    lifecycle("openshift", "4.20", D(2027, 4, 21)),
    lifecycle("openshift", "5.0", D(2028, 11, 30)),
]
OKD_RELEASES = [
    release("openshift", "4.13.74"),
    release("openshift", "4.14.60"),
    release("openshift", "4.20.55"),
    release("openshift", "5.0.3"),
]


def test_ended_line_updates_to_the_oldest_supported_line_with_newest_in_parentheses():
    # `4.13.20 → 4.20.55 (5.0.3)`: 4.14 has ended too (extended support not purchased).
    ev = EvidenceIndex(
        lifecycle={"openshift": OKD_LC}, releases={"openshift": OKD_RELEASES}
    )
    i = _eval("openshift", "4.13.20", ev)
    assert (i.currency_band, i.update_to, i.newer_line_release) == (
        "amber",
        "4.20.55",
        "5.0.3",
    )
    assert (i.latest_in_line, i.line_maintained) == ("4.13.74", False)
    assert i.update_reason == (
        "Lifecycle: 4.13 support has ended; 4.20 is the oldest supported line, "
        "so 4.20.55 is the update"
    )
    assert (i.lifecycle_status, i.support_end_date) == (
        "eol",
        D(2024, 11, 17),
    )  # unchanged


def test_purchased_extended_support_keeps_that_line_supported():
    lc = [*OKD_LC]
    lc[1] = lifecycle(
        "openshift", "4.14", D(2025, 5, 1), extended_end_date=D(2026, 10, 31)
    )
    ev = EvidenceIndex(
        lifecycle={"openshift": lc}, releases={"openshift": OKD_RELEASES}
    )
    bought = _eval(
        "openshift",
        "4.13.20",
        ev,
        config=ProductConfig(extended_support_purchased=True),
    )
    assert bought.update_to == "4.14.60"  # 4.14 is in purchased extended support
    assert _eval("openshift", "4.13.20", ev).update_to == "4.20.55"


def test_no_supported_newer_line_falls_back_to_the_newest_release():
    ev = EvidenceIndex(
        lifecycle={"openshift": OKD_LC[:2]}, releases={"openshift": OKD_RELEASES}
    )
    i = _eval("openshift", "4.13.20", ev)
    assert (i.update_to, i.newer_line_release) == ("5.0.3", None)
    assert (
        i.update_reason == "Lifecycle: 4.13 support has ended, so 5.0.3 is the update"
    )


def test_unmaintained_line_updates_to_the_oldest_maintained_newer_line():
    # 1.1 and 1.2 stop at their successor, 1.3 kept 2 releases after 1.4 (LTS): 1 of 3.
    r = [
        release("x", "1.1.0", D(2020, 1, 1)),
        release("x", "1.2.0", D(2021, 1, 1)),
        release("x", "1.3.0", D(2022, 1, 1)),
        release("x", "1.4.0", D(2023, 1, 1)),
        release("x", "1.3.1", D(2023, 3, 1)),
        release("x", "1.3.2", D(2023, 6, 1)),
        release("x", "1.4.1", D(2023, 7, 1)),
    ]
    i = _eval("x", "1.1.0", EvidenceIndex(releases={"x": r}))
    assert (i.update_to, i.newer_line_release, i.line_maintained) == (
        "1.3.2",
        "1.4.1",
        False,
    )
    assert i.update_reason == (
        "Only 1 of 3 older lines got a patch after its successor; "
        "1.3 is the oldest maintained line, so 1.3.2 is the update"
    )
