"""D-73 (M57): the maintenance command: dry run, then one transaction with audit fields."""

import copy

from sqlalchemy import select
from test_images_api import IMAGE, _products

from tps.auth import get_current_user
from tps.db.models import PlatformRow, ReportSnapshotRow, ServiceRow, SoftwareProductRow
from tps.maintenance import images_to_builds
from tps.services import inventory


def _seed(save):
    _products(save)
    save("platform", "ops-age-image", IMAGE)
    save(
        "platform",
        "iad-vm",
        {
            "platform_id": "iad-vm",
            "display_name": "IAD",
            "category": "vm",
            "platform_model": "layered",
            "team_id": "ops",
        },
    )
    svc = {
        "service_id": "tool",
        "display_name": "Tool",
        "team_id": "ops",
        "component_profiles": [
            {
                "profile_id": "tool-set",
                "display_name": "Tool set",
                "installations": [
                    {
                        "installation_id": "alpine-image",
                        "product_id": "alpine-image",
                        "base_image": {"tag": "3.20"},
                    },
                    {
                        "installation_id": "alpine",
                        "product_id": "alpine",
                        "recorded_version": "3.20.3",
                        "is_os_layer": True,
                        "owner_image_installation_id": "alpine-image",
                    },
                ],
            }
        ],
        "instances": [
            {
                "instance_id": "tool-iad-instance",
                "display_name": "Tool IAD",
                "hosting_platform_id": "iad-vm",
                "component_profile_id": "tool-set",
            }
        ],
    }
    save("service", "tool", svc)


def test_differing_readings_of_one_tag_are_listed_and_nothing_moves(db, save):
    _seed(save)
    plan = images_to_builds.build_plan(db)
    text = "\n".join(plan.report())
    # ops-age's base differs: the platform recorded no Alpine, the service recorded 3.20.3.
    assert "alpine:3.20 has differing contents" in text
    assert "Image platform ops-age waits for alpine:3.20" in text
    assert db.get(PlatformRow, "ops-age-image") is not None


def test_apply_moves_the_image_platform_and_the_sets_image(db, save):
    _seed(save)
    # Make the two readings of alpine:3.20 agree, so both move.
    row = inventory.get_record(db, "platform", "ops-age-image")
    image = copy.deepcopy(IMAGE)
    image["installations"].append(
        {
            "installation_id": "alpine",
            "product_id": "alpine",
            "recorded_version": "3.20.3",
            "is_os_layer": True,
            "owner_image_installation_id": "alpine-image",
        }
    )
    save("platform", "ops-age-image", image, base=row.meta.revision)

    plan = images_to_builds.build_plan(db)
    assert plan.remove_platforms == ["ops-age-image"]
    user = get_current_user()
    before = set(db.scalars(select(ReportSnapshotRow.snapshot_id)))
    assert images_to_builds.apply(db, plan, user) == []
    assert set(db.scalars(select(ReportSnapshotRow.snapshot_id))) != before  # rebuilt

    assert db.get(PlatformRow, "ops-age-image") is None
    host = db.get(PlatformRow, "ops-local")
    assert (host.category, host.created_by, host.updated_by) == ("local_host", user.id, user.id)
    tool = inventory.get_record(db, "service", "tool")
    assert tool.component_profiles[0].image.model_dump() == {
        "product_id": "alpine-image",
        "tag": "3.20",
    }
    assert tool.component_profiles[0].installations == []
    assert tool.meta.revision == 2 and tool.meta.updated_by == user.id
    age = inventory.get_record(db, "service", "ops-age")
    assert age.instances[0].hosting_platform_id == "ops-local"
    custom = db.get(SoftwareProductRow, "ops-age-image")
    assert (custom.image_source, custom.created_by) == ("custom", user.id)
    assert [b.created_by for b in custom.builds] == [user.id]
    alpine = inventory.get_record(db, "software_product", "alpine-image")
    assert [b.tag for b in alpine.builds] == ["3.20"]
    assert db.get(ServiceRow, "ops-age").team_id == "ops"
    # Rerunning finds nothing left.
    assert images_to_builds.build_plan(db).changes == 0


def test_a_blocking_issue_rolls_the_whole_run_back(db, save):
    _seed(save)
    plan = images_to_builds.build_plan(db)
    assert plan.products  # golang:1.23-alpine3.20 at least
    plan.products[0] = plan.products[0].model_copy(update={"image_repository": None})
    problems = images_to_builds.apply(db, plan, get_current_user())
    assert problems and "needs its image name" in problems[0]
    assert inventory.get_record(db, "software_product", "golang-image").builds == []
    assert inventory.get_record(db, "service", "tool").meta.revision == 1
