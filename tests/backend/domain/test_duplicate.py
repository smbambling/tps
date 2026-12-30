import pytest

from tps.domain.duplicate import (
    duplicate_instance,
    duplicate_platform,
    duplicate_service,
)
from tps.schemas.inventory import PlatformDraft, ServiceDraft

ASSESS = {"business_criticality": "high", "notes": "secret note"}

PLATFORM = PlatformDraft.model_validate(
    {
        "platform_id": "irrd-sea-vm",
        "display_name": "IRRD SEA",
        "category": "vm",
        "platform_model": "layered",
        "jira_component": "irrd-sea",
        "assessment": ASSESS,
        "installations": [
            {"installation_id": "os", "product_id": "rhel", "assessment": ASSESS}
        ],
    }
)

SERVICE = ServiceDraft.model_validate(
    {
        "service_id": "irrd",
        "display_name": "IRRD",
        "jira_component": "irrd",
        "assessment": ASSESS,
        "component_profiles": [
            {
                "profile_id": "irrd-shared",
                "display_name": "Shared",
                "installations": [
                    {
                        "installation_id": "db",
                        "product_id": "postgresql",
                        "owner_chart_installation_id": "irrd-chart",
                        "assessment": ASSESS,
                    }
                ],
                "chart_installations": [
                    {
                        "chart_installation_id": "irrd-chart",
                        "product_id": "irrd-chart",
                        "chart_version": "1.0.0",
                        "release_name": "irrd",
                        "namespace": "irrd",
                    }
                ],
            }
        ],
        "instances": [
            {
                "instance_id": "irrd-sea-instance",
                "display_name": "IRRD SEA",
                "hosting_platform_id": "sea-vm",
                "component_profile_id": "irrd-shared",
            }
        ],
    }
)


@pytest.mark.parametrize(
    ("jira", "expected"), [("shared", "irrd-sea"), ("separate", None)]
)
def test_platform_copy_ids_jira_and_no_notes(jira, expected):
    draft, review = duplicate_platform(PLATFORM, {"irrd-sea-vm"}, jira)
    assert draft.platform_id == "irrd-sea-vm-2"
    assert draft.display_name == "IRRD SEA (copy)"
    assert draft.jira_component == expected
    assert draft.assessment.notes is None
    assert draft.assessment.business_criticality == "high"
    assert draft.installations[0].assessment.notes is None
    assert ("jira_component" in review) == (jira == "separate")
    assert {"display_name", "platform_id"} <= set(review)
    assert PLATFORM.assessment.notes == "secret note"  # source untouched


def test_service_copy_renames_children_and_remaps_refs():
    existing = {
        "service": {"irrd"},
        "profile": {"irrd-shared"},
        "instance": {"irrd-sea-instance"},
        "chart_installation": {"irrd-chart"},
    }
    src = SERVICE.model_copy(update={"customer_facing": "yes"})
    draft, review = duplicate_service(src, existing, "shared")
    assert draft.service_id == "irrd-2"
    assert draft.jira_component == "irrd"
    assert draft.customer_facing == "yes"  # D-53: the copy keeps the answer
    inst = draft.instances[0]
    assert inst.instance_id == "irrd-sea-instance-2"
    assert inst.component_profile_id == "irrd-shared-2"
    assert draft.component_profiles[0].chart_installations[0].chart_installation_id == (
        "irrd-chart-2"
    )
    db = draft.component_profiles[0].installations[0]
    assert db.owner_chart_installation_id == "irrd-chart-2"
    assert db.assessment.notes is None and draft.assessment.notes is None
    assert "instances[irrd-sea-instance-2].display_name" in review
    assert "component_profiles[irrd-shared-2].profile_id" in review


def test_instance_copy_shares_profile_and_its_charts():
    draft, review = duplicate_instance(
        SERVICE, "irrd-sea-instance", {"instance": set()}
    )
    assert [i.instance_id for i in draft.instances] == [
        "irrd-sea-instance",
        "irrd-sea-instance-2",
    ]
    copy = draft.instances[1]
    assert copy.display_name == "IRRD SEA (copy)"
    assert copy.component_profile_id == "irrd-shared"
    # The set's charts are shared, not copied (D-42).
    assert draft.component_profiles == SERVICE.component_profiles
    assert review == [
        "instances[irrd-sea-instance-2].instance_id",
        "instances[irrd-sea-instance-2].display_name",
    ]


def test_instance_copy_unknown_instance():
    with pytest.raises(KeyError):
        duplicate_instance(SERVICE, "nope", {})
