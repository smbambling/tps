"""Priorities (D-53, D-54, D-56): what to fix first, and how. Pure.

The data gaps line (Missing data's counts for the team), the Support roadmap
(`domain/support_roadmap.py`) and Where to focus (records grouped by first rule, D-51: the
first 5, or every record paged at 10 once "Show all" is on; its Kind narrows the records
before the counts and paging, D-54; upgrade work below High is the "Other upgrade work"
rule, D-56; identical platforms fold into one row and the cut and paging count rows, the
headings records, D-57), with the counts of records the list pages' Upgrades due filter holds.
Counts and dates only (CLAUDE.md).
"""

from collections import Counter

from tps.domain import focus, gaps, report, support_roadmap, upgrades
from tps.schemas.report import FocusKind, PrioritiesView
from tps.schemas.snapshot import ReportSnapshot

FOCUS_FIRST = 5  # Where to focus: rows before "Show all N" (D-57)
FOCUS_PAGE_SIZE = 10  # Where to focus: rows a page once expanded (D-51, D-57)


def priorities_view(
    snap: ReportSnapshot,
    *,
    team_id: str | None,
    focus_page: int = 1,
    focus_all: bool = False,
    focus_expanded: bool = False,
    focus_kind: FocusKind = "all",
) -> PrioritiesView:
    items = report.focus_items(snap, team_id=team_id)
    if focus_kind != "all":
        items = [i for i in items if i.item_type == focus_kind]
    shown = focus.shown(items, show_all=focus_all)
    size = FOCUS_PAGE_SIZE if focus_expanded else FOCUS_FIRST
    page = focus_page if focus_expanded else 1
    rows = focus.rows(shown, snap.assessment_date)
    last = max(1, -(-len(rows) // size))
    pg, page_rows = report.paginate(rows, min(page, last), size)
    totals = Counter(i.suggestions[0].rule for i in shown)
    return PrioritiesView(
        meta=report.meta(snap),
        record_count=sum(
            1 for r in (*snap.platforms, *snap.services) if team_id is None or r.team_id == team_id
        ),
        gaps=gaps.gap_counts(snap, team_id=team_id),
        focus_all=focus_all,
        focus_expanded=focus_expanded,
        focus_kind=focus_kind,
        focus_count=len(shown),
        focus_row_count=len(rows),
        focus_page=pg,
        focus_groups=focus.groups(page_rows, totals),
        roadmap=support_roadmap.support_roadmap(snap, team_id=team_id),
        upgrade_platform_count=sum(
            1
            for p in snap.platforms
            if (team_id is None or p.team_id == team_id) and upgrades.is_record_due(p.installations)
        ),
        upgrade_service_count=sum(
            1
            for x in snap.services
            if (team_id is None or x.team_id == team_id)
            and upgrades.is_record_due(i for inst in x.instances for i in inst.installations)
        ),
    )
