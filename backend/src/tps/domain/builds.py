"""D-73: container image builds in the catalog, pure.

An image product is external (pulled from a registry) or custom (built by the team) and
holds builds, one per tag; D-86: an overwritten tag (bind9's `9.18`) may be recorded more
than once, each copy with its own digest, so services that have not re-pulled stay apart.
An external build records what it contains (`python:3.12.16-slim`: Python 3.12.16, Debian
12 as the distro). A custom build (`arin-irrd4:2026.12.1`) names its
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
from typing import Literal, NamedTuple

from tps.domain import image_tags
from tps.schemas.common import ImageSource, PackageType, VersionProvenance
from tps.schemas.images import BuildContentView, CatalogBuild
from tps.schemas.inventory import BuildRef, ImageBuild, SoftwareProductDraft


class Key(NamedTuple):
    """A build's identity: its image product and tag, and (D-86) its digest only when the
    product records that tag more than once (`9.18 @ sha256:aaa1…`); else "" ."""

    product_id: str
    tag: str
    digest: str = ""


Origin = Literal["base", "added"]


def norm_digest(digest: str | None) -> str:
    return (digest or "").strip().lower()


def ref_key(ref: BuildRef) -> Key:
    """A reference as written, with no catalog to resolve it: only to compare references."""
    return Key(ref.product_id, ref.tag.strip(), norm_digest(ref.digest))


def row_key(product_id: str, tag: str, digest: str | None, repeated: bool) -> Key:
    """The key of a reference row's build (`BaseImageRef`, `EvaluatedBaseImage`)."""
    return Key(product_id, tag.strip(), norm_digest(digest) if repeated else "")


def own_text(k: Key) -> str:
    """How an instance's own build (or a chart override) stores a key: see `at_text`."""
    return f"{k.tag}@{k.digest}" if k.digest else k.tag


def label(k: Key) -> str:
    """`9.18 @ sha256:aaa1bbb2ccc3…` for one copy of a repeated tag, else the tag."""
    return f"{k.tag} @ {image_tags.short_digest(k.digest)}…" if k.digest else k.tag


def shown(ref: BuildRef | Key, names: Mapping[str, str] | None = None) -> str:
    """`python:3.12.16-slim`: the image's short name (or its product ID) and the tag (D-86:
    with the copy's short digest when the tag is recorded more than once)."""
    k = ref_key(ref) if isinstance(ref, BuildRef) else ref
    return f"{(names or {}).get(k.product_id, k.product_id)}:{label(k)}"


def product_keys(product: SoftwareProductDraft) -> list[tuple[Key, ImageBuild]]:
    """Each build of the product with its key: a tag recorded more than once keys each copy
    by its digest (a copy with none, which the preview blocks, by its tag)."""
    tags = [b.tag.strip() for b in product.builds]
    out: list[tuple[Key, ImageBuild]] = []
    for b, tag in zip(product.builds, tags, strict=True):
        digest = norm_digest(b.digest) if tags.count(tag) > 1 else ""
        out.append((Key(product.product_id, tag, digest), b))
    return out


@dataclass(frozen=True)
class Catalog:
    """Every build the catalog holds, by key, and each image product's source. `firsts`:
    D-86, per (product, tag) recorded more than once, the copy listed first (a reference
    with no digest runs it)."""

    builds: Mapping[Key, ImageBuild] = field(default_factory=dict[Key, ImageBuild])
    sources: Mapping[str, ImageSource] = field(default_factory=dict[str, ImageSource])
    firsts: Mapping[tuple[str, str], Key] = field(default_factory=dict[tuple[str, str], Key])

    def source(self, product_id: str) -> ImageSource | None:
        return self.sources.get(product_id)

    def at(self, product_id: str, tag: str, digest: str | None = None) -> Key:
        """The key a reference resolves to (it may not be a build: the caller checks). A
        digest picks one copy of a repeated tag; with none, the copy listed first. A tag
        recorded once is that build whatever digest the reference names."""
        t = tag.strip()
        first = self.firsts.get((product_id, t))
        if first is None:
            return Key(product_id, t)
        d = norm_digest(digest)
        return Key(product_id, t, d) if d else first

    def at_text(self, product_id: str, text: str) -> Key:
        """An instance's own build or a chart image's override, stored as text: the tag, or
        (D-86) `tag@sha256:…` for one copy of a repeated tag."""
        tag, _, digest = text.strip().partition("@")
        return self.at(product_id, tag, digest or None)

    def resolve(self, ref: BuildRef) -> Key:
        return self.at(ref.product_id, ref.tag, ref.digest)

    def repeated(self, product_id: str, tag: str) -> bool:
        return (product_id, tag.strip()) in self.firsts


def _add(
    product: SoftwareProductDraft,
    builds: dict[Key, ImageBuild],
    firsts: dict[tuple[str, str], Key],
) -> None:
    keyed = product_keys(product)
    tags = [k.tag for k, _ in keyed]
    for k, b in keyed:
        builds.setdefault(k, b)
        if tags.count(k.tag) > 1:
            firsts.setdefault((k.product_id, k.tag), k)


def catalog(products: Iterable[SoftwareProductDraft]) -> Catalog:
    builds: dict[Key, ImageBuild] = {}
    sources: dict[str, ImageSource] = {}
    firsts: dict[tuple[str, str], Key] = {}
    for p in products:
        if p.package_type != PackageType.IMAGE:
            continue
        sources[p.product_id] = p.image_source
        _add(p, builds, firsts)
    return Catalog(builds, sources, firsts)


def with_draft(cat: Catalog, product: SoftwareProductDraft) -> Catalog:
    """The catalog as it would be with this product saved (its builds replace the stored)."""
    builds = {k: v for k, v in cat.builds.items() if k[0] != product.product_id}
    firsts = {k: v for k, v in cat.firsts.items() if k[0] != product.product_id}
    _add(product, builds, firsts)
    sources = {**cat.sources, product.product_id: product.image_source}
    return Catalog(builds, sources, firsts)


def without(cat: Catalog, product_id: str) -> Catalog:
    """The catalog with this product removed."""
    return Catalog(
        {k: v for k, v in cat.builds.items() if k[0] != product_id},
        {k: v for k, v in cat.sources.items() if k != product_id},
        {k: v for k, v in cat.firsts.items() if k[0] != product_id},
    )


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
        at = cat.resolve(build.base_build) if custom and build.base_build is not None else None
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
        if b.base_build is not None and cat.resolve(b.base_build) == target:
            out.append((k, "base"))
        out.extend((k, stage) for s in b.build_stages if cat.resolve(s.build) == target)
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


def tag_twice(product: SoftwareProductDraft) -> list[str]:
    """D-86: tags recorded more than once without a distinct digest on every copy."""
    by_tag: dict[str, list[str]] = {}
    for b in product.builds:
        by_tag.setdefault(b.tag.strip(), []).append(norm_digest(b.digest))
    return sorted(
        t
        for t, digests in by_tag.items()
        if len(digests) > 1 and (not all(digests) or len(set(digests)) != len(digests))
    )


def _times(n: int) -> str:
    return "twice" if n == 2 else f"{n} times"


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
    dupes = tag_twice(product)
    if dupes:
        out.append(
            Problem(
                "build_tag_twice",
                "; ".join(
                    f"{t} is recorded {_times(tags.count(t))}: give each copy its digest"
                    for t in dupes
                )
                + ".",
                (pid,),
            )
        )
    custom = product.image_source == ImageSource.CUSTOM
    for me, b in product_keys(product):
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
            elif cat.resolve(r) not in cat.builds:
                out.append(unknown_ref(f"{label} names", r, cat, names, (pid, r.product_id)))
            elif cat.resolve(r) == me:
                out.append(Problem("build_cycle", f"{label} names itself.", (pid,)))
        if b.base_build is not None and cat.resolve(b.base_build) != me:
            c = chain(cat.resolve(b.base_build), cat)
            if c.cycle is not None or me in c.keys:
                loop = " → ".join(shown(k, names) for k in (me, *c.keys))
                out.append(
                    Problem("build_cycle", f"A base chain loops back on itself: {loop}.", (pid,))
                )
    return out


def unknown_ref(
    lead: str,
    ref: BuildRef,
    cat: Catalog,
    names: Mapping[str, str],
    affected: tuple[str, ...],
    code: str = "build_ref_unknown",
) -> Problem:
    """A reference that is no build in the catalog (blocking). D-86: a digest no copy of a
    repeated tag records says so."""
    if ref.digest and cat.repeated(ref.product_id, ref.tag):
        return Problem(
            "build_ref_unknown_digest",
            f"{lead} {shown(ref, names)}, but no copy of {ref.tag.strip()} records that "
            "digest. Pick one of its copies.",
            affected,
        )
    return Problem(
        code,
        f"{lead} {shown(ref, names)}, which is not a build in the catalog. "
        f"Add it on that image's Builds first.",
        affected,
    )


def broken(
    product_id: str, tag: str, digest: str | None, before: Catalog, after: Catalog
) -> Key | None:
    """D-86: the build a reference ran that this save takes away (it resolves to a build as
    stored, and to none after), or None. A reference to one copy by its digest loses it too
    when the tag is left once with another digest."""
    was = before.at(product_id, tag, digest)
    if was not in before.builds:
        return None
    now = after.at(product_id, tag, digest)
    if now not in after.builds:
        return was
    if was.digest and not now.digest:
        left = norm_digest(after.builds[now].digest)
        return was if left != was.digest else None
    return None


def newly_repeated(
    before: SoftwareProductDraft | None, after: SoftwareProductDraft | None
) -> list[str]:
    """D-86: tags this save records more than once that were recorded once (or not) before."""
    if after is None:
        return []

    def counts(p: SoftwareProductDraft | None) -> dict[str, int]:
        out: dict[str, int] = {}
        for b in p.builds if p is not None else []:
            out[b.tag.strip()] = out.get(b.tag.strip(), 0) + 1
        return out

    old, new = counts(before), counts(after)
    return sorted(t for t, n in new.items() if n > 1 and old.get(t, 0) < 2)


def removed_in_use(
    before: SoftwareProductDraft | None,
    after: SoftwareProductDraft | None,
    cat: Catalog,
    names: Mapping[str, str],
) -> list[Problem]:
    """Builds this save removes (or the whole product) that another build still names. `cat`
    is the catalog as stored; references from the draft's own builds are checked against the
    draft itself. D-86: a copy of a repeated tag is a build of its own."""
    if before is None:
        return []
    pid = before.product_id
    live = with_draft(cat, after) if after is not None else without(cat, pid)
    users: dict[Key, list[tuple[Key, Use]]] = {}
    for k, b in sorted(live.builds.items()):
        if live.source(k[0]) != ImageSource.CUSTOM:
            continue
        uses: list[tuple[BuildRef, Use]] = [(s.build, "stage") for s in b.build_stages]
        if b.base_build is not None:
            uses.insert(0, (b.base_build, "base"))
        for r, how in uses:
            if r.product_id != pid:
                continue
            g = broken(r.product_id, r.tag, r.digest, cat, live)
            if g is not None:
                users.setdefault(g, []).append((k, how))
    out: list[Problem] = []
    for g, who_ in sorted(users.items()):
        who = ", ".join(
            f"{shown(k, names)} ({'base build' if how == 'base' else 'build stage'})"
            for k, how in who_
        )
        out.append(
            Problem(
                "build_in_use",
                f"{shown(g, names)} is still named by {who}. Change those builds first.",
                tuple(sorted({k[0] for k, _ in who_})),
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
    change shows in each of them (a warning). A build is matched with its stored self by tag
    and digest (D-86), else by its tag when that tag was recorded once."""
    if before is None:
        return []
    old = {(b.tag.strip(), norm_digest(b.digest)): b for b in before.builds}
    tags = [b.tag.strip() for b in before.builds]
    once = {b.tag.strip(): b for b in before.builds if tags.count(b.tag.strip()) == 1}
    live = with_draft(cat, after)
    out: list[Problem] = []
    for me, b in product_keys(after):
        prior = old.get((me.tag, norm_digest(b.digest))) or once.get(me.tag)
        if prior is None or prior == b:
            continue
        users = [k for k, _ in used_by(me, live) if k != me]
        if users:
            out.append(
                Problem(
                    "base_build_in_use",
                    f"{shown(me, names)} is the base or a build stage of "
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
        for k, b in product_keys(p):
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
                    digest=k.digest or None,
                    label=label(k),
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
