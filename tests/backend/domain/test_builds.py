"""D-73: catalog image builds (pure): the base chain, full contents, which build is newer,
and the editor's checks."""

from datetime import date

from tps.domain import builds
from tps.domain.builds import BuildFacts
from tps.schemas.common import ImageSource, PackageType
from tps.schemas.inventory import (
    BuildRef,
    BuildSoftware,
    BuildStage,
    ImageBuild,
    SoftwareProductDraft,
)


def _image(pid: str, source: ImageSource, *items: ImageBuild, repo: str | None = None):
    return SoftwareProductDraft(
        product_id=pid,
        display_name=pid,
        purpose="x",
        package_type=PackageType.IMAGE,
        image_repository=repo,
        image_source=source,
        builds=list(items),
    )


PYTHON = _image(
    "python-image",
    ImageSource.EXTERNAL,
    ImageBuild(
        tag="3.12.16-slim",
        contents=[
            BuildSoftware(product_id="python", version="3.12.16"),
            BuildSoftware(product_id="debian", version="12", distro=True),
        ],
    ),
    ImageBuild(
        tag="3.12.15-slim",
        contents=[BuildSoftware(product_id="python", version="3.12.15")],
    ),
    repo="docker.io/library/python",
)
GOLANG = _image(
    "golang-image",
    ImageSource.EXTERNAL,
    ImageBuild(
        tag="1.23-alpine3.20", contents=[BuildSoftware(product_id="go", version="1.23")]
    ),
    repo="docker.io/library/golang",
)
COMPANY = _image(
    "company-base",
    ImageSource.CUSTOM,
    ImageBuild(
        tag="1.0.0",
        base_build=BuildRef(product_id="python-image", tag="3.12.16-slim"),
        added_software=[BuildSoftware(product_id="uv", version="0.5.1")],
    ),
)
IRRD = _image(
    "arin-irrd4",
    ImageSource.CUSTOM,
    ImageBuild(
        tag="2026.12.1",
        base_build=BuildRef(product_id="company-base", tag="1.0.0"),
        added_software=[BuildSoftware(product_id="irrd", version="4.2.9")],
        build_stages=[
            BuildStage(
                build=BuildRef(product_id="golang-image", tag="1.23-alpine3.20"),
                stage_name="builder",
            )
        ],
        build_date=date(2026, 12, 1),
    ),
    ImageBuild(
        tag="2026.11.3",
        base_build=BuildRef(product_id="python-image", tag="3.12.15-slim"),
        added_software=[BuildSoftware(product_id="irrd", version="4.2.8")],
    ),
)
CAT = builds.catalog([PYTHON, GOLANG, COMPANY, IRRD])
NAMES = {"python-image": "python", "golang-image": "golang", "arin-irrd4": "arin-irrd4"}
SOFTWARE = frozenset({"python", "debian", "go", "uv", "irrd"})


def test_chain_of_two_custom_builds_and_its_contents():
    c = builds.chain(builds.Key("arin-irrd4", "2026.12.1"), CAT)
    assert c.ok
    assert c.keys == (
        builds.Key("arin-irrd4", "2026.12.1"),
        builds.Key("company-base", "1.0.0"),
        builds.Key("python-image", "3.12.16-slim"),
    )
    got = [
        (x.product_id, x.version, x.distro, x.origin, x.build)
        for x in builds.contents(builds.Key("arin-irrd4", "2026.12.1"), CAT)
    ]
    assert got == [
        ("python", "3.12.16", False, "base", builds.Key("python-image", "3.12.16-slim")),
        ("debian", "12", True, "base", builds.Key("python-image", "3.12.16-slim")),
        ("uv", "0.5.1", False, "base", builds.Key("company-base", "1.0.0")),
        ("irrd", "4.2.9", False, "added", builds.Key("arin-irrd4", "2026.12.1")),
    ]
    # Build stages never ship: golang's Go is not inside.
    assert "go" not in {
        x.product_id for x in builds.contents(builds.Key("arin-irrd4", "2026.12.1"), CAT)
    }
    # An external build's own contents count as its own.
    assert {
        x.origin for x in builds.contents(builds.Key("python-image", "3.12.16-slim"), CAT)
    } == {"added"}


def test_a_cycle_and_a_missing_base():
    loop = _image(
        "a",
        ImageSource.CUSTOM,
        ImageBuild(tag="1", base_build=BuildRef(product_id="b", tag="1")),
    )
    back = _image(
        "b",
        ImageSource.CUSTOM,
        ImageBuild(tag="1", base_build=BuildRef(product_id="a", tag="1")),
    )
    cat = builds.catalog([loop, back])
    c = builds.chain(builds.Key("a", "1"), cat)
    assert c.cycle == builds.Key("a", "1") and not c.ok
    problems = builds.problems(loop, cat, SOFTWARE, {})
    assert [p.code for p in problems] == ["build_cycle"]
    assert "a:1 → b:1 → a:1" in problems[0].message

    lost = _image(
        "c",
        ImageSource.CUSTOM,
        ImageBuild(tag="1", base_build=BuildRef(product_id="a", tag="9")),
    )
    cat = builds.catalog([loop, back, lost])
    assert builds.chain(builds.Key("c", "1"), cat).missing == builds.Key("a", "9")
    assert [p.code for p in builds.problems(lost, cat, SOFTWARE, {})] == [
        "build_ref_unknown"
    ]


def _facts(*items: tuple[str, date | None]) -> list[BuildFacts]:
    return [BuildFacts(t, d) for t, d in items]


def test_calendar_versions_and_the_hotfix_line():
    catalog = _facts(
        ("2026.12.1", date(2026, 12, 1)),
        ("2026.11.3", date(2026, 11, 20)),
        ("2026.11.4", date(2026, 12, 10)),  # a hotfix built after 2026.12.1
    )
    sea = builds.update(BuildFacts("2026.11.3", date(2026, 11, 20)), catalog)
    assert sea == builds.BuildUpdate(True, update_to="2026.11.4", newest="2026.12.1")
    # The version wins over the date: IAD on 2026.12.1 stays current.
    iad = builds.update(BuildFacts("2026.12.1", date(2026, 12, 1)), catalog)
    assert iad == builds.BuildUpdate(True)
    assert (
        builds.newer(
            BuildFacts("2026.11.4", date(2026, 12, 10)), BuildFacts("2026.12.1")
        )
        is False
    )


def test_semantic_versions_and_line_rules():
    catalog = _facts(
        ("1.4.2", None), ("1.5.0", None), ("2.0.0", None), ("1.4.3-debug", None)
    )
    out = builds.update(BuildFacts("1.4.1"), catalog)
    # 1.4.3-debug carries a suffix the installed tag does not name, so it still matches the
    # line (D-72); the newest overall is 2.0.0.
    assert out == builds.BuildUpdate(True, update_to="1.4.3-debug", newest="2.0.0")
    slim = builds.update(
        BuildFacts("1.4.1-slim"), _facts(("1.4.2", None), ("1.4.3-slim", None))
    )
    assert slim == builds.BuildUpdate(True, update_to="1.4.3-slim")


def test_a_rebuild_of_one_version_by_date():
    catalog = _facts(
        ("2026.12.1", date(2026, 12, 1)), ("2026.12.1-r2", date(2026, 12, 9))
    )
    out = builds.update(BuildFacts("2026.12.1", date(2026, 12, 1)), catalog)
    assert out == builds.BuildUpdate(True, update_to="2026.12.1-r2")
    undated = builds.update(BuildFacts("2026.12.1"), catalog)
    assert undated == builds.BuildUpdate(True)  # a date is needed to tell a rebuild


def test_tags_with_no_version_by_date():
    catalog = _facts(
        ("latest", date(2026, 12, 1)),
        ("3f2a9c1", date(2026, 12, 12)),
        (
            "2026.12.1",
            date(2026, 12, 20),
        ),  # names a version: not ordered against hashes
    )
    out = builds.update(BuildFacts("latest", date(2026, 12, 1)), catalog)
    assert out == builds.BuildUpdate(True, update_to="3f2a9c1")
    assert builds.update(BuildFacts("latest"), catalog) == builds.BuildUpdate(False)
    assert (
        builds.newer(BuildFacts("latest", date(2026, 1, 1)), BuildFacts("2026.12.1"))
        is None
    )


def test_problems():
    bad = _image(
        "arin-irrd4",
        ImageSource.CUSTOM,
        ImageBuild(
            tag="1",
            base_build=BuildRef(product_id="python", tag="3"),
            added_software=[BuildSoftware(product_id="nope", distro=True)],
        ),
        ImageBuild(tag="1"),
    )
    cat = builds.with_draft(CAT, bad)
    codes = [p.code for p in builds.problems(bad, cat, SOFTWARE, NAMES)]
    assert codes == [
        "build_tag_twice",
        "build_content_not_software",
        "build_added_distro",
        "build_ref_not_image",
    ]
    twice = _image(
        "python-image",
        ImageSource.EXTERNAL,
        ImageBuild(
            tag="3",
            contents=[
                BuildSoftware(product_id="debian", distro=True),
                BuildSoftware(product_id="python", distro=True),
            ],
        ),
    )
    assert [p.code for p in builds.problems(twice, CAT, SOFTWARE, NAMES)] == [
        "build_distro_twice"
    ]


def test_removed_while_referenced_and_base_in_use():
    # Removing python 3.12.16-slim, the base of company-base 1.0.0.
    after = PYTHON.model_copy(update={"builds": PYTHON.builds[1:]})
    gone = builds.removed_in_use(PYTHON, after, CAT, NAMES)
    assert [(p.code, p.affected) for p in gone] == [("build_in_use", ("company-base",))]
    assert "company-base:1.0.0 (base build)" in gone[0].message
    # Removing golang: its build is a build stage of arin-irrd4.
    gone = builds.removed_in_use(GOLANG, None, CAT, NAMES)
    assert "arin-irrd4:2026.12.1 (build stage)" in gone[0].message
    # Removing arin-irrd4 entirely: nothing else names it.
    assert builds.removed_in_use(IRRD, None, CAT, NAMES) == []

    changed = PYTHON.model_copy(
        update={
            "builds": [
                PYTHON.builds[0].model_copy(update={"digest": "sha256:1"}),
                PYTHON.builds[1],
            ]
        }
    )
    warn = builds.base_in_use(PYTHON, changed, CAT, NAMES)
    assert [(p.code, p.affected) for p in warn] == [
        ("base_build_in_use", ("company-base",))
    ]


def test_wrong_source_fields_are_dropped():
    flipped = IRRD.model_copy(update={"image_source": ImageSource.EXTERNAL})
    fixed, dropped = builds.wrong_source_fields(flipped)
    assert len(dropped) == 2
    assert all(b.base_build is None and not b.added_software for b in fixed.builds)
    software = SoftwareProductDraft(product_id="x", display_name="x", purpose="x")
    assert builds.wrong_source_fields(software) == (software, [])


def test_views():
    out = {v.reference: v for v in builds.views([PYTHON, GOLANG, COMPANY, IRRD])}
    v = out["arin-irrd4:2026.12.1"]
    assert v.chain_problem is None and v.source == ImageSource.CUSTOM
    assert [(c.product_id, c.origin, c.from_build) for c in v.contents][-2:] == [
        ("uv", "base", "company-base:1.0.0"),
        ("irrd", "added", "arin-irrd4:2026.12.1"),
    ]
    assert out["python:3.12.16-slim"].image_name == "python"
