import pytest

from tps.domain import sources as s
from tps.schemas.inventory import ManualLifecycleEntry, SoftwareProductDraft


@pytest.mark.parametrize(
    ("text", "kind", "out"),
    [
        ("endoflife:rhel", "lifecycle", "endoflife:rhel"),
        (" endoflife : postgresql ", "release", "endoflife:postgresql"),
        ("rgs:rke2-k3s", "lifecycle", "rgs:rke2-k3s"),
        ("manual", "lifecycle", "manual"),
        ("k3s-channels", "release", "k3s-channels"),
        ("github:longhorn/longhorn", "release", "github:longhorn/longhorn"),
        ("gitlab:group/sub/project", "release", "gitlab:group/sub/project"),
        ("helm", "release", "helm"),
    ],
)
def test_parse_valid(text, kind, out):
    assert str(s.parse(text, kind)) == out


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("nope:x", "lifecycle"),
        ("github:longhorn/longhorn", "lifecycle"),  # release-only provider
        ("rgs:rancher", "release"),
        ("endoflife:", "lifecycle"),
        ("github:just-owner", "release"),
        ("gitlab:project", "release"),
        ("manual:extra", "lifecycle"),
        ("kubernetes-fallback", "lifecycle"),  # automatic, never configured
    ],
)
def test_parse_invalid(text, kind):
    with pytest.raises(s.InvalidSource):
        s.parse(text, kind)


def draft(**kw) -> SoftwareProductDraft:
    return SoftwareProductDraft(product_id="p", display_name="P", purpose="", **kw)


def test_problems():
    assert s.problems(draft(lifecycle_source="endoflife:rhel", release_source="")) == (
        [],
        [],
    )
    blocking, _ = s.problems(draft(lifecycle_source="bogus"))
    assert blocking and "Unknown evidence provider" in blocking[0]
    _, advisory = s.problems(draft(lifecycle_source="manual"))
    assert advisory == [
        "Lifecycle source is Manual but no manual entries are recorded."
    ]
    blocking, _ = s.problems(draft(release_source="helm"))
    assert blocking == ["Helm repository index needs package type Helm chart."]
    _, advisory = s.problems(
        draft(
            release_source="helm",
            package_type="helm-chart",
            chart_repo_url="oci://ghcr.io/x",
            chart_name="x",
        )
    )
    assert "OCI" in advisory[0]
    blocking, _ = s.problems(draft(release_source="anitya:x"))
    assert blocking == [
        "Release source: release-monitoring.org needs a key (project ID, e.g. 22896)."
    ]
    blocking, _ = s.problems(
        draft(package_type="helm-chart", release_source="github:o/r")
    )
    assert blocking == ["GitHub releases needs package type Software."]
    entry = ManualLifecycleEntry(version_line="1")
    blocking, _ = s.problems(draft(manual_lifecycle=[entry, entry]))
    assert blocking == ["Manual lifecycle entries repeat a version line."]


def test_configured_ignores_invalid():
    assert s.configured(draft(release_source="bad"), "release") is None
    assert str(s.configured(draft(release_source="helm"), "release")) == "helm"


NAMES = {"prometheus": "prometheus", "rhel": "rhel", "redhat": "rhel"}


@pytest.mark.parametrize(
    ("product_id", "display_name", "source", "expected"),
    [
        (
            "prom",
            "Prom",
            "github:prometheus/prometheus",
            "prometheus",
        ),  # repository name
        ("prometheus", "X", "gitlab:group/prom", "prometheus"),  # product ID
        ("x", "RedHat", "github:a/b", "rhel"),  # display name via alias
        ("alertmanager", "Alertmanager", "github:prometheus/alertmanager", None),
        ("prometheus", "Prometheus", "endoflife:prometheus", None),  # already preferred
    ],
)
def test_endoflife_alternative(product_id, display_name, source, expected):
    product = SoftwareProductDraft(
        product_id=product_id,
        display_name=display_name,
        purpose="",
        release_source=source,
    )
    ref = s.parse(source, "release")
    assert s.endoflife_alternative(product, ref, NAMES) == expected


def test_endoflife_advisory_mentions_lifecycle_when_missing():
    p = SoftwareProductDraft(
        product_id="prometheus",
        display_name="Prometheus",
        purpose="",
        release_source="github:prometheus/prometheus",
    )
    assert s.endoflife_advisory(p, "prometheus") == (
        "endoflife.date lists 'prometheus': prefer endoflife:prometheus for lifecycle dates "
        "and releases over github:prometheus/prometheus for Prometheus."
    )


ELP = [
    s.EndoflifeProduct("postgresql", "PostgreSQL", ("postgres",)),
    s.EndoflifeProduct("rhel", "Red Hat Enterprise Linux", ("redhat",)),
    s.EndoflifeProduct("amazon-rds-postgresql", "Amazon RDS for PostgreSQL"),
    s.EndoflifeProduct("nginx", "nginx"),
]


@pytest.mark.parametrize(
    ("q", "names"),
    [
        ("postgres", ["postgresql", "amazon-rds-postgresql"]),  # alias exact first
        ("PostgreSQL", ["postgresql", "amazon-rds-postgresql"]),
        ("red hat", ["rhel"]),  # label prefix
        ("Red Hat Enterprise", ["rhel"]),
        ("", []),
        ("zzz", []),
    ],
)
def test_search_endoflife_ranks_exact_then_prefix_then_substring(q, names):
    assert [p.name for p in s.search_endoflife(ELP, q)] == names


def test_describe_sources():
    assert s.describe("endoflife:rhel", "lifecycle") == "endoflife.date (rhel)"
    assert s.describe("helm", "release") == "Helm repository index"
    assert s.describe(None, "release") is None
    assert s.describe("rgs:x", "release") == "rgs:x (invalid)"


def test_check_summary():
    from datetime import UTC, date, datetime

    from tps.schemas.evidence import LifecycleEvidence, ReleaseEvidence

    now = datetime(2026, 1, 1, tzinfo=UTC)
    lc = [
        LifecycleEvidence(
            product_id="p",
            version_line=str(n),
            support_end_date=date(2030, 1, n),
            provider_name="x",
            retrieved_at=now,
        )
        for n in range(1, 9)
    ]
    out = s.check_summary("lifecycle", "endoflife:p", lifecycle_items=lc)
    assert out.ok and out.line_count == 8 and len(out.lines) == s.CHECK_LINES
    assert out.lines[0].support_end_date == date(2030, 1, 1)

    def rel(v, d, pre=False):
        return ReleaseEvidence(
            product_id="p",
            version=v,
            released_on=d,
            prerelease=pre,
            provider_name="x",
            retrieved_at=now,
        )

    rels = [
        rel("1.0", date(2025, 1, 1)),
        rel("2.0-rc1", date(2025, 6, 1), True),
        rel("1.1", None),
    ]
    rels.append(rel("1.2", date(2025, 3, 1)))
    out = s.check_summary("release", "github:a/b", release_items=rels)
    assert out.release_count == 4 and out.newest_releases == ["1.2", "1.0", "1.1"]


def test_artifacthub_source_needs_a_helm_chart():
    ref = s.parse("artifacthub:prometheus-community/kube-prometheus-stack", "release")
    assert ref.key == "prometheus-community/kube-prometheus-stack"
    with pytest.raises(s.InvalidSource):
        s.parse("artifacthub:just-a-chart", "release")
    with pytest.raises(s.InvalidSource):
        s.parse("artifacthub:a/b", "lifecycle")
    blocking, _ = s.problems(draft(release_source="artifacthub:a/b"))
    assert blocking == ["Artifact Hub needs package type Helm chart."]
    assert s.problems(
        draft(release_source="artifacthub:a/b", package_type="helm-chart")
    ) == (
        [],
        [],
    )


def test_normalize_drops_values_that_no_longer_apply():
    entry = ManualLifecycleEntry(version_line="1")
    chart, removed = s.normalize(
        draft(
            package_type="helm-chart",
            lifecycle_source="endoflife:x",
            extended_support_purchased=True,
            manual_lifecycle=[entry],
            release_source="helm",
            chart_repo_url="https://c",
            chart_name="c",
        )
    )
    assert removed == [
        "lifecycle_source",
        "extended_support_purchased",
        "manual_lifecycle",
    ]
    assert chart.lifecycle_source is None and chart.chart_name == "c"
    soft, removed = s.normalize(
        draft(
            chart_repo_url="https://c", chart_name="c", comparison_scope="latest-stable"
        )
    )
    assert removed == ["chart_repo_url", "chart_name", "comparison_scope"]
    assert "Update check" in s.removed_message(removed)
    assert "Chart repository URL" in s.removed_message(removed)
    default, none = s.normalize(draft(comparison_scope="same-line"))
    assert none == [] and default.comparison_scope is None
    assert "comparison_scope" not in default.model_dump()
    kept = draft(lifecycle_source="endoflife:rhel", extended_support_purchased=True)
    assert s.normalize(kept) == (kept, [])
    _, removed = s.normalize(
        draft(lifecycle_source="rgs:x", extended_support_purchased=True)
    )
    assert removed == ["extended_support_purchased"]


@pytest.mark.parametrize(
    ("kw", "url"),
    [
        ({"release_source": "github:o/r"}, "https://github.com/o/r/releases"),
        ({"release_source": "gitlab:g/p"}, "https://gitlab.com/g/p/-/releases"),
        ({"release_source": "anitya:7"}, "https://release-monitoring.org/project/7/"),
        ({"lifecycle_source": "endoflife:rhel"}, "https://endoflife.date/rhel"),
        ({"release_source": "k3s-channels"}, None),
    ],
)
def test_releases_url(kw, url):
    assert s.releases_url(draft(**kw)) == url


def test_provider_options_carry_package_types_and_fills():
    opts = {o.provider: o for o in s.provider_options()}
    assert opts["artifacthub"].package_types == ["helm-chart"]
    assert opts["artifacthub"].fills == ["chart_repo_url", "chart_name"]
    assert opts["anitya"].package_types == ["software"] and opts["anitya"].takes_key
    assert opts["endoflife"].also_release and not opts["github"].also_release


def test_anitya_tracking_and_artifacthub_advisory():
    from tps.schemas.common import EvidenceProvider as P

    projects = [s.AnityaProject(5, "irrd", "https://GitHub.com/irrdnet/irrd.git")]
    assert s.anitya_tracking(projects, P.GITHUB, "irrdnet/irrd") == projects[0]
    assert s.anitya_tracking(projects, P.GITLAB, "irrdnet/irrd") is None
    assert "prefer artifacthub:a/b over helm" in s.artifacthub_advisory(draft(), "a/b")


def test_normalize_drops_old_lines_opt_out_without_a_release_source():
    kept = draft(release_source="anitya:22896", old_lines_maintained=True)
    assert s.normalize(kept) == (kept, [])
    _, removed = s.normalize(draft(old_lines_maintained=True))
    assert removed == ["old_lines_maintained"]
