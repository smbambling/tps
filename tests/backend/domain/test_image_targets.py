"""M52 (D-72, amends D-54): a finding inside an image names the image, and its upgrade
target is the image's tag, never the product on its own. The image is the build a service
runs (D-73)."""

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


def irrd_image(product_id="postgres-image", tag="14.3-bullseye", extra=()):
    """D-73: the build the set runs (image, tag, contents)."""
    return (
        product_id,
        tag,
        [
            {"product_id": "postgresql", "version": "14.3"},
            {"product_id": "debian", "version": "11", "distro": True},
            *extra,
        ],
    )


def products(build):
    pid, tag, contents = build
    b = [{"tag": tag, "contents": contents}]
    return [
        *PRODUCTS,
        product(
            "postgres-image",
            "postgres",
            "image",
            image_repository="docker.io/library/postgres",
            builds=b if pid == "postgres-image" else [],
        ),
        product(
            "app-image",
            "app",
            "image",
            image_repository="ghcr.io/owner/app",
            builds=b if pid == "app-image" else [],
        ),
        product("debian", "Debian", operating_system=True),
        product("openssl", "OpenSSL"),
    ]


def irrd_service(build, items=(), **kw):
    return service(
        "irrd",
        {"prof": list(items)},
        [("irrd-a", "host", "prof")],
        images={"prof": (build[0], build[1])},
        **kw,
    )


def irrd_snap(build, evidence=None, lc=None, items=()):
    ev = EvidenceIndex(lifecycle=lc or LIFECYCLE, image_tags=evidence or {})
    return snap([], [irrd_service(build, items)], evidence=ev, products=products(build))


def findings(s):
    return {f.product_id: f for f in report.service_attention(s.services)[0].findings}


def test_irrd_debian_and_postgresql_name_the_image_and_its_target():
    fs = findings(irrd_snap(irrd_image(), {"postgres-image": BULLSEYE}))
    debian, pg = fs["debian"], fs["postgresql"]
    assert debian.image_reference == pg.image_reference == "postgres:14.3-bullseye"
    # No -bullseye tag moves Debian off 11: the distro is never changed for the user.
    assert (
        debian.image_target
        == "no -bullseye tag fixes it; the image needs a newer distro"
    )
    assert focus.finding_sentence(debian) == (
        "Debian 11 in postgres:14.3-bullseye: Support ended (2024-08-14) on IRRD-A"
    )
    # 14.18 is still PostgreSQL 14; the newest line's tag clears it.
    assert (
        pg.image_target
        == "no tag in its line fixes it; postgres 17.6-bullseye brings 17.6"
    )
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
    assert pg.image_target == (
        "no -bullseye tag fixes it; the image needs a newer line or distro"
    )


def test_a_fixing_tag_in_the_line():
    # A lifecycle finer than the tag's line: 14.3 ended, the rest of 14 is supported.
    lc = {
        **LIFECYCLE,
        "postgresql": [
            lifecycle("postgresql", "14.3", date(2025, 1, 1)),
            lifecycle("postgresql", "14", date(2029, 1, 1)),
        ],
    }
    pg = findings(irrd_snap(irrd_image(), {"postgres-image": BULLSEYE}, lc))[
        "postgresql"
    ]
    assert pg.image_target == "postgres 14.18-bullseye brings 14.18"


def test_a_tag_that_says_nothing_of_the_product_claims_no_fix():
    build = irrd_image(extra=[{"product_id": "openssl", "version": "1.1.1w"}])
    ssl = findings(irrd_snap(build, {"postgres-image": BULLSEYE}))["openssl"]
    assert ssl.image_target == "upgrade the image (newest in its line: 14.18-bullseye)"
    none_newer = tags_ev("14.3-bullseye")
    ssl = findings(irrd_snap(build, {"postgres-image": none_newer}))["openssl"]
    assert ssl.image_target == "no newer tag in the image's line"


def test_tags_not_checked():
    fs = findings(irrd_snap(irrd_image()))
    assert {f.image_target for f in fs.values()} == {"tags not checked"}
    # An image TPS can't read the tag of (not a known official image) is not checked either.
    fs = findings(irrd_snap(irrd_image(product_id="app-image")))
    assert {f.image_reference for f in fs.values()} == {"app:14.3-bullseye"}
    assert {focus.upgrade_target(f) for f in fs.values()} == {"tags not checked"}


def test_plain_software_is_unchanged_and_the_software_page_names_no_image():
    s = irrd_snap(
        irrd_image(),
        {"postgres-image": BULLSEYE},
        items=[inst("own-pg", "postgresql", "14.3")],
    )
    plain = next(
        f
        for f in report.service_attention(s.services)[0].findings
        if f.installation_id == "own-pg"
    )
    assert plain.image_reference is None and plain.image_target is None
    assert focus.finding_sentence(plain).startswith("PostgreSQL 14.3: ")
    assert focus.upgrade_target(plain) == "no newer release known"
    rows = report.software_rows(s, team_id=None)
    for item in report.software_attention(rows):
        assert all(f.image_reference is None for f in item.findings)


def test_customer_facing_hover_names_the_image():
    build = irrd_image()
    ev = EvidenceIndex(lifecycle=LIFECYCLE, image_tags={"postgres-image": BULLSEYE})
    svc = irrd_service(build, customer_facing="yes")
    s = snap([platform("host")], [svc], evidence=ev, products=products(build))
    row = home.exposure_row(s.services[0], {p.platform_id: p for p in s.platforms})
    assert {v.text for v in row.versions} == {
        "Debian 11 in postgres:14.3-bullseye ended 2024-08-14",
        "PostgreSQL 14.3 in postgres:14.3-bullseye ends 2026-11-12",
    }
