"""D-73 (replacing D-65 and D-68): a container image is a catalog build a service runs.
Its reference row sits apart from the installations and rolls up its contents; a platform
never holds an image, and no typed image row or copied content is ever stored."""

from datetime import date

from report_fixtures import PRODUCTS, inst, lifecycle, platform, product, service, snap

from tps.domain import builds, changes, gaps, images, report
from tps.domain.evaluate import EvidenceIndex
from tps.schemas.changesets import ChangeRequest


def pg_products(*, distro: bool = True):
    contents = [
        {"product_id": "postgresql", "version": "16.4"},
        *(
            [{"product_id": "debian", "version": "12", "distro": True}]
            if distro
            else []
        ),
    ]
    return [
        *PRODUCTS,
        product(
            "postgres-image",
            "postgres",
            "image",
            image_repository="docker.io/library/postgres",
            builds=[{"tag": "16.4-bookworm", "contents": contents}],
        ),
        product("postgresql", "PostgreSQL"),
        product("debian", "Debian", operating_system=True),
        product("irrd", "IRRd"),
    ]


EV = EvidenceIndex(
    lifecycle={
        "debian": [lifecycle("debian", "12", date(2026, 4, 1))],  # past end on TODAY
        "postgresql": [lifecycle("postgresql", "16", date(2028, 11, 9))],
    }
)
REF = "build:app:postgres-image:16.4-bookworm"


def irrd_snap(*, distro: bool = True):
    host = platform("vm-host", [inst("os", "debian", "12", is_os_layer=True)])
    s = service(
        "irrd",
        {"shared": [inst("irrd", "irrd", "4.4.4")]},
        [
            ("irrd-iad-instance", "vm-host", "shared"),
            ("irrd-sea-instance", "vm-host", "shared"),
        ],
        images={"shared": ("postgres-image", "16.4-bookworm")},
    )
    return snap([host], [s], evidence=EV, products=pg_products(distro=distro))


def test_reference_rows_sit_apart_and_roll_up_their_contents():
    inst0 = irrd_snap().services[0].instances[0]
    assert {
        i.installation_id: i.image_installation_id for i in inst0.installations
    } == {
        f"{REF}/postgresql": REF,
        f"{REF}/debian": REF,
        "irrd": None,
    }
    (b,) = inst0.base_images
    assert (b.reference, b.distro_known, b.build) == (
        "postgres:16.4-bookworm",
        True,
        True,
    )
    assert (b.support_ends_band, b.support_end_date) == ("red", date(2026, 4, 1))


def test_findings_on_the_service_once_never_on_the_host_or_the_reference():
    s = irrd_snap()
    (item,) = report.service_attention(s.services)
    assert [(f.product_id, f.code, f.instance_ids) for f in item.findings] == [
        ("debian", "support_ended", ["irrd-iad-instance", "irrd-sea-instance"])
    ]
    # The host's own Debian is its finding; nothing from the service lands on it.
    host = report.platform_attention(s.platforms)[0]
    assert [f.installation_id for f in host.findings] == ["os"]
    assert [i.installation_id for i in s.platforms[0].installations] == ["os"]


def test_software_page_lists_instances_for_the_image_without_counting_it():
    s = irrd_snap()
    view = report.software_view(s, team_id=None, page=1, page_size=50)
    pg = {r.product_id: r for r in view.rows}["postgres-image"]
    assert [u.owner_id for u in pg.installations] == [
        "irrd-iad-instance",
        "irrd-sea-instance",
    ]
    assert pg.installations[0].installation.kind == "base_image"
    assert pg.most_at_risk.support_ends_band == "red"
    red = report.software_view(s, team_id=None, page=1, page_size=50, status="red")
    assert "postgres-image" not in {r.product_id for r in red.rows}
    svcs = report.services_view(
        s,
        team_id=None,
        page=1,
        page_size=50,
        software=report.software_filter(s, "postgres-image", None),
    )
    assert [r.service_id for r in svcs.rows] == ["irrd"]


def test_unknown_distro_reads_builds_once_per_set():
    s = irrd_snap(distro=False)
    (m,) = gaps.base_image_distro_missing(s.services)
    assert (m.record_id, m.product_id, m.tag, m.reference) == (
        "irrd",
        "postgres-image",
        "16.4-bookworm",
        "postgres:16.4-bookworm",
    )
    assert m.instance_names == ["IRRD-IAD-INSTANCE", "IRRD-SEA-INSTANCE"]
    assert gaps.gap_counts(s, team_id=None).base_image_distro == 1
    assert gaps.missing_data_view(s, q="sea").base_image_distro.count == 1
    assert gaps.missing_data_view(irrd_snap()).base_image_distro.count == 0


def test_full_reference():
    assert (
        images.full_reference("docker.io/library/python", "p", "3.12", "sha256:a")
        == "docker.io/library/python:3.12@sha256:a"
    )


# --- Preview: typed image rows and images on platforms block ---


def _ctx():
    products = pg_products()
    return changes.ChangeContext(
        team_ids=frozenset({"ops"}),
        product_ids=frozenset(p.product_id for p in products),
        platform_ids=frozenset({"vm-host"}),
        image_products=frozenset({"postgres-image"}),
        product_names={p.product_id: p.display_name for p in products},
        builds_catalog=builds.catalog(products),
    )


def _codes(target_type: str, payload: dict) -> set[tuple[str, str]]:
    req = ChangeRequest(
        target_type=target_type,
        target_id=payload.get("service_id") or payload["platform_id"],
        operation="upsert",
        base_revision=0,
        payload=payload,
    )
    return {
        (i.code, i.severity)
        for i in changes.evaluate(req, None, _ctx()).preview.impacts
    }


def _service(items: list[dict], image: dict | None = None) -> dict:
    return {
        "service_id": "irrd",
        "display_name": "IRRd",
        "component_profiles": [
            {
                "profile_id": "shared",
                "display_name": "shared",
                "installations": items,
                "containers": [{"name": "app", "image": image}] if image else [],
            }
        ],
        "instances": [
            {
                "instance_id": "irrd-iad-instance",
                "display_name": "iad",
                "hosting_platform_id": "vm-host",
                "component_profile_id": "shared",
            }
        ],
    }


def _platform(items: list[dict]) -> dict:
    return {
        "platform_id": "vm-host",
        "display_name": "VM host",
        "category": "vm",
        "platform_model": "layered",
        "installations": items,
    }


TYPED = [
    inst("pg-image", "postgres-image", None, base_image={"tag": "16.4-bookworm"}),
    inst("postgresql", "postgresql", "16.4", owner_image_installation_id="pg-image"),
]


def test_a_set_running_a_build_saves():
    codes = _codes(
        "service",
        _service([], {"product_id": "postgres-image", "tag": "16.4-bookworm"}),
    )
    assert not any(sev == "blocking" for _, sev in codes), codes


def test_typed_image_rows_block_on_sets_and_platforms():
    assert ("image_row_not_build", "blocking") in _codes("service", _service(TYPED))
    assert ("image_row_not_build", "blocking") in _codes("platform", _platform(TYPED))


def test_an_image_as_software_blocks():
    plain = [inst("x", "postgres-image", "16")]
    assert ("image_as_software", "blocking") in _codes("service", _service(plain))
    assert ("platform_holds_image", "blocking") in _codes("platform", _platform(plain))
    dep = [
        inst(
            "irrd",
            "irrd",
            "4.4.4",
            runtime_dependencies=[
                {
                    "dependency_id": "d",
                    "product_id": "postgres-image",
                    "recorded_version": "1",
                }
            ],
        )
    ]
    assert ("platform_holds_image", "blocking") in _codes("platform", _platform(dep))
