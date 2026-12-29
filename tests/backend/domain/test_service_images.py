"""D-68: container images on service software: a reference row owning its contents."""

from datetime import date

from report_fixtures import PRODUCTS, inst, lifecycle, platform, product, service, snap

from tps.domain import changes, gaps, report
from tps.domain.evaluate import EvidenceIndex
from tps.schemas.changesets import ChangeRequest

PRODUCTS_D68 = [
    *PRODUCTS,
    product(
        "postgres-image",
        "postgres",
        "image",
        image_repository="docker.io/library/postgres",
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


def ref(iid: str, tag: str, **kw) -> dict:
    return inst(iid, "postgres-image", None, base_image={"tag": tag, **kw})


def content(iid: str, pid: str, version: str, **kw) -> dict:
    return inst(iid, pid, version, owner_image_installation_id="pg-image", **kw)


def pg_set(*, distro: bool = True) -> list[dict]:
    return [
        ref("pg-image", "16.4-bookworm"),
        content("postgresql", "postgresql", "16.4"),
        *([content("debian", "debian", "12", is_os_layer=True)] if distro else []),
        inst("irrd", "irrd", "4.4.4"),
    ]


def irrd_snap(items=None):
    host = platform("vm-host", [inst("os", "debian", "12", is_os_layer=True)])
    s = service(
        "irrd",
        {"shared": items if items is not None else pg_set()},
        [
            ("irrd-iad-instance", "vm-host", "shared"),
            ("irrd-sea-instance", "vm-host", "shared"),
        ],
    )
    return snap([host], [s], evidence=EV, products=PRODUCTS_D68)


def test_reference_rows_sit_apart_and_roll_up_their_contents():
    s = irrd_snap()
    inst0 = s.services[0].instances[0]
    assert [i.installation_id for i in inst0.installations] == [
        "postgresql",
        "debian",
        "irrd",
    ]
    assert {i.installation_id: i.image_installation_id for i in inst0.installations} == {
        "debian": "pg-image",
        "postgresql": "pg-image",
        "irrd": None,
    }
    (b,) = inst0.base_images
    assert (b.reference, b.role, b.distro_known) == (
        "postgres:16.4-bookworm",
        "final",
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
    assert s.platforms[0].installations[0].installation_id == "os"
    assert len(s.platforms[0].installations) == 1


def test_software_page_lists_instances_for_the_image_without_counting_it():
    s = irrd_snap()
    view = report.software_view(s, team_id=None, page=1, page_size=50)
    rows = {r.product_id: r for r in view.rows}
    pg = rows["postgres-image"]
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


def test_unknown_distro_on_a_service_is_missing_data_once_per_set():
    s = irrd_snap(pg_set(distro=False))
    (m,) = gaps.base_image_distro_missing(s.platforms, s.services)
    assert (m.kind, m.record_id, m.reference) == (
        "service",
        "irrd",
        "postgres:16.4-bookworm",
    )
    assert m.instance_names == ["IRRD-IAD-INSTANCE", "IRRD-SEA-INSTANCE"]
    assert gaps.gap_counts(s, team_id=None).base_image_distro == 1
    assert gaps.missing_data_view(s, q="sea").base_image_distro.count == 1


def _preview(items):
    draft = {
        "service_id": "irrd",
        "display_name": "IRRd",
        "component_profiles": [
            {"profile_id": "shared", "display_name": "shared", "installations": items}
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
    req = ChangeRequest(
        target_type="service",
        target_id="irrd",
        operation="upsert",
        base_revision=0,
        payload=draft,
    )
    ctx = changes.ChangeContext(
        product_ids=frozenset(p.product_id for p in PRODUCTS_D68),
        platform_ids=frozenset({"vm-host"}),
        image_products=frozenset({"postgres-image"}),
        product_names={p.product_id: p.display_name for p in PRODUCTS_D68},
    )
    return {(i.code, i.severity) for i in changes.evaluate(req, None, ctx).preview.impacts}


def test_preview_accepts_a_container_image_on_a_software_set():
    codes = _preview(pg_set())
    assert not any(sev == "blocking" for _, sev in codes), codes
    assert ("base_image_distro_unknown", "info") in _preview(pg_set(distro=False))


def test_preview_blocks_stages_orphans_and_images_as_software():
    assert ("container_image_stage", "blocking") in _preview(
        [ref("pg-image", "16.4", role="build"), *pg_set()[1:]]
    )
    assert ("container_image_stage", "blocking") in _preview(
        [ref("pg-image", "16.4", stage_name="db"), *pg_set()[1:]]
    )
    assert ("unknown_base_image", "blocking") in _preview(pg_set()[1:])
    assert ("image_as_software", "blocking") in _preview(
        [*pg_set(), inst("x", "postgres-image", "16")]
    )
    assert ("base_image_product", "blocking") in _preview(
        [inst("pg-image", "irrd", None, base_image={"tag": "1"})]
    )


def test_preview_warns_when_a_product_is_inside_and_beside_the_image():
    codes = _preview([*pg_set(), inst("postgresql-2", "postgresql", "16.4")])
    assert ("image_content_listed_beside", "warning") in codes
    assert ("image_content_listed_beside", "warning") not in _preview(pg_set())
