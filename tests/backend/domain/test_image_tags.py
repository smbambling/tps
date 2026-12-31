"""D-72: newer image tags, the image row's currency, and contents counting through it."""

from datetime import date

import pytest
from report_fixtures import (
    NOW,
    PRODUCTS,
    lifecycle,
    platform,
    product,
    release,
    service,
    snap,
)

from tps.domain import currency, image_tags, report, upgrades
from tps.domain.evaluate import EvidenceIndex
from tps.schemas.evidence import ImageTag, ImageTagsEvidence


def tags(*names: str) -> list[ImageTag]:
    return [
        ImageTag(name=n, pushed_on=date(2026, 5, 20), digest=f"sha256:{n}")
        for n in names
    ]


POSTGRES = tags(
    "15.20-trixie",
    "15.21-trixie",
    "15-trixie",
    "trixie",
    "19.0-trixie",
    "19rc2-trixie",
    "15.22-bookworm",
    "15.22-alpine3.20",
    "16.9-trixie",
)


# --- Parsing ---


@pytest.mark.parametrize(
    ("tag", "numbers", "distro", "variants", "pre"),
    [
        ("3.12.16-slim-bookworm", (3, 12, 16), "bookworm", ("slim",), False),
        ("15.20-trixie", (15, 20), "trixie", (), False),
        ("1.23-alpine3.20", (1, 23), "alpine3.20", (), False),
        ("v3.17.0-distroless", (3, 17, 0), "distroless", (), False),
        ("v3.17.0-rc.1-distroless", (3, 17, 0), "distroless", (), True),
        ("19rc2-trixie", None, "trixie", (), True),
        ("latest", None, None, ("latest",), False),
        ("trixie", None, "trixie", (), False),
    ],
)
def test_parse(tag, numbers, distro, variants, pre):
    p = image_tags.parse(tag)
    assert (p.numbers, p.distro, p.variants, p.prerelease) == (
        numbers,
        distro,
        variants,
        pre,
    )


def test_query_filter_is_the_distro_else_the_last_suffix():
    assert image_tags.query_filter("15.20-trixie") == "trixie"
    assert image_tags.query_filter("3.12.16-slim-bookworm") == "bookworm"
    assert image_tags.query_filter("v3.17.0-distroless") == "distroless"
    assert image_tags.query_filter("3.12.16-slim") == "slim"
    assert image_tags.query_filter("3.12.16") == ""


def test_upstream_registry():
    hub = image_tags.upstream("docker.io/library/postgres")
    assert hub and (hub.registry, hub.path, hub.name) == (
        "dockerhub",
        "library/postgres",
        "Docker Hub",
    )
    quay = image_tags.upstream("quay.io/prometheus/prometheus")
    assert quay and (quay.registry, quay.name) == ("quay", "Quay")
    ghcr = image_tags.upstream("ghcr.io/owner/app")
    # M51b: every other registry is asked through the standard registry API.
    assert ghcr and ghcr.registry == "registry" and ghcr.name == "ghcr.io"
    assert ghcr.official_name is None
    assert hub.official_name == "postgres"
    redis = image_tags.upstream("docker.io/bitnami/redis")
    assert redis and redis.official_name is None
    alias = image_tags.upstream("index.docker.io/library/postgres")
    assert alias and alias.registry == "dockerhub"
    assert image_tags.upstream(None) is None


# --- Comparison ---


def test_newest_in_line_and_newest_line_with_the_distro_fixed():
    c = image_tags.compare("15.20-trixie", POSTGRES)
    assert c.comparable
    assert c.update_to and c.update_to.name == "15.21-trixie"
    assert (
        c.newer_line and c.newer_line.name == "19.0-trixie"
    )  # not 19rc2, not -bookworm
    assert c.installed and c.installed.digest == "sha256:15.20-trixie"


def test_newest_line_alone_when_the_line_has_nothing_newer():
    c = image_tags.compare("15.21-trixie", POSTGRES)
    assert c.update_to is None and c.newer_line and c.newer_line.name == "19.0-trixie"


def test_another_distro_is_never_suggested():
    c = image_tags.compare(
        "15.20-trixie", tags("15.20-trixie", "15.22-bookworm", "15.22")
    )
    assert c.comparable and c.update_to is None and c.newer_line is None
    # No distro named: only tags with none.
    c = image_tags.compare("15.20", tags("15.20", "15.21-trixie", "15.21-alpine"))
    assert c.update_to is None


def test_an_unnamed_suffix_is_ignored_and_the_plain_form_preferred():
    only_slim = image_tags.compare("3.12.16-bookworm", tags("3.12.17-slim-bookworm"))
    assert only_slim.update_to and only_slim.update_to.name == "3.12.17-slim-bookworm"
    both = image_tags.compare(
        "3.12.16-bookworm", tags("3.12.17-slim-bookworm", "3.12.17-bookworm")
    )
    assert both.update_to and both.update_to.name == "3.12.17-bookworm"


def test_a_named_suffix_is_required():
    c = image_tags.compare(
        "3.12.16-slim-bookworm", tags("3.12.17-bookworm", "3.12.18-slim-trixie")
    )
    assert c.comparable and c.update_to is None and c.newer_line is None


def test_floating_tags_compare_nothing():
    for tag in ("latest", "15-trixie", "trixie"):
        assert not image_tags.compare(tag, POSTGRES).comparable
    # A floating `3.13` never stands in for a 3.13.x version.
    c = image_tags.compare("3.12.16-slim", tags("3.12.16-slim", "3.13-slim", "3-slim"))
    assert c.update_to is None and c.newer_line is None


def test_rebuilt_digest_is_a_note_only():
    current = ImageTag(name="15.20-trixie", digest="sha256:NEW")
    assert image_tags.rebuilt("sha256:old", current)
    assert not image_tags.rebuilt("sha256:new", current)
    assert not image_tags.rebuilt(None, current)
    assert not image_tags.rebuilt("sha256:old", None)


# --- The image row's currency ---


def ev(product_id: str, *names: str, provider: str = "Docker Hub") -> ImageTagsEvidence:
    return ImageTagsEvidence(
        product_id=product_id,
        provider_name=provider,
        tags=tags(*names),
        filters=sorted({image_tags.query_filter(n) for n in names}),
        source_url="https://hub.docker.com/_/postgres/tags",
        retrieved_at=NOW,
    )


def cur(
    tag="15.20-trixie",
    repo="docker.io/library/postgres",
    evidence=None,
    update=False,
    digest=None,
):
    return currency.image_currency(
        tag=tag,
        recorded_digest=digest,
        repository=repo,
        evidence=evidence,
        contents_have_update=update,
    )


def test_image_currency_states():
    newer = cur(evidence=ev("pg", "15.20-trixie", "15.21-trixie"), digest="sha256:old")
    assert (
        newer.band == "amber"
        and newer.update_to
        and newer.update_to.name == "15.21-trixie"
    )
    assert newer.rebuilt and newer.tags_not_checked is None
    assert newer.note == "15.21-trixie was pushed to Docker Hub on 2026-05-20"
    current = cur(evidence=ev("pg", "15.20-trixie"))
    assert (
        current.band == "green"
        and current.note == "No newer -trixie tag in the 15 line on Docker Hub"
    )
    ghcr = cur(repo="ghcr.io/owner/app", update=True)
    assert ghcr.band == "gray" and ghcr.update_unconfirmed
    assert ghcr.tags_not_checked == "ghcr.io: no tags fetched yet; run Refresh evidence"
    assert (
        cur(update=True).tags_not_checked
        == "Docker Hub: no tags fetched yet; run Refresh evidence"
    )
    floating = cur(tag="latest", evidence=ev("pg", "latest"))
    assert floating.tags_not_checked and "floating" in floating.tags_not_checked
    # A tag line whose tags were never fetched (the tag changed after a refresh) is not
    # checked, never "no newer tag".
    moved = cur(
        tag="14.3-bullseye",
        evidence=ev("pg", "15.20-trixie", "15.21-trixie"),
        update=True,
    )
    assert moved.band == "gray" and moved.update_unconfirmed
    assert moved.tags_not_checked == (
        "Docker Hub: the -bullseye tags weren't fetched yet; run Refresh evidence"
    )
    # Unconfirmed only when a content has a newer version.
    assert not cur(repo="ghcr.io/owner/app").update_unconfirmed


# --- Evaluation: a container counts once ---

RELEASES = {
    "postgresql": [release("postgresql", "15.20"), release("postgresql", "15.21")],
    "debian": [release("debian", "13.0"), release("debian", "13.8")],
}
LIFECYCLE = {
    "debian": [lifecycle("debian", "13", date(2026, 8, 1))],  # ends soon
    "postgresql": [lifecycle("postgresql", "15", date(2027, 11, 11))],
}


def pg_image(product_id="postgres-image", tag="15.20-trixie", digest=None):
    """D-73: the build a service runs, as (image product, tag, digest)."""
    return (product_id, tag, digest)


def _products(build):
    pid, tag, digest = build
    contents = [
        {"product_id": "postgresql", "version": "15.20"},
        {"product_id": "debian", "version": "13.0", "distro": True},
    ]
    b = [{"tag": tag, "digest": digest, "contents": contents}]
    return [
        *PRODUCTS,
        product("debian", "Debian"),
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
    ]


def pg_service(build, instances=(("pg-a", "vm", "prof"),)):
    pid, tag, _ = build
    return service("pg", {"prof": []}, list(instances), images={"prof": (pid, tag)})


def pg_snap(build, image_tags=None, instances=(("pg-a", "vm", "prof"),)):
    evidence = EvidenceIndex(
        lifecycle=LIFECYCLE, releases=RELEASES, image_tags=image_tags or {}
    )
    return snap(
        [platform("vm")],
        [pg_service(build, instances)],
        evidence=evidence,
        products=_products(build),
    )


REF = "build:app:postgres-image:15.20-trixie"


def test_a_newer_tag_is_the_images_update_and_contents_point_to_it():
    s = pg_snap(
        pg_image(),
        {"postgres-image": ev("postgres-image", *[t.name for t in POSTGRES])},
    )
    p = s.services[0].instances[0]
    (b,) = p.base_images
    assert (b.currency_band, b.update_to, b.newer_line_tag) == (
        "amber",
        "15.21-trixie",
        "19.0-trixie",
    )
    assert b.update_to_pushed_on == date(2026, 5, 20)
    contents = {i.installation_id: i for i in p.installations}
    # The contents keep their newer versions, which come with the image.
    assert contents[f"{REF}/postgresql"].update_to == "15.21"
    assert {i.image_update for i in contents.values()} == {"upgrade_image"}
    # One update: the image's, never its contents'.
    assert p.update_count == 1 and p.updates[0].update_to == "15.21-trixie"
    assert p.has_confirmed_update
    # Support still comes from the contents: Debian ends soon, never the tag.
    assert (b.support_ends_band, p.support_ends_band) == ("amber", "amber")
    focus = report.service_attention(s.services)
    assert [f.code for item in focus for f in item.findings] == ["support_ends_soon"]
    # Upgrades due: the contents hold the finding; their updates never count on their own.
    assert {i.installation_id: upgrades.band(i) for i in p.installations} == {
        f"{REF}/debian": "ends_soon",
        f"{REF}/postgresql": None,
    }


def test_a_newer_tag_in_the_line_and_a_newer_line_are_both_and_contents_neither():
    s = pg_snap(
        pg_image(),
        {"postgres-image": ev("postgres-image", *[t.name for t in POSTGRES])},
    )
    p = s.services[0].instances[0]
    (b,) = p.base_images  # 15.20-trixie → 15.21-trixie (19.0-trixie)
    assert (b.same_line_update, b.newer_line_update) == (True, True)
    (item,) = p.updates
    assert (item.same_line, item.newer_line) == (True, True)
    assert not any(i.same_line_update or i.newer_line_update for i in p.installations)


def test_a_contents_newer_line_alone_comes_with_its_image_and_never_counts_on_its_own():
    # postgresql 15.20 (19.0) inside postgres:15.20-trixie, which has no newer tag at all.
    evidence = EvidenceIndex(
        lifecycle=LIFECYCLE,
        releases={**RELEASES, "postgresql": [release("postgresql", "15.20"), release("postgresql", "19.0")]},
        image_tags={"postgres-image": ev("postgres-image", "15.20-trixie")},
    )
    s = snap(
        [platform("vm")], [pg_service(pg_image())], evidence=evidence, products=_products(pg_image())
    )
    p = s.services[0].instances[0]
    pg = next(i for i in p.installations if i.product_id == "postgresql")
    assert (pg.currency_band, pg.newer_line_release, pg.image_update) == ("green", "19.0", None)
    assert (pg.same_line_update, pg.newer_line_update) == (False, False)
    assert p.update_count == 0 and not p.has_confirmed_update


def test_no_newer_tag_in_the_line_but_a_newer_line_counts_once():
    s = pg_snap(
        pg_image(),
        {"postgres-image": ev("postgres-image", "15.20-trixie", "19.0-trixie")},
    )
    p = s.services[0].instances[0]
    (b,) = p.base_images
    assert b.currency_band == "green" and b.newer_line_tag == "19.0-trixie"
    assert {i.image_update for i in p.installations} == {"no_newer_tag"}
    # D-80: `15.20-trixie (19.0-trixie)` is a newer release line only, and now counts.
    assert (b.same_line_update, b.newer_line_update) == (False, True)
    assert p.update_count == 1 and p.has_confirmed_update
    (item,) = p.updates
    assert (item.update_to, item.newer_line_release, item.unconfirmed) == (
        None,
        "19.0-trixie",
        False,
    )
    assert (item.same_line, item.newer_line) == (False, True)
    # The contents never count on their own.
    assert not any(i.same_line_update or i.newer_line_update for i in p.installations)


def test_tags_not_checked_counts_the_image_once_unconfirmed():
    p = (
        pg_snap(pg_image(product_id="app-image", tag="1.4.2-trixie"))
        .services[0]
        .instances[0]
    )
    (b,) = p.base_images
    assert b.currency_band == "gray" and b.update_unconfirmed
    assert b.tags_not_checked == "ghcr.io: no tags fetched yet; run Refresh evidence"
    assert {i.image_update for i in p.installations} == {"tags_not_checked"}
    assert (
        p.update_count == 1
        and p.updates[0].unconfirmed
        and p.updates[0].update_to is None
    )


def test_rebuilt_since_the_recorded_digest():
    evidence = {"postgres-image": ev("postgres-image", "15.20-trixie")}

    def row(digest: str):
        return (
            pg_snap(pg_image(digest=digest), evidence)
            .services[0]
            .instances[0]
            .base_images[0]
        )

    rebuilt, same = row("sha256:old"), row("sha256:15.20-trixie")
    assert rebuilt.rebuilt and not same.rebuilt
    assert rebuilt.currency_band == "green"  # a note, never an update


def test_software_page_counts_the_image_not_its_contents():
    s = pg_snap(
        pg_image(),
        {"postgres-image": ev("postgres-image", "15.20-trixie", "15.21-trixie")},
    )
    view = report.software_view(s, team_id=None, page=1, page_size=50)
    update = next(c for c in view.summary if c.status == "update")
    assert update.count == 1 and update.names == ["postgres"]
    # Band cards hold software only: PostgreSQL and Debian, never the image row.
    assert {c.total for c in view.summary} == {2}
    assert view.installation_rollup.confirmed_update_count == 1
    due = report.software_view(
        s, team_id=None, page=1, page_size=50, due=upgrades.is_due
    )
    by_product = {
        r.product_id: [u.installation.installation_id for u in r.installations]
        for r in due.rows
    }
    assert by_product == {"postgres-image": [REF], "debian": [f"{REF}/debian"]}


def test_a_service_counts_a_shared_image_once():
    s = pg_snap(
        pg_image(),
        {"postgres-image": ev("postgres-image", "15.20-trixie", "15.21-trixie")},
        instances=(("api-a", "vm", "prof"), ("api-b", "vm", "prof")),
    )
    (sv,) = s.services
    assert sv.update_count == 1 and [u.installation_id for u in sv.updates] == [REF]
    for i in sv.instances:
        assert i.update_count == 1


# --- M51b: other registries and the official-images list ---


def test_a_registry_that_needs_a_login_is_not_checked():
    login = ev("app", provider="ghcr.io").model_copy(
        update={
            "not_checked": "ghcr.io needs a login to list owner/app's tags",
            "filters": [""],
        }
    )
    c = cur(tag="1.0", repo="ghcr.io/owner/app", evidence=login, update=True)
    assert c.band == "gray" and c.update_unconfirmed and c.provider == "ghcr.io"
    assert c.tags_not_checked == "ghcr.io needs a login to list owner/app's tags"


def test_no_push_date_known():
    e = ev("app", "1.0", "1.1", provider="ghcr.io").model_copy(update={"filters": [""]})
    e = e.model_copy(
        update={"tags": [t.model_copy(update={"pushed_on": None}) for t in e.tags]}
    )
    c = cur(tag="1.0", repo="ghcr.io/owner/app", evidence=e)
    assert c.band == "amber" and c.update_to and c.update_to.name == "1.1"
    assert (
        c.note == "1.1 is on ghcr.io; No push date known (the registry gives no dates)"
    )


def test_no_longer_rebuilt_is_a_note_only():
    built = ["15.21-trixie", "15-trixie", "trixie"]
    e = ev("pg", "15.20-trixie", "15.21-trixie").model_copy(
        update={"official_tags": built}
    )
    old = cur(evidence=e)
    assert (
        old.no_longer_rebuilt and old.band == "amber"
    )  # the update is the tag's, as before
    assert not cur(tag="15.21-trixie", evidence=e).no_longer_rebuilt
    # A floating tag no longer built still says so; no list read, no note.
    gone = cur(
        tag="14-bullseye", evidence=e.model_copy(update={"filters": ["bullseye"]})
    )
    assert gone.tags_not_checked and gone.no_longer_rebuilt
    assert not cur(evidence=ev("pg", "15.20-trixie", "15.21-trixie")).no_longer_rebuilt


def test_no_longer_rebuilt_reaches_the_reference_row_and_counts_nothing():
    e = ev("postgres-image", "15.20-trixie").model_copy(
        update={"official_tags": ["15.21-trixie"]}
    )
    p = pg_snap(pg_image(), {"postgres-image": e}).services[0].instances[0]
    (b,) = p.base_images
    assert b.no_longer_rebuilt and b.currency_band == "green"
    plain = pg_snap(
        pg_image(), {"postgres-image": ev("postgres-image", "15.20-trixie")}
    )
    q = plain.services[0].instances[0]
    assert not q.base_images[0].no_longer_rebuilt
    assert (p.update_count, p.lifecycle_status, p.support_ends_band) == (
        q.update_count,
        q.lifecycle_status,
        q.support_ends_band,
    )


def test_a_full_listing_keeps_versioned_tags_of_the_lines_in_use():
    def t(name: str):
        return ImageTag(name=name)

    keep = lambda name: image_tags.kept(t(name), ["alpine"], ["v2.41.1-alpine"])  # noqa: E731
    assert keep("v2.46.1-alpine") and keep("v2.41.1-alpine")
    assert not keep("v2.46.1-distroless") and not keep("latest-alpine")
    assert not keep(
        "sha256-a1a6ef1799dac316809ff9601815430631433e18b5aa9aa237ae9fb8518e476a.sig"
    )
