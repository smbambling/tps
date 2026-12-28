"""Record detail views (D-29): one record with findings, focus, work and context."""

from test_focus import views

from tps.domain import priorities, report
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


def test_home_orders_focus_across_platforms_and_services():
    s = views()
    h = expanded(s, team_id=None, focus_all=True)
    assert [(i.item_type, i.item_id) for g in h.focus_groups for i in g.rows] == [
        ("platform", "old-vm"),  # one ordering across both record types
        ("service", "irrd"),
        ("platform", "net-vm"),  # critical_resilience ranks after critical_lifecycle
    ]
    net = expanded(s, team_id="net", focus_all=True)
    assert [i.item_id for g in net.focus_groups for i in g.rows] == ["net-vm"]


def test_service_detail_obom_lists_hosts_without_counting_them():
    """D-50: host platforms and their software are listed, never counted for the service."""
    s = views()
    d = report.service_detail(s, "irrd")
    assert d is not None
    [host] = d.hosts  # both instances run on old-vm: listed once
    assert host.platform_id == "old-vm"
    assert "rhel" in {i.product_id for i in host.installations}
    # The host's EOL RHEL is in none of the service's findings, focus or rollups.
    assert "rhel" not in {f.product_id for f in d.findings}
    assert all(
        "rhel" not in {i.product_id for i in inst.installations} for inst in d.service.instances
    )
    focus_facts = [f for sug in d.focus for f in sug.findings]
    assert all(f.product_id != "rhel" for f in focus_facts)
    assert d.service == next(x for x in s.services if x.service_id == "irrd")


def expanded(s, **kw):
    """Priorities' Where to focus with "Show all" on: every record, paged at 10 (D-53)."""
    return priorities.priorities_view(s, focus_expanded=True, **kw)
