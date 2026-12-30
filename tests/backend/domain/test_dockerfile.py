"""D-71: base images read from a Dockerfile's FROM lines, stage names and ARG defaults."""

from tps.domain.dockerfile import CatalogImage, read
from tps.schemas.common import BaseImageRole
from tps.schemas.images import DraftBaseImage

CATALOG = [
    CatalogImage("golang-image", "golang", "docker.io/library/golang"),
    CatalogImage("alpine-image", "alpine", "docker.io/library/alpine"),
    CatalogImage("python-image", "python", "docker.io/library/python"),
    CatalogImage(
        "node-exporter-image", "node-exporter", "quay.io/prometheus/node-exporter"
    ),
]

MULTI = """\
# syntax=docker/dockerfile:1
ARG GO_VERSION=1.23
ARG ALPINE=3.20

FROM --platform=$BUILDPLATFORM golang:${GO_VERSION}-alpine${ALPINE} AS Builder
RUN go build -o /age ./cmd/age

FROM alpine:${ALPINE}
COPY --from=builder /age /usr/local/bin/age
"""


def rows(text: str, draft: list[DraftBaseImage] | None = None):
    return read(text, CATALOG, draft or []).references


def test_multi_stage_roles_args_and_stage_names() -> None:
    build, final = rows(MULTI)
    assert (build.reference, build.tag, build.stage_name, build.role) == (
        "golang:1.23-alpine3.20",
        "1.23-alpine3.20",
        "builder",
        BaseImageRole.BUILD,
    )
    assert (
        build.line == 5 and build.product_id == "golang-image" and build.state == "new"
    )
    assert (final.tag, final.role, final.stage_name, final.product_id) == (
        "3.20",
        BaseImageRole.FINAL,
        None,
        "alpine-image",
    )


def test_final_follows_earlier_stage_chain() -> None:
    text = """\
FROM python:3.12.16-slim-bookworm AS base
FROM golang:1.23 AS tools
FROM base AS final
"""
    base, tools, last = rows(text)
    assert base.role == BaseImageRole.FINAL and tools.role == BaseImageRole.BUILD
    assert last.kind == "stage" and last.state == "no_image" and last.role is None


def test_scratch_final_notes_and_no_final_role() -> None:
    result = read("FROM golang:1.23 AS b\nFROM scratch\n", CATALOG)
    b, s = result.references
    assert b.role == BaseImageRole.BUILD and s.kind == "scratch"
    assert any("FROM scratch" in n for n in result.notes)


def test_arg_without_default_is_unresolved() -> None:
    (r,) = rows("ARG BASE\nFROM ${BASE}:1\n")
    assert r.kind == "unresolved" and r.state == "no_image" and "BASE" in (r.note or "")


def test_arg_default_operators() -> None:
    (r,) = rows("ARG V\nFROM python:${V:-3.13}-slim\n")
    assert r.tag == "3.13-slim"
    (r,) = rows("ARG V=3.11\nARG S\nFROM python:$V${S:+-x}\n")
    assert r.tag == "3.11"


def test_continuations_comments_and_heredoc_bodies() -> None:
    text = """\
FROM \\
  # a comment inside the continuation
  python:3.12 \\
  AS app
RUN <<EOF
FROM alpine:3.1
EOF
"""
    (r,) = rows(text)
    assert (r.reference, r.stage_name, r.line) == ("python:3.12", "app", 1)


def test_escape_directive_backtick() -> None:
    (r,) = rows("# escape=`\nFROM `\n  python:3.12\n")
    assert r.reference == "python:3.12"


def test_untagged_gets_latest_with_note_and_digest_kept() -> None:
    (r,) = rows("FROM python\n")
    assert r.tag == "latest" and "latest" in (r.note or "")
    digest = "sha256:" + "a" * 64
    (r,) = rows(f"FROM python@{digest}\n")
    assert r.tag is None and r.digest == digest and r.note is None


def test_mirror_and_unknown_image() -> None:
    (r,) = rows("FROM harbor.example.com/library/python:3.12\n")
    assert (r.product_id, r.registry) == ("python-image", "harbor.example.com/library")
    (r,) = rows("FROM quay.io/prometheus/node-exporter:v1.8.2\n")
    assert (r.product_id, r.registry) == ("node-exporter-image", None)
    (r,) = rows("FROM bitnami/postgresql:16\n")
    assert r.state == "not_in_catalog" and r.pull_name == "bitnami/postgresql"


def test_matched_against_the_draft() -> None:
    draft = [
        DraftBaseImage(
            installation_id="golang",
            product_id="golang-image",
            tag="1.22-alpine3.20",
            role=BaseImageRole.BUILD,
            stage_name="builder",
        ),
        DraftBaseImage(installation_id="alpine", product_id="alpine-image", tag="3.20"),
    ]
    build, final = rows(MULTI, draft)
    assert (build.state, build.existing_installation_id, build.existing_tag) == (
        "differs",
        "golang",
        "1.22-alpine3.20",
    )
    assert (final.state, final.existing_installation_id) == ("inside", "alpine")


def test_no_from_and_too_large() -> None:
    assert read("RUN echo\n", CATALOG).notes == ["No FROM line found."]
    assert read("#" * (256 * 1024 + 1), CATALOG).references == []
