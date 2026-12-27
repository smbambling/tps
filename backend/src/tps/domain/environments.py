"""The managed Environments list (D-43): rules for list edits, instance values and Replace.

Pure: the service layer supplies the stored list and the instances that use each value.
"""

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence

from tps.schemas.changesets import ChangePreview, FieldDiff, ImpactWarning
from tps.schemas.environments import EnvironmentInstance, EnvironmentUse
from tps.schemas.inventory import ServiceDraft

DEFAULT_ENVIRONMENTS: tuple[str, ...] = ("production", "staging", "development", "test")
TARGET_ID = "environments"


def normalize(values: Iterable[str]) -> list[str]:
    """Trimmed, non-empty values in their given order (duplicates kept for the preview)."""
    return [" ".join(v.split()) for v in values if v.strip()]


def _label(i: EnvironmentInstance) -> str:
    return f"{i.service_name} {i.instance_name}"


def in_use(
    uses: Mapping[str, Sequence[EnvironmentInstance]], values: Sequence[str]
) -> list[EnvironmentUse]:
    """Every value instances use, list values first in list order, then the others A–Z."""
    listed = set(values)
    order = {v: n for n, v in enumerate(values)}
    out = [
        EnvironmentUse(value=v, on_list=v in listed, instances=list(insts))
        for v, insts in uses.items()
        if insts
    ]
    return sorted(out, key=lambda u: (not u.on_list, order.get(u.value, 0), u.value.casefold()))


def case_renames(current: Sequence[str], proposed: Sequence[str]) -> dict[str, str]:
    """Saved values the edit only re-capitalises (`production` → `Production`): old → new.

    Such a value can't be renamed with Replace, since the list can't hold both spellings,
    so the list save renames it on the instances that use it as well. Any other rename of a
    value in use is a removal plus an addition: blocked, done with Replace (D-43).
    """
    values = normalize(proposed)
    added = [v for v in values if v not in current]
    out: dict[str, str] = {}
    for old in (v for v in current if v not in values):
        matches = [v for v in added if v.casefold() == old.casefold()]
        if len(matches) == 1:
            out[old] = matches[0]
    return out


def list_preview(
    *,
    current: Sequence[str],
    proposed: Sequence[str],
    base_revision: int,
    uses: Mapping[str, Sequence[EnvironmentInstance]],
) -> ChangePreview:
    """Diff + impacts for an Environments list edit."""
    values = normalize(proposed)
    impacts: list[ImpactWarning] = []
    folded = Counter(v.casefold() for v in values)
    dupes = sorted({v for v in values if folded[v.casefold()] > 1}, key=str.casefold)
    if dupes:
        impacts.append(
            ImpactWarning(
                code="duplicate_environment",
                severity="blocking",
                message="Each environment may appear once (case-insensitive).",
                affected_ids=dupes,
            )
        )
    keep = set(values)
    renames = case_renames(current, values)
    for old, new in renames.items():
        users = uses.get(old, ())
        if users:
            services = sorted({i.service_name for i in users}, key=str.casefold)
            impacts.append(
                ImpactWarning(
                    code="environment_renamed",
                    # Changes the services that use it too: the user confirms it (D-4).
                    severity="warning",
                    message=(
                        f"{len(users)} instance{'s' if len(users) != 1 else ''} in "
                        f"{', '.join(services)} move from “{old}” to “{new}”."
                    ),
                    affected_ids=[i.instance_id for i in users],
                )
            )
    for removed in [v for v in current if v not in keep and v not in renames]:
        users = uses.get(removed, ())
        if users:
            impacts.append(
                ImpactWarning(
                    code="environment_in_use",
                    severity="blocking",
                    message=(
                        f"{len(users)} instance{'s' if len(users) != 1 else ''} use "
                        f"“{removed}”: {', '.join(_label(i) for i in users)}. "
                        "Replace it with another environment first."
                    ),
                    affected_ids=[i.instance_id for i in users],
                )
            )
    diffs = (
        [
            FieldDiff(
                path="values", change_type="modified", old_value=list(current), new_value=values
            )
        ]
        if values != list(current)
        else []
    )
    diffs += [
        FieldDiff(
            path=f"services[{i.service_id}].instances[{i.instance_id}].environment",
            change_type="modified",
            old_value=old,
            new_value=new,
        )
        for old, new in renames.items()
        for i in uses.get(old, ())
    ]
    return ChangePreview(
        target_type="environments",
        target_id=TARGET_ID,
        base_revision=base_revision,
        diffs=diffs,
        impacts=impacts,
    )


def unknown_environments(
    draft: ServiceDraft, values: Iterable[str], current: ServiceDraft | None = None
) -> list[ImpactWarning]:
    """An instance value not on the list blocks the save when it is new or changed; one
    already saved (from before the list) only warns, so other edits can still be saved."""
    listed = set(values)
    before = {i.instance_id: i.environment for i in current.instances} if current else {}
    out: list[ImpactWarning] = []
    for i in draft.instances:
        if i.environment is None or i.environment in listed:
            continue
        kept = before.get(i.instance_id) == i.environment
        out.append(
            ImpactWarning(
                code="unlisted_environment" if kept else "unknown_environment",
                severity="warning" if kept else "blocking",
                message=(
                    f"“{i.environment}” on {i.display_name} is not on the Environments list. "
                    + (
                        "Replace it in Settings → Environments."
                        if kept
                        else "Choose one from the list, or add it in Settings → Environments."
                    )
                ),
                affected_ids=[i.instance_id],
            )
        )
    return out


def replace_preview(
    *,
    from_value: str,
    to_value: str,
    values: Sequence[str],
    uses: Mapping[str, Sequence[EnvironmentInstance]],
) -> ChangePreview:
    """Replace `from_value` with `to_value` on every instance that uses it."""
    users = list(uses.get(from_value, ()))
    impacts: list[ImpactWarning] = []
    if to_value not in values:
        impacts.append(
            ImpactWarning(
                code="unknown_environment",
                severity="blocking",
                message=f"“{to_value}” is not on the Environments list.",
                affected_ids=[to_value],
            )
        )
    if to_value == from_value:
        impacts.append(
            ImpactWarning(
                code="same_environment",
                severity="blocking",
                message="Choose a different environment to replace it with.",
            )
        )
    if not users:
        impacts.append(
            ImpactWarning(
                code="environment_unused",
                severity="blocking",
                message=f"No instance uses “{from_value}”.",
            )
        )
    else:
        services = sorted({i.service_name for i in users}, key=str.casefold)
        impacts.append(
            ImpactWarning(
                code="environment_replaced",
                # Changes several records at once: the user confirms it (D-4).
                severity="warning",
                message=(
                    f"{len(users)} instance{'s' if len(users) != 1 else ''} in "
                    f"{', '.join(services)} move from “{from_value}” to “{to_value}”."
                ),
                affected_ids=[i.instance_id for i in users],
            )
        )
    diffs = [
        FieldDiff(
            path=f"services[{i.service_id}].instances[{i.instance_id}].environment",
            change_type="modified",
            old_value=from_value,
            new_value=to_value,
        )
        for i in users
    ]
    return ChangePreview(
        target_type="environments",
        target_id=TARGET_ID,
        base_revision=0,
        diffs=diffs,
        impacts=impacts,
    )
