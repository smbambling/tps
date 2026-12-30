"""Where to focus columns instead of rule tags (D-60): Support, SPOF, Observability."""

from dataclasses import replace
from datetime import date

from report_fixtures import TODAY, inst, platform, snap
from test_release_line import IRRD, PRODUCTS

from tps.domain import focus
from tps.domain.evaluate import EvidenceIndex
from tps.schemas.common import FocusRule as R
from tps.schemas.common import label
from tps.schemas.report import Finding

FINDING = Finding(
    code="support_ended",
    installation_id="os",
    product_id="rhel",
    product_display_name="RHEL",
    recorded_version="7.9",
    lifecycle_status="eol",
    support_ends_band="red",
    support_end_date=date(2024, 6, 30),
    support_end_rule="vendor",
)


def _input(findings=(), **assessment) -> focus.FocusInput:
    s = snap(
        [platform("a", [inst("i", "irrd", "4.2.7")], assessment=assessment)],
        products=PRODUCTS,
        evidence=EvidenceIndex(releases={"irrd": IRRD}),
    )
    [x] = focus.platform_inputs(s.platforms, [])
    return replace(x, findings=list(findings))


def _row(x: focus.FocusInput):
    [item] = focus.focus([x])
    return focus.row(item, TODAY)


def test_a_high_record_fills_support_documentation_and_observability():
    r = _row(
        _input(
            [FINDING],
            business_criticality="high",
            single_point_of_failure="yes",
            observability_coverage="basic",
            documentation_coverage="basic",
        )
    )
    assert r.rule == R.CRITICAL_LIFECYCLE
    assert [w.text for w in r.why] == ["1 past end"]
    assert r.likely_unsupported is not None
    assert (r.likely_unsupported.count, r.likely_unsupported.text) == (
        1,
        "1 likely unsupported version",
    )
    assert r.likely_unsupported.versions == [
        "IRRd 4.2.7: no 4.2 release in 14 months, newest 4.5"
    ]
    # D-63: SPOF is no column and no rule; Documentation shows on every row.
    assert not hasattr(r, "spof")
    assert (r.documentation, r.documentation_thin) == ("Basic", True)
    assert (r.observability, r.assessment_short) == (
        "Basic (up/down)",
        "Basic obs., Basic docs",
    )


def test_no_observability_reads_no_obs_in_the_narrow_cell():
    r = _row(
        _input(
            business_criticality="critical",
            observability_coverage="none",
            documentation_coverage="complete_and_current",
        )
    )
    assert (r.observability, r.assessment_short) == ("None", "No obs., Complete docs")
    assert (r.documentation, r.documentation_thin) == ("Complete and current", False)


def test_below_high_observability_is_not_cited_documentation_always_shows():
    """A Low record with thin observability: no rule uses it, so the column shows "—"
    (None); Documentation is the record's level whatever the rule (D-63)."""
    r = _row(
        _input([FINDING], business_criticality="low", observability_coverage="none")
    )
    assert r.rule == R.UPGRADE_WORK
    assert (r.observability, r.documentation, r.documentation_thin) == (
        None,
        "Not assessed",
        False,
    )
    assert r.assessment_short == "Docs not assessed"
    # Below High with due findings, the line is not cited (D-56).
    assert r.likely_unsupported is None


def test_below_high_line_only_is_cited_in_support():
    r = _row(_input(business_criticality="moderate"))
    assert r.rule == R.UPGRADE_WORK and r.why == []
    assert r.likely_unsupported is not None and r.likely_unsupported.count == 1


def test_a_spof_alone_is_no_rule_and_an_observability_first_row_has_an_empty_support():
    """D-63: a single point of failure alone leaves Where to focus."""
    spof = snap(
        [
            platform(
                "a",
                assessment={
                    "business_criticality": "high",
                    "single_point_of_failure": "yes",
                },
            )
        ]
    )
    assert focus.platform_focus(spof.platforms, []) == []
    s = snap(
        [
            platform(
                "a",
                assessment={
                    "business_criticality": "high",
                    "observability_coverage": "basic",
                },
            )
        ]
    )
    [x] = focus.platform_inputs(s.platforms, [])
    r = _row(x)
    assert r.rule == R.CRITICAL_OBSERVABILITY
    assert (r.why, r.likely_unsupported, r.chips) == ([], None, [])
    assert r.observability == "Basic (up/down)"


def test_the_likely_unsupported_count_wording():
    lines = ["IRRd 4.2.7: no 4.2 release", "Alertmanager 0.25.0: no 0.25 release"]
    many = focus.likely(lines)
    assert many is not None and many.text == "2 likely unsupported versions"
    assert many.versions == lines
    assert focus.likely([]) is None


def test_the_renamed_rule_label():
    assert label(R.LIKELY_UNSUPPORTED) == "Support unknown, version likely unsupported"
