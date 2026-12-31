"""D-73 (M54): services run catalog builds; Local host platforms. D-74 (M59): a set runs
several containers; Helm release names are unique per platform and namespace."""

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
        builds=[
            python_build("3.12.16-slim", "3.12.16"),
            python_build("3.12.15-slim", "3.12.15"),
        ],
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


IRRD = {"name": "irrd", "image": {"product_id": "arin-irrd4-image", "tag": "2026.12.1"}}
POSTGRES = {
    "name": "postgres",
    "image": {"product_id": "postgres-image", "tag": "14.3-bullseye"},
}


def irrd_service(sea_tag: str | None = "2026.11.3", items=(), containers=(IRRD,)):
    s = service(
        "irrd",
        {"shared": list(items)},
        [
            ("irrd-iad-instance", "vm-host", "shared"),
            ("irrd-sea-instance", "vm-host", "shared"),
        ],
    )
    profiles = [
        {**p.model_dump(), "containers": list(containers)} for p in s.component_profiles
    ]
    instances = [
        {
            **i.model_dump(),
            "container_builds": (
                {"irrd": sea_tag}
                if sea_tag and i.instance_id == "irrd-sea-instance"
                else {}
            ),
        }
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

    def own(i):
        return [(c.name, c.reference, c.own) for c in i.containers]

    assert own(iad) == [("irrd", "arin-irrd4:2026.12.1", False)]
    assert own(sea) == [("irrd", "arin-irrd4:2026.11.3", True)]

    def versions(i):
        return {e.product_id: e.recorded_version for e in i.installations}

    assert versions(iad) == {"python": "3.12.16", "debian": "12", "irrd": "4.2.9"}
    assert versions(sea) == {"python": "3.12.15", "debian": "12", "irrd": "4.2.8"}
    origins = {e.product_id: (e.build_origin, e.from_build) for e in sea.installations}
    assert origins == {
        "python": ("base", "python:3.12.15-slim"),
        "debian": ("base", "python:3.12.15-slim"),
        "irrd": ("added", "arin-irrd4:2026.11.3"),
    }
    (b,) = sea.base_images
    assert (b.reference, b.build, b.image_source, b.distro_known, b.container) == (
        "arin-irrd4:2026.11.3",
        True,
        "custom",
        True,
        "irrd",
    )
    # A custom image's tags are never asked of a registry, and never "Tags not checked".
    assert (b.tags_not_checked, b.update_unconfirmed) == (None, False)


def test_findings_name_the_build_and_split_by_instance():
    s = irrd_snap()
    (item,) = report.service_attention(s.services)
    got = [
        (f.recorded_version, f.image_reference, f.instance_names) for f in item.findings
    ]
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
    assert [
        (u.product_display_name, u.update_to) for u in split.services[0].updates
    ] == [("arin-irrd4", "2026.12.1")]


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
                {**s.component_profiles[0].model_dump(), "containers": [POSTGRES]}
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
    (c,) = sea.containers
    assert c.problem == "arin-irrd4:2025.1.1 is not a build in the catalog."


def test_instance_build_wins_over_the_sets_default():
    s = irrd_service(containers=(IRRD, POSTGRES))
    profile = s.component_profiles[0]
    iad, sea = s.instances

    def run(i):
        return [
            (r.container, r.key, r.own)
            for r in service_builds.instance_builds(profile, i, builds.catalog(PRODUCTS_D73))
        ]

    assert run(iad) == [
        ("irrd", builds.Key("arin-irrd4-image", "2026.12.1"), False),
        ("postgres", builds.Key("postgres-image", "14.3-bullseye"), False),
    ]
    assert run(sea) == [
        ("irrd", builds.Key("arin-irrd4-image", "2026.11.3"), True),
        ("postgres", builds.Key("postgres-image", "14.3-bullseye"), False),
    ]
    bare = ServiceInstance(
        instance_id="x",
        display_name="x",
        hosting_platform_id="h",
        component_profile_id="p",
    )
    assert service_builds.instance_builds(None, bare, builds.catalog(())) == []


# --- Several containers (D-74) ---


def test_irrd_and_postgres_on_one_vm_with_sea_overriding_irrd():
    s = snap(
        [HOST],
        [irrd_service(containers=(IRRD, POSTGRES))],
        evidence=EV,
        products=PRODUCTS_D73,
    )
    iad, sea = s.services[0].instances
    assert [(c.name, c.reference, c.own) for c in sea.containers] == [
        ("irrd", "arin-irrd4:2026.11.3", True),
        ("postgres", "postgres:14.3-bullseye", False),
    ]
    assert [(b.container, b.reference) for b in sea.base_images] == [
        ("irrd", "arin-irrd4:2026.11.3"),
        ("postgres", "postgres:14.3-bullseye"),
    ]
    assert {i.installation_id for i in sea.installations} >= {
        "build:irrd:arin-irrd4-image:2026.11.3/irrd",
        "build:postgres:postgres-image:14.3-bullseye/postgresql",
    }
    # One set, different builds: the two instances group apart.
    assert iad.software_group != sea.software_group
    # An external build's own contents are neither from a base nor added by the team.
    pg_ref = sea.base_images[1].installation_id
    pg = [i for i in sea.installations if i.image_installation_id == pg_ref]
    assert {(i.product_id, i.build_origin, i.from_build) for i in pg} == {
        ("postgresql", None, None),
        ("debian", None, None),
    }
    # PostgreSQL runs the same build on both: one finding (Debian 11 past its end) for both.
    (item,) = report.service_attention(s.services)
    deb11 = [
        f
        for f in item.findings
        if (f.product_id, f.recorded_version) == ("debian", "11")
    ]
    assert [f.instance_ids for f in deb11] == [
        ["irrd-iad-instance", "irrd-sea-instance"]
    ]
    same = snap(
        [HOST],
        [irrd_service(sea_tag=None, containers=(IRRD, POSTGRES))],
        evidence=EV,
        products=PRODUCTS_D73,
    )
    a, b = same.services[0].instances
    assert a.software_group == b.software_group


def test_one_image_in_two_containers_stays_apart():
    two = (
        {"name": "postgres-main", "image": POSTGRES["image"]},
        {"name": "postgres-legacy", "image": POSTGRES["image"]},
    )
    s = snap(
        [HOST],
        [irrd_service(sea_tag=None, containers=two)],
        evidence=EV,
        products=PRODUCTS_D73,
    )
    iad = s.services[0].instances[0]
    assert [b.installation_id for b in iad.base_images] == [
        "build:postgres-main:postgres-image:14.3-bullseye",
        "build:postgres-legacy:postgres-image:14.3-bullseye",
    ]
    assert [i.product_id for i in iad.installations].count("postgresql") == 2
    assert not any(
        sev == "blocking"
        for _, sev in _codes(irrd_service(sea_tag=None, containers=two))
    )


def test_missing_data_names_the_container():
    noname = [
        *PRODUCTS_D73,
        product(
            "slim-image",
            "slim",
            "image",
            image_repository="docker.io/library/slim",
            builds=[
                {
                    "tag": "1",
                    "contents": [{"product_id": "python", "version": "3.12.16"}],
                }
            ],
        ),
    ]
    c = {"name": "worker", "image": {"product_id": "slim-image", "tag": "1"}}
    s = snap([HOST], [irrd_service(containers=(IRRD, c))], evidence=EV, products=noname)
    (m,) = gaps.missing_data_view(s).base_image_distro.records
    assert (m.container, m.reference, m.instance_names) == (
        "worker",
        "slim:1",
        ["IRRD-IAD-INSTANCE", "IRRD-SEA-INSTANCE"],
    )


def test_preview_container_names():
    twice = (IRRD, {**POSTGRES, "name": "irrd"})
    assert ("container_name_twice", "blocking") in _codes(
        irrd_service(containers=twice)
    )
    bad = ({**IRRD, "name": "-irrd"}, {**POSTGRES, "name": "p"})
    assert ("container_name_format", "blocking") in _codes(irrd_service(containers=bad))
    ok = ({**IRRD, "name": "irrd_4.web-1"},)
    assert ("container_name_format", "blocking") not in _codes(
        irrd_service(sea_tag=None, containers=ok)
    )


def test_preview_blocks_an_own_build_for_a_container_the_set_lacks():
    s = irrd_service()
    s = s.model_validate(
        {
            **s.model_dump(),
            "instances": [
                {**s.instances[0].model_dump(), "container_builds": {"nginx": "1.27"}},
                s.instances[1].model_dump(),
            ],
        }
    )
    (w,) = [i for i in _preview(s) if i.code == "instance_build_unknown_container"]
    assert (w.severity, w.affected_ids) == ("blocking", ["irrd-iad-instance"])
    assert "build 1.27 for nginx" in w.message


# --- Helm release names (D-74) ---


def _charted(releases, instances=(("a", "okd"),), sid="svc"):
    """releases: (chart ID, release name, namespace) on one set; instances: (id, platform)."""
    charts = [
        {
            "chart_installation_id": cid,
            "product_id": "prom-chart",
            "chart_version": "1.0.0",
            "release_name": name,
            "namespace": ns,
        }
        for cid, name, ns in releases
    ]
    # The fixture gathers a set's charts from its instances: give them to the first only.
    return service(
        sid,
        {"set": []},
        [(i, p, "set", charts if n == 0 else []) for n, (i, p) in enumerate(instances)],
    )


def _helm_codes(draft, others=()):
    req = ChangeRequest(
        target_type="service",
        target_id=draft.service_id,
        operation="upsert",
        base_revision=0,
        payload=draft.model_dump(mode="json", exclude={"meta"}),
    )
    ctx = _ctx(helm_releases=list(others))
    return [
        i
        for i in changes.evaluate(req, None, ctx).preview.impacts
        if i.code == "helm_release_twice"
    ]


def test_two_releases_of_one_chart():
    # One namespace, two release names: fine; one name in two namespaces: fine.
    assert (
        _helm_codes(_charted([("c1", "prom-a", "mon"), ("c2", "prom-b", "mon")])) == []
    )
    assert _helm_codes(_charted([("c1", "prom", "mon"), ("c2", "prom", "mon-2")])) == []
    (w,) = _helm_codes(_charted([("c1", "prom", "mon"), ("c2", "prom", "mon")]))
    assert (w.severity, w.affected_ids) == ("blocking", ["c1", "c2"])
    assert 'Release "prom" in namespace mon is on okd 2 times' in w.message


def test_a_shared_set_on_two_instances_of_one_cluster():
    one = _charted([("c1", "prom", "mon")], instances=(("a", "okd"), ("b", "okd")))
    (w,) = _helm_codes(one)
    assert w.affected_ids == ["c1"]
    apart = _charted([("c1", "prom", "mon")], instances=(("a", "okd"), ("b", "okd-2")))
    assert _helm_codes(apart) == []


def test_a_release_repeated_across_two_services_on_one_cluster():
    from tps.domain import helm

    other = helm.Release("iad-okd-primary", "rrdp", "rrdp", "rrdp-other")
    mine = _charted([("c1", "rrdp", "rrdp")], instances=(("a", "iad-okd-primary"),))
    (w,) = _helm_codes(mine, [other])
    assert w.severity == "blocking"
    assert w.message.startswith(
        'Release "rrdp" in namespace rrdp is on iad-okd-primary 2 times, and in rrdp-other.'
    )
    elsewhere = helm.Release("sea-okd-primary", "rrdp", "rrdp", "rrdp-other")
    assert _helm_codes(mine, [elsewhere]) == []


# --- Local host ---


def test_local_host_ids_and_no_os_gap():
    assert (
        ids.platform_id("CI runner", PlatformCategory.LOCAL_HOST) == "ci-runner-local"
    )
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
        image_products=frozenset(
            p.product_id for p in PRODUCTS_D73 if p.package_type == "image"
        ),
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
    assert ("build_not_in_catalog", "blocking") in _codes(
        irrd_service(sea_tag="2025.1.1")
    )
    s = irrd_service()
    s = s.model_validate(
        {
            **s.model_dump(),
            "component_profiles": [
                {
                    **s.component_profiles[0].model_dump(),
                    "containers": [
                        {"name": "irrd", "image": {"product_id": "irrd", "tag": "1"}}
                    ],
                }
            ],
        }
    )
    assert ("build_not_image", "blocking") in _codes(s)


def test_preview_warns_on_content_beside():
    codes = _codes(irrd_service(items=[inst("irrd", "irrd", "4.2.9")]))
    assert ("build_content_listed_beside", "warning") in codes


def test_preview_blocks_an_instance_build_without_a_set_image():
    assert ("instance_build_unknown_container", "blocking") in _codes(
        irrd_service(containers=())
    )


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
        build_users={builds.Key("arin-irrd4-image", "2026.11.3"): ["irrd"]},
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

    got = image_tags.tags_in_use(PRODUCTS_D73)
    assert got == {
        "python-image": {"3.12.16-slim", "3.12.15-slim"},
        "postgres-image": {"14.3-bullseye"},
    }
