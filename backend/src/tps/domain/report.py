"""Report views over a snapshot (pure): team filter, rollups, findings, Software rows,
Completed work, Where to focus, pagination. Summary is `domain/home.py`, Priorities
`domain/priorities.py` (D-53)."""

from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from typing import Any, Literal, NamedTuple

from tps.domain import currency, focus, images, policy, work_months
from tps.schemas.common import (
    BusinessCriticality,
    CurrencyBand,
    CustomerFacing,
    FindingCode,
    JiraWorkType,
    PackageType,
    PlatformCategory,
    SummaryStatus,
    SupportEndsBand,
    UpdateLine,
    WorkFilter,
)
from tps.schemas.evidence import JiraWorkSummary
from tps.schemas.report import (
    AttentionItem,
    CompletedWorkRow,
    CompletedWorkSort,
    CompletedWorkView,
    Finding,
    FocusItem,
    FocusKind,
    HostedInstance,
    ImageContent,
    ObomHost,
    Page,
    PlatformDetail,
    PlatformsView,
    ProductDetail,
    RecordStatus,
    RecordStatuses,
    ServiceDetail,
    ServiceSoftwareCounts,
    ServicesView,
    SnapshotMeta,
    SoftwareFilter,
    SoftwareRow,
    SoftwareUsage,
    SoftwareView,
    SummaryCard,
    SummaryPart,
    WorkMixEntry,
)
from tps.schemas.snapshot import (
    EvaluatedInstallation,
    EvaluatedInstance,
    EvaluatedPlatform,
    EvaluatedService,
    ReportRollup,
    ReportSnapshot,
)

DEFAULT_PAGE_SIZE = 50


def meta(snap: ReportSnapshot) -> SnapshotMeta:
    return SnapshotMeta(
        snapshot_id=snap.snapshot_id,
        assessment_date=snap.assessment_date,
        generated_at=snap.generated_at,
        evidence_refreshed_at=snap.evidence_refreshed_at,
        build_warnings=snap.build_warnings,
        teams=snap.teams,
    )


def _team_ok(team_id: str, team_filter: str | None) -> bool:
    return team_filter is None or team_id == team_filter


def _criticality_ok(
    r: EvaluatedPlatform | EvaluatedService, criticality: BusinessCriticality | None
) -> bool:
    """D-53: Summary's Risk by criticality opens the list at one criticality."""
    return criticality is None or r.assessment.business_criticality == criticality


def version_label(i: EvaluatedInstallation) -> str | None:
    """major.minor of the recorded version (no leading v), else the version as recorded."""
    if i.recorded_version is None:
        return None
    line = policy.minor_line(i.recorded_version.strip().removeprefix("v"))
    return f"{line[0]}.{line[1]}" if line else i.recorded_version.strip().removeprefix("v")


def version_name(i: EvaluatedInstallation) -> str:
    v = version_label(i)
    return f"{i.product_display_name} {v}" if v else i.product_display_name


def _software_ok(
    installations: Iterable[EvaluatedInstallation], software: SoftwareFilter | None
) -> bool:
    """D-53: the Support roadmap opens a list at one product (optionally its version
    line, major.minor). A record's own installations only, never its host's."""
    return software is None or any(
        i.product_id == software.product_id
        and (software.version is None or version_label(i) == software.version)
        for i in installations
    )


def software_filter(
    snap: ReportSnapshot, product_id: str | None, version: str | None
) -> SoftwareFilter | None:
    """The list pages' Software filter, named from the catalog (the chip's text)."""
    if not product_id:
        return None
    name = next((p.display_name for p in snap.products if p.product_id == product_id), product_id)
    return SoftwareFilter(
        product_id=product_id, product_display_name=name, version=(version or "").strip() or None
    )


def matches(q: str | None, *texts: str) -> bool:
    """Overview search: case-insensitive substring on names and IDs (no ranking)."""
    needle = (q or "").strip().casefold()
    return not needle or any(needle in t.casefold() for t in texts)


def _installation_texts(installations: Iterable[EvaluatedInstallation]) -> list[str]:
    return [t for i in installations for t in (i.product_display_name, i.product_id)]


def platform_texts(p: EvaluatedPlatform) -> list[str]:
    return [p.display_name, p.platform_id, p.team_name, *_installation_texts(p.installations)]


def service_texts(s: EvaluatedService) -> list[str]:
    texts = [s.display_name, s.service_id, s.team_name]
    for i in s.instances:
        texts += [i.display_name, i.instance_id, i.hosting_platform_name]
        texts += _installation_texts(i.installations)
    return texts


def software_texts(r: SoftwareRow) -> list[str]:
    texts = [r.display_name, r.product_id]
    for u in r.installations:
        texts += [u.owner_display_name, u.owner_id, u.service_display_name or ""]
    return texts


def paginate[T](rows: Sequence[T], page: int, page_size: int) -> tuple[Page, list[T]]:
    start = (page - 1) * page_size
    return Page(page=page, page_size=page_size, total=len(rows)), list(
        rows[start : start + page_size]
    )


def installation_rollup(
    installations: Iterable[EvaluatedInstallation],
    base_images: Iterable[EvaluatedInstallation] = (),
) -> ReportRollup:
    """`base_images` (as Software rows) add only their updates: their support comes from
    their contents, and a content's newer version counts through its image (D-72). A custom
    chart's rolled-up support (D-78) adds only its update."""
    items = list(installations)
    return policy.rollup(
        support_bands=(i.support_ends_band for i in items if not i.support_from_images),
        currency_bands=(
            CurrencyBand.AMBER if currency.has_update(i) else CurrencyBand.GREEN
            for i in (*items, *base_images)
        ),
    )


def owner_rollup(owners: Iterable[EvaluatedPlatform | EvaluatedService]) -> ReportRollup:
    items = list(owners)
    return policy.rollup(
        support_bands=(o.support_ends_band for o in items),
        currency_bands=(
            CurrencyBand.AMBER if o.has_confirmed_update else CurrencyBand.GREEN for o in items
        ),
    )


# --- Summary cards and the status filter (D-30) ---

SUMMARY_NAMES = 3
_BAND_STATUS = {
    SummaryStatus.RED: SupportEndsBand.RED,
    SummaryStatus.AMBER: SupportEndsBand.AMBER,
    SummaryStatus.GRAY: SupportEndsBand.GRAY,
    SummaryStatus.GREEN: SupportEndsBand.GREEN,
    SummaryStatus.OPEN: SupportEndsBand.OPEN,
}


class StatusRecord(NamedTuple):
    """What a summary card needs from one report record."""

    kind: Literal["platform", "service", "software"]
    name: str
    band: SupportEndsBand
    has_update: bool
    # D-72: a base image product's row counts only in Updates available (its contents'
    # support bands count instead of its own).
    counts_band: bool = True
    # D-80: a newer release in the installed line, a newer line (either or both).
    same_line: bool = False
    newer_line: bool = False


def has_update_line(rec: StatusRecord, line: UpdateLine | None) -> bool:
    """D-80: the Updates filter (None: every record)."""
    if line is None:
        return True
    return rec.same_line if line is UpdateLine.SAME_LINE else rec.newer_line


def has_status(rec: StatusRecord, status: SummaryStatus) -> bool:
    if status is SummaryStatus.UPDATE:
        return rec.has_update
    return rec.counts_band and rec.band == _BAND_STATUS[status]


def platform_record(p: EvaluatedPlatform) -> StatusRecord:
    return StatusRecord(
        "platform",
        p.display_name,
        p.support_ends_band,
        p.has_confirmed_update,
        same_line=any(u.same_line for u in p.updates),
        newer_line=any(u.newer_line for u in p.updates),
    )


def service_record(s: EvaluatedService) -> StatusRecord:
    return StatusRecord(
        "service",
        s.display_name,
        s.support_ends_band,
        s.has_confirmed_update,
        same_line=any(u.same_line for u in s.updates),
        newer_line=any(u.newer_line for u in s.updates),
    )


def software_record(r: SoftwareRow) -> StatusRecord:
    """A product counts by its most-at-risk installation; an update by any installation. A
    base image product's row counts only its updates (D-72)."""
    return StatusRecord(
        "software",
        r.display_name,
        r.most_at_risk.support_ends_band,
        any(currency.has_update(u.installation) for u in r.installations),
        counts_band=not is_base_image_row(r)
        and not all(u.installation.support_from_images for u in r.installations),
        same_line=any(u.installation.same_line_update for u in r.installations),
        newer_line=any(u.installation.newer_line_update for u in r.installations),
    )


def summary_cards(records: Sequence[StatusRecord]) -> list[SummaryCard]:
    """One card per status (EOL, Ends soon, Updates available, Unknown), in report order.

    A record with an update also counts under its band, so cards can overlap; each
    card's share is of all records that count a band (D-72: not base image rows). D-80:
    Updates available also counts its records with a newer release in the installed line
    and with a newer line; a record with both counts in each, so the parts can exceed it.
    """
    total = sum(1 for r in records if r.counts_band)
    cards: list[SummaryCard] = []
    for status in (
        SummaryStatus.RED,
        SummaryStatus.AMBER,
        SummaryStatus.UPDATE,
        SummaryStatus.GRAY,
    ):
        hits = [r for r in records if has_status(r, status)]
        kinds: dict[Literal["platform", "service", "software"], int] = {}
        for r in hits:
            kinds[r.kind] = kinds.get(r.kind, 0) + 1
        cards.append(
            SummaryCard(
                status=status,
                count=len(hits),
                total=total,
                names=[r.name for r in hits[:SUMMARY_NAMES]],
                more=max(0, len(hits) - SUMMARY_NAMES),
                parts=[SummaryPart(kind=k, count=n) for k, n in kinds.items()],
                **(
                    {
                        "same_line_count": sum(1 for r in hits if r.same_line),
                        "newer_line_count": sum(1 for r in hits if r.newer_line),
                    }
                    if status is SummaryStatus.UPDATE
                    else {}
                ),
            )
        )
    return cards


def filter_status[T](
    rows: Sequence[T],
    records: Sequence[StatusRecord],
    status: SummaryStatus | None,
    updates: UpdateLine | None = None,
) -> list[T]:
    """The status filter and (D-80) the Updates filter, both on the record."""
    return [
        row
        for row, rec in zip(rows, records, strict=True)
        if (status is None or has_status(rec, status)) and has_update_line(rec, updates)
    ]


# --- Findings (detail pages; Where to focus cites them) ---


def finding_code(inst: EvaluatedInstallation) -> FindingCode | None:
    """The single most severe finding for an installation, or None (`policy.finding_code`).
    A custom chart's rolled-up support (D-78) is never a finding: its images' contents hold
    them."""
    if inst.support_from_images:
        return None
    return policy.finding_code(inst.support_ends_band, inst.lifecycle_status)


def _finding(inst: EvaluatedInstallation, code: FindingCode, **extra: Any) -> Finding:
    fields: dict[str, Any] = {
        "image_reference": inst.image_reference,
        "image_target": inst.image_target,
        **extra,
    }
    return Finding(
        code=code,
        installation_id=inst.installation_id,
        product_id=inst.product_id,
        product_display_name=inst.product_display_name,
        recorded_version=inst.recorded_version,
        lifecycle_status=inst.lifecycle_status,
        support_ends_band=inst.support_ends_band,
        support_end_date=inst.support_end_date,
        support_end_rule=inst.support_end_rule,
        update_to=inst.update_to,
        update_basis=inst.update_basis,
        chart_version=inst.chart_version,
        lifecycle_line=inst.lifecycle_line,
        **fields,  # M52: the image it is inside, unless `extra` says otherwise
    )


def _platform_findings(p: EvaluatedPlatform) -> list[Finding]:
    out: list[Finding] = []
    for i in sorted(p.installations, key=lambda i: i.sort_key):
        code = finding_code(i)
        if code is not None:
            out.append(_finding(i, code))
    return out


def platform_attention(platforms: Iterable[EvaluatedPlatform]) -> list[AttentionItem]:
    out: list[AttentionItem] = []
    for p in sorted(platforms, key=lambda p: p.sort_key):
        findings = _platform_findings(p)
        if findings:
            out.append(
                AttentionItem(
                    item_type="platform",
                    item_id=p.platform_id,
                    display_name=p.display_name,
                    findings=findings,
                )
            )
    return out


def service_attention(services: Iterable[EvaluatedService]) -> list[AttentionItem]:
    """One entry per service; a shared-profile finding is listed once with its instances."""
    out: list[AttentionItem] = []
    for s in sorted(services, key=lambda s: s.sort_key):
        grouped: dict[
            tuple[str, ...], tuple[EvaluatedInstallation, FindingCode, list[str], list[str]]
        ] = {}
        for inst in s.instances:
            for i in inst.installations:
                code = finding_code(i)
                if code is None:
                    continue
                source = (
                    ("instance", inst.instance_id)
                    if i.kind == "chart"
                    else ("profile", inst.component_profile_id)
                )
                key = (*source, i.parent_installation_id or "", i.installation_id)
                entry = grouped.setdefault(key, (i, code, [], []))
                entry[2].append(inst.instance_id)
                entry[3].append(inst.display_name)
        findings = [
            _finding(i, code, instance_ids=ids, instance_names=names)
            for i, code, ids, names in sorted(grouped.values(), key=lambda g: g[0].sort_key)
        ]
        if findings:
            out.append(
                AttentionItem(
                    item_type="service",
                    item_id=s.service_id,
                    display_name=s.display_name,
                    findings=findings,
                )
            )
    return out


def software_attention(rows: Iterable[SoftwareRow]) -> list[AttentionItem]:
    """One entry per product; one finding per affected version with its installation count."""
    out: list[AttentionItem] = []
    for row in rows:
        by_version: dict[str | None, tuple[EvaluatedInstallation, FindingCode, int]] = {}
        for usage in row.installations:  # already most-at-risk first
            i = usage.installation
            code = None if i.kind == "base_image" else finding_code(i)  # never a finding
            if code is None:
                continue
            first, first_code, n = by_version.get(i.recorded_version, (i, code, 0))
            by_version[i.recorded_version] = (first, first_code, n + 1)
        # A product's row spans records and images: no one image names it (M52).
        findings = [
            _finding(i, code, installation_count=n, image_reference=None, image_target=None)
            for i, code, n in sorted(by_version.values(), key=lambda g: g[0].sort_key)
        ]
        if findings:
            out.append(
                AttentionItem(
                    item_type="software",
                    item_id=row.product_id,
                    display_name=row.display_name,
                    findings=findings,
                )
            )
    return out


# --- Overview tabs ---


def platforms_view(
    snap: ReportSnapshot,
    *,
    team_id: str | None,
    page: int,
    page_size: int,
    status: SummaryStatus | None = None,
    q: str | None = None,
    criticality: BusinessCriticality | None = None,
    software: SoftwareFilter | None = None,
    due: Callable[[Iterable[EvaluatedInstallation]], bool] | None = None,
    category: PlatformCategory | None = None,
    updates: UpdateLine | None = None,
) -> PlatformsView:
    """`due`: the Upgrades due filter (D-54, `upgrades.is_record_due`), own software only.
    `category` (D-65) narrows the whole page, like the team. `category_counts` (the
    Category chips) count every filter but the category."""
    team = [p for p in snap.platforms if _team_ok(p.team_id, team_id)]
    matching = [
        p
        for p in filter_status(team, [platform_record(p) for p in team], status, updates)
        if matches(q, *platform_texts(p))
        and _criticality_ok(p, criticality)
        and _software_ok(p.installations, software)
        and (due is None or due(p.installations))
    ]
    platforms = [p for p in team if category is None or p.category == category]
    records = [platform_record(p) for p in platforms]
    shown = [p for p in matching if category is None or p.category == category]
    pg, rows = paginate(shown, page, page_size)
    return PlatformsView(
        meta=meta(snap),
        summary=summary_cards(records),
        status=status,
        criticality=criticality,
        software=software,
        upgrades=due is not None,
        category=category,
        category_counts=category_counts(matching),
        updates=updates,
        platform_rollup=owner_rollup(platforms),
        installation_rollup=installation_rollup(i for p in platforms for i in p.installations),
        focus_count=home_focus_count(snap, team_id=team_id),
        page=pg,
        rows=rows,
    )


# The Customer-facing chips' order: Yes first, as Summary's exposure reads.
CUSTOMER_FACING_ORDER = (CustomerFacing.YES, CustomerFacing.NO, CustomerFacing.NOT_ASSESSED)


def category_counts(platforms: Iterable[EvaluatedPlatform]) -> dict[PlatformCategory, int]:
    """Platforms per category, in the category order; an unused category is left out."""
    n = Counter(p.category for p in platforms)
    return {c: n[c] for c in PlatformCategory if n[c]}


def software_counts(installations: Iterable[EvaluatedInstallation]) -> ReportRollup:
    """Support-ends bands of the software, each product counted once at its most-at-risk
    installation (D-45; was the Service matrix Software column)."""
    worst: dict[str, EvaluatedInstallation] = {}
    for i in sorted(installations, key=lambda i: i.sort_key):
        worst.setdefault(i.product_id, i)
    return installation_rollup(worst.values())


def service_software_counts(s: EvaluatedService) -> ServiceSoftwareCounts:
    return ServiceSoftwareCounts(
        service=software_counts(i for inst in s.instances for i in inst.installations),
        instances={inst.instance_id: software_counts(inst.installations) for inst in s.instances},
    )


def services_view(
    snap: ReportSnapshot,
    *,
    team_id: str | None,
    page: int,
    page_size: int,
    status: SummaryStatus | None = None,
    q: str | None = None,
    criticality: BusinessCriticality | None = None,
    software: SoftwareFilter | None = None,
    due: Callable[[Iterable[EvaluatedInstallation]], bool] | None = None,
    updates: UpdateLine | None = None,
    customer_facing: CustomerFacing | None = None,
) -> ServicesView:
    """`due`: the Upgrades due filter (D-54, `upgrades.is_record_due`), own software only.
    `customer_facing` (D-53's field) narrows the rows only, as Criticality does;
    `customer_facing_counts` (its chips) count every filter but it."""
    services = [s for s in snap.services if _team_ok(s.team_id, team_id)]
    records = [service_record(s) for s in services]
    shown = [
        s
        for s in filter_status(services, records, status, updates)
        if matches(q, *service_texts(s))
        and _criticality_ok(s, criticality)
        and _software_ok((i for inst in s.instances for i in _with_base_images(inst)), software)
        and (due is None or due(i for inst in s.instances for i in inst.installations))
    ]
    facing = Counter(s.customer_facing for s in shown)
    if customer_facing is not None:
        shown = [s for s in shown if s.customer_facing == customer_facing]
    pg, rows = paginate(shown, page, page_size)
    return ServicesView(
        meta=meta(snap),
        summary=summary_cards(records),
        status=status,
        criticality=criticality,
        software=software,
        upgrades=due is not None,
        updates=updates,
        customer_facing=customer_facing,
        customer_facing_counts={c: facing[c] for c in CUSTOMER_FACING_ORDER if facing[c]},
        service_rollup=owner_rollup(services),
        installation_rollup=installation_rollup(
            (i for s in services for inst in s.instances for i in inst.installations),
            (
                x
                for s in services
                for inst in s.instances
                for b in inst.base_images
                for x in images.as_installations(b)
            ),
        ),
        focus_count=home_focus_count(snap, team_id=team_id),
        page=pg,
        rows=rows,
        software_counts={r.service_id: service_software_counts(r) for r in rows},
    )


def _with_base_images(p: EvaluatedInstance) -> list[EvaluatedInstallation]:
    """The instance's installations and (D-66 note) its build uses, for the Software page
    and the Software filter only; build uses never count."""
    return [*p.installations, *(x for b in p.base_images for x in images.as_installations(b))]


def is_base_image_row(r: SoftwareRow) -> bool:
    """A container image product's row: its support never counts (its contents' does);
    only its newer tag does (D-72)."""
    return r.package_type == PackageType.IMAGE


SECTIONS: tuple[PackageType, ...] = (
    PackageType.SOFTWARE,
    PackageType.HELM_CHART,
    PackageType.IMAGE,
)


def kind_group(package_type: str) -> PackageType:
    """D-81: the Software page section a product sits in, from its package type."""
    try:
        return PackageType(package_type)
    except ValueError:
        return PackageType.SOFTWARE


def kind_counts(rows: Iterable[SoftwareRow]) -> dict[PackageType, int]:
    """D-81: products per section, in section order; an empty section is left out. The
    view counts before the Kind filter (the Kind chips' counts; a shown section's heading
    reads the same either way)."""
    n = Counter(r.kind_group for r in rows)
    return {k: n[k] for k in SECTIONS if n[k]}


def image_contents(inst: EvaluatedInstance, i: EvaluatedInstallation) -> list[ImageContent]:
    """D-81: the products inside the image a Software usage runs, in order: every content
    of the build (a custom build's base and added software as one list), or for a custom
    build's base row only the contents from that base. Empty for any other usage."""
    if i.kind != "base_image":
        return []
    b = next((b for b in inst.base_images if b.installation_id == i.image_installation_id), None)
    if b is None:
        return []
    by_id = {e.installation_id: e for e in inst.installations}
    inside = [by_id[c] for c in b.content_ids if c in by_id]
    if b.base is not None and i.installation_id == b.base.installation_id:
        inside = [e for e in inside if e.build_origin == "base"]
    return [
        ImageContent(
            installation_id=e.installation_id,
            product_id=e.product_id,
            name=e.product_display_name,
            version=e.recorded_version,
            lifecycle_status=e.lifecycle_status,
            support_ends_band=e.support_ends_band,
            is_os_layer=e.is_os_layer,
        )
        for e in inside
    ]


def software_rows(snap: ReportSnapshot, *, team_id: str | None) -> list[SoftwareRow]:
    """Every installation of each product; the row shows only the most-at-risk one. A base
    image product's row lists each image that uses it (D-66 note). D-81: rows sit in their
    section (Software, Helm charts, Container images), risk order within."""
    usages: dict[str, list[SoftwareUsage]] = {}
    for p in snap.platforms:
        if not _team_ok(p.team_id, team_id):
            continue
        for i in p.installations:
            usages.setdefault(i.product_id, []).append(
                SoftwareUsage(
                    owner_type="platform",
                    owner_id=p.platform_id,
                    owner_display_name=p.display_name,
                    team_id=p.team_id,
                    installation=i,
                )
            )
    for s in snap.services:
        if not _team_ok(s.team_id, team_id):
            continue
        for inst in s.instances:
            for i in _with_base_images(inst):
                usages.setdefault(i.product_id, []).append(
                    SoftwareUsage(
                        owner_type="instance",
                        owner_id=inst.instance_id,
                        owner_display_name=inst.display_name,
                        service_id=s.service_id,
                        service_display_name=s.display_name,
                        team_id=s.team_id,
                        installation=i,
                        contents=image_contents(inst, i),
                    )
                )

    products = {p.product_id: p for p in snap.products}
    rows: list[SoftwareRow] = []
    for product_id, items in usages.items():
        items.sort(key=lambda u: (u.installation.sort_key, u.owner_display_name.casefold()))
        product = products.get(product_id)
        name = product.display_name if product else items[0].installation.product_display_name
        rows.append(
            SoftwareRow(
                product_id=product_id,
                display_name=name,
                package_type=product.package_type if product else "software",
                kind_group=kind_group(product.package_type if product else "software"),
                has_source=bool(product and product.has_source),
                chart_deprecated=bool(product and product.chart_deprecated),
                chart_page_url=product.chart_page_url if product else None,
                newest_line_policy_url=product.newest_line_policy_url if product else None,
                operating_system=bool(product and product.operating_system),
                installation_count=len(items),
                most_at_risk=items[0].installation,
                installations=items,
            )
        )
    rows.sort(
        key=lambda r: (
            SECTIONS.index(r.kind_group),
            *r.most_at_risk.sort_key[:4],
            r.display_name.casefold(),
        )
    )
    return rows


def _only(r: SoftwareRow, keep: Callable[[EvaluatedInstallation], bool]) -> SoftwareRow | None:
    """The row with only the usages whose installation `keep` holds (already in order)."""
    usages = [u for u in r.installations if keep(u.installation)]
    if not usages:
        return None
    return r.model_copy(
        update={
            "installations": usages,
            "installation_count": len(usages),
            "most_at_risk": usages[0].installation,
        }
    )


def software_view(
    snap: ReportSnapshot,
    *,
    team_id: str | None,
    page: int,
    page_size: int,
    status: SummaryStatus | None = None,
    q: str | None = None,
    due: Callable[[EvaluatedInstallation], bool] | None = None,
    updates: UpdateLine | None = None,
    kind: PackageType | None = None,
) -> SoftwareView:
    """`due`: the Upgrades due filter (D-53, `upgrades.is_due`): each product keeps only
    its installations that need upgrade work, and a product with none leaves the list.
    `updates` (D-80) likewise keeps only the installations with an update in that line;
    `kind` (D-80) keeps the products of one kind. Neither changes the cards."""
    rows = software_rows(snap, team_id=team_id)
    # D-66 note, amended by D-72: base image rows count only their newer tags (Updates
    # available, Upgrades due); their contents' support bands count instead of their own.
    records = [software_record(r) for r in rows]
    shown = [
        r for r in filter_status(rows, records, status, updates) if matches(q, *software_texts(r))
    ]
    if due is not None:
        shown = [n for r in shown if (n := _only(r, due)) is not None]
    if updates is not None:
        same = updates is UpdateLine.SAME_LINE
        shown = [
            n
            for r in shown
            if (n := _only(r, lambda i: i.same_line_update if same else i.newer_line_update))
            is not None
        ]
    # D-81: every section's count for the other filters, so the Kind chips keep theirs.
    counts = kind_counts(shown)
    if kind is not None:
        shown = [r for r in shown if r.kind_group == kind]
    pg, page_rows = paginate(shown, page, page_size)
    return SoftwareView(
        meta=meta(snap),
        summary=summary_cards(records),
        status=status,
        upgrades=due is not None,
        updates=updates,
        kind=kind,
        kind_counts=counts,
        installation_rollup=installation_rollup(
            (u.installation for r in rows if not is_base_image_row(r) for u in r.installations),
            (u.installation for r in rows if is_base_image_row(r) for u in r.installations),
        ),
        focus_count=home_focus_count(snap, team_id=team_id),
        page=pg,
        rows=page_rows,
    )


# --- Inventory status (M11) ---


def _record_status(r: EvaluatedPlatform | EvaluatedService) -> RecordStatus:
    return RecordStatus(
        lifecycle_status=r.lifecycle_status,
        support_ends_band=r.support_ends_band,
        earliest_support_end_date=r.earliest_support_end_date,
        has_confirmed_update=r.has_confirmed_update,
    )


def record_statuses(snap: ReportSnapshot) -> RecordStatuses:
    return RecordStatuses(
        meta=meta(snap),
        platforms={p.platform_id: _record_status(p) for p in snap.platforms},
        services={s.service_id: _record_status(s) for s in snap.services},
    )


# --- Completed work ---


def work_mix(summary: JiraWorkSummary | None) -> list[WorkMixEntry]:
    """Counts with integer percentages of the ticket total (facts only, D-14)."""
    s = summary
    counts: list[tuple[JiraWorkType | Literal["unspecified"], int]] = [
        (JiraWorkType.FEATURE, s.feature_count if s else 0),
        (JiraWorkType.MAINTENANCE, s.maintenance_count if s else 0),
        (JiraWorkType.UNPLANNED, s.unplanned_count if s else 0),
        ("unspecified", s.unspecified_count if s else 0),
    ]
    total = s.ticket_count if s else 0
    return [
        WorkMixEntry(work_type=wt, count=n, percent=round(100 * n / total) if total else 0)
        for wt, n in counts
    ]


def _work_row(
    record_type: Literal["service", "instance", "platform"],
    record_id: str,
    name: str,
    team_id: str,
    summary: JiraWorkSummary | None,
    instances: list[CompletedWorkRow] | None = None,
) -> CompletedWorkRow:
    return CompletedWorkRow(
        record_type=record_type,
        record_id=record_id,
        display_name=name,
        team_id=team_id,
        ticket_count=summary.ticket_count if summary else 0,
        shared_ticket_count=summary.shared_ticket_count if summary else 0,
        work_mix=work_mix(summary),
        participant_count=summary.participant_count if summary else 0,
        participants=summary.participants if summary else [],
        driver_counts=summary.driver_counts if summary else {},
        instances=instances or [],
    )


def _matches(row: CompletedWorkRow, q: str) -> bool:
    needle = q.strip().casefold()
    if not needle:
        return True
    hay = [row.display_name, row.record_id, *row.participants]
    for inst in row.instances:
        hay += [inst.display_name, inst.record_id]
    return any(needle in h.casefold() for h in hay)


_SORTS: dict[CompletedWorkSort, Callable[[CompletedWorkRow], tuple[Any, ...]]] = {
    "most_tickets": lambda r: (-r.ticket_count, r.display_name.casefold()),
    "fewest_tickets": lambda r: (r.ticket_count, r.display_name.casefold()),
    "name": lambda r: (r.display_name.casefold(), r.record_id),
}


def completed_work(
    snap: ReportSnapshot,
    *,
    q: str = "",
    sort: CompletedWorkSort = "most_tickets",
    work_type: WorkFilter = WorkFilter.ALL,
    team_id: str | None = None,
    kind: FocusKind = "all",
) -> CompletedWorkView:
    """Every record's tickets for the team; `q` and `kind` narrow the rows only, never
    Completed work by month."""
    summaries = {
        (s.boundary_type, s.boundary_id): s for s in snap.work_summaries.get(work_type, [])
    }
    rows: list[CompletedWorkRow] = []
    for s in snap.services:
        if not _team_ok(s.team_id, team_id):
            continue
        instances = [
            _work_row(
                "instance",
                i.instance_id,
                i.display_name,
                s.team_id,
                summaries.get(("instance", i.instance_id)),
            )
            for i in s.instances
        ]
        rows.append(
            _work_row(
                "service",
                s.service_id,
                s.display_name,
                s.team_id,
                summaries.get(("service", s.service_id)),
                instances,
            )
        )
    for p in snap.platforms:
        if _team_ok(p.team_id, team_id):
            rows.append(
                _work_row(
                    "platform",
                    p.platform_id,
                    p.display_name,
                    p.team_id,
                    summaries.get(("platform", p.platform_id)),
                )
            )
    rows = sorted(
        (r for r in rows if _matches(r, q) and kind in ("all", r.record_type)), key=_SORTS[sort]
    )
    tickets = work_months.tickets_in_window(
        snap,
        service_ids={s.service_id for s in snap.services if _team_ok(s.team_id, team_id)},
        platform_ids={p.platform_id for p in snap.platforms if _team_ok(p.team_id, team_id)},
    )
    return CompletedWorkView(
        meta=meta(snap),
        work_type=work_type,
        kind=kind,
        sort=sort,
        by_month=work_months.by_month(tickets, snap.assessment_date),
        rows=rows,
    )


# --- Where to focus (D-18, D-41, D-53): Priorities lists it; the list pages count it ---


def focus_items(snap: ReportSnapshot, *, team_id: str | None) -> list[FocusItem]:
    """Every record's suggestions for one team, platforms and services in one ordering."""
    platforms = [p for p in snap.platforms if _team_ok(p.team_id, team_id)]
    services = [s for s in snap.services if _team_ok(s.team_id, team_id)]
    return focus.focus(
        focus.platform_inputs(platforms, platform_attention(platforms))
        + focus.service_inputs(services, service_attention(services))
    )


def home_focus_count(snap: ReportSnapshot, *, team_id: str | None) -> int:
    """Records with any rule for this team (D-51, D-58): the list pages' line to
    Priorities, the same count as Where to focus."""
    return len(focus_items(snap, team_id=team_id))


# --- Record detail pages (D-29) ---


def _all_work(snap: ReportSnapshot) -> dict[tuple[str, str], JiraWorkSummary]:
    """Every boundary's all-work Jira summary, for the record pages' Jira section."""
    return {
        (w.boundary_type, w.boundary_id): w for w in snap.work_summaries.get(WorkFilter.ALL, [])
    }


def platform_detail(snap: ReportSnapshot, platform_id: str) -> PlatformDetail | None:
    p = next((p for p in snap.platforms if p.platform_id == platform_id), None)
    if p is None:
        return None
    work = _all_work(snap)
    attention = platform_attention([p])
    focus_items = focus.platform_focus([p], attention)
    hosted = [
        HostedInstance(
            service_id=s.service_id,
            service_display_name=s.display_name,
            instance_id=i.instance_id,
            instance_display_name=i.display_name,
            lifecycle_status=i.lifecycle_status,
            support_ends_band=i.support_ends_band,
        )
        for s in sorted(snap.services, key=lambda s: s.display_name.casefold())
        for i in s.instances
        if i.hosting_platform_id == platform_id
    ]
    return PlatformDetail(
        meta=meta(snap),
        platform=p,
        findings=attention[0].findings if attention else [],
        focus=focus_items[0].suggestions if focus_items else [],
        work=_work_row(
            "platform",
            p.platform_id,
            p.display_name,
            p.team_id,
            work.get(("platform", p.platform_id)),
        ),
        hosted=hosted,
    )


def service_detail(snap: ReportSnapshot, service_id: str) -> ServiceDetail | None:
    s = next((s for s in snap.services if s.service_id == service_id), None)
    if s is None:
        return None
    work = _all_work(snap)
    attention = service_attention([s])
    focus_items = focus.service_focus([s], attention)
    instances = [
        _work_row(
            "instance",
            i.instance_id,
            i.display_name,
            s.team_id,
            work.get(("instance", i.instance_id)),
        )
        for i in s.instances
    ]
    platforms = {p.platform_id: p for p in snap.platforms}
    host_ids = list(dict.fromkeys(i.hosting_platform_id for i in s.instances))
    hosts = [
        ObomHost(
            platform_id=p.platform_id,
            display_name=p.display_name,
            category=p.category,
            installations=p.installations,
        )
        for p in (platforms.get(h) for h in host_ids)
        if p is not None
    ]
    return ServiceDetail(
        meta=meta(snap),
        service=s,
        hosts=hosts,
        findings=attention[0].findings if attention else [],
        focus=focus_items[0].suggestions if focus_items else [],
        work=_work_row(
            "service",
            s.service_id,
            s.display_name,
            s.team_id,
            work.get(("service", s.service_id)),
            instances,
        ),
    )


def product_detail(snap: ReportSnapshot, product_id: str) -> ProductDetail | None:
    row = next((r for r in software_rows(snap, team_id=None) if r.product_id == product_id), None)
    if row is None:
        return None
    attention = software_attention([row])
    return ProductDetail(
        meta=meta(snap), product=row, findings=attention[0].findings if attention else []
    )
