"""D-84: an overwritten tag's build steps, from responses recorded 2026-12-31."""

from datetime import UTC, datetime

import httpx
import pytest

from evidence_recorded import run_with
from tps.providers import dockerhub, oci
from tps.providers.base import ProviderError
from tps.providers.registry import fetch_image_config, image_tags_ref
from tps.schemas.inventory import SoftwareProductDraft

NOW = datetime(2026, 12, 31, tzinfo=UTC)
BIND_DIGEST = "sha256:1ffb29c718ee2540c5643c1e8166629a07bbd505f99107baae535e9f86eb7eef"


def _image(pid: str, repo: str) -> SoftwareProductDraft:
    return SoftwareProductDraft(
        product_id=pid, display_name=pid, purpose="x", package_type="image", image_repository=repo
    )


def test_bind9_918_ships_9_18_50_by_its_arg(fetch):
    bind = _image("bind9-image", "docker.io/internetsystemsconsortium/bind9")
    ref = image_tags_ref(bind)
    assert ref is not None
    read = fetch(lambda h: fetch_image_config(h, bind, ref, "9.18", BIND_DIGEST, NOW))
    assert read is not None
    assert (read.tag, read.digest, read.platform) == ("9.18", BIND_DIGEST, "linux/amd64")
    # BIND9_CHECKSUM is no version; the RUN |4 … steps repeat the ARG and are ignored.
    assert [(v.name, v.value, v.instruction) for v in read.variables] == [
        ("BIND9_VERSION", "9.18.50", "ARG")
    ]
    assert read.provider_name == "Docker Hub"
    assert read.source_url == (
        "https://hub.docker.com/layers/internetsystemsconsortium/bind9/9.18/images/"
        "sha256-1ffb29c718ee2540c5643c1e8166629a07bbd505f99107baae535e9f86eb7eef"
    )


def test_a_gone_tag_reads_nothing(fetch):
    assert (
        fetch(lambda h: dockerhub.build_steps(h, "internetsystemsconsortium/bind9", "9.16")) is None
    )


def test_a_hub_429_names_docker_hub_and_keeps_the_reading():
    def limited(_r: httpx.Request) -> httpx.Response:
        return httpx.Response(429)

    with pytest.raises(ProviderError, match="rate limit reached.*the last reading is kept"):
        run_with(
            httpx.MockTransport(limited),
            lambda h: dockerhub.build_steps(h, "internetsystemsconsortium/bind9", "9.18"),
        )


def test_the_registry_api_reads_the_amd64_config_only(fetch):
    calls: list[str] = []
    cfg = fetch(lambda h: oci.config(h, "ghcr.io", "dexidp/dex", "v2.41.1-alpine"), calls=calls)
    assert cfg is not None and cfg.platform == "linux/amd64"
    assert cfg.env == ["PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"]
    assert any("COPY /go/bin/dex" in s for s in cfg.steps)
    # The index, the amd64 manifest and the config blob: never a layer.
    assert sum("/blobs/" in c for c in calls) == 1
    dex = _image("dex-image", "ghcr.io/dexidp/dex")
    ref = image_tags_ref(dex)
    assert ref is not None
    read = fetch(lambda h: fetch_image_config(h, dex, ref, "v2.41.1-alpine", "sha256:x", NOW))
    assert read is not None and read.variables == [] and read.provider_name == "ghcr.io"
