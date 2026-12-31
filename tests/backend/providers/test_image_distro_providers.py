"""D-85: a build's distro, from responses recorded 2026-12-31 (no live calls)."""

from datetime import UTC, datetime

from evidence_recorded import FIXTURES, run_with
from tps.domain import image_contents
from tps.providers import official_images
from tps.providers.base import Http
from tps.providers.registry import fetch_image_config, fetch_image_tags, image_tags_ref
from tps.schemas.inventory import SoftwareProductDraft

NOW = datetime(2026, 12, 31, tzinfo=UTC)


def _image(pid: str, repo: str) -> SoftwareProductDraft:
    return SoftwareProductDraft(
        product_id=pid, display_name=pid, purpose="x", package_type="image", image_repository=repo
    )


def _read(fetch, repo: str, tag: str):
    img = _image("img", repo)
    ref = image_tags_ref(img)
    assert ref is not None
    return fetch(lambda h: fetch_image_config(h, img, ref, tag, "sha256:x", NOW))


def test_the_list_keeps_each_entrys_tags_with_its_architectures():
    entries = official_images.entries((FIXTURES / "official_images_python.txt").read_text())
    slim = next(e for e in entries if "3.12-slim" in e.tags)
    assert slim.tags[0] == "3.12.16-slim-trixie" and "amd64" in slim.architectures
    windows = [e for e in entries if "latest" in e.tags and e.architectures == ["windows-amd64"]]
    assert windows  # `latest` is shared with Windows entries, skipped when reading
    d = image_contents.distro_from_official("latest", entries)
    assert d is not None and (d.name, d.version) == ("Debian", "13")
    assert image_contents.distro_from_official("3.12.15-slim", entries) is None  # dropped


def test_postgres_alpine_from_the_tags_job_costs_no_request(fetch):
    pg = _image("postgres-image", "docker.io/library/postgres")
    ref = image_tags_ref(pg)
    assert ref is not None
    calls: list[str] = []
    ev, _ = fetch(lambda h: fetch_image_tags(h, pg, ref, ["15.20-trixie"], NOW), calls=calls)
    assert ev.official_entries and not any("/images" in c for c in calls)
    d = image_contents.distro_from_official("17-alpine", ev.official_entries)
    assert d is not None and (d.name, d.version) == ("Alpine Linux", "3.25")


def test_python_off_the_list_reads_debian_13_from_its_build_steps(fetch):
    read = _read(fetch, "docker.io/library/python", "3.12.15-slim")
    assert read is not None and read.distro_checked and read.distro is not None
    assert (read.distro.name, read.distro.version, read.distro.source) == (
        "Debian",
        "13",
        "build_steps",
    )
    assert [v.name for v in read.variables] == ["PYTHON_VERSION"]


def test_ubuntu_reads_its_version_label(fetch):
    read = _read(fetch, "docker.io/library/ubuntu", "24.04")
    assert read is not None and read.distro is not None
    assert (read.distro.name, read.distro.version) == ("Ubuntu", "24.04")


def test_bind9_reads_alpine_3_24_in_the_same_reading_as_its_version(fetch):
    read = _read(fetch, "docker.io/internetsystemsconsortium/bind9", "9.18")
    assert read is not None and read.distro is not None
    assert (read.distro.name, read.distro.version) == ("Alpine Linux", "3.24")
    assert [v.value for v in read.variables] == ["9.18.50"]


def test_busybox_reads_nothing_and_says_so(fetch):
    read = _read(fetch, "docker.io/library/busybox", "1.37")
    assert read is not None and read.distro_checked and read.distro is None


def test_the_remaining_count_is_kept_from_successful_replies():
    from evidence_recorded import recorded

    async def go(http: Http):
        img = _image("img", "docker.io/library/python")
        ref = image_tags_ref(img)
        assert ref is not None
        await fetch_image_config(http, img, ref, "3.12.15-slim", "sha256:x", NOW)
        return http.remaining

    assert run_with(recorded(), go) == {"hub.docker.com": 150}
