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
    assert s.problems(draft(lifecycle_source="endoflife:rhel", release_source="")) == ([], [])
    blocking, _ = s.problems(draft(lifecycle_source="bogus"))
    assert blocking and "Unknown evidence provider" in blocking[0]
    _, advisory = s.problems(draft(lifecycle_source="manual"))
    assert advisory == ["Lifecycle source is Manual but no manual entries are recorded."]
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
    _, advisory = s.problems(draft(extended_support_purchased=True))
    assert advisory == ["Extended support dates come only from endoflife.date."]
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
        ("prom", "Prom", "github:prometheus/prometheus", "prometheus"),  # repository name
        ("prometheus", "X", "gitlab:group/prom", "prometheus"),  # product ID
        ("x", "RedHat", "github:a/b", "rhel"),  # display name via alias
        ("alertmanager", "Alertmanager", "github:prometheus/alertmanager", None),
        ("prometheus", "Prometheus", "endoflife:prometheus", None),  # already preferred
    ],
)
def test_endoflife_alternative(product_id, display_name, source, expected):
    product = SoftwareProductDraft(
        product_id=product_id, display_name=display_name, purpose="", release_source=source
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
