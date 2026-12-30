"""D-73: container image builds in the catalog, pure.

An image product is external (pulled from a registry) or custom (built by the team) and
holds builds, one per tag. An external build records what it contains (`python:3.12.16-slim`:
Python 3.12.16, Debian 12 as the distro). A custom build (`arin-irrd4:2026.12.1`) names its
base build (external or itself custom, so a company base image under several app images is
a chain), the software the team adds and its build stages; the base's contents come from the
base build, never copied.

Which build is newer: the version first when both tags have one, with D-72's line rules
(`image_tags`: same distro and named suffixes; the line is the version less its last part),
then the build date (a rebuild of one version). Tags with no version (`latest`, a commit
hash) are ordered by build date among themselves. The version wins over the date.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Literal

from tps.domain import image_tags
from tps.schemas.common import ImageSource, PackageType, VersionProvenance
from tps.schemas.images import BuildContentView, CatalogBuild
from tps.schemas.inventory import BuildRef, ImageBuild, SoftwareProductDraft

Key = tuple[str, str]  # (image product_id, tag)
Origin = Literal["base", "added"]


def key(ref: BuildRef) -> Key:
    return (ref.product_id, ref.tag.strip())


def shown(ref: BuildRef | Key, names: Mapping[str, str] | None = None) -> str:
    """`python:3.12.16-slim`: the image's short name (or its product ID) and the tag."""
    pid, tag = (ref.product_id, ref.tag) if isinstance(ref, BuildRef) else ref
    return f"{(names or {}).get(pid, pid)}:{tag}"


@dataclass(frozen=True)
class Catalog:
    """Every build the catalog holds, by (product, tag), and each image product's source."""

    builds: Mapping[Key, ImageBuild] = field(default_factory=dict[Key, ImageBuild])
    sources: Mapping[str, ImageSource] = field(default_factory=dict[str, ImageSource])

    def source(self, product_id: str) -> ImageSource | None:
        return self.sources.get(product_id)


def catalog(products: Iterable[SoftwareProductDraft]) -> Catalog:
    builds: dict[Key, ImageBuild] = {}
    sources: dict[str, ImageSource] = {}
    for p in products:
        if p.package_type != PackageType.IMAGE:
            continue
        sources[p.product_id] = p.image_source
        for b in p.builds:
            builds[(p.product_id, b.tag.strip())] = b
    return Catalog(builds, sources)


def with_draft(cat: Catalog, product: SoftwareProductDraft) -> Catalog:
    """The catalog as it would be with this product saved (its builds replace the stored)."""
    builds = {k: v for k, v in cat.builds.items() if k[0] != product.product_id}
    for b in product.builds:
        builds[(product.product_id, b.tag.strip())] = b
    sources = {**cat.sources, product.product_id: product.image_source}
    return Catalog(builds, sources)


# --- The base chain ---


@dataclass(frozen=True)
class Chain:
    """A build and its bases, nearest first (`[arin-irrd4:2026.12.1, python:3.12.16-slim]`).
    `missing`: a base the catalog does not hold; `cycle`: a base already in the chain."""

    keys: tuple[Key, ...]
    missing: Key | None = None
    cycle: Key | None = None

    @property
    def ok(self) -> bool:
        return self.missing is None and self.cycle is None


def chain(start: Key, cat: Catalog) -> Chain:
    seen: list[Key] = []
    at: Key | None = start
    while at is not None:
        if at in seen:
            return Chain(tuple(seen), cycle=at)
        build = cat.builds.get(at)
        if build is None:
            return Chain(tuple(seen), missing=at)
        seen.append(at)
        custom = cat.source(at[0]) == ImageSource.CUSTOM
        at = key(build.base_build) if custom and build.base_build is not None else None
    return Chain(tuple(seen))


@dataclass(frozen=True)
class BuiltContent:
    """One product inside a build: from its base chain, or added by this build. `build`: the
    build in the chain that records it (an external build's contents, a custom build's
    added software)."""

    product_id: str
    version: str | None
    distro: bool
    origin: Origin
    build: Key
    provenance: VersionProvenance = VersionProvenance.MANUAL


def contents(start: Key, cat: Catalog) -> list[BuiltContent]:
    """A build's full contents: the base chain's (deepest base first) then its own added
    software. Build stages never ship, so their contents are not part of it. A broken chain
    gives what it can reach."""
    keys = chain(start, cat).keys
    out: list[BuiltContent] = []
    for k in reversed(keys):
        b = cat.builds[k]
        origin: Origin = "added" if k == start else "base"
        if cat.source(k[0]) == ImageSource.CUSTOM:
            out += [
                BuiltContent(s.product_id, s.version, False, origin, k, s.provenance)
                for s in b.added_software
            ]
        else:
            out += [
                BuiltContent(s.product_id, s.version, s.distro, origin, k, s.provenance)
                for s in b.contents
            ]
    return out


Use = Literal["base", "stage"]


def used_by(target: Key, cat: Catalog) -> list[tuple[Key, Use]]:
    """The builds that name this one as their base build or a build stage."""
    out: list[tuple[Key, Use]] = []
    stage: Use = "stage"
    for k, b in sorted(cat.builds.items()):
        if cat.source(k[0]) != ImageSource.CUSTOM:
            continue
        if b.base_build is not None and key(b.base_build) == target:
            out.append((k, "base"))
        out.extend((k, stage) for s in b.build_stages if key(s.build) == target)
    return out


# --- Which build is newer ---


@dataclass(frozen=True)
class BuildFacts:
    tag: str
    build_date: date | None = None


def _version(tag: str) -> image_tags.ParsedTag | None:
    p = image_tags.parse(tag)
    return p if p.numbers is not None and not p.prerelease else None


def _vkey(numbers: tuple[int, ...]) -> tuple[int, ...]:
    return numbers + (0,) * (8 - len(numbers))


def newer(a: BuildFacts, b: BuildFacts) -> bool | None:
    """Whether `a` is newer than `b`; None when they can't be ordered (one names a version
    and the other doesn't, or two tags with no version and a date missing)."""
    va, vb = _version(a.tag), _version(b.tag)
    if va is not None and vb is not None:
        ka, kb = _vkey(va.numbers or ()), _vkey(vb.numbers or ())
        if ka != kb:
            return ka > kb
    elif va is not None or vb is not None:
        return None
    if a.build_date is None or b.build_date is None:
        return None if va is None else False
    return a.build_date > b.build_date


@dataclass(frozen=True)
class BuildUpdate:
    """`update_to`: the newest build in the installed one's line, when newer. `newest`: the
    newest build overall, when newer and not `update_to`."""

    comparable: bool
    update_to: str | None = None
    newest: str | None = None


def _sort_key(b: BuildFacts) -> tuple[tuple[int, ...], date]:
    v = _version(b.tag)
    return (_vkey(v.numbers or ()) if v else (), b.build_date or date.min)


def update(installed: BuildFacts, builds: Sequence[BuildFacts]) -> BuildUpdate:
    """The catalog's newer builds for one an instance runs (D-73). A custom image's newest
    build is the newest the catalog holds; TPS never asks a registry for it."""
    me = _version(installed.tag)
    others = [b for b in builds if b.tag.strip() != installed.tag.strip()]
    if me is None:
        if installed.build_date is None:
            return BuildUpdate(False)
        later = [b for b in others if _version(b.tag) is None and newer(b, installed)]
        best = max(later, key=lambda b: b.build_date or date.min, default=None)
        return BuildUpdate(True, update_to=best.tag if best else None)
    candidates = [
        b
        for b in others
        if (p := _version(b.tag)) is not None
        and _same_variant(me, p)
        and newer(b, installed) is True
    ]
    candidates.sort(key=_sort_key, reverse=True)
    width = len(me.line)
    line = _vkey(me.line)[:width]
    in_line = next(
        (b for b in candidates if _vkey(_version(b.tag).numbers or ())[:width] == line),  # type: ignore[union-attr]
        None,
    )
    best = candidates[0] if candidates else None
    return BuildUpdate(
        True,
        update_to=in_line.tag if in_line else None,
        newest=best.tag if best is not None and best is not in_line else None,
    )


def _same_variant(me: image_tags.ParsedTag, other: image_tags.ParsedTag) -> bool:
    """D-72's line rules: the same distro and every suffix the installed tag names."""
    if other.distro != me.distro:
        return False
    rest = iter(other.variants)
    return all(v in rest for v in me.variants)


# --- Checks for the catalog editor ---


@dataclass(frozen=True)
class Problem:
    code: str
    message: str
    affected: tuple[str, ...] = ()


def problems(
    product: SoftwareProductDraft,
    cat: Catalog,
    software_ids: frozenset[str],
    names: Mapping[str, str],
) -> list[Problem]:
    """Blocking problems with an image product's builds (the catalog includes the draft)."""
    out: list[Problem] = []
    pid = product.product_id
    tags = [b.tag.strip() for b in product.builds]
    dupes = sorted({t for t in tags if tags.count(t) > 1})
    if dupes:
        out.append(
            Problem("build_tag_twice", f"Each tag is one build: {', '.join(dupes)}.", (pid,))
        )
    custom = product.image_source == ImageSource.CUSTOM
    for b in product.builds:
        me = (pid, b.tag.strip())
        label = shown(me, names)
        rows = b.added_software if custom else b.contents
        unknown = sorted({s.product_id for s in rows if s.product_id not in software_ids})
        if unknown:
            out.append(
                Problem(
                    "build_content_not_software",
                    f"{label} lists {', '.join(unknown)}, which is not a software product in "
                    "the catalog.",
                    (pid, *unknown),
                )
            )
        if not custom and sum(1 for s in b.contents if s.distro) > 1:
            out.append(
                Problem("build_distro_twice", f"{label} marks more than one distro.", (pid,))
            )
        if custom and any(s.distro for s in b.added_software):
            out.append(
                Problem(
                    "build_added_distro",
                    f"{label} marks added software as the distro; the distro comes from the "
                    "base build.",
                    (pid,),
                )
            )
        if not custom:
            continue
        refs = [r for r in (b.base_build, *(s.build for s in b.build_stages)) if r is not None]
        for r in refs:
            if cat.source(r.product_id) is None:
                out.append(
                    Problem(
                        "build_ref_not_image",
                        f"{label} names {shown(r, names)}, but {r.product_id} is not a "
                        "container image in the catalog.",
                        (pid, r.product_id),
                    )
                )
            elif key(r) not in cat.builds:
                out.append(
                    Problem(
                        "build_ref_unknown",
                        f"{label} names {shown(r, names)}, which is not a build in the catalog. "
                        f"Add it on that image's Builds first.",
                        (pid, r.product_id),
                    )
                )
            elif key(r) == me:
                out.append(Problem("build_cycle", f"{label} names itself.", (pid,)))
        if b.base_build is not None and key(b.base_build) != me:
            c = chain(key(b.base_build), cat)
            if c.cycle is not None or me in c.keys:
                loop = " → ".join(shown(k, names) for k in (me, *c.keys))
                out.append(
                    Problem("build_cycle", f"A base chain loops back on itself: {loop}.", (pid,))
                )
    return out


def removed_in_use(
    before: SoftwareProductDraft | None,
    after: SoftwareProductDraft | None,
    cat: Catalog,
    names: Mapping[str, str],
) -> list[Problem]:
    """Builds this save removes (or the whole product) that another build still names. `cat`
    is the catalog as stored; references from the draft's own builds are checked against the
    draft itself."""
    if before is None:
        return []
    pid = before.product_id
    kept = {b.tag.strip() for b in after.builds} if after is not None else set[str]()
    gone = [(pid, b.tag.strip()) for b in before.builds if b.tag.strip() not in kept]
    if not gone:
        return []
    live = with_draft(cat, after) if after is not None else cat
    out: list[Problem] = []
    for g in gone:
        users = [
            (k, how)
            for k, how in used_by(g, live)
            if k[0] != pid or after is not None  # a removed product's own builds go with it
        ]
        if users:
            who = ", ".join(
                f"{shown(k, names)} ({'base build' if how == 'base' else 'build stage'})"
                for k, how in users
            )
            out.append(
                Problem(
                    "build_in_use",
                    f"{shown(g, names)} is still named by {who}. Change those builds first.",
                    tuple(sorted({k[0] for k, _ in users})),
                )
            )
    return out


def base_in_use(
    before: SoftwareProductDraft | None,
    after: SoftwareProductDraft,
    cat: Catalog,
    names: Mapping[str, str],
) -> list[Problem]:
    """Builds this save changes that other builds use as their base or a build stage: the
    change shows in each of them (a warning)."""
    if before is None:
        return []
    old = {b.tag.strip(): b for b in before.builds}
    pid = after.product_id
    out: list[Problem] = []
    for b in after.builds:
        t = b.tag.strip()
        if t not in old or old[t] == b:
            continue
        users = [k for k, _ in used_by((pid, t), with_draft(cat, after)) if k != (pid, t)]
        if users:
            out.append(
                Problem(
                    "base_build_in_use",
                    f"{shown((pid, t), names)} is the base or a build stage of "
                    f"{', '.join(shown(k, names) for k in users)}; the change shows there too.",
                    tuple(sorted({k[0] for k in users})),
                )
            )
    return out


def wrong_source_fields(product: SoftwareProductDraft) -> tuple[SoftwareProductDraft, list[str]]:
    """Fields a build keeps only for the other source are dropped (and listed): contents on a
    custom build, base build, added software and build stages on an external one. Builds on
    a product that is not an image are dropped too."""
    if product.package_type != PackageType.IMAGE:
        # D-76: a Helm chart keeps its source (External / Custom) and its versions.
        chart = product.package_type == PackageType.HELM_CHART
        source = product.image_source if chart else ImageSource.EXTERNAL
        versions = product.chart_versions if chart else []
        dropped = [f"builds ({len(product.builds)})"] if product.builds else []
        if len(versions) != len(product.chart_versions):
            dropped.append(f"chart versions ({len(product.chart_versions)})")
        if not dropped and source == product.image_source:
            return product, []
        return product.model_copy(
            update={"builds": [], "image_source": source, "chart_versions": versions}
        ), dropped
    custom = product.image_source == ImageSource.CUSTOM
    dropped: list[str] = []
    if product.chart_versions:
        dropped.append(f"chart versions ({len(product.chart_versions)})")
        product = product.model_copy(update={"chart_versions": []})
    builds: list[ImageBuild] = []
    for b in product.builds:
        if custom and b.contents:
            dropped.append(f"{b.tag}: contents (a custom build's come from its base build)")
            b = b.model_copy(update={"contents": []})
        if not custom and (b.base_build or b.added_software or b.build_stages):
            dropped.append(f"{b.tag}: base build, added software and build stages")
            b = b.model_copy(update={"base_build": None, "added_software": [], "build_stages": []})
        builds.append(b)
    return product.model_copy(update={"builds": builds}), dropped


# --- Read-only views ---


def image_name(product: SoftwareProductDraft) -> str:
    repo = (product.image_repository or "").strip().strip("/")
    return repo.rsplit("/", 1)[-1] if repo else product.display_name


def views(products: Sequence[SoftwareProductDraft]) -> list[CatalogBuild]:
    """Every saved build with its full contents (base chain, then added software), for the
    catalog editor's Base build picker and a custom build's base contents."""
    cat = catalog(products)
    names = {p.product_id: image_name(p) for p in products if p.package_type == PackageType.IMAGE}
    product_names = {p.product_id: p.display_name for p in products}
    out: list[CatalogBuild] = []
    for p in sorted(products, key=lambda p: names.get(p.product_id, "").casefold()):
        if p.package_type != PackageType.IMAGE:
            continue
        for b in p.builds:
            k = (p.product_id, b.tag.strip())
            c = chain(k, cat)
            problem = None
            if c.missing is not None:
                problem = f"{shown(c.missing, names)} is not in the catalog."
            elif c.cycle is not None:
                problem = f"The base chain loops back to {shown(c.cycle, names)}."
            out.append(
                CatalogBuild(
                    product_id=p.product_id,
                    image_name=names[p.product_id],
                    source=p.image_source,
                    tag=b.tag,
                    reference=shown(k, names),
                    build_date=b.build_date,
                    contents=[
                        BuildContentView(
                            product_id=x.product_id,
                            product_name=product_names.get(x.product_id, x.product_id),
                            version=x.version,
                            distro=x.distro,
                            origin=x.origin,
                            from_build=shown(x.build, names),
                        )
                        for x in contents(k, cat)
                    ],
                    chain_problem=problem,
                )
            )
    return out
