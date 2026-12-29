import pytest

from tps.domain import ids
from tps.schemas.common import PackageType
from tps.schemas.common import PlatformCategory as PC


@pytest.mark.parametrize(
    ("name", "category", "expected"),
    [
        ("IRRD SEA", PC.VM, "irrd-sea-vm"),
        ("IRRD IAD", PC.CLUSTER, "irrd-iad-cluster"),
        ("Edge Router 1", PC.PHYSICAL, "edge-router-1-physical"),
        ("Cloud SQL", PC.MANAGED, "cloud-sql-managed"),
        ("F5 Pair", PC.APPLIANCE, "f5-pair-appliance"),
        ("ops age", PC.IMAGE, "ops-age-image"),
        ("External DNS", PC.OTHER, "external-dns"),
        ("routing-sea-vm", PC.VM, "routing-sea-vm"),  # suffix not doubled
        ("  Café  Ünïcode!! ", PC.VM, "cafe-unicode-vm"),
    ],
)
def test_platform_id(name, category, expected):
    assert ids.platform_id(name, category) == expected


def test_instance_id():
    assert ids.instance_id("IRRD IAD") == "irrd-iad-instance"
    assert ids.instance_id("irrd-iad-instance") == "irrd-iad-instance"


def test_plain_id():
    assert ids.plain_id("PostgreSQL") == "postgresql"


def test_jira_component_is_simple_slug():
    assert ids.jira_component("SEA OKD Primary") == "sea-okd-primary"
    assert ids.jira_component("IRRD") == "irrd"


def test_collisions_get_numbered():
    existing = {"irrd-sea-vm", "irrd-sea-vm-2"}
    assert ids.platform_id("IRRD SEA", PC.VM, existing) == "irrd-sea-vm-3"


def test_empty_name_rejected():
    with pytest.raises(ValueError):
        ids.plain_id("!!!")


def test_product_id_suffixes_container_images() -> None:
    assert ids.product_id("PostgreSQL", PackageType.IMAGE, {"postgresql"}) == "postgresql-image"
    assert ids.product_id("postgres image", PackageType.IMAGE) == "postgres-image"
    assert ids.product_id("PostgreSQL", PackageType.SOFTWARE, {"postgresql"}) == "postgresql-2"
    assert ids.product_id("PostgreSQL", None) == "postgresql"
