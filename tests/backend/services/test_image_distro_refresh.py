"""D-85 on Refresh evidence: distro reads as a later step, within Docker Hub's budget."""

import httpx
import pytest
from sqlalchemy import select

from evidence_recorded import ROUTES, recorded
from tps.auth import get_current_user
from tps.config import Settings
from tps.db.models import EvidenceRecordRow
from tps.schemas.evidence import ImageConfigEvidence
from tps.services import evidence

OLD = "https://hub.docker.com/v2/repositories/library/python/tags/3.12.15-slim/images"
BIND = "https://hub.docker.com/v2/repositories/internetsystemsconsortium/bind9/tags/9.18/images"


@pytest.fixture
def calls(monkeypatch):
    seen: list[str] = []
    monkeypatch.setattr(
        evidence,
        "make_client",
        lambda: httpx.AsyncClient(transport=recorded(dict(ROUTES), calls=seen)),
    )
    return seen


def _reserve(monkeypatch, n: int) -> None:
    monkeypatch.setattr(evidence, "get_settings", lambda: Settings(evidence_dockerhub_reserve=n))


def _python(save, *tags: str) -> None:
    save(
        "software_product",
        "python",
        {"product_id": "python", "display_name": "Python", "purpose": "runtime"},
    )
    save(
        "software_product",
        "python-image",
        {
            "product_id": "python-image",
            "display_name": "python",
            "purpose": "image",
            "package_type": "image",
            "image_repository": "docker.io/library/python",
            "builds": [
                {"tag": t, "contents": [{"product_id": "python", "version": t.split("-")[0]}]}
                for t in tags
            ],
        },
    )


def _readings(db) -> dict[str, ImageConfigEvidence]:
    rows = db.scalars(select(EvidenceRecordRow).where(EvidenceRecordRow.kind == "config"))
    return {r.payload["tag"]: ImageConfigEvidence.model_validate(r.payload) for r in rows}


def test_the_list_costs_nothing_and_a_tag_off_it_is_read_once(db, save, calls):
    _python(save, "3.12.16-slim", "3.12.15-slim")
    run = evidence.refresh(db, get_current_user())
    assert calls.count(OLD) == 1 and not any("3.12.16-slim/images" in c for c in calls)
    (cfg,) = [r for r in run.results if r.kind == "config"]
    assert cfg.ok and cfg.distro_not_checked == []
    read = _readings(db)["3.12.15-slim"]
    assert read.distro is not None and (read.distro.name, read.distro.version) == ("Debian", "13")
    # The digest is unchanged: nothing is read again.
    calls.clear()
    evidence.refresh(db, get_current_user())
    assert OLD not in calls


def test_an_exhausted_budget_defers_and_never_fails(db, save, calls, monkeypatch):
    _reserve(monkeypatch, 150)  # the recorded replies say 150 left
    _python(save, "3.12.15-slim")
    run = evidence.refresh(db, get_current_user())
    assert OLD not in calls and run.failed_count == 0
    (cfg,) = [r for r in run.results if r.kind == "config"]
    assert cfg.ok and cfg.distro_not_checked == ["python-image:3.12.15-slim"]
    assert "kept for tag lists and version reads" in (cfg.distro_not_checked_reason or "")
    assert _readings(db) == {}
    # Room again at the next refresh: read then.
    _reserve(monkeypatch, 40)
    evidence.refresh(db, get_current_user())
    assert calls.count(OLD) == 1 and "3.12.15-slim" in _readings(db)


def test_a_rate_limit_on_a_distro_read_defers_it(db, save, monkeypatch):
    _python(save, "3.12.15-slim")

    def limited(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/images"):
            return httpx.Response(429)
        return recorded(dict(ROUTES)).handle_request(request)

    monkeypatch.setattr(
        evidence, "make_client", lambda: httpx.AsyncClient(transport=httpx.MockTransport(limited))
    )
    run = evidence.refresh(db, get_current_user())
    (cfg,) = [r for r in run.results if r.kind == "config"]
    assert cfg.ok and run.failed_count == 0
    assert cfg.distro_not_checked == ["python-image:3.12.15-slim"]
    assert "rate limit reached" in (cfg.distro_not_checked_reason or "")


def test_a_tag_needing_both_reads_is_one_request(db, save, calls):
    save(
        "software_product",
        "bind9",
        {"product_id": "bind9", "display_name": "bind9", "purpose": "dns"},
    )
    save(
        "software_product",
        "bind9-image",
        {
            "product_id": "bind9-image",
            "display_name": "bind9",
            "purpose": "image",
            "package_type": "image",
            "image_repository": "docker.io/internetsystemsconsortium/bind9",
            "builds": [
                {"tag": "9.18", "contents": [{"product_id": "bind9", "version": "9.18.20"}]}
            ],
        },
    )
    evidence.refresh(db, get_current_user())
    assert calls.count(BIND) == 1
    read = _readings(db)["9.18"]
    assert read.distro is not None and read.distro.name == "Alpine Linux"
    assert [v.value for v in read.variables] == ["9.18.50"]
