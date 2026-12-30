"""Image names as typed (D-65 note): pull names and Docker Hub links to full repositories."""

import pytest

from tps.domain.image_names import ImageName, InvalidImageName, parse, split_tag

HUB = "docker.io"


@pytest.mark.parametrize(
    ("typed", "expected"),
    [
        ("postgres", ImageName(f"{HUB}/library/postgres")),
        ("postgres:15.20-trixie", ImageName(f"{HUB}/library/postgres", "15.20-trixie")),
        (
            "  docker pull postgres:16.4-bookworm ",
            ImageName(f"{HUB}/library/postgres", "16.4-bookworm"),
        ),
        ("bitnami/postgresql:16.2.0", ImageName(f"{HUB}/bitnami/postgresql", "16.2.0")),
        ("docker.io/library/python", ImageName(f"{HUB}/library/python")),
        ("docker.io/python", ImageName(f"{HUB}/library/python")),
        ("index.docker.io/grafana/grafana", ImageName(f"{HUB}/grafana/grafana")),
        ("Postgres", ImageName(f"{HUB}/library/postgres")),
        (
            "quay.io/prometheus/node-exporter:v1.8.2",
            ImageName("quay.io/prometheus/node-exporter", "v1.8.2"),
        ),
        (
            "harbor.local:5000/team/app:1.0",
            ImageName("harbor.local:5000/team/app", "1.0"),
        ),
        ("localhost/app", ImageName("localhost/app")),
        ("ghcr.io/owner/app", ImageName("ghcr.io/owner/app")),
        (
            "alpine:3.20@sha256:" + "a" * 64,
            ImageName(f"{HUB}/library/alpine", "3.20", "sha256:" + "a" * 64),
        ),
        ("https://hub.docker.com/_/postgres", ImageName(f"{HUB}/library/postgres")),
        (
            "https://hub.docker.com/_/postgres/tags",
            ImageName(f"{HUB}/library/postgres"),
        ),
        (
            "https://hub.docker.com/r/bitnami/postgresql",
            ImageName(f"{HUB}/bitnami/postgresql"),
        ),
        (
            "https://hub.docker.com/layers/library/postgres/16.4-bookworm/images/sha256-abc",
            ImageName(f"{HUB}/library/postgres", "16.4-bookworm"),
        ),
        (
            "https://quay.io/repository/prometheus/node-exporter?tab=tags",
            ImageName("quay.io/prometheus/node-exporter"),
        ),
        ("https://docker.io/library/postgres", ImageName(f"{HUB}/library/postgres")),
        (
            "https://github.com/owner/repo/pkgs/container/app",
            ImageName("ghcr.io/owner/app"),
        ),
        (
            "https://github.com/owner/repo/pkgs/container/repo%2Fworker?tag=1.2",
            ImageName("ghcr.io/owner/repo/worker"),
        ),
        (
            "https://github.com/orgs/acme/packages/container/package/api",
            ImageName("ghcr.io/acme/api"),
        ),
        (
            "https://github.com/users/Someone/packages/container/package/tool",
            ImageName("ghcr.io/someone/tool"),
        ),
        ("https://ghcr.io/owner/app", ImageName("ghcr.io/owner/app")),
        # Spaces around the tag separator, as typed (`nginx: 1.30.9`).
        ("nginx: 1.30.9", ImageName(f"{HUB}/library/nginx", "1.30.9")),
        ("nginx : 1.30.9-alpine", ImageName(f"{HUB}/library/nginx", "1.30.9-alpine")),
        (
            "https://registry.access.redhat.com/ubi9",
            ImageName("registry.access.redhat.com/ubi9"),
        ),
    ],
)
def test_parse(typed: str, expected: ImageName) -> None:
    assert parse(typed) == expected


@pytest.mark.parametrize(
    "typed",
    [
        "",
        "docker pull ",
        "https://hub.docker.com/search?q=postgres",
        "post gres",
        "postgres:",
        "app@sha256:xyz",
        "https://github.com/owner/repo",
        "https://example.com/images/app",
        "https://artifacthub.io/packages/helm/bitnami/postgresql",
        "https://quay.io/repository",
    ],
)
def test_parse_rejects(typed: str) -> None:
    with pytest.raises(InvalidImageName):
        parse(typed)


def test_split_tag() -> None:
    pg = "docker.io/library/postgres"
    assert split_tag("postgres:15.20-trixie", pg) == ImageName(pg, "15.20-trixie")
    assert split_tag("harbor.local/library/postgres:16", pg).tag == "16"  # a mirror
    assert split_tag("postgres:16", None).tag == "16"
    with pytest.raises(InvalidImageName, match="not the image chosen"):
        split_tag("mysql:8.4", pg)
    with pytest.raises(InvalidImageName, match="no tag"):
        split_tag("docker.io/library/postgres", pg)
