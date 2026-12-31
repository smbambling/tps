"""D-84: what an overwritten tag ships, read from the image's build steps."""

from datetime import date

from report_fixtures import NOW, PRODUCTS, platform, product, release, service, snap

from tps.domain import image_config, image_tags, upgrades
from tps.domain.evaluate import EvidenceIndex
from tps.schemas.evidence import (
    ImageConfigEvidence,
    ImageConfigVariable,
    ImageTag,
    ImageTagsEvidence,
)

BIND_TAGS = [
    ImageTag(name="9.21", pushed_on=date(2026, 12, 16), digest="sha256:921"),
    ImageTag(name="9.20", pushed_on=date(2026, 12, 16), digest="sha256:920"),
    ImageTag(name="9.18", pushed_on=date(2026, 9, 15), digest="sha256:918"),
]


def tags_ev(pid: str, tags: list[ImageTag], filters=("",)) -> ImageTagsEvidence:
    return ImageTagsEvidence(
        product_id=pid,
        provider_name="Docker Hub",
        tags=tags,
        filters=list(filters),
        retrieved_at=NOW,
    )


def reading(
    value="9.18.50", name="BIND9_VERSION", tag="9.18", digest="sha256:918", pid="bind9-image"
):
    return ImageConfigEvidence(
        product_id=pid,
        tag=tag,
        digest=digest,
        platform="linux/amd64",
        variables=[ImageConfigVariable(name=name, value=value, instruction="ARG")],
        provider_name="Docker Hub",
        retrieved_at=NOW,
    )


# --- When to read (the three conditions) ---


def test_bind9_918_with_91820_inside_is_read():
    ev = tags_ev("bind9-image", BIND_TAGS)
    assert image_tags.needs_config_read("9.18", ["9.18.20"], ev, None)
    assert image_tags.needs_config_read("9.18", ["9.18.20"], ev, "sha256:old")


def test_same_digest_keeps_the_last_reading():
    ev = tags_ev("bind9-image", BIND_TAGS)
    assert not image_tags.needs_config_read("9.18", ["9.18.20"], ev, "sha256:918")


def test_a_more_precise_tag_is_not_read_and_is_the_pin():
    listed = [
        ImageTag(name="3.12-slim", digest="sha256:a"),
        ImageTag(name="3.12.16-slim", digest="sha256:a"),
        ImageTag(name="3.12.15-slim", digest="sha256:b"),
        ImageTag(name="3.12.16-slim-bookworm", digest="sha256:a"),
    ]
    ev = tags_ev("python-image", listed, ("slim",))
    assert not image_tags.needs_config_read("3.12-slim", ["3.12.16"], ev, None)
    pin = image_tags.precise_tag("3.12-slim", listed)
    assert pin is not None and pin.name == "3.12.16-slim"


def test_a_unique_tag_is_not_read():
    ev = tags_ev("postgres-image", [ImageTag(name="15.20-trixie", digest="sha256:x")], ("trixie",))
    assert not image_tags.needs_config_read("15.20-trixie", ["15.20", "13"], ev, None)


def test_a_floating_tag_is_read_and_an_unknown_digest_is_not():
    ev = tags_ev("x", [ImageTag(name="latest", digest="sha256:l"), ImageTag(name="edge")])
    assert image_tags.needs_config_read("latest", ["1.2.3"], ev, None)
    assert not image_tags.needs_config_read("edge", ["1.2.3"], ev, None)


# --- Variables in the build steps ---


def test_version_variables_from_arg_and_env_steps():
    steps = [
        "ARG BIND9_VERSION=9.18.50",
        "/bin/sh -c #(nop)  ENV NGINX_VERSION=1.27.3",
        "ENV PYTHON_VERSION 3.12.16",  # the legacy form
        "ENV PG_MAJOR=17 PG_VERSION=17.2-1.pgdg120+1",
        "RUN |4 BIND9_VERSION=9.0.1 OTHER_VERSION=1.0.0 /bin/sh -c make",  # buildkit's RUN
        "ARG DEBIAN_FRONTEND=noninteractive",
        "ARG NOT_A_VERSION=latest",
        "ARG EDGE_VERSION=3.14.0rc1",
    ]
    got = {(v.name, v.value, v.instruction) for v in image_config.version_variables(steps)}
    assert got == {
        ("BIND9_VERSION", "9.18.50", "ARG"),
        ("NGINX_VERSION", "1.27.3", "ENV"),
        ("PYTHON_VERSION", "3.12.16", "ENV"),
        ("PG_VERSION", "17.2", "ENV"),
    }


def test_config_env_adds_what_the_steps_do_not_name():
    got = image_config.version_variables([], ["PATH=/usr/bin", "NGINX_VERSION=1.27.3"])
    assert [(v.name, v.value) for v in got] == [("NGINX_VERSION", "1.27.3")]


def _var(name: str, value: str) -> ImageConfigVariable:
    return ImageConfigVariable(name=name, value=value, instruction="ENV")


def test_match_by_name_product_id_or_source_key():
    variables = [_var("BIND9_VERSION", "9.18.50"), _var("NGINX_VERSION", "1.27.3")]
    contents = [
        image_config.Content("isc-bind", "BIND", "9.18.20", ("bind-9",)),
        image_config.Content("nginx", "nginx", "1.27.0"),
    ]
    got = image_config.match(variables, contents)
    assert {k: v.name for k, v in got.items()} == {
        "isc-bind": "BIND9_VERSION",
        "nginx": "NGINX_VERSION",
    }


def test_a_named_variable_beats_a_guess_and_an_unmatched_one_is_ignored():
    variables = [
        _var("POSTGRESQL_VERSION", "17.1"),
        _var("PG_VERSION", "17.2"),
        _var("GOSU_VERSION", "1.17"),
    ]
    contents = [image_config.Content("postgresql", "PostgreSQL", "17.0")]
    assert image_config.match(variables, contents)["postgresql"].name == "POSTGRESQL_VERSION"
    named = image_config.match(variables, contents, {"postgresql": "pg_version"})
    assert named["postgresql"].name == "PG_VERSION"
    # A named variable the image doesn't define: none, never a guess.
    assert image_config.match(variables, contents, {"postgresql": "X_VERSION"}) == {}
    assert image_config.well_named("PG_VERSION") and not image_config.well_named("PGVERSION")


# --- What the build row shows ---


def _products(tag="9.18", version="9.18.20", variables=None):
    return [
        *PRODUCTS,
        product(
            "bind9", "bind9", lifecycle_source="endoflife:bind-9", release_source="endoflife:bind-9"
        ),
        product(
            "bind9-image",
            "bind9",
            "image",
            image_repository="docker.io/internetsystemsconsortium/bind9",
            builds=[{"tag": tag, "contents": [{"product_id": "bind9", "version": version}]}],
            version_variables=variables or {},
        ),
    ]


def bind_snap(read: ImageConfigEvidence | None, *, version="9.18.20", variables=None):
    evidence = EvidenceIndex(
        releases={"bind9": [release("bind9", "9.18.50", provider_name="endoflife.date")]},
        image_tags={"bind9-image": tags_ev("bind9-image", BIND_TAGS)},
        image_configs={(read.product_id, read.tag): read} if read else {},
    )
    return snap(
        [platform("vm")],
        [
            service(
                "dns",
                {"prof": []},
                [("dns-a", "vm", "prof")],
                images={"prof": ("bind9-image", "9.18")},
            )
        ],
        evidence=evidence,
        products=_products(version=version, variables=variables),
    )


def test_a_newer_reading_is_the_builds_same_line_update_counted_once():
    p = bind_snap(reading()).services[0].instances[0]
    (b,) = p.base_images
    # 9.18 stands for BIND's 9.18 line: 9.21 is a newer line, never the arrow.
    assert (b.currency_band, b.update_to, b.newer_line_tag) == ("amber", None, "9.21")
    assert b.ships == "bind9 9.18.50" and b.line_version == "9.18.20"
    assert (b.same_line_update, b.newer_line_update) == (True, True)
    assert "BIND9_VERSION=9.18.50" in (b.currency_note or "")
    (item,) = p.updates
    assert item.ships == "bind9 9.18.50" and item.update_to is None and item.same_line
    # The content inside has none of its own: the image carries the upgrade.
    (c,) = p.installations
    assert c.image_update == "upgrade_image"
    assert not (c.same_line_update or c.newer_line_update)
    assert upgrades.band(c) is None


def test_without_a_reading_the_tag_is_still_its_contents_line():
    (b,) = bind_snap(None).services[0].instances[0].base_images
    assert (b.currency_band, b.update_to, b.newer_line_tag, b.ships) == (
        "green",
        None,
        "9.21",
        None,
    )
    assert (b.same_line_update, b.newer_line_update) == (False, True)


def test_an_older_reading_is_a_note_only():
    p = bind_snap(reading("9.18.10")).services[0].instances[0]
    (b,) = p.base_images
    assert (b.currency_band, b.ships, b.same_line_update) == ("green", None, False)
    assert "not newer than the recorded bind9 9.18.20" in (b.currency_note or "")
    assert [u.ships for u in p.updates] == [None]  # the newer line (9.21) only


def test_a_named_variable_is_used_and_an_unmatched_one_ignored():
    odd = reading(name="NAMED_VERSION")
    (b,) = bind_snap(odd).services[0].instances[0].base_images
    assert b.ships is None  # NAMED_VERSION matches no content
    (b,) = bind_snap(odd, variables={"bind9": "NAMED_VERSION"}).services[0].instances[0].base_images
    assert b.ships == "bind9 9.18.50"


def test_a_python_tag_older_than_its_listed_precise_tag_has_that_as_the_arrow():
    listed = [ImageTag(name="3.12.16-slim", digest="a"), ImageTag(name="3.12-slim", digest="a")]
    cmp = image_tags.compare("3.12-slim", listed, "3.12.10")
    assert cmp.as_line and cmp.update_to is not None and cmp.update_to.name == "3.12.16-slim"
    assert image_tags.compare("3.12-slim", listed, "3.12.16").update_to is None
