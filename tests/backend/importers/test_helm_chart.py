import pytest

from helm_archive import chart, sample_chart, tgz
from tps.importers import helm_chart
from tps.schemas.common import VersionProvenance as V


def _flat(c):
    yield c
    for s in c.subcharts:
        yield from _flat(s)


def test_reads_root_and_packaged_subcharts_with_alias_and_condition():
    root = helm_chart.read_chart(sample_chart())
    assert (root.name, root.version, root.app_version) == ("irrd", "2.1.0", "4.4.2")
    assert {(i.path, i.repository, i.tag) for i in root.images} == {
        ("image", "ghcr.io/irrd/irrd", "4.4.2"),
        ("sidecar.image", "nginx", "1.25.3"),
    }
    subs = {s.name: s for s in root.subcharts}
    pg, redis = subs["postgresql"], subs["redis"]
    assert pg.enabled and pg.app_version == "16.2.0"
    assert pg.images[0].repository == "docker.io/bitnami/postgresql"
    assert redis.alias == "cache" and redis.enabled is False


def test_imported_values_override_defaults_and_subchart_scopes():
    override = helm_chart.load_values(
        "image:\n  tag: 4.4.3\npostgresql:\n  image:\n    tag: 16.3.0\ncache:\n  enabled: true\n"
    )
    root = helm_chart.read_chart(sample_chart(), override)
    by_path = {(c.path, i.path): i for c in _flat(root) for i in c.images}
    assert by_path[("", "image")].tag == "4.4.3"
    assert by_path[("", "image")].provenance == V.HELM_VALUES
    assert by_path[("", "sidecar.image")].provenance == V.CHART_DEFAULT
    pg = by_path[("charts/postgresql-15.5.0", "image")]
    assert (pg.tag, pg.provenance) == ("16.3.0", V.HELM_VALUES)
    assert {s.name: s.enabled for s in root.subcharts}["redis"] is True


def test_unpacked_subchart_directories_and_v1_requirements():
    data = tgz(
        {
            "app/Chart.yaml": "apiVersion: v1\nname: app\nversion: 1.0.0\n",
            "app/requirements.yaml": "dependencies:\n- name: lib\n  condition: lib.enabled\n",
            "app/values.yaml": "lib:\n  enabled: false\n",
            "app/charts/lib/Chart.yaml": "name: lib\nversion: 0.1.0\nappVersion: '2.0'\n",
        }
    )
    root = helm_chart.read_chart(data)
    (lib,) = root.subcharts
    assert (lib.name, lib.app_version, lib.enabled) == ("lib", "2.0", False)


def test_manifest_images():
    images = helm_chart.manifest_images(
        """
apiVersion: apps/v1
kind: Deployment
metadata: {name: web}
spec:
  template:
    spec:
      initContainers: [{name: init, image: "busybox:1.36"}]
      containers: [{name: app, image: "registry:5000/org/app:3.1@sha256:abc"}]
---
kind: CronJob
metadata: {name: nightly}
spec:
  jobTemplate:
    spec:
      template:
        spec:
          containers: [{name: job, image: postgres}]
"""
    )
    assert [(i.path, i.repository, i.tag) for i in images] == [
        ("Deployment/web/init", "busybox", "1.36"),
        ("Deployment/web/app", "registry:5000/org/app", "3.1"),
        ("CronJob/nightly/job", "postgres", None),
    ]
    assert images[1].digest == "sha256:abc"
    assert {i.provenance for i in images} == {V.HELM_MANIFEST}


@pytest.mark.parametrize("data", [b"not a tarball", tgz({"x/README": "hi"})])
def test_unreadable_archives(data):
    with pytest.raises(helm_chart.ChartReadError):
        helm_chart.read_chart(data)


def test_bad_values_document():
    with pytest.raises(helm_chart.ChartReadError):
        helm_chart.load_values("- a list")


def test_templates_are_never_read():
    root = helm_chart.read_chart(chart("x", "1.0.0", None, {}))
    assert root.images == [] and root.subcharts == []
