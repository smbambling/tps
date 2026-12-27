"""D-44 points 6–8: the newest-line support policy and release line activity for charts
and chart-owned components."""

from datetime import date

from report_fixtures import TODAY, inst, lifecycle, platform, product, release, service, snap

from tps.domain import focus, sources
from tps.domain import lifecycle as lc
from tps.domain.evaluate import EvidenceIndex, evaluate_installation, product_config
from tps.schemas.common import EvidenceValidity, FocusRule
from tps.schemas.inventory import ManualLifecycleEntry, SoftwareProductDraft

# TODAY is 2026-06-01. Alertmanager supports only its newest line.
URL = "https://prometheus.io/docs/introduction/release-cycle/"
AM = [
    release("am", "0.30.0", date(2025, 6, 1)),
    release("am", "0.31.0", date(2025, 11, 3)),
    release("am", "0.31.1", date(2026, 1, 10)),
    release("am", "0.32.0-rc.0", date(2026, 4, 20)),
    release("am", "0.32.0", date(2026, 5, 2)),
]
POLICY = product(
    "am",
    "Alertmanager",
    release_source="github:prometheus/alertmanager",
    newest_line_only=True,
    newest_line_policy_url=URL,
)


def _eval(version, releases=AM, prod=POLICY, **kw):
    return evaluate_installation(
        installation_id="i",
        product_id="am",
        product_name="Alertmanager",
        version=version,
        provenance="manual",
        validity=EvidenceValidity.UNVERIFIED,
        is_os_layer=False,
        recorded_phase=None,
        evidence=EvidenceIndex(releases={"am": releases}, **kw),
        assessment_date=TODAY,
        config=product_config(prod, releases),
    )


def test_lines_end_on_their_successors_first_dated_stable_release():
    ev = {e.version_line: e for e in lc.newest_line_evidence("am", AM, URL, TODAY)}
    assert ev["0.30"].support_end_date == date(2025, 11, 3)
    assert ev["0.31"].support_end_date == date(2026, 5, 2)  # the rc doesn't count
    assert ev["0.32"].is_supported is True and ev["0.32"].support_end_date is None
    assert ev["0.31"].note == (
        f"Newest line only ({URL}): 0.31 support ended on 2026-05-02, when 0.32.0 was released"
    )


def test_ended_line_is_eol_with_the_policy_as_provenance():
    i = _eval("0.31.1")
    assert (i.lifecycle_status, i.support_ends_band, i.support_end_date) == (
        "eol",
        "red",
        date(2026, 5, 2),
    )
    assert i.lifecycle_provider == "Newest line only" and i.lifecycle_note.startswith(
        "Newest line only ("
    )
    # Lifecycle evidence removes the D-36 tiers and feeds D-39 step 1 / D-40.
    assert i.release_line_activity is None
    assert i.update_step == "lifecycle" and i.line_maintained is False
    assert i.update_to == "0.32.0"


def test_newest_line_is_supported_and_updates_stay_in_line():
    i = _eval("0.32.0")
    assert i.lifecycle_status == "supported" and i.support_ends_band == "gray"
    assert i.currency_band == "green"


def test_undated_successor_and_single_line_histories():
    undated = [release("am", "0.30.0", date(2025, 6, 1)), release("am", "0.31.0")]
    i = _eval("0.30.0", undated)
    assert i.lifecycle_status == "unknown" and i.lifecycle_provider is None
    single = [release("am", "1.0.0", date(2020, 1, 1)), release("am", "1.0.4", date(2021, 1, 1))]
    i = _eval("1.0.2", single)
    assert i.lifecycle_status == "supported"
    assert i.update_to == "1.0.4"


def test_manual_dates_win_over_the_policy_and_the_policy_over_providers():
    entry = ManualLifecycleEntry(version_line="0.31", support_end_date=date(2027, 1, 1))
    manual = POLICY.model_copy(update={"manual_lifecycle": [entry]})
    assert _eval("0.31.1", prod=manual).support_end_date == date(2027, 1, 1)
    provided = _eval("0.31.1", lifecycle={"am": [lifecycle("am", "0.31", date(2028, 1, 1))]})
    assert provided.support_end_date == date(2026, 5, 2)


def test_without_the_policy_the_line_stays_unknown():
    plain = POLICY.model_copy(update={"newest_line_only": False})
    assert _eval("0.31.1", prod=plain).lifecycle_status == "unknown"


def _draft(**kw):
    return SoftwareProductDraft(product_id="am", display_name="Alertmanager", purpose="x", **kw)


def test_policy_needs_a_link_and_is_dropped_without_releases_or_with_a_lifecycle_source():
    blocking, _ = sources.problems(_draft(release_source="github:o/r", newest_line_only=True))
    assert blocking == ["Newest release line only needs a link to the project's policy."]
    blocking, _ = sources.problems(
        _draft(release_source="github:o/r", newest_line_only=True, newest_line_policy_url="x")
    )
    assert blocking == ["The support policy link must start with https:// or http://."]
    kept, removed = sources.normalize(
        _draft(release_source="github:o/r", newest_line_only=True, newest_line_policy_url=URL)
    )
    assert removed == [] and kept.newest_line_only
    for kw in ({}, {"release_source": "github:o/r", "lifecycle_source": "endoflife:x"}):
        out, removed = sources.normalize(
            _draft(newest_line_only=True, newest_line_policy_url=URL, **kw)
        )
        assert set(removed) == {"newest_line_only", "newest_line_policy_url"}
        assert not out.newest_line_only and out.newest_line_policy_url is None
    chart, removed = sources.normalize(
        _draft(
            package_type="helm-chart",
            release_source="artifacthub:a/b",
            newest_line_only=True,
            newest_line_policy_url=URL,
            old_lines_maintained=True,
        )
    )
    assert removed == [] and chart.newest_line_only and chart.old_lines_maintained


# --- D-44 points 6 and 7: charts and chart-owned components get the D-36 tiers ---

KPS = [
    release("kps", "82.2.0", date(2025, 3, 1)),
    release("kps", "82.2.1", date(2025, 4, 1)),
    release("kps", "96.11.0", date(2026, 5, 20)),
]
PROM = [
    release("prom", "3.1.0", date(2025, 1, 10)),
    release("prom", "3.18.0", date(2026, 5, 1)),
]
PRODUCTS = [
    product("kps", "kube-prometheus-stack", "helm-chart", release_source="artifacthub:p/kps"),
    product("prom", "Prometheus", release_source="github:prometheus/prometheus"),
]


def _service(crit="high"):
    chart = {
        "chart_installation_id": "mon",
        "product_id": "kps",
        "chart_version": "82.2.0",
        "release_name": "mon",
        "namespace": "mon",
    }
    owned = inst(
        "p1", "prom", "3.1.0", owner_chart_installation_id="mon", chart_context="|kps|82.2.0"
    )
    return snap(
        [platform("iad")],
        [
            service(
                "prom1",
                {"p": [owned]},
                [("iad-i", "iad", "p", [chart])],
                assessment={"business_criticality": crit},
            )
        ],
        evidence=EvidenceIndex(releases={"kps": KPS, "prom": PROM}),
        products=PRODUCTS,
    )


def test_chart_row_and_chart_owned_component_get_tiers_and_the_chart_arrow_stays():
    rows = {i.installation_id: i for i in _service().services[0].instances[0].installations}
    chart, prom = rows["mon"], rows["p1"]
    assert chart.release_line_activity.tier == "likely_unsupported"
    assert chart.release_line_activity.chip == "82.2 line: no release in 14 months"
    assert chart.release_line_activity.note.endswith(
        "Charts have no support dates: if the project supports only its newest line, "
        "set that in the catalog."
    )
    assert prom.release_line_activity.note.endswith("Add support dates to confirm.")
    assert prom.release_line_activity.tier == "likely_unsupported"
    assert prom.update_basis == "chart"  # D-34 unchanged
    assert chart.lifecycle_status == prom.lifecycle_status == "unknown"


def test_where_to_focus_cites_the_chart_and_the_component():
    items = focus.service_focus(_service().services, [], {})
    sug = next(x for x in items[0].suggestions if x.rule == FocusRule.LIKELY_UNSUPPORTED)
    assert sug.facts[1].value == (
        "kube-prometheus-stack chart 82.2.0: no 82.2 release in 14 months, newest line 96.11; "
        "Prometheus 3.1.0 (from chart kube-prometheus-stack 82.2.0): no 3.1 release in "
        "16 months, newest line 3.18"
    )
