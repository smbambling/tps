from dataclasses import replace

import pytest
from pydantic import ValidationError

from tps.domain.changes import ChangeContext, apply_profile_choices, diff, evaluate
from tps.schemas.changesets import ChangeRequest, SharedProfileChoice
from tps.schemas.inventory import (
    ComponentProfile,
    PlatformDraft,
    ServiceDraft,
    ServiceInstance,
    SoftwareInstallation,
    SoftwareProductDraft,
)

CTX = ChangeContext(
    team_ids=frozenset({"ops"}),
    product_ids=frozenset({"postgresql", "k3s", "rhel"}),
    platform_ids=frozenset({"sea-vm", "iad-vm"}),
)


def pg(version: str, iid: str = "db") -> SoftwareInstallation:
    return SoftwareInstallation(
        installation_id=iid, product_id="postgresql", recorded_version=version
    )


def service(sea_profile: str = "shared", pg_version: str = "15.2") -> ServiceDraft:
    return ServiceDraft(
        service_id="irrd",
        display_name="IRRD",
        component_profiles=[
            ComponentProfile(
                profile_id="shared", display_name="Shared", installations=[pg(pg_version)]
            )
        ],
        instances=[
            ServiceInstance(
                instance_id="irrd-sea-instance",
                display_name="IRRD SEA",
                hosting_platform_id="sea-vm",
                component_profile_id=sea_profile,
            ),
            ServiceInstance(
                instance_id="irrd-iad-instance",
                display_name="IRRD IAD",
                hosting_platform_id="iad-vm",
                component_profile_id="shared",
            ),
        ],
    )


def platform(**kw) -> PlatformDraft:
    data = {
        "platform_id": "sea-vm",
        "display_name": "SEA",
        "category": "vm",
        "platform_model": "layered",
    } | kw
    return PlatformDraft.model_validate(data)


def req(target_type, target_id, payload=None, *, base=1, op="upsert", choices=()) -> ChangeRequest:
    return ChangeRequest(
        target_type=target_type,
        target_id=target_id,
        operation=op,
        base_revision=base,
        payload=payload.model_dump(mode="json") if payload is not None else {},
        shared_profile_choices=list(choices),
    )


def codes(preview) -> dict[str, str]:
    return {i.code: i.severity for i in preview.impacts}


# --- diff ---


def test_diff_keys_list_items_by_id():
    old = service().model_dump(mode="json")
    new = service(pg_version="15.20").model_dump(mode="json")
    new["instances"][0]["display_name"] = "IRRD Seattle"
    paths = {d.path: (d.old_value, d.new_value) for d in diff(old, new)}
    assert paths == {
        "component_profiles[shared].installations[db].recorded_version": ("15.2", "15.20"),
        "instances[irrd-sea-instance].display_name": ("IRRD SEA", "IRRD Seattle"),
    }


def test_diff_added_and_removed_items():
    old = {"installations": [{"installation_id": "a", "v": 1}]}
    new = {"installations": [{"installation_id": "b", "v": 2}]}
    got = [(d.path, d.change_type) for d in diff(old, new)]
    assert got == [("installations[a]", "removed"), ("installations[b]", "added")]


def test_create_diff_skips_empty_values():
    preview = evaluate(req("platform", "sea-vm", platform(), base=0), None, CTX).preview
    paths = {d.path for d in preview.diffs}
    assert "platform_id" in paths and "installations" not in paths and "jira_component" not in paths
    assert all(d.change_type == "added" for d in preview.diffs)


# --- identity ---


def test_id_locked_after_first_save():
    p = evaluate(
        req("platform", "sea-vm", platform(platform_id="renamed")), platform(), CTX
    ).preview
    assert codes(p)["id_mismatch"] == "blocking"
    assert p.is_blocked


def test_create_with_taken_id_is_blocked():
    ctx = replace(CTX, target_exists=True)
    p = evaluate(req("platform", "sea-vm", platform(), base=0), None, ctx).preview
    assert codes(p)["id_taken"] == "blocking"


def test_invalid_payload_raises():
    with pytest.raises(ValidationError):
        evaluate(
            ChangeRequest(target_type="team", target_id="t", base_revision=0, payload={"x": 1}),
            None,
            CTX,
        )


# --- references ---


def test_unknown_references_block():
    draft = platform(
        team_id="nobody", installations=[{"installation_id": "x", "product_id": "zzz"}]
    )
    p = evaluate(req("platform", "sea-vm", draft, base=0), None, CTX).preview
    assert codes(p) == {"unknown_team": "blocking", "unknown_product": "blocking"}


def test_unassigned_team_is_allowed():
    p = evaluate(req("platform", "sea-vm", platform(), base=0), None, CTX).preview
    assert not p.is_blocked


def test_service_unknown_platform_and_profile():
    draft = service(sea_profile="missing")
    draft.instances[1].hosting_platform_id = "nowhere"
    p = evaluate(req("service", "irrd", draft, base=0), None, CTX).preview
    blocked = {i.code: i.affected_ids for i in p.impacts}
    assert blocked["unknown_platform"] == ["nowhere"]
    assert blocked["unknown_profile"] == ["missing"]


def test_a_row_without_a_product_is_blocked_by_name():
    row = SoftwareInstallation(installation_id="", product_id="")
    p = evaluate(req("platform", "sea-vm", platform(installations=[row]), base=0), None, CTX)
    [i] = [i for i in p.preview.impacts if i.code == "no_product"]
    assert i.severity == "blocking" and "no product chosen" in i.message
    assert "unknown_product" not in codes(p.preview)


def test_duplicate_and_foreign_child_ids():
    draft = platform(installations=[pg("1", "db"), pg("2", "db")])
    p = evaluate(req("platform", "sea-vm", draft, base=0), None, CTX).preview
    assert codes(p)["duplicate_id"] == "blocking"
    [dup] = [i for i in p.impacts if i.code == "duplicate_id"]
    assert dup.message.startswith(
        "This platform has two software entries with the same installation ID"
    )
    assert "products: postgresql" in dup.message and dup.affected_ids == ["db"]

    ctx = replace(CTX, foreign_child_ids={"instance": frozenset({"irrd-sea-instance"})})
    p = evaluate(req("service", "irrd", service(), base=0), None, ctx).preview
    assert {i.code: i.affected_ids for i in p.impacts}["id_taken"] == ["irrd-sea-instance"]


# --- advisory ---


def test_incomplete_k3s_version_warns_but_does_not_block():
    draft = platform(
        installations=[{"installation_id": "k", "product_id": "k3s", "recorded_version": "v1.30.4"}]
    )
    p = evaluate(req("platform", "sea-vm", draft, base=0), None, CTX).preview
    assert codes(p) == {"incomplete_distro_version": "warning"}
    assert not p.is_blocked


# --- catalog ---


def test_catalog_rename_lists_every_user():
    old = SoftwareProductDraft(product_id="nginx", display_name="nginx", purpose="proxy")
    new = old.model_copy(update={"display_name": "Nginx"})
    ctx = replace(CTX, product_usage={"nginx": ["irrd", "sea-vm"]})
    p = evaluate(req("software_product", "nginx", new), old, ctx).preview
    (impact,) = p.impacts
    assert impact.code == "catalog_shared_edit" and impact.severity == "info"
    assert impact.affected_ids == ["irrd", "sea-vm"]
    assert "nginx → Nginx" in impact.message


# --- removal ---


def test_remove_platform_hosting_instances_is_blocked():
    ctx = replace(CTX, hosted_instances={"sea-vm": ["irrd-sea-instance"]})
    p = evaluate(req("platform", "sea-vm", op="remove"), platform(), ctx).preview
    assert codes(p) == {"platform_in_use": "blocking"}
    assert all(d.change_type == "removed" for d in p.diffs)


def test_remove_unused_platform_keeps_history():
    p = evaluate(req("platform", "sea-vm", op="remove"), platform(), CTX).preview
    assert codes(p) == {"removal_keeps_history": "info"}


def test_remove_installed_product_is_blocked():
    ctx = replace(CTX, product_usage={"postgresql": ["irrd"]})
    old = SoftwareProductDraft(product_id="postgresql", display_name="PostgreSQL", purpose="db")
    p = evaluate(req("software_product", "postgresql", op="remove"), old, ctx).preview
    assert codes(p) == {"product_in_use": "blocking"}


def test_remove_team_lists_records_that_become_unassigned():
    from tps.schemas.inventory import TeamDraft

    ctx = replace(CTX, team_usage={"ops": ["irrd", "sea-vm"]})
    p = evaluate(req("team", "ops", op="remove"), TeamDraft(team_id="ops", display_name="Ops"), ctx)
    (impact,) = p.preview.impacts
    assert impact.code == "team_assignments_unassigned"
    assert impact.affected_ids == ["irrd", "sea-vm"]


# --- shared profiles (D-12) ---


def test_shared_profile_edit_requires_choice():
    p = evaluate(req("service", "irrd", service(pg_version="15.20")), service(), CTX).preview
    impact = next(i for i in p.impacts if i.code == "shared_profile_choice_required")
    assert impact.severity == "blocking"
    assert impact.affected_ids == ["irrd-sea-instance", "irrd-iad-instance"]


def test_unchanged_shared_profile_needs_no_choice():
    new = service()
    new.display_name = "IRRD v2"
    p = evaluate(req("service", "irrd", new), service(), CTX).preview
    assert not p.is_blocked


def test_edit_then_split_leaves_one_instance_on_the_set_and_needs_no_choice():
    """Editing a shared set, then splitting one instance off in the same draft, changes the
    set for the one instance left on it: no all/only-one choice is due (it was a dead end)."""
    proposed = service(pg_version="15.20")
    split = proposed.component_profiles[0].model_copy(
        update={"profile_id": "irrd-sea-software", "display_name": "IRRD SEA software"}
    )
    proposed.component_profiles.append(split)
    proposed.instances[0].component_profile_id = "irrd-sea-software"
    p = evaluate(req("service", "irrd", proposed), service(), CTX).preview
    assert "shared_profile_choice_required" not in codes(p)
    assert not p.is_blocked


def test_all_instances_choice_updates_shared_profile():
    choice = SharedProfileChoice(profile_id="shared", scope="all_instances")
    ev = evaluate(
        req("service", "irrd", service(pg_version="15.20"), choices=[choice]), service(), CTX
    )
    impact = next(i for i in ev.preview.impacts if i.code == "shared_profile_all_instances")
    assert impact.affected_ids == ["irrd-sea-instance", "irrd-iad-instance"]
    assert ev.effective.component_profiles[0].installations[0].recorded_version == "15.20"
    assert not ev.preview.is_blocked


def test_this_instance_choice_forks_profile():
    choice = SharedProfileChoice(
        profile_id="shared", scope="this_instance", instance_id="irrd-sea-instance"
    )
    ev = evaluate(
        req("service", "irrd", service(pg_version="15.20"), choices=[choice]), service(), CTX
    )
    assert not ev.preview.is_blocked
    profiles = {p.profile_id: p for p in ev.effective.component_profiles}
    assert profiles["shared"].installations[0].recorded_version == "15.2"
    fork = profiles["shared-irrd-sea-instance"]
    assert fork.installations[0].recorded_version == "15.20"
    assert fork.display_name == "Shared (IRRD SEA)"
    by_inst = {i.instance_id: i.component_profile_id for i in ev.effective.instances}
    assert by_inst == {"irrd-sea-instance": fork.profile_id, "irrd-iad-instance": "shared"}
    paths = {d.path for d in ev.preview.diffs}
    assert "component_profiles[shared-irrd-sea-instance]" in paths
    assert "instances[irrd-sea-instance].component_profile_id" in paths


def test_fork_id_avoids_taken_profile_ids():
    choice = SharedProfileChoice(
        profile_id="shared", scope="this_instance", instance_id="irrd-sea-instance"
    )
    out = apply_profile_choices(
        service(pg_version="15.20"), service(), [choice], {"shared-irrd-sea-instance"}
    )
    assert "shared-irrd-sea-instance-2" in {p.profile_id for p in out.component_profiles}


def test_this_instance_choice_for_wrong_instance_blocks():
    choice = SharedProfileChoice(profile_id="shared", scope="this_instance", instance_id="other")
    p = evaluate(
        req("service", "irrd", service(pg_version="15.20"), choices=[choice]), service(), CTX
    )
    assert codes(p.preview)["invalid_profile_choice"] == "blocking"


def test_new_team_is_not_an_unknown_team_reference():
    from tps.schemas.inventory import TeamDraft

    p = evaluate(
        req("team", "new", TeamDraft(team_id="new", display_name="New"), base=0), None, CTX
    )
    assert not p.preview.impacts


# --- Helm chart context (D-27) ---


def _chart_service(chart_version: str) -> dict:
    s = service().model_dump(mode="json")
    s["component_profiles"][0]["chart_installations"] = [
        {
            "chart_installation_id": "pg-release",
            "product_id": "pg-chart",
            "chart_version": chart_version,
            "release_name": "pg",
            "namespace": "db",
        }
    ]
    s["component_profiles"][0]["installations"][0].update(
        owner_chart_installation_id="pg-release",
        provenance="chart-default",
        evidence_validity="valid",
        chart_context="https://charts.test|postgresql|15.5.0",
    )
    return s


def test_chart_version_change_marks_derived_components_stale():
    from tps.domain.helm import ChartSource

    ctx = replace(
        CTX,
        product_ids=CTX.product_ids | {"pg-chart"},
        chart_sources={"pg-chart": ChartSource("https://charts.test", "postgresql")},
    )
    current = ServiceDraft.model_validate(_chart_service("15.5.0"))
    req = ChangeRequest(
        target_type="service",
        target_id="irrd",
        base_revision=1,
        payload=_chart_service("15.6.0"),
        shared_profile_choices=[SharedProfileChoice(profile_id="shared", scope="all_instances")],
    )
    ev = evaluate(req, current, ctx)
    stale = [i for i in ev.preview.impacts if i.code == "chart_context_stale"]
    assert stale and stale[0].affected_ids == ["db"]
    assert "1 derived component is stale" in stale[0].message
    assert not ev.preview.is_blocked
    inst = ev.effective.component_profiles[0].installations[0]
    assert inst.evidence_validity == "stale-chart-context"


def test_owner_chart_in_another_set_is_blocked():
    payload = _chart_service("15.5.0")
    payload["component_profiles"].append(
        {
            "profile_id": "iad",
            "display_name": "IAD",
            "installations": [
                {
                    "installation_id": "x",
                    "product_id": "postgresql",
                    "owner_chart_installation_id": "pg-release",
                }
            ],
        }
    )
    payload["instances"][1]["component_profile_id"] = "iad"
    req = ChangeRequest(target_type="service", target_id="irrd", base_revision=0, payload=payload)
    ev = evaluate(req, None, replace(CTX, product_ids=CTX.product_ids | {"pg-chart"}))
    codes = {i.code: i for i in ev.preview.impacts}
    assert codes["unknown_chart_installation"].affected_ids == ["x"]


def test_a_shared_sets_chart_change_needs_the_choice_and_only_this_instance_forks_the_chart():
    current = ServiceDraft.model_validate(_chart_service("15.5.0"))
    proposed = ServiceDraft.model_validate(_chart_service("15.6.0"))
    ctx = replace(CTX, product_ids=CTX.product_ids | {"pg-chart"})
    blocked = evaluate(req("service", "irrd", proposed), current, ctx)
    assert "shared_profile_choice_required" in codes(blocked.preview)

    choice = SharedProfileChoice(
        profile_id="shared", scope="this_instance", instance_id="irrd-sea-instance"
    )
    out = apply_profile_choices(proposed, current, [choice], (), {"pg-release-irrd-sea-instance"})
    profiles = {p.profile_id: p for p in out.component_profiles}
    assert profiles["shared"].chart_installations[0].chart_version == "15.5.0"
    fork = profiles["shared-irrd-sea-instance"]
    [chart] = fork.chart_installations
    assert (chart.chart_installation_id, chart.chart_version) == (
        "pg-release-irrd-sea-instance-2",
        "15.6.0",
    )
    assert fork.installations[0].owner_chart_installation_id == chart.chart_installation_id
    ev = evaluate(req("service", "irrd", proposed, choices=[choice]), current, ctx)
    assert not ev.preview.is_blocked


def test_values_that_no_longer_apply_are_removed_in_the_preview():
    old = SoftwareProductDraft(
        product_id="kps",
        display_name="KPS",
        purpose="",
        package_type="software",
        lifecycle_source="endoflife:kps",
        extended_support_purchased=True,
    )
    new = old.model_copy(update={"package_type": "helm-chart", "release_source": "artifacthub:a/b"})
    ev = evaluate(req("software_product", "kps", new), old, ChangeContext())
    assert codes(ev.preview)["fields_no_longer_apply"] == "warning"
    removed = {d.path for d in ev.preview.diffs if d.new_value in (None, False)}
    assert {"lifecycle_source", "extended_support_purchased"} <= removed
    assert ev.effective.lifecycle_source is None


# --- D-44 points 3 and 4: chart products and components entered by hand ---


def _chart_ctx():
    from tps.domain.helm import ChartSource

    return replace(
        CTX,
        product_ids=CTX.product_ids | {"pg-chart", "nginx"},
        chart_sources={"pg-chart": ChartSource("https://charts.test", "postgresql")},
        product_names={"pg-chart": "PG chart", "nginx": "nginx", "postgresql": "PostgreSQL"},
    )


def _all_instances(payload) -> ChangeRequest:
    return ChangeRequest(
        target_type="service",
        target_id="irrd",
        base_revision=1,
        payload=payload,
        shared_profile_choices=[SharedProfileChoice(profile_id="shared", scope="all_instances")],
    )


def test_a_new_chart_product_as_software_or_runtime_dependency_blocks():
    payload = service().model_dump(mode="json")
    payload["component_profiles"][0]["installations"] += [
        {"installation_id": "chart-sw", "product_id": "pg-chart"},
        {
            "installation_id": "app",
            "product_id": "postgresql",
            "runtime_dependencies": [{"dependency_id": "dep", "product_id": "pg-chart"}],
        },
    ]
    ev = evaluate(_all_instances(payload), service(), _chart_ctx())
    [hit] = [i for i in ev.preview.impacts if i.code == "chart_as_software"]
    assert hit.severity == "blocking" and sorted(hit.affected_ids) == ["chart-sw", "dep"]
    assert hit.message.startswith("Add PG chart under Helm charts")


def test_a_stored_chart_product_as_software_only_warns():
    payload = service().model_dump(mode="json")
    payload["component_profiles"][0]["installations"].append(
        {"installation_id": "chart-sw", "product_id": "pg-chart"}
    )
    current = ServiceDraft.model_validate(payload)
    payload["display_name"] = "IRRD 2"
    ev = evaluate(_all_instances(payload), current, _chart_ctx())
    [hit] = [i for i in ev.preview.impacts if i.code == "chart_as_software"]
    assert hit.severity == "warning" and not ev.preview.is_blocked


def test_a_chart_owns_each_product_once():
    payload = _chart_service("15.5.0")
    payload["component_profiles"][0]["installations"].append(
        {
            "installation_id": "db-2",
            "product_id": "postgresql",
            "owner_chart_installation_id": "pg-release",
        }
    )
    current = ServiceDraft.model_validate(_chart_service("15.5.0"))
    ev = evaluate(_all_instances(payload), current, _chart_ctx())
    assert codes(ev.preview)["chart_component_twice"] == "blocking"


def test_chart_version_change_names_each_component_entered_by_hand():
    def with_nginx(version: str) -> dict:
        s = _chart_service(version)
        s["component_profiles"][0]["installations"].append(
            {
                "installation_id": "nginx",
                "product_id": "nginx",
                "recorded_version": "1.27.3",
                "provenance": "manual",
                "owner_chart_installation_id": "pg-release",
            }
        )
        return s

    current = ServiceDraft.model_validate(with_nginx("15.5.0"))
    ev = evaluate(_all_instances(with_nginx("15.6.0")), current, _chart_ctx())
    [hit] = [i for i in ev.preview.impacts if i.code == "chart_manual_components"]
    assert hit.severity == "warning" and hit.affected_ids == ["nginx"]
    assert hit.message == "PG chart 15.6.0: check the version of nginx (entered for 15.5.0)."
    # Values are never changed.
    owned = {i.installation_id: i for i in ev.effective.component_profiles[0].installations}
    assert owned["nginx"].recorded_version == "1.27.3"
    # An unchanged chart version asks for nothing.
    same = evaluate(_all_instances(with_nginx("15.5.0")), current, _chart_ctx())
    assert "chart_manual_components" not in codes(same.preview)


# --- D-52: an ID that names another product ---

ID_CTX = replace(
    CTX,
    product_ids=frozenset(
        {"postgresql", "docker", "openshift", "alertmanager", "python", "rhel", "centos"}
    ),
    product_names={"docker": "Docker", "openshift": "OpenShift", "alertmanager": "Alertmanager"},
)


def _named(preview) -> list:
    return [i for i in preview.impacts if i.code == "id_names_other_product"]


def test_an_id_naming_another_product_warns_with_its_path():
    draft = platform(
        installations=[
            {"installation_id": "alertmanager", "product_id": "docker"},
            {"installation_id": "docker-2", "product_id": "openshift"},
            {"installation_id": "postgresql-2", "product_id": "postgresql"},
            {"installation_id": "pg-main", "product_id": "postgresql"},
        ]
    )
    ev = evaluate(req("platform", "sea-vm", draft), None, ID_CTX)
    hits = _named(ev.preview)
    assert [h.affected_ids for h in hits] == [
        ["installations[alertmanager].installation_id"],
        ["installations[docker-2].installation_id"],
    ]
    assert all(h.severity == "warning" for h in hits) and not ev.preview.is_blocked
    assert hits[0].message.startswith("ID alertmanager is used for Docker")


def test_stored_mismatches_and_runtime_dependencies_warn_on_any_edit():
    payload = service().model_dump(mode="json")
    payload["component_profiles"][0]["installations"].append(
        {
            "installation_id": "app",
            "product_id": "postgresql",
            "runtime_dependencies": [{"dependency_id": "alertmanager", "product_id": "python"}],
        }
    )
    current = ServiceDraft.model_validate(payload)
    payload["display_name"] = "IRRD 2"
    ev = evaluate(_all_instances(payload), current, ID_CTX)
    [hit] = _named(ev.preview)
    assert hit.affected_ids == [
        "component_profiles[shared].installations[app]"
        ".runtime_dependencies[alertmanager].dependency_id"
    ]


def test_a_duplicate_preview_shows_a_copied_mismatch():
    from tps.domain.duplicate import duplicate_platform

    src = platform(installations=[{"installation_id": "rhel", "product_id": "centos"}])
    copy, _ = duplicate_platform(src, {"sea-vm"}, "shared")
    ev = evaluate(req("platform", copy.platform_id, copy), None, ID_CTX)
    [hit] = _named(ev.preview)
    assert hit.affected_ids == ["installations[rhel].installation_id"]
