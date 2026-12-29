"""Preview rules for inventory edits (D-4, D-12, SPEC §2): field diffs and impact warnings.

Pure: the service layer loads the current record and a `ChangeContext`, this module
decides what the change does and whether it may be saved.
"""

import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal, assert_never, cast

from tps.domain import (
    builds,
    chart_builds,
    environments,
    helm,
    image_contents,
    image_names,
    images,
    policy,
    service_builds,
    sources,
)
from tps.domain.ids import unique_id
from tps.schemas.changesets import (
    ChangePreview,
    ChangeRequest,
    FieldDiff,
    ImpactWarning,
    SharedProfileChoice,
    TargetType,
)
from tps.schemas.common import ImageSource, PackageType, VersionProvenance
from tps.schemas.images import ContentInside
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

Severity = Literal["info", "warning", "blocking"]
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
    "tag",  # D-73: a catalog image product's builds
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
    # product_id -> display name (messages that name products)
    product_names: Mapping[str, str] = field(default_factory=dict[str, str])
    # D-65: container image products (base images only)
    image_products: frozenset[str] = frozenset()
    # D-65 note: container image product_id -> its catalog repository
    image_repositories: Mapping[str, str] = field(default_factory=dict[str, str])
    # D-67: products marked Operating system in the catalog
    os_products: frozenset[str] = frozenset()
    # D-70: catalog software products as a tag's proposals match them
    catalog_products: Sequence[image_contents.CatalogProduct] = ()
    # D-73: every image product's builds and source, as stored
    builds_catalog: builds.Catalog = field(default_factory=builds.Catalog)
    # D-73: software products (package type software): what a build may contain
    software_products: frozenset[str] = frozenset()
    # D-73: each catalog build → the services that run it (other than the target)
    build_users: Mapping[builds.Key, Sequence[str]] = field(
        default_factory=dict[builds.Key, Sequence[str]]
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
        if (
            _dump_installations(prof.installations) != _dump_installations(new.installations)
            or _dump_charts(prof.chart_installations) != _dump_charts(new.chart_installations)
            or prof.image != new.image  # D-73: the image and default build belong to the set
        ):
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
                image=edited.image,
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
        n = len(installation_ids)
        derived = "1 derived component is" if n == 1 else f"{n} derived components are"
        out.append(
            ImpactWarning(
                code="chart_context_stale",
                severity="warning",
                message=(
                    f"Chart {what} changed: {derived} stale until rediscovered. "
                    "Manual overrides are kept."
                ),
                affected_ids=list(installation_ids),
            )
        )
    return out


def _software_refs(draft: Draft) -> list[tuple[str, str, str]]:
    """(owner key, item ID, product ID) of every software installation and runtime
    dependency, so a stored entry can be told from a new one."""
    out: list[tuple[str, str, str]] = []
    owners: list[tuple[str, Sequence[SoftwareInstallation]]] = (
        [("", draft.installations)]
        if isinstance(draft, PlatformDraft)
        else [(p.profile_id, p.installations) for p in draft.component_profiles]
        if isinstance(draft, ServiceDraft)
        else []
    )
    for owner, installs in owners:
        for inst in installs:
            out.append((owner, inst.installation_id, inst.product_id))
            for dep in inst.runtime_dependencies:
                out.append((f"{owner}/{inst.installation_id}", dep.dependency_id, dep.product_id))
    return out


def _id_products(item_id: str, product_ids: Iterable[str]) -> list[str]:
    """Catalog products whose ID or free-ID form (`docker`, `docker-2`) `item_id` is."""
    return [
        p
        for p in product_ids
        if item_id == p or re.fullmatch(re.escape(p) + r"-\d+", item_id) is not None
    ]


def _id_names_other_product_impacts(draft: Draft, ctx: ChangeContext) -> list[ImpactWarning]:
    """D-52: an installation or runtime dependency ID that names another catalog product
    warns (never blocks), stored entries included."""
    owners: list[tuple[str, Sequence[SoftwareInstallation]]] = (
        [("", draft.installations)]
        if isinstance(draft, PlatformDraft)
        else [
            (f"component_profiles[{p.profile_id}].", p.installations)
            for p in draft.component_profiles
        ]
        if isinstance(draft, ServiceDraft)
        else []
    )
    # (path, item ID, own product ID)
    items: list[tuple[str, str, str]] = []
    for prefix, installs in owners:
        for inst in installs:
            base = f"{prefix}installations[{inst.installation_id}]"
            items.append((f"{base}.installation_id", inst.installation_id, inst.product_id))
            for dep in inst.runtime_dependencies:
                items.append(
                    (
                        f"{base}.runtime_dependencies[{dep.dependency_id}].dependency_id",
                        dep.dependency_id,
                        dep.product_id,
                    )
                )
    out: list[ImpactWarning] = []
    for path, item_id, own in items:
        named = _id_products(item_id, ctx.product_ids)
        if not named or own in named:
            continue
        own_name = ctx.product_names.get(own, own)
        other = max(named, key=len)
        other_name = ctx.product_names.get(other, other)
        out.append(
            ImpactWarning(
                code="id_names_other_product",
                severity="warning",
                message=(
                    f"ID {item_id} is used for {own_name}, but it names {other_name}. "
                    "To rename it, show the installation IDs under Advanced."
                ),
                affected_ids=[path],
            )
        )
    return out


def _chart_as_software_impacts(
    draft: Draft, current: Draft | None, ctx: ChangeContext
) -> list[ImpactWarning]:
    """D-44 point 4: a Helm chart product is never software or a runtime dependency. A new
    entry blocks the save; one already stored only warns, so existing records still save."""
    charts = ctx.chart_sources
    stored: set[tuple[str, str, str]] = (
        set(_software_refs(current)) if current is not None else set()
    )
    new: list[tuple[str, str]] = []
    kept: list[tuple[str, str]] = []
    for ref in _software_refs(draft):
        if ref[2] in charts:
            (kept if ref in stored else new).append((ref[1], ref[2]))
    out: list[ImpactWarning] = []
    pairs: tuple[tuple[list[tuple[str, str]], Severity], ...] = (
        (new, "blocking"),
        (kept, "warning"),
    )
    for items, severity in pairs:
        if not items:
            continue
        names = ", ".join(dict.fromkeys(ctx.product_names.get(p, p) for _, p in items))
        message = (
            f"Add {names} under Helm charts: a Helm chart is never software or a "
            "runtime dependency."
            if severity == "blocking"
            else f"{names} is a Helm chart recorded as software or a runtime dependency; "
            "move it under Helm charts."
        )
        out.append(
            ImpactWarning(
                code="chart_as_software",
                severity=severity,
                message=message,
                affected_ids=[i for i, _ in items],
            )
        )
    return out


def _chart_component_impacts(
    draft: ServiceDraft, current: ServiceDraft | None
) -> list[ImpactWarning]:
    """D-44 point 4: a chart owns each catalog product once. A new second entry blocks;
    one already stored warns."""
    stored: set[tuple[str | None, str]] = (
        {
            (i.owner_chart_installation_id, i.installation_id)
            for p in current.component_profiles
            for i in p.installations
        }
        if current is not None
        else set()
    )
    out: list[ImpactWarning] = []
    for p in draft.component_profiles:
        by_key: dict[tuple[str, str], list[SoftwareInstallation]] = {}
        for i in p.installations:
            if i.owner_chart_installation_id is not None:
                by_key.setdefault((i.owner_chart_installation_id, i.product_id), []).append(i)
        for (chart_id, product_id), items in sorted(by_key.items()):
            if len(items) < 2:
                continue
            ids = [i.installation_id for i in items]
            is_new = any((chart_id, i) not in stored for i in ids)
            out.append(
                ImpactWarning(
                    code="chart_component_twice",
                    severity="blocking" if is_new else "warning",
                    message=f"Chart {chart_id} already has {product_id} as a component.",
                    affected_ids=ids,
                )
            )
    return out


def chart_manual_components(current: ServiceDraft, proposed: ServiceDraft) -> dict[str, list[str]]:
    """D-44 point 3: chart ID → its components entered by hand, for each chart whose
    version the proposal changes. Nothing is changed; the save preview asks for a check."""
    old = helm.service_charts(current)
    out: dict[str, list[str]] = {}
    for p in proposed.component_profiles:
        for c in p.chart_installations:
            before = old.get(c.chart_installation_id)
            if before is None or before.chart_version == c.chart_version:
                continue
            manual = [
                i.installation_id
                for i in p.installations
                if i.owner_chart_installation_id == c.chart_installation_id
                and i.provenance == VersionProvenance.MANUAL
            ]
            if manual:
                out[c.chart_installation_id] = manual
    return out


def _manual_component_impacts(
    current: ServiceDraft, proposed: ServiceDraft, ctx: ChangeContext
) -> list[ImpactWarning]:
    old = helm.service_charts(current)
    new = helm.service_charts(proposed)
    by_id = {i.installation_id: i for p in proposed.component_profiles for i in p.installations}
    out: list[ImpactWarning] = []
    for chart_id, ids in chart_manual_components(current, proposed).items():
        chart = new[chart_id]
        name = ctx.product_names.get(chart.product_id, chart.product_id)
        before = old[chart_id].chart_version
        for iid in ids:
            inst = by_id[iid]
            what = ctx.product_names.get(inst.product_id, inst.product_id)
            # M56 (D-73): a build entered by hand under the chart: check which build it runs.
            field_name = (
                "build" if chart_builds.is_build_row(inst, ctx.image_products) else "version"
            )
            out.append(
                ImpactWarning(
                    code="chart_manual_components",
                    severity="warning",
                    message=f"{name} {chart.chart_version}: check the {field_name} of {what} "
                    f"(entered for {before}).",
                    affected_ids=[iid],
                )
            )
    return out


def _installation_lists(draft: Draft | None) -> dict[str, list[SoftwareInstallation]]:
    """Each installation list of a platform or service, keyed by its owner."""
    if isinstance(draft, PlatformDraft):
        return {"": draft.installations}
    if isinstance(draft, ServiceDraft):
        return {p.profile_id: p.installations for p in draft.component_profiles}
    return {}


def _tag_change_impacts(
    current: Draft | None, effective: Draft, ctx: ChangeContext
) -> list[ImpactWarning]:
    """D-70: a base image whose tag changed still holds contents read from the old tag
    (provenance image-tag) that the new tag does not say: a warning to check them."""
    old_lists = _installation_lists(current)
    stale: list[str] = []
    changed: list[str] = []
    for owner, items in _installation_lists(effective).items():
        old = {i.installation_id: i for i in old_lists.get(owner, [])}
        for ref in images.references(items):
            before = old.get(ref.installation_id)
            if before is None or before.base_image is None or ref.base_image is None:
                continue
            inside = images.contents(items, ref.installation_id)
            ids = image_contents.tag_changed_contents(
                before.base_image.tag,
                ref.base_image.tag,
                ctx.image_repositories.get(ref.product_id),
                [
                    ContentInside(
                        installation_id=c.installation_id,
                        product_id=c.product_id,
                        recorded_version=c.recorded_version,
                        is_os_layer=c.is_os_layer,
                    )
                    for c in inside
                ],
                [c.installation_id for c in inside if c.provenance == VersionProvenance.IMAGE_TAG],
                ctx.catalog_products,
            )
            if ids:
                stale.extend(ids)
                changed.append(f"{before.base_image.tag} → {ref.base_image.tag}")
    if not stale:
        return []
    return [
        ImpactWarning(
            code="image_tag_contents_changed",
            severity="warning",
            message=f"A base image's tag changed ({', '.join(changed)}), but contents read "
            "from the old tag stay as they were. Check their versions, or tick the new tag's "
            "suggestions under Inside.",
            affected_ids=stale,
        )
    ]


def _image_impacts(draft: Draft, ctx: ChangeContext) -> list[ImpactWarning]:
    """D-65: base images on image platforms; a container image is never software."""
    if isinstance(draft, PlatformDraft):
        out = [_blocking(c, m, ids) for c, m, ids in images.problems(draft, ctx.image_products)]
        unknown = images.distro_unknown(draft.installations)
        if unknown:
            out.append(
                ImpactWarning(
                    code="base_image_distro_unknown",
                    severity="info",
                    message="Missing data lists a base image with no content marked as its "
                    f"distro. {images.PIN_HINT}",
                    affected_ids=unknown,
                )
            )
        return out
    if isinstance(draft, ServiceDraft):
        out: list[ImpactWarning] = []
        unknown: list[str] = []
        beside: list[SoftwareInstallation] = []
        for profile in draft.component_profiles:
            items = profile.installations
            out.extend(
                _blocking(c, m, ids) for c, m, ids in images.set_problems(items, ctx.image_products)
            )
            unknown.extend(images.distro_unknown(items))
            ids = set(images.listed_beside(items))
            beside.extend(i for i in items if i.installation_id in ids)
        if beside:
            names = ", ".join(
                dict.fromkeys(ctx.product_names.get(i.product_id, i.product_id) for i in beside)
            )
            out.append(
                ImpactWarning(
                    code="image_content_listed_beside",
                    severity="warning",
                    message=f"{names} is inside a container image and also listed beside it "
                    "in the same software set, so it counts twice. Remove the plain row: the "
                    "image replaces it.",
                    affected_ids=[i.installation_id for i in beside],
                )
            )
        if unknown:
            out.append(
                ImpactWarning(
                    code="base_image_distro_unknown",
                    severity="info",
                    message="Missing data lists a container image with no content marked as "
                    f"its distro. {images.PIN_HINT}",
                    affected_ids=unknown,
                )
            )
        out += [
            _problem(p, "blocking" if p.blocking else "warning")
            for p in service_builds.problems(
                draft, ctx.builds_catalog, _image_names(ctx), ctx.product_names
            )
        ]
        return _merge_by_code(out)
    return []


def _merge_by_code(items: list[ImpactWarning]) -> list[ImpactWarning]:
    """One warning per code across software sets, its affected IDs joined."""
    out: dict[str, ImpactWarning] = {}
    for w in items:
        if w.code in out:
            prev = out[w.code]
            out[w.code] = prev.model_copy(
                update={"affected_ids": [*prev.affected_ids, *w.affected_ids]}
            )
        else:
            out[w.code] = w
    return list(out.values())


def _os_impacts(draft: Draft, current: Draft | None, ctx: ChangeContext) -> list[ImpactWarning]:
    """D-67: on a platform, an OS layer or distro whose product is not marked Operating
    system, or an Operating system product recorded as another layer. A warning to confirm,
    never a block, and only for entries the edit adds or changes."""
    if not isinstance(draft, PlatformDraft):
        return []
    stored = (
        {(i.installation_id, i.product_id, i.is_os_layer) for i in current.installations}
        if isinstance(current, PlatformDraft)
        else set[tuple[str, str, bool]]()
    )
    changed = [
        i
        for i in draft.installations
        if i.base_image is None
        and i.product_id
        and (i.installation_id, i.product_id, i.is_os_layer) not in stored
    ]
    not_os = [i for i in changed if i.is_os_layer and i.product_id not in ctx.os_products]
    os_as_layer = [i for i in changed if not i.is_os_layer and i.product_id in ctx.os_products]

    def names(items: list[SoftwareInstallation]) -> str:
        return ", ".join(
            dict.fromkeys(ctx.product_names.get(i.product_id, i.product_id) for i in items)
        )

    out: list[ImpactWarning] = []
    if not_os:
        out.append(
            ImpactWarning(
                code="os_layer_not_os",
                severity="warning",
                message=f"{names(not_os)} is recorded as the operating system or distro but is "
                "not marked Operating system in the catalog.",
                affected_ids=[i.installation_id for i in not_os],
            )
        )
    if os_as_layer:
        out.append(
            ImpactWarning(
                code="os_as_layer",
                severity="warning",
                message=f"{names(os_as_layer)} is an operating system recorded as another layer; "
                "set it as the Operating system or a base image's distro instead.",
                affected_ids=[i.installation_id for i in os_as_layer],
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


def _image_name(
    product: SoftwareProductDraft,
) -> tuple[SoftwareProductDraft, list[ImpactWarning]]:
    """D-65 note: an image product's repository typed as pulled (`postgres:16.4-bookworm`)
    or as a Docker Hub link is stored in full (`docker.io/library/postgres`); a tag or
    digest typed with it belongs on each platform or software set, so the preview says so."""
    text = (product.image_repository or "").strip()
    if product.package_type != PackageType.IMAGE or not text:
        return product, []
    try:
        name = image_names.parse(text)
    except image_names.InvalidImageName as exc:
        return product, [_blocking("invalid_image_name", str(exc), [product.product_id])]
    product = product.model_copy(update={"image_repository": name.repository})
    dropped = [v for v in (name.tag and f"tag {name.tag}", name.digest and "digest") if v]
    if not dropped:
        return product, []
    return product, [
        ImpactWarning(
            code="image_tag_not_stored",
            severity="info",
            message=f"The catalog keeps the repository {name.repository}. Record the "
            f"{' and '.join(dropped)} on each image platform or software set that uses it.",
            affected_ids=[product.product_id],
        )
    ]


def _split_tags(
    items: list[SoftwareInstallation], ctx: ChangeContext
) -> tuple[list[SoftwareInstallation], list[tuple[str, str]], list[tuple[str, str]]]:
    """(rows, (ID, typed → tag), (ID, problem)) for one installation list's base image tags."""
    rows: list[SoftwareInstallation] = []
    split: list[tuple[str, str]] = []
    bad: list[tuple[str, str]] = []
    for inst in items:
        ref = inst.base_image
        if ref is None or not image_names.looks_like_name(ref.tag):
            rows.append(inst)
            continue
        try:
            name = image_names.split_tag(ref.tag, ctx.image_repositories.get(inst.product_id))
        except image_names.InvalidImageName as exc:
            bad.append((inst.installation_id, str(exc)))
            rows.append(inst)
            continue
        update: dict[str, object] = {"tag": name.tag}
        if name.digest:
            update["digest"] = name.digest
        rows.append(inst.model_copy(update={"base_image": ref.model_copy(update=update)}))
        split.append((inst.installation_id, f"{ref.tag.strip()} → {name.tag}"))
    return rows, split, bad


def _image_tags[D: PlatformDraft | ServiceDraft](
    draft: D, ctx: ChangeContext
) -> tuple[D, list[ImpactWarning]]:
    """D-65 note: a Tag field holding the whole name (`postgres:15.20-trixie`) keeps only
    its tag (and digest), an info note; a name that is not the chosen image blocks."""
    split: list[tuple[str, str]] = []
    bad: list[tuple[str, str]] = []
    if isinstance(draft, PlatformDraft):
        rows, split, bad = _split_tags(draft.installations, ctx)
        out = draft.model_copy(update={"installations": rows}) if split else draft
    else:
        profiles: list[ComponentProfile] = []
        for profile in draft.component_profiles:
            rows, s, b = _split_tags(profile.installations, ctx)
            split += s
            bad += b
            profiles.append(profile.model_copy(update={"installations": rows}) if s else profile)
        out = draft.model_copy(update={"component_profiles": profiles}) if split else draft
    impacts = [_blocking("image_tag_other_image", m, [i]) for i, m in bad]
    if split:
        impacts.append(
            ImpactWarning(
                code="image_tag_split",
                severity="info",
                message="A Tag field held the whole image name, so only its tag is saved "
                f"(the image is picked beside it): {', '.join(t for _, t in split)}.",
                affected_ids=[i for i, _ in split],
            )
        )
    return out, impacts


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


# --- D-73: image builds ---


def _image_names(ctx: ChangeContext, extra: SoftwareProductDraft | None = None) -> dict[str, str]:
    """Image product → the short name a build is shown with (`python`, `arin-irrd4`)."""
    out = {pid: ctx.product_names.get(pid, pid) for pid in ctx.builds_catalog.sources}
    out |= {pid: image_names.last_part(repo) for pid, repo in ctx.image_repositories.items()}
    if extra is not None:
        repo = extra.image_repository
        out[extra.product_id] = image_names.last_part(repo) if repo else extra.display_name
    return out


def _problem(p: builds.Problem | service_builds.Problem, severity: Severity) -> ImpactWarning:
    return ImpactWarning(
        code=p.code, severity=severity, message=p.message, affected_ids=list(p.affected)
    )


def _build_impacts(
    current: SoftwareProductDraft | None, proposed: SoftwareProductDraft, ctx: ChangeContext
) -> list[ImpactWarning]:
    names = _image_names(ctx, proposed)
    if proposed.package_type != PackageType.IMAGE:
        # Builds dropped with the type change may still be named by other builds.
        return [
            _problem(p, "blocking")
            for p in builds.removed_in_use(current, proposed, ctx.builds_catalog, names)
        ] + _run_by_services(current, proposed, ctx, names)
    live = builds.with_draft(ctx.builds_catalog, proposed)
    out = [
        _problem(p, "blocking")
        for p in builds.problems(proposed, live, ctx.software_products, names)
    ]
    out += [
        _problem(p, "blocking")
        for p in builds.removed_in_use(current, proposed, ctx.builds_catalog, names)
    ]
    out += _run_by_services(current, proposed, ctx, names)
    out += [
        _problem(p, "warning")
        for p in builds.base_in_use(current, proposed, ctx.builds_catalog, names)
    ]
    out += _tag_contents_impacts(current, proposed, ctx, names)
    if proposed.image_source == ImageSource.EXTERNAL:
        before = {b.tag: b for b in current.builds} if current else {}
        no_distro = [  # builds this save adds or changes
            b.tag
            for b in proposed.builds
            if before.get(b.tag) != b and b.contents and not any(c.distro for c in b.contents)
        ]
        if no_distro:
            which = ", ".join(builds.shown((proposed.product_id, t), names) for t in no_distro)
            out.append(
                ImpactWarning(
                    code="build_distro_unknown",
                    severity="info",
                    message=f"No content is marked as the distro of {which}. {images.PIN_HINT}",
                    affected_ids=[proposed.product_id],
                )
            )
    return out


def _run_by_services(
    current: SoftwareProductDraft | None,
    proposed: SoftwareProductDraft | None,
    ctx: ChangeContext,
    names: Mapping[str, str],
) -> list[ImpactWarning]:
    """D-73: a build this save removes (or the product's every build) that a service still
    runs blocks, naming the services."""
    if current is None:
        return []
    kept = (
        {b.tag.strip() for b in proposed.builds}
        if proposed is not None and proposed.package_type == PackageType.IMAGE
        else set[str]()
    )
    gone: list[str] = []
    who: list[str] = []
    for b in current.builds:
        k = (current.product_id, b.tag.strip())
        users = list(ctx.build_users.get(k, ()))
        if k[1] not in kept and users:
            gone.append(f"{builds.shown(k, names)} is run by {', '.join(users)}")
            who += [u for u in users if u not in who]
    if not gone:
        return []
    return [
        _blocking(
            "build_run_by_service",
            f"{'; '.join(gone)}. Move those services to another build first.",
            who,
        )
    ]


def _tag_contents_impacts(
    current: SoftwareProductDraft | None,
    proposed: SoftwareProductDraft,
    ctx: ChangeContext,
    names: Mapping[str, str],
) -> list[ImpactWarning]:
    """D-70: an external build whose recorded contents differ from what its tag names (only
    builds this save adds or changes)."""
    if proposed.image_source != ImageSource.EXTERNAL:
        return []
    old = {b.tag.strip(): b for b in current.builds} if current else {}
    out: list[str] = []
    for b in proposed.builds:
        if old.get(b.tag.strip()) == b or not b.contents:
            continue
        inside = [
            ContentInside(
                installation_id=f"c{i}",
                product_id=c.product_id,
                recorded_version=c.version,
                is_os_layer=c.distro,
            )
            for i, c in enumerate(b.contents)
        ]
        found = image_contents.propose(
            proposed.image_repository, b.tag, ctx.catalog_products, inside
        )
        for p in found.proposals:
            if p.state == "differs":
                out.append(
                    f"{builds.shown((proposed.product_id, b.tag), names)}'s tag names "
                    f"{p.product_name or p.name} {p.version}; the build records "
                    f"{p.existing_version or 'no version'}"
                )
    if not out:
        return []
    return [
        ImpactWarning(
            code="build_contents_differ_from_tag",
            severity="warning",
            message=f"{'; '.join(out)}. Check what the image really holds.",
            affected_ids=[proposed.product_id],
        )
    ]


def _build_removal_impacts(
    target_id: str, current: Draft | None, ctx: ChangeContext
) -> list[ImpactWarning]:
    """Removing a product: its builds may still be named by other builds (blocking), and a
    software product may still be inside builds (blocking)."""
    out: list[ImpactWarning] = []
    if isinstance(current, SoftwareProductDraft):
        names = _image_names(ctx)
        out += [
            _problem(p, "blocking")
            for p in builds.removed_in_use(current, None, ctx.builds_catalog, names)
        ]
        out += _run_by_services(current, None, ctx, names)
    inside = sorted(
        k
        for k, b in ctx.builds_catalog.builds.items()
        if k[0] != target_id
        and any(s.product_id == target_id for s in (*b.contents, *b.added_software))
    )
    if inside:
        names = _image_names(ctx)
        out.append(
            _blocking(
                "product_in_build",
                f"This product is inside {', '.join(builds.shown(k, names) for k in inside)}. "
                "Remove it from those builds first.",
                sorted({k[0] for k in inside}),
            )
        )
    return out


_KEPT = "Jira history and catalog products are kept."


def _removal_impacts(
    target_type: TargetType, target_id: str, ctx: ChangeContext, current: Draft | None = None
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
            out: list[ImpactWarning] = []
            if users:
                out.append(_blocking("product_in_use", "This product is still installed.", users))
            return out + _build_removal_impacts(target_id, current, ctx)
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
            diff(_dump(current), {}),
            _removal_impacts(req.target_type, req.target_id, ctx, current),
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
        proposed, name_impacts = _image_name(proposed)
        impacts.extend(name_impacts)
        proposed, removed = sources.normalize(proposed)
        proposed, dropped = builds.wrong_source_fields(proposed)
        if dropped:
            impacts.append(
                ImpactWarning(
                    code="build_fields_no_longer_apply",
                    severity="warning",
                    message="No longer used by this image's source, so removed: "
                    f"{'; '.join(dropped)}.",
                    affected_ids=[proposed.product_id],
                )
            )
        if removed:
            impacts.append(
                ImpactWarning(
                    code="fields_no_longer_apply",
                    severity="warning",
                    message=sources.removed_message(removed),
                    affected_ids=[proposed.product_id],
                )
            )
    if isinstance(proposed, PlatformDraft | ServiceDraft):
        proposed, tag_impacts = _image_tags(proposed, ctx)
        impacts.extend(tag_impacts)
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
    impacts.extend(_chart_as_software_impacts(effective, current, ctx))
    impacts.extend(_id_names_other_product_impacts(effective, ctx))
    if isinstance(effective, ServiceDraft):
        impacts.extend(
            _chart_component_impacts(
                effective, current if isinstance(current, ServiceDraft) else None
            )
        )
        if isinstance(current, ServiceDraft) and isinstance(proposed, ServiceDraft):
            # The proposal, not the effective draft: a fork renames its charts.
            impacts.extend(_manual_component_impacts(current, proposed, ctx))
    impacts.extend(_image_impacts(effective, ctx))
    impacts.extend(_tag_change_impacts(current, effective, ctx))
    impacts.extend(_os_impacts(effective, current, ctx))
    impacts.extend(_advisory_impacts(effective))
    if isinstance(effective, SoftwareProductDraft):
        impacts.extend(_source_impacts(effective))
    if isinstance(current, SoftwareProductDraft) and isinstance(effective, SoftwareProductDraft):
        impacts.extend(_catalog_impacts(current, effective, ctx))
    if isinstance(effective, SoftwareProductDraft):
        impacts.extend(
            _build_impacts(
                current if isinstance(current, SoftwareProductDraft) else None, effective, ctx
            )
        )

    preview = preview_of(diff(_dump(current), _dump(effective)), impacts)
    return Evaluation(preview=preview, effective=effective)
