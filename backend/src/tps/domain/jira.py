"""Jira ticket deduplication and attribution (D-10, D-14, docs/JIRA.md).

Facts only: ticket counts, work-type mix, drivers, participants. Each ticket and
each participant counts once per boundary. A ticket tagged with the service
component and its host platform's component is attributed to that instance;
otherwise it stays shared at the service level and is never multiplied.
"""

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from tps.domain.changes import diff
from tps.schemas.changesets import ChangePreview, ImpactWarning
from tps.schemas.common import JiraWorkType
from tps.schemas.evidence import JiraTicket, JiraWorkSummary
from tps.schemas.jira import (
    JiraCsvParse,
    JiraFileReport,
    JiraImportReport,
    UnattributedTicket,
    UnknownDriver,
)

Boundary = tuple[str, str]  # (boundary_type, boundary_id)


@dataclass(frozen=True)
class InstanceRef:
    instance_id: str
    service_id: str
    hosting_platform_id: str


@dataclass(frozen=True)
class ComponentMap:
    services: Mapping[str, str]  # Jira component -> service_id
    platforms: Mapping[str, str]  # Jira component -> platform_id
    instances: Sequence[InstanceRef] = ()


@dataclass(frozen=True)
class Attribution:
    key: str
    service_ids: frozenset[str]
    platform_ids: frozenset[str]
    instance_ids: frozenset[str]
    shared_service_ids: frozenset[str]  # service credit with no single instance

    @property
    def is_attributed(self) -> bool:
        return bool(self.service_ids or self.platform_ids)


def _norm(component: str) -> str:
    return component.strip().casefold()


def dedupe_tickets(tickets: Iterable[JiraTicket]) -> list[JiraTicket]:
    """Upsert by issue key: the last occurrence wins, first-seen order is kept."""
    by_key: dict[str, JiraTicket] = {}
    for t in tickets:
        by_key[t.key.strip().upper()] = t
    return list(by_key.values())


def participants(ticket: JiraTicket) -> set[str]:
    """Assignee + Implementors, deduplicated within the ticket."""
    people = [ticket.assignee, *ticket.implementors]
    return {p.strip() for p in people if p and p.strip()}


def attribute(ticket: JiraTicket, cmap: ComponentMap) -> Attribution:
    services = {_norm(k): v for k, v in cmap.services.items()}
    platforms = {_norm(k): v for k, v in cmap.platforms.items()}
    comps = {_norm(c) for c in ticket.components}
    service_ids = frozenset(services[c] for c in comps if c in services)
    platform_ids = frozenset(platforms[c] for c in comps if c in platforms)

    instance_ids: set[str] = set()
    shared: set[str] = set()
    for sid in service_ids:
        matches = [
            i.instance_id
            for i in cmap.instances
            if i.service_id == sid and i.hosting_platform_id in platform_ids
        ]
        if len(matches) == 1:
            instance_ids.add(matches[0])
        else:  # none, or ambiguous (several instances on that platform)
            shared.add(sid)

    return Attribution(
        key=ticket.key,
        service_ids=service_ids,
        platform_ids=platform_ids,
        instance_ids=frozenset(instance_ids),
        shared_service_ids=frozenset(shared),
    )


def unattributable_keys(tickets: Iterable[JiraTicket], cmap: ComponentMap) -> list[str]:
    return [t.key for t in dedupe_tickets(tickets) if not attribute(t, cmap).is_attributed]


def _summary(
    boundary: Boundary, tickets: list[JiraTicket], shared_keys: set[str]
) -> JiraWorkSummary:
    work = Counter(t.work_type for t in tickets)
    drivers = Counter(d.strip() for t in tickets for d in set(t.drivers) if d.strip())
    people: set[str] = set[str]().union(*(participants(t) for t in tickets))
    return JiraWorkSummary(
        boundary_type=boundary[0],  # type: ignore[arg-type]
        boundary_id=boundary[1],
        ticket_count=len(tickets),
        feature_count=work[JiraWorkType.FEATURE],
        maintenance_count=work[JiraWorkType.MAINTENANCE],
        unplanned_count=work[JiraWorkType.UNPLANNED],
        unspecified_count=work[None],
        shared_ticket_count=sum(1 for t in tickets if t.key in shared_keys),
        participants=sorted(people, key=str.casefold),
        driver_counts=dict(sorted(drivers.items())),
    )


def summarize(tickets: Iterable[JiraTicket], cmap: ComponentMap) -> dict[Boundary, JiraWorkSummary]:
    """One summary per service, instance, and platform that has tickets.

    A service's summary counts every ticket for the service once; its
    `shared_ticket_count` is the part not attributed to a single instance.
    Instance summaries hold only their own tickets.
    """
    grouped: dict[Boundary, list[JiraTicket]] = {}
    shared_keys: dict[Boundary, set[str]] = {}
    for t in dedupe_tickets(tickets):
        a = attribute(t, cmap)
        for sid in a.service_ids:
            grouped.setdefault(("service", sid), []).append(t)
        for sid in a.shared_service_ids:
            shared_keys.setdefault(("service", sid), set()).add(t.key)
        for iid in a.instance_ids:
            grouped.setdefault(("instance", iid), []).append(t)
        for pid in a.platform_ids:
            grouped.setdefault(("platform", pid), []).append(t)
    return {b: _summary(b, ts, shared_keys.get(b, set())) for b, ts in grouped.items()}


# --- Import report and the Drivers list (D-26, O-5) ---

DEFAULT_DRIVERS: tuple[str, ...] = (
    "Lifecycle/EOL",
    "Security",
    "Incident",
    "Upgrade",
    "Automation",
    "Documentation",
    "Request",
    "Compliance/Audit",
    "Observability",
    "Tech debt",
    "Performance/Scaling",
)


def normalize_drivers(values: Iterable[str]) -> list[str]:
    """Trimmed, non-empty values in their given order (duplicates are kept for the preview)."""
    return [" ".join(v.split()) for v in values if v.strip()]


def unattributed(tickets: Iterable[JiraTicket], cmap: ComponentMap) -> list[UnattributedTicket]:
    """Tickets no service or platform component matches; they stay stored (an inventory
    change can attribute them later) but count nowhere."""
    out: list[UnattributedTicket] = []
    for t in dedupe_tickets(tickets):
        if attribute(t, cmap).is_attributed:
            continue
        out.append(
            UnattributedTicket(
                key=t.key,
                components=list(t.components),
                reason="no_matching_component" if t.components else "no_components",
            )
        )
    return sorted(out, key=lambda u: u.key)


def unknown_drivers(tickets: Iterable[JiraTicket], drivers: Iterable[str]) -> list[UnknownDriver]:
    """Driver values not in the list (case-insensitive), with their ticket counts."""
    known = {d.casefold() for d in drivers}
    counts: Counter[str] = Counter()
    spelling: dict[str, str] = {}
    for t in dedupe_tickets(tickets):
        for d in {d.strip().casefold(): d.strip() for d in t.drivers if d.strip()}.values():
            if d.casefold() not in known:
                spelling.setdefault(d.casefold(), d)
                counts[d.casefold()] += 1
    return [
        UnknownDriver(value=spelling[k], ticket_count=n)
        for k, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    ]


def import_report(
    *,
    files: Sequence[tuple[str, JiraCsvParse]],
    existing: Mapping[str, JiraTicket],
    cmap: ComponentMap,
    drivers: Sequence[str],
) -> JiraImportReport:
    """What importing these files together would do: tickets combined across files (the
    last file's row wins), upserted by key against `existing` (keyed by upper-case key)."""
    tickets = combined_tickets(p for _, p in files)
    new = updated = unchanged = 0
    for t in tickets:
        old = existing.get(t.key.upper())
        if old is None:
            new += 1
        elif old.model_dump() == t.model_dump():
            unchanged += 1
        else:
            updated += 1
    return JiraImportReport(
        files=[
            JiraFileReport(
                filename=name,
                row_count=p.row_count,
                ticket_count=len(p.tickets),
                file_errors=p.file_errors,
                issues=p.issues,
            )
            for name, p in files
        ],
        row_count=sum(p.row_count for _, p in files),
        ticket_count=len(tickets),
        new_count=new,
        updated_count=updated,
        unchanged_count=unchanged,
        unattributed=unattributed(tickets, cmap),
        unknown_drivers=unknown_drivers(tickets, drivers),
    )


def combined_tickets(parsed: Iterable[JiraCsvParse]) -> list[JiraTicket]:
    """Every file's tickets once by key; a later file's row wins (as within one file)."""
    return dedupe_tickets(t for p in parsed for t in p.tickets)


def drivers_preview(
    *,
    current: Sequence[str],
    proposed: Sequence[str],
    base_revision: int,
    tickets: Sequence[JiraTicket],
) -> ChangePreview:
    """Diff + impacts for a Drivers list edit. Values are data, not code (O-5): unknown
    ticket values are warned about, never rejected."""
    values = normalize_drivers(proposed)
    impacts: list[ImpactWarning] = []
    folded = Counter(v.casefold() for v in values)
    dupes = sorted({v for v in values if folded[v.casefold()] > 1}, key=str.casefold)
    if dupes:
        impacts.append(
            ImpactWarning(
                code="duplicate_driver",
                severity="blocking",
                message="Each driver value may appear once (case-insensitive).",
                affected_ids=dupes,
            )
        )
    in_use = {u.value.casefold(): u for u in unknown_drivers(tickets, ())}
    keep = {v.casefold() for v in values}
    for removed in [v for v in current if v.casefold() not in keep]:
        used = in_use.get(removed.casefold())
        if used:
            impacts.append(
                ImpactWarning(
                    code="driver_in_use",
                    severity="warning",
                    message=(
                        f"{used.ticket_count} stored tickets use “{removed}”; "
                        "they will show it as unrecognized."
                    ),
                    affected_ids=[removed],
                )
            )
    missing = unknown_drivers(tickets, values)
    if missing:
        impacts.append(
            ImpactWarning(
                code="unknown_driver_values",
                severity="warning",
                message="Stored tickets use values that are not in the list.",
                affected_ids=[f"{m.value} ({m.ticket_count})" for m in missing],
            )
        )
    return ChangePreview(
        target_type="jira_drivers",
        target_id="jira_drivers",
        base_revision=base_revision,
        diffs=diff({"values": list(current)}, {"values": values}),
        impacts=impacts,
    )
