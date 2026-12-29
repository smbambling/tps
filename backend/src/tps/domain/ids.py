"""ID generation from names (SPEC §2.5). IDs never rename Jira components."""

import re
import unicodedata
from collections.abc import Collection

from tps.schemas.common import PackageType, PlatformCategory

INSTANCE_SUFFIX = "instance"

CATEGORY_SUFFIX: dict[PlatformCategory, str | None] = {
    PlatformCategory.PHYSICAL: "physical",
    PlatformCategory.VM: "vm",
    PlatformCategory.CLUSTER: "cluster",
    PlatformCategory.MANAGED: "managed",
    PlatformCategory.APPLIANCE: "appliance",
    PlatformCategory.IMAGE: "image",
    PlatformCategory.LOCAL_HOST: "local",
    PlatformCategory.OTHER: None,
}


def slugify(name: str) -> str:
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-")
    if not slug:
        raise ValueError(f"cannot generate an ID from name {name!r}")
    return slug


def _with_suffix(slug: str, suffix: str | None) -> str:
    if suffix is None or slug == suffix or slug.endswith(f"-{suffix}"):
        return slug
    return f"{slug}-{suffix}"


def unique_id(base: str, existing: Collection[str]) -> str:
    """Append -2, -3, … until the ID is free."""
    if base not in existing:
        return base
    n = 2
    while f"{base}-{n}" in existing:
        n += 1
    return f"{base}-{n}"


def platform_id(name: str, category: PlatformCategory, existing: Collection[str] = ()) -> str:
    return unique_id(_with_suffix(slugify(name), CATEGORY_SUFFIX[category]), existing)


def instance_id(name: str, existing: Collection[str] = ()) -> str:
    return unique_id(_with_suffix(slugify(name), INSTANCE_SUFFIX), existing)


def jira_component(name: str) -> str:
    """Suggested Jira component (SPEC §5): the simple slug of the name, with no category
    suffix and no numbering, since records may share a component."""
    return slugify(name)


def plain_id(name: str, existing: Collection[str] = ()) -> str:
    """Services, software products, teams, profiles."""
    return unique_id(slugify(name), existing)


def product_id(name: str, package_type: PackageType | None, existing: Collection[str] = ()) -> str:
    """A catalog product's ID; a container image's ends in `-image` (`postgresql-image`), so
    an image may share its name with the software inside it (D-65 note)."""
    suffix = "image" if package_type == PackageType.IMAGE else None
    return unique_id(_with_suffix(slugify(name), suffix), existing)
