"""M52 (D-72, amends D-54): a finding inside an image names the image, and its upgrade
target is the image's tag, never the product on its own."""

from datetime import date

from report_fixtures import (
    NOW,
    PRODUCTS,
    inst,
    lifecycle,
    platform,
    product,
    service,
    snap,
)

from tps.domain import focus, home, image_tags, report
from tps.domain.evaluate import EvidenceIndex
from tps.schemas.evidence import ImageTag, ImageTagsEvidence

TARGET_PRODUCTS = [
    *PRODUCTS,
    product("postgres-image", "postgres", "image", image_repository="docker.io/library/postgres"),
    product("app-image", "app", "image", image_repository="ghcr.io/owner/app"),
    product("debian", "Debian", operating_system=True),
    product("openssl", "OpenSSL"),
]
# On TODAY (2026-06-01): Debian 11 ended, PostgreSQL 14 ends within 6 months, 17 is fine.
LIFECYCLE = {
    "debian": [lifecycle("debian", "11", date(2024, 8, 14))],
    "postgresql": [
        lifecycle("postgresql", "14", date(2026, 11, 12)),
        lifecycle("postgresql", "17", date(2029, 11, 8)),
    ],
    "openssl": [lifecycle("openssl", "1.1", date(2023, 9, 11))],
}


def tags_ev(*names: str, product_id: str = "postgres-image") -> ImageTagsEvidence:
    return ImageTagsEvidence(
        product_id=product_id,
        provider_name="Docker Hub",
        tags=[ImageTag(name=n, pushed_on=date(2026, 5, 20)) for n in names],
        filters=sorted({image_tags.query_filter(n) for n in names}),
        source_url="https://hub.docker.com/_/postgres/tags",
        retrieved_at=NOW,
    )


BULLSEYE = tags_ev("14.3-bullseye", "14.18-bullseye", "17.6-bullseye")


def irrd_image(ref_id="pg", product_id="postgres-image", tag="14.3-bullseye", role="final"):
    return [
        inst(ref_id, product_id, None, base_image={"tag": tag, "role": role}),
        inst(f"{ref_id}-postgresql", "postgresql", "14.3", owner_image_installation_id=ref_id),
        inst(
            f"{ref_id}-debian", "debian", "11", owner_image_installation_id=ref_id, is_os_layer=True
        ),
    ]


def irrd_snap(items, evidence=None, lc=None):
    ev = EvidenceIndex(lifecycle=lc or LIFECYCLE, image_tags=evidence or {})
    svc = service("irrd", {"prof": items}, [("irrd-a", "host", "prof")])
    return snap([], [svc], evidence=ev, products=TARGET_PRODUCTS)


def findings(s):
    return {f.product_id: f for f in report.service_attention(s.services)[0].findings}


def test_irrd_debian_and_postgresql_name_the_image_and_its_target():
    fs = findings(irrd_snap(irrd_image(), {"postgres-image": BULLSEYE}))
    debian, pg = fs["debian"], fs["postgresql"]
    assert debian.image_reference == pg.image_reference == "postgres:14.3-bullseye"
    # No -bullseye tag moves Debian off 11: the distro is never changed for the user.
    assert debian.image_target == "no -bullseye tag fixes it; the image needs a newer distro"
    assert focus.finding_sentence(debian) == (
        "Debian 11 in postgres:14.3-bullseye: Support ended (2024-08-14) on IRRD-A"
    )
    # 14.18 is still PostgreSQL 14; the newest line's tag clears it.
    assert pg.image_target == "no tag in its line fixes it; postgres 17.6-bullseye brings 17.6"
    assert focus.upgrade_target(pg) == pg.image_target
    (why_debian, why_pg) = focus.why(fs.values())
    assert why_debian.versions == [
        "Debian 11 in postgres:14.3-bullseye: Support ended (2024-08-14) on IRRD-A, "
        "no -bullseye tag fixes it; the image needs a newer distro"
    ]
    assert why_pg.versions[0].startswith("PostgreSQL 14.3 in postgres:14.3-bullseye: ")


def test_no_tag_of_the_variant_clears_it():
    only_14 = tags_ev("14.3-bullseye", "14.18-bullseye")
    pg = findings(irrd_snap(irrd_image(), {"postgres-image": only_14}))["postgresql"]
    assert pg.image_target == ("no -bullseye tag fixes it; the image needs a newer line or distro")


def test_a_fixing_tag_in_the_line():
    # A lifecycle finer than the tag's line: 14.3 ended, the rest of 14 is supported.
    lc = {
        **LIFECYCLE,
        "postgresql": [
            lifecycle("postgresql", "14.3", date(2025, 1, 1)),
            lifecycle("postgresql", "14", date(2029, 1, 1)),
        ],
    }
    pg = findings(irrd_snap(irrd_image(), {"postgres-image": BULLSEYE}, lc))["postgresql"]
    assert pg.image_target == "postgres 14.18-bullseye brings 14.18"


def test_a_tag_that_says_nothing_of_the_product_claims_no_fix():
    items = [
        *irrd_image(),
        inst("pg-openssl", "openssl", "1.1.1w", owner_image_installation_id="pg"),
    ]
    ssl = findings(irrd_snap(items, {"postgres-image": BULLSEYE}))["openssl"]
    assert ssl.image_target == "upgrade the image (newest in its line: 14.18-bullseye)"
    none_newer = tags_ev("14.3-bullseye")
    ssl = findings(irrd_snap(items, {"postgres-image": none_newer}))["openssl"]
    assert ssl.image_target == "no newer tag in the image's line"


def test_tags_not_checked():
    fs = findings(irrd_snap(irrd_image()))
    assert {f.image_target for f in fs.values()} == {"tags not checked"}
    # An image TPS can't read the tag of (not a known official image) is not checked either.
    fs = findings(irrd_snap(irrd_image(product_id="app-image")))
    assert {f.image_reference for f in fs.values()} == {"app:14.3-bullseye"}
    assert {focus.upgrade_target(f) for f in fs.values()} == {"tags not checked"}


def test_a_build_stage_names_its_image_beside_build_stage():
    items = [
        *irrd_image("build", tag="14.3-bullseye", role="build"),
        inst("final", "app-image", None, base_image={"tag": "1.0", "role": "final"}),
    ]
    ev = EvidenceIndex(lifecycle=LIFECYCLE, image_tags={"postgres-image": BULLSEYE})
    s = snap(
        [platform("irrd-image", items, category="image")], evidence=ev, products=TARGET_PRODUCTS
    )
    (item,) = report.platform_attention(s.platforms)
    debian = next(f for f in item.findings if f.product_id == "debian")
    assert focus.finding_sentence(debian) == (
        "Debian 11 in postgres:14.3-bullseye: Support ended (2024-08-14) (build stage)"
    )


def test_a_finding_shared_by_two_stages_counts_once_with_the_final_stages_image():
    items = [
        *irrd_image("build", tag="14.3-bullseye", role="build"),
        *irrd_image("final", tag="14.3-bullseye"),
    ]
    ev = EvidenceIndex(lifecycle=LIFECYCLE, image_tags={"postgres-image": BULLSEYE})
    s = snap(
        [platform("irrd-image", items, category="image")], evidence=ev, products=TARGET_PRODUCTS
    )
    (item,) = report.platform_attention(s.platforms)
    assert sorted(f.product_id for f in item.findings) == ["debian", "postgresql"]
    assert {f.image_role for f in item.findings} == {"final"}
    assert {f.image_reference for f in item.findings} == {"postgres:14.3-bullseye"}


def test_plain_software_is_unchanged_and_the_software_page_names_no_image():
    items = [*irrd_image(), inst("own-pg", "postgresql", "14.3")]
    s = irrd_snap(items, {"postgres-image": BULLSEYE})
    plain = next(
        f for f in report.service_attention(s.services)[0].findings if f.installation_id == "own-pg"
    )
    assert plain.image_reference is None and plain.image_target is None
    assert focus.finding_sentence(plain).startswith("PostgreSQL 14.3: ")
    assert focus.upgrade_target(plain) == "no newer release known"
    rows = report.software_rows(s, team_id=None)
    for item in report.software_attention(rows):
        assert all(f.image_reference is None for f in item.findings)


def test_customer_facing_hover_names_the_image():
    items = irrd_image()
    ev = EvidenceIndex(lifecycle=LIFECYCLE, image_tags={"postgres-image": BULLSEYE})
    svc = service("irrd", {"prof": items}, [("irrd-a", "host", "prof")], customer_facing="yes")
    s = snap([platform("host")], [svc], evidence=ev, products=TARGET_PRODUCTS)
    row = home.exposure_row(s.services[0], {p.platform_id: p for p in s.platforms})
    assert {v.text for v in row.versions} == {
        "Debian 11 in postgres:14.3-bullseye ended 2024-08-14",
        "PostgreSQL 14.3 in postgres:14.3-bullseye ends 2026-11-12",
    }
