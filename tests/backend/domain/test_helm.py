import pytest

from helm_archive import sample_chart
from tps.domain import helm
from tps.importers import helm_chart
from tps.schemas.common import EvidenceValidity as EV
from tps.schemas.common import VersionProvenance as V
from tps.schemas.helm import AdoptSelection, ChartImage, HelmCandidate
from tps.schemas.inventory import (
    ChartInstallation,
    ServiceDraft,
    SoftwareInstallation,
    SoftwareProductDraft,
)

REPO = "https://charts.example.test"


def product(pid, name=None, **kw):
    return SoftwareProductDraft(product_id=pid, display_name=name or pid, purpose="x", **kw)


PRODUCTS = [
    product(
        "irrd-chart",
        "IRRD chart",
        package_type="helm-chart",
        chart_repo_url=REPO,
        chart_name="irrd",
    ),
    product("irrd", "IRRD"),
    product("postgresql", "PostgreSQL"),
    product("postgres", "Postgres"),
    product("nginx"),
    product("redis", "Redis"),
]
SOURCES = helm.chart_sources(PRODUCTS)
CHART = ChartInstallation(
    chart_installation_id="irrd-release",
    product_id="irrd-chart",
    chart_version="2.1.0",
    release_name="irrd",
    namespace="irrd",
)
CONTEXT = f"{REPO}|irrd|2.1.0"


def draft(installations=(), chart=CHART):
    return ServiceDraft.model_validate(
        {
            "service_id": "irrd",
            "display_name": "IRRD",
            "component_profiles": [
                {
                    "profile_id": "p",
                    "display_name": "P",
                    "installations": list(installations),
                    "chart_installations": [chart.model_dump()],
                }
            ],
            "instances": [
                {
                    "instance_id": "sea",
                    "display_name": "SEA",
                    "hosting_platform_id": "k8s",
                    "component_profile_id": "p",
                }
            ],
        }
    )


def owned(pid, version, provenance=V.CHART_DEFAULT, context=CONTEXT, **kw):
    return SoftwareInstallation(
        installation_id=pid,
        product_id=pid,
        recorded_version=version,
        provenance=provenance,
        owner_chart_installation_id="irrd-release",
        chart_context=context,
        **kw,
    ).model_dump()


def by_name(cands):
    return {(c.source, c.name): c for c in cands}


def test_context_and_staleness():
    assert helm.chart_context(CHART, SOURCES) == CONTEXT
    bumped = CHART.model_copy(update={"chart_version": "2.2.0"})
    d = draft(
        [owned("irrd", "4.4.2"), owned("nginx", "1.25", provenance=V.MANUAL, context=None)],
        chart=bumped,
    )
    new, newly = helm.apply_staleness(d, SOURCES)
    insts = {i.installation_id: i for i in new.component_profiles[0].installations}
    assert insts["irrd"].evidence_validity == EV.STALE_CHART_CONTEXT
    assert insts["nginx"].evidence_validity == EV.UNVERIFIED  # manual override persists
    assert newly == {"irrd-release": ["irrd"]}
    # reverting the version makes the derived version valid again
    _, again = helm.apply_staleness(new, SOURCES)
    assert again == {}  # already stale: reported once
    reverted = draft([i.model_dump() for i in new.component_profiles[0].installations])
    ok, _ = helm.apply_staleness(reverted, SOURCES)
    assert ok.component_profiles[0].installations[0].evidence_validity == EV.VALID


def test_repo_override_changes_context():
    moved = CHART.model_copy(update={"repo_url_override": "https://mirror.test"})
    assert helm.chart_context(moved, SOURCES) == "https://mirror.test|irrd|2.1.0"


def test_owner_must_be_on_an_instance_using_the_profile():
    d = draft([owned("irrd", "4.4.2"), {**owned("redis", "7"), "owner_chart_installation_id": "x"}])
    assert helm.owner_problems(d) == ["redis"]


def test_candidates_match_and_flag_ambiguity():
    tree = helm_chart.read_chart(sample_chart())
    cands = by_name(
        helm.candidates(
            chart=tree,
            chart_product=PRODUCTS[0],
            products=PRODUCTS,
            owned=[],
            manifest=[
                ChartImage(
                    path="Deployment/x/web",
                    repository="nginx",
                    tag="1.25.4",
                    provenance=V.HELM_MANIFEST,
                )
            ],
        )
    )
    root = cands[("chart", "irrd")]
    assert (root.status, root.version, root.product_ids) == ("matched", "4.4.2", ["irrd"])
    assert cands[("image", "irrd")].status == "matched"  # same version as appVersion
    # nginx: values say 1.25.3, the manifest says 1.25.4 → Unknown until the user decides
    nginx = cands[("image", "nginx")]
    assert (nginx.status, nginx.version, nginx.discovered_version) == ("ambiguous", None, "1.25.3")
    assert cands[("manifest", "nginx")].provenance == V.HELM_MANIFEST
    pg = cands[("subchart", "postgresql")]
    assert (pg.status, pg.version) == ("matched", "16.2.0")
    redis = cands[("subchart", "redis")]
    assert "Disabled by values" in redis.note
    assert cands[("image", "redis")].note.startswith("Disabled by values")


def test_name_matching_several_products_is_ambiguous_and_preferred_ids_win():
    prods = [*PRODUCTS, product("PostgreSQL-alt", "postgresql")]
    assert helm.match_products("postgresql", prods) == ["PostgreSQL-alt", "postgresql"]
    assert helm.match_products("postgresql", prods, preferred=["postgresql"]) == ["postgresql"]
    assert helm.match_products("unknown-thing", prods) == []
    assert helm.match_products("irrd", prods) == ["irrd"]  # the chart product is excluded


def test_manual_override_candidate_status():
    tree = helm_chart.read_chart(sample_chart())
    existing = SoftwareInstallation.model_validate(owned("irrd", "4.4.0", provenance=V.MANUAL))
    cands = by_name(
        helm.candidates(chart=tree, chart_product=PRODUCTS[0], products=PRODUCTS, owned=[existing])
    )
    c = cands[("chart", "irrd")]
    assert (c.status, c.existing_version) == ("manual-override", "4.4.0")


def _cand(name, version, provenance=V.CHART_DEFAULT):
    tree = helm_chart.read_chart(sample_chart())
    for c in helm.candidates(chart=tree, chart_product=PRODUCTS[0], products=PRODUCTS, owned=[]):
        if c.name == name and c.discovered_version == version:
            return c
    raise AssertionError(name)


def test_adopt_creates_updates_skips_and_links():
    independent = SoftwareInstallation(
        installation_id="postgresql", product_id="postgresql", recorded_version="16.1"
    ).model_dump()
    d = draft(
        [
            independent,
            owned("redis", "7.0", provenance=V.MANUAL, context=None),
            owned("irrd", "4.4.0", context="old|irrd|2.0.0"),
        ]
    )
    new, review, skipped = helm.adopt(
        d,
        profile_id="p",
        chart_installation_id="irrd-release",
        chart_context=CONTEXT,
        selections=[
            AdoptSelection(candidate=_cand("irrd", "4.4.2"), product_id="irrd"),
            AdoptSelection(candidate=_cand("postgresql", "16.2.0"), product_id="postgresql"),
            AdoptSelection(candidate=_cand("redis", "7.2.4"), product_id="redis"),
            AdoptSelection(
                candidate=_cand("nginx", "1.25.3"), product_id="nginx", version_override="1.26.0"
            ),
        ],
        link_installation_ids=[],
        product_ids=[p.product_id for p in PRODUCTS],
    )
    insts = {i.installation_id: i for i in new.component_profiles[0].installations}
    assert insts["irrd"].recorded_version == "4.4.2"
    assert (insts["irrd"].chart_context, insts["irrd"].evidence_validity) == (CONTEXT, EV.VALID)
    # never linked automatically: a new chart-owned installation next to the independent one
    assert insts["postgresql"].owner_chart_installation_id is None
    assert insts["postgresql-2"].owner_chart_installation_id == "irrd-release"
    assert insts["redis"].recorded_version == "7.0" and skipped
    assert (insts["nginx"].provenance, insts["nginx"].recorded_version) == (V.MANUAL, "1.26.0")
    assert "component_profiles[p].installations[postgresql-2].installation_id" in review

    linked, review, _ = helm.adopt(
        d,
        profile_id="p",
        chart_installation_id="irrd-release",
        chart_context=None,
        selections=[],
        link_installation_ids=["postgresql"],
    )
    pg = linked.component_profiles[0].installations[0]
    assert (pg.owner_chart_installation_id, pg.recorded_version) == ("irrd-release", "16.1")
    assert review == ["component_profiles[p].installations[postgresql].owner_chart_installation_id"]


def test_adopt_rejects_unknown_targets():
    import pytest

    with pytest.raises(helm.AdoptError):
        helm.adopt(
            draft(),
            profile_id="nope",
            chart_installation_id="irrd-release",
            chart_context=CONTEXT,
            selections=[],
        )
    with pytest.raises(helm.AdoptError):
        helm.adopt(
            draft(),
            profile_id="p",
            chart_installation_id="irrd-release",
            chart_context=None,
            selections=[],
            link_installation_ids=["missing"],
        )


# --- D-44 points 4 and 5 ---


def _rrdp_draft(with_nginx: bool = True) -> ServiceDraft:
    nginx = {
        "installation_id": "nginx",
        "product_id": "nginx",
        "recorded_version": "1.27.3",
        "provenance": "manual",
        "owner_chart_installation_id": "rrdp-rel",
    }
    installations = [nginx] if with_nginx else []
    return ServiceDraft.model_validate(
        {
            "service_id": "rrdp",
            "display_name": "RRDP",
            "component_profiles": [
                {
                    "profile_id": "p",
                    "display_name": "P",
                    "installations": installations,
                    "chart_installations": [
                        {
                            "chart_installation_id": "rrdp-rel",
                            "product_id": "rrdp",
                            "chart_version": "1.0.3",
                            "release_name": "rrdp",
                            "namespace": "rrdp",
                        }
                    ],
                }
            ],
            "instances": [],
        }
    )


RRDP_PRODUCTS = [
    SoftwareProductDraft(
        product_id="rrdp", display_name="RRDP", purpose="", package_type="helm-chart"
    ),
    SoftwareProductDraft(product_id="nginx", display_name="nginx", purpose=""),
    SoftwareProductDraft(product_id="redis", display_name="Redis", purpose=""),
]


def test_component_options_are_software_the_chart_does_not_own():
    opts = helm.component_options(
        _rrdp_draft(), profile_id="p", chart_installation_id="rrdp-rel", products=RRDP_PRODUCTS
    )
    assert opts == ["redis"]


def test_add_component_is_manual_and_owned_by_the_chart():
    draft, review = helm.add_component(
        _rrdp_draft(with_nginx=False),
        profile_id="p",
        chart_installation_id="rrdp-rel",
        product_id="nginx",
        version=" 1.27.3 ",
        products=RRDP_PRODUCTS,
    )
    [i] = draft.component_profiles[0].installations
    assert (i.product_id, i.recorded_version, i.provenance, i.owner_chart_installation_id) == (
        "nginx",
        "1.27.3",
        "manual",
        "rrdp-rel",
    )
    assert i.evidence_validity == "unverified" and review


@pytest.mark.parametrize(
    ("product_id", "text"),
    [("rrdp", "is a Helm chart"), ("nginx", "already has nginx"), ("nope", "Catalog page")],
)
def test_add_component_refuses(product_id, text):
    with pytest.raises(helm.AdoptError, match=text):
        helm.add_component(
            _rrdp_draft(),
            profile_id="p",
            chart_installation_id="rrdp-rel",
            product_id=product_id,
            version="1",
            products=RRDP_PRODUCTS,
        )


def test_use_discovered_version_replaces_a_version_entered_by_hand():
    cand = HelmCandidate(
        candidate_id="image:image",
        source="image",
        path="image",
        name="nginx",
        discovered_version="1.29.4",
        version="1.29.4",
        provenance="chart-default",
        product_ids=["nginx"],
        status="manual-override",
    )
    args = {"profile_id": "p", "chart_installation_id": "rrdp-rel", "chart_context": "|rrdp|1.0.3"}
    kept, _, skipped = helm.adopt(
        _rrdp_draft(), selections=[AdoptSelection(candidate=cand, product_id="nginx")], **args
    )
    assert kept.component_profiles[0].installations[0].recorded_version == "1.27.3" and skipped
    used, _, skipped = helm.adopt(
        _rrdp_draft(),
        selections=[AdoptSelection(candidate=cand, product_id="nginx", use_discovered=True)],
        **args,
    )
    i = used.component_profiles[0].installations[0]
    assert (i.recorded_version, i.provenance, i.chart_context) == (
        "1.29.4",
        "chart-default",
        "|rrdp|1.0.3",
    )
    assert not skipped
