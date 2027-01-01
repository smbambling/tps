"""Container images a service runs, pure (D-73, replacing D-65's image platforms and D-68's
copied contents).

A service's build (`domain/service_builds.py`) or a chart's build expands into a reference
row: an installation whose product is a container image, with a tag. The products inside
the build are ordinary installations owned by that row (`owner_image_installation_id`), one
of them optionally marked as its distro (`is_os_layer`). The reference row has no lifecycle
of its own: its support end is the earliest of its contents' and it is never a finding.
Reference rows are never stored: a platform never holds an image, and a software set names
the build it runs.
"""

from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Literal

from tps.domain import build_upgrades, builds, currency, image_config, image_tags, policy
from tps.domain.builds import Catalog
from tps.domain.image_tags import less_precise
from tps.schemas.common import (
    CurrencyBand,
    EvidenceValidity,
    ImageSource,
    ImageUpdate,
    SupportEndsBand,
)
from tps.schemas.evidence import ImageTagsEvidence
from tps.schemas.inventory import SoftwareInstallation
from tps.schemas.snapshot import (
    EvaluatedBaseImage,
    EvaluatedInstallation,
    UpdateItem,
)

ROLLUP_NOTE = "From the products inside it: the earliest support end among them"
CUSTOM_NOTE = build_upgrades.CUSTOM_NOTE
PIN_HINT = "Pin the distro, such as -slim-bookworm, and add it as content marked as the distro."


def references(items: Iterable[SoftwareInstallation]) -> list[SoftwareInstallation]:
    """The reference rows (a build's), in order."""
    return [i for i in items if i.base_image is not None]


def contents(items: Iterable[SoftwareInstallation], ref_id: str) -> list[SoftwareInstallation]:
    return [i for i in items if i.owner_image_installation_id == ref_id]


def reference_label(repository: str | None, product_id: str, tag: str) -> str:
    """`python:3.12.16-slim`: the repository's last path segment and the tag."""
    name = (repository or product_id).rstrip("/").rsplit("/", 1)[-1]
    return f"{name}:{tag}"


def full_reference(repository: str | None, product_id: str, tag: str, digest: str | None) -> str:
    """`docker.io/library/python:3.12.16-slim@sha256:…`."""
    repo = (repository or product_id).rstrip("/")
    return f"{repo}:{tag}" + (f"@{digest}" if digest else "")


# --- Preview rules (blocking issues, D-73) ---


def problems(
    items: Sequence[SoftwareInstallation],
    image_products: frozenset[str],
    where: Literal["platform", "set"],
) -> list[tuple[str, str, list[str]]]:
    """(code, message, affected IDs) blocking issues for a platform's or a software set's
    installations: a container image is never stored as a typed row (base images and their
    copied contents are gone, D-73); a platform never holds an image; a set's image is the
    build it names, never software or a runtime dependency (a chart's build row is M56's)."""
    out: list[tuple[str, str, list[str]]] = []
    typed = [
        i.installation_id
        for i in items
        if i.base_image is not None or i.owner_image_installation_id is not None
    ]
    if typed:
        out.append(
            (
                "image_row_not_build",
                "Container images and their contents are recorded as builds in the Catalog: "
                + (
                    "a service runs them, never a platform."
                    if where == "platform"
                    else "choose the image and build this software set runs."
                ),
                typed,
            )
        )
    as_software = [
        i.installation_id
        for i in items
        if (
            i.base_image is None
            and i.product_id in image_products
            and (where == "platform" or i.owner_chart_installation_id is None)
        )
        or any(d.product_id in image_products for d in i.runtime_dependencies)
    ]
    if as_software:
        out.append(
            (
                "platform_holds_image" if where == "platform" else "image_as_software",
                "A platform never holds a container image: a service runs it (choose the image "
                "on the service's software set)."
                if where == "platform"
                else "A container image is the build this software set runs (Image and build), "
                "never software, content or a runtime dependency.",
                as_software,
            )
        )
    return out


# --- Evaluation (the reference rows' rollups) ---


def evaluated_base_images(
    refs: Sequence[SoftwareInstallation],
    evaluated: Sequence[EvaluatedInstallation],
    *,
    names: Mapping[str, str],
    repositories: Mapping[str, str | None],
    image_tags: Mapping[str, ImageTagsEvidence] | None = None,
    sources: Mapping[str, ImageSource] | None = None,
    catalog: Catalog | None = None,
    configs: image_config.Index = image_config.EMPTY,
) -> list[EvaluatedBaseImage]:
    """One row per reference: its support end is the earliest of its contents' (the
    contents' worst band and that band's date, as a platform rollup), never a finding. Its
    version currency is its tag's, from the registry's tags (D-72); a custom image's tags
    are never asked of a registry: its newer builds come from the catalog (D-73, M55)."""
    out: list[EvaluatedBaseImage] = []
    for ref in refs:
        assert ref.base_image is not None
        inside = [e for e in evaluated if e.image_installation_id == ref.installation_id]
        source = (sources or {}).get(ref.product_id)
        # M55: never Unknown because the team's added software has no support date.
        rolled = build_upgrades.rollup_contents(inside, source)
        band = policy.worst_support_ends_band(e.support_ends_band for e in rolled)
        # The earliest dated end among the contents with the worst band (D-65), so the date
        # never sits beside a band it didn't produce (D-37).
        dates = [e.support_end_date for e in rolled if e.support_ends_band == band]
        end = min((d for d in dates if d), default=None) if band != SupportEndsBand.GRAY else None
        distro = next((e for e in inside if e.is_os_layer), None)
        repo = repositories.get(ref.product_id)
        b = ref.base_image
        contents = [e for e in inside if e.kind != "runtime_dependency"]
        reading, shipped = configs.read(
            ref.product_id,
            b.tag,
            ((e.product_id, e.product_display_name, e.recorded_version) for e in contents),
            b.digest,
        )
        # D-90 §2: what the overwritten tag ships, per content, when the tag is its line.
        read_versions = (
            {
                e.installation_id: s.variable.value
                for e in contents
                for s in shipped
                if s.newer and s.product_id == e.product_id
            }
            if source != ImageSource.CUSTOM
            and less_precise(b.tag, (e.recorded_version for e in contents))
            else {}
        )
        cur = (
            build_upgrades.custom_currency(
                builds.row_key(ref.product_id, b.tag, b.digest, b.tag_repeated), catalog
            )
            if source == ImageSource.CUSTOM and catalog is not None
            else currency.ImageCurrency(note=CUSTOM_NOTE)
            if source == ImageSource.CUSTOM
            else currency.image_currency(
                tag=b.tag,
                recorded_digest=b.digest,
                repository=repo,
                evidence=(image_tags or {}).get(ref.product_id),
                contents_have_update=any(e.currency_band == CurrencyBand.AMBER for e in inside),
                contents=[e.recorded_version for e in contents],
                reading=reading,
                shipped=shipped,
            )
        )
        note, hover = (
            configs.distro_note(
                ref.product_id,
                b.tag,
                (image_tags or {}).get(ref.product_id),
                b.digest,
                (distro.product_id, distro.product_display_name, distro.recorded_version)
                if distro
                else None,
            )
            if source != ImageSource.CUSTOM
            else (None, None)
        )
        out.append(
            EvaluatedBaseImage(
                installation_id=ref.installation_id,
                product_id=ref.product_id,
                product_display_name=names.get(ref.product_id, ref.product_id),
                repository=repo,
                tag=b.tag,
                digest=b.digest,
                build_label=(
                    builds.label(builds.row_key(ref.product_id, b.tag, b.digest, True))
                    if b.tag_repeated
                    else None
                ),
                reference=reference_label(repo, ref.product_id, b.tag),
                full_reference=full_reference(repo, ref.product_id, b.tag, b.digest),
                content_ids=[e.installation_id for e in inside if e.kind != "runtime_dependency"],
                distro_installation_id=distro.installation_id if distro else None,
                distro_known=distro is not None,
                lifecycle_status=policy.most_urgent_lifecycle(e.lifecycle_status for e in rolled),
                support_ends_band=band,
                support_end_date=end,
                support_from=build_upgrades.support_from(rolled),
                currency_band=cur.band,
                tag_provider=cur.provider,
                tags_url=cur.tags_url,
                update_to=cur.update_to.name if cur.update_to else None,
                update_to_pushed_on=cur.update_to.pushed_on if cur.update_to else None,
                newer_line_tag=cur.newer_line.name if cur.newer_line else None,
                newer_line_pushed_on=cur.newer_line.pushed_on if cur.newer_line else None,
                tags_not_checked=cur.tags_not_checked,
                update_unconfirmed=cur.update_unconfirmed,
                ships=cur.ships,
                line_version=cur.line_version,
                read_versions=read_versions,
                distro_note=note,
                distro_note_hover=hover,
                rebuilt=cur.rebuilt,
                no_longer_rebuilt=cur.no_longer_rebuilt,
                currency_note=cur.note,
                image_source=source,
            )
        )
    return out


def mark_contents(
    installations: Sequence[EvaluatedInstallation], base_images: Sequence[EvaluatedBaseImage]
) -> list[EvaluatedInstallation]:
    """D-72: a content's newer version comes with its image: it keeps the fact and says
    what the image's tags show, and it counts through the image, never on its own."""
    by_ref = {b.installation_id: b for b in base_images}
    out: list[EvaluatedInstallation] = []
    for e in installations:
        b = by_ref.get(e.image_installation_id or "")
        # D-73: a custom image's contents keep their own updates (its builds are the team's).
        if (
            b is not None
            and b.image_source != ImageSource.CUSTOM
            and e.currency_band == CurrencyBand.AMBER
        ):
            e = e.model_copy(update={"image_update": content_update(b)})
        if b is not None and e.installation_id in b.read_versions:
            e = e.model_copy(update={"read_version": b.read_versions[e.installation_id]})
        out.append(e)
    return out


def content_update(b: EvaluatedBaseImage) -> ImageUpdate:
    # M56: a chart build with no chart comparison counts once, unconfirmed, as unchecked tags.
    if b.tags_not_checked is not None or (
        b.update_unconfirmed and b.currency_band != CurrencyBand.AMBER
    ):
        return ImageUpdate.TAGS_NOT_CHECKED
    if b.currency_band == CurrencyBand.AMBER:
        return ImageUpdate.UPGRADE_IMAGE
    return ImageUpdate.NO_NEWER_TAG


def image_name(b: EvaluatedBaseImage) -> str:
    """The image as its row names it (`postgres`), not the catalog product's name."""
    return b.reference.rsplit(":", 1)[0]


def content_target(
    e: EvaluatedInstallation,
    b: EvaluatedBaseImage,
    *,
    named: Callable[[str], str | None],
    clears: Callable[[str], bool],
) -> str:
    """M52 (D-72, amends D-54): a content's upgrade target is its image, never the product
    on its own. `named(tag)`: the version of this content a tag names (D-70), or None;
    `clears(version)`: that version would have no finding. A fix is claimed only where a tag
    names the content; the distro is never changed for the user."""
    if b.tags_not_checked is not None:
        return "tags not checked"
    if b.update_basis == "chart":
        # M56 (D-34): a chart's build upgrades only through its chart.
        if b.update_to:
            return f"chart {b.chart_version} brings {image_name(b)} {b.update_to}"
        return (
            "no chart comparison"
            if b.currency_band == CurrencyBand.GRAY
            else (f"chart {b.chart_version} brings no newer {image_name(b)} tag")
        )
    if named(b.tag) is None:
        if b.update_to:
            return f"upgrade the image (newest in its line: {b.update_to})"
        if b.ships:  # D-84: the build steps say what a re-pull brings; never claimed a fix
            return f"re-pull {image_name(b)}:{b.tag} (ships {b.ships})"
        return "no newer tag in the image's line"
    name = image_name(b)
    for tag in (b.update_to, b.newer_line_tag):
        version = named(tag) if tag else None
        if tag and version and clears(version):
            lead = "" if tag == b.update_to else "no tag in its line fixes it; "
            return f"{lead}{name} {tag} brings {version}"
    distro = image_tags.parse(b.tag).distro
    tags = f"-{distro} tag" if distro else "tag"
    if e.is_os_layer:
        needs = "a newer distro"
    else:
        needs = "a newer line or distro" if distro else "a newer line"
    return f"no {tags} fixes it; the image needs {needs}"


def update_lines(b: EvaluatedBaseImage) -> currency.UpdateLines:
    """D-80 for an image row: its arrow's line against the installed tag's (a registry tag,
    the team's build, or an external chart's default), and its parentheses. None for Gray
    (tags not checked, no comparison) or a newer tag the custom chart's own update brings
    (D-78: it counts through the chart)."""
    if b.chart_comes_with is not None or b.currency_band == CurrencyBand.GRAY:
        return currency.NO_UPDATE_LINES
    arrow = b.update_to if b.currency_band == CurrencyBand.AMBER else None
    return currency.tag_lines(
        b.tag, arrow, b.newer_line_tag, line_version=b.line_version, ships=b.ships
    )


def comes_through_image(e: EvaluatedInstallation, b: EvaluatedBaseImage | None) -> bool:
    """D-80: a content whose newer versions come only with its image: inside an external
    image (D-72), or from a custom build's base (M55). Software a custom build adds keeps
    its own updates (D-73)."""
    if b is None:
        return False
    return b.image_source != ImageSource.CUSTOM or e.build_origin == "base"


def classified_installations(
    installations: Sequence[EvaluatedInstallation], base_images: Sequence[EvaluatedBaseImage]
) -> list[EvaluatedInstallation]:
    """Each row with its D-80 facts; a content that comes through its image has neither,
    whether its newer version is the arrow or only a newer line (`1.30.9 (1.31.11)`)."""
    by_ref = {b.installation_id: b for b in base_images}
    out: list[EvaluatedInstallation] = []
    for e in installations:
        if comes_through_image(e, by_ref.get(e.image_installation_id or "")):
            e = e.model_copy(update={"same_line_update": False, "newer_line_update": False})
        else:
            e = currency.classified(e)
        out.append(e)
    return out


def classified(b: EvaluatedBaseImage) -> EvaluatedBaseImage:
    """The image row and (M55) its base with their D-80 facts set."""
    lines = update_lines(b)
    base = b.base
    if base is not None:
        bl = build_upgrades.update_lines(base)
        base = base.model_copy(
            update={"same_line_update": bl.same_line, "newer_line_update": bl.newer_line}
        )
    return b.model_copy(
        update={
            "same_line_update": lines.same_line,
            "newer_line_update": lines.newer_line,
            "base": base,
        }
    )


def update_item(b: EvaluatedBaseImage) -> UpdateItem | None:
    """The image's entry in a rollup's updates list: its newer tag or newer line (D-80), or
    (tags not checked while a content has a newer version) one unconfirmed entry. D-78: none
    when the custom chart's own update already brings the newer tag (it counts through the
    chart)."""
    if b.chart_comes_with is not None:
        return None
    lines = update_lines(b)
    if not any(lines) and not b.update_unconfirmed:
        return None
    return UpdateItem(
        installation_id=b.installation_id,
        product_display_name=image_name(b),
        recorded_version=b.tag,
        update_to=b.update_to if b.currency_band == CurrencyBand.AMBER else None,
        newer_line_release=b.newer_line_tag,
        unconfirmed=not any(lines),
        update_basis=b.update_basis,
        chart_version=b.chart_version,
        same_line=lines.same_line,
        newer_line=lines.newer_line,
        ships=b.ships,
    )


def as_installation(b: EvaluatedBaseImage) -> EvaluatedInstallation:
    """A build use as a Software page row (D-66 note): the tag as its version (D-86: with a
    copy's short digest, so copies stay apart), its
    contents' rollup as its status, and (D-72) its tag's currency. Only `report.software_rows`
    and the Platforms Software filter use it; it is never a finding, and only its update
    counts (its contents' support bands count instead of its own). D-78: a newer tag the
    custom chart's update already brings is not the row's update (as M55's base)."""
    band = CurrencyBand.GREEN if b.chart_comes_with else b.currency_band
    update_to = None if b.chart_comes_with else b.update_to
    return EvaluatedInstallation(
        installation_id=b.installation_id,
        kind="base_image",
        product_id=b.product_id,
        product_display_name=b.product_display_name,
        recorded_version=b.build_label or b.tag,  # D-86: a copy by its digest
        provenance="manual",
        evidence_validity=EvidenceValidity.VALID,
        owner_chart_installation_id=None,
        is_os_layer=False,
        image_installation_id=b.installation_id,
        lifecycle_status=b.lifecycle_status,
        lifecycle_note=ROLLUP_NOTE,
        lifecycle_line=None,
        support_ends_band=b.support_ends_band,
        support_end_date=b.support_end_date,
        support_end_rule=None,
        support_from=b.support_from,
        currency_band=band,
        release_provider=b.tag_provider,
        update_to=update_to,
        update_to_url=b.tags_url if update_to else None,
        newer_line_release=b.newer_line_tag,
        currency_note=b.currency_note,
        update_unconfirmed=b.update_unconfirmed and not b.chart_comes_with,
        tags_not_checked=b.tags_not_checked,
        ships=None if b.chart_comes_with else b.ships,
        distro_note=b.distro_note,
        distro_note_hover=b.distro_note_hover,
        same_line_update=update_lines(b).same_line,
        newer_line_update=update_lines(b).newer_line,
        sort_key=policy.installation_sort_key(
            lifecycle_status=b.lifecycle_status,
            is_os_layer=False,
            support_end_date=b.support_end_date,
            currency_band=band,
            name=b.reference,
        ),
    )


def base_as_installation(b: EvaluatedBaseImage) -> EvaluatedInstallation | None:
    """M55 (D-73): a custom build's base as a Software page row of the base image (`python`
    under `arin-irrd4:2026.11.3`): its tag, the rollup of the contents from it, and its
    newer tag only when it counts on its own (not when the image's newer build runs it)."""
    base = b.base
    if base is None:
        return None
    counted = base.counted and base.currency_band == CurrencyBand.AMBER
    # A newer tag the image's newer build already runs is not this row's update.
    band = CurrencyBand.GREEN if base.comes_with else base.currency_band
    return EvaluatedInstallation(
        installation_id=base.installation_id,
        kind="base_image",
        product_id=base.product_id,
        product_display_name=base.image_name,
        recorded_version=base.tag,
        provenance="manual",
        evidence_validity=EvidenceValidity.VALID,
        owner_chart_installation_id=None,
        is_os_layer=False,
        image_installation_id=b.installation_id,
        lifecycle_status=base.lifecycle_status,
        lifecycle_note=ROLLUP_NOTE,
        lifecycle_line=None,
        support_ends_band=base.support_ends_band,
        support_end_date=base.support_end_date,
        support_end_rule=None,
        support_from=base.support_from,
        currency_band=band,
        release_provider=base.tag_provider,
        update_to=base.update_to if counted else None,
        update_to_url=base.tags_url if counted else None,
        newer_line_release=base.newer_line_tag,
        currency_note=base.currency_note,
        update_unconfirmed=base.update_unconfirmed and base.counted,
        tags_not_checked=base.tags_not_checked,
        ships=base.ships if base.counted else None,
        distro_note=base.distro_note,
        distro_note_hover=base.distro_note_hover,
        same_line_update=build_upgrades.update_lines(base).same_line,
        newer_line_update=build_upgrades.update_lines(base).newer_line,
        sort_key=policy.installation_sort_key(
            lifecycle_status=base.lifecycle_status,
            is_os_layer=False,
            support_end_date=base.support_end_date,
            currency_band=band,
            name=base.reference,
        ),
    )


def as_installations(b: EvaluatedBaseImage) -> list[EvaluatedInstallation]:
    """A reference row and (M55) its build's base, as Software page rows."""
    base = base_as_installation(b)
    return [as_installation(b), *([base] if base else [])]
