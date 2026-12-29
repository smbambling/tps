"""D-73: services run catalog builds, pure.

A software set names the image it runs and a default build (`ComponentProfile.image`); an
instance may record its own build of that image (`ServiceInstance.build_tag`), which wins.
An instance's software is its build's contents, through the base chain: each an ordinary
installation with its own evidence, under one reference row naming the build, so the
service page, findings and counts read it as they read a container image (D-68).

Installation IDs come from the build (`build:arin-irrd4-image:2026.12.1/irrd`), so instances
on one build share them and count once per software set, while instances on different
builds count apart.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field

from tps.domain import builds, chart_builds
from tps.domain.builds import Catalog, Key, Origin
from tps.schemas.common import EvidenceValidity, ImageSource, PlatformCategory
from tps.schemas.inventory import (
    BaseImageRef,
    ComponentProfile,
    ServiceDraft,
    ServiceInstance,
    SoftwareInstallation,
)

REF_PREFIX = "build:"
LOCAL_HOST_NOTE = (
    "A Local host is a workstation or CI runner: it needs no operating system or "
    "orchestration layer recorded."
)


def is_local_host(category: str | PlatformCategory) -> bool:
    """D-73: never flagged for a missing OS or orchestration layer."""
    return category == PlatformCategory.LOCAL_HOST


def instance_build(profile: ComponentProfile | None, instance: ServiceInstance) -> Key | None:
    """The build an instance runs: its own tag of the set's image, else the set's default."""
    if profile is None or profile.image is None:
        return None
    tag = (instance.build_tag or "").strip() or profile.image.tag.strip()
    return (profile.image.product_id, tag)


def ref_id(k: Key) -> str:
    return f"{REF_PREFIX}{k[0]}:{k[1]}"


def is_build_row(installation_id: str) -> bool:
    return installation_id.startswith(REF_PREFIX)


@dataclass(frozen=True)
class Expanded:
    """A build as installations: the reference row first, then its full contents. `origins`:
    each content's installation ID → (from the base or added, the build that records it)."""

    items: list[SoftwareInstallation] = field(default_factory=list[SoftwareInstallation])
    origins: Mapping[str, tuple[Origin, Key]] = field(default_factory=dict[str, tuple[Origin, Key]])
    problem: str | None = None


def expand(
    k: Key,
    cat: Catalog,
    names: Mapping[str, str] | None = None,
    *,
    rid: str | None = None,
    validity: EvidenceValidity | None = None,
) -> Expanded:
    """`rid`: the reference row's ID (M56: a chart's build row keeps its own installation
    ID); `validity`: given to every content (a stale chart build's contents are Gray)."""
    build = cat.builds.get(k)
    if build is None:
        return Expanded(problem=f"{builds.shown(k, names)} is not a build in the catalog.")
    c = builds.chain(k, cat)
    problem = None
    if c.missing is not None:
        problem = f"Its base {builds.shown(c.missing, names)} is not in the catalog."
    elif c.cycle is not None:
        problem = f"Its base chain loops back to {builds.shown(c.cycle, names)}."
    rid = rid or ref_id(k)
    items = [
        SoftwareInstallation(
            installation_id=rid,
            product_id=k[0],
            base_image=BaseImageRef(tag=k[1], digest=build.digest),
        )
    ]
    origins: dict[str, tuple[Origin, Key]] = {}
    taken: set[str] = set()
    for x in builds.contents(k, cat):
        iid = base = f"{rid}/{x.product_id}"
        n = 2
        while iid in taken:
            iid, n = f"{base}-{n}", n + 1
        taken.add(iid)
        items.append(
            SoftwareInstallation(
                installation_id=iid,
                product_id=x.product_id,
                recorded_version=x.version,
                provenance=x.provenance,
                is_os_layer=x.distro,
                owner_image_installation_id=rid,
                evidence_validity=validity or EvidenceValidity.UNVERIFIED,
            )
        )
        origins[iid] = (x.origin, x.build)
    return Expanded(items, origins, problem)


def custom_images(cat: Catalog) -> frozenset[str]:
    return frozenset(pid for pid, s in cat.sources.items() if s == ImageSource.CUSTOM)


# --- Preview rules for a service draft ---


@dataclass(frozen=True)
class Problem:
    code: str
    message: str
    affected: tuple[str, ...] = ()
    blocking: bool = True


def problems(
    draft: ServiceDraft,
    cat: Catalog,
    names: Mapping[str, str],
    product_names: Mapping[str, str],
) -> list[Problem]:
    """A set's image must be a catalog build (blocking); an instance's own build needs the
    set to name an image and must be one of its builds (blocking); a set runs one image, so
    it can't also hold a typed container image row (blocking); an instance on an older build
    than its set's default, and a product both inside the build and listed beside it
    (warnings)."""
    out: list[Problem] = []
    profiles = {p.profile_id: p for p in draft.component_profiles}
    for p in draft.component_profiles:
        if p.image is None:
            continue
        k = builds.key(p.image)
        if cat.source(k[0]) is None:
            out.append(
                Problem(
                    "build_not_image",
                    f'Software set "{p.display_name}" names {k[0]}, which is not a container '
                    "image in the catalog.",
                    (p.profile_id,),
                )
            )
            continue
        if k not in cat.builds:
            out.append(
                Problem(
                    "build_not_in_catalog",
                    f"{builds.shown(k, names)} is not a build in the catalog. Add it on the "
                    "image's Builds in the Catalog first.",
                    (p.profile_id,),
                )
            )
        if any(i.base_image is not None for i in p.installations):
            out.append(
                Problem(
                    "set_two_images",
                    f'Software set "{p.display_name}" runs {builds.shown(k, names)}; a running '
                    "container has one image, so remove its typed container image.",
                    (p.profile_id,),
                )
            )
        inside = {x.product_id for x in builds.contents(k, cat)}
        beside = [
            i
            for i in p.installations
            if i.base_image is None
            and i.owner_image_installation_id is None
            and i.owner_chart_installation_id is None
            and i.product_id in inside
        ]
        if beside:
            which = ", ".join(
                dict.fromkeys(product_names.get(i.product_id, i.product_id) for i in beside)
            )
            out.append(
                Problem(
                    "build_content_listed_beside",
                    f"{which} is inside {builds.shown(k, names)} and also listed beside it, so "
                    "it counts twice. Remove the plain row: the build replaces it.",
                    tuple(i.installation_id for i in beside),
                    blocking=False,
                )
            )
    out += _chart_problems(draft, cat, names, product_names)
    older: list[tuple[str, str]] = []  # (instance ID, sentence)
    for inst in draft.instances:
        tag = (inst.build_tag or "").strip()
        if not tag:
            continue
        p = profiles.get(inst.component_profile_id)
        if p is None:
            continue
        if p.image is None:
            out.append(
                Problem(
                    "instance_build_no_image",
                    f"{inst.display_name} records build {tag}, but its software set names no "
                    "container image. Choose the image first.",
                    (inst.instance_id,),
                )
            )
            continue
        k = (p.image.product_id, tag)
        if cat.source(k[0]) is not None and k not in cat.builds:
            out.append(
                Problem(
                    "build_not_in_catalog",
                    f"{builds.shown(k, names)} ({inst.display_name}) is not a build in the "
                    "catalog. Add it on the image's Builds in the Catalog first.",
                    (inst.instance_id,),
                )
            )
            continue
        default = builds.key(p.image)
        if k == default or default not in cat.builds or k not in cat.builds:
            continue
        a = builds.BuildFacts(default[1], cat.builds[default].build_date)
        b = builds.BuildFacts(tag, cat.builds[k].build_date)
        if builds.newer(a, b) is True:
            older.append(
                (
                    inst.instance_id,
                    f"{inst.display_name} runs {tag}, older than its set's {default[1]}",
                )
            )
    if older:
        out.append(
            Problem(
                "instance_older_build",
                f"{'; '.join(m for _, m in older)}. Confirm each still runs that build.",
                tuple(i for i, _ in older),
                blocking=False,
            )
        )
    return out


def _chart_problems(
    draft: ServiceDraft,
    cat: Catalog,
    names: Mapping[str, str],
    product_names: Mapping[str, str],
) -> list[Problem]:
    """M56: a chart's build must be a catalog build (blocking); a product both inside a
    chart's build and owned by the chart as a plain row counts twice (warning)."""
    out: list[Problem] = []
    missing: list[str] = []
    missing_ids: list[str] = []
    for p in draft.component_profiles:
        owned: dict[str, list[SoftwareInstallation]] = {}
        for i in p.installations:
            if i.owner_chart_installation_id is not None:
                owned.setdefault(i.owner_chart_installation_id, []).append(i)
        for rows in owned.values():
            inside: set[str] = set()
            for i in rows:
                if not chart_builds.is_build_row(i, cat.sources):
                    continue
                k = chart_builds.key(i)
                if k not in cat.builds:
                    missing.append(
                        builds.shown(k, names) if k[1] else f"{names.get(k[0], k[0])} (no build)"
                    )
                    missing_ids.append(i.installation_id)
                    continue
                inside |= {x.product_id for x in builds.contents(k, cat)}
            beside = [
                i
                for i in rows
                if not chart_builds.is_build_row(i, cat.sources) and i.product_id in inside
            ]
            if beside:
                which = ", ".join(
                    dict.fromkeys(product_names.get(i.product_id, i.product_id) for i in beside)
                )
                out.append(
                    Problem(
                        "chart_build_content_beside",
                        f"{which} is inside a build the chart deploys and also one of its "
                        "components, so it counts twice. Remove the plain component: the build "
                        "replaces it.",
                        tuple(i.installation_id for i in beside),
                        blocking=False,
                    )
                )
    if missing:
        out.append(
            Problem(
                "chart_build_not_in_catalog",
                f"{', '.join(missing)} is not a build in the catalog. Add it on the image's "
                "Builds in the Catalog first, or pick one of its builds.",
                tuple(missing_ids),
            )
        )
    return out
