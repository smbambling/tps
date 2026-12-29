"""Container images and their base images (D-65), pure.

An image platform (category `image`) records each stage of its build as a base image
reference row: an installation whose product is a container image repository, with a tag,
role (final or build) and optional stage name. The products inside a base image are
ordinary installations owned by that row (`owner_image_installation_id`), one of them
optionally marked as its distro (`is_os_layer`). The reference row has no lifecycle of its
own: its support end is the earliest of its contents' and it is never a finding itself.
"""

from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Literal

from tps.domain import build_upgrades, currency, image_tags, policy
from tps.domain.builds import Catalog
from tps.schemas.common import (
    BaseImageRole,
    CurrencyBand,
    EvidenceValidity,
    ImageSource,
    ImageUpdate,
    PlatformCategory,
    SupportEndsBand,
)
from tps.schemas.evidence import ImageTagsEvidence
from tps.schemas.inventory import PlatformDraft, SoftwareInstallation
from tps.schemas.snapshot import (
    EvaluatedBaseImage,
    EvaluatedInstallation,
    EvaluatedPlatform,
    UpdateItem,
)

ROLLUP_NOTE = "From the products inside it: the earliest support end among them"
CUSTOM_NOTE = build_upgrades.CUSTOM_NOTE
PIN_HINT = "Pin the distro, such as -slim-bookworm, and add it as content marked as the distro."


def is_image(p: PlatformDraft | EvaluatedPlatform) -> bool:
    return p.category == PlatformCategory.IMAGE.value


def record_kind(p: EvaluatedPlatform) -> Literal["platform", "image"]:
    """D-66: an image platform is its own kind in reports; "platform" excludes images."""
    return "image" if is_image(p) else "platform"


def references(items: Iterable[SoftwareInstallation]) -> list[SoftwareInstallation]:
    """The base image reference rows, final stage first, then in recorded order."""
    refs = [i for i in items if i.base_image is not None]
    return sorted(refs, key=lambda i: 0 if _role(i) == BaseImageRole.FINAL else 1)


def _role(i: SoftwareInstallation) -> BaseImageRole | None:
    return i.base_image.role if i.base_image else None


def contents(items: Iterable[SoftwareInstallation], ref_id: str) -> list[SoftwareInstallation]:
    return [i for i in items if i.owner_image_installation_id == ref_id]


def tools(items: Iterable[SoftwareInstallation]) -> list[SoftwareInstallation]:
    """Installations that are neither a reference row nor inside a base image."""
    return [i for i in items if i.base_image is None and i.owner_image_installation_id is None]


def distro_unknown(items: Sequence[SoftwareInstallation]) -> list[str]:
    """Reference rows with no content marked as their distro (Missing data, D-65)."""
    return [
        r.installation_id
        for r in references(items)
        if not any(i.is_os_layer for i in contents(items, r.installation_id))
    ]


def reference_label(repository: str | None, product_id: str, tag: str) -> str:
    """`python:3.12.16-slim`: the repository's last path segment and the tag."""
    name = (repository or product_id).rstrip("/").rsplit("/", 1)[-1]
    return f"{name}:{tag}"


def full_reference(
    repository: str | None, product_id: str, tag: str, registry: str | None, digest: str | None
) -> str:
    """`docker.io/library/python:3.12.16-slim@sha256:…`; a registry mirror replaces the
    repository's host part."""
    repo = (repository or product_id).rstrip("/")
    if registry:
        repo = f"{registry.rstrip('/')}/{repo.rsplit('/', 1)[-1]}"
    return f"{repo}:{tag}" + (f"@{digest}" if digest else "")


# --- Preview rules (blocking issues, D-65) ---


def problems(
    draft: PlatformDraft, image_products: frozenset[str]
) -> list[tuple[str, str, list[str]]]:
    """(code, message, affected IDs) blocking issues for a platform draft's base images."""
    out: list[tuple[str, str, list[str]]] = []
    items = draft.installations
    refs = [i for i in items if i.base_image is not None]
    if refs and not is_image(draft):
        out.append(
            (
                "base_image_not_image",
                "Base images belong to image platforms; set the category to Container image.",
                [i.installation_id for i in refs],
            )
        )
    if is_image(draft):
        finals = [i.installation_id for i in refs if _role(i) == BaseImageRole.FINAL]
        if len(finals) != 1:
            out.append(
                (
                    "image_final_stage",
                    "An image has exactly one final stage: add its base image."
                    if not finals
                    else "An image has exactly one final stage; mark the others as build stages.",
                    finals,
                )
            )
    out.extend(_shared_problems(items, image_products, "platform"))
    stages = Counter(
        (i.base_image.stage_name or "").strip().casefold()
        for i in refs
        if i.base_image and (i.base_image.stage_name or "").strip()
    )
    repeated = sorted(k for k, n in stages.items() if n > 1)
    if repeated:
        out.append(("duplicate_stage_name", "Two base images have the same stage name.", repeated))
    return out


def set_problems(
    items: Sequence[SoftwareInstallation], image_products: frozenset[str]
) -> list[tuple[str, str, list[str]]]:
    """D-68: blocking issues for the container images on one software set (a service
    instance's software). A running container has one image: no build stages, no stage names."""
    out: list[tuple[str, str, list[str]]] = []
    staged = [
        i.installation_id
        for i in items
        if i.base_image is not None
        and (i.base_image.role != BaseImageRole.FINAL or (i.base_image.stage_name or "").strip())
    ]
    if staged:
        out.append(
            (
                "container_image_stage",
                "A running container has one image: build stages and stage names belong to "
                "image platforms.",
                staged,
            )
        )
    out.extend(_shared_problems(items, image_products, "set"))
    charted = [
        i.installation_id
        for i in items
        if (i.base_image is not None or i.owner_image_installation_id is not None)
        and i.owner_chart_installation_id is not None
    ]
    if charted:
        out.append(
            (
                "container_image_chart",
                "A container image and its contents are recorded beside the charts, never "
                "under one.",
                charted,
            )
        )
    return out


def _shared_problems(
    items: Sequence[SoftwareInstallation],
    image_products: frozenset[str],
    where: Literal["platform", "set"],
) -> list[tuple[str, str, list[str]]]:
    """D-65's rules shared by image platforms and software sets (D-68)."""
    out: list[tuple[str, str, list[str]]] = []
    refs = [i for i in items if i.base_image is not None]
    ref_ids = {i.installation_id for i in refs}
    wrong_product = [i.installation_id for i in refs if i.product_id not in image_products]
    if wrong_product:
        out.append(
            (
                "base_image_product",
                "A base image's product must be a container image from the catalog.",
                wrong_product,
            )
        )
    as_software = [
        i.installation_id
        for i in items
        # M56: a chart's component naming an image is a build reference (`chart_builds`).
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
                "image_as_software",
                "A container image is added under Base images, never as software or content."
                if where == "platform"
                else "A container image is added with Add container image, never as software, "
                "content or a runtime dependency.",
                as_software,
            )
        )
    orphans = [
        i.installation_id
        for i in items
        if i.owner_image_installation_id is not None
        and (i.owner_image_installation_id not in ref_ids or i.base_image is not None)
    ]
    if orphans:
        out.append(
            (
                "unknown_base_image",
                "The owning base image is not on this platform."
                if where == "platform"
                else "The owning container image is not in this software set.",
                orphans,
            )
        )
    for ref in refs:
        distros = [i.installation_id for i in contents(items, ref.installation_id) if i.is_os_layer]
        if len(distros) > 1:
            out.append(
                (
                    "base_image_two_distros",
                    f"Base image {ref.installation_id} has more than one content marked as "
                    "its distro.",
                    distros,
                )
            )
    return out


def listed_beside(items: Sequence[SoftwareInstallation]) -> list[str]:
    """D-68: plain rows (not inside an image, not a reference) whose product is also inside a
    container image on the same software set; the preview warns, as the image replaces them."""
    inside = {i.product_id for i in items if i.owner_image_installation_id is not None}
    return [
        i.installation_id
        for i in items
        if i.base_image is None and i.owner_image_installation_id is None and i.product_id in inside
    ]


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
        cur = (
            build_upgrades.custom_currency((ref.product_id, b.tag.strip()), catalog)
            if source == ImageSource.CUSTOM and catalog is not None
            else currency.ImageCurrency(note=CUSTOM_NOTE)
            if source == ImageSource.CUSTOM
            else currency.image_currency(
                tag=b.tag,
                recorded_digest=b.digest,
                repository=repo,
                evidence=(image_tags or {}).get(ref.product_id),
                contents_have_update=any(e.currency_band == CurrencyBand.AMBER for e in inside),
            )
        )
        out.append(
            EvaluatedBaseImage(
                installation_id=ref.installation_id,
                product_id=ref.product_id,
                product_display_name=names.get(ref.product_id, ref.product_id),
                repository=repo,
                tag=b.tag,
                registry=b.registry,
                digest=b.digest,
                role=b.role,
                stage_name=b.stage_name,
                reference=reference_label(repo, ref.product_id, b.tag),
                full_reference=full_reference(repo, ref.product_id, b.tag, b.registry, b.digest),
                content_ids=[e.installation_id for e in inside if e.kind != "runtime_dependency"],
                distro_installation_id=distro.installation_id if distro else None,
                distro_known=distro is not None,
                lifecycle_status=policy.most_urgent_lifecycle(e.lifecycle_status for e in rolled),
                support_ends_band=band,
                support_end_date=end,
                currency_band=cur.band,
                tag_provider=cur.provider,
                tags_url=cur.tags_url,
                update_to=cur.update_to.name if cur.update_to else None,
                update_to_pushed_on=cur.update_to.pushed_on if cur.update_to else None,
                newer_line_tag=cur.newer_line.name if cur.newer_line else None,
                newer_line_pushed_on=cur.newer_line.pushed_on if cur.newer_line else None,
                tags_not_checked=cur.tags_not_checked,
                update_unconfirmed=cur.update_unconfirmed,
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


def update_item(b: EvaluatedBaseImage) -> UpdateItem | None:
    """The image's entry in a rollup's updates list: its newer tag, or (tags not checked
    while a content has a newer version) one unconfirmed entry."""
    if b.currency_band != CurrencyBand.AMBER and not b.update_unconfirmed:
        return None
    return UpdateItem(
        installation_id=b.installation_id,
        product_display_name=image_name(b),
        recorded_version=b.tag,
        update_to=b.update_to if b.currency_band == CurrencyBand.AMBER else None,
        newer_line_release=b.newer_line_tag,
        unconfirmed=b.currency_band != CurrencyBand.AMBER,
        update_basis=b.update_basis,
        chart_version=b.chart_version,
    )


def as_installation(b: EvaluatedBaseImage) -> EvaluatedInstallation:
    """A base image use as a Software page row (D-66 note): the tag as its version, its
    contents' rollup as its status, and (D-72) its tag's currency. Only `report.software_rows`
    and the Platforms Software filter use it; it is never a finding, and only its update
    counts (its contents' support bands count instead of its own)."""
    return EvaluatedInstallation(
        installation_id=b.installation_id,
        kind="base_image",
        product_id=b.product_id,
        product_display_name=b.product_display_name,
        recorded_version=b.tag,
        provenance="manual",
        evidence_validity=EvidenceValidity.VALID,
        owner_chart_installation_id=None,
        is_os_layer=False,
        image_installation_id=b.installation_id,
        image_role=b.role,
        lifecycle_status=b.lifecycle_status,
        lifecycle_note=ROLLUP_NOTE,
        support_ends_band=b.support_ends_band,
        support_end_date=b.support_end_date,
        support_end_rule=None,
        currency_band=b.currency_band,
        release_provider=b.tag_provider,
        update_to=b.update_to,
        update_to_url=b.tags_url if b.update_to else None,
        newer_line_release=b.newer_line_tag,
        currency_note=b.currency_note,
        update_unconfirmed=b.update_unconfirmed,
        tags_not_checked=b.tags_not_checked,
        sort_key=policy.installation_sort_key(
            lifecycle_status=b.lifecycle_status,
            is_os_layer=False,
            support_end_date=b.support_end_date,
            currency_band=b.currency_band,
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
        image_role=b.role,
        lifecycle_status=base.lifecycle_status,
        lifecycle_note=ROLLUP_NOTE,
        support_ends_band=base.support_ends_band,
        support_end_date=base.support_end_date,
        support_end_rule=None,
        currency_band=band,
        release_provider=base.tag_provider,
        update_to=base.update_to if counted else None,
        update_to_url=base.tags_url if counted else None,
        newer_line_release=base.newer_line_tag,
        currency_note=base.currency_note,
        update_unconfirmed=base.update_unconfirmed and base.counted,
        tags_not_checked=base.tags_not_checked,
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
