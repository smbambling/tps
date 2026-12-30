from datetime import date

import httpx
import pytest

from evidence_recorded import run_with
from tps.providers import dockerhub, quay
from tps.providers.base import ProviderError


def test_dockerhub_tags_follow_pages_with_dates_and_digests(fetch):
    calls: list[str] = []
    tags = fetch(lambda h: dockerhub.tags(h, "postgres", "trixie"), calls=calls)
    assert len(calls) == 2  # page 2 is the last ("next": null)
    assert len(tags) == 12
    t = next(t for t in tags if t.name == "15.20-trixie")
    assert t.pushed_on == date(2026, 12, 26)
    assert t.digest and t.digest.startswith("sha256:5d4ebd8c")
    assert {"19.0-trixie", "trixie", "19rc2-trixie"} <= {t.name for t in tags}


def test_dockerhub_library_namespace_is_explicit_or_implied(fetch):
    a = fetch(lambda h: dockerhub.tags(h, "postgres", "trixie"))
    b = fetch(lambda h: dockerhub.tags(h, "library/postgres", "trixie"))
    assert a == b


def test_dockerhub_paging_is_capped():
    calls: list[str] = []

    def endless(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return httpx.Response(200, json={"next": "more", "results": [{"name": "1.0"}]})

    tags = run_with(
        httpx.MockTransport(endless), lambda h: dockerhub.tags(h, "a/b", "1")
    )
    assert len(calls) == dockerhub.MAX_PAGES and len(tags) == dockerhub.MAX_PAGES


def test_dockerhub_one_tag_and_a_missing_tag(fetch):
    t = fetch(lambda h: dockerhub.tag(h, "postgres", "15.20-trixie"))
    assert t is not None and t.digest and t.digest.endswith("6410603599b538")
    assert fetch(lambda h: dockerhub.tag(h, "postgres", "15.99-trixie")) is None


def test_dockerhub_page_urls():
    assert dockerhub.page_url("postgres") == "https://hub.docker.com/_/postgres/tags"
    assert (
        dockerhub.page_url("bitnami/redis")
        == "https://hub.docker.com/r/bitnami/redis/tags"
    )
    with pytest.raises(ProviderError):
        dockerhub.page_url("a/b/c")


def test_dockerhub_429_names_the_registry_and_the_reset():
    def limited(_r: httpx.Request) -> httpx.Response:
        return httpx.Response(429, headers={"x-ratelimit-reset": "1798553353"})

    with pytest.raises(ProviderError) as exc:
        run_with(
            httpx.MockTransport(limited),
            lambda h: dockerhub.tags(h, "postgres", "trixie"),
        )
    assert str(exc.value) == (
        "Docker Hub postgres: rate limit reached (180 requests a minute) until 14:09 UTC; "
        "the last tags fetched are kept."
    )


def test_dockerhub_missing_repository(fetch):
    with pytest.raises(ProviderError, match="Docker Hub lists no repository nope/nope"):
        fetch(lambda h: dockerhub.tags(h, "nope/nope", "x"))


def test_quay_tags_with_dates_and_digests(fetch):
    tags = fetch(lambda h: quay.tags(h, "prometheus/prometheus", "-distroless"))
    assert [t.name for t in tags][:3] == [
        "main-distroless",
        "v3-distroless",
        "latest-distroless",
    ]
    t = next(t for t in tags if t.name == "v3.17.0-distroless")
    assert t.pushed_on == date(2026, 12, 11)
    assert t.digest and t.digest.startswith("sha256:733d2105")


def test_quay_paging_is_capped():
    calls: list[str] = []

    def endless(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return httpx.Response(
            200, json={"has_additional": True, "tags": [{"name": "v1"}]}
        )

    run_with(httpx.MockTransport(endless), lambda h: quay.tags(h, "a/b", "v"))
    assert len(calls) == quay.MAX_PAGES


def test_quay_one_tag_and_a_missing_tag(fetch):
    t = fetch(lambda h: quay.tag(h, "prometheus/prometheus", "v3.0.0"))
    assert t is not None and t.pushed_on == date(2024, 11, 14)

    def empty(_r: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json={"tags": [], "page": 1, "has_additional": False}
        )

    assert (
        run_with(httpx.MockTransport(empty), lambda h: quay.tag(h, "a/b", "v9")) is None
    )


def test_quay_needs_a_namespace_and_names_429():
    with pytest.raises(ProviderError, match="namespace/repository"):
        quay.page_url("prometheus")
    assert quay.page_url("prometheus/prometheus") == (
        "https://quay.io/repository/prometheus/prometheus?tab=tags"
    )

    def limited(_r: httpx.Request) -> httpx.Response:
        return httpx.Response(429)

    with pytest.raises(
        ProviderError, match=r"^Quay a/b: rate limit reached \(HTTP 429\)"
    ):
        run_with(httpx.MockTransport(limited), lambda h: quay.tags(h, "a/b", "v"))
