"""Plain-model builders for snapshot/report tests (no DB)."""

from datetime import UTC, date, datetime

from tps.domain.evaluate import EvidenceIndex, build_snapshot
from tps.schemas.common import AuditMeta
from tps.schemas.evidence import JiraTicket, LifecycleEvidence, ReleaseEvidence
from tps.schemas.inventory import Platform, Service, SoftwareProduct, Team

TODAY = date(2026, 6, 1)
NOW = datetime(2026, 6, 1, 12, tzinfo=UTC)
META = AuditMeta(
    revision=1, created_by="u", created_at=NOW, updated_by="u", updated_at=NOW
)


def team(tid: str, name: str) -> Team:
    return Team(team_id=tid, display_name=name, meta=META)


def product(
    pid: str, name: str, package_type: str = "software", **kw
) -> SoftwareProduct:
    return SoftwareProduct(
        product_id=pid,
        display_name=name,
        purpose="x",
        package_type=package_type,
        meta=META,
        **kw,
    )


def platform(
    pid: str,
    installations=(),
    *,
    model="layered",
    team_id="ops",
    jira=None,
    category="vm",
    **kw,
) -> Platform:
    return Platform(
        platform_id=pid,
        display_name=pid.upper(),
        category=category,
        platform_model=model,
        team_id=team_id,
        jira_component=jira,
        installations=list(installations),
        meta=META,
        **kw,
    )


def inst(iid: str, pid: str, version: str | None, **kw) -> dict:
    return {
        "installation_id": iid,
        "product_id": pid,
        "recorded_version": version,
        **kw,
    }


def service(
    sid: str,
    profiles: dict,
    instances: list[tuple],
    *,
    team_id="ops",
    jira=None,
    images: dict | None = None,
    **kw,
):
    """profiles: {profile_id: [installations]}; instances: (id, platform, profile[, charts]).
    An instance's charts are recorded on its profile (D-42). images: {profile_id: (image
    product, tag[, digest])}, the build each set runs (D-73) as its one container `app`, or
    {profile_id: [(container, image product, tag[, digest]), …]} (D-74)."""
    charts: dict[str, list] = {}
    for i in instances:
        charts.setdefault(i[2], []).extend(i[3] if len(i) > 3 else [])
    return Service(
        service_id=sid,
        display_name=sid.upper(),
        team_id=team_id,
        jira_component=jira,
        component_profiles=[
            {
                "profile_id": p,
                "display_name": p,
                "installations": i,
                "chart_installations": charts.get(p, []),
                "containers": _containers(images.get(p) if images else None),
            }
            for p, i in profiles.items()
        ],
        instances=[
            {
                "instance_id": i[0],
                "display_name": i[0].upper(),
                "hosting_platform_id": i[1],
                "component_profile_id": i[2],
            }
            for i in instances
        ],
        meta=META,
        **kw,
    )


def _containers(spec) -> list[dict]:
    if not spec:
        return []
    if isinstance(spec, tuple):
        spec = [("app", *spec)]
    out = []
    for n, pid, tag, *digest in spec:  # D-86: an optional digest picks one copy
        image = {"product_id": pid, "tag": tag}
        if digest:
            image["digest"] = digest[0]
        out.append({"name": n, "image": image})
    return out


def lifecycle(pid: str, line: str, end: date | None = None, **kw) -> LifecycleEvidence:
    fields = {"support_end_date": end, "provider_name": "endoflife.date", **kw}
    return LifecycleEvidence(
        product_id=pid, version_line=line, retrieved_at=NOW, **fields
    )


def release(
    pid: str, version: str, released_on: date | None = None, **kw
) -> ReleaseEvidence:
    fields = {"provider_name": "GitHub releases", **kw}
    return ReleaseEvidence(
        product_id=pid,
        version=version,
        released_on=released_on,
        retrieved_at=NOW,
        **fields,
    )


def ticket(
    key: str, components, work_type=None, assignee=None, implementors=(), resolved=None
) -> JiraTicket:
    return JiraTicket(
        key=key,
        components=list(components),
        work_type=work_type,
        assignee=assignee,
        implementors=list(implementors),
        resolved_at=datetime(resolved.year, resolved.month, resolved.day, 9, tzinfo=UTC)
        if resolved
        else None,
    )


PRODUCTS = [
    product("rhel", "RHEL"),
    product("k3s", "K3s"),
    product("postgresql", "PostgreSQL"),
    product("nginx", "nginx", lifecycle_source="endoflife:nginx"),
    product("openjdk", "OpenJDK"),
    product("ingress-nginx", "ingress-nginx", "helm-chart"),
]


def snap(
    platforms=(), services=(), evidence=None, tickets=(), teams=None, products=None
):
    return build_snapshot(
        snapshot_id="s1",
        assessment_date=TODAY,
        generated_at=NOW,
        teams=teams
        if teams is not None
        else [team("ops", "Ops"), team("net", "Network")],
        products=products if products is not None else PRODUCTS,
        platforms=list(platforms),
        services=list(services),
        evidence=evidence or EvidenceIndex(),
        tickets=list(tickets),
    )
