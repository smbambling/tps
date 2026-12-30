"""D-76 (M61): the chart components on services become the chart's catalog versions."""

from tps.auth import get_current_user
from tps.db.models import ServiceRow
from tps.maintenance import chart_versions
from tps.schemas.inventory import ServiceDraft
from tps.services import inventory


def _image(pid: str, repo: str, *tags: str) -> dict:
    return {
        "product_id": pid,
        "display_name": pid,
        "purpose": "",
        "package_type": "image",
        "image_repository": repo,
        "builds": [{"tag": t} for t in tags],
    }


def _legacy(db, sid: str, owned: list[tuple[str, str]]) -> None:
    """A service as stored before M61: its chart owns installations (written directly, as
    the preview now blocks them)."""
    draft = ServiceDraft.model_validate(
        {
            "service_id": sid,
            "display_name": sid,
            "component_profiles": [
                {
                    "profile_id": f"{sid}-set",
                    "display_name": "Set",
                    "installations": [
                        {
                            "installation_id": pid,
                            "product_id": pid,
                            "recorded_version": tag,
                            "provenance": "chart-default",
                            "owner_chart_installation_id": f"{sid}-kps",
                        }
                        for pid, tag in owned
                    ],
                    "chart_installations": [
                        {
                            "chart_installation_id": f"{sid}-kps",
                            "product_id": "kps",
                            "chart_version": "58.6.1",
                            "release_name": f"{sid}-kps",
                            "namespace": "monitoring",
                        }
                    ],
                }
            ],
            "instances": [
                {
                    "instance_id": f"{sid}-i",
                    "display_name": sid,
                    "hosting_platform_id": "edge-vm",
                    "component_profile_id": f"{sid}-set",
                }
            ],
        }
    )
    row = ServiceRow()
    inventory.write_draft(row, draft, get_current_user())
    inventory.stamp(row, get_current_user(), created=True)
    db.add(row)
    db.flush()


def _catalog(save):
    save(
        "software_product",
        "prometheus",
        {"product_id": "prometheus", "display_name": "P", "purpose": ""},
    )
    save(
        "software_product",
        "prom-image",
        _image("prom-image", "quay.io/prometheus/prometheus", "v2.52.0", "v2.53.0"),
    )
    for pid, extra in (("kps", {"release_source": "artifacthub:p/kps"}), ("rrdp", {})):
        save(
            "software_product",
            pid,
            {
                "product_id": pid,
                "display_name": pid,
                "purpose": "",
                "package_type": "helm-chart",
                **extra,
            },
        )
    save(
        "platform",
        "edge-vm",
        {
            "platform_id": "edge-vm",
            "display_name": "Edge",
            "category": "vm",
            "platform_model": "layered",
        },
    )


def test_versions_come_from_the_first_service_and_differences_become_overrides(
    db, save
):
    _catalog(save)
    _legacy(db, "a", [("prom-image", "v2.52.0")])
    _legacy(db, "b", [("prom-image", "v2.53.0")])
    p = chart_versions.plan(db)
    assert not p.stops
    kps = next(d for d in p.products if d.product_id == "kps")
    (v,) = kps.chart_versions
    assert (v.version, [(i.name, i.build.tag) for i in v.images]) == (
        "58.6.1",
        [("prometheus", "v2.52.0")],
    )
    assert kps.image_source == "external"
    assert (
        next(d for d in p.products if d.product_id == "rrdp").image_source == "custom"
    )
    assert chart_versions.apply(db, p, get_current_user()) == []
    a, b = (inventory.get_record(db, "service", s) for s in ("a", "b"))
    assert not a.component_profiles[0].installations
    assert a.component_profiles[0].chart_installations[0].image_builds == {}
    own = b.component_profiles[0].chart_installations[0].image_builds
    assert {k: o.tag for k, o in own.items()} == {"prometheus": "v2.53.0"}
    assert b.meta.updated_by == get_current_user().id
    again = chart_versions.plan(db)
    assert not again.products and not again.services  # a second run changes nothing


def test_plain_software_under_a_chart_stops_the_run(db, save):
    _catalog(save)
    _legacy(db, "a", [("prometheus", "2.52.0")])
    p = chart_versions.plan(db)
    (stop,) = p.stops
    assert "has P as software" in stop
