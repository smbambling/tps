"""D-74 (M60): a compose file's services read as containers, matched to the catalog."""

from tps.domain.compose import read
from tps.schemas.common import ImageSource, PackageType
from tps.schemas.inventory import (
    BuildRef,
    ImageBuild,
    SetContainer,
    SoftwareProductDraft,
)


def image(
    pid: str,
    repo: str | None,
    *tags: str,
    source: ImageSource = ImageSource.EXTERNAL,
    name=None,
) -> SoftwareProductDraft:
    return SoftwareProductDraft(
        product_id=pid,
        display_name=name or pid,
        purpose="x",
        package_type=PackageType.IMAGE,
        image_repository=repo,
        image_source=source,
        builds=[ImageBuild(tag=t) for t in tags],
    )


CATALOG = [
    image("arin-irrd4", None, "2026.11.3", "2026.12.1", source=ImageSource.CUSTOM),
    image("postgresql-image", "postgres", "14.3-bullseye", "16.4-bookworm"),
    image("nginx-official-image", "nginx", "1.27.3-alpine"),
]

IRRD = """\
services:
  irrd:
    image: arin-irrd4:2026.12.1
    depends_on: [postgres]
  postgres:
    image: postgres:${PG_TAG:-14.3-bullseye}
    volumes: [pgdata:/var/lib/postgresql/data]
  nginx:
    image: docker.io/library/nginx:1.27.3-alpine
    ports: ["443:443"]
volumes:
  pgdata: {}
"""


def by_name(text: str, draft: list[SetContainer] | None = None):
    result = read(text, CATALOG, draft or [])
    return {s.name: s for s in result.services}, result.notes


def test_irrd_compose_matches_catalog_and_draft() -> None:
    draft = [
        SetContainer(
            name="irrd", image=BuildRef(product_id="arin-irrd4", tag="2026.11.3")
        ),
        SetContainer(
            name="postgres",
            image=BuildRef(product_id="postgresql-image", tag="14.3-bullseye"),
        ),
        SetContainer(
            name="redis",
            image=BuildRef(product_id="postgresql-image", tag="16.4-bookworm"),
        ),
    ]
    rows, notes = by_name(IRRD, draft)
    assert list(rows) == ["irrd", "postgres", "nginx"]
    irrd, pg, nginx = rows["irrd"], rows["postgres"], rows["nginx"]
    assert (irrd.product_id, irrd.tag, irrd.state) == (
        "arin-irrd4",
        "2026.12.1",
        "differs",
    )
    assert irrd.existing == BuildRef(product_id="arin-irrd4", tag="2026.11.3")
    assert (pg.written, pg.image, pg.tag, pg.state) == (
        "postgres:${PG_TAG:-14.3-bullseye}",
        "postgres:14.3-bullseye",
        "14.3-bullseye",
        "inside",
    )
    assert (nginx.product_id, nginx.state, nginx.pull_name) == (
        "nginx-official-image",
        "new",
        "nginx",
    )
    assert notes == ["In the draft but not in this file, kept: redis."]


def test_variable_without_default_leaves_the_service_unread() -> None:
    rows, _ = by_name("services:\n  db:\n    image: postgres:${PG_TAG}\n")
    assert rows["db"].state == "unread" and "PG_TAG" in (rows["db"].note or "")
    rows, _ = by_name("services:\n  db:\n    image: postgres:$PG_TAG\n")
    assert rows["db"].state == "unread"
    rows, _ = by_name("services:\n  db:\n    image: postgres:${PG_TAG:?set it}\n")
    assert rows["db"].state == "unread"


def test_nested_defaults_and_escapes() -> None:
    rows, _ = by_name(
        "services:\n  db:\n    image: ${R-postgres}:${A:-${B:-16.4-bookworm}}\n"
    )
    assert (rows["db"].image, rows["db"].state) == ("postgres:16.4-bookworm", "new")
    rows, _ = by_name("services:\n  db:\n    image: postgres:16.4-bookworm${X:+-dev}\n")
    assert rows["db"].tag == "16.4-bookworm"


def test_build_only_service_is_built_here() -> None:
    rows, _ = by_name("services:\n  app:\n    build: .\n")
    assert rows["app"].state == "built_here" and rows["app"].product_id is None


def test_untagged_image_reads_latest_with_a_note() -> None:
    rows, _ = by_name("services:\n  web:\n    image: nginx\n")
    web = rows["web"]
    assert (web.tag, web.state) == ("latest", "tag_not_build")
    assert web.product_id == "nginx-official-image" and "latest" in (web.note or "")


def test_not_in_catalog_and_tag_not_a_build() -> None:
    rows, _ = by_name(
        "services:\n  cache:\n    image: redis:7\n  db:\n    image: postgres:17.2\n"
    )
    assert (
        rows["cache"].state == "not_in_catalog" and rows["cache"].pull_name == "redis"
    )
    assert (rows["db"].state, rows["db"].product_id) == (
        "tag_not_build",
        "postgresql-image",
    )


def test_profiles_extends_and_include_are_noted_not_followed() -> None:
    text = """\
include: [other.yml]
x-base: &base
  restart: always
services:
  debug:
    <<: *base
    image: postgres:16.4-bookworm
    profiles: [debug]
  child:
    extends: {file: common.yml, service: web}
"""
    rows, notes = by_name(text)
    assert rows["debug"].state == "new" and "profile debug" in (
        rows["debug"].note or ""
    )
    assert rows["child"].state == "unread" and "extends" in (rows["child"].note or "")
    assert any("includes" in n for n in notes)


def test_compose_reset_and_override_tags_load() -> None:
    rows, _ = by_name(
        "services:\n  db:\n    image: !override postgres:14.3-bullseye\n    ports: !reset []\n"
    )
    assert rows["db"].state == "new"


def test_a_300_kb_file_is_refused() -> None:
    result = read("#" * (300 * 1024), CATALOG)
    assert result.services == [] and "256 KB" in result.notes[0]


def test_invalid_yaml_and_no_services() -> None:
    result = read("services:\n  db: [\n", CATALOG)
    assert result.services == [] and "not valid YAML" in result.notes[0]
    assert read("version: '3'\n", CATALOG).notes == ["No services found."]
    assert (
        "not valid YAML" in read("x: !!python/object:os.system ls\n", CATALOG).notes[0]
    )


def test_bad_container_name_is_noted() -> None:
    rows, _ = by_name("services:\n  _db:\n    image: postgres:16.4-bookworm\n")
    assert "not a container name" in (rows["_db"].note or "")
