"""D-73 (M55): upgrade rules for the builds services run, pure.

Each layer upgrades its own way:
- **A custom image** through the team's newer build in the catalog: the newest build in
  the instance's line, else the newest overall (by version, then build date), so
  `2026.11.3 → 2026.12.1`, or `2026.11.3 → 2026.11.4 (2026.12.1)` once a hotfix is built.
  TPS never asks a registry for a custom image's tags (D-25, D-72).
- **Contents from the base** through the base build's newer tag (an external base, D-72's
  registry tags) or newer build (a custom base): "rebuild arin-irrd4 on python
  3.12.17-slim". The base counts once, and not at all when the image's newer build is
  already on that base (it comes with the newer build).
- **Software the team added** is its own update ("upgrade to 4.5.6"), counted on its own,
  unless the image's newer build already carries a newer version of it: then it comes with
  that build and counts through it, so nothing counts twice.
- **A finding** on any content first looks for the image's newer build that clears it
  ("arin-irrd4 2026.12.1 brings 4.2.9"), then the content's own layer.

An image's support still comes only from its contents (D-65), never Unknown because added
software has no support date (`rollup_contents`).
"""

from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import date

from tps.domain import builds, currency, image_config, image_tags, policy, versions
from tps.domain.builds import Catalog, Key
from tps.schemas.common import CurrencyBand, ImageSource, ImageUpdate, SupportEndsBand
from tps.schemas.evidence import ImageTag, ImageTagsEvidence
from tps.schemas.snapshot import (
    BuildBase,
    EvaluatedBaseImage,
    EvaluatedInstallation,
    UpdateItem,
)

CUSTOM_NOTE = "Built by your team: TPS never asks a registry for its tags."
CUSTOM_PROVIDER = "Your team's builds (catalog)"


# --- A custom image's own currency: the team's newer builds ---


def custom_currency(k: Key, cat: Catalog) -> currency.ImageCurrency:
    """The arrow is the newest build in the installed one's line, else the newest overall;
    the parentheses are the newest overall when the arrow is in the line."""
    build = cat.builds.get(k)
    if build is None:
        return currency.ImageCurrency(note=CUSTOM_NOTE)
    facts = [builds.BuildFacts(o.tag, b.build_date) for o, b in cat.builds.items() if o[0] == k[0]]
    u = builds.update(builds.BuildFacts(k[1], build.build_date), facts)
    if not u.comparable:
        return currency.ImageCurrency(
            note=f"{CUSTOM_NOTE}\n{k[1]} names no version and has no build date to compare."
        )
    to = u.update_to or u.newest
    after = u.newest if u.update_to else None
    if u.update_to:
        line = f"{to} is your team's newest build in this line"
    elif to:
        line = f"No newer build in this line; {to} is your team's newest build"
    else:
        line = "No newer build of your team's in the catalog"

    def tag(t: str | None) -> ImageTag | None:
        return ImageTag(name=t, pushed_on=cat.builds[cat.at(k[0], t)].build_date) if t else None

    return currency.ImageCurrency(
        band=CurrencyBand.AMBER if to else CurrencyBand.GREEN,
        provider=CUSTOM_PROVIDER,
        update_to=tag(to),
        newer_line=tag(after),
        note=f"{CUSTOM_NOTE}\n{line}.",
    )


def base_key(k: Key, cat: Catalog) -> Key | None:
    """A custom build's base build, or None (an external build, no base, not in the catalog)."""
    build = cat.builds.get(k)
    if build is None or cat.source(k[0]) != ImageSource.CUSTOM or build.base_build is None:
        return None
    return cat.resolve(build.base_build)


def carried(k: Key | None, product_id: str, cat: Catalog) -> str | None:
    """The version of a product a build carries (through its base chain), or None."""
    if k is None or k not in cat.builds:
        return None
    return next((x.version for x in builds.contents(k, cat) if x.product_id == product_id), None)


def _is_newer(a: str | None, b: str | None) -> bool:
    va, vb = versions.parse(a), versions.parse(b)
    return va is not None and vb is not None and va.key > vb.key


# --- The image's support ---


def rollup_contents(
    inside: Sequence[EvaluatedInstallation], source: ImageSource | None
) -> list[EvaluatedInstallation]:
    """The contents an image's support rolls up from: a custom build's added software with
    no usable support date is left out, so the image is never Unknown because of it (its own
    row still is)."""
    if source != ImageSource.CUSTOM:
        return list(inside)
    return [
        e
        for e in inside
        if not (e.build_origin == "added" and e.support_ends_band == SupportEndsBand.GRAY)
    ]


def _support(inside: Sequence[EvaluatedInstallation]) -> tuple[SupportEndsBand, date | None]:
    band = policy.worst_support_ends_band(e.support_ends_band for e in inside)
    if band == SupportEndsBand.GRAY:
        return band, None
    dates = [e.support_end_date for e in inside if e.support_ends_band == band]
    return band, min((d for d in dates if d), default=None)


def content_label(e: EvaluatedInstallation) -> str:
    """`Python 3.12.16`: a content's name and version."""
    return f"{e.product_display_name} {e.recorded_version or ''}".strip()


def support_from(rolled: Sequence[EvaluatedInstallation]) -> str | None:
    """D-81: the content that sets an image's support band: the earliest dated end in the
    worst band (as `_support` picks the date); for Unknown or No end yet, the first content
    in that band with no date."""
    band, end = _support(rolled)
    worst = [e for e in rolled if e.support_ends_band == band]
    pick = next((e for e in worst if end is not None and e.support_end_date == end), None)
    if pick is None:
        pick = next((e for e in worst if e.support_end_date is None), None)
    pick = pick or next(iter(worst), None)
    return content_label(pick) if pick else None


# --- The base build ---


def build_base(
    row: EvaluatedBaseImage,
    inside: Sequence[EvaluatedInstallation],
    cat: Catalog,
    *,
    names: Mapping[str, str],
    repositories: Mapping[str, str | None],
    tags: Mapping[str, ImageTagsEvidence],
    configs: image_config.Index = image_config.EMPTY,
) -> BuildBase | None:
    """The base under a custom build an instance runs, with its currency. `inside`: the
    build's evaluated contents (`build_origin` set)."""
    k = builds.row_key(row.product_id, row.tag, row.digest, row.build_label is not None)
    bk = base_key(k, cat)
    if bk is None or bk not in cat.builds:
        return None
    from_base = [e for e in inside if e.build_origin == "base"]
    source = cat.source(bk[0]) or ImageSource.EXTERNAL
    note: str | None = None
    hover: str | None = None
    if source == ImageSource.CUSTOM:
        cur = custom_currency(bk, cat)
    else:
        distro = next((e for e in from_base if e.is_os_layer), None)
        note, hover = configs.distro_note(
            bk[0],
            bk[1],
            tags.get(bk[0]),
            cat.builds[bk].digest,
            (distro.product_id, distro.product_display_name, distro.recorded_version)
            if distro
            else None,
        )
        reading, shipped = configs.read(
            bk[0],
            bk[1],
            ((e.product_id, e.product_display_name, e.recorded_version) for e in from_base),
            cat.builds[bk].digest,
        )
        cur = currency.image_currency(
            tag=bk[1],
            recorded_digest=cat.builds[bk].digest,
            repository=repositories.get(bk[0]),
            evidence=tags.get(bk[0]),
            contents_have_update=any(e.currency_band == CurrencyBand.AMBER for e in from_base),
            contents=[e.recorded_version for e in from_base],
            reading=reading,
            shipped=shipped,
        )
    image = names.get(row.product_id, row.product_id)
    base_name = names.get(bk[0], bk[0])
    to = cur.update_to.name if cur.update_to else None
    repull = f"re-pull {base_name}:{bk[1]} (ships {cur.ships})" if cur.ships else None
    # The image's newer build already runs this base (or a newer one of it): the rebuild
    # comes with that build.
    comes_with: str | None = None
    if to and row.update_to:
        nb = base_key(cat.at(row.product_id, row.update_to), cat)
        if (
            nb is not None
            and nb[0] == bk[0]
            and (
                nb[1] == to
                or builds.newer(
                    builds.BuildFacts(
                        nb[1], cat.builds[nb].build_date if nb in cat.builds else None
                    ),
                    builds.BuildFacts(to),
                )
                is True
            )
        ):
            comes_with = row.update_to
    band, end = _support(from_base)
    amber = cur.band == CurrencyBand.AMBER
    return BuildBase(
        installation_id=f"{row.installation_id}#base",
        product_id=bk[0],
        image_name=base_name,
        reference=builds.shown(bk, names),
        tag=bk[1],
        image_source=source,
        lifecycle_status=policy.most_urgent_lifecycle(e.lifecycle_status for e in from_base),
        support_ends_band=band,
        support_end_date=end,
        support_from=support_from(from_base),
        currency_band=cur.band,
        tag_provider=cur.provider,
        tags_url=cur.tags_url,
        update_to=to,
        newer_line_tag=cur.newer_line.name if cur.newer_line else None,
        tags_not_checked=cur.tags_not_checked,
        update_unconfirmed=cur.update_unconfirmed and comes_with is None,
        ships=cur.ships,
        line_version=cur.line_version,
        distro_note=note,
        distro_note_hover=hover,
        rebuilt=cur.rebuilt,
        no_longer_rebuilt=cur.no_longer_rebuilt,
        currency_note="\n".join(
            x
            for x in (
                cur.note,
                f"Comes with {image} {comes_with}, which already runs it" if comes_with else None,
                f"Rebuild {image} on {base_name} {to}" if amber and to and not comes_with else None,
                f"Rebuild {image} after a {repull}" if repull else None,
            )
            if x
        )
        or None,
        rebuild=(
            f"rebuild {image} on {base_name} {to}"
            if amber and to
            else f"rebuild {image} after a {repull}"
            if amber and repull
            else None
        ),
        comes_with=comes_with,
        counted=(amber or cur.update_unconfirmed) and comes_with is None,
    )


# --- Contents: through which layer each one upgrades ---


def mark(
    installations: Sequence[EvaluatedInstallation],
    rows: Sequence[EvaluatedBaseImage],
    cat: Catalog,
) -> list[EvaluatedInstallation]:
    """A custom build's contents with a confirmed newer version: from the base, through the
    base (or the image's newer build already on a newer base); added, through the image's
    newer build when it carries a newer version, else counted on its own."""
    by_ref = {
        b.installation_id: b for b in rows if b.build and b.image_source == ImageSource.CUSTOM
    }
    out: list[EvaluatedInstallation] = []
    for e in installations:
        b = by_ref.get(e.image_installation_id or "")
        if b is None or e.currency_band != CurrencyBand.AMBER:
            out.append(e)
            continue
        update: ImageUpdate | None = None
        through_base = False
        newer = carried(
            cat.at(b.product_id, b.update_to) if b.update_to else None, e.product_id, cat
        )
        if _is_newer(newer, e.recorded_version):
            update = ImageUpdate.UPGRADE_IMAGE
        elif e.build_origin == "base":
            through_base = True
            base = b.base
            if base is None:
                update = None  # a broken chain: the content keeps its own update
            elif base.tags_not_checked is not None and base.comes_with is None:
                update = ImageUpdate.TAGS_NOT_CHECKED
            elif base.currency_band == CurrencyBand.AMBER:
                update = ImageUpdate.UPGRADE_IMAGE
            else:
                update = ImageUpdate.NO_NEWER_TAG
        out.append(
            e.model_copy(update={"image_update": update, "through_base": through_base})
            if update
            else e
        )
    return out


def _shown(v: str) -> str:
    v = v.strip()
    return v[1:] if v[:1] in {"v", "V"} and v[1:2].isdigit() else v


def target(
    e: EvaluatedInstallation,
    b: EvaluatedBaseImage,
    cat: Catalog,
    *,
    names: Mapping[str, str],
    clears: Callable[[str], bool],
    base_named: Callable[[str], str | None],
) -> str:
    """A finding's upgrade target inside a custom build. `clears(version)`: that version of
    the content would have no finding; `base_named(tag)`: the content's version an external
    base's tag names (D-70), or None."""
    image = names.get(b.product_id, b.product_id)
    for t in (b.update_to, b.newer_line_tag):
        v = carried(cat.at(b.product_id, t) if t else None, e.product_id, cat)
        if t and v and v != e.recorded_version and clears(v):
            lead = "" if t == b.update_to else "no build in its line fixes it; "
            return f"{lead}{image} {t} brings {_shown(v)}"
    if e.build_origin != "base":
        if e.update_to:
            return f"upgrade to {_shown(e.update_to)}"
        return "no newer release known"
    base = b.base
    if base is None:
        return "its base build is not in the catalog"
    if base.tags_not_checked is not None:
        return f"tags not checked for {base.image_name}"
    custom = base.image_source == ImageSource.CUSTOM

    def named(t: str) -> str | None:
        return carried(cat.at(base.product_id, t), e.product_id, cat) if custom else base_named(t)

    if named(base.tag) is None:
        if base.update_to:
            return f"rebuild {image} on {base.image_name} {base.update_to} (newest in its line)"
        if base.ships:  # D-84
            return f"rebuild {image} after a re-pull of {base.reference} (ships {base.ships})"
        return f"no newer {base.image_name} tag in its line"
    for t in (base.update_to, base.newer_line_tag):
        v = named(t) if t else None
        if t and v and clears(v):
            lead = "" if t == base.update_to else "no base in its line fixes it; "
            return f"{lead}rebuild {image} on {base.image_name} {t}, which brings {_shown(v)}"
    if custom:
        return f"no newer {base.image_name} build fixes it"
    distro = image_tags.parse(base.tag).distro
    kind = f"-{distro} tag" if distro else "tag"
    needs = (
        "a newer distro"
        if e.is_os_layer
        else ("a newer line or distro" if distro else "a newer line")
    )
    return f"no {base.image_name} {kind} fixes it; the base needs {needs}"


# --- Counting and the Software page ---


def update_lines(base: BuildBase) -> currency.UpdateLines:
    """D-80 for a custom build's base: none when Gray or when the image's newer build
    already runs its newer tag (it comes with that build)."""
    if base.comes_with is not None or base.currency_band == CurrencyBand.GRAY:
        return currency.NO_UPDATE_LINES
    arrow = base.update_to if base.currency_band == CurrencyBand.AMBER else None
    return currency.tag_lines(
        base.tag, arrow, base.newer_line_tag, line_version=base.line_version, ships=base.ships
    )


def base_update_item(b: EvaluatedBaseImage) -> UpdateItem | None:
    """The base's entry in a rollup's updates list, once, unless the image's newer build
    already runs it. D-80: a newer line alone counts too."""
    base = b.base
    if base is None:
        return None
    lines = update_lines(base)
    if not base.counted and not any(lines):
        return None
    amber = base.currency_band == CurrencyBand.AMBER
    return UpdateItem(
        installation_id=base.installation_id,
        product_display_name=base.image_name,
        recorded_version=base.tag,
        update_to=base.update_to if amber else None,
        newer_line_release=base.newer_line_tag,
        unconfirmed=not any(lines),
        rebuild_of=names_image(b),
        same_line=lines.same_line,
        newer_line=lines.newer_line,
        ships=base.ships,
    )


def names_image(b: EvaluatedBaseImage) -> str:
    return b.reference.rsplit(":", 1)[0]


def bases(rows: Iterable[EvaluatedBaseImage]) -> list[BuildBase]:
    return [b.base for b in rows if b.base is not None]
