"""Duplicate a platform, service or instance (SPEC §2.4, D-24).

Pure: the service layer supplies the IDs already in use. The result is an unsaved draft;
names and IDs that need review are listed as diff-style paths
(`instances[irrd-sea-2-instance].display_name`). Assessment notes are never copied.
"""

from collections.abc import Collection, Mapping
from typing import Literal

from tps.domain import ids
from tps.schemas.inventory import (
    ChartInstallation,
    ComponentProfile,
    OperationalAssessment,
    PlatformDraft,
    ServiceDraft,
    ServiceInstance,
    SoftwareInstallation,
)

JiraChoice = Literal["shared", "separate"]
COPY_SUFFIX = " (copy)"


def _no_notes(assessment: OperationalAssessment) -> OperationalAssessment:
    return assessment.model_copy(update={"notes": None})


def _installations(
    items: list[SoftwareInstallation], charts: dict[str, str]
) -> list[SoftwareInstallation]:
    return [
        i.model_copy(
            update={
                "assessment": _no_notes(i.assessment),
                "owner_chart_installation_id": charts.get(
                    i.owner_chart_installation_id or "", i.owner_chart_installation_id
                ),
            },
            deep=True,
        )
        for i in items
    ]


def _jira(current: str | None, choice: JiraChoice) -> str | None:
    return current if choice == "shared" else None


class _Allocator:
    """Hands out fresh IDs, unique against existing IDs and those already handed out."""

    def __init__(self, existing: Collection[str]) -> None:
        self.taken = set(existing)

    def __call__(self, base: str) -> str:
        new = ids.unique_id(base, self.taken)
        self.taken.add(new)
        return new


def _charts(
    items: list[ChartInstallation], alloc: _Allocator, mapping: dict[str, str]
) -> list[ChartInstallation]:
    out: list[ChartInstallation] = []
    for c in items:
        new_id = alloc(c.chart_installation_id)
        mapping[c.chart_installation_id] = new_id
        out.append(c.model_copy(update={"chart_installation_id": new_id}, deep=True))
    return out


def duplicate_platform(
    src: PlatformDraft, existing_platform_ids: Collection[str], jira: JiraChoice
) -> tuple[PlatformDraft, list[str]]:
    new_id = ids.platform_id(src.display_name, src.category, existing_platform_ids)
    draft = src.model_copy(
        update={
            "platform_id": new_id,
            "display_name": src.display_name + COPY_SUFFIX,
            "jira_component": _jira(src.jira_component, jira),
            "installations": _installations(src.installations, {}),
            "assessment": _no_notes(src.assessment),
        },
        deep=True,
    )
    review = ["display_name", "platform_id"]
    if jira == "separate":
        review.append("jira_component")
    return PlatformDraft.model_validate(draft.model_dump()), review


def duplicate_service(
    src: ServiceDraft,
    existing: Mapping[str, Collection[str]],
    jira: JiraChoice,
) -> tuple[ServiceDraft, list[str]]:
    """`existing` maps "service", "profile", "instance", "chart_installation" to IDs in use."""
    service_id = ids.plain_id(src.display_name, existing.get("service", ()))
    profile_alloc = _Allocator(existing.get("profile", ()))
    instance_alloc = _Allocator(existing.get("instance", ()))
    chart_alloc = _Allocator(existing.get("chart_installation", ()))
    review = ["display_name", "service_id"]
    if jira == "separate":
        review.append("jira_component")

    profile_map: dict[str, str] = {}
    chart_map: dict[str, str] = {}
    instances: list[ServiceInstance] = []
    for inst in src.instances:
        new_id = instance_alloc(inst.instance_id)
        charts = _charts(inst.chart_installations, chart_alloc, chart_map)
        instances.append(
            inst.model_copy(
                update={"instance_id": new_id, "chart_installations": charts}, deep=True
            )
        )
        review += [f"instances[{new_id}].instance_id", f"instances[{new_id}].display_name"]

    profiles: list[ComponentProfile] = []
    for prof in src.component_profiles:
        new_id = profile_alloc(prof.profile_id)
        profile_map[prof.profile_id] = new_id
        profiles.append(
            ComponentProfile(
                profile_id=new_id,
                display_name=prof.display_name,
                installations=_installations(prof.installations, chart_map),
            )
        )
        review.append(f"component_profiles[{new_id}].profile_id")

    instances = [
        i.model_copy(
            update={
                "component_profile_id": profile_map.get(
                    i.component_profile_id, i.component_profile_id
                )
            }
        )
        for i in instances
    ]
    draft = ServiceDraft(
        service_id=service_id,
        display_name=src.display_name + COPY_SUFFIX,
        team_id=src.team_id,
        jira_component=_jira(src.jira_component, jira),
        component_profiles=profiles,
        instances=instances,
        assessment=_no_notes(src.assessment),
    )
    return draft, review


def duplicate_instance(
    src: ServiceDraft,
    instance_id: str,
    existing: Mapping[str, Collection[str]],
) -> tuple[ServiceDraft, list[str]]:
    """Add a copy of one instance to its service. The copy shares the source's profile;
    editing it later goes through the D-12 shared-profile choice. Jira attribution of an
    instance comes from the service + host platform components, so there is no Jira choice."""
    source = next((i for i in src.instances if i.instance_id == instance_id), None)
    if source is None:
        raise KeyError(instance_id)
    taken = set(existing.get("instance", ())) | {i.instance_id for i in src.instances}
    new_id = ids.instance_id(source.display_name, taken)
    chart_alloc = _Allocator(
        set(existing.get("chart_installation", ()))
        | {c.chart_installation_id for i in src.instances for c in i.chart_installations}
    )
    copy = source.model_copy(
        update={
            "instance_id": new_id,
            "display_name": source.display_name + COPY_SUFFIX,
            "chart_installations": _charts(source.chart_installations, chart_alloc, {}),
        },
        deep=True,
    )
    draft = src.model_copy(update={"instances": [*src.instances, copy]}, deep=True)
    review = [f"instances[{new_id}].instance_id", f"instances[{new_id}].display_name"]
    return ServiceDraft.model_validate(draft.model_dump()), review
