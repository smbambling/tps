import asyncio
from datetime import date

import httpx
import pytest

from evidence_recorded import FIXTURES, NOW, run_with
from tps.config import Settings
from tps.domain import currency
from tps.domain.sources import SourceRef
from tps.providers import (
    anitya,
    artifacthub,
    endoflife,
    github,
    gitlab,
    helm,
    k3s_rke2,
    registry,
    rgs,
)
from tps.providers.base import Http, ProviderError
from tps.schemas.common import EvidenceProvider as P
from tps.schemas.inventory import SoftwareProductDraft


def test_endoflife_lifecycle_dates(fetch):
    evs = fetch(lambda h: endoflife.lifecycle(h, "rhel", "rhel", NOW))
    r8 = next(e for e in evs if e.version_line == "8")
    assert (r8.maintenance_from, r8.support_end_date, r8.extended_end_date) == (
        date(2024, 5, 31),
        date(2029, 5, 31),
        date(2033, 5, 31),
    )
    assert r8.provider_name == "endoflife.date" and not r8.is_fallback
    assert r8.source_url == "https://endoflife.date/rhel"


def test_endoflife_latest_per_release(fetch):
    rels = fetch(lambda h: endoflife.releases(h, "rhel", "rhel", NOW))
    assert {r.version for r in rels} == {"10.3", "9.9", "8.10", "7.9"}


def test_kubernetes_fallback_is_labelled(fetch):
    evs = fetch(
        lambda h: registry.fetch_lifecycle(
            h, "k3s", SourceRef(P.KUBERNETES_FALLBACK, None), NOW
        )
    )
    assert evs and all(e.is_fallback for e in evs)
    assert evs[0].provider_name == "Kubernetes upstream (fallback)"


def test_rgs_tables_by_heading(fetch):
    evs = fetch(lambda h: rgs.lifecycle(h, "rke2", "rke2-k3s", NOW))
    l135 = next(e for e in evs if e.version_line == "1.35")
    assert (l135.released_on, l135.maintenance_from, l135.support_end_date) == (
        date(2025, 12, 30),
        date(2026, 12, 28),
        date(2027, 7, 17),
    )
    rancher = fetch(lambda h: rgs.lifecycle(h, "rancher", "rancher", NOW))
    assert next(e for e in rancher if e.version_line == "2.8").maintenance_from == date(
        2024, 9, 22
    )
    harvester = fetch(lambda h: rgs.lifecycle(h, "harvester", "harvester", NOW))
    stable = next(e for e in harvester if e.version_line == "1.3.2")
    assert stable.maintenance_from is None and stable.support_end_date == date(
        2025, 6, 13
    )


def test_rgs_unknown_table_lists_known_ones(fetch):
    with pytest.raises(ProviderError, match="harvester, rancher, rke2-k3s"):
        fetch(lambda h: rgs.lifecycle(h, "x", "nope", NOW))


@pytest.mark.parametrize(
    ("text", "out"),
    [
        ("15 Sept 2026", date(2026, 9, 15)),
        ("28 July 2023", date(2023, 7, 28)),
        ("", None),
        ("TBD", None),
    ],
)
def test_rgs_dates(text, out):
    assert rgs.parse_rgs_date(text) == out


def test_k3s_channels_plus_repository_dates(fetch):
    rels = fetch(lambda h: k3s_rke2.releases(h, "k3s", P.K3S_CHANNELS, NOW))
    channel = {r.version for r in rels if r.provider_name == "K3s release channels"}
    assert channel == {
        "v1.28.15+k3s1",
        "v1.30.14+k3s2",
        "v1.31.14+k3s1",
        "v1.37.4+k3s1",
    }
    repo = [r for r in rels if r.provider_name == "GitHub releases"]
    assert {r.version for r in repo} >= {"v1.31.0+k3s1"} and "v9.9.9-draft" not in {
        r.version for r in repo
    }
    assert next(r for r in repo if r.version == "v1.31.0-rc1+k3s1").prerelease


def test_k3s_channels_alone_is_enough(fetch):
    routes = {"https://update.k3s.io/v1-release/channels": "k3s_channels.json"}
    assert fetch(lambda h: k3s_rke2.releases(h, "k3s", P.K3S_CHANNELS, NOW), routes)
    with pytest.raises(ProviderError):
        fetch(lambda h: k3s_rke2.releases(h, "k3s", P.K3S_CHANNELS, NOW), {})


def test_gitlab_marks_upcoming_as_prerelease(fetch):
    rels = fetch(lambda h: gitlab.releases(h, "x", "group/project", NOW))
    assert [(r.version, r.prerelease) for r in rels] == [
        ("v2.3.1", False),
        ("v2.4.0", True),
        ("v2.3.0", False),
    ]
    assert rels[0].released_on == date(2026, 10, 1)


def test_helm_index(fetch):
    rels = fetch(
        lambda h: helm.releases(
            h, "ing", "https://charts.example.test/", "ingress-nginx", NOW
        )
    )
    assert [r.version for r in rels] == ["4.11.2", "4.10.0", "4.12.0-beta.0"]
    assert rels[0].released_on == date(2024, 8, 15)
    with pytest.raises(ProviderError, match="not in"):
        fetch(
            lambda h: helm.releases(
                h, "x", "https://charts.example.test", "missing", NOW
            )
        )
    with pytest.raises(ProviderError, match="HTTP"):
        fetch(lambda h: helm.releases(h, "x", "oci://ghcr.io/x", "x", NOW))


def test_http_errors_become_provider_errors_and_responses_are_cached(fetch):
    calls: list[str] = []

    async def twice(h):
        await endoflife.lifecycle(h, "rhel", "rhel", NOW)
        return await endoflife.releases(h, "rhel", "rhel", NOW)

    fetch(twice, calls=calls)
    assert calls == ["https://endoflife.date/api/v1/products/rhel"]
    with pytest.raises(ProviderError, match="HTTP 404"):
        fetch(lambda h: github.releases(h, "x", "no/repo", NOW))


def test_registry_helm_needs_chart_fields(fetch):
    product = SoftwareProductDraft(
        product_id="c", display_name="C", purpose="", package_type="helm-chart"
    )
    with pytest.raises(ProviderError):
        fetch(
            lambda h: registry.fetch_releases(h, product, SourceRef(P.HELM, None), NOW)
        )


def _rate_limited(_request: httpx.Request) -> httpx.Response:
    headers = {"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1798120800"}
    return httpx.Response(
        403, headers=headers, json={"message": "API rate limit exceeded"}
    )


def test_github_rate_limit_names_the_reset_and_the_token(monkeypatch):
    monkeypatch.setattr(github, "get_settings", lambda: Settings(github_token=None))
    transport = httpx.MockTransport(_rate_limited)
    with pytest.raises(ProviderError) as exc:
        run_with(
            transport, lambda h: github.releases(h, "p", "prometheus/prometheus", NOW)
        )
    assert str(exc.value) == (
        "GitHub prometheus/prometheus: API rate limit reached until 2026-12-24 14:00 UTC; "
        "set GITHUB_TOKEN to raise the limit from 60 to 5,000 requests an hour."
    )

    monkeypatch.setattr(github, "get_settings", lambda: Settings(github_token="t"))
    with pytest.raises(
        ProviderError, match="configured GITHUB_TOKEN has no requests left"
    ):
        run_with(
            transport, lambda h: github.releases(h, "p", "prometheus/prometheus", NOW)
        )


def test_github_other_403_keeps_the_http_status():
    def forbidden(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, headers={"x-ratelimit-remaining": "42"})

    with pytest.raises(ProviderError, match="HTTP 403"):
        run_with(
            httpx.MockTransport(forbidden),
            lambda h: github.releases(h, "p", "a/b", NOW),
        )


def _get(transport: httpx.MockTransport, urls, **kw):
    async def go():
        async with httpx.AsyncClient(transport=transport) as client:
            http = Http(client, retry_delay=0, **kw)
            return await asyncio.gather(
                *(http.get(u) for u in urls), return_exceptions=True
            )

    return asyncio.run(go())


def test_dropped_connection_is_retried_once():
    calls: list[str] = []

    def flaky(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        if len(calls) == 1:
            raise httpx.ConnectError("dropped")
        return httpx.Response(200, json={})

    [resp] = _get(httpx.MockTransport(flaky), ["https://a.test/x"])
    assert resp.status_code == 200 and len(calls) == 2


@pytest.mark.parametrize("exc", [httpx.ConnectError, httpx.RemoteProtocolError])
def test_retry_gives_up_after_one_more_attempt(exc):
    calls: list[str] = []

    def down(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        raise exc("dropped")

    [err] = _get(httpx.MockTransport(down), ["https://a.test/x"])
    assert isinstance(err, ProviderError) and exc.__name__ in str(err)
    assert len(calls) == 2


def test_http_errors_and_timeouts_are_not_retried():
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if request.url.path == "/timeout":
            raise httpx.ReadTimeout("slow")
        return httpx.Response(503)

    errs = _get(
        httpx.MockTransport(handler), ["https://a.test/503", "https://a.test/timeout"]
    )
    assert all(isinstance(e, ProviderError) for e in errs)
    assert sorted(calls) == ["/503", "/timeout"]


def test_at_most_two_requests_per_host_at_once():
    active: dict[str, int] = {}
    peak: dict[str, int] = {}

    async def handler(request: httpx.Request) -> httpx.Response:
        host = request.url.host
        active[host] = active.get(host, 0) + 1
        peak[host] = max(peak.get(host, 0), active[host])
        await asyncio.sleep(0.01)
        active[host] -= 1
        return httpx.Response(200, json={})

    urls = [f"https://{h}/{n}" for h in ("a.test", "b.test") for n in range(6)]
    _get(httpx.MockTransport(handler), urls, per_host=2)
    assert peak == {"a.test": 2, "b.test": 2}


AH_KEY = "prometheus-community/kube-prometheus-stack"


def test_artifacthub_versions_dates_prerelease_and_deprecated(fetch):
    rels = fetch(lambda h: artifacthub.releases(h, "kps", AH_KEY, NOW))
    assert [r.version for r in rels] == [
        "96.10.0",
        "96.9.6",
        "96.9.5",
        "96.9.4",
        "97.0.0-rc.1",
    ]
    assert rels[0].released_on == date(2026, 12, 25)
    assert rels[-1].prerelease and not rels[0].prerelease
    assert rels[0].source_url == f"https://artifacthub.io/packages/helm/{AH_KEY}"
    assert not any(r.chart_deprecated for r in rels)
    with pytest.raises(ProviderError, match="Artifact Hub lists no Helm chart x/y"):
        fetch(lambda h: artifacthub.releases(h, "x", "x/y", NOW))


def test_artifacthub_deprecated_chart_is_flagged():
    body = {
        "deprecated": True,
        "available_versions": [{"version": "1.0.0", "ts": 1700000000}],
    }
    transport = httpx.MockTransport(lambda _r: httpx.Response(200, json=body))
    [rel] = run_with(transport, lambda h: artifacthub.releases(h, "p", "a/b", NOW))
    assert rel.chart_deprecated and rel.released_on == date(2023, 11, 14)


def test_artifacthub_declared_images_and_lookup_by_repository(fetch):
    chart = fetch(lambda h: artifacthub.chart(h, AH_KEY, "96.9.5"))
    assert "quay.io/prometheus/prometheus:v3.17.0-distroless" in chart.images
    assert "https://github.com/prometheus-community/helm-charts" in chart.source_links
    repo = "https://prometheus-community.github.io/helm-charts/"
    assert fetch(lambda h: artifacthub.find(h, repo, "kube-prometheus-stack")) == AH_KEY
    oci = "oci://ghcr.io/prometheus-community/charts/kube-prometheus-stack"
    found = fetch(lambda h: artifacthub.find(h, oci, "kube-prometheus-stack"))
    assert found == "kube-prometheus-stack-oci/kube-prometheus-stack"
    assert (
        fetch(
            lambda h: artifacthub.find(h, "https://other.test", "kube-prometheus-stack")
        )
        is None
    )


def test_registry_reads_artifacthub_sources(fetch):
    product = SoftwareProductDraft(
        product_id="kps", display_name="KPS", purpose="", package_type="helm-chart"
    )
    ref = SourceRef(P.ARTIFACTHUB, AH_KEY)
    rels = fetch(lambda h: registry.fetch_releases(h, product, ref, NOW))
    assert rels[0].provider_name == "Artifact Hub"


def _limited_then_feed(request: httpx.Request) -> httpx.Response:
    if request.url.host == "api.github.com":
        return _rate_limited(request)
    return httpx.Response(
        200, content=(FIXTURES / "github_prometheus_releases.atom").read_bytes()
    )


def test_github_falls_back_to_the_releases_feed_when_the_quota_runs_out(fetch):
    transport = httpx.MockTransport(_limited_then_feed)
    rels = run_with(
        transport,
        lambda h: github.releases(
            h, "p", "prometheus/prometheus", NOW, feed_fallback=True
        ),
    )
    assert rels[0].version == "v3.17.0" and rels[0].released_on == date(2026, 12, 11)
    assert {r.provider_name for r in rels} == {github.FEED_PROVIDER_NAME}
    rc = next(r for r in rels if r.version == "v3.17.0-rc.1")
    assert rc.prerelease and not rels[0].prerelease
    # Channel sources (K3s/RKE2) keep the API: no fallback, the rate-limit error stands.
    with pytest.raises(ProviderError, match="rate limit"):
        run_with(
            transport, lambda h: github.releases(h, "p", "prometheus/prometheus", NOW)
        )


def test_github_feed_failure_keeps_the_rate_limit_message():
    with pytest.raises(ProviderError, match="rate limit reached.*feed failed too"):
        run_with(
            httpx.MockTransport(_rate_limited),
            lambda h: github.releases(h, "p", "a/b", NOW, feed_fallback=True),
        )


def test_anitya_versions_dates_and_prereleases(fetch):
    rels = fetch(lambda h: anitya.releases(h, "irrd", "22896", NOW))
    assert [r.version for r in rels][:2] == ["4.5.6", "4.5.5"]
    assert rels[0].released_on == date(2026, 12, 14) and not rels[0].prerelease
    assert rels[-1].version == "4.0.0rc1" and rels[-1].prerelease
    assert rels[0].provider_name == "release-monitoring.org"
    assert rels[0].source_url == "https://release-monitoring.org/project/22896/"
    with pytest.raises(ProviderError, match="release-monitoring.org has no project 1"):
        fetch(lambda h: anitya.releases(h, "x", "1", NOW))


def test_anitya_search_and_registry(fetch):
    found = fetch(lambda h: anitya.search(h, "prometheus"))
    by_id = {p.project_id: p for p in found}
    assert by_id[6527].homepage == "https://github.com/prometheus/prometheus"
    assert by_id[6527].backend == "GitHub"
    product = SoftwareProductDraft(product_id="irrd", display_name="IRRd", purpose="")
    rels = fetch(
        lambda h: registry.fetch_releases(h, product, SourceRef(P.ANITYA, "22896"), NOW)
    )
    assert len(rels) == 5


def test_artifacthub_search_fills_and_newest_chart_images(fetch):
    packages = fetch(lambda h: artifacthub.search(h, "kube-prometheus-stack"))
    assert AH_KEY in [p.key for p in packages]
    assert fetch(lambda h: artifacthub.package_fills(h, AH_KEY)) == {
        "chart_repo_url": "https://prometheus-community.github.io/helm-charts",
        "chart_name": "kube-prometheus-stack",
    }
    kps = SoftwareProductDraft(
        product_id="kps", display_name="KPS", purpose="", package_type="helm-chart"
    )
    found = fetch(
        lambda h: registry.fetch_chart_images(
            h, kps, SourceRef(P.ARTIFACTHUB, AH_KEY), NOW
        )
    )
    assert found.key == AH_KEY
    [ev] = found.items
    assert ev.chart_version == "96.10.0"  # newest stable; 97.0.0-rc.1 doesn't count
    assert "quay.io/prometheus/prometheus:v3.18.0-distroless" in ev.images
    unlisted = kps.model_copy(
        update={
            "chart_repo_url": "https://other.test",
            "chart_name": "kube-prometheus-stack",
        }
    )
    found = fetch(
        lambda h: registry.fetch_chart_images(h, unlisted, SourceRef(P.HELM, None), NOW)
    )
    assert found.key is None and found.items == []


# D-49: the update target's link from each provider's stored evidence.
@pytest.mark.parametrize(
    ("load", "version", "url"),
    [
        (
            lambda h: endoflife.releases(h, "rhel", "rhel", NOW),
            "9.9",
            "https://access.redhat.com/documentation/en-us/red_hat_enterprise_linux/9/html/"
            "9.9_release_notes/index",
        ),
        (
            lambda h: gitlab.releases(h, "x", "group/project", NOW),
            "v2.3.1",
            "https://gitlab.com/group/project/-/releases/v2.3.1",
        ),
        (
            lambda h: anitya.releases(h, "irrd", "22896", NOW),
            "4.5.6",
            "https://release-monitoring.org/project/22896/",
        ),
        (
            lambda h: artifacthub.releases(h, "kps", AH_KEY, NOW),
            "96.10.0",
            f"https://artifacthub.io/packages/helm/{AH_KEY}",
        ),
        # The channel's entry has no page: the repository's release of the same tag does.
        (
            lambda h: k3s_rke2.releases(h, "k3s", P.K3S_CHANNELS, NOW),
            "v1.31.0+k3s1",
            "https://github.com/k3s-io/k3s/releases/tag/v1.31.0%2Bk3s1",
        ),
        # A Helm repository index is not a page.
        (
            lambda h: helm.releases(
                h, "ing", "https://charts.example.test/", "ingress-nginx", NOW
            ),
            "4.11.2",
            None,
        ),
    ],
)
def test_update_target_link_per_provider(fetch, load, version, url):
    assert currency.release_page(version, fetch(load)) == url


def test_update_target_link_from_the_github_feed():
    transport = httpx.MockTransport(_limited_then_feed)
    rels = run_with(
        transport,
        lambda h: github.releases(
            h, "p", "prometheus/prometheus", NOW, feed_fallback=True
        ),
    )
    assert (
        currency.release_page("v3.17.0", rels)
        == "https://github.com/prometheus/prometheus/releases/tag/v3.17.0"
    )
    assert currency.release_page("3.17.0", rels) == currency.release_page(
        "v3.17.0", rels
    )
