import pytest

from tps.auth import LOCAL_USER_ID, get_current_user
from tps.schemas.changesets import ChangeRequest, SharedProfileChoice
from tps.services import changes, inventory
from tps.services.errors import Blocked, NotFound, StaleRevision


def test_create_sets_audit_and_revision(db, seeded):
    p = inventory.get_record(db, "platform", "sea-vm")
    assert p.meta.revision == 1
    assert p.meta.created_by == p.meta.updated_by == LOCAL_USER_ID
    assert p.team_id == "ops"


def test_update_bumps_revision_then_stale_is_409(db, seeded):
    payload = inventory.get_record(db, "platform", "sea-vm").model_dump(
        mode="json", exclude={"meta"}
    )
    payload["display_name"] = "Seattle"
    result = seeded("platform", "sea-vm", payload, base=1)
    assert result.revision == 2
    assert [d.path for d in result.preview.diffs] == ["display_name"]
    with pytest.raises(StaleRevision):
        seeded("platform", "sea-vm", payload, base=1)


def test_preview_does_not_write(db, seeded):
    payload = inventory.get_record(db, "team", "ops").model_dump(
        mode="json", exclude={"meta"}
    )
    payload["display_name"] = "Operations"
    req = ChangeRequest(
        target_type="team", target_id="ops", base_revision=1, payload=payload
    )
    preview = changes.preview(db, req, get_current_user())
    assert preview.diffs[0].new_value == "Operations"
    assert inventory.get_record(db, "team", "ops").display_name == "Ops"


def test_update_missing_record_is_404(db, seeded):
    with pytest.raises(NotFound):
        seeded("team", "ghost", {"team_id": "ghost", "display_name": "G"}, base=3)


def test_create_existing_id_is_blocked(seeded):
    with pytest.raises(Blocked) as exc:
        seeded("team", "ops", {"team_id": "ops", "display_name": "Dup"})
    assert "id_taken" in {i.code for i in exc.value.preview.impacts}


def test_remove_referenced_platform_is_blocked(db, seeded):
    with pytest.raises(Blocked):
        seeded("platform", "sea-vm", op="remove", base=1)
    assert inventory.get_record(db, "platform", "sea-vm")


def test_remove_service_then_platform(db, seeded):
    seeded("service", "irrd", op="remove", base=1)
    seeded("platform", "sea-vm", op="remove", base=1)
    assert [p.platform_id for p in inventory.list_records(db, "platform")] == ["iad-vm"]
    # catalog products survive record removal
    assert {p.product_id for p in inventory.list_records(db, "software_product")} == {
        "nginx",
        "postgresql",
    }


def test_remove_installed_product_is_blocked(seeded):
    with pytest.raises(Blocked):
        seeded("software_product", "postgresql", op="remove", base=1)


def test_remove_team_unassigns_and_bumps_revisions(db, seeded):
    result = seeded("team", "ops", op="remove", base=1)
    assert result.revision is None
    assert {i.code for i in result.preview.impacts} == {"team_assignments_unassigned"}
    svc = inventory.get_record(db, "service", "irrd")
    assert svc.team_id == "unassigned" and svc.meta.revision == 2
    assert inventory.get_record(db, "platform", "iad-vm").team_id == "unassigned"


def test_catalog_rename_shows_everywhere(db, seeded):
    result = seeded(
        "software_product",
        "nginx",
        {"product_id": "nginx", "display_name": "Nginx", "purpose": "x"},
        base=1,
    )
    (impact,) = result.preview.impacts
    assert impact.code == "catalog_shared_edit" and impact.affected_ids == ["irrd"]


def test_shared_profile_requires_choice(seeded, service_payload):
    service_payload["component_profiles"][0]["installations"][0]["recorded_version"] = (
        "15.20"
    )
    with pytest.raises(Blocked) as exc:
        seeded("service", "irrd", service_payload, base=1)
    assert "shared_profile_choice_required" in {
        i.code for i in exc.value.preview.impacts
    }


def test_shared_profile_all_instances(db, seeded, service_payload):
    service_payload["component_profiles"][0]["installations"][0]["recorded_version"] = (
        "15.20"
    )
    choice = SharedProfileChoice(profile_id="shared", scope="all_instances")
    seeded("service", "irrd", service_payload, base=1, choices=[choice])
    svc = inventory.get_record(db, "service", "irrd")
    assert len(svc.component_profiles) == 1
    assert svc.component_profiles[0].installations[0].recorded_version == "15.20"


def test_shared_profile_this_instance_forks(db, seeded, service_payload):
    service_payload["component_profiles"][0]["installations"][0]["recorded_version"] = (
        "10.4"
    )
    choice = SharedProfileChoice(
        profile_id="shared", scope="this_instance", instance_id="irrd-sea-instance"
    )
    seeded("service", "irrd", service_payload, base=1, choices=[choice])
    svc = inventory.get_record(db, "service", "irrd")
    versions = {
        p.profile_id: p.installations[0].recorded_version
        for p in svc.component_profiles
    }
    assert versions == {"shared": "15.2", "shared-irrd-sea-instance": "10.4"}
    assert {i.instance_id: i.component_profile_id for i in svc.instances} == {
        "irrd-sea-instance": "shared-irrd-sea-instance",
        "irrd-iad-instance": "shared",
    }
    # the fork keeps installation order and IDs (unique per owner)
    assert [i.installation_id for i in svc.component_profiles[1].installations] == [
        "db",
        "web",
    ]


def test_child_removal_and_reorder(db, seeded, service_payload):
    service_payload["instances"].pop()  # drop IAD
    service_payload["instances"][0]["display_name"] = "IRRD Seattle"
    seeded("service", "irrd", service_payload, base=1)
    svc = inventory.get_record(db, "service", "irrd")
    assert [(i.instance_id, i.display_name) for i in svc.instances] == [
        ("irrd-sea-instance", "IRRD Seattle")
    ]
    # IAD no longer hosts anything, so it can go
    seeded("platform", "iad-vm", op="remove", base=1)


def test_suggest_id(db, seeded):
    from tps.schemas.common import PlatformCategory

    assert (
        inventory.suggest_id(db, "platform", "SEA", PlatformCategory.VM) == "sea-vm-2"
    )
    assert inventory.suggest_id(db, "instance", "IRRD SEA") == "irrd-sea-instance-2"
    assert inventory.suggest_id(db, "service", "Routing") == "routing"
