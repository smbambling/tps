"""Evaluate inventory against evidence on one assessment date → `ReportSnapshot` (pure).

Every band, status and sort key comes from `domain.policy`. A platform's risk uses
only its own installations; service installations are evaluated per instance.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime

from tps.domain import jira, policy
from tps.schemas.common import (
    CurrencyBand,
    EvidenceValidity,
    JiraWorkType,
    LifecycleStatus,
    SupportEndRule,
    SupportEndsBand,
    WorkFilter,
)
from tps.schemas.evidence import JiraTicket, LifecycleEvidence, ReleaseCurrencyEvidence
from tps.schemas.inventory import (
    UNASSIGNED_TEAM_ID,
    Platform,
    Service,
    SoftwareInstallation,
    SoftwareProduct,
    Team,
)
from tps.schemas.snapshot import (
    EvaluatedInstallation,
    EvaluatedInstance,
    EvaluatedPlatform,
    EvaluatedService,
    InstallationKind,
    ReportSnapshot,
    SnapshotProduct,
    SnapshotTeam,
)

UNASSIGNED_TEAM_NAME = "Unassigned"


@dataclass(frozen=True)
class EvidenceIndex:
    """Normalized evidence (filled by providers in M5)."""

    lifecycle: Mapping[str, Sequence[LifecycleEvidence]] = field(default_factory=dict)
    releases: Mapping[tuple[str, str], ReleaseCurrencyEvidence] = field(default_factory=dict)
    minor_release_dates: Mapping[str, Mapping[tuple[int, int], date]] = field(default_factory=dict)


def _bare(version: str) -> str:
    v = version.strip()
    return v[1:] if v[:1] in {"v", "V"} else v


def match_lifecycle(
    evidences: Iterable[LifecycleEvidence], version: str | None
) -> LifecycleEvidence | None:
    """Longest `version_line` that equals the version or is a dotted prefix of it."""
    if not version:
        return None
    v = _bare(version)
    best: LifecycleEvidence | None = None
    for ev in evidences:
        line = _bare(ev.version_line)
        if not line:
            continue
        if v == line or v.startswith((f"{line}.", f"{line}+", f"{line}-")):
            if best is None or len(line) > len(_bare(best.version_line)):
                best = ev
    return best


def evaluate_installation(
    *,
    installation_id: str,
    product_id: str,
    product_name: str,
    version: str | None,
    provenance: str,
    validity: EvidenceValidity,
    is_os_layer: bool,
    recorded_phase: LifecycleStatus | None,
    evidence: EvidenceIndex,
    assessment_date: date,
    kind: InstallationKind = "software",
    parent_installation_id: str | None = None,
    owner_chart_installation_id: str | None = None,
) -> EvaluatedInstallation:
    stale = validity == EvidenceValidity.STALE_CHART_CONTEXT
    lc = match_lifecycle(evidence.lifecycle.get(product_id, ()), version)
    vendor_date = lc.support_end_date if lc else None

    end_date: date | None
    rule: SupportEndRule | None
    if policy.is_k3s_rke2(product_id) and version:
        end_date, rule = policy.k3s_rke2_support_end(
            vendor_date=vendor_date,
            version=version,
            minor_release_dates=evidence.minor_release_dates.get(product_id, {}),
        )
    else:
        end_date, rule = vendor_date, (SupportEndRule.VENDOR if vendor_date else None)
    if stale:
        end_date, rule = None, None

    status = policy.lifecycle_status(
        assessment_date=assessment_date,
        support_end_date=end_date,
        phase=lc.phase if lc else None,
        is_supported=lc.is_supported if lc else None,
        recorded_phase=recorded_phase,
        evidence_validity=validity,
    )
    band = policy.support_ends_band(
        assessment_date=assessment_date, support_end_date=end_date, evidence_validity=validity
    )
    complete = policy.is_complete_version(product_id, version)
    rel = evidence.releases.get((product_id, version)) if version else None
    currency = policy.currency_band(
        update_available=rel.update_available if rel else None,
        evidence_validity=validity,
        version_complete=complete,
    )
    return EvaluatedInstallation(
        installation_id=installation_id,
        kind=kind,
        parent_installation_id=parent_installation_id,
        product_id=product_id,
        product_display_name=product_name,
        recorded_version=version,
        version_complete=complete,
        provenance=provenance,
        evidence_validity=validity,
        owner_chart_installation_id=owner_chart_installation_id,
        is_os_layer=is_os_layer,
        lifecycle_status=status,
        lifecycle_provider=lc.provider_name if lc else None,
        support_ends_band=band,
        support_end_date=end_date,
        support_end_rule=rule,
        currency_band=currency,
        update_to=rel.latest_version if rel and currency == CurrencyBand.AMBER else None,
        sort_key=policy.installation_sort_key(
            lifecycle_status=status,
            is_os_layer=is_os_layer,
            support_end_date=end_date,
            currency_band=currency,
            name=f"{product_name} {version or ''}",
        ),
    )


def summarize_risk(installations: Sequence[EvaluatedInstallation], *, name: str) -> dict:
    """RiskSummary fields for an owner from its own installations only."""
    dates = [i.support_end_date for i in installations if i.support_end_date is not None]
    return {
        "lifecycle_status": policy.most_urgent_lifecycle(i.lifecycle_status for i in installations),
        "support_ends_band": policy.worst_support_ends_band(
            i.support_ends_band for i in installations
        ),
        "earliest_support_end_date": min(dates, default=None),
        "has_confirmed_update": any(i.currency_band == CurrencyBand.AMBER for i in installations),
        "unknown_evidence_count": sum(
            1 for i in installations if i.support_ends_band == SupportEndsBand.GRAY
        ),
        "sort_key": policy.platform_sort_key((i.sort_key for i in installations), name=name),
    }


class _Ctx:
    def __init__(
        self, products: Sequence[SoftwareProduct], evidence: EvidenceIndex, assessment_date: date
    ) -> None:
        self.names = {p.product_id: p.display_name for p in products}
        self.evidence = evidence
        self.assessment_date = assessment_date

    def name(self, product_id: str) -> str:
        return self.names.get(product_id, product_id)

    def installation(self, inst: SoftwareInstallation) -> list[EvaluatedInstallation]:
        """The installation followed by its runtime dependencies (same evidence validity)."""
        out = [
            evaluate_installation(
                installation_id=inst.installation_id,
                product_id=inst.product_id,
                product_name=self.name(inst.product_id),
                version=inst.recorded_version,
                provenance=inst.provenance,
                validity=inst.evidence_validity,
                is_os_layer=inst.is_os_layer,
                recorded_phase=inst.recorded_lifecycle_phase,
                evidence=self.evidence,
                assessment_date=self.assessment_date,
                owner_chart_installation_id=inst.owner_chart_installation_id,
            )
        ]
        for dep in inst.runtime_dependencies:
            out.append(
                evaluate_installation(
                    installation_id=dep.dependency_id,
                    product_id=dep.product_id,
                    product_name=self.name(dep.product_id),
                    version=dep.recorded_version,
                    provenance=dep.provenance,
                    validity=inst.evidence_validity,
                    is_os_layer=False,
                    recorded_phase=dep.recorded_lifecycle_phase,
                    evidence=self.evidence,
                    assessment_date=self.assessment_date,
                    kind="runtime_dependency",
                    parent_installation_id=inst.installation_id,
                )
            )
        return out

    def installations(self, items: Iterable[SoftwareInstallation]) -> list[EvaluatedInstallation]:
        return [e for inst in items for e in self.installation(inst)]


def _team_name(team_id: str, teams: Mapping[str, str]) -> str:
    if team_id == UNASSIGNED_TEAM_ID:
        return UNASSIGNED_TEAM_NAME
    return teams.get(team_id, team_id)


def evaluate_platform(p: Platform, ctx: _Ctx, teams: Mapping[str, str]) -> EvaluatedPlatform:
    installations = ctx.installations(p.installations)
    return EvaluatedPlatform(
        platform_id=p.platform_id,
        display_name=p.display_name,
        category=p.category,
        platform_model=p.platform_model,
        expandable=p.platform_model == "layered",
        team_id=p.team_id,
        team_name=_team_name(p.team_id, teams),
        jira_component=p.jira_component,
        installations=installations,
        assessment=p.assessment,
        **summarize_risk(installations, name=p.display_name),
    )


def evaluate_service(
    s: Service, ctx: _Ctx, teams: Mapping[str, str], platform_names: Mapping[str, str]
) -> EvaluatedService:
    profiles = {p.profile_id: p for p in s.component_profiles}
    users: dict[str, list[str]] = {}
    for i in s.instances:
        users.setdefault(i.component_profile_id, []).append(i.instance_id)

    instances = []
    for i in s.instances:
        profile = profiles.get(i.component_profile_id)
        installations = ctx.installations(profile.installations if profile else ())
        for chart in i.chart_installations:
            installations.append(
                evaluate_installation(
                    installation_id=chart.chart_installation_id,
                    product_id=chart.product_id,
                    product_name=ctx.name(chart.product_id),
                    version=chart.chart_version,
                    provenance="manual",
                    validity=EvidenceValidity.UNVERIFIED,
                    is_os_layer=False,
                    recorded_phase=None,
                    evidence=ctx.evidence,
                    assessment_date=ctx.assessment_date,
                    kind="chart",
                )
            )
        instances.append(
            EvaluatedInstance(
                instance_id=i.instance_id,
                display_name=i.display_name,
                hosting_platform_id=i.hosting_platform_id,
                hosting_platform_name=platform_names.get(
                    i.hosting_platform_id, i.hosting_platform_id
                ),
                environments=i.environments,
                component_profile_id=i.component_profile_id,
                profile_shared_with=[
                    x for x in users[i.component_profile_id] if x != i.instance_id
                ],
                installations=installations,
                **summarize_risk(installations, name=i.display_name),
            )
        )
    every = [inst for i in instances for inst in i.installations]
    return EvaluatedService(
        service_id=s.service_id,
        display_name=s.display_name,
        team_id=s.team_id,
        team_name=_team_name(s.team_id, teams),
        jira_component=s.jira_component,
        instances=instances,
        assessment=s.assessment,
        **summarize_risk(every, name=s.display_name),
    )


# --- Jira ---

_WORK_FILTERS: dict[WorkFilter, frozenset[JiraWorkType | None] | None] = {
    WorkFilter.ALL: None,
    WorkFilter.FEATURE: frozenset({JiraWorkType.FEATURE}),
    WorkFilter.MAINTENANCE: frozenset({JiraWorkType.MAINTENANCE}),
    WorkFilter.UNPLANNED: frozenset({JiraWorkType.UNPLANNED}),
    WorkFilter.MAINTENANCE_UNPLANNED: frozenset({JiraWorkType.MAINTENANCE, JiraWorkType.UNPLANNED}),
}


def component_map(platforms: Sequence[Platform], services: Sequence[Service]) -> jira.ComponentMap:
    return jira.ComponentMap(
        services={s.jira_component: s.service_id for s in services if s.jira_component},
        platforms={p.jira_component: p.platform_id for p in platforms if p.jira_component},
        instances=[
            jira.InstanceRef(i.instance_id, s.service_id, i.hosting_platform_id)
            for s in services
            for i in s.instances
        ],
    )


def work_summaries(tickets: Sequence[JiraTicket], cmap: jira.ComponentMap) -> dict:
    deduped = jira.dedupe_tickets(tickets)
    out = {}
    for wf, types in _WORK_FILTERS.items():
        subset = deduped if types is None else [t for t in deduped if t.work_type in types]
        summaries = jira.summarize(subset, cmap)
        out[wf] = [summaries[b] for b in sorted(summaries)]
    return out


# --- Snapshot ---


def build_snapshot(
    *,
    snapshot_id: str,
    assessment_date: date,
    generated_at: datetime,
    teams: Sequence[Team],
    products: Sequence[SoftwareProduct],
    platforms: Sequence[Platform],
    services: Sequence[Service],
    evidence: EvidenceIndex | None = None,
    tickets: Sequence[JiraTicket] = (),
) -> ReportSnapshot:
    ctx = _Ctx(products, evidence or EvidenceIndex(), assessment_date)
    team_names = {t.team_id: t.display_name for t in teams}
    platform_names = {p.platform_id: p.display_name for p in platforms}
    evaluated_platforms = sorted(
        (evaluate_platform(p, ctx, team_names) for p in platforms), key=lambda p: p.sort_key
    )
    evaluated_services = sorted(
        (evaluate_service(s, ctx, team_names, platform_names) for s in services),
        key=lambda s: s.sort_key,
    )
    return ReportSnapshot(
        snapshot_id=snapshot_id,
        assessment_date=assessment_date,
        generated_at=generated_at,
        teams=[
            *(SnapshotTeam(team_id=t.team_id, display_name=t.display_name) for t in teams),
            SnapshotTeam(team_id=UNASSIGNED_TEAM_ID, display_name=UNASSIGNED_TEAM_NAME),
        ],
        products=[
            SnapshotProduct(
                product_id=p.product_id, display_name=p.display_name, package_type=p.package_type
            )
            for p in products
        ],
        platforms=evaluated_platforms,
        services=evaluated_services,
        work_summaries=work_summaries(tickets, component_map(platforms, services)),
    )
