"""Plain-model builders for snapshot/report tests (no DB)."""

from datetime import UTC, date, datetime

from tps.domain.evaluate import EvidenceIndex, build_snapshot
from tps.schemas.common import AuditMeta
from tps.schemas.evidence import JiraTicket, LifecycleEvidence, ReleaseCurrencyEvidence
from tps.schemas.inventory import Platform, Service, SoftwareProduct, Team

TODAY = date(2026, 6, 1)
NOW = datetime(2026, 6, 1, 12, tzinfo=UTC)
META = AuditMeta(revision=1, created_by="u", created_at=NOW, updated_by="u", updated_at=NOW)


def team(tid: str, name: str) -> Team:
    return Team(team_id=tid, display_name=name, meta=META)


def product(pid: str, name: str, package_type: str = "software") -> SoftwareProduct:
    return SoftwareProduct(
        product_id=pid, display_name=name, purpose="x", package_type=package_type, meta=META
    )


def platform(pid: str, installations=(), *, model="layered", team_id="ops", jira=None) -> Platform:
    return Platform(
        platform_id=pid,
        display_name=pid.upper(),
        category="vm",
        platform_model=model,
        team_id=team_id,
        jira_component=jira,
        installations=list(installations),
        meta=META,
    )


def inst(iid: str, pid: str, version: str | None, **kw) -> dict:
    return {"installation_id": iid, "product_id": pid, "recorded_version": version, **kw}


def service(sid: str, profiles: dict, instances: list[tuple], *, team_id="ops", jira=None):
    """profiles: {profile_id: [installations]}; instances: (id, platform, profile[, charts])."""
    return Service(
        service_id=sid,
        display_name=sid.upper(),
        team_id=team_id,
        jira_component=jira,
        component_profiles=[
            {"profile_id": p, "display_name": p, "installations": i} for p, i in profiles.items()
        ],
        instances=[
            {
                "instance_id": i[0],
                "display_name": i[0].upper(),
                "hosting_platform_id": i[1],
                "component_profile_id": i[2],
                "chart_installations": i[3] if len(i) > 3 else [],
            }
            for i in instances
        ],
        meta=META,
    )


def lifecycle(pid: str, line: str, end: date | None = None, **kw) -> LifecycleEvidence:
    return LifecycleEvidence(
        product_id=pid,
        version_line=line,
        support_end_date=end,
        provider_name="endoflife.date",
        retrieved_at=NOW,
        **kw,
    )


def release(pid: str, version: str, latest: str, update: bool) -> ReleaseCurrencyEvidence:
    return ReleaseCurrencyEvidence(
        product_id=pid,
        recorded_version=version,
        comparison_scope="same-line",
        latest_version=latest,
        update_available=update,
        provider_name="github",
        retrieved_at=NOW,
    )


def ticket(key: str, components, work_type=None, assignee=None, implementors=()) -> JiraTicket:
    return JiraTicket(
        key=key,
        components=list(components),
        work_type=work_type,
        assignee=assignee,
        implementors=list(implementors),
    )


PRODUCTS = [
    product("rhel", "RHEL"),
    product("k3s", "K3s"),
    product("postgresql", "PostgreSQL"),
    product("nginx", "nginx"),
    product("openjdk", "OpenJDK"),
    product("ingress-nginx", "ingress-nginx", "helm-chart"),
]


def snap(platforms=(), services=(), evidence=None, tickets=(), teams=None):
    return build_snapshot(
        snapshot_id="s1",
        assessment_date=TODAY,
        generated_at=NOW,
        teams=teams if teams is not None else [team("ops", "Ops"), team("net", "Network")],
        products=PRODUCTS,
        platforms=list(platforms),
        services=list(services),
        evidence=evidence or EvidenceIndex(),
        tickets=list(tickets),
    )
