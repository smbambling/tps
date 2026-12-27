"""Preview rules for inventory edits (D-4, D-12, SPEC §2): field diffs and impact warnings.

Pure: the service layer loads the current record and a `ChangeContext`, this module
decides what the change does and whether it may be saved.
"""

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, assert_never, cast

from tps.domain import environments, helm, policy, sources
from tps.domain.ids import unique_id
from tps.schemas.changesets import (
    ChangePreview,
    ChangeRequest,
    FieldDiff,
    ImpactWarning,
    SharedProfileChoice,
    TargetType,
)
from tps.schemas.inventory import (
    UNASSIGNED_TEAM_ID,
    ChartInstallation,
    ComponentProfile,
    PlatformDraft,
    ServiceDraft,
    SoftwareInstallation,
    SoftwareProductDraft,
    TeamDraft,
)

Draft = TeamDraft | SoftwareProductDraft | PlatformDraft | ServiceDraft

DRAFT_TYPES: dict[TargetType, type[Draft]] = {
    "team": TeamDraft,
    "software_product": SoftwareProductDraft,
    "platform": PlatformDraft,
    "service": ServiceDraft,
}
ID_FIELD: dict[TargetType, str] = {
    "team": "team_id",
    "software_product": "product_id",
    "platform": "platform_id",
    "service": "service_id",
}
# Fields that identify list items, so diff paths read `instances[irrd-sea-instance].x`.
ITEM_ID_KEYS = (
    "installation_id",
    "instance_id",
    "profile_id",
    "chart_installation_id",
    "dependency_id",
)
# Globally unique child IDs; the service supplies those owned by other records.
CHILD_KINDS = ("profile", "instance", "chart_installation")


@dataclass(frozen=True)
class ChangeContext:
    team_ids: frozenset[str] = frozenset()
    product_ids: frozenset[str] = frozenset()
    platform_ids: frozenset[str] = frozenset()
    # kind (CHILD_KINDS) -> IDs owned by records other than the target
    foreign_child_ids: Mapping[str, frozenset[str]] = field(
        default_factory=dict[str, frozenset[str]]
    )
    # platform_id -> instance IDs hosted on it (all services)
    hosted_instances: Mapping[str, Sequence[str]] = field(default_factory=dict[str, Sequence[str]])
    # product_id -> platform/service IDs that install it
    product_usage: Mapping[str, Sequence[str]] = field(default_factory=dict[str, Sequence[str]])
    # team_id -> platform/service IDs assigned to it
    team_usage: Mapping[str, Sequence[str]] = field(default_factory=dict[str, Sequence[str]])
    # a record with the target ID already exists (only meaningful for a create)
    target_exists: bool = False
    # the Environments list (D-43); None skips the check
    environments: frozenset[str] | None = None
    # helm-chart product_id -> catalog repository and chart name (chart context, D-27)
    chart_sources: Mapping[str, helm.ChartSource] = field(
        default_factory=dict[str, helm.ChartSource]
    )


@dataclass(frozen=True)
class Evaluation:
    preview: ChangePreview
    effective: Draft | None  # what save writes; None for a removal


# --- Diffs ---


def _is_empty(value: Any) -> bool:
    return value is None or value == [] or value == {}


def _item_key(items: list[Any]) -> str | None:
    if not items or not all(isinstance(i, dict) for i in items):
        return None
    for key in ITEM_ID_KEYS:
        if all(key in i for i in items):
            return key
    return None


def diff(old: Any, new: Any, path: str = "") -> list[FieldDiff]:
    """Recursive field diff of plain JSON values (dicts from `model_dump(mode="json")`)."""
    out: list[FieldDiff] = []
    if isinstance(old, dict) and isinstance(new, dict):
        old = cast(dict[str, Any], old)
        new = cast(dict[str, Any], new)
        for key in list(old) + [k for k in new if k not in old]:
            sub = f"{path}.{key}" if path else key
            if key not in new:
                if not _is_empty(old[key]):
                    out.append(FieldDiff(path=sub, change_type="removed", old_value=old[key]))
            elif key not in old:
                if not _is_empty(new[key]):
                    out.append(FieldDiff(path=sub, change_type="added", new_value=new[key]))
            else:
                out.extend(diff(old[key], new[key], sub))
        return out
    if isinstance(old, list) and isinstance(new, list):
        old = cast(list[dict[str, Any]], old)
        new = cast(list[dict[str, Any]], new)
        key = _item_key([*old, *new])
        if key is not None:
            old_by = {i[key]: i for i in old}
            new_by = {i[key]: i for i in new}
            for item_id in list(old_by) + [k for k in new_by if k not in old_by]:
                sub = f"{path}[{item_id}]"
                if item_id not in new_by:
                    out.append(
                        FieldDiff(path=sub, change_type="removed", old_value=old_by[item_id])
                    )
                elif item_id not in old_by:
                    out.append(FieldDiff(path=sub, change_type="added", new_value=new_by[item_id]))
                else:
                    out.extend(diff(old_by[item_id], new_by[item_id], sub))
            return out
    if old == new:
        return []
    return [FieldDiff(path=path, change_type="modified", old_value=old, new_value=new)]


def _dump(draft: Draft | None) -> dict[str, Any]:
    return {} if draft is None else draft.model_dump(mode="json", exclude={"meta"})


# --- Shared component profiles (D-12) ---


def _profile_users(service: ServiceDraft) -> dict[str, list[str]]:
    users: dict[str, list[str]] = {}
    for inst in service.instances:
        users.setdefault(inst.component_profile_id, []).append(inst.instance_id)
    return users


def changed_shared_profiles(current: ServiceDraft, proposed: ServiceDraft) -> dict[str, list[str]]:
    """Profiles still shared by 2+ of their saved instances in the proposal whose software
    or Helm charts the proposal changes (charts belong to the set, D-42). An instance the
    proposal moves to another set (split off, or Same software as) no longer counts: the
    edit reaches only the instances that keep the set, so one left needs no choice."""
    saved_users = _profile_users(current)
    proposed_users = _profile_users(proposed)
    new_profiles = {p.profile_id: p for p in proposed.component_profiles}
    out: dict[str, list[str]] = {}
    for prof in current.component_profiles:
        staying = set(proposed_users.get(prof.profile_id, []))
        instances = [i for i in saved_users.get(prof.profile_id, []) if i in staying]
        new = new_profiles.get(prof.profile_id)
        if len(instances) < 2 or new is None:
            continue
        if _dump_installations(prof.installations) != _dump_installations(
            new.installations
        ) or _dump_charts(prof.chart_installations) != _dump_charts(new.chart_installations):
            out[prof.profile_id] = instances
    return out


def _dump_installations(items: Iterable[SoftwareInstallation]) -> list[dict[str, Any]]:
    return [i.model_dump(mode="json") for i in items]


def _dump_charts(items: Iterable[ChartInstallation]) -> list[dict[str, Any]]:
    return [c.model_dump(mode="json") for c in items]


def _shared_profile_impacts(
    shared: Mapping[str, list[str]], choices: Sequence[SharedProfileChoice]
) -> list[ImpactWarning]:
    by_profile = {c.profile_id: c for c in choices}
    out: list[ImpactWarning] = []
    for profile_id, instances in shared.items():
        choice = by_profile.get(profile_id)
        if choice is None:
            out.append(
                ImpactWarning(
                    code="shared_profile_choice_required",
                    severity="blocking",
                    message=(
                        f"Software set {profile_id} is shared by {len(instances)} instances: "
                        "choose "
                        "“update all instances” or “only this instance”."
                    ),
                    affected_ids=list(instances),
                )
            )
        elif choice.scope == "this_instance" and choice.instance_id not in instances:
            out.append(
                ImpactWarning(
                    code="invalid_profile_choice",
                    severity="blocking",
                    message=(
                        f"Instance {choice.instance_id} does not use software set {profile_id}."
                    ),
                    affected_ids=list(instances),
                )
            )
        elif choice.scope == "all_instances":
            out.append(
                ImpactWarning(
                    code="shared_profile_all_instances",
                    severity="info",
                    message=f"Updates software set {profile_id} for {len(instances)} instances.",
                    affected_ids=list(instances),
                )
            )
        else:
            out.append(
                ImpactWarning(
                    code="shared_profile_this_instance",
                    severity="info",
                    message=(
                        f"Only {choice.instance_id} changes: it gets its own copy of software set "
                        f"{profile_id}; the other instances keep the current versions."
                    ),
                    affected_ids=[choice.instance_id or ""],
                )
            )
    return out


def apply_profile_choices(
    proposed: ServiceDraft,
    current: ServiceDraft,
    choices: Sequence[SharedProfileChoice],
    taken_profile_ids: Iterable[str] = (),
    taken_chart_ids: Iterable[str] = (),
) -> ServiceDraft:
    """`this_instance`: keep the shared profile as saved, fork the edits into a new
    profile and repoint only that instance. The fork's Helm charts get new IDs and its
    chart-owned software follows them (D-42). `all_instances`: keep the edit as is."""
    shared = changed_shared_profiles(current, proposed)
    saved = {p.profile_id: p for p in current.component_profiles}
    profiles = list(proposed.component_profiles)
    instances = list(proposed.instances)
    taken = set(taken_profile_ids) | {p.profile_id for p in profiles}
    taken_charts = set(taken_chart_ids) | {
        c.chart_installation_id for p in profiles for c in p.chart_installations
    }
    for choice in choices:
        if choice.scope != "this_instance" or choice.profile_id not in shared:
            continue
        if choice.instance_id not in shared[choice.profile_id]:
            continue
        idx = next(i for i, p in enumerate(profiles) if p.profile_id == choice.profile_id)
        edited = profiles[idx]
        inst_idx = next(i for i, x in enumerate(instances) if x.instance_id == choice.instance_id)
        inst = instances[inst_idx]
        fork_id = unique_id(f"{choice.profile_id}-{choice.instance_id}", taken)
        taken.add(fork_id)
        profiles[idx] = saved[choice.profile_id]
        chart_map: dict[str, str] = {}
        charts: list[ChartInstallation] = []
        for c in edited.chart_installations:
            new_chart = unique_id(f"{c.chart_installation_id}-{choice.instance_id}", taken_charts)
            taken_charts.add(new_chart)
            chart_map[c.chart_installation_id] = new_chart
            charts.append(c.model_copy(update={"chart_installation_id": new_chart}))
        profiles.append(
            ComponentProfile(
                profile_id=fork_id,
                display_name=f"{edited.display_name} ({inst.display_name})",
                installations=[
                    i
                    if i.owner_chart_installation_id not in chart_map
                    else i.model_copy(
                        update={
                            "owner_chart_installation_id": chart_map[i.owner_chart_installation_id]
                        }
                    )
                    for i in edited.installations
                ],
                chart_installations=charts,
            )
        )
        instances[inst_idx] = inst.model_copy(update={"component_profile_id": fork_id})
    return proposed.model_copy(update={"component_profiles": profiles, "instances": instances})


# --- Impact rules ---


def _blocking(code: str, message: str, affected: Iterable[str] = ()) -> ImpactWarning:
    return ImpactWarning(
        code=code, severity="blocking", message=message, affected_ids=list(affected)
    )


def _all_installations(draft: Draft) -> list[SoftwareInstallation]:
    if isinstance(draft, PlatformDraft):
        return list(draft.installations)
    if isinstance(draft, ServiceDraft):
        return [i for p in draft.component_profiles for i in p.installations]
    return []


def _product_refs(draft: Draft) -> list[str]:
    refs: list[str] = []
    for inst in _all_installations(draft):
        refs.append(inst.product_id)
        refs.extend(d.product_id for d in inst.runtime_dependencies)
    if isinstance(draft, ServiceDraft):
        refs.extend(c.product_id for p in draft.component_profiles for c in p.chart_installations)
    if isinstance(draft, SoftwareProductDraft):
        refs.extend(draft.candidate_product_ids)
    return refs


def _duplicates(ids: Iterable[str]) -> list[str]:
    return sorted(k for k, n in Counter(ids).items() if n > 1)


def _reference_impacts(draft: Draft, ctx: ChangeContext) -> list[ImpactWarning]:
    out: list[ImpactWarning] = []
    team_id = (
        draft.team_id if isinstance(draft, PlatformDraft | ServiceDraft) else UNASSIGNED_TEAM_ID
    )
    if team_id != UNASSIGNED_TEAM_ID and team_id not in ctx.team_ids:
        out.append(_blocking("unknown_team", f"Team {team_id} does not exist.", [team_id]))

    own_product = draft.product_id if isinstance(draft, SoftwareProductDraft) else None
    refs = set(_product_refs(draft))
    if "" in refs:
        out.append(
            _blocking(
                "no_product", "A software row has no product chosen. Choose one or remove it."
            )
        )
    unknown = sorted({p for p in refs if p and p not in ctx.product_ids and p != own_product})
    if unknown:
        out.append(_blocking("unknown_product", "Unknown catalog products.", unknown))

    if isinstance(draft, ServiceDraft):
        profile_ids = {p.profile_id for p in draft.component_profiles}
        missing_hosts = sorted({i.hosting_platform_id for i in draft.instances} - ctx.platform_ids)
        if missing_hosts:
            out.append(_blocking("unknown_platform", "Unknown hosting platforms.", missing_hosts))
        missing_profiles = sorted({i.component_profile_id for i in draft.instances} - profile_ids)
        if missing_profiles:
            out.append(
                _blocking("unknown_profile", "Unknown component profiles.", missing_profiles)
            )
        children = {
            "profile": [p.profile_id for p in draft.component_profiles],
            "instance": [i.instance_id for i in draft.instances],
            "chart_installation": [
                c.chart_installation_id
                for p in draft.component_profiles
                for c in p.chart_installations
            ],
        }
        for kind, ids in children.items():
            taken = sorted(set(ids) & ctx.foreign_child_ids.get(kind, frozenset()))
            if taken:
                out.append(_blocking("id_taken", f"These {kind} IDs are already in use.", taken))
            dupes = _duplicates(ids)
            if dupes:
                out.append(_blocking("duplicate_id", f"Duplicate {kind} IDs.", dupes))

    owners: list[tuple[str, list[SoftwareInstallation]]] = (
        [("This platform", list(draft.installations))]
        if isinstance(draft, PlatformDraft)
        else [
            (f'Software set "{p.display_name}"', list(p.installations))
            for p in draft.component_profiles
        ]
        if isinstance(draft, ServiceDraft)
        else []
    )
    for owner, installs in owners:
        dupes = _duplicates(i.installation_id for i in installs)
        if dupes:
            products = sorted({i.product_id for i in installs if i.installation_id in dupes})
            out.append(
                _blocking(
                    "duplicate_id",
                    f"{owner} has two software entries with the same installation ID "
                    f"(products: {', '.join(products)}). Tick Show installation and chart IDs "
                    "under Advanced and give one a different ID.",
                    dupes,
                )
            )
        for inst in installs:
            dep_dupes = _duplicates(d.dependency_id for d in inst.runtime_dependencies)
            if dep_dupes:
                out.append(
                    _blocking("duplicate_id", "Duplicate runtime dependency IDs.", dep_dupes)
                )

    if isinstance(draft, ServiceDraft):
        bad_owner = helm.owner_problems(draft)
    else:
        bad_owner = sorted(
            i.installation_id
            for i in _all_installations(draft)
            if i.owner_chart_installation_id is not None
        )
    if bad_owner:
        out.append(
            _blocking(
                "unknown_chart_installation",
                "The owning Helm chart is not in this software set.",
                bad_owner,
            )
        )
    return out


def _stale_impacts(newly: Mapping[str, list[str]], draft: ServiceDraft) -> list[ImpactWarning]:
    charts = helm.service_charts(draft)
    out: list[ImpactWarning] = []
    for chart_id, installation_ids in sorted(newly.items()):
        chart = charts.get(chart_id)
        what = f"{chart.release_name} {chart.chart_version}" if chart else chart_id
        out.append(
            ImpactWarning(
                code="chart_context_stale",
                severity="warning",
                message=(
                    f"Chart {what} changed: {len(installation_ids)} derived components are "
                    "stale until rediscovered. Manual overrides are kept."
                ),
                affected_ids=list(installation_ids),
            )
        )
    return out


def _advisory_impacts(draft: Draft) -> list[ImpactWarning]:
    incomplete: list[str] = []
    for inst in _all_installations(draft):
        if inst.recorded_version and not policy.is_complete_version(
            inst.product_id, inst.recorded_version
        ):
            incomplete.append(inst.installation_id)
        for dep in inst.runtime_dependencies:
            if dep.recorded_version and not policy.is_complete_version(
                dep.product_id, dep.recorded_version
            ):
                incomplete.append(dep.dependency_id)
    if not incomplete:
        return []
    return [
        ImpactWarning(
            code="incomplete_distro_version",
            severity="warning",
            message=(
                "K3s/RKE2 version lacks its +k3sN / +rke2rN revision (advisory; saving is allowed)."
            ),
            affected_ids=incomplete,
        )
    ]


def _source_impacts(product: SoftwareProductDraft) -> list[ImpactWarning]:
    blocking, advisory = sources.problems(product)
    out = [_blocking("invalid_evidence_source", m, [product.product_id]) for m in blocking]
    out += [
        ImpactWarning(
            code="evidence_source_advisory",
            severity="warning",
            message=m,
            affected_ids=[product.product_id],
        )
        for m in advisory
    ]
    return out


def _catalog_impacts(
    current: SoftwareProductDraft, proposed: SoftwareProductDraft, ctx: ChangeContext
) -> list[ImpactWarning]:
    users = list(ctx.product_usage.get(current.product_id, []))
    if not users or _dump(current) == _dump(proposed):
        return []
    what = (
        f"Renaming {current.display_name} → {proposed.display_name}"
        if current.display_name != proposed.display_name
        else f"Changing {current.display_name}"
    )
    return [
        ImpactWarning(
            code="catalog_shared_edit",
            severity="info",
            message=f"{what} shows everywhere it is used ({len(users)} records).",
            affected_ids=users,
        )
    ]


_KEPT = "Jira history and catalog products are kept."


def _removal_impacts(
    target_type: TargetType, target_id: str, ctx: ChangeContext
) -> list[ImpactWarning]:
    match target_type:
        case "platform":
            hosted = list(ctx.hosted_instances.get(target_id, []))
            if hosted:
                return [
                    _blocking(
                        "platform_in_use",
                        "This platform hosts service instances; move or remove them first.",
                        hosted,
                    )
                ]
            return [
                ImpactWarning(
                    code="removal_keeps_history",
                    severity="info",
                    message=f"Its installations are removed; {_KEPT}",
                )
            ]
        case "software_product":
            users = list(ctx.product_usage.get(target_id, []))
            if users:
                return [_blocking("product_in_use", "This product is still installed.", users)]
            return []
        case "team":
            users = list(ctx.team_usage.get(target_id, []))
            if not users:
                return []
            return [
                ImpactWarning(
                    code="team_assignments_unassigned",
                    severity="info",
                    message=f"{len(users)} records become unassigned.",
                    affected_ids=users,
                )
            ]
        case "service":
            return [
                ImpactWarning(
                    code="removal_keeps_history",
                    severity="info",
                    message=f"Its instances are removed; {_KEPT}",
                )
            ]
        case _:
            assert_never(target_type)


def evaluate(req: ChangeRequest, current: Draft | None, ctx: ChangeContext) -> Evaluation:
    """Build the preview for a change. Raises `pydantic.ValidationError` on a bad payload."""

    def preview_of(diffs: list[FieldDiff], impacts: list[ImpactWarning]) -> ChangePreview:
        return ChangePreview(
            target_type=req.target_type,
            target_id=req.target_id,
            operation=req.operation,
            base_revision=req.base_revision,
            diffs=diffs,
            impacts=impacts,
        )

    if req.operation == "remove":
        preview = preview_of(
            diff(_dump(current), {}), _removal_impacts(req.target_type, req.target_id, ctx)
        )
        return Evaluation(preview=preview, effective=None)

    proposed = DRAFT_TYPES[req.target_type].model_validate(req.payload)
    impacts: list[ImpactWarning] = []
    payload_id = getattr(proposed, ID_FIELD[req.target_type])
    if payload_id != req.target_id:
        message = (
            "IDs are locked after the first save."
            if current is not None
            else "The payload ID must match the target ID."
        )
        impacts.append(_blocking("id_mismatch", message, [req.target_id, payload_id]))
    if current is None and ctx.target_exists:
        impacts.append(_blocking("id_taken", "This ID is already in use.", [req.target_id]))

    if isinstance(proposed, SoftwareProductDraft):
        proposed, removed = sources.normalize(proposed)
        if removed:
            impacts.append(
                ImpactWarning(
                    code="fields_no_longer_apply",
                    severity="warning",
                    message=sources.removed_message(removed),
                    affected_ids=[proposed.product_id],
                )
            )
    if isinstance(proposed, ServiceDraft):
        proposed, newly_stale = helm.apply_staleness(proposed, ctx.chart_sources)
        impacts.extend(_stale_impacts(newly_stale, proposed))

    effective: Draft = proposed
    if isinstance(proposed, ServiceDraft) and isinstance(current, ServiceDraft):
        impacts.extend(
            _shared_profile_impacts(
                changed_shared_profiles(current, proposed), req.shared_profile_choices
            )
        )
        effective = apply_profile_choices(
            proposed,
            current,
            req.shared_profile_choices,
            ctx.foreign_child_ids.get("profile", frozenset()),
            ctx.foreign_child_ids.get("chart_installation", frozenset()),
        )

    impacts.extend(_reference_impacts(effective, ctx))
    if isinstance(effective, ServiceDraft) and ctx.environments is not None:
        impacts.extend(
            environments.unknown_environments(
                effective, ctx.environments, current if isinstance(current, ServiceDraft) else None
            )
        )
    impacts.extend(_advisory_impacts(effective))
    if isinstance(effective, SoftwareProductDraft):
        impacts.extend(_source_impacts(effective))
    if isinstance(current, SoftwareProductDraft) and isinstance(effective, SoftwareProductDraft):
        impacts.extend(_catalog_impacts(current, effective, ctx))

    preview = preview_of(diff(_dump(current), _dump(effective)), impacts)
    return Evaluation(preview=preview, effective=effective)
