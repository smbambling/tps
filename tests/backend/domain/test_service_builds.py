"""D-73 (M54): services run catalog builds; Local host platforms."""

from datetime import date

from report_fixtures import (
    PRODUCTS,
    inst,
    lifecycle,
    platform,
    product,
    release,
    service,
    snap,
)

from tps.domain import builds, changes, gaps, ids, report, service_builds
from tps.domain.evaluate import EvidenceIndex
from tps.schemas.changesets import ChangeRequest
from tps.schemas.common import PlatformCategory
from tps.schemas.inventory import ServiceInstance


def python_build(tag: str, version: str) -> dict:
    return {
        "tag": tag,
        "contents": [
            {"product_id": "python", "version": version},
            {"product_id": "debian", "version": "12", "distro": True},
        ],
    }


def irrd_build(tag: str, base: str, irrd: str, built: date | None = None) -> dict:
    return {
        "tag": tag,
        "base_build": {"product_id": "python-image", "tag": base},
        "added_software": [{"product_id": "irrd", "version": irrd}],
        "build_date": built,
    }


PRODUCTS_D73 = [
    *PRODUCTS,
    product("python", "Python"),
    product("debian", "Debian", operating_system=True),
    product("irrd", "IRRd"),
    product(
        "python-image",
        "python",
        "image",
        image_repository="docker.io/library/python",
        builds=[python_build("3.12.16-slim", "3.12.16"), python_build("3.12.15-slim", "3.12.15")],
    ),
    product(
        "arin-irrd4-image",
        "arin-irrd4",
        "image",
        image_repository="harbor.example.com/arin/arin-irrd4",
        image_source="custom",
        builds=[
            irrd_build("2026.12.1", "3.12.16-slim", "4.2.9", date(2026, 5, 20)),
            irrd_build("2026.11.3", "3.12.15-slim", "4.2.8", date(2026, 4, 2)),
        ],
    ),
    product(
        "postgres-image",
        "postgres",
        "image",
        image_repository="docker.io/library/postgres",
        builds=[
            {
                "tag": "14.3-bullseye",
                "contents": [
                    {"product_id": "postgresql", "version": "14.3"},
                    {"product_id": "debian", "version": "11", "distro": True},
                ],
            }
        ],
    ),
]

EV = EvidenceIndex(
    lifecycle={
        "debian": [
            lifecycle("debian", "12", date(2028, 6, 10)),
            lifecycle("debian", "11", date(2026, 4, 1)),  # past end on TODAY
        ],
        "irrd": [lifecycle("irrd", "4.2", date(2026, 3, 1))],  # past end on TODAY
    },
    releases={"irrd": [release("irrd", "4.2.9"), release("irrd", "4.2.8")]},
)

HOST = platform("vm-host", [inst("os", "debian", "12", is_os_layer=True)])


def irrd_service(sea_tag: str | None = "2026.11.3", items=()):
    s = service(
        "irrd",
        {"shared": list(items)},
        [("irrd-iad-instance", "vm-host", "shared"), ("irrd-sea-instance", "vm-host", "shared")],
    )
    profiles = [
        {**p.model_dump(), "image": {"product_id": "arin-irrd4-image", "tag": "2026.12.1"}}
        for p in s.component_profiles
    ]
    instances = [
        {**i.model_dump(), "build_tag": sea_tag if i.instance_id == "irrd-sea-instance" else None}
        for i in s.instances
    ]
    return s.model_validate(
        {**s.model_dump(), "component_profiles": profiles, "instances": instances}
    )


def irrd_snap(**kw):
    return snap([HOST], [irrd_service(**kw)], evidence=EV, products=PRODUCTS_D73)


def test_each_instance_shows_its_own_builds_versions():
    s = irrd_snap()
    iad, sea = s.services[0].instances
    assert (iad.build_reference, iad.build_is_own) == ("arin-irrd4:2026.12.1", False)
    assert (sea.build_reference, sea.build_is_own) == ("arin-irrd4:2026.11.3", True)
    versions = lambda i: {e.product_id: e.recorded_version for e in i.installations}  # noqa: E731
    assert versions(iad) == {"python": "3.12.16", "debian": "12", "irrd": "4.2.9"}
    assert versions(sea) == {"python": "3.12.15", "debian": "12", "irrd": "4.2.8"}
    origins = {e.product_id: (e.build_origin, e.from_build) for e in sea.installations}
    assert origins == {
        "python": ("base", "python:3.12.15-slim"),
        "debian": ("base", "python:3.12.15-slim"),
        "irrd": ("added", "arin-irrd4:2026.11.3"),
    }
    (b,) = sea.base_images
    assert (b.reference, b.build, b.image_source, b.distro_known) == (
        "arin-irrd4:2026.11.3",
        True,
        "custom",
        True,
    )
    # A custom image's tags are never asked of a registry, and never "Tags not checked".
    assert (b.tags_not_checked, b.update_unconfirmed) == (None, False)


def test_findings_name_the_build_and_split_by_instance():
    s = irrd_snap()
    (item,) = report.service_attention(s.services)
    got = [(f.recorded_version, f.image_reference, f.instance_names) for f in item.findings]
    assert sorted(got) == [
        ("4.2.8", "arin-irrd4:2026.11.3", ["IRRD-SEA-INSTANCE"]),
        ("4.2.9", "arin-irrd4:2026.12.1", ["IRRD-IAD-INSTANCE"]),
    ]


def test_one_shared_build_counts_once():
    s = irrd_snap(sea_tag=None)
    (item,) = report.service_attention(s.services)
    (f,) = item.findings
    assert (f.recorded_version, f.instance_ids) == (
        "4.2.9",
        ["irrd-iad-instance", "irrd-sea-instance"],
    )
    assert s.services[0].update_count == 0
    # SEA on its own build: IRRd 4.2.9 comes with the newer build 2026.12.1 (M55), so the
    # image counts once and IRRd's own release does not count again.
    split = irrd_snap()
    assert [(u.product_display_name, u.update_to) for u in split.services[0].updates] == [
        ("arin-irrd4", "2026.12.1")
    ]


def test_a_direct_external_build():
    s = service(
        "db",
        {"db-set": []},
        [("db-instance", "vm-host", "db-set")],
    )
    s = s.model_validate(
        {
            **s.model_dump(),
            "component_profiles": [
                {
                    **s.component_profiles[0].model_dump(),
                    "image": {"product_id": "postgres-image", "tag": "14.3-bullseye"},
                }
            ],
        }
    )
    out = snap([HOST], [s], evidence=EV, products=PRODUCTS_D73)
    (i,) = out.services[0].instances
    (b,) = i.base_images
    assert (b.reference, b.image_source, b.tags_not_checked is not None) == (
        "postgres:14.3-bullseye",
        "external",
        True,
    )
    (item,) = report.service_attention(out.services)
    (f,) = item.findings
    assert (f.product_id, f.image_reference, f.image_target) == (
        "debian",
        "postgres:14.3-bullseye",
        "tags not checked",
    )


def test_a_build_missing_from_the_catalog_names_the_problem():
    s = irrd_snap(sea_tag="2025.1.1")
    sea = s.services[0].instances[1]
    assert sea.installations == []
    assert sea.build_problem == "arin-irrd4:2025.1.1 is not a build in the catalog."


def test_instance_build_wins_over_the_sets_default():
    s = irrd_service()
    profile = s.component_profiles[0]
    iad, sea = s.instances
    assert service_builds.instance_build(profile, iad) == ("arin-irrd4-image", "2026.12.1")
    assert service_builds.instance_build(profile, sea) == ("arin-irrd4-image", "2026.11.3")
    bare = ServiceInstance(
        instance_id="x", display_name="x", hosting_platform_id="h", component_profile_id="p"
    )
    assert service_builds.instance_build(None, bare) is None


# --- Local host ---


def test_local_host_ids_and_no_os_gap():
    assert ids.platform_id("CI runner", PlatformCategory.LOCAL_HOST) == "ci-runner-local"
    assert service_builds.is_local_host("local_host")
    lh = platform("laptops", [], category="local_host")
    s = snap([lh], [], evidence=EV, products=PRODUCTS_D73)
    assert s.platforms[0].installations == []
    view = gaps.missing_data_view(s)
    # Only what any record lacks (its assessment); nothing about an OS or orchestration.
    assert view.support_dates.count == 0
    assert view.base_image_distro.count == 0


# --- Preview ---


def _ctx(**kw):
    return changes.ChangeContext(
        team_ids=frozenset({"ops"}),
        product_ids=frozenset(p.product_id for p in PRODUCTS_D73),
        platform_ids=frozenset({"vm-host"}),
        image_products=frozenset(p.product_id for p in PRODUCTS_D73 if p.package_type == "image"),
        product_names={p.product_id: p.display_name for p in PRODUCTS_D73},
        builds_catalog=builds.catalog(PRODUCTS_D73),
        **kw,
    )


def _preview(draft):
    req = ChangeRequest(
        target_type="service",
        target_id="irrd",
        operation="upsert",
        base_revision=0,
        payload=draft.model_dump(mode="json", exclude={"meta"}),
    )
    return changes.evaluate(req, None, _ctx()).preview.impacts


def _codes(draft):
    return {(i.code, i.severity) for i in _preview(draft)}


def test_preview_accepts_builds_and_warns_on_an_older_instance_build():
    codes = _codes(irrd_service())
    assert not any(sev == "blocking" for _, sev in codes), codes
    assert ("instance_older_build", "warning") in codes
    assert ("instance_older_build", "warning") not in _codes(irrd_service(sea_tag=None))


def test_preview_blocks_a_build_not_in_the_catalog():
    assert ("build_not_in_catalog", "blocking") in _codes(irrd_service(sea_tag="2025.1.1"))
    s = irrd_service()
    s = s.model_validate(
        {
            **s.model_dump(),
            "component_profiles": [
                {
                    **s.component_profiles[0].model_dump(),
                    "image": {"product_id": "irrd", "tag": "1"},
                }
            ],
        }
    )
    assert ("build_not_image", "blocking") in _codes(s)


def test_preview_blocks_two_images_and_warns_on_content_beside():
    codes = _codes(irrd_service(items=[inst("irrd", "irrd", "4.2.9")]))
    assert ("build_content_listed_beside", "warning") in codes
    codes = _codes(
        irrd_service(items=[inst("pg", "postgres-image", None, base_image={"tag": "1"})])
    )
    assert ("set_two_images", "blocking") in codes


def test_preview_blocks_an_instance_build_without_a_set_image():
    s = irrd_service()
    s = s.model_validate(
        {
            **s.model_dump(),
            "component_profiles": [{**s.component_profiles[0].model_dump(), "image": None}],
        }
    )
    assert ("instance_build_no_image", "blocking") in _codes(s)


def test_removing_a_build_a_service_runs_blocks():
    arin = next(p for p in PRODUCTS_D73 if p.product_id == "arin-irrd4-image")
    payload = arin.model_dump(mode="json", exclude={"meta"})
    payload["builds"] = payload["builds"][:1]  # drops 2026.11.3
    req = ChangeRequest(
        target_type="software_product",
        target_id=arin.product_id,
        operation="upsert",
        base_revision=1,
        payload=payload,
    )
    ctx = _ctx(
        build_users={("arin-irrd4-image", "2026.11.3"): ["irrd"]},
        software_products=frozenset({"python", "debian", "irrd", "postgresql"}),
    )
    impacts = changes.evaluate(req, arin, ctx).preview.impacts
    (w,) = [i for i in impacts if i.code == "build_run_by_service"]
    assert (w.severity, w.affected_ids) == ("blocking", ["irrd"])
    assert "arin-irrd4:2026.11.3 is run by irrd" in w.message
    removal = ChangeRequest(
        target_type="software_product",
        target_id=arin.product_id,
        operation="remove",
        base_revision=1,
    )
    codes = {i.code for i in changes.evaluate(removal, arin, ctx).preview.impacts}
    assert "build_run_by_service" in codes


def test_refresh_fetches_tags_for_external_builds_only():
    from tps.domain import image_tags

    got = image_tags.tags_in_use([], [], PRODUCTS_D73)
    assert got == {
        "python-image": {"3.12.16-slim", "3.12.15-slim"},
        "postgres-image": {"14.3-bullseye"},
    }
