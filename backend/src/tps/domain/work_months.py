"""Completed work by month (D-46; on the Completed work page since D-53): pure.

The last 12 calendar months up to the assessment date, each ticket once, with the
unplanned share of each three-month group. Counts only (D-14).
"""

from collections.abc import Sequence
from datetime import date
from typing import Literal

from tps.domain import policy
from tps.schemas.common import JiraWorkType
from tps.schemas.report import WorkByMonth, WorkMixEntry, WorkMonth, WorkQuarter
from tps.schemas.snapshot import ReportSnapshot, SnapshotTicket

WORK_MONTHS = 12
QUARTER_MONTHS = 3


def window(on: date) -> tuple[date, date]:
    """First days of the first and last month: the assessment month and the 11 before."""
    last = on.replace(day=1)
    return policy.add_calendar_months(last, 1 - WORK_MONTHS), last


def tickets_in_window(
    snap: ReportSnapshot, *, service_ids: set[str], platform_ids: set[str]
) -> list[SnapshotTicket]:
    """Each ticket once, resolved in the window up to the assessment date, attributed to
    any of the given records."""
    first, _ = window(snap.assessment_date)
    return [
        t
        for t in snap.tickets
        if t.resolved_on is not None
        and first <= t.resolved_on <= snap.assessment_date
        and (service_ids.intersection(t.service_ids) or platform_ids.intersection(t.platform_ids))
    ]


def _mix(tickets: Sequence[SnapshotTicket]) -> list[WorkMixEntry]:
    total = len(tickets)
    counts: list[tuple[JiraWorkType | Literal["unspecified"], int]] = [
        (JiraWorkType.FEATURE, sum(1 for t in tickets if t.work_type == JiraWorkType.FEATURE)),
        (
            JiraWorkType.MAINTENANCE,
            sum(1 for t in tickets if t.work_type == JiraWorkType.MAINTENANCE),
        ),
        (JiraWorkType.UNPLANNED, sum(1 for t in tickets if t.work_type == JiraWorkType.UNPLANNED)),
        ("unspecified", sum(1 for t in tickets if t.work_type is None)),
    ]
    return [
        WorkMixEntry(work_type=wt, count=n, percent=round(100 * n / total) if total else 0)
        for wt, n in counts
    ]


def by_month(tickets: Sequence[SnapshotTicket], on: date) -> WorkByMonth:
    first, last = window(on)
    starts = [policy.add_calendar_months(first, n) for n in range(WORK_MONTHS)]
    by_month: dict[date, list[SnapshotTicket]] = {m: [] for m in starts}
    for t in tickets:
        assert t.resolved_on is not None  # tickets_in_window keeps dated tickets only
        by_month[t.resolved_on.replace(day=1)].append(t)
    months = [
        WorkMonth(month=m, ticket_count=len(ts), work_mix=_mix(ts)) for m, ts in by_month.items()
    ]
    quarters: list[WorkQuarter] = []
    for q in range(0, WORK_MONTHS, QUARTER_MONTHS):
        group = months[q : q + QUARTER_MONTHS]
        total = sum(m.ticket_count for m in group)
        unplanned = sum(
            e.count for m in group for e in m.work_mix if e.work_type == JiraWorkType.UNPLANNED
        )
        quarters.append(
            WorkQuarter(
                first_month=group[0].month,
                last_month=group[-1].month,
                ticket_count=total,
                unplanned_count=unplanned,
                unplanned_percent=round(100 * unplanned / total) if total else 0,
            )
        )
    return WorkByMonth(
        first_month=first,
        last_month=last,
        ticket_count=len(tickets),
        months=months,
        quarters=quarters,
    )


def latest_groups(tickets: Sequence[SnapshotTicket], on: date) -> tuple[WorkQuarter, WorkQuarter]:
    """The window's last three-month group and the one before it (Summary's Unplanned work
    and By team, D-53): the same groups Completed work by month shows."""
    quarters = by_month(tickets, on).quarters
    return quarters[-1], quarters[-2]
