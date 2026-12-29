"""D-73 (M57): the migration plan from image platforms and copied contents to builds. Pure.

Three moves, each listed in a dry run before anything is written:

1. Each image platform (D-65) becomes a custom image product with one build (`latest`): its
   final base image is the base build, its other base images the build stages, its tools
   the added software. A service on a Local host platform runs it; the platform's team,
   assessment (criticality included) and Jira component move to the service, and the
   platform is removed.
2. Each container image a software set records with copied contents (D-68) becomes an
   external build in the catalog, and the set names it as its image.
3. Each chart-owned software row whose chart's images name it (D-34's declared images, by
   image name as Discover matches them) becomes a chart build (M56): the image's build at
   the row's recorded version, holding the product.

Builds read from several places merge when their contents are identical (product, version
and distro); when they differ, or differ from a build the catalog already holds, the build
is not created and every record that reads it is left as it is and listed to settle. A set
with more than one container image gets its builds but is left as it is (a set runs one
image). Nothing here writes; `tps.maintenance.images_to_builds` applies the plan.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal

from tps.domain import builds, chart_upgrade, helm, helm_catalog, ids, images
from tps.domain.builds import Key
from tps.schemas.common import (
    BaseImageRole,
    ImageSource,
    PackageType,
    PlatformCategory,
    PlatformModel,
)
from tps.schemas.evidence import ChartImagesEvidence
from tps.schemas.inventory import (
    UNASSIGNED_TEAM_ID,
    BuildRef,
    BuildSoftware,
    BuildStage,
    ComponentProfile,
    ImageBuild,
    OperationalAssessment,
    PlatformDraft,
    ServiceDraft,
    ServiceInstance,
    SoftwareInstallation,
    SoftwareProductDraft,
)

CUSTOM_TAG = "latest"
"""The one build an image platform becomes: it had no tag of its own."""

Section = Literal["catalog", "image_platforms", "software_sets", "charts", "kept", "settle"]

SECTION_TITLES: dict[Section, str] = {
    "catalog": "Catalog: image products and builds",
    "image_platforms": "Image platforms → custom images run by services on a Local host",
    "software_sets": "Software sets: copied container images → the set's build",
    "charts": "Chart components → chart builds",
    "kept": "Kept as they are",
    "settle": "To settle by hand (not changed; rerun after)",
}


@dataclass(frozen=True)
class Line:
    section: Section
    text: str


@dataclass
class Plan:
    """What to write. `products`: new or changed image products (whole drafts, builds
    included); `platforms`: new Local host platforms; `services`: new or changed services
    (whole drafts); `remove_platforms`: image platforms to remove after their service is
    created. `lines`: the dry run, in order."""

    products: list[SoftwareProductDraft] = field(default_factory=list[SoftwareProductDraft])
    new_product_ids: set[str] = field(default_factory=set[str])
    platforms: list[PlatformDraft] = field(default_factory=list[PlatformDraft])
    services: list[ServiceDraft] = field(default_factory=list[ServiceDraft])
    new_service_ids: set[str] = field(default_factory=set[str])
    remove_platforms: list[str] = field(default_factory=list[str])
    lines: list[Line] = field(default_factory=list[Line])

    @property
    def changes(self) -> int:
        return (
            len(self.products)
            + len(self.platforms)
            + len(self.services)
            + len(self.remove_platforms)
        )

    def report(self) -> list[str]:
        """The dry run as text, section by section."""
        out: list[str] = []
        for section, title in SECTION_TITLES.items():
            rows = [ln.text for ln in self.lines if ln.section == section]
            if not rows:
                continue
            out += ["", f"{title}:"] + [f"  {r}" for r in rows]
        if not self.changes:
            out += ["", "Nothing to migrate."]
        return out[1:] if out and out[0] == "" else out


# --- Builds read from several places ---

ContentKey = tuple[tuple[str, str, bool], ...]


def _content_key(items: Sequence[BuildSoftware]) -> ContentKey:
    return tuple(sorted((c.product_id, (c.version or "").strip(), c.distro) for c in items))


@dataclass(frozen=True)
class _Offer:
    where: str
    contents: tuple[BuildSoftware, ...]
    digest: str | None


@dataclass
class _Builds:
    """Every external build the migration reads, by (image, tag), and how each resolves."""

    catalog: builds.Catalog
    offers: dict[Key, list[_Offer]] = field(default_factory=dict[Key, list[_Offer]])
    refused: dict[Key, str] = field(default_factory=dict[Key, str])

    def offer(
        self, k: Key, where: str, contents: Sequence[BuildSoftware], digest: str | None
    ) -> None:
        self.offers.setdefault(k, []).append(_Offer(where, tuple(contents), digest))

    def resolve(self, names: Mapping[str, str], product_names: Mapping[str, str]) -> None:
        for k, offers in self.offers.items():
            shown = builds.shown(k, names)
            if self.catalog.source(k[0]) == ImageSource.CUSTOM:
                self.refused[k] = (
                    f"{shown}: {names.get(k[0], k[0])} is a custom image in the catalog, so "
                    "its builds can't take copied contents; record it on its Builds."
                )
                continue
            held = self.catalog.builds.get(k)
            kinds = {_content_key(o.contents) for o in offers}
            if held is not None and kinds != {_content_key(held.contents)}:
                kinds.add(_content_key(held.contents))
                listed = [f"the catalog records {_contents(held.contents, product_names)}"]
            elif len(kinds) > 1:
                listed = []
            else:
                continue
            listed += [f"{o.where} records {_contents(o.contents, product_names)}" for o in offers]
            self.refused[k] = f"{shown} has differing contents: {'; '.join(listed)}."

    def ok(self, k: Key) -> bool:
        return k in self.offers and k not in self.refused

    def new(self) -> dict[Key, ImageBuild]:
        """The builds to add (the catalog doesn't hold them yet)."""
        out: dict[Key, ImageBuild] = {}
        for k, offers in self.offers.items():
            if not self.ok(k) or k in self.catalog.builds:
                continue
            digests = {o.digest for o in offers}
            out[k] = ImageBuild(
                tag=k[1],
                contents=list(offers[0].contents),
                digest=digests.pop() if len(digests) == 1 else None,
            )
        return out


def _contents(items: Sequence[BuildSoftware], product_names: Mapping[str, str]) -> str:
    if not items:
        return "no contents"
    return ", ".join(
        f"{product_names.get(c.product_id, c.product_id)} {c.version or '(no version)'}"
        + (" (distro)" if c.distro else "")
        for c in items
    )


def _copied(
    items: Sequence[SoftwareInstallation], ref: SoftwareInstallation
) -> list[BuildSoftware]:
    return [
        BuildSoftware(
            product_id=i.product_id,
            version=i.recorded_version,
            distro=i.is_os_layer,
            provenance=i.provenance,
        )
        for i in images.contents(items, ref.installation_id)
    ]


def _ref_key(ref: SoftwareInstallation) -> Key:
    assert ref.base_image is not None
    return (ref.product_id, ref.base_image.tag.strip())


# --- The plan ---


@dataclass
class _Ids:
    products: set[str]
    platforms: set[str]
    services: set[str]
    profiles: set[str]
    instances: set[str]


def plan(
    *,
    products: Sequence[SoftwareProductDraft],
    platforms: Sequence[PlatformDraft],
    services: Sequence[ServiceDraft],
    team_names: Mapping[str, str],
    charts: Mapping[str, ChartImagesEvidence],
) -> Plan:
    out = Plan()
    cat = builds.catalog(products)
    by_product = {p.product_id: p for p in products}
    product_names = {p.product_id: p.display_name for p in products}
    taken = _Ids(
        products=set(by_product),
        platforms={p.platform_id for p in platforms},
        services={s.service_id for s in services},
        profiles={p.profile_id for s in services for p in s.component_profiles},
        instances={i.instance_id for s in services for i in s.instances},
    )
    image_ids = frozenset(
        pid for pid, p in by_product.items() if p.package_type == PackageType.IMAGE
    )
    found = _Builds(cat)
    settle: list[str] = []
    kept: list[str] = []

    # Pass 1: read every build each move needs.
    platform_moves = _read_image_platforms(platforms, services, image_ids, found, settle)
    names = {
        pid: _short_name(p) for pid, p in by_product.items() if p.package_type == PackageType.IMAGE
    }
    set_moves = _read_sets(services, image_ids, found, settle, names)
    new_images: dict[str, SoftwareProductDraft] = {}
    chart_moves = _read_charts(
        services, products, charts, image_ids, found, kept, new_images, taken
    )
    names.update({pid: _short_name(p) for pid, p in new_images.items()})
    found.resolve(names, product_names)

    # Pass 2: the catalog.
    changed: dict[str, SoftwareProductDraft] = {}
    new_builds = found.new()
    for pid, p in new_images.items():
        if any(k[0] == pid for k in new_builds):
            out.lines.append(
                Line("catalog", f"+ image product {pid} (external, {p.image_repository})")
            )
            out.new_product_ids.add(pid)
    for k, build in new_builds.items():
        base = changed.get(k[0]) or new_images.get(k[0]) or by_product[k[0]]
        changed[k[0]] = base.model_copy(update={"builds": [*base.builds, build]})
        out.lines.append(
            Line(
                "catalog",
                f"+ build {builds.shown(k, names)}: {_contents(build.contents, product_names)}"
                f" (from {', '.join(dict.fromkeys(o.where for o in found.offers[k]))})",
            )
        )
    for k in found.offers:
        if found.ok(k) and k in cat.builds:
            out.lines.append(
                Line("catalog", f"= build {builds.shown(k, names)} already in the catalog")
            )
    settle += found.refused.values()

    # Pass 3: the records.
    hosts = [p for p in platforms if p.category == PlatformCategory.LOCAL_HOST]
    edited: dict[str, ServiceDraft] = {}
    for move in platform_moves:
        _move_platform(move, found, out, changed, taken, team_names, hosts, product_names, names)
    for svc, profile_id, ref in set_moves:
        k = _ref_key(ref)
        s = edited.get(svc.service_id, svc)
        profile = next(p for p in s.component_profiles if p.profile_id == profile_id)
        if not found.ok(k):
            continue
        rows = [
            i
            for i in profile.installations
            if i.installation_id != ref.installation_id
            and i.owner_image_installation_id != ref.installation_id
        ]
        new_profile = profile.model_copy(
            update={"image": BuildRef(product_id=k[0], tag=k[1]), "installations": rows}
        )
        edited[svc.service_id] = _with_profile(s, new_profile)
        out.lines.append(
            Line(
                "software_sets",
                f'~ {svc.display_name}, set "{profile.display_name}": runs '
                f"{builds.shown(k, names)} (its {len(profile.installations) - len(rows) - 1} "
                "copied contents removed; the build holds them)",
            )
        )
    for svc, profile_id, row, k in chart_moves:
        s = edited.get(svc.service_id, svc)
        profile = next(p for p in s.component_profiles if p.profile_id == profile_id)
        if not found.ok(k):
            continue
        used = {i.installation_id for i in profile.installations} - {row.installation_id}
        new_row = row.model_copy(
            update={
                "installation_id": ids.unique_id(k[0], used),
                "product_id": k[0],
                "recorded_version": k[1],
            }
        )
        rows = [
            new_row if i.installation_id == row.installation_id else i
            for i in profile.installations
        ]
        edited[svc.service_id] = _with_profile(
            s, profile.model_copy(update={"installations": rows})
        )
        chart = next(
            (
                c
                for c in profile.chart_installations
                if c.chart_installation_id == row.owner_chart_installation_id
            ),
            None,
        )
        out.lines.append(
            Line(
                "charts",
                f"~ {svc.display_name}, chart {chart.release_name if chart else '?'}: "
                f"{product_names.get(row.product_id, row.product_id)} {row.recorded_version} "
                f"→ build {builds.shown(k, names)}",
            )
        )
    out.services += edited.values()
    out.products = [*changed.values()]
    out.lines += [Line("kept", t) for t in kept]
    out.lines += [Line("settle", t) for t in settle]
    return out


def _short_name(p: SoftwareProductDraft) -> str:
    """`python` for `docker.io/library/python`, as builds are shown (`python:3.12.16-slim`)."""
    return (p.image_repository or p.product_id).rstrip("/").rsplit("/", 1)[-1]


def _with_profile(s: ServiceDraft, profile: ComponentProfile) -> ServiceDraft:
    return s.model_copy(
        update={
            "component_profiles": [
                profile if p.profile_id == profile.profile_id else p for p in s.component_profiles
            ]
        }
    )


# --- 1. Image platforms ---


@dataclass(frozen=True)
class _PlatformMove:
    platform: PlatformDraft
    final: SoftwareInstallation
    stages: tuple[SoftwareInstallation, ...]
    tools: tuple[SoftwareInstallation, ...]


def _read_image_platforms(
    platforms: Sequence[PlatformDraft],
    services: Sequence[ServiceDraft],
    image_ids: frozenset[str],
    found: _Builds,
    settle: list[str],
) -> list[_PlatformMove]:
    hosted = {i.hosting_platform_id for s in services for i in s.instances}
    moves: list[_PlatformMove] = []
    for p in platforms:
        if not images.is_image(p):
            continue
        items = p.installations
        refs = images.references(items)
        finals = [r for r in refs if r.base_image and r.base_image.role == BaseImageRole.FINAL]
        if p.platform_id in hosted:
            settle.append(
                f"Image platform {p.display_name} hosts service instances; move them first."
            )
            continue
        if len(finals) != 1:
            settle.append(f"Image platform {p.display_name} has no single final base image.")
            continue
        wrong = [r.product_id for r in refs if r.product_id not in image_ids]
        if wrong:
            settle.append(
                f"Image platform {p.display_name}: {', '.join(wrong)} is not a container "
                "image in the catalog."
            )
            continue
        for r in refs:
            assert r.base_image is not None
            found.offer(
                _ref_key(r),
                f"image platform {p.display_name}",
                _copied(items, r),
                r.base_image.digest,
            )
        moves.append(
            _PlatformMove(
                p,
                finals[0],
                tuple(r for r in refs if r is not finals[0]),
                tuple(images.tools(items)),
            )
        )
    return moves


def _local_host(
    team_id: str,
    hosts: list[PlatformDraft],
    out: Plan,
    taken: _Ids,
    team_names: Mapping[str, str],
) -> PlatformDraft:
    """The team's Local host platform: an existing one, else one this plan creates."""
    for h in hosts:
        if h.team_id == team_id:
            return h
    if team_id == UNASSIGNED_TEAM_ID:
        name = "Local host"
    else:
        name = f"{team_names.get(team_id, team_id)} local"
    pid = ids.platform_id(name, PlatformCategory.LOCAL_HOST, taken.platforms)
    taken.platforms.add(pid)
    host = PlatformDraft(
        platform_id=pid,
        display_name=name,
        category=PlatformCategory.LOCAL_HOST,
        platform_model=PlatformModel.LAYERED,
        team_id=team_id,
    )
    hosts.append(host)
    out.platforms.append(host)
    out.lines.append(
        Line("image_platforms", f"+ Local host platform {pid} ({name}, team {team_id})")
    )
    return host


def _move_platform(
    move: _PlatformMove,
    found: _Builds,
    out: Plan,
    changed: dict[str, SoftwareProductDraft],
    taken: _Ids,
    team_names: Mapping[str, str],
    hosts: list[PlatformDraft],
    product_names: Mapping[str, str],
    names: Mapping[str, str],
) -> None:
    p = move.platform
    refs = (move.final, *move.stages)
    blocked = [builds.shown(_ref_key(r), names) for r in refs if not found.ok(_ref_key(r))]
    if blocked:
        out.lines.append(
            Line(
                "settle",
                f"Image platform {p.display_name} waits for {', '.join(blocked)} (above).",
            )
        )
        return
    host = _local_host(p.team_id, hosts, out, taken, team_names)
    product_id = ids.product_id(p.display_name, PackageType.IMAGE, taken.products)
    taken.products.add(product_id)
    fk = _ref_key(move.final)
    stages: list[BuildStage] = []
    for r in move.stages:
        assert r.base_image is not None
        k = _ref_key(r)
        stages.append(
            BuildStage(
                build=BuildRef(product_id=k[0], tag=k[1]),
                stage_name=(r.base_image.stage_name or "").strip() or None,
            )
        )
    added = [
        BuildSoftware(product_id=t.product_id, version=t.recorded_version, provenance=t.provenance)
        for t in move.tools
    ]
    build = ImageBuild(
        tag=CUSTOM_TAG,
        base_build=BuildRef(product_id=fk[0], tag=fk[1]),
        added_software=added,
        build_stages=stages,
    )
    image = SoftwareProductDraft(
        product_id=product_id,
        display_name=p.display_name,
        purpose=f"Tool image built by the team (was the image platform {p.display_name}).",
        package_type=PackageType.IMAGE,
        image_source=ImageSource.CUSTOM,
        image_repository=p.display_name,
        builds=[build],
    )
    changed[product_id] = image
    out.new_product_ids.add(product_id)

    service_id = ids.plain_id(p.display_name, taken.services)
    taken.services.add(service_id)
    profile_id = ids.plain_id(f"{p.display_name} image", taken.profiles)
    taken.profiles.add(profile_id)
    instance_id = ids.instance_id(p.display_name, taken.instances)
    taken.instances.add(instance_id)
    service = ServiceDraft(
        service_id=service_id,
        display_name=p.display_name,
        team_id=p.team_id,
        jira_component=p.jira_component,
        assessment=p.assessment,
        component_profiles=[
            ComponentProfile(
                profile_id=profile_id,
                display_name=f"{p.display_name} image",
                image=BuildRef(product_id=product_id, tag=CUSTOM_TAG),
            )
        ],
        instances=[
            ServiceInstance(
                instance_id=instance_id,
                display_name=p.display_name,
                hosting_platform_id=host.platform_id,
                component_profile_id=profile_id,
            )
        ],
    )
    out.services.append(service)
    out.new_service_ids.add(service_id)
    out.remove_platforms.append(p.platform_id)

    stage_text = "".join(
        f", build stage {builds.shown(s.build, names)}"
        + (f" AS {s.stage_name}" if s.stage_name else "")
        for s in stages
    )
    out.lines += [
        Line(
            "image_platforms",
            f"+ custom image {product_id} build {CUSTOM_TAG}: base "
            f"{builds.shown(fk, names)}{stage_text}; adds "
            f"{_contents(added, product_names) if added else 'nothing'} "
            f"(repository {p.display_name!r}: correct it in the Catalog)",
        ),
        Line(
            "image_platforms",
            f"+ service {service_id} on {host.platform_id} (instance {instance_id}): team "
            f"{p.team_id}, Jira component {p.jira_component or 'none'}, criticality "
            f"{p.assessment.business_criticality} and the other assessments moved",
        ),
        Line("image_platforms", f"- platform {p.platform_id} removed"),
    ]
    lost = [
        product_names.get(t.product_id, t.product_id)
        for t in move.tools
        if t.runtime_dependencies or t.assessment != OperationalAssessment()
    ]
    if lost:
        out.lines.append(
            Line(
                "settle",
                f"{p.display_name}: the runtime dependencies or assessments recorded on "
                f"{', '.join(lost)} are not carried into the build; record them again on "
                f"service {service_id} if they still matter.",
            )
        )


# --- 2. Software sets with copied container images ---


def _read_sets(
    services: Sequence[ServiceDraft],
    image_ids: frozenset[str],
    found: _Builds,
    settle: list[str],
    names: Mapping[str, str],
) -> list[tuple[ServiceDraft, str, SoftwareInstallation]]:
    moves: list[tuple[ServiceDraft, str, SoftwareInstallation]] = []
    for s in services:
        for p in s.component_profiles:
            refs = [i for i in p.installations if i.base_image is not None]
            if not refs:
                continue
            where = f'{s.display_name} set "{p.display_name}"'
            good = [r for r in refs if r.product_id in image_ids]
            for r in good:
                assert r.base_image is not None
                found.offer(_ref_key(r), where, _copied(p.installations, r), r.base_image.digest)
            if len(good) != len(refs):
                settle.append(f"{where}: a container image row's product is not an image.")
            elif p.image is not None:
                settle.append(
                    f"{where} names a build and still holds a typed container image; "
                    "remove the typed one."
                )
            elif len(refs) > 1:
                which = ", ".join(builds.shown(_ref_key(r), names) for r in refs)
                settle.append(
                    f"{where} records {len(refs)} container images ({which}); a set runs one "
                    "image. Their builds are added to the catalog; choose the set's image and "
                    "remove the typed rows by hand."
                )
            elif refs[0].owner_chart_installation_id is not None:
                settle.append(f"{where}: its container image is recorded under a chart.")
            else:
                moves.append((s, p.profile_id, refs[0]))
    return moves


# --- 3. Chart-owned software rows ---


def _read_charts(
    services: Sequence[ServiceDraft],
    products: Sequence[SoftwareProductDraft],
    charts: Mapping[str, ChartImagesEvidence],
    image_ids: frozenset[str],
    found: _Builds,
    kept: list[str],
    new_images: dict[str, SoftwareProductDraft],
    taken: _Ids,
) -> list[tuple[ServiceDraft, str, SoftwareInstallation, Key]]:
    by_product = {p.product_id: p for p in products}
    by_repo: dict[str, str] = {}
    for p in products:
        if p.package_type == PackageType.IMAGE and p.image_repository:
            by_repo.setdefault(helm_catalog.repository_key(p.image_repository), p.product_id)
    moves: list[tuple[ServiceDraft, str, SoftwareInstallation, Key]] = []
    for s in services:
        for p in s.component_profiles:
            charts_by_id = {c.chart_installation_id: c for c in p.chart_installations}
            for row in p.installations:
                owner = row.owner_chart_installation_id
                if (
                    owner is None
                    or row.base_image is not None
                    or row.owner_image_installation_id is not None
                    or row.product_id in image_ids
                ):
                    continue
                chart = charts_by_id.get(owner)
                if chart is None:
                    continue
                chart_product = by_product.get(chart.product_id)
                component = by_product.get(row.product_id)
                name = component.display_name if component else row.product_id
                where = f"{s.display_name}, chart {chart.release_name}: {name}"
                ev = charts.get(chart.product_id)
                if ev is None:
                    kept.append(
                        f"{where} stays a software row: no images read for "
                        f"{chart_product.display_name if chart_product else chart.product_id} "
                        "(a custom chart, or refresh evidence first)."
                    )
                    continue
                preferred = chart_product.candidate_product_ids if chart_product else []
                repos = {
                    helm_catalog.repository_key(img): img
                    for img in ev.images
                    if helm.match_products(helm_catalog.image_name(img), products, preferred)
                    == [row.product_id]
                }
                if len(repos) != 1:
                    kept.append(
                        f"{where} stays a software row: the chart's images name "
                        f"{'no' if not repos else 'more than one'} image for it."
                    )
                    continue
                version = (row.recorded_version or "").strip()
                if not version:
                    kept.append(f"{where} stays a software row: it records no version.")
                    continue
                if row.runtime_dependencies:
                    kept.append(f"{where} stays a software row: it has runtime dependencies.")
                    continue
                repo_key, image = next(iter(repos.items()))
                image_id = by_repo.get(repo_key)
                if image_id is None:
                    image_name = helm_catalog.image_name(image)
                    image_id = ids.product_id(image_name, PackageType.IMAGE, taken.products)
                    taken.products.add(image_id)
                    repository = image.split("@", 1)[0]
                    if chart_upgrade.image_tag(image):
                        repository = repository.rsplit(":", 1)[0]
                    new_images[image_id] = SoftwareProductDraft(
                        product_id=image_id,
                        display_name=image_name,
                        purpose=f"Container image the {chart.product_id} chart deploys.",
                        package_type=PackageType.IMAGE,
                        image_repository=repository,
                    )
                    by_repo[repo_key] = image_id
                k: Key = (image_id, version)
                found.offer(
                    k,
                    f"{s.display_name} chart {chart.release_name}",
                    [
                        BuildSoftware(
                            product_id=row.product_id, version=version, provenance=row.provenance
                        )
                    ],
                    None,
                )
                moves.append((s, p.profile_id, row, k))
    return moves
