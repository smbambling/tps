"""Record detail views (D-29): one record with findings, focus, work and context."""

from test_focus import views

from tps.domain import report
from tps.schemas.common import FocusRule as R


def test_platform_detail_lists_hosted_instances_without_inheriting_their_risk():
    d = report.platform_detail(views(), "old-vm")
    assert d is not None
    assert d.platform.platform_id == "old-vm"
    assert [f.product_id for f in d.findings] == ["rhel"]
    assert [s.rule for s in d.focus] == [R.CRITICAL_LIFECYCLE]
    assert [(h.service_id, h.instance_id) for h in d.hosted] == [
        ("irrd", "irrd-sea"),
        ("irrd", "irrd-ams"),
    ]
    assert d.work.ticket_count == 0  # the service's tickets stay with the service


def test_service_detail_has_findings_focus_and_work():
    d = report.service_detail(views(), "irrd")
    assert d is not None
    [f] = d.findings
    assert f.instance_ids == ["irrd-sea", "irrd-ams"]
    assert f.instance_names == ["IRRD-SEA", "IRRD-AMS"]  # shown instead of the IDs
    assert {s.rule for s in d.focus} == {R.CRITICAL_LIFECYCLE, R.JIRA_STRAIN}
    assert d.work.ticket_count == 5
    assert [i.record_id for i in d.work.instances] == ["irrd-sea", "irrd-ams"]


def test_product_detail_and_unknown_ids():
    s = views()
    d = report.product_detail(s, "postgresql")
    assert d is not None
    assert d.product.installation_count == 2  # one per instance
    assert [f.product_id for f in d.findings] == ["postgresql"]
    assert report.platform_detail(s, "nope") is None
    assert report.service_detail(s, "nope") is None
    assert report.product_detail(s, "nope") is None


def test_home_orders_focus_across_platforms_and_services_and_lists_all_findings():
    s = views()
    h = report.home_view(s, team_id=None, focus_all=True)
    assert [(i.item_type, i.item_id) for i in h.where_to_focus] == [
        ("platform", "old-vm"),  # one ordering across both record types
        ("service", "irrd"),
        ("platform", "net-vm"),  # critical_resilience ranks after critical_lifecycle
    ]
    assert [(a.item_type, a.item_id) for a in h.needs_attention] == [
        ("platform", "old-vm"),
        ("service", "irrd"),
    ]
    assert h.platform_rollup.red_count == 1
    net = report.home_view(s, team_id="net", focus_all=True)
    assert [i.item_id for i in net.where_to_focus] == ["net-vm"] and net.needs_attention == []
