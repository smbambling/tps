"""D-67: the catalog's Operating system flag: preview warnings, never a block."""

from report_fixtures import inst, platform, product, snap

from tps.domain import changes, report, sources
from tps.schemas.changesets import ChangeRequest
from tps.schemas.inventory import PlatformDraft, SoftwareProductDraft


def _impacts(items, current_items=None):
    def draft(installations):
        return {
            "platform_id": "a-vm",
            "display_name": "a",
            "category": "vm",
            "platform_model": "layered",
            "installations": installations,
        }

    req = ChangeRequest(
        target_type="platform",
        target_id="a-vm",
        operation="upsert",
        base_revision=1 if current_items is not None else 0,
        payload=draft(items),
    )
    current = (
        PlatformDraft.model_validate(draft(current_items))
        if current_items is not None
        else None
    )
    ctx = changes.ChangeContext(
        product_ids=frozenset({"rhel", "docker"}),
        os_products=frozenset({"rhel"}),
        product_names={"rhel": "RHEL", "docker": "Docker"},
    )
    return {
        i.code: (i.severity, i.affected_ids)
        for i in changes.evaluate(req, current, ctx).preview.impacts
    }


def test_a_marked_os_as_the_os_layer_is_quiet():
    got = _impacts(
        [inst("os", "rhel", "9.4", is_os_layer=True), inst("d", "docker", "26.1")]
    )
    assert "os_layer_not_os" not in got and "os_as_layer" not in got


def test_mismatches_warn_never_block():
    got = _impacts(
        [inst("os", "docker", "26.1", is_os_layer=True), inst("r", "rhel", "9.4")]
    )
    assert got["os_layer_not_os"] == ("warning", ["os"])
    assert got["os_as_layer"] == ("warning", ["r"])


def test_stored_entries_do_not_warn_again():
    stored = [inst("os", "docker", "26.1", is_os_layer=True)]
    assert "os_layer_not_os" not in _impacts(stored, stored)


def test_the_flag_is_for_software_and_reaches_the_software_page():
    chart = SoftwareProductDraft(
        product_id="c",
        display_name="c",
        purpose="x",
        package_type="helm-chart",
        operating_system=True,
    )
    normalized, removed = sources.normalize(chart)
    assert not normalized.operating_system and "operating_system" in removed
    s = snap(
        [platform("a-vm", [inst("os", "rhel", "9.4", is_os_layer=True)])],
        products=[product("rhel", "RHEL", operating_system=True)],
    )
    (row,) = report.software_rows(s, team_id=None)
    assert row.operating_system
