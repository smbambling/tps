"""D-73 (M55): upgrade rules for the builds services run."""

from datetime import date

from report_fixtures import NOW, lifecycle, release, snap
from test_service_builds import (
    EV,
    HOST,
    PRODUCTS_D73,
    irrd_build,
    irrd_service,
    python_build,
)

from tps.domain import focus, image_tags, report
from tps.domain.evaluate import EvidenceIndex
from tps.schemas.evidence import ImageTag, ImageTagsEvidence


def python_tags(*names: str) -> ImageTagsEvidence:
    return ImageTagsEvidence(
        product_id="python-image",
        provider_name="Docker Hub",
        tags=[ImageTag(name=n, pushed_on=date(2026, 5, 20)) for n in names],
        filters=sorted({image_tags.query_filter(n) for n in names}),
        source_url="https://hub.docker.com/_/python/tags",
        retrieved_at=NOW,
    )


def with_builds(
    irrd_builds: list[dict], python_builds: list[dict] | None = None
) -> list:
    out = []
    for p in PRODUCTS_D73:
        if p.product_id == "arin-irrd4-image":
            p = p.model_copy(
                update={"builds": [type(p.builds[0])(**b) for b in irrd_builds]}
            )
        if p.product_id == "python-image" and python_builds is not None:
            p = p.model_copy(
                update={"builds": [type(p.builds[0])(**b) for b in python_builds]}
            )
        out.append(p)
    return out


def run(products=PRODUCTS_D73, evidence=EV, sea_tag: str | None = "2026.11.3"):
    s = snap(
        [HOST], [irrd_service(sea_tag=sea_tag)], evidence=evidence, products=products
    )
    return s, s.services[0].instances


def test_sea_runs_an_older_build_iad_is_current():
    _, (iad, sea) = run()
    (b,) = sea.base_images
    assert (b.currency_band, b.update_to, b.newer_line_tag, b.tags_url) == (
        "amber",
        "2026.12.1",
        None,
        None,  # no registry link for a custom image
    )
    assert b.tag_provider == "Your team's builds (catalog)"
    assert iad.base_images[0].currency_band == "green"
    assert iad.base_images[0].update_to is None


def test_a_hotfix_in_the_line_is_the_update_the_newest_beside_it():
    products = with_builds(
        [
            irrd_build("2026.12.1", "3.12.16-slim", "4.2.9", date(2026, 5, 20)),
            irrd_build("2026.11.3", "3.12.15-slim", "4.2.8", date(2026, 4, 2)),
            irrd_build("2026.11.4", "3.12.15-slim", "4.2.8", date(2026, 5, 25)),
        ]
    )
    _, (iad, sea) = run(products)
    (b,) = sea.base_images
    assert (b.update_to, b.newer_line_tag) == ("2026.11.4", "2026.12.1")
    assert iad.base_images[0].currency_band == "green"


def test_a_build_with_no_version_orders_by_build_date():
    products = with_builds(
        [
            irrd_build("main-a1b2c3", "3.12.16-slim", "4.2.9", date(2026, 5, 20)),
            irrd_build("main-d4e5f6", "3.12.16-slim", "4.2.9", date(2026, 5, 28)),
        ]
    )
    s = irrd_service(sea_tag=None)
    s = s.model_validate(
        {
            **s.model_dump(),
            "component_profiles": [
                {
                    **p.model_dump(),
                    "containers": [
                        {
                            "name": "irrd",
                            "image": {
                                "product_id": "arin-irrd4-image",
                                "tag": "main-a1b2c3",
                            },
                        }
                    ],
                }
                for p in s.component_profiles
            ],
        }
    )
    out = snap([HOST], [s], evidence=EV, products=products)
    b = out.services[0].instances[0].base_images[0]
    assert (b.currency_band, b.update_to) == ("amber", "main-d4e5f6")


def test_irrds_own_release_counts_once():
    # SEA: IRRd 4.2.9 comes with the newer build; IAD (current build): IRRd's newer upstream
    # release 4.5.6 is the team's own update, counted on its own.
    ev = EvidenceIndex(
        lifecycle=EV.lifecycle,
        releases={"irrd": [release("irrd", v) for v in ("4.5.6", "4.2.9", "4.2.8")]},
    )
    s, (iad, sea) = run(evidence=ev)
    irrd_sea = next(e for e in sea.installations if e.product_id == "irrd")
    irrd_iad = next(e for e in iad.installations if e.product_id == "irrd")
    assert irrd_sea.image_update == "upgrade_image"
    assert irrd_iad.image_update is None
    assert irrd_iad.update_to == "4.5.6"
    got = sorted(
        (u.product_display_name, u.recorded_version, u.update_to)
        for u in s.services[0].updates
    )
    assert got == [("IRRd", "4.2.9", "4.5.6"), ("arin-irrd4", "2026.11.3", "2026.12.1")]


def test_base_contents_upgrade_through_the_base_counted_once():
    ev = EvidenceIndex(
        lifecycle=EV.lifecycle,
        releases={
            "irrd": EV.releases["irrd"],
            "python": [release("python", v) for v in ("3.12.17", "3.12.16", "3.12.15")],
        },
        image_tags={
            "python-image": python_tags("3.12.15-slim", "3.12.16-slim", "3.12.17-slim")
        },
    )
    s, (iad, _) = run(evidence=ev, sea_tag=None)
    (b,) = iad.base_images
    assert b.base is not None
    assert (b.base.reference, b.base.update_to, b.base.rebuild, b.base.counted) == (
        "python:3.12.16-slim",
        "3.12.17-slim",
        "rebuild arin-irrd4 on python 3.12.17-slim",
        True,
    )
    py = next(e for e in iad.installations if e.product_id == "python")
    assert (py.image_update, py.through_base) == ("upgrade_image", True)
    (u,) = s.services[0].updates  # Python 3.12.17 is not counted again
    assert (u.product_display_name, u.recorded_version, u.update_to, u.rebuild_of) == (
        "python",
        "3.12.16-slim",
        "3.12.17-slim",
        "arin-irrd4",
    )
    # The Software page: the base image's row shows its newer tag.
    rows = {r.product_id: r for r in report.software_rows(s, team_id=None)}
    uses = rows["python-image"].installations  # one per instance
    assert {(u.installation.update_to, u.installation.kind) for u in uses} == {
        ("3.12.17-slim", "base_image")
    }


def test_no_double_count_when_the_newer_build_runs_the_newer_base():
    # SEA on 2026.11.3 (python 3.12.15-slim); the newest python tag 3.12.16-slim is already
    # under 2026.12.1, so the rebuild comes with that build.
    ev = EvidenceIndex(
        lifecycle=EV.lifecycle,
        releases={
            "irrd": EV.releases["irrd"],
            "python": [release("python", v) for v in ("3.12.16", "3.12.15")],
        },
        image_tags={"python-image": python_tags("3.12.15-slim", "3.12.16-slim")},
    )
    s, (_, sea) = run(evidence=ev)
    (b,) = sea.base_images
    assert b.base is not None
    assert (b.base.update_to, b.base.comes_with, b.base.counted) == (
        "3.12.16-slim",
        "2026.12.1",
        False,
    )
    got = [(u.product_display_name, u.update_to) for u in s.services[0].updates]
    assert got == [("arin-irrd4", "2026.12.1")]


def test_the_image_is_never_unknown_because_added_software_has_no_date():
    ev = EvidenceIndex(
        lifecycle={
            "debian": [lifecycle("debian", "12", date(2028, 6, 10))],
            "python": [lifecycle("python", "3.12", date(2028, 10, 31))],
        },
    )
    _, (iad, _) = run(evidence=ev, sea_tag=None)
    (b,) = iad.base_images
    irrd = next(e for e in iad.installations if e.product_id == "irrd")
    assert irrd.support_ends_band == "gray"
    assert (b.support_ends_band, b.lifecycle_status) == ("green", "supported")


def test_finding_targets_through_the_newer_build_and_own_release():
    products = with_builds(
        [
            irrd_build("2026.12.1", "3.12.16-slim", "4.5.6", date(2026, 5, 20)),
            irrd_build("2026.11.3", "3.12.15-slim", "4.2.8", date(2026, 4, 2)),
        ]
    )
    ev = EvidenceIndex(
        lifecycle={
            "irrd": [
                lifecycle("irrd", "4.2", date(2026, 3, 1)),  # ended on TODAY
                lifecycle("irrd", "4.5", date(2028, 3, 1)),
            ]
        },
        releases={"irrd": [release("irrd", v) for v in ("4.5.6", "4.2.9", "4.2.8")]},
    )
    s, _ = run(products, ev)
    (item,) = report.service_attention(s.services)
    (f,) = [f for f in item.findings if f.product_id == "irrd"]
    assert (f.recorded_version, f.image_reference) == ("4.2.8", "arin-irrd4:2026.11.3")
    assert focus.upgrade_target(f) == "arin-irrd4 2026.12.1 brings 4.5.6"

    # The current build: IRRd 4.2.9 has no newer build carrying a fix, so its own release.
    products = with_builds(
        [irrd_build("2026.12.1", "3.12.16-slim", "4.2.9", date(2026, 5, 20))]
    )
    s, _ = run(products, ev, sea_tag=None)
    (item,) = report.service_attention(s.services)
    (f,) = [f for f in item.findings if f.product_id == "irrd"]
    assert focus.upgrade_target(f) == "upgrade to 4.5.6"


def test_a_base_rebuild_target():
    ev = EvidenceIndex(
        lifecycle={
            "debian": [
                lifecycle("debian", "12", date(2026, 3, 1)),  # ended on TODAY
                lifecycle("debian", "13", date(2030, 6, 1)),
            ],
        },
        image_tags={
            "python-image": python_tags("3.12.16-slim", "3.12.16-slim-bookworm")
        },
    )
    products = with_builds(
        [irrd_build("2026.12.1", "3.12.16-slim", "4.2.9", date(2026, 5, 20))],
        [python_build("3.12.16-slim", "3.12.16")],
    )
    s, _ = run(products, ev, sea_tag=None)
    (item,) = report.service_attention(s.services)
    (f,) = [f for f in item.findings if f.product_id == "debian" and f.image_reference]
    assert f.image_reference == "arin-irrd4:2026.12.1"
    # The base's tag names no Debian (no distro in `-slim`): no fix is claimed.
    assert focus.upgrade_target(f) == "no newer python tag in its line"


def test_a_base_rebuild_that_brings_a_fix():
    # Python 3.12 ended on TODAY; the base's newest line 3.13.1-slim names Python 3.13.1.
    ev = EvidenceIndex(
        lifecycle={
            "python": [
                lifecycle("python", "3.12", date(2026, 3, 1)),
                lifecycle("python", "3.13", date(2029, 10, 31)),
            ],
        },
        image_tags={
            "python-image": python_tags("3.12.16-slim", "3.12.17-slim", "3.13.1-slim")
        },
    )
    s, _ = run(evidence=ev, sea_tag=None)
    (item,) = report.service_attention(s.services)
    (f,) = [f for f in item.findings if f.product_id == "python"]
    assert focus.upgrade_target(f) == (
        "no base in its line fixes it; rebuild arin-irrd4 on python 3.13.1-slim, "
        "which brings 3.13.1"
    )
    assert focus.finding_sentence(f).startswith(
        "Python 3.12.16 in arin-irrd4:2026.12.1:"
    )
