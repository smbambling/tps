"""D-73, D-74: services run catalog builds, pure.

A software set runs containers (`ComponentProfile.containers`), each a name and its image's
default build; an instance may record its own build of any of them
(`ServiceInstance.container_builds`, container name → tag), which wins. Each container's
software is its build's contents, through the base chain: each an ordinary installation
with its own evidence, under one reference row naming the build, so the service page,
findings and counts read it as one reference row over its contents.

Installation IDs come from the container and its build
(`build:irrd:arin-irrd4-image:2026.12.1/irrd`), so instances on one build share them and
count once per software set, instances on different builds count apart, and two containers
of one image and tag stay apart.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from tps.domain import builds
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


# D-74: Compose's `container_name` form.
CONTAINER_NAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]+")


def container_name_for(repository: str | None, product_id: str) -> str:
    """A container name after its image (`docker.io/library/postgres` → `postgres`), in
    Compose's form; used when a set's one image becomes its one container (M59)."""
    name = (repository or product_id).rstrip("/").rsplit("/", 1)[-1]
    name = re.sub(r"[^a-zA-Z0-9_.-]+", "-", name).lstrip("_.-")
    return name if CONTAINER_NAME.fullmatch(name) else f"{name or 'container'}-1"


@dataclass(frozen=True)
class Running:
    """A container an instance runs and the build it runs: its own, or the set's default."""

    container: str
    key: Key
    own: bool


def instance_builds(
    profile: ComponentProfile | None, instance: ServiceInstance, cat: Catalog
) -> list[Running]:
    """Each container of the instance's set, in the set's order, with the build it runs. An
    instance's own build is a tag (D-86: `tag@digest` picks one copy of a repeated tag; a bare
    tag, the copy listed first)."""
    if profile is None:
        return []
    out: list[Running] = []
    for c in profile.containers:
        own = (instance.container_builds.get(c.name) or "").strip()
        k = cat.at_text(c.image.product_id, own) if own else cat.resolve(c.image)
        out.append(Running(c.name, k, bool(own)))
    return out


def _ident(k: Key) -> str:
    return f"{k[0]}:{k[1]}@{k.digest}" if k.digest else f"{k[0]}:{k[1]}"


def software_group(profile_id: str, running: Sequence[Running]) -> str:
    """D-74: instances of one set group only when they run the same builds."""
    return "|".join([profile_id, *(f"{r.container}={_ident(r.key)}" for r in running)])


def ref_id(container: str, k: Key) -> str:
    return f"{REF_PREFIX}{container}:{_ident(k)}"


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
    rid: str,
    validity: EvidenceValidity | None = None,
) -> Expanded:
    """`rid`: the reference row's ID (`ref_id` for a set's container; M56: a chart's build
    row keeps its own installation ID); `validity`: given to every content (a stale chart
    build's contents are Gray)."""
    build = cat.builds.get(k)
    if build is None:
        return Expanded(problem=f"{builds.shown(k, names)} is not a build in the catalog.")
    c = builds.chain(k, cat)
    problem = None
    if c.missing is not None:
        problem = f"Its base {builds.shown(c.missing, names)} is not in the catalog."
    elif c.cycle is not None:
        problem = f"Its base chain loops back to {builds.shown(c.cycle, names)}."
    items = [
        SoftwareInstallation(
            installation_id=rid,
            product_id=k[0],
            base_image=BaseImageRef(tag=k.tag, digest=build.digest, tag_repeated=bool(k.digest)),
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
    """Per software set (D-74): each container named once and in Compose's form, its image
    a catalog image and its default build one of its builds (blocking). Per instance: an own
    build only for a container the set runs, and one of that image's builds (blocking); an
    own build older than the set's default, and a product both inside a container's build
    and listed beside it (warnings)."""
    out: list[Problem] = []
    profiles = {p.profile_id: p for p in draft.component_profiles}
    for p in draft.component_profiles:
        out += _container_problems(p, cat, names, product_names)
    older: list[tuple[str, str]] = []  # (instance ID, sentence)
    unknown: list[tuple[str, str]] = []
    for inst in draft.instances:
        p = profiles.get(inst.component_profile_id)
        if p is None:
            continue
        defaults = {c.name: c.image for c in p.containers}
        for name, raw in inst.container_builds.items():
            tag = raw.strip()
            if not tag:
                continue
            image = defaults.get(name)
            if image is None:
                unknown.append(
                    (inst.instance_id, f"{inst.display_name} records build {tag} for {name}")
                )
                continue
            k = cat.at_text(image.product_id, tag)
            if cat.source(k[0]) is not None and k not in cat.builds:
                out.append(
                    Problem(
                        "build_not_in_catalog",
                        f"{builds.shown(k, names)} ({inst.display_name}, {name}) is not a build "
                        "in the catalog. Add it on the image's Builds in the Catalog first.",
                        (inst.instance_id,),
                    )
                )
                continue
            default = cat.resolve(image)
            if k == default or default not in cat.builds or k not in cat.builds:
                continue
            a = builds.BuildFacts(default[1], cat.builds[default].build_date)
            b = builds.BuildFacts(k.tag, cat.builds[k].build_date)
            if builds.newer(a, b) is True:
                older.append(
                    (
                        inst.instance_id,
                        f"{inst.display_name} runs {name} on {builds.label(k)}, older than its "
                        f"set's {builds.label(default)}",
                    )
                )
    if unknown:
        out.append(
            Problem(
                "instance_build_unknown_container",
                f"{'; '.join(m for _, m in unknown)}, but its software set runs no container "
                "by that name. Add the container first, or choose the default build.",
                tuple(dict.fromkeys(i for i, _ in unknown)),
            )
        )
    if older:
        out.append(
            Problem(
                "instance_older_build",
                f"{'; '.join(m for _, m in older)}. Confirm each still runs that build.",
                tuple(dict.fromkeys(i for i, _ in older)),
                blocking=False,
            )
        )
    return out


def _container_problems(
    p: ComponentProfile,
    cat: Catalog,
    names: Mapping[str, str],
    product_names: Mapping[str, str],
) -> list[Problem]:
    out: list[Problem] = []
    seen: dict[str, int] = {}
    for c in p.containers:
        seen[c.name] = seen.get(c.name, 0) + 1
    twice = [n for n, count in seen.items() if count > 1]
    if twice:
        out.append(
            Problem(
                "container_name_twice",
                f'Software set "{p.display_name}" names {", ".join(twice)} more than once. '
                "Each container has its own name.",
                (p.profile_id,),
            )
        )
    bad = [c.name for c in p.containers if not CONTAINER_NAME.fullmatch(c.name)]
    if bad:
        out.append(
            Problem(
                "container_name_format",
                f"{', '.join(repr(n) for n in bad)}: a container name is at least two "
                "letters, digits, '_', '.' or '-', starting with a letter or digit (as "
                "Compose's container_name).",
                (p.profile_id,),
            )
        )
    inside: dict[str, str] = {}  # product → the build carrying it
    for c in p.containers:
        k = cat.resolve(c.image)
        if cat.source(k[0]) is None:
            out.append(
                Problem(
                    "build_not_image",
                    f'Container {c.name} in software set "{p.display_name}" names {k[0]}, '
                    "which is not a container image in the catalog.",
                    (p.profile_id,),
                )
            )
            continue
        if k not in cat.builds and k.digest:
            bad = builds.unknown_ref(f"Container {c.name} names", c.image, cat, names, ())
            out.append(Problem(bad.code, bad.message, (p.profile_id,)))
        elif k not in cat.builds:
            out.append(
                Problem(
                    "build_not_in_catalog",
                    f"{builds.shown(k, names)} ({c.name}) is not a build in the catalog. Add "
                    "it on the image's Builds in the Catalog first.",
                    (p.profile_id,),
                )
            )
        for x in builds.contents(k, cat):
            inside.setdefault(x.product_id, builds.shown(k, names))
    beside = [
        i
        for i in p.installations
        if i.owner_chart_installation_id is None and i.product_id in inside
    ]
    if beside:
        which = ", ".join(
            dict.fromkeys(
                f"{product_names.get(i.product_id, i.product_id)} is inside {inside[i.product_id]}"
                for i in beside
            )
        )
        out.append(
            Problem(
                "build_content_listed_beside",
                f"{which} and also listed beside it, so it counts twice. Remove the plain "
                "row: the build replaces it.",
                tuple(i.installation_id for i in beside),
                blocking=False,
            )
        )
    return out
