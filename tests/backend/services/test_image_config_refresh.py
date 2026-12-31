"""D-84 on Refresh evidence: an overwritten tag's build steps, read once per digest."""

import httpx
import pytest
from sqlalchemy import select

from evidence_recorded import ROUTES, recorded
from tps.auth import get_current_user
from tps.db.models import EvidenceRecordRow
from tps.reporting import snapshot_builder
from tps.services import evidence

LAYERS = "https://hub.docker.com/v2/repositories/internetsystemsconsortium/bind9/tags/9.18/images"


@pytest.fixture
def calls(monkeypatch):
    seen: list[str] = []
    routes = dict(ROUTES)
    monkeypatch.setattr(
        evidence,
        "make_client",
        lambda: httpx.AsyncClient(transport=recorded(routes, calls=seen)),
    )
    return seen


def _bind(save, tag: str, version: str = "9.18.20"):
    save("team", "ops", {"team_id": "ops", "display_name": "Ops"})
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
            "builds": [{"tag": tag, "contents": [{"product_id": "bind9", "version": version}]}],
        },
    )
    save(
        "platform",
        "vm",
        {
            "platform_id": "vm",
            "display_name": "VM",
            "category": "vm",
            "platform_model": "layered",
            "team_id": "ops",
            "installations": [],
        },
    )
    save(
        "service",
        "dns",
        {
            "service_id": "dns",
            "display_name": "DNS",
            "team_id": "ops",
            "component_profiles": [
                {
                    "profile_id": "p",
                    "display_name": "p",
                    "containers": [
                        {"name": "named", "image": {"product_id": "bind9-image", "tag": tag}}
                    ],
                }
            ],
            "instances": [
                {
                    "instance_id": "dns-a",
                    "display_name": "a",
                    "hosting_platform_id": "vm",
                    "component_profile_id": "p",
                }
            ],
        },
    )


def _row(db):
    (svc,) = snapshot_builder.load(db).services
    return svc.instances[0].base_images[0]


def test_the_reading_runs_after_the_tags_and_once_per_digest(db, save, calls):
    _bind(save, "9.18")
    run = evidence.refresh(db, get_current_user())
    (config,) = [r for r in run.results if r.kind == "config"]
    assert (config.source, config.ok, config.item_count) == (
        "dockerhub:internetsystemsconsortium/bind9",
        True,
        1,
    )
    assert calls.count(LAYERS) == 1
    b = _row(db)
    assert (b.currency_band, b.ships, b.newer_line_tag) == ("amber", "bind9 9.18.50", "9.21")
    # The digest is unchanged: no request, and the reading is kept.
    calls.clear()
    run = evidence.refresh(db, get_current_user(), ["bind9-image"])
    assert LAYERS not in calls and not [r for r in run.results if r.kind == "config"]
    assert _row(db).ships == "bind9 9.18.50"


def test_a_unique_tag_is_never_read(db, save, calls):
    _bind(save, "9.18.20")  # not listed, and as precise as its content
    evidence.refresh(db, get_current_user())
    assert not any("/images" in c for c in calls)


def test_a_failed_reading_is_named_and_keeps_the_last(db, save, calls, monkeypatch):
    _bind(save, "9.18")
    evidence.refresh(db, get_current_user())
    # A rebuild since: the stored reading's digest no longer matches the tag's.
    (cfg,) = db.scalars(select(EvidenceRecordRow).where(EvidenceRecordRow.kind == "config"))
    cfg.payload = {**cfg.payload, "digest": "sha256:older"}
    db.commit()

    def limited(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/images"):
            return httpx.Response(429)
        return recorded(dict(ROUTES)).handle_request(request)

    monkeypatch.setattr(
        evidence, "make_client", lambda: httpx.AsyncClient(transport=httpx.MockTransport(limited))
    )
    run = evidence.refresh(db, get_current_user())
    (failed,) = [r for r in run.results if r.kind == "config"]
    assert not failed.ok and "rate limit reached" in (failed.message or "")
    assert _row(db).ships == "bind9 9.18.50"


CURRENT = "sha256:1ffb29c718ee2540c5643c1e8166629a07bbd505f99107baae535e9f86eb7eef"


def test_two_copies_of_a_tag_cost_one_read_and_only_the_old_copy_repulls(db, save, calls):
    # D-86: services on the old 9.18 and on the current one.
    _bind(save, "9.18")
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
                {
                    "tag": "9.18",
                    "digest": "sha256:" + "a" * 64,
                    "contents": [{"product_id": "bind9", "version": "9.18.20"}],
                },
                {
                    "tag": "9.18",
                    "digest": CURRENT,
                    "contents": [{"product_id": "bind9", "version": "9.18.50"}],
                },
            ],
        },
        base=1,
    )
    evidence.refresh(db, get_current_user())
    assert calls.count(LAYERS) == 1
    old = _row(db)
    assert old.ships == "bind9 9.18.50" and old.build_label is not None


def test_an_empty_build_is_read(db, save, calls):
    _bind(save, "9.18")
    save(
        "software_product",
        "bind9-image",
        {
            "product_id": "bind9-image",
            "display_name": "bind9",
            "purpose": "image",
            "package_type": "image",
            "image_repository": "docker.io/internetsystemsconsortium/bind9",
            "builds": [{"tag": "9.18"}],
        },
        base=1,
    )
    evidence.refresh(db, get_current_user())
    assert calls.count(LAYERS) == 1
    rows = db.scalars(select(EvidenceRecordRow).where(EvidenceRecordRow.kind == "config"))
    (read,) = [r.payload for r in rows]
    assert {v["name"]: v["value"] for v in read["variables"]}["BIND9_VERSION"] == "9.18.50"
