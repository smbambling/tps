"""Release line activity without lifecycle evidence (D-36)."""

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
)

from tps.domain import currency, focus, report
from tps.domain.evaluate import EvidenceIndex, evaluate_installation
from tps.schemas.common import EvidenceValidity, FocusRule

# TODAY is 2026-06-01. IRRd: the 4.2 line last released 2025-03-12, newest line 4.5.
IRRD = [
    release("irrd", "4.2.8", date(2024, 11, 2)),
    release("irrd", "4.2.9", date(2025, 3, 12)),
    release("irrd", "4.5.6", date(2026, 5, 14)),
    release("irrd", "4.6.0-rc1", date(2026, 5, 30)),
]
PRODUCTS = [product("irrd", "IRRd", release_source="anitya:22896")]


def activity(recorded, releases, line=None):
    return currency.release_line_activity(recorded, releases, TODAY, line)


@pytest.mark.parametrize(
    ("last_on", "months", "tier"),
    [
        (date(2026, 1, 1), 5, None),
        (date(2025, 12, 1), 6, "quiet"),  # 6 calendar months exactly
        (date(2025, 6, 2), 11, "quiet"),
        (date(2025, 6, 1), 12, "likely_unsupported"),
        (date(2024, 3, 12), 26, "likely_unsupported"),
    ],
)
def test_tiers_by_calendar_months(last_on, months, tier):
    a = activity("4.2.7", [release("irrd", "4.2.9", last_on), *IRRD[2:]])
    assert a is not None
    assert (a.months_since, a.tier) == (months, tier)
    assert (a.line, a.last_release, a.newest_line, a.newest_release) == (
        "4.2",
        "4.2.9",
        "4.5",
        "4.5.6",
    )


def test_likely_unsupported_wording():
    a = activity("4.2.7", IRRD)
    assert a.chip == "4.2 line: no release in 14 months"
    assert a.note == (
        "Last 4.2 release 4.2.9 on 2025-03-12 (14 months); newest line 4.5 "
        "(4.5.6, 2026-05-14). Inferred, not a vendor date. Add support dates to confirm."
    )


def test_note_drops_a_leading_v():
    rels = [r.model_copy(update={"version": f"v{r.version}"}) for r in IRRD]
    a = activity("v4.2.7", rels)
    assert (
        a.last_release == "v4.2.9"
        and "release 4.2.9 on" in a.note
        and "(4.5.6," in a.note
    )


def test_no_tier_without_a_newer_stable_line():
    old = [
        release("x", "1.0.0", date(2020, 1, 1)),
        release("x", "1.1.0-rc1", date(2026, 1, 1)),
    ]
    a = activity("1.0.0", old)
    assert a.tier is None and a.newest_line is None and a.chip is None


def test_undated_releases_do_not_count():
    rels = [release("irrd", "4.2.9"), release("irrd", "4.5.6", date(2026, 5, 14))]
    assert activity("4.2.7", rels) is None  # no dated release in the line
    rels = [release("irrd", "4.2.9", date(2024, 1, 1)), release("irrd", "4.5.6")]
    assert activity("4.2.7", rels).tier is None  # the newer line has no dated release


def test_feed_history_and_bad_versions_give_nothing():
    feed = [
        r.model_copy(update={"provider_name": currency.FEED_PROVIDER_NAME})
        for r in IRRD
    ]
    assert activity("4.2.7", feed) is None
    assert activity("garbage", IRRD) is None
    assert activity(None, IRRD) is None


def test_lifecycle_line_sets_the_line():
    rels = [
        release("k", "15.2", date(2024, 1, 1)),
        release("k", "16.1", date(2026, 5, 1)),
    ]
    assert activity("15.2.1", rels, line="15").line == "15"


def _irrd(**kw):
    defaults = {
        "installation_id": "i",
        "product_id": "irrd",
        "product_name": "IRRd",
        "version": "4.2.7",
        "provenance": "manual",
        "validity": EvidenceValidity.UNVERIFIED,
        "is_os_layer": False,
        "recorded_phase": None,
        "evidence": EvidenceIndex(releases={"irrd": IRRD}),
        "assessment_date": TODAY,
    }
    return evaluate_installation(**{**defaults, **kw})


def test_activity_never_changes_bands_findings_or_cards():
    with_ev = snap(
        [platform("a", [inst("i", "irrd", "4.2.7")])],
        products=PRODUCTS,
        evidence=EvidenceIndex(releases={"irrd": IRRD}),
    )
    without = snap([platform("a", [inst("i", "irrd", "4.2.7")])], products=PRODUCTS)
    i, j = with_ev.platforms[0].installations[0], without.platforms[0].installations[0]
    assert i.release_line_activity.tier == "likely_unsupported"
    assert (
        (i.lifecycle_status, i.support_ends_band, i.support_end_date)
        == (j.lifecycle_status, j.support_ends_band, j.support_end_date)
        == ("unknown", "gray", None)
    )
    assert i.currency_band == "amber" and i.sort_key == _irrd().sort_key
    assert report.platform_attention(with_ev.platforms) == report.platform_attention(
        without.platforms
    )
    cards = report.summary_cards([report.platform_record(p) for p in with_ev.platforms])
    unknown = next(c for c in cards if c.status == "gray")
    assert unknown.count == 1


@pytest.mark.parametrize(
    "kw",
    [
        {"recorded_phase": "supported"},
        {
            "evidence": EvidenceIndex(
                releases={"irrd": IRRD}, lifecycle={"irrd": [lifecycle("irrd", "4.2")]}
            )
        },
        {"validity": EvidenceValidity.STALE_CHART_CONTEXT},
    ],
)
def test_guards(kw):
    assert _irrd(**kw).release_line_activity is None
    assert _irrd().release_line_activity is not None


def test_catalog_opt_out():
    from tps.domain.evaluate import product_config

    cfg = product_config(
        product("irrd", "IRRd", release_source="anitya:1", old_lines_maintained=True)
    )
    assert _irrd(config=cfg).release_line_activity is None


@pytest.mark.parametrize(
    ("crit", "rule"),
    [
        ("high", FocusRule.LIKELY_UNSUPPORTED),
        ("critical", FocusRule.LIKELY_UNSUPPORTED),
        ("low", FocusRule.UPGRADE_WORK),
    ],
)
def test_where_to_focus_rule(crit, rule):
    """D-58: Support unknown, release line likely unsupported is High+ only; below High the
    line is Other upgrade work."""
    s = snap(
        [
            platform(
                "a",
                [inst("i", "irrd", "4.2.7")],
                assessment={"business_criticality": crit},
            )
        ],
        products=PRODUCTS,
        evidence=EvidenceIndex(releases={"irrd": IRRD}),
    )
    items = focus.platform_focus(s.platforms, [])
    [sug] = items[0].suggestions
    assert sug.rule == rule
    assert (
        sug.facts[1].value == "IRRd 4.2.7: no 4.2 release in 14 months, newest line 4.5"
    )


def test_quiet_line_has_no_rule_and_services_count_shared_profiles_once():
    quiet = [release("irrd", "4.2.9", date(2025, 10, 1)), *IRRD[2:]]
    s = snap(
        services=[
            service(
                "svc",
                {"p": [inst("i", "irrd", "4.2.7")]},
                [("a", "x", "p"), ("b", "y", "p")],
            )
        ],
        products=PRODUCTS,
        evidence=EvidenceIndex(releases={"irrd": quiet}),
    )
    assert (
        s.services[0].instances[0].installations[0].release_line_activity.tier
        == "quiet"
    )
    assert focus.service_focus(s.services, []) == []
    s = snap(
        services=[
            service(
                "svc",
                {"p": [inst("i", "irrd", "4.2.7")]},
                [("a", "x", "p"), ("b", "y", "p")],
            )
        ],
        products=PRODUCTS,
        evidence=EvidenceIndex(releases={"irrd": IRRD}),
    )
    assert (
        len(
            focus.likely_unsupported(
                i for x in s.services[0].instances for i in x.installations
            )
        )
        == 1
    )
