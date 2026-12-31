"""D-76 (M61): chart versions in the catalog; services pick a version (folds in D-75)."""

from datetime import date

import pytest
from report_fixtures import (
    NOW,
    inst,
    lifecycle,
    platform,
    product,
    release,
    service,
    snap,
)

from tps.domain import (
    builds,
    changes,
    chart_builds,
    chart_versions,
    helm,
    image_tags,
    images,
    report,
)
from tps.domain.evaluate import EvidenceIndex
from tps.schemas.changesets import ChangeRequest
from tps.schemas.common import VersionProvenance as V
from tps.schemas.evidence import ChartImagesEvidence, ImageTag, ImageTagsEvidence
from tps.schemas.helm import AdoptSelection, ChartImage, DiscoveredChart
from tps.schemas.inventory import (
    ChartInstallation,
    ChartVersion,
    ServiceDraft,
    SoftwareProductDraft,
)


def prom_build(tag: str, version: str) -> dict:
    return {
        "tag": tag,
        "contents": [
            {"product_id": "prometheus", "version": version},
            {"product_id": "busybox", "version": "1.36", "distro": True},
        ],
    }


def nginx_build(tag: str) -> dict:
    return {"tag": tag, "contents": [{"product_id": "nginx", "version": tag}]}


def irrd_build(tag: str, irrd: str, built: date) -> dict:
    return {
        "tag": tag,
        "base_build": {"product_id": "python-image", "tag": "3.12.16-slim"},
        "added_software": [{"product_id": "irrd", "version": irrd}],
        "build_date": built,
    }


def version(v: str, *images: tuple[str, str, str], **kw) -> dict:
    return {
        "version": v,
        "images": [{"name": n, "build": {"product_id": p, "tag": t}} for n, p, t in images],
        **kw,
    }


KPS_PRODUCT = product(
    "kps",
    "kube-prometheus-stack",
    "helm-chart",
    release_source="artifacthub:prometheus-community/kube-prometheus-stack",
    chart_versions=[version("96.9.5", ("prometheus", "prometheus-image", "v3.17.0"))],
)
RRDP_PRODUCT = product(
    "rrdp",
    "RRDP",
    "helm-chart",
    chart_name="rrdp",
    image_source="custom",
    chart_versions=[
        version(
            "1.0.3",
            ("nginx", "nginx-image", "1.29.0"),
            ("irrd", "arin-irrd4-image", "2026.11.3"),
        ),
        version(
            "1.0.4",
            ("nginx", "nginx-image", "1.30.9"),
            ("irrd", "arin-irrd4-image", "2026.11.3"),
        ),
    ],
)
PRODUCTS = [
    product("prometheus", "Prometheus", release_source="github:prometheus/prometheus"),
    product("busybox", "BusyBox", operating_system=True),
    product("python", "Python"),
    product("irrd", "IRRd"),
    product("nginx", "nginx"),
    KPS_PRODUCT,
    RRDP_PRODUCT,
    product(
        "prometheus-image",
        "prometheus",
        "image",
        image_repository="quay.io/prometheus/prometheus",
        builds=[prom_build("v3.17.0", "3.17.0"), prom_build("v3.18.0", "3.18.0")],
    ),
    product(
        "nginx-image",
        "Nginx Official",
        "image",
        image_repository="docker.io/library/nginx",
        builds=[nginx_build("1.29.0"), nginx_build("1.30.9")],
    ),
    product(
        "python-image",
        "python",
        "image",
        image_repository="docker.io/library/python",
        builds=[
            {
                "tag": "3.12.16-slim",
                "contents": [{"product_id": "python", "version": "3.12.16"}],
            }
        ],
    ),
    product(
        "arin-irrd4-image",
        "arin-irrd4",
        "image",
        image_repository="harbor.example.com/arin/arin-irrd4",
        image_source="custom",
        builds=[
            irrd_build("2026.12.1", "4.2.9", date(2026, 5, 20)),
            irrd_build("2026.11.3", "4.2.8", date(2026, 4, 2)),
        ],
    ),
]
CHART_EV = ChartImagesEvidence(
    product_id="kps",
    chart_version="96.10.0",
    images=[
        "quay.io/prometheus/prometheus:v3.18.0",
        "docker.io/grafana/grafana:13.4.1",
    ],
    provider_name="Artifact Hub",
    source_url="https://artifacthub.io/packages/helm/prometheus-community/kube-prometheus-stack",
    retrieved_at=NOW,
)
KPS = {
    "chart_installation_id": "mon",
    "product_id": "kps",
    "chart_version": "96.9.5",
    "release_name": "mon",
    "namespace": "mon",
}
RRDP = {
    "chart_installation_id": "rrdp-rel",
    "product_id": "rrdp",
    "chart_version": "1.0.3",
    "release_name": "rrdp",
    "namespace": "rrdp",
}
PROM_ID = "chart:mon:prometheus:prometheus-image:v3.17.0"


def _snap(
    charts,
    products=PRODUCTS,
    lifecycles=None,
    instances=1,
    sid="mon",
    kps_releases=(),
    tags=None,
):
    s = snap(
        [platform("ocp")],
        [
            service(
                sid,
                {"p": []},
                [(f"{sid}-{n}", "ocp", "p", charts if n == 0 else []) for n in range(instances)],
            )
        ],
        evidence=EvidenceIndex(
            charts={"kps": CHART_EV},
            lifecycle=lifecycles or {},
            releases={
                "prometheus": [
                    release("prometheus", "3.17.0"),
                    release("prometheus", "3.17.1"),
                ],
                "kps": [release("kps", v) for v in kps_releases],
            },
            image_tags=tags or {},
        ),
        products=products,
    )
    return s.services[0].instances[0]


# --- Expansion and evaluation ---


def test_a_charts_images_come_from_its_catalog_version():
    i = _snap([KPS])
    (b,) = i.base_images
    assert (b.installation_id, b.build, b.owner_chart_installation_id) == (
        PROM_ID,
        True,
        "mon",
    )
    assert (b.chart_image, b.chart_override, b.provenance) == (
        "prometheus",
        False,
        "chart-default",
    )
    # The catalog lacks 96.10.0: Artifact Hub's declaration is the reference (D-34).
    assert b.update_basis == "chart" and b.currency_band == "amber"
    assert (b.tag, b.update_to, b.chart_version) == ("v3.17.0", "v3.18.0", "96.10.0")
    assert b.currency_note == "kube-prometheus-stack chart 96.10.0 brings prometheus:v3.18.0."
    inside = {e.product_id: e for e in i.installations if e.image_installation_id == PROM_ID}
    assert set(inside) == {"prometheus", "busybox"}
    assert inside["prometheus"].image_update == "upgrade_image"
    assert [(u.product_display_name, u.update_basis) for u in i.updates] == [
        ("prometheus", "chart")
    ]
    # D-80: an external chart's image by its target tag's line: v3.18.0 leaves 3.17.
    assert (b.same_line_update, b.newer_line_update) == (False, True)
    assert (i.updates[0].same_line, i.updates[0].newer_line) == (False, True)
    assert not any(
        e.same_line_update or e.newer_line_update for e in inside.values()
    )  # its contents come with it
    assert (i.installations[0].installation_id, i.installations[0].kind) == ("mon", "chart")


def test_brings_reads_the_catalog_version_first():
    kps = KPS_PRODUCT.model_copy(
        update={
            "chart_versions": [
                *KPS_PRODUCT.chart_versions,
                ChartVersion.model_validate(
                    version("96.10.0", ("prometheus", "prometheus-image", "v3.18.0"))
                ),
            ]
        }
    )
    products = [p if p.product_id != "kps" else kps for p in PRODUCTS]
    i = _snap([KPS], products=products, kps_releases=("96.9.5", "96.10.0"))
    (b,) = i.base_images
    assert b.update_to == "v3.18.0" and b.tags_url == CHART_EV.source_url
    assert b.currency_note == "kube-prometheus-stack 96.10.0 brings prometheus:v3.18.0."
    chart = next(e for e in i.installations if e.kind == "chart")
    assert chart.newer_line_release == "96.10.0"
    assert chart.currency_note == "kube-prometheus-stack 96.10.0 brings prometheus v3.18.0."


def test_a_finding_inside_a_charts_image_upgrades_through_the_chart():
    i = _snap([KPS], lifecycles={"busybox": [lifecycle("busybox", "1.36", date(2026, 1, 1))]})
    (bb,) = [e for e in i.installations if e.product_id == "busybox"]
    assert bb.support_ends_band == "red"
    assert bb.image_reference == "prometheus:v3.17.0"
    assert bb.image_target == "chart 96.10.0 brings prometheus v3.18.0"


@pytest.mark.parametrize(
    ("provenance", "text"),
    [("helm-values", "your values pin v3.17.0"), ("manual", "v3.17.0 entered by hand")],
)
def test_a_values_override_runs_its_own_build_and_still_compares_with_the_chart(provenance, text):
    kps = KPS_PRODUCT.model_copy(
        update={
            "chart_versions": [
                ChartVersion.model_validate(
                    version("96.9.5", ("prometheus", "prometheus-image", "v3.18.0"))
                )
            ]
        }
    )
    products = [p if p.product_id != "kps" else kps for p in PRODUCTS]
    own = {
        **KPS,
        "image_builds": {"prometheus": {"tag": "v3.17.0", "provenance": provenance}},
    }
    (b,) = _snap([own], products=products).base_images
    assert (b.installation_id, b.chart_override, b.provenance) == (
        PROM_ID,
        True,
        provenance,
    )
    assert b.chart_pin == ("values" if provenance == "helm-values" else "manual")
    assert b.currency_note == (
        f"kube-prometheus-stack chart 96.10.0 defaults to prometheus:v3.18.0; {text}."
    )


def test_rrdp_custom_1_0_3_to_1_0_4_brings_nginx_1_30_9():
    i = _snap([RRDP])
    chart = next(e for e in i.installations if e.kind == "chart")
    assert (chart.recorded_version, chart.currency_band, chart.update_to) == (
        "1.0.3",
        "amber",
        "1.0.4",
    )
    assert chart.update_to_url is None
    assert chart.currency_note == "RRDP 1.0.4 brings nginx 1.30.9."
    by_name = {b.chart_image: b for b in i.base_images}
    nginx = by_name["nginx"]
    # D-78: a custom chart's image compares with its registry tags, not the chart's newest
    # version: with no tags fetched they aren't checked.
    assert (nginx.tag, nginx.currency_band, nginx.update_to) == ("1.29.0", "gray", None)
    assert nginx.update_basis == "upstream"
    assert nginx.tags_not_checked == "Docker Hub: no tags fetched yet; run Refresh evidence"
    # A custom image keeps the team's builds.
    irrd = by_name["irrd"]
    assert irrd.image_source == "custom" and irrd.update_basis == "upstream"
    assert (irrd.tag, irrd.update_to) == ("2026.11.3", "2026.12.1")
    newest = _snap([{**RRDP, "chart_version": "1.0.4"}])
    chart = next(e for e in newest.installations if e.kind == "chart")
    assert chart.currency_band == "green"
    assert chart.currency_note == "RRDP 1.0.4 is the newest version in the catalog."


def test_custom_chart_versions_order_by_version_then_release_date():
    a = ChartVersion(version="build-a", release_date=date(2026, 1, 1))
    b = ChartVersion(version="build-b", release_date=date(2026, 3, 1))
    c = ChartVersion(version="2.0.0")
    assert chart_versions.newest([a, b]) == b
    assert chart_versions.newer(c, ChartVersion(version="1.9.9")) is True


def test_two_services_on_one_kps_version_count_each_image_once_per_set():
    mon = _snap([KPS], instances=2)
    other = _snap([{**KPS, "chart_installation_id": "mon2"}], sid="mon2", instances=2)
    for i, cid in ((mon, "mon"), (other, "mon2")):
        assert [b.installation_id for b in i.base_images] == [
            f"chart:{cid}:prometheus:prometheus-image:v3.17.0"
        ]
    s = snap(
        [platform("ocp")],
        [service("mon", {"p": []}, [("a", "ocp", "p", [KPS]), ("b", "ocp", "p")])],
        evidence=EvidenceIndex(charts={"kps": CHART_EV}),
        products=PRODUCTS,
    )
    assert s.services[0].update_count == 1  # one image in one set, two instances


# --- D-78: a custom chart's images compare as a container's build does ---


def nginx_tags(*names: str) -> ImageTagsEvidence:
    return ImageTagsEvidence(
        product_id="nginx-image",
        provider_name="Docker Hub",
        tags=[ImageTag(name=n) for n in names],
        filters=sorted({image_tags.query_filter(n) for n in names}),
        source_url="https://hub.docker.com/_/nginx/tags",
        retrieved_at=NOW,
    )


TAGS = {"nginx-image": nginx_tags("1.29.0", "1.29.1", "1.30.9", "1.30.10")}


def _rrdp_products(*versions: dict) -> list:
    """RRDP deploying nginx only (1.0.4 on 1.30.9 unless versions are given)."""
    rrdp = product(
        "rrdp",
        "RRDP",
        "helm-chart",
        chart_name="rrdp",
        image_source="custom",
        chart_versions=list(versions) or [version("1.0.4", ("nginx", "nginx-image", "1.30.9"))],
    )
    nginx = product(
        "nginx-image",
        "Nginx Official",
        "image",
        image_repository="docker.io/library/nginx",
        builds=[nginx_build("1.29.0"), nginx_build("1.30.9"), nginx_build("1.30.10")],
    )
    keep = [x for x in PRODUCTS if x.product_id not in {"rrdp", "nginx-image"}]
    return [*keep, rrdp, nginx]


RRDP_104 = {**RRDP, "chart_version": "1.0.4"}


def _rrdp_snap(chart=RRDP_104, products=None, lifecycles=None, tags=TAGS):
    return snap(
        [platform("ocp")],
        [service("rrdp", {"p": []}, [("rrdp-iad", "ocp", "p", [chart]), ("rrdp-sea", "ocp", "p")])],
        evidence=EvidenceIndex(lifecycle=lifecycles or {}, image_tags=tags),
        products=products or _rrdp_products(),
    )


def test_rrdp_1_0_4_on_nginx_1_30_9_shows_docker_hubs_1_30_10_with_no_newer_rrdp():
    s = _rrdp_snap()
    i = s.services[0].instances[0]
    (nginx,) = i.base_images
    assert (nginx.tag, nginx.currency_band, nginx.update_to) == ("1.30.9", "amber", "1.30.10")
    assert nginx.update_basis == "upstream" and nginx.chart_comes_with is None
    assert nginx.tags_url == "https://hub.docker.com/_/nginx/tags"
    assert nginx.currency_note.endswith("No RRDP version brings 1.30.10 yet.")
    chart = next(e for e in i.installations if e.kind == "chart")
    assert chart.currency_band == "green"  # 1.0.4 is the newest RRDP in the catalog
    # Counted once for the set (two instances share it), as a container's newer tag.
    assert [u.installation_id for u in s.services[0].updates] == [nginx.installation_id]


def test_rrdp_1_0_5_bringing_1_30_10_carries_the_images_update():
    products = _rrdp_products(
        version("1.0.4", ("nginx", "nginx-image", "1.30.9")),
        version("1.0.5", ("nginx", "nginx-image", "1.30.10")),
    )
    s = _rrdp_snap(products=products)
    i = s.services[0].instances[0]
    (nginx,) = i.base_images
    assert nginx.update_to == "1.30.10" and nginx.chart_comes_with == "1.0.5"
    assert "RRDP 1.0.5 brings 1.30.10. It comes with the chart's update to 1.0.5" in (
        nginx.currency_note or ""
    )
    chart = next(e for e in i.installations if e.kind == "chart")
    assert (chart.update_to, chart.currency_note) == ("1.0.5", "RRDP 1.0.5 brings nginx 1.30.10.")
    # The chart's update counts; the image's comes with it.
    assert [u.installation_id for u in s.services[0].updates] == ["rrdp-rel"]
    # D-80: the image coming with the chart is neither; the chart's own update is.
    assert (nginx.same_line_update, nginx.newer_line_update) == (False, False)
    assert (chart.same_line_update, chart.newer_line_update) == (True, False)
    row = images.as_installation(nginx)
    assert (row.currency_band, row.update_to) == ("green", None)


def test_an_override_keeps_its_own_update_even_when_a_newer_rrdp_brings_it():
    products = _rrdp_products(
        version("1.0.4", ("nginx", "nginx-image", "1.30.9")),
        version("1.0.5", ("nginx", "nginx-image", "1.30.10")),
    )
    chart = {**RRDP_104, "image_builds": {"nginx": {"tag": "1.29.0", "provenance": "manual"}}}
    s = _rrdp_snap(chart, products=products)
    (nginx,) = s.services[0].instances[0].base_images
    assert (nginx.tag, nginx.chart_override, nginx.update_to) == ("1.29.0", True, "1.29.1")
    assert nginx.newer_line_tag == "1.30.10"
    assert nginx.chart_comes_with is None
    assert nginx.currency_note.endswith("RRDP 1.0.5 brings 1.29.1.")
    assert {u.installation_id for u in s.services[0].updates} == {
        "rrdp-rel",
        nginx.installation_id,
    }


def test_a_custom_image_in_a_custom_chart_keeps_the_teams_builds():
    i = _snap([RRDP_104])
    irrd = next(b for b in i.base_images if b.chart_image == "irrd")
    assert (irrd.image_source, irrd.update_basis) == ("custom", "upstream")
    assert (irrd.tag, irrd.update_to) == ("2026.11.3", "2026.12.1")
    assert irrd.currency_note.endswith("No RRDP version brings 2026.12.1 yet.")


def test_tags_not_checked_when_the_image_has_no_tag_source():
    (nginx,) = _rrdp_snap(tags={}).services[0].instances[0].base_images
    assert nginx.currency_band == "gray" and nginx.tags_not_checked is not None
    assert nginx.update_basis == "upstream"


def test_an_external_charts_images_are_unchanged():
    (b,) = _snap([KPS]).base_images
    assert (b.update_basis, b.chart_comes_with) == ("chart", None)


def test_a_custom_chart_row_rolls_up_its_images_support_and_never_counts_on_its_own():
    unknown = _rrdp_snap()
    known = _rrdp_snap(lifecycles={"nginx": [lifecycle("nginx", "1.30", date(2027, 6, 1))]})
    before = next(e for e in unknown.services[0].instances[0].installations if e.kind == "chart")
    assert before.support_from_images and before.support_ends_band == "gray"
    i = known.services[0].instances[0]
    chart = next(e for e in i.installations if e.kind == "chart")
    assert (chart.support_ends_band, chart.support_end_date) == ("green", date(2027, 6, 1))
    assert chart.lifecycle_status == "supported" and chart.support_from_images
    assert chart.support_note == (
        "From the images it deploys (nginx): a custom chart has no support dates of its own."
    )
    # RRDP leaves the Unknown card once nginx is known; its row is never a finding.
    cards = {
        c.status: c.count
        for c in report.services_view(known, team_id=None, page=1, page_size=50).summary
    }
    assert cards["gray"] == 0 and known.services[0].support_ends_band == "green"
    assert known.services[0].unknown_evidence_count == 0
    ended = _rrdp_snap(lifecycles={"nginx": [lifecycle("nginx", "1.30", date(2026, 1, 1))]})
    (item,) = report.service_attention(ended.services)
    assert [f.product_id for f in item.findings] == ["nginx"]  # not RRDP as well
    counts = report.service_software_counts(ended.services[0]).instances["rrdp-iad"]
    assert counts.red_count == 1  # nginx; the chart's rollup adds no band


def test_external_tags_are_fetched_for_images_a_custom_chart_deploys():
    assert image_tags.tags_in_use(_rrdp_products())["nginx-image"] == {
        "1.29.0",
        "1.30.9",
        "1.30.10",
    }


# --- Preview: services ---


def _ctx(products=PRODUCTS, **kw):
    return changes.ChangeContext(
        team_ids=frozenset({"ops"}),
        product_ids=frozenset(p.product_id for p in products),
        platform_ids=frozenset({"ocp"}),
        image_products=frozenset(p.product_id for p in products if p.package_type == "image"),
        product_names={p.product_id: p.display_name for p in products},
        builds_catalog=builds.catalog(products),
        chart_catalog=chart_versions.catalog(products),
        **kw,
    )


def _draft(chart, rows=()) -> ServiceDraft:
    s = service("mon", {"p": list(rows)}, [("ocp-i", "ocp", "p", [chart])])
    return ServiceDraft.model_validate(s.model_dump(exclude={"meta"}))


def _impacts(draft, current=None, target="service", ctx=None):
    tid = draft.service_id if target == "service" else draft.product_id
    req = ChangeRequest(
        target_type=target,
        target_id=tid,
        operation="upsert",
        base_revision=1 if current else 0,
        payload=draft.model_dump(mode="json"),
    )
    return changes.evaluate(req, current, ctx or _ctx()).preview.impacts


def _blocking(impacts):
    return {i.code: i for i in impacts if i.severity == "blocking"}


def test_a_chart_version_the_catalog_lacks_blocks():
    assert not _blocking(_impacts(_draft(KPS)))
    hit = _blocking(_impacts(_draft({**KPS, "chart_version": "99.0.0"})))[
        "chart_version_not_in_catalog"
    ]
    assert hit.message.startswith("kube-prometheus-stack 99.0.0 is not a version in the catalog.")


def test_an_override_must_name_an_image_of_the_version_and_one_of_its_builds():
    unknown = {**KPS, "image_builds": {"grafana": {"tag": "13.4.1"}}}
    hit = _blocking(_impacts(_draft(unknown)))["chart_image_unknown"]
    assert hit.message.startswith("kube-prometheus-stack 96.9.5 deploys no image named grafana.")
    bad = {**KPS, "image_builds": {"prometheus": {"tag": "v9"}}}
    hit = _blocking(_impacts(_draft(bad)))["build_not_in_catalog"]
    assert "prometheus:v9 (kube-prometheus-stack, prometheus) is not a build" in hit.message
    ok = {**KPS, "image_builds": {"prometheus": {"tag": "v3.18.0"}}}
    assert not _blocking(_impacts(_draft(ok)))


def test_a_row_owned_by_a_chart_blocks():
    row = inst("p2", "prometheus", "3.17.0", owner_chart_installation_id="mon")
    hit = _blocking(_impacts(_draft(KPS, [row])))["chart_owned_installation"]
    assert hit.affected_ids == ["p2"]


def test_an_override_left_over_after_a_version_change_warns():
    current = _draft({**RRDP, "image_builds": {"nginx": {"tag": "1.29.0"}}})
    proposed = _draft(
        {**RRDP, "chart_version": "1.0.4", "image_builds": {"nginx": {"tag": "1.29.0"}}}
    )
    (hit,) = [i for i in _impacts(proposed, current) if i.code == "chart_override_check"]
    assert hit.severity == "warning"
    assert hit.message == "RRDP 1.0.4: check the build of nginx (set for 1.0.3)."
    moved = _draft({**RRDP, "chart_version": "1.0.4"})
    assert not [i for i in _impacts(moved, current) if i.code == "chart_override_check"]


# --- Preview: the chart product ---


def _product(p, **update) -> SoftwareProductDraft:
    d = SoftwareProductDraft.model_validate(p.model_dump(exclude={"meta"}))
    return d.model_copy(update=update) if update else d


def test_plain_software_in_a_chart_version_blocks():
    bad = _product(
        RRDP_PRODUCT,
        chart_versions=[
            ChartVersion.model_validate(version("1.0.5", ("nginx", "nginx", "1.30.9")))
        ],
    )
    hit = _blocking(_impacts(bad, _product(RRDP_PRODUCT), "software_product"))[
        "chart_image_not_build"
    ]
    assert hit.message.startswith(
        "RRDP 1.0.5 deploys nginx as nginx, which is not a container image"
    )
    missing = _product(
        RRDP_PRODUCT,
        chart_versions=[
            ChartVersion.model_validate(version("1.0.5", ("nginx", "nginx-image", "1.31.0")))
        ],
    )
    hit = _blocking(_impacts(missing, None, "software_product"))["chart_image_not_build"]
    assert "Nginx Official:1.31.0" in hit.message or "nginx:1.31.0" in hit.message


def test_an_image_name_twice_and_a_version_twice_block():
    v = version("1.0.5", ("nginx", "nginx-image", "1.30.9"), ("nginx", "nginx-image", "1.29.0"))
    d = _product(
        RRDP_PRODUCT,
        chart_versions=[ChartVersion.model_validate(x) for x in (v, v)],
    )
    got = _blocking(_impacts(d, None, "software_product"))
    assert {"chart_image_name_twice", "chart_version_twice"} <= set(got)


def test_removing_a_version_a_service_runs_blocks():
    d = _product(RRDP_PRODUCT, chart_versions=RRDP_PRODUCT.chart_versions[1:])
    ctx = _ctx(chart_version_users={("rrdp", "1.0.3"): ["rrdp"]})
    hit = _blocking(_impacts(d, _product(RRDP_PRODUCT), "software_product", ctx))[
        "chart_version_in_use"
    ]
    assert hit.message == "RRDP 1.0.3 is run by rrdp. Move those services to another version first."


def test_a_build_a_chart_version_deploys_cannot_be_removed():
    nginx = next(p for p in PRODUCTS if p.product_id == "nginx-image")
    d = _product(nginx, builds=nginx.builds[1:])
    ctx = _ctx(chart_build_users=chart_versions.build_users(PRODUCTS))
    hit = _blocking(_impacts(d, _product(nginx), "software_product", ctx))["build_in_chart_version"]
    assert "is deployed by RRDP 1.0.3" in hit.message


def test_external_and_custom_charts_and_their_release_source():
    no_source = _product(KPS_PRODUCT, release_source=None)
    (hit,) = [
        i
        for i in _impacts(no_source, None, "software_product")
        if i.code == "chart_release_source_missing"
    ]
    assert hit.severity == "warning"
    custom = _product(RRDP_PRODUCT, release_source="artifacthub:a/rrdp")
    req = ChangeRequest(
        target_type="software_product",
        target_id="rrdp",
        operation="upsert",
        base_revision=0,
        payload=custom.model_dump(mode="json"),
    )
    ev = changes.evaluate(req, None, _ctx())
    assert "fields_no_longer_apply" in {i.code for i in ev.preview.impacts}
    assert ev.effective.release_source is None and ev.effective.image_source == "custom"
    # A software product keeps no chart versions.
    soft = _product(product("x", "X"), chart_versions=RRDP_PRODUCT.chart_versions)
    req = req.model_copy(update={"target_id": "x", "payload": soft.model_dump(mode="json")})
    assert changes.evaluate(req, None, _ctx()).effective.chart_versions == []


def test_a_chart_products_diff_paths_name_the_version_and_the_image():
    d = _product(
        RRDP_PRODUCT,
        chart_versions=[
            RRDP_PRODUCT.chart_versions[0],
            ChartVersion.model_validate(
                version(
                    "1.0.4",
                    ("nginx", "nginx-image", "1.29.0"),
                    ("irrd", "arin-irrd4-image", "2026.11.3"),
                )
            ),
        ],
    )
    req = ChangeRequest(
        target_type="software_product",
        target_id="rrdp",
        operation="upsert",
        base_revision=1,
        payload=d.model_dump(mode="json"),
    )
    paths = {x.path for x in changes.evaluate(req, _product(RRDP_PRODUCT), _ctx()).preview.diffs}
    assert paths == {"chart_versions[1.0.4].images[nginx].build.tag"}


# --- Discovery and adoption ---


def _tree(*images: ChartImage, subcharts=()) -> DiscoveredChart:
    return DiscoveredChart(
        name="kps",
        path="",
        version="96.9.5",
        images=list(images),
        subcharts=list(subcharts),
    )


def _img(path, repo, tag, prov=V.CHART_DEFAULT):
    return ChartImage(path=path, repository=repo, tag=tag, provenance=prov)


def test_discovery_proposes_builds_and_lists_software_matches_apart():
    tree = _tree(
        _img(
            "prometheus.image",
            "quay.io/prometheus/prometheus",
            "v3.17.0",
            V.HELM_VALUES,
        ),
        subcharts=[
            DiscoveredChart(
                name="py",
                path="charts/py",
                images=[_img("image", "python", "3.13.0-slim")],
            ),
            DiscoveredChart(
                name="ng",
                path="charts/ng",
                images=[_img("image", "example/nginx", "1.30.9")],
            ),
        ],
    )
    c = {
        x.path: x
        for x in helm.candidates(
            chart_tree=tree,
            chart_product=KPS_PRODUCT,
            products=PRODUCTS,
            chart=ChartInstallation.model_validate(KPS),
            catalog_version=KPS_PRODUCT.chart_versions[0],
        )
        if x.source == "image"
    }
    prom = c["prometheus.image"]
    assert prom.product_ids == ["prometheus-image"] and prom.build_in_catalog is True
    assert (prom.status, prom.existing_version) == ("matched", "v3.17.0")
    assert c["charts/py:image"].status == "build-not-in-catalog"
    # D-75: a match to software only is listed apart, never ticked into a chart.
    ng = c["charts/ng:image"]
    assert ng.product_ids == ["nginx"] and ng.status == "not-image"


def _adopt(chart, *cands, product=RRDP_PRODUCT, **kw):
    return helm.adopt(
        _draft(chart),
        profile_id="p",
        chart_installation_id=chart["chart_installation_id"],
        chart_product=_product(product),
        selections=[AdoptSelection(candidate=c, product_id=pid, **kw) for c, pid in cands],
        products=PRODUCTS,
    )


def _cand(path, repo, tag, prov=V.CHART_DEFAULT, product=RRDP_PRODUCT):
    (c,) = [
        x
        for x in helm.candidates(
            chart_tree=_tree(_img(path, repo, tag, prov)),
            chart_product=product,
            products=PRODUCTS,
        )
        if x.source == "image"
    ]
    return c


def test_adopting_a_chart_default_adds_it_to_the_catalog_version():
    new = {**RRDP, "chart_version": "1.0.5"}
    got = _adopt(new, (_cand("nginx.image", "docker.io/library/nginx", "1.30.9"), "nginx-image"))
    assert got.product is not None
    (v,) = [x for x in got.product.chart_versions if x.version == "1.0.5"]
    assert [(i.name, i.build.product_id, i.build.tag) for i in v.images] == [
        ("nginx", "nginx-image", "1.30.9")
    ]
    assert got.product_review == ["chart_versions[1.0.5].images[nginx]"]
    assert got.draft.component_profiles[0].chart_installations[0].image_builds == {}


def test_adopting_a_values_tag_becomes_the_services_own_build():
    c = _cand("nginx.image", "docker.io/library/nginx", "1.30.9", V.HELM_VALUES)
    got = _adopt(RRDP, (c, "nginx-image"))
    assert got.product is None
    own = got.draft.component_profiles[0].chart_installations[0].image_builds
    assert {k: (o.tag, o.provenance) for k, o in own.items()} == {
        "nginx": ("1.30.9", "helm-values")
    }
    # Without a recorded default, a values tag is skipped.
    none = _adopt({**RRDP, "chart_version": "1.0.5"}, (c, "nginx-image"))
    assert none.skipped and "records no image by that name" in none.skipped[0]


def test_adopting_software_or_a_tag_not_in_the_catalog_is_refused():
    c = _cand("nginx.image", "docker.io/library/nginx", "1.30.9")
    with pytest.raises(helm.AdoptError, match="not a container image"):
        _adopt(RRDP, (c, "nginx"))
    c = _cand("nginx.image", "docker.io/library/nginx", "9.9.9")
    with pytest.raises(helm.AdoptError, match="is not a build of Nginx Official"):
        _adopt(RRDP, (c, "nginx-image"))


def test_declared_tag_by_repository_then_by_name():
    assert chart_builds.declared_tag("quay.io/prometheus/prometheus", "x", CHART_EV) == "v3.18.0"
    assert chart_builds.declared_tag(None, "grafana", CHART_EV) == "13.4.1"
    ev = CHART_EV.model_copy(update={"images": ["nginx:1.27.5", "docker.io/library/nginx:1.27.5"]})
    assert chart_builds.declared_tag("docker.io/library/nginx", "nginx", ev) == "1.27.5"
    two = CHART_EV.model_copy(
        update={"images": [*CHART_EV.images, "quay.io/prometheus/prometheus:v3"]}
    )
    assert chart_builds.declared_tag("quay.io/prometheus/prometheus", "prometheus", two) is None
