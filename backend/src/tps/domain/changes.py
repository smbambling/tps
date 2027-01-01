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
    chart_versions,
    environments,
    helm,
    image_config,
    image_contents,
    image_names,
    images,
    policy,
    service_builds,
    sources,
    vulnerabilities,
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
from tps.schemas.common import ImageSource, PackageType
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
    "finding_key",  # D-96: a risk acceptance's covered findings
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
    # D-65: container image products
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
    # D-74: every Helm release other services run, on their instances' hosting platforms
    helm_releases: Sequence[helm.Release] = ()
    # D-76: every Helm chart product's versions and source, as stored
    chart_catalog: chart_versions.ChartCatalog = field(default_factory=chart_versions.ChartCatalog)
    # D-76: (chart product, version) → the services that run it (other than the target)
    chart_version_users: Mapping[tuple[str, str], Sequence[str]] = field(
        default_factory=dict[tuple[str, str], Sequence[str]]
    )
    # D-76: each catalog build → the chart versions deploying it (`RRDP 1.0.3`)
    chart_build_users: Mapping[builds.Key, Sequence[str]] = field(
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


def _path_key(path: str) -> str | None:
    """D-76: a chart product's versions read `chart_versions[1.0.3].images[nginx]`."""
    if path.endswith("chart_versions"):
        return "version"
    if path.endswith("].images") and "chart_versions[" in path:
        return "name"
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
        key = _path_key(path) or _item_key([*old, *new])
        if key is not None:
            if key == "tag" and path.endswith("builds"):
                old_ids, new_ids = _build_ids(old, new)
                old_by = dict(zip(old_ids, old, strict=True))
                new_by = dict(zip(new_ids, new, strict=True))
            else:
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


def _build_ids(old: list[dict[str, Any]], new: list[dict[str, Any]]) -> tuple[list[str], list[str]]:
    """D-86: a build's diff path is its tag, or `9.18 @ sha256:aaa1…` for a tag recorded more
    than once (a stored copy matched by its digest, else a lone stored copy with the copy
    listed first), so copies never collapse."""

    def tag(i: dict[str, Any]) -> str:
        return str(i.get("tag", "")).strip()

    def digest(i: dict[str, Any]) -> str:
        return builds.norm_digest(i.get("digest"))

    repeated = {
        t
        for items in (old, new)
        for t in {tag(i) for i in items}
        if sum(1 for i in items if tag(i) == t) > 1
    }

    def ident(t: str, d: str) -> str:
        return builds.label(builds.Key("", t, d)) if d else f"{t} @ no digest"

    new_ids = [ident(tag(i), digest(i)) if tag(i) in repeated else tag(i) for i in new]
    old_ids: list[str] = []
    for i in old:
        t = tag(i)
        if t not in repeated:
            old_ids.append(t)
            continue
        same = [
            n for n, x in zip(new_ids, new, strict=True) if tag(x) == t and digest(x) == digest(i)
        ]
        lone = sum(1 for x in old if tag(x) == t) == 1
        first = next((n for n, x in zip(new_ids, new, strict=True) if tag(x) == t), None)
        old_ids.append(same[0] if same else first if lone and first else ident(t, digest(i)))
    return old_ids, new_ids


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
            or prof.containers != new.containers  # D-74: containers belong to the set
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
                containers=[c.model_copy(deep=True) for c in edited.containers],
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


def _image_impacts(draft: Draft, ctx: ChangeContext) -> list[ImpactWarning]:
    """D-73: container images are catalog builds, run only by services. A platform never
    holds an image; a software set names the build it runs, never a typed image row."""
    if isinstance(draft, PlatformDraft):
        return [
            _blocking(c, m, ids)
            for c, m, ids in images.problems(draft.installations, ctx.image_products, "platform")
        ]
    if isinstance(draft, ServiceDraft):
        out: list[ImpactWarning] = []
        for profile in draft.component_profiles:
            out.extend(
                _blocking(c, m, ids)
                for c, m, ids in images.problems(profile.installations, ctx.image_products, "set")
            )
        out += [
            _problem(p, "blocking" if p.blocking else "warning")
            for p in service_builds.problems(
                draft, ctx.builds_catalog, _image_names(ctx), ctx.product_names
            )
        ]
        out += [
            _problem(p, "blocking")
            for p in chart_versions.service_problems(
                draft, ctx.chart_catalog, ctx.builds_catalog, _image_names(ctx), ctx.product_names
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
        if i.product_id and (i.installation_id, i.product_id, i.is_os_layer) not in stored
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
                "set it as the Operating system instead (or as a build's distro in the catalog).",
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


# A repository's last part that reads as a version (`1.30.9`, `v2.52.0`): a tag typed alone.
_TAG_LIKE = re.compile(r"v?\d+(\.\d+)+([-.+_][\w.-]*)?", re.IGNORECASE)


def _image_name(
    product: SoftwareProductDraft, current: SoftwareProductDraft | None = None
) -> tuple[SoftwareProductDraft, list[ImpactWarning]]:
    """D-65 note: an image product's repository typed as pulled (`postgres:16.4-bookworm`)
    or as a Docker Hub link is stored in full (`docker.io/library/postgres`); a tag or
    digest typed with it belongs on the image's builds, so the preview says so. A new
    repository whose name reads as a version (`1.30.9`) is likely a tag typed alone."""
    text = (product.image_repository or "").strip()
    if product.package_type != PackageType.IMAGE or not text:
        return product, []
    try:
        name = image_names.parse(text)
    except image_names.InvalidImageName as exc:
        message = f"The Image field holds {text}: {exc}"
        return product, [_blocking("invalid_image_name", message, [product.product_id])]
    product = product.model_copy(update={"image_repository": name.repository})
    out: list[ImpactWarning] = []
    short = image_names.last_part(name.repository)
    changed = current is None or (current.image_repository or "") != name.repository
    if changed and _TAG_LIKE.fullmatch(short):
        out.append(
            ImpactWarning(
                code="image_repository_looks_like_tag",
                severity="warning",
                message=f"The image repository {name.repository} ends in {short}, which "
                "looks like a tag. Give the image's name (such as docker.io/library/nginx) "
                f"and record {short} as a build.",
                affected_ids=[product.product_id],
            )
        )
    dropped = [v for v in (name.tag and f"tag {name.tag}", name.digest and "digest") if v]
    if not dropped:
        return product, out
    return product, out + [
        ImpactWarning(
            code="image_tag_not_stored",
            severity="info",
            message=f"The catalog keeps the repository {name.repository}. Record the "
            f"{' and '.join(dropped)} on the image's builds.",
            affected_ids=[product.product_id],
        )
    ]


def _nvd_cpe(product: SoftwareProductDraft) -> tuple[SoftwareProductDraft, list[ImpactWarning]]:
    """D-89 §2: the CPE is stored as `vendor:product`, lowercased; a whole CPE 2.3 name
    pasted from NVD keeps only those two. A bad format blocks (`nvd_cpe_invalid`)."""
    text = (product.nvd_cpe or "").strip()
    if not text:
        return (product.model_copy(update={"nvd_cpe": None}) if product.nvd_cpe else product), []
    try:
        cpe = vulnerabilities.parse_cpe(text)
    except vulnerabilities.InvalidCpe as exc:
        return product, [_blocking("nvd_cpe_invalid", str(exc), [product.product_id])]
    return product.model_copy(update={"nvd_cpe": cpe}), []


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


def _problem(
    p: builds.Problem | service_builds.Problem | chart_versions.Problem, severity: Severity
) -> ImpactWarning:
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
    out += _kept_on_first_copy(current, proposed, ctx, names)
    out += _tag_contents_impacts(current, proposed, ctx, names)
    odd = sorted(
        f"{v.strip()} ({ctx.product_names.get(pid, pid)})"
        for pid, v in proposed.version_variables.items()
        if v.strip() and not image_config.well_named(v)
    )
    if odd:
        out.append(
            ImpactWarning(
                code="version_variable_name",
                severity="warning",
                message=(
                    f"TPS reads only variables named <NAME>_VERSION from an image's build "
                    f"steps, so {', '.join(odd)} is never read."
                ),
                affected_ids=[proposed.product_id],
            )
        )
    if proposed.image_source == ImageSource.EXTERNAL:
        before = list(current.builds) if current else []
        no_distro = [  # builds this save adds or changes
            k
            for k, b in builds.product_keys(proposed)
            if b not in before and b.contents and not any(c.distro for c in b.contents)
        ]
        if no_distro:
            which = ", ".join(builds.shown(k, names) for k in no_distro)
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
    runs blocks, naming the services. D-86: a copy of a repeated tag is a build of its own:
    a reference keeps working when it still resolves to a build after the save."""
    if current is None:
        return []
    pid = current.product_id
    before = ctx.builds_catalog
    after = (
        builds.with_draft(before, proposed)
        if proposed is not None and proposed.package_type == PackageType.IMAGE
        else builds.without(before, pid)
    )

    def gone_by(refs: Mapping[builds.Key, Sequence[str]]) -> dict[builds.Key, list[str]]:
        out: dict[builds.Key, list[str]] = {}
        for r, users in refs.items():
            if r.product_id != pid or not users:
                continue
            g = builds.broken(pid, r.tag, r.digest or None, before, after)
            if g is not None:
                hit = out.setdefault(g, [])
                hit += [u for u in users if u not in hit]
        return out

    run = gone_by(ctx.build_users)
    out: list[ImpactWarning] = []
    if run:
        gone = [
            f"{builds.shown(k, names)} is run by {', '.join(u)}" for k, u in sorted(run.items())
        ]
        who = list(dict.fromkeys(u for _, users in sorted(run.items()) for u in users))
        out.append(
            _blocking(
                "build_run_by_service",
                f"{'; '.join(gone)}. Move those services to another build first.",
                who,
            )
        )
    # D-76: a build a catalog chart version deploys stays until that version changes.
    named = chart_versions.build_named_by(gone_by(ctx.chart_build_users), names)
    if named is not None:
        out.append(_problem(named, "blocking"))
    return out


def _kept_on_first_copy(
    current: SoftwareProductDraft | None,
    proposed: SoftwareProductDraft,
    ctx: ChangeContext,
    names: Mapping[str, str],
) -> list[ImpactWarning]:
    """D-86: a save that records a tag a second time warns with the references naming it
    with no digest: they stay on the copy listed first."""
    tags = builds.newly_repeated(current, proposed)
    if not tags:
        return []
    pid = proposed.product_id
    live = builds.with_draft(ctx.builds_catalog, proposed)
    out: list[ImpactWarning] = []
    for t in tags:
        first = live.firsts.get((pid, t))
        if first is None:
            continue
        services = sorted(
            {
                u
                for r, users in ctx.build_users.items()
                if r[:2] == (pid, t) and not r.digest
                for u in users
            }
        )
        charts = sorted(
            {
                u
                for r, users in ctx.chart_build_users.items()
                if r[:2] == (pid, t) and not r.digest
                for u in users
            }
        )
        custom = sorted(
            {
                builds.shown(k, names)
                for k, b in live.builds.items()
                for r in (b.base_build, *(s.build for s in b.build_stages))
                if live.source(k[0]) == ImageSource.CUSTOM
                and r is not None
                and (r.product_id, r.tag.strip()) == (pid, t)
                and not r.digest
            }
        )
        parts = [
            f"{_count(len(xs), noun)} ({', '.join(xs)})"
            for xs, noun in (
                (services, "service"),
                (charts, "chart version"),
                (custom, "custom build"),
            )
            if xs
        ]
        if not parts:
            continue
        one = len(services) + len(charts) + len(custom) == 1
        verb, stay = ("runs", "it stays") if one else ("run", "they stay")
        out.append(
            ImpactWarning(
                code="build_kept_on_first_copy",
                severity="warning",
                message=(
                    f"{' and '.join(parts)} {verb} {names.get(pid, pid)} {t} with no digest: "
                    f"{stay} on {builds.label(first)}. Pick a copy for any that runs another."
                ),
                affected_ids=[pid, *services],
            )
        )
    return out


def _count(n: int, noun: str) -> str:
    return f"{n} {noun}" if n == 1 else f"{n} {noun}s"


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
    old = list(current.builds) if current else []
    out: list[str] = []
    for k, b in builds.product_keys(proposed):
        if b in old or not b.contents:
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
                    f"{builds.shown(k, names)}'s tag names "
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
    if req.target_type == "risk_acceptance":
        raise ValueError("risk acceptances are previewed by domain/acceptances.py")
    target: TargetType = req.target_type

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
            _removal_impacts(target, req.target_id, ctx, current),
        )
        return Evaluation(preview=preview, effective=None)

    proposed = DRAFT_TYPES[target].model_validate(req.payload)
    impacts: list[ImpactWarning] = []
    payload_id = getattr(proposed, ID_FIELD[target])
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
        proposed, name_impacts = _image_name(
            proposed, current if isinstance(current, SoftwareProductDraft) else None
        )
        impacts.extend(name_impacts)
        proposed, removed = sources.normalize(proposed)
        proposed, cpe_impacts = _nvd_cpe(proposed)
        impacts.extend(cpe_impacts)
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
    if isinstance(current, ServiceDraft) and isinstance(proposed, ServiceDraft):
        # The proposal, not the effective draft: a fork renames its charts.
        impacts.extend(
            _problem(p, "warning")
            for p in chart_versions.override_checks(current, proposed, ctx.product_names)
        )
    impacts.extend(_image_impacts(effective, ctx))
    if isinstance(effective, ServiceDraft):
        impacts.extend(
            _blocking("helm_release_twice", m, ids)
            for m, ids in helm.releases_twice(effective, ctx.helm_releases)
        )
    impacts.extend(_os_impacts(effective, current, ctx))
    impacts.extend(_advisory_impacts(effective))
    if isinstance(effective, SoftwareProductDraft):
        impacts.extend(_source_impacts(effective))
    if isinstance(current, SoftwareProductDraft) and isinstance(effective, SoftwareProductDraft):
        impacts.extend(_catalog_impacts(current, effective, ctx))
    if isinstance(effective, SoftwareProductDraft):
        before = current if isinstance(current, SoftwareProductDraft) else None
        impacts.extend(_build_impacts(before, effective, ctx))
        # D-76: a chart product's versions and the images they deploy.
        impacts.extend(
            _problem(p, "blocking" if p.blocking else "warning")
            for p in chart_versions.product_problems(
                before,
                effective,
                ctx.builds_catalog,
                _image_names(ctx),
                ctx.product_names,
                ctx.chart_version_users,
            )
        )

    preview = preview_of(diff(_dump(current), _dump(effective)), impacts)
    return Evaluation(preview=preview, effective=effective)
