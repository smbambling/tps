"""M71: refreshing selected products keeps every other product's last outcome."""

from datetime import UTC, datetime

from tps.domain.refresh_scope import kept_results, unknown_ids
from tps.schemas.evidence import SourceResult

EARLIER = datetime(2026, 12, 1, tzinfo=UTC)
EVEN_EARLIER = datetime(2026, 11, 1, tzinfo=UTC)


def _r(source: str, *ids: str, **over) -> SourceResult:
    fields = {"ok": True, **over}
    return SourceResult(source=source, kind="lifecycle", product_ids=list(ids), **fields)


def test_results_of_refreshed_products_go_and_the_rest_stay_with_their_time():
    kept = kept_results(
        [_r("endoflife:rhel", "rhel"), _r("rgs:rke2-k3s", "k3s")], EARLIER, {"rhel"}
    )
    assert [(r.source, r.product_ids, r.refreshed_at) for r in kept] == [
        ("rgs:rke2-k3s", ["k3s"], EARLIER)
    ]


def test_a_shared_source_keeps_only_the_products_not_refreshed():
    kept = kept_results([_r("kubernetes-fallback", "k3s", "rke2")], EARLIER, {"k3s"})
    assert [(r.product_ids, r.refreshed_at) for r in kept] == [(["rke2"], EARLIER)]


def test_a_result_kept_twice_keeps_its_first_time():
    kept = kept_results([_r("endoflife:rhel", "rhel", refreshed_at=EVEN_EARLIER)], EARLIER, {"k3s"})
    assert kept[0].refreshed_at == EVEN_EARLIER


def test_a_failure_is_kept_as_it_was():
    failed = _r("rgs:rke2-k3s", "k3s", ok=False, message="HTTP 404")
    assert kept_results([failed], EARLIER, {"rhel"})[0].message == "HTTP 404"


def test_unknown_ids_once_each_in_order():
    assert unknown_ids(["nope", "rhel", "gone", "nope"], {"rhel"}) == ["nope", "gone"]
