"""Jira ticket deduplication and attribution (D-10, D-14, docs/JIRA.md).

Facts only: ticket counts, work-type mix, drivers, participants. Each ticket and
each participant counts once per boundary. A ticket tagged with the service
component and its host platform's component is attributed to that instance;
otherwise it stays shared at the service level and is never multiplied.
"""

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from tps.schemas.common import JiraWorkType
from tps.schemas.evidence import JiraTicket, JiraWorkSummary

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
    people = set().union(*(participants(t) for t in tickets)) if tickets else set()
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
