"""D-86 (M74): Read from image, one external build's tag read now from recorded responses
(bind9 9.18; Docker Hub's 429), the draft's repository, nothing stored."""

import httpx
import pytest
from sqlalchemy import func, select

from evidence_recorded import ROUTES, Recorded, recorded
from tps.db.models import EvidenceRecordRow
from tps.services import evidence

READ = "/api/v1/images/read"
TAG = "https://hub.docker.com/v2/namespaces/internetsystemsconsortium/repositories/bind9/tags/9.18"
LAYERS = "https://hub.docker.com/v2/repositories/internetsystemsconsortium/bind9/tags/9.18/images"
CURRENT = "sha256:1ffb29c718ee2540c5643c1e8166629a07bbd505f99107baae535e9f86eb7eef"


def _client(monkeypatch, routes) -> list[str]:
    seen: list[str] = []
    monkeypatch.setattr(
        evidence,
        "make_client",
        lambda: httpx.AsyncClient(transport=recorded(routes, calls=seen)),
    )
    return seen


@pytest.fixture
def bind9(save):
    save(
        "software_product",
        "bind9",
        {
            "product_id": "bind9",
            "display_name": "bind9",
            "purpose": "dns",
            "lifecycle_source": "endoflife:bind-9",
        },
    )
    save(
        "software_product",
        "gosu-tool",
        {"product_id": "gosu-tool", "display_name": "Other", "purpose": "x"},
    )


def _request(contents=()) -> dict:
    return {
        "product_id": "bind9-image",  # not saved yet: the repository comes from the draft
        "repository": "docker.io/internetsystemsconsortium/bind9",
        "tag": "9.18",
        "contents": list(contents),
    }


def test_a_new_images_empty_build_is_read_in_two_requests(client, db, bind9, monkeypatch):
    calls = _client(monkeypatch, dict(ROUTES))
    r = client.post(READ, json=_request())
    assert r.status_code == 200, r.text
    body = r.json()
    assert calls == [TAG, LAYERS]
    assert body["image_read"]["digest"] == CURRENT and body["image_read"]["message"] is None
    assert body["image_read"]["provider_name"] == "Docker Hub"
    (p,) = [p for p in body["read_from_image"] if p["product_id"] == "bind9"]
    assert (p["version"], p["state"], p["variable"]) == ("9.18.50", "new", "BIND9_VERSION")
    assert all(p["product_id"] != "gosu-tool" for p in body["read_from_image"])
    # Read-only: nothing is stored as evidence.
    assert db.scalar(select(func.count()).select_from(EvidenceRecordRow)) == 0


def test_a_content_inside_gets_its_version(client, bind9, monkeypatch):
    _client(monkeypatch, dict(ROUTES))
    inside = [{"installation_id": "c0", "product_id": "bind9", "recorded_version": "9.18.20"}]
    body = client.post(READ, json=_request(inside)).json()
    (p,) = body["read_from_image"]
    assert (p["state"], p["existing_installation_id"], p["newer"]) == ("differs", "c0", True)


def test_a_rate_limit_is_a_message_in_place(client, bind9, monkeypatch):
    limited = Recorded(status=429, headers={"x-ratelimit-reset": "1798725600"})
    calls = _client(monkeypatch, {**ROUTES, TAG: limited})
    r = client.post(READ, json=_request())
    assert r.status_code == 200
    read = r.json()["image_read"]
    assert read["digest"] is None
    assert read["message"] == "Docker Hub refused the read: try again after 14:00 UTC."
    assert calls == [TAG]
    assert r.json()["read_from_image"] == []


def test_no_repository_reads_nothing(client, bind9, monkeypatch):
    calls = _client(monkeypatch, dict(ROUTES))
    body = client.post(READ, json={**_request(), "repository": None}).json()
    assert body["image_read"]["message"] == "Nothing to read: the image names no repository."
    assert calls == []


def test_the_image_field_as_typed_reads_docker_hub(client, bind9, monkeypatch):
    # The new-product form sends the Image field as typed; it reads as the preview stores it.
    calls = _client(monkeypatch, dict(ROUTES))
    body = client.post(READ, json={**_request(), "repository": "internetsystemsconsortium/bind9"}).json()
    assert calls == [TAG, LAYERS]
    assert body["image_read"]["digest"] == CURRENT
