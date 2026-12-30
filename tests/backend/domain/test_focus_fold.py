"""Where to focus folds identical platform rows (D-57): the fold key, its members, the row's
place, and paging by rows while the counts stay records."""

from datetime import date

from report_fixtures import TODAY, inst, platform, service, snap
from test_report_views import EV

from tps.domain import focus, priorities
from tps.schemas.common import FindingCode as C
from tps.schemas.common import FocusFactCode as F
from tps.schemas.common import FocusRule as R
from tps.schemas.report import Finding, FocusFact, FocusItem, FocusSuggestion

CRIT = {"business_criticality": "critical"}


def _finding(
    code: C = C.SUPPORT_ENDED, version: str = "7.9", end: date = date(2024, 6, 30)
):
    return Finding(
        code=code,
        installation_id="os",
        product_id="rhel",
        product_display_name="RHEL",
        recorded_version=version,
        lifecycle_status="eol" if code == C.SUPPORT_ENDED else "supported",
        support_ends_band="red" if end < TODAY else "amber",
        support_end_date=end,
        support_end_rule="vendor",
    )


def _item(
    item_id: str,
    *,
    kind: str = "platform",
    rule: R = R.CRITICAL_LIFECYCLE,
    crit: str = "high",
    findings: list[Finding] | None = None,
    tags: list[tuple[R, str]] = (),  # type: ignore[assignment]
    facts: list[FocusFact] | None = None,
) -> FocusItem:
    first = FocusSuggestion(
        rule=rule,
        facts=facts or [FocusFact(code=F.BUSINESS_CRITICALITY, value=crit)],
        findings=[_finding()] if findings is None else findings,
    )
    others = [
        FocusSuggestion(
            rule=r,
            facts=[FocusFact(code=F.OBSERVABILITY_COVERAGE, value=v)],
            findings=[],
        )
        for r, v in tags
    ]
    return FocusItem(
        item_type=kind,  # type: ignore[arg-type]
        item_id=item_id,
        display_name=item_id.upper(),
        business_criticality=crit,  # type: ignore[arg-type]
        suggestions=[first, *others],
    )


def _shape(rows):
    return [(r.item_id, [m.item_id for m in r.members]) for r in rows]


def test_identical_platforms_fold_into_the_first_ones_row():
    rows = focus.rows(
        [
            _item("a", findings=[_finding(end=date(2024, 6, 30))]),
            _item("b"),
            _item("c", findings=[_finding(version="7.9.2009", end=date(2023, 1, 31))]),
        ],
        TODAY,
    )
    [r] = rows
    assert _shape(rows) == [("a", ["a", "b", "c"])]
    assert r.display_name == "A" and [m.display_name for m in r.members] == [
        "A",
        "B",
        "C",
    ]
    # Titled by what they share (the chips' versions), not by one of them.
    assert r.fold_label == "RHEL 7.9"
    # Each member keeps its own oldest end; the row has the earliest.
    assert [m.oldest_end_date for m in r.members] == [
        date(2024, 6, 30),
        date(2024, 6, 30),
        date(2023, 1, 31),
    ]
    assert (r.oldest_end_date, r.oldest_past) == (date(2023, 1, 31), True)
    # Why counts per record; the hover names every distinct version once.
    assert [w.text for w in r.why] == ["1 past end"]
    assert r.why[0].versions == [
        "RHEL 7.9: Support ended (2024-06-30), no newer release known",
        "RHEL 7.9.2009: Support ended (2023-01-31), no newer release known",
    ]


def test_one_record_has_no_members():
    [r] = focus.rows([_item("a")], TODAY)
    assert r.members == [] and r.fold_label is None


def test_each_part_of_the_key_breaks_the_fold():
    base = _item("a")
    others = [
        _item("rule", rule=R.UPGRADE_WORK),
        _item("crit", crit="critical"),
        _item("version", findings=[_finding(version="7.6")]),
        _item("kind", findings=[_finding(code=C.EOL)]),
        _item("two", findings=[_finding(), _finding(version="7.6")]),
        _item("tags", tags=[(R.CRITICAL_OBSERVABILITY, "None")]),
    ]
    for other in others:
        assert len(focus.rows([base, other], TODAY)) == 2, other.item_id
    # A rule with no findings folds only on the same facts.
    facts = [FocusFact(code=F.OBSERVABILITY_COVERAGE, value="None")]
    same = [
        _item(i, rule=R.CRITICAL_OBSERVABILITY, findings=[], facts=facts) for i in "xy"
    ]
    assert _shape(folded := focus.rows(same, TODAY)) == [("x", ["x", "y"])]
    assert folded[0].fold_label == "X, Y"  # no versions: their names
    other = _item(
        "z",
        rule=R.CRITICAL_OBSERVABILITY,
        findings=[],
        facts=[FocusFact(code=F.OBSERVABILITY_COVERAGE, value="Basic (up/down)")],
    )
    assert len(focus.rows([same[0], other], TODAY)) == 2


def test_services_never_fold():
    rows = focus.rows([_item("s1", kind="service"), _item("s2", kind="service")], TODAY)
    assert _shape(rows) == [("s1", []), ("s2", [])]


def test_a_folded_row_keeps_its_first_members_place():
    rows = focus.rows(
        [
            _item("a"),
            _item("b", crit="critical"),
            _item("c"),
            _item("d", kind="service"),
        ],
        TODAY,
    )
    assert _shape(rows) == [("a", ["a", "c"]), ("b", []), ("d", [])]


def _fleet(services=()):
    """11 platforms of their own (RHEL 7.10 to 7.20) and 8 alike on RHEL 7.9: 12 rows."""
    own = [
        platform(
            f"a{k}", [inst("os", "rhel", f"7.{k}", is_os_layer=True)], assessment=CRIT
        )
        for k in range(10, 21)
    ]
    alike = [
        platform(
            f"b{k}", [inst("os", "rhel", "7.9", is_os_layer=True)], assessment=CRIT
        )
        for k in range(8)
    ]
    return snap([*own, *alike], services, evidence=EV)


def _rows(view):
    return [r for g in view.focus_groups for r in g.rows]


def test_the_cut_and_pages_count_rows_and_the_headings_records():
    s = _fleet()
    first = priorities.priorities_view(s, team_id=None)
    assert (first.focus_count, first.focus_row_count) == (19, 12)
    assert first.focus_page.total == 12 and len(_rows(first)) == 5
    assert first.focus_groups[0].record_count == 19
    p1 = priorities.priorities_view(s, team_id=None, focus_expanded=True)
    p2 = priorities.priorities_view(s, team_id=None, focus_expanded=True, focus_page=2)
    assert len(_rows(p1)) == 10 and len(_rows(p2)) == 2
    # The fold never splits across pages: its 8 members ride on one row.
    [fold] = [r for r in _rows(p1) + _rows(p2) if r.members]
    assert fold.item_id == "b0" and len(fold.members) == 8
    assert p2.focus_groups[0].record_count == 19
    last = priorities.priorities_view(
        s, team_id=None, focus_expanded=True, focus_page=99
    )
    assert last.focus_page.page == 2 and _shape(_rows(last)) == _shape(_rows(p2))


def test_kind_services_shows_no_fold():
    svcs = [
        service(
            f"s{k}",
            {"p": [inst("db", "postgresql", "10.4")]},
            [(f"s{k}-1", "b0", "p")],
            assessment=CRIT,
        )
        for k in range(3)
    ]
    s = _fleet(svcs)
    v = priorities.priorities_view(s, team_id=None, focus_kind="service")
    assert v.focus_count == v.focus_row_count == 3
    assert all(r.members == [] for r in _rows(v))


def test_folds_split_on_documentation_and_observability():
    """D-60, D-63: the fold key compares the columns' values: the same Documentation and
    Observability fold, a different one keeps its own row; SPOF is no column."""
    spof = {**CRIT, "documentation_coverage": "basic", "single_point_of_failure": "yes"}
    s = snap(
        [
            platform(
                "a", [inst("os", "rhel", "7.9", is_os_layer=True)], assessment=spof
            ),
            platform(
                "b", [inst("os", "rhel", "7.9", is_os_layer=True)], assessment=spof
            ),
            platform(
                "c", [inst("os", "rhel", "7.9", is_os_layer=True)], assessment=CRIT
            ),
            platform(
                "e",
                [inst("os", "rhel", "7.9", is_os_layer=True)],
                assessment={**spof, "single_point_of_failure": "no"},
            ),
            platform(
                "d",
                [inst("os", "rhel", "7.9", is_os_layer=True)],
                assessment={**spof, "observability_coverage": "basic"},
            ),
        ],
        evidence=EV,
    )
    v = priorities.priorities_view(s, team_id=None)
    assert [
        (
            [m.item_id for m in r.members],
            r.documentation,
            r.observability,
            r.assessment_short,
        )
        for r in _rows(v)
    ] == [
        (["a", "b", "e"], "Basic", None, "Basic docs"),  # SPOF differs: still one row
        ([], "Not assessed", None, "Docs not assessed"),
        ([], "Basic", "Basic (up/down)", "Basic obs., Basic docs"),
    ]
    assert (v.focus_count, v.focus_row_count) == (5, 3)
