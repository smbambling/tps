"""D-70: contents proposed from a known base image's tag, each ticked by the user."""

import pytest

from tps.domain.image_contents import CatalogProduct, propose, tag_changed_contents
from tps.schemas.images import ContentInside

CATALOG = [
    CatalogProduct("postgresql", "PostgreSQL", ("endoflife:postgresql",)),
    CatalogProduct("python", "Python", ("endoflife:python",)),
    CatalogProduct("debian", "Debian", ("endoflife:debian",), operating_system=True),
    CatalogProduct("alpine", "Alpine Linux", ()),  # matched by name
    CatalogProduct("ubuntu-lts", "Ubuntu LTS", ("endoflife:ubuntu",), operating_system=True),
]
HUB = "docker.io/library"


def said(repo: str, tag: str) -> list[tuple[str, str, bool, str | None]]:
    return [
        (p.name, p.version, p.distro, p.product_id)
        for p in propose(f"{HUB}/{repo}", tag, CATALOG).proposals
    ]


@pytest.mark.parametrize(
    ("repo", "tag", "expected"),
    [
        (
            "postgres",
            "15.20-trixie",
            [("PostgreSQL", "15.20", False, "postgresql"), ("Debian", "13", True, "debian")],
        ),
        (
            "python",
            "3.12.16-slim-bookworm",
            [("Python", "3.12.16", False, "python"), ("Debian", "12", True, "debian")],
        ),
        (
            "golang",
            "1.23-alpine3.20",
            [("Go", "1.23", False, None), ("Alpine Linux", "3.20", True, "alpine")],
        ),
        (
            "node",
            "22.11-bookworm-slim",
            [("Node.js", "22.11", False, None), ("Debian", "12", True, "debian")],
        ),
        ("python", "3.14.0rc1-slim", [("Python", "3.14.0rc1", False, "python")]),
        ("debian", "bookworm-20241202-slim", [("Debian", "12", True, "debian")]),
        ("debian", "12.8", [("Debian", "12.8", True, "debian")]),
        ("ubuntu", "noble", [("Ubuntu", "24.04", True, "ubuntu-lts")]),
        ("ubuntu", "22.04", [("Ubuntu", "22.04", True, "ubuntu-lts")]),
        ("alpine", "3.20.3", [("Alpine Linux", "3.20.3", True, "alpine")]),
        ("python", "bookworm", [("Debian", "12", True, "debian")]),
    ],
)
def test_known_tags(repo, tag, expected):
    assert said(repo, tag) == expected


def test_notes_for_what_the_tag_leaves_out():
    # A floating distro proposes no distro; the editor's pin hint covers it, so no note.
    floating = propose(f"{HUB}/python", "3.12-alpine", CATALOG)
    assert [p.name for p in floating.proposals] == ["Python"] and floating.notes == []
    assert propose(f"{HUB}/python", "3.12.16-slim", CATALOG).notes == []
    latest = propose(f"{HUB}/postgres", "latest", CATALOG)
    assert latest.proposals == [] and any("PostgreSQL version" in n for n in latest.notes)


def test_unknown_repositories_and_empty_tags_propose_nothing():
    for repo in ("docker.io/bitnami/postgresql", "ghcr.io/owner/python", None):
        out = propose(repo, "16.4-bookworm", CATALOG)
        assert not out.known and out.proposals == [] and out.notes == []
    assert propose(f"{HUB}/postgres", "  ", CATALOG).proposals == []


def test_repository_as_typed_and_whole_name_in_the_tag():
    assert propose("https://hub.docker.com/_/postgres", "16.4", CATALOG).known
    assert propose("harbor.local/library/postgres", "16.4", CATALOG).known
    out = propose(f"{HUB}/postgres", "postgres:15.20-trixie", CATALOG)
    assert out.tag == "15.20-trixie" and len(out.proposals) == 2
    assert propose(f"{HUB}/postgres", "python:3.12", CATALOG).proposals == []


def test_states_against_what_is_inside():
    inside = [
        ContentInside(installation_id="pg", product_id="postgresql", recorded_version="15.4"),
        ContentInside(installation_id="deb", product_id="debian", recorded_version="13.2"),
    ]
    out = propose(f"{HUB}/postgres", "15.20-trixie", CATALOG, inside)
    pg, deb = out.proposals
    assert (pg.state, pg.existing_installation_id, pg.existing_version) == ("differs", "pg", "15.4")
    assert (deb.state, deb.existing_installation_id) == ("inside", "deb")
    go = propose(f"{HUB}/golang", "1.23-bookworm", CATALOG).proposals[0]
    assert go.state == "not_in_catalog" and go.lifecycle_source == "endoflife:go"
    assert propose(f"{HUB}/postgres", "16", CATALOG).proposals[0].state == "new"


def test_distro_prefers_an_operating_system():
    catalog = [
        CatalogProduct("a-debian-docs", "Debian", ()),
        CatalogProduct("z-debian", "Debian", (), operating_system=True),
    ]
    assert propose(f"{HUB}/debian", "12", catalog).proposals[0].product_id == "z-debian"


def test_tag_change_flags_contents_read_from_the_old_tag():
    inside = [
        ContentInside(installation_id="pg", product_id="postgresql", recorded_version="15.20"),
        ContentInside(installation_id="deb", product_id="debian", recorded_version="13"),
        ContentInside(installation_id="extra", product_id="python", recorded_version="3.12"),
    ]
    repo = f"{HUB}/postgres"
    marked = ["pg", "deb"]
    assert tag_changed_contents("15.20-trixie", "16.4-trixie", repo, inside, marked, CATALOG) == [
        "pg"
    ]
    assert tag_changed_contents("15.20-trixie", "15.20-trixie", repo, inside, marked, CATALOG) == []
    assert tag_changed_contents(None, "16.4", repo, inside, marked, CATALOG) == []
    assert tag_changed_contents("15.20-trixie", "16.4", repo, inside, [], CATALOG) == []
