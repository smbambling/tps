"""M71: refreshing selected products. Pure.

A refresh of some products keeps every other product's last outcome, so the Catalog's Last
refresh and the evidence drawer still describe the whole catalog after it."""

from collections.abc import Collection, Sequence
from datetime import datetime

from tps.schemas.evidence import SourceResult


def kept_results(
    previous: Sequence[SourceResult], previous_finished_at: datetime, scope: Collection[str]
) -> list[SourceResult]:
    """The earlier run's results for products outside `scope`. A source shared with a
    refreshed product (the Kubernetes fallback for K3s and RKE2) keeps only the others, and
    each kept result remembers when it was read."""
    out: list[SourceResult] = []
    for r in previous:
        others = [pid for pid in r.product_ids if pid not in scope]
        if others:
            out.append(
                r.model_copy(
                    update={
                        "product_ids": others,
                        "refreshed_at": r.refreshed_at or previous_finished_at,
                    }
                )
            )
    return out


def unknown_ids(requested: Sequence[str], known: Collection[str]) -> list[str]:
    """Requested product IDs the catalog doesn't hold, in the order given, once each."""
    return list(dict.fromkeys(pid for pid in requested if pid not in known))
