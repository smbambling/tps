"""M51b: the standard registry API (ghcr.io, registry.k8s.io, …) and the Docker
official-images list, from responses recorded 2026-12-29."""

from datetime import UTC, date, datetime

import httpx
import pytest

from evidence_recorded import FIXTURES, run_with
from tps.providers import oci, official_images
from tps.providers.base import ProviderError
from tps.providers.registry import fetch_image_tags, image_tags_ref
from tps.schemas.common import EvidenceProvider
from tps.schemas.inventory import SoftwareProductDraft

NOW = datetime(2026, 12, 29, tzinfo=UTC)


def test_ghcr_anonymous_token_and_link_paging(fetch):
    calls: list[str] = []
    listing = fetch(lambda h: oci.tags(h, "ghcr.io", "dexidp/dex"), calls=calls)
    names = [t.name for t in listing.tags]
    # Oldest first: the newest tags are on the third page, so every page is read.
    assert {"v2.41.1-alpine", "v2.44.0-alpine", "v2.46.1-alpine"} <= set(names)
    assert not listing.truncated and all(t.pushed_on is None for t in listing.tags)
    token = [c for c in calls if c.startswith("https://ghcr.io/token")]
    assert len(token) == 1  # one anonymous token for the whole listing
    assert sum("tags/list" in c for c in calls) == 5  # one 401, then four pages


def test_ghcr_digest_from_a_manifest_head(fetch):
    d = fetch(lambda h: oci.digest(h, "ghcr.io", "dexidp/dex", "v2.41.1-alpine"))
    assert (
        d == "sha256:bc7cfce7c17f52864e2bb2a4dc1d2f86a41e3019f6d42e81d92a301fad0c8a1d"
    )
    assert fetch(lambda h: oci.digest(h, "ghcr.io", "dexidp/dex", "v9.9.9")) is None


def test_artifact_registry_lists_upload_dates_and_digests(fetch):
    listing = fetch(lambda h: oci.tags(h, "registry.k8s.io", "pause"))
    t = next(t for t in listing.tags if t.name == "3.10.2")
    assert (
        t.pushed_on == date(2026, 3, 30)
        and t.digest
        and t.digest.startswith("sha256:f548")
    )


def test_a_denied_token_needs_a_login(fetch):
    with pytest.raises(
        oci.LoginRequired, match="ghcr.io needs a login to list owner/app's tags"
    ):
        fetch(lambda h: oci.tags(h, "ghcr.io", "owner/app"))


def test_basic_auth_needs_a_login():
    def basic(_r: httpx.Request) -> httpx.Response:
        return httpx.Response(401, headers={"www-authenticate": 'Basic realm="x"'})

    with pytest.raises(oci.LoginRequired):
        run_with(
            httpx.MockTransport(basic), lambda h: oci.tags(h, "registry.example", "a/b")
        )


def test_paging_is_capped_and_says_so():
    calls: list[str] = []

    def endless(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        nxt = f'</v2/a/b/tags/list?last={len(calls)}&n=1000>; rel="next"'
        return httpx.Response(
            200, json={"tags": [f"1.{len(calls)}"]}, headers={"link": nxt}
        )

    listing = run_with(
        httpx.MockTransport(endless), lambda h: oci.tags(h, "r.example", "a/b")
    )
    assert len(calls) == oci.MAX_PAGES and listing.truncated


def test_429_and_404_name_the_registry():
    def status(code: int):
        return httpx.MockTransport(lambda _r: httpx.Response(code))

    with pytest.raises(ProviderError, match=r"^r\.example a/b: rate limit reached"):
        run_with(status(429), lambda h: oci.tags(h, "r.example", "a/b"))
    with pytest.raises(ProviderError, match="r.example lists no repository a/b"):
        run_with(status(404), lambda h: oci.tags(h, "r.example", "a/b"))


def test_official_images_list():
    text = (FIXTURES / "official_images_postgres.txt").read_text()
    found = official_images.parse(text)
    assert {"15.20-trixie", "15-trixie", "latest", "19.0-alpine3.25"} <= set(found)
    assert "14.3-bullseye" not in found


def test_official_images_not_listed_is_none(fetch):
    assert fetch(lambda h: official_images.tags(h, "not-official")) is None


def image(repo: str) -> SoftwareProductDraft:
    return SoftwareProductDraft.model_validate(
        {
            "product_id": "img",
            "display_name": "img",
            "purpose": "image",
            "package_type": "image",
            "image_repository": repo,
        }
    )


def test_every_other_registry_uses_the_registry_api():
    ref = image_tags_ref(image("ghcr.io/dexidp/dex"))
    assert ref and (ref.provider, ref.key) == (
        EvidenceProvider.REGISTRY,
        "ghcr.io/dexidp/dex",
    )
    hub = image_tags_ref(image("index.docker.io/library/postgres"))
    assert hub and (hub.provider, hub.key) == (
        EvidenceProvider.DOCKERHUB,
        "library/postgres",
    )


def test_fetch_keeps_the_lines_in_use_and_the_installed_digest(fetch):
    p = image("ghcr.io/dexidp/dex")
    ref = image_tags_ref(p)
    ev, note = fetch(lambda h: fetch_image_tags(h, p, ref, ["v2.41.1-alpine"], NOW))
    assert note is None and ev.provider_name == "ghcr.io" and ev.filters == ["alpine"]
    names = {t.name for t in ev.tags}
    assert "v2.46.1-alpine" in names and "v2.46.1-distroless" not in names
    assert not any(n.startswith("sha256-") for n in names)
    mine = next(t for t in ev.tags if t.name == "v2.41.1-alpine")
    assert mine.digest and mine.digest.startswith("sha256:bc7cfce7")


def test_fetch_stores_a_login_as_tags_not_checked(fetch):
    p = image("ghcr.io/owner/app")
    ev, note = fetch(
        lambda h: fetch_image_tags(h, p, image_tags_ref(p), ["1.0-trixie"], NOW)
    )
    assert (
        ev.not_checked == "ghcr.io needs a login to list owner/app's tags"
        and not ev.tags
    )
    assert note and "no credentials" in note


def test_fetch_reads_the_official_images_list_for_docker_hub(fetch):
    p = image("docker.io/library/postgres")
    ev, _ = fetch(
        lambda h: fetch_image_tags(h, p, image_tags_ref(p), ["15.20-trixie"], NOW)
    )
    assert ev.official_tags and "15.20-trixie" in ev.official_tags


def test_an_unreadable_official_images_list_only_drops_the_note(fetch):
    from evidence_recorded import ROUTES, Recorded

    routes = dict(ROUTES)
    routes[
        "https://raw.githubusercontent.com/docker-library/official-images/master/library/postgres"
    ] = Recorded(status=500)
    p = image("docker.io/library/postgres")
    ev, note = fetch(
        lambda h: fetch_image_tags(h, p, image_tags_ref(p), ["15.20-trixie"], NOW),
        routes=routes,
    )
    assert ev.official_tags is None and ev.tags
    assert note == (
        "Docker official images postgres: HTTP 500: No longer rebuilt is not shown until it "
        "can be read."
    )
