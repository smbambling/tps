"""D-65: image platforms, base images as reference rows owning their contents."""

from datetime import date

from report_fixtures import PRODUCTS, TODAY, inst, lifecycle, platform, product, snap

from tps.domain import changes, focus, gaps, images, report, upgrades
from tps.domain.evaluate import EvidenceIndex
from tps.schemas.changesets import ChangeRequest
from tps.schemas.inventory import PlatformDraft

IMAGE_PRODUCTS = [
    *PRODUCTS,
    product("golang-image", "golang", "image", image_repository="docker.io/library/golang"),
    product("alpine-image", "alpine", "image", image_repository="docker.io/library/alpine"),
    product("alpine", "Alpine Linux"),
    product("go", "Go"),
    product("age", "age"),
]


def ref(iid: str, pid: str, tag: str, role: str = "final", stage: str | None = None) -> dict:
    return inst(iid, pid, None, base_image={"tag": tag, "role": role, "stage_name": stage})


def content(iid: str, pid: str, version: str, owner: str, **kw) -> dict:
    return inst(iid, pid, version, owner_image_installation_id=owner, **kw)


def age_image(*, build_distro: bool = True, final_distro: bool = True) -> list[dict]:
    return [
        ref("golang-image", "golang-image", "1.23-alpine3.20", "build", "builder"),
        content("go", "go", "1.23.4", "golang-image"),
        *(
            [content("alpine", "alpine", "3.20.3", "golang-image", is_os_layer=True)]
            if build_distro
            else []
        ),
        ref("alpine-image", "alpine-image", "3.20"),
        *(
            [content("alpine-2", "alpine", "3.20.3", "alpine-image", is_os_layer=True)]
            if final_distro
            else []
        ),
        inst("age", "age", "1.2.1"),
    ]


EV = EvidenceIndex(
    lifecycle={
        "alpine": [lifecycle("alpine", "3.20", date(2026, 4, 1))],  # past end on TODAY
        "go": [lifecycle("go", "1.23", date(2026, 8, 1))],  # ends soon
    }
)


def image_snap(items):
    p = platform("ops-age-image", items, category="image")
    return snap([p], evidence=EV, products=IMAGE_PRODUCTS)


def test_reference_rows_are_not_installations_and_roll_up_their_contents():
    p = image_snap(age_image()).platforms[0]
    assert [i.installation_id for i in p.installations] == ["alpine-2", "go", "alpine", "age"]
    assert {i.installation_id: i.image_role for i in p.installations} == {
        "alpine-2": "final",
        "go": "build",
        "alpine": "build",
        "age": None,
    }
    final, build = p.base_images  # final stage first
    assert (final.reference, final.role, final.distro_known) == ("alpine:3.20", "final", True)
    assert final.full_reference == "docker.io/library/alpine:3.20"
    assert (build.reference, build.stage_name) == ("golang:1.23-alpine3.20", "builder")
    # Earliest of its contents': Alpine (past end) over Go (ends soon).
    assert (build.support_ends_band, build.support_end_date) == ("red", date(2026, 4, 1))
    # Among contents past end, the earliest date, not the distro's (OS layers sort first).
    ev = EvidenceIndex(
        lifecycle={**EV.lifecycle, "go": [lifecycle("go", "1.23", date(2025, 8, 12))]}
    )
    s = snap(
        [platform("x-image", age_image(), category="image")], evidence=ev, products=IMAGE_PRODUCTS
    )
    assert s.platforms[0].base_images[1].support_end_date == date(2025, 8, 12)
    assert build.content_ids == ["go", "alpine"]


def test_stages_sharing_a_distro_count_once_and_build_findings_carry_the_role():
    p = image_snap(age_image()).platforms[0]
    findings = report.platform_attention([p])[0].findings
    assert [(f.product_id, f.code, f.image_role) for f in findings] == [
        ("alpine", "support_ended", "final"),  # in both stages: once, as the final stage's
        ("go", "support_ends_soon", "build"),
    ]
    assert "(build stage)" in focus.finding_sentence(findings[1])
    assert "(build stage)" not in focus.finding_sentence(findings[0])


def test_a_build_stage_finding_alone_counts_like_the_final_stage():
    p = image_snap(age_image(final_distro=False)).platforms[0]
    codes = [(f.product_id, f.image_role) for f in report.platform_attention([p])[0].findings]
    assert ("alpine", "build") in codes
    assert p.support_ends_band == "red"


def test_unknown_distro_is_missing_data_never_a_finding():
    s = image_snap(age_image(final_distro=False))
    missing = gaps.base_image_distro_missing(s.platforms)
    assert [(m.record_id, m.reference, m.role) for m in missing] == [
        ("ops-age-image", "alpine:3.20", "final")
    ]
    assert gaps.gap_counts(s, team_id=None).base_image_distro == 1
    assert s.platforms[0].base_images[0].support_ends_band == "gray"  # no contents
    assert gaps.missing_data_view(s).base_image_distro.total == 1


def _preview(items, category="image"):
    draft = {
        "platform_id": "ops-age-image",
        "display_name": "ops-age",
        "category": category,
        "platform_model": "layered",
        "installations": items,
    }
    req = ChangeRequest(
        target_type="platform",
        target_id="ops-age-image",
        operation="upsert",
        base_revision=0,
        payload=draft,
    )
    ctx = changes.ChangeContext(
        product_ids=frozenset(p.product_id for p in IMAGE_PRODUCTS),
        image_products=frozenset({"golang-image", "alpine-image"}),
    )
    return {(i.code, i.severity) for i in changes.evaluate(req, None, ctx).preview.impacts}


def test_preview_needs_exactly_one_final_stage():
    assert ("image_final_stage", "blocking") not in _preview(age_image())
    two = [ref("a", "alpine-image", "3.20"), ref("b", "golang-image", "1.23")]
    assert ("image_final_stage", "blocking") in _preview(two)
    assert ("image_final_stage", "blocking") in _preview([inst("age", "age", "1.2.1")])


def test_preview_blocks_misplaced_images_and_orphans_and_notes_unknown_distro():
    assert ("base_image_not_image", "blocking") in _preview(age_image(), category="vm")
    assert ("image_as_software", "blocking") in _preview(
        [*age_image(), inst("x", "alpine-image", "3.20")]
    )
    assert ("unknown_base_image", "blocking") in _preview(
        [*age_image(), content("y", "go", "1.0", "nope")]
    )
    assert ("base_image_product", "blocking") in _preview([ref("a", "age", "1.2.1")])
    assert ("base_image_distro_unknown", "info") in _preview(age_image(final_distro=False))


def test_images_helpers():
    draft = PlatformDraft.model_validate(
        {
            "platform_id": "x-image",
            "display_name": "x",
            "category": "image",
            "platform_model": "layered",
            "installations": age_image(final_distro=False),
        }
    )
    assert images.distro_unknown(draft.installations) == ["alpine-image"]
    assert [i.installation_id for i in images.tools(draft.installations)] == ["age"]
    assert (
        images.full_reference("docker.io/library/python", "p", "3.12", "harbor.local", "sha256:a")
        == "harbor.local/python:3.12@sha256:a"
    )
    assert TODAY  # fixtures share one assessment date


# --- D-66 note: base images on the Software page, never counted ---


def test_software_lists_base_images_without_counting_them():
    s = image_snap(age_image())
    view = report.software_view(s, team_id=None, page=1, page_size=50)
    rows = {r.product_id: r for r in view.rows}
    golang = rows["golang-image"]
    assert golang.package_type == "image" and golang.installation_count == 1
    use = golang.installations[0]
    assert (use.owner_id, use.installation.recorded_version) == ("ops-age-image", "1.23-alpine3.20")
    assert (use.installation.kind, use.installation.image_role) == ("base_image", "build")
    # The rollup from its contents: Alpine past end.
    assert golang.most_at_risk.support_ends_band == "red"
    # Cards and the rollup hold software only: Alpine (twice), Go and age.
    assert {c.total for c in view.summary} == {3}
    assert (
        sum(
            getattr(view.installation_rollup, f)
            for f in ("red_count", "amber_count", "green_count", "gray_count")
        )
        == 4
    )
    # The status filter and Upgrades due list what the cards count, never a base image.
    red = report.software_view(s, team_id=None, page=1, page_size=50, status="red")
    assert "golang-image" not in {r.product_id for r in red.rows}
    # D-72: a base image row is due only for a newer tag (none here: no tags fetched).
    due = report.software_view(s, team_id=None, page=1, page_size=50, due=upgrades.is_due)
    assert not any(report.is_base_image_row(r) for r in due.rows)


def test_base_image_product_page_platform_filter_and_catalog_usage():
    from tps.domain import catalog

    s = image_snap(age_image())
    detail = report.product_detail(s, "alpine-image")
    assert detail is not None and detail.findings == []
    assert [u.owner_id for u in detail.product.installations] == ["ops-age-image"]
    plats = report.platforms_view(
        s,
        team_id=None,
        page=1,
        page_size=50,
        software=report.software_filter(s, "golang-image", None),
    )
    assert [p.platform_id for p in plats.rows] == ["ops-age-image"]
    usage = {e.product_id: e.usage_count for e in catalog.summary(IMAGE_PRODUCTS, s, None)}
    assert (usage["golang-image"], usage["alpine-image"], usage["alpine"]) == (1, 1, 2)
