import pytest

from tps.domain import jira
from tps.schemas.common import JiraWorkType as W
from tps.schemas.evidence import JiraTicket
from tps.schemas.jira import JiraCsvParse

CMAP = jira.ComponentMap(
    services={"irrd": "irrd", "dns": "dns"},
    platforms={
        "irrd-sea-vm": "irrd-sea-vm",
        "irrd-iad-vm": "irrd-iad-vm",
        "shared-k8s": "shared-k8s",
    },
    instances=[
        jira.InstanceRef("irrd-sea-instance", "irrd", "irrd-sea-vm"),
        jira.InstanceRef("irrd-iad-instance", "irrd", "irrd-iad-vm"),
        jira.InstanceRef("dns-a-instance", "dns", "shared-k8s"),
        jira.InstanceRef("dns-b-instance", "dns", "shared-k8s"),
    ],
)


def t(key, comps, work=W.MAINTENANCE, assignee=None, impl=(), drivers=()):
    return JiraTicket(
        key=key,
        components=list(comps),
        work_type=work,
        assignee=assignee,
        implementors=list(impl),
        drivers=list(drivers),
    )


@pytest.mark.parametrize(
    ("comps", "services", "platforms", "instances", "shared"),
    [
        (
            ["irrd", "irrd-sea-vm"],
            {"irrd"},
            {"irrd-sea-vm"},
            {"irrd-sea-instance"},
            set(),
        ),
        (["irrd"], {"irrd"}, set(), set(), {"irrd"}),
        (
            ["IRRD ", "Irrd-Iad-VM"],
            {"irrd"},
            {"irrd-iad-vm"},
            {"irrd-iad-instance"},
            set(),
        ),
        (["irrd-sea-vm"], set(), {"irrd-sea-vm"}, set(), set()),
        # Two dns instances on the same platform: ambiguous, stays shared.
        (["dns", "shared-k8s"], {"dns"}, {"shared-k8s"}, set(), {"dns"}),
        (["unknown"], set(), set(), set(), set()),
    ],
)
def test_attribute(comps, services, platforms, instances, shared):
    a = jira.attribute(t("OPS-1", comps), CMAP)
    assert (a.service_ids, a.platform_ids, a.instance_ids, a.shared_service_ids) == (
        services,
        platforms,
        instances,
        shared,
    )


def test_participants_deduped_per_ticket():
    ticket = t("OPS-1", [], assignee="Ana", impl=["Ana", " Bo ", ""])
    assert jira.participants(ticket) == {"Ana", "Bo"}


def test_dedupe_last_import_wins():
    tickets = [t("OPS-1", ["irrd"], W.FEATURE), t("ops-1", ["irrd"], W.UNPLANNED)]
    (only,) = jira.dedupe_tickets(tickets)
    assert only.work_type == W.UNPLANNED


def test_unattributable_keys():
    assert jira.unattributable_keys(
        [t("OPS-1", ["nope"]), t("OPS-2", ["irrd"])], CMAP
    ) == ["OPS-1"]


def test_summarize_no_double_counting():
    tickets = [
        t("OPS-1", ["irrd", "irrd-sea-vm"], W.MAINTENANCE, "Ana", ["Bo"], ["Upgrade"]),
        t("OPS-2", ["irrd"], W.UNPLANNED, "Ana", drivers=["Incident", "Incident"]),
        t("OPS-3", ["irrd", "irrd-iad-vm"], W.FEATURE, "Cy"),
        t(
            "OPS-1", ["irrd", "irrd-sea-vm"], W.MAINTENANCE, "Ana", ["Bo"], ["Upgrade"]
        ),  # re-import
        t("OPS-4", ["irrd-sea-vm"], None, impl=["Bo"]),
    ]
    s = jira.summarize(tickets, CMAP)

    svc = s[("service", "irrd")]
    assert svc.ticket_count == 3
    assert (svc.feature_count, svc.maintenance_count, svc.unplanned_count) == (1, 1, 1)
    assert svc.shared_ticket_count == 1
    assert svc.participants == ["Ana", "Bo", "Cy"]
    assert svc.participant_count == 3
    assert svc.driver_counts == {"Incident": 1, "Upgrade": 1}

    sea = s[("instance", "irrd-sea-instance")]
    assert sea.ticket_count == 1 and sea.participants == ["Ana", "Bo"]
    iad = s[("instance", "irrd-iad-instance")]
    assert iad.ticket_count == 1
    # Shared ticket OPS-2 is not handed to every instance.
    assert (
        sea.ticket_count + iad.ticket_count + svc.shared_ticket_count
        == svc.ticket_count
    )

    plat = s[("platform", "irrd-sea-vm")]
    assert plat.ticket_count == 2 and plat.unspecified_count == 1
    assert plat.participants == ["Ana", "Bo"]


# --- Import report and Drivers list (D-26) ---


def test_import_report_counts_new_updated_unchanged_and_unattributed():
    old_same = t("OPS-1", ["irrd"])
    old_changed = t("OPS-2", ["irrd"])
    parsed = JiraCsvParse(
        row_count=4,
        tickets=[
            old_same,
            t("OPS-2", ["irrd", "irrd-sea-vm"]),
            t("OPS-3", ["nothing"], drivers=["security", "Snacks"]),
            t("OPS-4", []),
        ],
    )
    report = jira.import_report(
        files=[("q1.csv", parsed)],
        existing={"OPS-1": old_same, "OPS-2": old_changed},
        cmap=CMAP,
        drivers=jira.DEFAULT_DRIVERS,
    )
    assert (report.new_count, report.updated_count, report.unchanged_count) == (2, 1, 1)
    assert [(u.key, u.reason) for u in report.unattributed] == [
        ("OPS-3", "no_matching_component"),
        ("OPS-4", "no_components"),
    ]
    assert [(d.value, d.ticket_count) for d in report.unknown_drivers] == [
        ("Snacks", 1)
    ]
    assert report.can_import


def test_import_report_combines_files_and_names_errors_per_file():
    """D-50: several files, one preview; a ticket in two files counts once (the last wins)."""
    q1 = JiraCsvParse(row_count=2, tickets=[t("OPS-1", ["irrd"]), t("OPS-2", ["irrd"])])
    q2 = JiraCsvParse(row_count=1, tickets=[t("OPS-2", ["irrd", "irrd-sea-vm"])])
    bad = JiraCsvParse(file_errors=["Missing column: Component/s."])
    report = jira.import_report(
        files=[("q1.csv", q1), ("q2.csv", q2)],
        existing={},
        cmap=CMAP,
        drivers=jira.DEFAULT_DRIVERS,
    )
    assert (report.row_count, report.ticket_count, report.new_count) == (3, 2, 2)
    assert [(f.filename, f.ticket_count) for f in report.files] == [
        ("q1.csv", 2),
        ("q2.csv", 1),
    ]
    assert report.can_import
    blocked = jira.import_report(
        files=[("q1.csv", q1), ("x.csv", bad)], existing={}, cmap=CMAP, drivers=()
    )
    assert [f.file_errors for f in blocked.files] == [
        [],
        ["Missing column: Component/s."],
    ]
    assert not blocked.can_import


def test_stored_single_file_report_still_reads():
    """Imports stored before D-50 kept one file's fields at the top level."""
    from tps.schemas.jira import JiraImportReport

    old = {
        "filename": "q1.csv",
        "row_count": 3,
        "ticket_count": 3,
        "new_count": 3,
        "file_errors": [],
        "issues": [{"row": 2, "severity": "warning", "message": "x"}],
        "unattributed": [],
        "unknown_drivers": [],
    }
    r = JiraImportReport.model_validate(old)
    assert [(f.filename, len(f.issues)) for f in r.files] == [("q1.csv", 1)]


def test_drivers_preview_warns_and_blocks_duplicates():
    tickets = [
        t("OPS-1", ["irrd"], drivers=["Security"]),
        t("OPS-2", ["irrd"], drivers=["Odd"]),
    ]
    p = jira.drivers_preview(
        current=["Security", "Incident"],
        proposed=["Incident", " New  value ", "", "incident"],
        base_revision=0,
        tickets=tickets,
    )
    codes = {i.code: i for i in p.impacts}
    assert codes["duplicate_driver"].severity == "blocking"
    assert codes["driver_in_use"].affected_ids == ["Security"]
    assert "Odd (1)" in codes["unknown_driver_values"].affected_ids
    assert p.diffs[0].new_value == ["Incident", "New value", "incident"]
