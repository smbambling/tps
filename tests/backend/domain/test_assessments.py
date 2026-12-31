"""Assessments page (D-82): Coverage counts, the Records rows and their filters."""

from datetime import date

from report_fixtures import platform, service, snap

from tps.domain import assessments, home, priorities, report


def _a(
    crit="not_assessed",
    obs="not_assessed",
    docs="not_assessed",
    prof="not_assessed",
    spof="not_assessed",
    at=None,
):
    return {
        "business_criticality": crit,
        "observability_coverage": obs,
        "documentation_coverage": docs,
        "staff_proficiency": prof,
        "single_point_of_failure": spof,
        "assessed_at": at,
    }


def _svc(sid, a, team="ops"):
    return service(sid, {"p": []}, [(f"{sid}-i", "host", "p")], team_id=team, assessment=a)


def _snap():
    return snap(
        [
            platform(
                "host",
                assessment=_a("high", "none", "operational", "expert", "yes", date(2026, 3, 1)),
            ),
            platform("edge", team_id="net"),
        ],
        [
            _svc(
                "api", _a("critical", "comprehensive", "basic", "learning", "no", date(2026, 6, 1))
            ),
            _svc("web", _a("critical", "basic", "none", "proficient", "no", date(2025, 1, 5))),
            _svc("mail", _a("low", "operational"), team="net"),
        ],
    )


def _cells(v, rating):
    return {c.level: c.count for c in next(r for r in v.coverage if r.rating == rating).cells}


def test_coverage_counts_every_level_platforms_and_services_alike():
    v = assessments.assessments_view(_snap())
    assert v.record_count == 5
    assert [r.rating for r in v.coverage] == [
        "observability",
        "documentation",
        "proficiency",
        "spof",
    ]
    assert list(_cells(v, "observability")) == [
        "none",
        "basic",
        "operational",
        "comprehensive",
        "not_assessed",
    ]
    assert _cells(v, "observability") == {
        "none": 1,
        "basic": 1,
        "operational": 1,
        "comprehensive": 1,
        "not_assessed": 1,
    }
    assert _cells(v, "spof") == {"no": 2, "yes": 1, "not_assessed": 2}
    assert _cells(v, "proficiency")["not_assessed"] == 2


def test_filters_narrow_coverage_and_rows_but_rating_narrows_rows_only():
    s = _snap()
    full = assessments.assessments_view(s)
    net = assessments.assessments_view(s, team_id="net")
    assert {r.record_id for r in net.rows} == {"edge", "mail"}
    assert _cells(net, "observability")["operational"] == 1
    plats = assessments.assessments_view(s, kind="platform")
    assert {r.record_id for r in plats.rows} == {"host", "edge"}
    crit = assessments.assessments_view(s, criticality="critical")
    assert {r.record_id for r in crit.rows} == {"api", "web"}
    assert {r.record_id for r in assessments.assessments_view(s, q="netw").rows} == {"edge", "mail"}
    picked = assessments.assessments_view(s, rating="observability", level="none")
    assert [r.record_id for r in picked.rows] == ["host"]
    assert picked.coverage == full.coverage and picked.record_count == 5
    assert (picked.rating, picked.level) == ("observability", "none")


def test_most_critical_first_then_the_weakest_ratings():
    v = assessments.assessments_view(_snap())
    # web (critical, obs Basic) before api (critical, obs Comprehensive); then high, low,
    # Not assessed.
    assert [r.record_id for r in v.rows] == ["web", "api", "host", "mail", "edge"]


def test_assessed_sorts_oldest_first_never_before_any_date():
    v = assessments.assessments_view(_snap(), sort="assessed")
    assert [r.record_id for r in v.rows] == ["mail", "edge", "web", "host", "api"]
    assert v.rows[0].assessed_at is None


def test_thin_flags_only_observability_and_documentation():
    rows = {r.record_id: r for r in assessments.assessments_view(_snap()).rows}
    assert rows["host"].observability_thin and not rows["host"].documentation_thin
    assert rows["web"].observability_thin and rows["web"].documentation_thin
    assert not rows["api"].observability_thin and rows["api"].documentation_thin
    assert not rows["edge"].observability_thin and not rows["edge"].documentation_thin


def test_paging_clamps_to_the_last_page():
    v = assessments.assessments_view(_snap(), page=9, page_size=2)
    assert (v.page.page, v.page.total) == (3, 5)
    assert [r.record_id for r in v.rows] == ["edge"]


def test_level_names_per_rating():
    assert assessments.level_names("spof") == ["yes", "no", "not_assessed"]
    assert "complete_and_current" in assessments.level_names("documentation")
    assert "none" not in assessments.level_names("spof")


def test_nothing_counted_elsewhere_changes():
    s = _snap()
    before = (
        home.home_view(s, team_id=None),
        priorities.priorities_view(s, team_id=None),
        report.services_view(s, team_id=None, page=1, page_size=50),
    )
    assessments.assessments_view(s, rating="spof", level="yes", sort="assessed")
    assert before == (
        home.home_view(s, team_id=None),
        priorities.priorities_view(s, team_id=None),
        report.services_view(s, team_id=None, page=1, page_size=50),
    )
