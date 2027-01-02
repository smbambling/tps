"""Priorities (D-53, D-54, D-56): what to fix first, and how. Pure.

The data gaps line (Missing data's counts for the team), the Support roadmap
(`domain/support_roadmap.py`) and Where to focus (records grouped by first rule, D-51: the
first 5, or every record paged at 10 once "Show all" is on; every rule always on view,
D-58; its Kind narrows the records before the counts and paging, D-54; upgrade work below
High is the "Other upgrade work" rule, D-56; identical platforms fold into one row
and the cut and paging count rows, the headings records, D-57; the search and a rule chip
narrow the records before folding, D-61), with the counts of records the list pages'
Upgrades due filter holds. The Support roadmap takes its own quarters and sort (D-62).
D-91 §4: each row's CVE counts on its own software, the Exploited in range narrowing
(with one rule chip) and the data gaps line's not-checked count, from the stored
vulnerability reads when the page is read; they never change a row's order, group or rule.
D-96: each row's risk acceptances (the stored ones covering a finding it shows) and the
Accepted risk panel, when the stored acceptances are given; they never change a row's
rule, group, order, fold or Exploited in range.
Counts and dates only (CLAUDE.md).
"""

from collections import Counter
from collections.abc import Hashable, Sequence

from tps.domain import (
    acceptances,
    focus,
    gaps,
    report,
    support_roadmap,
    upgrades,
    vulnerabilities,
)
from tps.schemas.acceptances import StoredAcceptance
from tps.schemas.common import FocusRule
from tps.schemas.report import DataGaps, FocusItem, FocusKind, FocusRow, PrioritiesView, RoadmapSort
from tps.schemas.snapshot import ReportSnapshot
from tps.schemas.vulnerabilities import CveCounts

FOCUS_FIRST = 5  # Where to focus: rows before "Show all N" (D-57)
FOCUS_PAGE_SIZE = 10  # Where to focus: rows a page once expanded, by default (D-51, D-57)
FOCUS_PAGE_SIZES = (10, 25, 50)  # D-99: the Rows per page choices once expanded


def priorities_view(
    snap: ReportSnapshot,
    *,
    team_id: str | None,
    focus_page: int = 1,
    focus_expanded: bool = False,
    focus_page_size: int = FOCUS_PAGE_SIZE,
    focus_kind: FocusKind = "all",
    focus_q: str = "",
    focus_rule: FocusRule | None = None,
    roadmap_quarters: Sequence[str] = (),
    roadmap_sort: RoadmapSort = "default",
    focus_exploited: bool = False,
    vulns: vulnerabilities.Stored | None = None,
    accepted: Sequence[StoredAcceptance] | None = None,
) -> PrioritiesView:
    items = report.focus_items(snap, team_id=team_id)
    if focus_kind != "all":
        items = [i for i in items if i.item_type == focus_kind]
    if focus_rule is not None:
        items = [i for i in items if i.suggestions[0].rule == focus_rule]
    q = focus_q.strip()
    items = [i for i in items if focus.matches(i, q)]
    cves = {(i.item_type, i.item_id): _cves(vulns, i) for i in items} if vulns else {}
    exploited = [i for i in items if _exploited(cves.get((i.item_type, i.item_id)))]
    if focus_exploited:
        items = exploited
    per_page = focus_page_size if focus_page_size in FOCUS_PAGE_SIZES else FOCUS_PAGE_SIZE
    size = per_page if focus_expanded else FOCUS_FIRST
    page = focus_page if focus_expanded else 1
    rows = focus.rows(items, snap.assessment_date, _fold_values(cves))
    last = max(1, -(-len(rows) // size))
    pg, page_rows = report.paginate(rows, min(page, last), size)
    page_rows = [_with_cves(r, cves) for r in page_rows]
    panel = None
    if accepted is not None:
        present = acceptances.acceptable(snap)
        by_record = {(i.item_type, i.item_id): i for i in items}
        page_rows = [
            r.model_copy(
                update={
                    "acceptances": acceptances.row_acceptances(
                        r, by_record, accepted, present, snap.assessment_date
                    )
                }
            )
            for r in page_rows
        ]
        panel = acceptances.panel(
            accepted, present, acceptances.teams(snap), snap.assessment_date, team_id=team_id
        )
    totals = Counter(i.suggestions[0].rule for i in items)
    due_platforms = sum(
        1
        for p in snap.platforms
        if (team_id is None or p.team_id == team_id) and upgrades.is_record_due(p.installations)
    )
    return PrioritiesView(
        meta=report.meta(snap),
        record_count=sum(
            1 for r in (*snap.platforms, *snap.services) if team_id is None or r.team_id == team_id
        ),
        gaps=_gaps(snap, team_id, vulns),
        focus_expanded=focus_expanded,
        focus_page_sizes=list(FOCUS_PAGE_SIZES),
        focus_kind=focus_kind,
        focus_q=q,
        focus_rule=focus_rule,
        focus_exploited=focus_exploited,
        focus_exploited_count=len(exploited),
        focus_count=len(items),
        focus_row_count=len(rows),
        focus_page=pg,
        focus_groups=focus.groups(page_rows, totals),
        roadmap=support_roadmap.support_roadmap(
            snap, team_id=team_id, picked=roadmap_quarters, sort=roadmap_sort
        ),
        accepted_risk=panel,
        upgrade_platform_count=due_platforms,
        upgrade_service_count=sum(
            1
            for x in snap.services
            if (team_id is None or x.team_id == team_id)
            and upgrades.is_record_due(i for inst in x.instances for i in inst.installations)
        ),
    )


def _cves(vulns: vulnerabilities.Stored, item: FocusItem) -> CveCounts:
    """A record's own software only: a service's instances, a platform's own layers."""
    where = (
        vulnerabilities.for_service(item.item_id, item.display_name)
        if item.item_type == "service"
        else vulnerabilities.for_platform(item.item_id, item.display_name)
    )
    return vulnerabilities.counts(vulns, where)


def _exploited(c: CveCounts | None) -> bool:
    return c is not None and c.status == "counted" and c.exploited > 0


def _fold_values(cves: dict[tuple[str, str], CveCounts]) -> dict[str, Hashable]:
    """Platforms fold only when their CVEs column reads the same (D-57's every column)."""
    return {
        record_id: (c.status, c.in_range, c.exploited, c.cant_tell, c.not_checked, c.not_read)
        for (kind, record_id), c in cves.items()
        if kind == "platform"
    }


def _with_cves(r: FocusRow, cves: dict[tuple[str, str], CveCounts]) -> FocusRow:
    """A folded row shows its first platform's counts: folded platforms share versions."""
    c = cves.get((r.item_type, r.item_id))
    return r.model_copy(update={"cves": c}) if c else r


def _gaps(
    snap: ReportSnapshot, team_id: str | None, vulns: vulnerabilities.Stored | None
) -> DataGaps:
    g = gaps.gap_counts(snap, team_id=team_id)
    if vulns is None:
        return g
    if team_id is None:
        n = vulnerabilities.not_checked_count(vulns)
    else:
        n = vulnerabilities.not_checked_count(
            vulns,
            services={s.service_id for s in snap.services if s.team_id == team_id},
            platforms={p.platform_id for p in snap.platforms if p.team_id == team_id},
        )
    return g.model_copy(update={"vulnerabilities_not_checked": n})
