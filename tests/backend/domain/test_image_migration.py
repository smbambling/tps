"""D-73 (M57): the migration plan from image platforms and copied contents to builds."""

from datetime import UTC, datetime

from report_fixtures import inst, platform, product, service
from test_images import age_image, content, ref

from tps.domain import image_migration
from tps.schemas.evidence import ChartImagesEvidence
from tps.schemas.inventory import BuildRef, BuildSoftware

PRODUCTS = [
    product("go", "Go"),
    product("alpine", "Alpine", operating_system=True),
    product("age", "age"),
    product("postgresql", "PostgreSQL"),
    product("debian", "Debian", operating_system=True),
    product("irrd", "IRRd"),
    product("prometheus", "Prometheus"),
    product("kube-prometheus-stack", "kube-prometheus-stack", "helm-chart"),
    product("golang-image", "golang", "image", image_repository="docker.io/library/golang"),
    product("alpine-image", "alpine", "image", image_repository="docker.io/library/alpine"),
    product(
        "postgresql-image", "PostgreSQL", "image", image_repository="docker.io/library/postgres"
    ),
]
TEAMS = {"ops": "Operations"}


def run(platforms=(), services=(), products=PRODUCTS, charts=None):
    return image_migration.plan(
        products=products,
        platforms=list(platforms),
        services=list(services),
        team_names=TEAMS,
        charts=charts or {},
    )


def postgres_rows(version: str = "14.3") -> list[dict]:
    return [
        ref("postgresql-image", "postgresql-image", "14.3-bullseye"),
        content("postgresql", "postgresql", version, "postgresql-image"),
        content("debian", "debian", "11", "postgresql-image", is_os_layer=True),
    ]


def irrd(sid: str = "irrd", version: str = "14.3"):
    rows = [inst("irrd", "irrd", "4.2.9"), *postgres_rows(version)]
    return service(sid, {f"{sid}-set": rows}, [(f"{sid}-iad", "iad-vm", f"{sid}-set")])


def age_platform():
    p = platform("ops-age-image", age_image(), category="image", jira="ops-age")
    data = p.model_dump()
    data.update(display_name="ops-age", assessment={"business_criticality": "high"})
    return type(p).model_validate(data)


def test_the_ops_age_tool_image_becomes_a_custom_build_run_by_a_service_on_a_local_host():
    plan = run([age_platform()])
    by_id = {p.product_id: p for p in plan.products}
    image = by_id["ops-age-image"]
    assert (image.image_source, image.package_type) == ("custom", "image")
    (build,) = image.builds
    assert build.tag == image_migration.CUSTOM_TAG
    assert build.base_build == BuildRef(product_id="alpine-image", tag="3.20")
    assert [(s.build.product_id, s.build.tag, s.stage_name) for s in build.build_stages] == [
        ("golang-image", "1.23-alpine3.20", "builder")
    ]
    assert [(a.product_id, a.version, a.distro) for a in build.added_software] == [
        ("age", "1.2.1", False)
    ]
    # The base and the build stage become external builds holding the copied contents.
    assert [
        (b.tag, [(c.product_id, c.version, c.distro) for c in b.contents])
        for b in by_id["alpine-image"].builds
    ] == [("3.20", [("alpine", "3.20.3", True)])]
    assert by_id["golang-image"].builds[0].tag == "1.23-alpine3.20"

    (host,) = plan.platforms
    assert (host.platform_id, host.category, host.team_id) == (
        "operations-local",
        "local_host",
        "ops",
    )
    (svc,) = plan.services
    assert (svc.service_id, svc.team_id, svc.jira_component) == ("ops-age", "ops", "ops-age")
    assert svc.assessment.business_criticality == "high"
    (profile,) = svc.component_profiles
    assert profile.image == BuildRef(product_id="ops-age-image", tag="latest")
    assert profile.installations == []
    assert [(i.hosting_platform_id, i.component_profile_id) for i in svc.instances] == [
        ("operations-local", profile.profile_id)
    ]
    assert plan.remove_platforms == ["ops-age-image"]
    text = "\n".join(plan.report())
    assert "- platform ops-age-image removed" in text
    assert "build stage golang:1.23-alpine3.20 AS builder" in text


def test_an_existing_local_host_of_the_team_is_reused():
    host = platform("ci-local", category="local_host")
    plan = run([age_platform(), host])
    assert plan.platforms == []
    assert plan.services[0].instances[0].hosting_platform_id == "ci-local"


def test_irrds_postgres_becomes_an_external_build_and_the_set_names_it():
    plan = run(services=[irrd()])
    (pg,) = plan.products
    (build,) = pg.builds
    assert build.tag == "14.3-bullseye"
    assert build.contents == [
        BuildSoftware(product_id="postgresql", version="14.3"),
        BuildSoftware(product_id="debian", version="11", distro=True),
    ]
    (svc,) = plan.services
    (profile,) = svc.component_profiles
    assert profile.image == BuildRef(product_id="postgresql-image", tag="14.3-bullseye")
    # The typed image and its copied contents leave; IRRd beside it stays.
    assert [i.installation_id for i in profile.installations] == ["irrd"]
    assert plan.remove_platforms == []


def test_identical_contents_merge_into_one_build_and_a_held_build_is_reused():
    plan = run(services=[irrd("a"), irrd("b")])
    (pg,) = plan.products
    assert [b.tag for b in pg.builds] == ["14.3-bullseye"]
    assert [s.component_profiles[0].image for s in plan.services] == [
        BuildRef(product_id="postgresql-image", tag="14.3-bullseye")
    ] * 2

    held = plan.products[0]
    again = run(services=[irrd("c")], products=[*PRODUCTS[:-1], held])
    assert again.products == []  # the catalog already holds it
    assert again.services[0].component_profiles[0].image is not None
    assert "= build postgres:14.3-bullseye already in the catalog" in again.report()[1]


def test_two_services_with_differing_contents_for_one_tag_are_listed_and_left_alone():
    plan = run(services=[irrd("a"), irrd("b", version="14.5")])
    assert plan.products == [] and plan.services == []
    text = "\n".join(plan.report())
    assert "postgres:14.3-bullseye has differing contents" in text
    assert 'A set "a-set" records PostgreSQL 14.3, Debian 11 (distro)' in text
    assert 'B set "b-set" records PostgreSQL 14.5' in text
    assert "Nothing to migrate." in text


def test_a_set_with_two_container_images_gets_its_builds_but_is_listed():
    rows = [
        *postgres_rows(),
        ref("golang-image", "golang-image", "1.23"),
        content("go", "go", "1.23.4", "golang-image"),
    ]
    s = service("x", {"x-set": rows}, [("x-iad", "iad-vm", "x-set")])
    plan = run(services=[s])
    assert {p.product_id for p in plan.products} == {"postgresql-image", "golang-image"}
    assert plan.services == []
    assert "records 2 container images" in "\n".join(plan.report())


def test_an_image_platform_waits_when_its_base_build_differs():
    other = irrd()  # records alpine:3.20 nowhere; make the base differ through the catalog
    alpine = product(
        "alpine-image",
        "alpine",
        "image",
        image_repository="docker.io/library/alpine",
        builds=[{"tag": "3.20", "contents": [{"product_id": "alpine", "version": "3.20.0"}]}],
    )
    products = [p for p in PRODUCTS if p.product_id != "alpine-image"] + [alpine]
    plan = run([age_platform()], [other], products=products)
    assert plan.remove_platforms == [] and "ops-age-image" not in {
        p.product_id for p in plan.products
    }
    text = "\n".join(plan.report())
    assert "the catalog records Alpine 3.20.0" in text
    assert "Image platform ops-age waits for alpine:3.20" in text


def test_chart_components_the_charts_images_name_become_chart_builds():
    chart = {
        "chart_installation_id": "kps",
        "product_id": "kube-prometheus-stack",
        "chart_version": "58.6.1",
        "release_name": "kube-prometheus-stack",
        "namespace": "monitoring",
    }
    rows = [
        inst(
            "prometheus",
            "prometheus",
            "v2.52.0",
            owner_chart_installation_id="kps",
            provenance="chart-default",
            evidence_validity="valid",
        ),
        inst("go", "go", "1.23", owner_chart_installation_id="kps"),
    ]
    s = service("mon", {"mon-set": rows}, [("mon-iad", "iad-vm", "mon-set", [chart])])
    ev = ChartImagesEvidence(
        product_id="kube-prometheus-stack",
        chart_version="96.11.2",
        images=["quay.io/prometheus/prometheus:v3.17.0-distroless"],
        provider_name="Artifact Hub",
        retrieved_at=datetime(2026, 12, 29, tzinfo=UTC),
    )
    plan = run(services=[s], charts={"kube-prometheus-stack": ev})
    (image,) = plan.products
    assert (image.product_id, image.image_repository, image.image_source) == (
        "prometheus-image",
        "quay.io/prometheus/prometheus",
        "external",
    )
    assert image.builds[0].tag == "v2.52.0"
    assert image.builds[0].contents[0].product_id == "prometheus"
    row = plan.services[0].component_profiles[0].installations[0]
    assert (row.installation_id, row.product_id, row.recorded_version) == (
        "prometheus-image",
        "prometheus-image",
        "v2.52.0",
    )
    assert (row.owner_chart_installation_id, row.provenance, row.evidence_validity) == (
        "kps",
        "chart-default",
        "valid",
    )
    text = "\n".join(plan.report())
    assert "Go 1.23 stays a software row" not in text
    assert "chart kube-prometheus-stack: Go stays a software row" in text

    # No images read (a custom chart, or not refreshed): kept, nothing changes.
    assert run(services=[s]).services == []
