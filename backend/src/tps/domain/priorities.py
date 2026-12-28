"""Priorities (D-53): what to fix first, and how. Pure.

The data gaps line (Missing data's counts for the team), the Support roadmap
(`domain/support_roadmap.py`), Where to focus (records grouped by first rule, D-51: the
first 5, or every record paged at 10 once "Show all" is on) and Upgrades due
(`domain/upgrades.py`). Counts and dates only (CLAUDE.md).
"""

from collections import Counter

from tps.domain import focus, gaps, report, support_roadmap, upgrades
from tps.schemas.report import PrioritiesView
from tps.schemas.snapshot import ReportSnapshot

FOCUS_FIRST = 5  # Where to focus before "Show all N"
FOCUS_PAGE_SIZE = 10  # Where to focus: records a page once expanded (D-51)


def priorities_view(
    snap: ReportSnapshot,
    *,
    team_id: str | None,
    focus_page: int = 1,
    focus_all: bool = False,
    focus_expanded: bool = False,
) -> PrioritiesView:
    shown = focus.shown(report.focus_items(snap, team_id=team_id), show_all=focus_all)
    size = FOCUS_PAGE_SIZE if focus_expanded else FOCUS_FIRST
    page = focus_page if focus_expanded else 1
    last = max(1, -(-len(shown) // size))
    pg, page_items = report.paginate(shown, min(page, last), size)
    totals = Counter(i.suggestions[0].rule for i in shown)
    rows = [focus.row(i, snap.assessment_date) for i in page_items]
    return PrioritiesView(
        meta=report.meta(snap),
        record_count=sum(
            1 for r in (*snap.platforms, *snap.services) if team_id is None or r.team_id == team_id
        ),
        gaps=gaps.gap_counts(snap, team_id=team_id),
        focus_all=focus_all,
        focus_expanded=focus_expanded,
        focus_count=len(shown),
        focus_page=pg,
        focus_groups=focus.groups(rows, totals),
        roadmap=support_roadmap.support_roadmap(snap, team_id=team_id),
        upgrades=upgrades.upgrades_due(snap, team_id=team_id),
    )
