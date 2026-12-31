"""D-85: a build's distro from Docker's official-images list and the image's build steps."""

from datetime import date

from report_fixtures import NOW, PRODUCTS, platform, product, release, service, snap

from tps.domain import image_config, image_contents, image_tags, images
from tps.domain.evaluate import EvidenceIndex
from tps.schemas.evidence import (
    ImageConfigEvidence,
    ImageConfigVariable,
    ImageDistro,
    ImageTag,
    ImageTagsEvidence,
    OfficialEntry,
)
from tps.schemas.images import ContentInside
from tps.schemas.inventory import SoftwareProductDraft

# As the recorded lists hold them (2026-12-31): python and postgres, trimmed.
PYTHON_LIST = [
    OfficialEntry(
        tags=[
            "3.15.3-trixie",
            "3.15-trixie",
            "3-trixie",
            "trixie",
            "3.15.3",
            "3.15",
            "3",
            "latest",
        ],
        architectures=["amd64", "arm64v8"],
    ),
    OfficialEntry(
        tags=["3.15.3-windowsservercore-ltsc2025", "3.15.3", "3.15", "3", "latest"],
        architectures=["windows-amd64"],
    ),
    OfficialEntry(
        tags=["3.12.16-slim-trixie", "3.12-slim-trixie", "3.12.16-slim", "3.12-slim"],
        architectures=["amd64", "arm64v8"],
    ),
]
POSTGRES_LIST = [
    OfficialEntry(
        tags=["17.12-alpine3.25", "17-alpine3.25", "17.12-alpine", "17-alpine"],
        architectures=["amd64"],
    ),
]
PY_SLIM = "sha256:df5f"
PY_OLD = "sha256:a0f5"
BIND = "sha256:918"
STEPS_DEBIAN = ["# debian.sh --arch 'amd64' out/ 'trixie' '@1792531975'", "ENV LANG=C.UTF-8"]
STEPS_BIND = [
    "ADD alpine-minirootfs-3.24.1-x86_64.tar.gz / # buildkit",
    'CMD ["/bin/sh"]',
    "ARG BIND9_VERSION=9.18.50",
]
STEPS_UBUNTU = [
    " ARG RELEASE",
    " ARG LAUNCHPAD_BUILD_ARCH",
    " LABEL org.opencontainers.image.version=24.04",
    "ADD file:386e80 in / ",
    ' CMD ["/bin/bash"]',
]


def tags_ev(pid: str, tags: list[ImageTag], entries=None, filters=("", "slim")):
    return ImageTagsEvidence(
        product_id=pid,
        provider_name="Docker Hub",
        tags=tags,
        filters=list(filters),
        official_tags=[t for e in entries for t in e.tags] if entries else None,
        official_entries=entries,
        retrieved_at=NOW,
    )


PY_TAGS = tags_ev(
    "python-image",
    [
        ImageTag(name="3.12-slim", digest=PY_SLIM),
        ImageTag(name="3.12.16-slim", digest=PY_SLIM),
        ImageTag(name="3.12.15-slim", digest=PY_OLD),
    ],
    PYTHON_LIST,
)


def reading(tag: str, digest: str, steps=None, *, checked=True, pid="python-image", variables=()):
    return ImageConfigEvidence(
        product_id=pid,
        tag=tag,
        digest=digest,
        variables=list(variables),
        distro=image_config.distro_from_steps(steps) if steps is not None else None,
        distro_checked=checked,
        provider_name="Docker Hub",
        retrieved_at=NOW,
    )


# --- Sources ---


def test_the_list_gives_312_slim_debian_13():
    d = image_contents.distro_from_official("3.12-slim", PYTHON_LIST)
    assert d is not None and (d.name, d.version, d.source) == ("Debian", "13", "official_images")
    assert d.detail == "3.12.16-slim-trixie" and d.slug == "debian"


def test_latest_shared_with_a_windows_entry_reads_the_linux_one():
    d = image_contents.distro_from_official("latest", list(reversed(PYTHON_LIST)))
    assert d is not None and (d.name, d.version) == ("Debian", "13")


def test_17_alpine_is_alpine_3_25():
    d = image_contents.distro_from_official("17-alpine", POSTGRES_LIST)
    assert d is not None and (d.name, d.version, d.slug) == ("Alpine Linux", "3.25", "alpine-linux")


def test_a_tag_off_the_list_reads_nothing_so_the_steps_are_read():
    assert image_contents.distro_from_official("3.12.15-slim", PYTHON_LIST) is None
    assert image_tags.needs_distro_read("3.12.15-slim", PY_TAGS, None, False)


def test_build_steps_name_debian_alpine_and_ubuntu():
    d = image_config.distro_from_steps(STEPS_DEBIAN)
    assert d is not None and (d.name, d.version, d.source) == ("Debian", "13", "build_steps")
    d = image_config.distro_from_steps(STEPS_BIND)
    assert d is not None and (d.name, d.version) == ("Alpine Linux", "3.24")
    assert d.detail == "alpine-minirootfs-3.24.1"
    d = image_config.distro_from_steps(STEPS_UBUNTU)
    assert d is not None and (d.name, d.version) == ("Ubuntu", "24.04")
    labels = {
        "org.opencontainers.image.ref.name": "ubuntu",
        "org.opencontainers.image.version": "24.04",
    }
    d = image_config.distro_from_steps(["/bin/sh -c #(nop) ADD file:abc in / "], labels)
    assert d is not None and d.version == "24.04"


def test_anything_else_reads_nothing():
    for steps in (
        ["BusyBox 1.37.0 (glibc), Debian 13"],
        ["ADD file:abc in / "],
        [],
        [" LABEL org.opencontainers.image.version=24.04"],  # no ubuntu base
        ["COPY /go/bin/dex /usr/local/bin/dex # buildkit"],
    ):
        assert image_config.distro_from_steps(steps) is None


# --- When to read ---


def _image(pid: str, tag: str, contents=(), source="external") -> SoftwareProductDraft:
    return SoftwareProductDraft(
        product_id=pid,
        display_name=pid,
        purpose="x",
        package_type="image",
        image_source=source,
        image_repository="docker.io/library/python",
        builds=[{"tag": tag, "contents": list(contents)}],
    )


def test_an_official_tag_the_list_resolves_costs_nothing():
    assert not image_tags.needs_distro_read("3.12-slim", PY_TAGS, None, False)
    assert (
        image_config.config_reads(
            [_image("python-image", "3.12-slim")], {"python-image": PY_TAGS}, {}
        )
        == []
    )


def test_a_tag_naming_its_distro_is_never_read():
    ev = tags_ev("p", [ImageTag(name="3.12.15-slim-bookworm", digest="x")])
    assert not image_tags.needs_distro_read("3.12.15-slim-bookworm", ev, None, False)
    assert image_config.distro("3.12.15-slim-bookworm", ev, None, None) is None
    assert image_tags.names_distro("15.20-trixie") and image_tags.names_distro("1.23-alpine3.20")
    assert not image_tags.names_distro("17-alpine") and not image_tags.names_distro("3.12-slim")


def test_an_unknown_current_digest_is_not_read():
    ev = tags_ev("python-image", [ImageTag(name="3.12.15-slim")], PYTHON_LIST)
    assert not image_tags.needs_distro_read("3.12.15-slim", ev, None, False)


def test_one_read_serves_version_and_distro():
    bind_tags = tags_ev("bind9-image", [ImageTag(name="9.18", digest=BIND)], filters=("",))
    bind = SoftwareProductDraft(
        product_id="bind9-image",
        display_name="bind9",
        purpose="x",
        package_type="image",
        image_repository="docker.io/internetsystemsconsortium/bind9",
        builds=[{"tag": "9.18", "contents": [{"product_id": "bind9", "version": "9.18.20"}]}],
    )
    (r,) = image_config.config_reads([bind], {"bind9-image": bind_tags}, {})
    assert (r.tag, r.digest, r.version) == ("9.18", BIND, True)
    # The reading it takes holds the distro: nothing more is read at that digest.
    done = reading("9.18", BIND, STEPS_BIND, pid="bind9-image")
    assert (
        image_config.config_reads(
            [bind], {"bind9-image": bind_tags}, {("bind9-image", "9.18"): done}
        )
        == []
    )


def test_an_m72_reading_without_distro_fields_is_read_again():
    m72 = ImageConfigEvidence.model_validate(
        {
            "product_id": "bind9-image",
            "tag": "9.18",
            "digest": BIND,
            "provider_name": "Docker Hub",
            "retrieved_at": NOW.isoformat(),
            "variables": [
                ImageConfigVariable(
                    name="BIND9_VERSION", value="9.18.50", instruction="ARG"
                ).model_dump()
            ],
        }
    )
    assert not m72.distro_checked and m72.distro is None
    bind_tags = tags_ev("bind9-image", [ImageTag(name="9.18", digest=BIND)], filters=("",))
    assert image_tags.needs_distro_read("9.18", bind_tags, m72.digest, m72.distro_checked)
    bind = _image("bind9-image", "9.18", [{"product_id": "bind9", "version": "9.18.50"}])
    (r,) = image_config.config_reads(
        [bind], {"bind9-image": bind_tags}, {("bind9-image", "9.18"): m72}
    )
    assert (r.version, r.marked) == (False, True)  # after the unmarked builds


def test_nothing_readable_is_remembered_per_digest():
    ev = tags_ev("busybox-image", [ImageTag(name="1.37", digest="sha256:bb")], filters=("",))
    empty = reading("1.37", "sha256:bb", ["BusyBox 1.37.0 (glibc), Debian 13"], pid="busybox-image")
    assert empty.distro_checked and empty.distro is None
    assert not image_tags.needs_distro_read("1.37", ev, empty.digest, empty.distro_checked)
    assert image_tags.needs_distro_read("1.37", ev, "sha256:older", True)  # rebuilt


def test_the_budget_order_and_the_reserve():
    ev = tags_ev(
        "python-image",
        [ImageTag(name="3.12.15-slim", digest=PY_OLD), ImageTag(name="3.11.9-slim", digest="b")],
        PYTHON_LIST,
    )
    p = SoftwareProductDraft(
        product_id="python-image",
        display_name="python",
        purpose="x",
        package_type="image",
        image_repository="docker.io/library/python",
        builds=[
            {"tag": "3.11.9-slim", "contents": [{"product_id": "debian", "distro": True}]},
            {"tag": "3.12.15-slim", "contents": []},
        ],
    )
    reads = image_config.config_reads([p], {"python-image": ev}, {})
    assert [(r.tag, r.marked) for r in reads] == [("3.12.15-slim", False), ("3.11.9-slim", True)]
    made, wait = image_config.spend(reads, 41, 40)
    assert [r.tag for r in made] == ["3.12.15-slim"] and [r.tag for r in wait] == ["3.11.9-slim"]
    assert image_config.spend(reads, None, 40) == (reads, [])
    assert image_config.spend(reads, 10, 40) == ([], reads)
    assert "kept for tag lists" in image_config.budget_reason("Docker Hub", 10, 40)


# --- Trust and what it shows ---

CATALOG = [
    image_contents.CatalogProduct("debian", "Debian", ("endoflife:debian",), True),
    image_contents.CatalogProduct("python", "Python", ("endoflife:python",)),
]


def test_no_recorded_digest_is_a_suggestion():
    found = image_config.distro("3.12-slim", PY_TAGS, None, None)
    assert found is not None and found.trusted and found.list_only
    distro, note, _ = image_config.editor_distro("3.12-slim", PY_TAGS, None, None, [], CATALOG)
    assert note is None and distro is not None
    assert (distro.product_id, distro.version, distro.state, distro.source) == (
        "debian",
        "13",
        "new",
        "official_images",
    )
    assert "official-images list" in distro.hover and "3.12.16-slim-trixie" in distro.hover


def test_an_old_recorded_digest_is_a_note_only():
    distro, note, hover = image_config.editor_distro(
        "3.12-slim", PY_TAGS, None, "sha256:older", [], CATALOG
    )
    assert distro is None and note is not None and note.startswith("The tag now ships Debian 13.")
    assert "may not be rebuilt yet" in note and hover is not None


def test_list_and_steps_disagree_the_steps_win():
    steps = reading("3.12-slim", PY_SLIM, ["ADD alpine-minirootfs-3.24.1-x86_64.tar.gz /"])
    found = image_config.distro("3.12-slim", PY_TAGS, steps, None)
    assert found is not None and (found.label, found.list_only) == ("Alpine Linux 3.24", False)


def test_a_missing_distro_product_says_to_add_it():
    bind_tags = tags_ev("bind9-image", [ImageTag(name="9.18", digest=BIND)], filters=("",))
    read = reading("9.18", BIND, STEPS_BIND, pid="bind9-image")
    distro, _, _ = image_config.editor_distro("9.18", bind_tags, read, None, [], CATALOG)
    assert distro is not None and distro.state == "not_in_catalog"
    assert distro.lifecycle_source == "endoflife:alpine-linux" and distro.source == "build_steps"


def test_a_marked_distro_with_no_version_is_offered_its_version():
    inside = [ContentInside(installation_id="d", product_id="debian", is_os_layer=True)]
    distro, note, _ = image_config.editor_distro("3.12-slim", PY_TAGS, None, None, inside, CATALOG)
    assert note is None and distro is not None
    assert (distro.state, distro.existing_installation_id) == ("differs", "d")
    inside = [
        ContentInside(
            installation_id="d", product_id="debian", recorded_version="13.2", is_os_layer=True
        )
    ]
    assert image_config.editor_distro("3.12-slim", PY_TAGS, None, None, inside, CATALOG) == (
        None,
        None,
        None,
    )


def _python_snap(distro_version: str | None):
    products = [
        *PRODUCTS,
        product("python", "Python", release_source="endoflife:python"),
        product("debian", "Debian", lifecycle_source="endoflife:debian", operating_system=True),
        product(
            "python-image",
            "python",
            "image",
            image_repository="docker.io/library/python",
            builds=[
                {
                    "tag": "3.12-slim",
                    "contents": [
                        {"product_id": "python", "version": "3.12.16"},
                        {"product_id": "debian", "version": distro_version, "distro": True},
                    ],
                }
            ],
        ),
    ]
    evidence = EvidenceIndex(
        releases={"python": [release("python", "3.12.16", provider_name="endoflife.date")]},
        image_tags={"python-image": PY_TAGS},
    )
    return snap(
        [platform("vm")],
        [
            service(
                "api",
                {"prof": []},
                [("api-a", "vm", "prof")],
                images={"prof": ("python-image", "3.12-slim")},
            )
        ],
        evidence=evidence,
        products=products,
    )


def test_debian_12_marked_and_the_tag_ships_13_is_a_note_and_nothing_counted_changes():
    s12, s13 = _python_snap("12"), _python_snap("13")
    (b,) = s12.services[0].instances[0].base_images
    assert b.distro_note == (
        "You recorded Debian 12; the tag now ships Debian 13. Docker's official-images list "
        "names it; the image may not be rebuilt yet."
    )
    assert b.distro_note_hover is not None and "3.12.16-slim-trixie" in b.distro_note_hover
    (same,) = s13.services[0].instances[0].base_images
    assert same.distro_note is None
    # The Software page's build row carries the note; nothing counted changes.
    assert images.as_installation(b).distro_note == b.distro_note
    keep = {"distro_note", "distro_note_hover"}
    assert b.model_dump(exclude=keep) == same.model_dump(exclude=keep)
    i12, i13 = s12.services[0].instances[0], s13.services[0].instances[0]
    assert i12.updates == i13.updates
    assert [i.support_ends_band for i in i12.installations] == [
        i.support_ends_band for i in i13.installations
    ]


def test_a_marked_distro_of_another_product_is_a_note():
    found = image_config.Distro(
        ImageDistro(name="Debian", version="13", slug="debian", source="build_steps", detail="x"),
        "d",
        date(2026, 12, 31),
        trusted=True,
        list_only=False,
    )
    assert image_config.distro_note(found, ("alpine", "Alpine Linux", "3.20"), CATALOG) == (
        "You recorded Alpine Linux 3.20; the tag now ships Debian 13."
    )
