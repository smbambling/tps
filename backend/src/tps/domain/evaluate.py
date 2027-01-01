"""Evaluate inventory against evidence on one assessment date → `ReportSnapshot` (pure).

Every band, status and sort key comes from `domain.policy`. A platform's risk uses
only its own installations; service installations are evaluated per instance.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from functools import partial
from typing import Any

from tps.domain import (
    build_upgrades,
    builds,
    chart_builds,
    chart_versions,
    currency,
    helm,
    image_config,
    image_contents,
    images,
    jira,
    lifecycle,
    policy,
    service_builds,
)
from tps.schemas.common import (
    CurrencyBand,
    EvidenceValidity,
    ImageSource,
    JiraWorkType,
    LifecycleStatus,
    PackageType,
    SupportEndRule,
    SupportEndsBand,
    VersionProvenance,
    WorkFilter,
)
from tps.schemas.evidence import (
    ChartImagesEvidence,
    ImageConfigEvidence,
    ImageTagsEvidence,
    JiraTicket,
    JiraWorkSummary,
    LifecycleEvidence,
    ReleaseEvidence,
)
from tps.schemas.inventory import (
    UNASSIGNED_TEAM_ID,
    ChartInstallation,
    Platform,
    Service,
    SoftwareInstallation,
    SoftwareProduct,
    Team,
)
from tps.schemas.snapshot import (
    EvaluatedBaseImage,
    EvaluatedContainer,
    EvaluatedInstallation,
    EvaluatedInstance,
    EvaluatedPlatform,
    EvaluatedService,
    InstallationKind,
    ReportSnapshot,
    SnapshotProduct,
    SnapshotTeam,
    SnapshotTicket,
    UpdateItem,
)

UNASSIGNED_TEAM_NAME = "Unassigned"


@dataclass(frozen=True)
class EvidenceIndex:
    """Normalized stored evidence per product (refreshed by `services/evidence.py`).

    `minor_release_dates` overrides the dates derived from `releases` (tests only).
    """

    lifecycle: Mapping[str, Sequence[LifecycleEvidence]] = field(
        default_factory=dict[str, Sequence[LifecycleEvidence]]
    )
    releases: Mapping[str, Sequence[ReleaseEvidence]] = field(
        default_factory=dict[str, Sequence[ReleaseEvidence]]
    )
    minor_release_dates: Mapping[str, Mapping[tuple[int, int], date]] = field(
        default_factory=dict[str, Mapping[tuple[int, int], date]]
    )
    # D-34: per chart product, the newest stable chart version's declared images.
    charts: Mapping[str, ChartImagesEvidence] = field(
        default_factory=dict[str, ChartImagesEvidence]
    )
    # D-72: per image product, the tags last fetched from its registry.
    image_tags: Mapping[str, ImageTagsEvidence] = field(
        default_factory=dict[str, ImageTagsEvidence]
    )
    # D-84: per (image product, tag), what its build steps state, read once per digest.
    image_configs: Mapping[tuple[str, str], ImageConfigEvidence] = field(
        default_factory=dict[tuple[str, str], ImageConfigEvidence]
    )

    def minor_dates(self, product_id: str) -> Mapping[tuple[int, int], date]:
        if product_id in self.minor_release_dates:
            return self.minor_release_dates[product_id]
        return currency.minor_release_dates(self.releases.get(product_id, ()))


@dataclass(frozen=True)
class ProductConfig:
    """Catalog settings evaluation needs: extended opt-in, manual lines, D-36 opt-out and
    the D-44 newest-line policy (lines derived from the product's stored releases)."""

    extended_support_purchased: bool = False
    manual: Sequence[LifecycleEvidence] = ()
    old_lines_maintained: bool = False  # D-36 opt-out
    newest_line: Sequence[LifecycleEvidence] = ()  # D-44 point 8


def product_config(p: SoftwareProduct, releases: Sequence[ReleaseEvidence] = ()) -> ProductConfig:
    return ProductConfig(
        extended_support_purchased=p.extended_support_purchased,
        old_lines_maintained=p.old_lines_maintained,
        manual=tuple(
            lifecycle.manual_evidence(p.product_id, p.manual_lifecycle, p.meta.updated_at)
        ),
        newest_line=tuple(
            lifecycle.newest_line_evidence(
                p.product_id, releases, p.newest_line_policy_url, p.meta.updated_at
            )
        )
        if p.newest_line_only
        else (),
    )


def match_lifecycle(
    evidences: Iterable[LifecycleEvidence], version: str | None
) -> LifecycleEvidence | None:
    """Longest `version_line` that equals the version or is a dotted prefix of it."""
    return lifecycle.match(list(evidences), version)


def supported_lines(
    product_id: str, evidence: EvidenceIndex, config: ProductConfig, assessment_date: date
) -> list[str]:
    """Version lines still supported on the assessment date (D-40), with the same evidence
    order and rules as an installation: manual → newest-line policy → provider → fallback
    per line, extended
    support only if purchased, and the K3s/RKE2 N−2 date."""
    provided = evidence.lifecycle.get(product_id, ())
    by_line: dict[str, LifecycleEvidence] = {}
    for tier in (
        [e for e in provided if e.is_fallback],
        [e for e in provided if not e.is_fallback],
        list(config.newest_line),
        list(config.manual),
    ):
        for ev in tier:  # later tiers win
            by_line[ev.version_line.strip().removesuffix(".x")] = ev
    out: list[str] = []
    for line, ev in by_line.items():
        eff = lifecycle.effective(
            ev,
            assessment_date=assessment_date,
            extended_purchased=config.extended_support_purchased,
        )
        end = eff.support_end_date
        if policy.is_k3s_rke2(product_id):
            end, _ = policy.k3s_rke2_support_end(
                vendor_date=end, version=line, minor_release_dates=evidence.minor_dates(product_id)
            )
        status = policy.lifecycle_status(
            assessment_date=assessment_date,
            support_end_date=end,
            phase=eff.phase,
            is_supported=eff.is_supported,
            recorded_phase=None,
            evidence_validity=EvidenceValidity.VALID,
        )
        if status not in (LifecycleStatus.EOL, LifecycleStatus.UNKNOWN):
            out.append(line)
    return out


def evaluate_installation(
    *,
    installation_id: str,
    product_id: str,
    product_name: str,
    version: str | None,
    provenance: str,
    validity: EvidenceValidity,
    is_os_layer: bool,
    recorded_phase: LifecycleStatus | None,
    evidence: EvidenceIndex,
    assessment_date: date,
    config: ProductConfig | None = None,
    kind: InstallationKind = "software",
    parent_installation_id: str | None = None,
    owner_chart_installation_id: str | None = None,
    currency_note: str | None = None,
) -> EvaluatedInstallation:
    """D-76: a chart owns no plain software (its images are builds, evaluated as build
    rows), so every installation compares with its own upstream releases."""
    config = config or ProductConfig()
    stale = validity == EvidenceValidity.STALE_CHART_CONTEXT
    lc = lifecycle.match(
        evidence.lifecycle.get(product_id, ()), version, config.manual, config.newest_line
    )
    eff = (
        lifecycle.effective(
            lc,
            assessment_date=assessment_date,
            extended_purchased=config.extended_support_purchased,
        )
        if lc
        else None
    )
    vendor_date = eff.support_end_date if eff else None

    end_date: date | None
    rule: SupportEndRule | None
    if policy.is_k3s_rke2(product_id) and version:
        end_date, rule = policy.k3s_rke2_support_end(
            vendor_date=vendor_date,
            version=version,
            minor_release_dates=evidence.minor_dates(product_id),
        )
    else:
        end_date, rule = vendor_date, (SupportEndRule.VENDOR if vendor_date else None)
    if stale:
        end_date, rule = None, None

    status = policy.lifecycle_status(
        assessment_date=assessment_date,
        support_end_date=end_date,
        phase=eff.phase if eff else None,
        is_supported=eff.is_supported if eff else None,
        recorded_phase=recorded_phase,
        evidence_validity=validity,
    )
    # D-79: the evidence says the line is supported with no end date, and no rule gave one.
    open_ended = eff is not None and eff.is_supported is True and end_date is None
    band = policy.support_ends_band(
        assessment_date=assessment_date,
        support_end_date=end_date,
        evidence_validity=validity,
        open_ended=open_ended,
    )
    support_note = (
        f"{lc.provider_name} lists no end date for {lc.version_line.strip().removesuffix('.x')}."
        if band == SupportEndsBand.OPEN and lc is not None
        else None
    )
    complete = policy.is_complete_version(product_id, version)
    releases = evidence.releases.get(product_id, ())
    line = lc.version_line if lc else None
    # D-39: lifecycle evidence for the line answers first; Unknown falls through to history.
    has_lifecycle = lc is not None or end_date is not None or recorded_phase is not None
    lifecycle_supported = (
        None
        if not has_lifecycle or status == LifecycleStatus.UNKNOWN
        else status != LifecycleStatus.EOL
    )
    decision = currency.line_decision(
        version,
        releases,
        line,
        lifecycle_supported=lifecycle_supported,
        supported_lines=(
            supported_lines(product_id, evidence, config, assessment_date)
            if lifecycle_supported is False
            else ()
        ),
    )
    cmp = currency.compare(
        version,
        releases,
        line,
        same_line=decision is None or decision.maintained,
        within=decision.target_line if decision else None,
    )
    currency_band = policy.currency_band(
        update_available=cmp.update_available,
        evidence_validity=validity,
        version_complete=complete,
    )
    amber = currency_band == CurrencyBand.AMBER
    gray = currency_band == CurrencyBand.GRAY
    update_to = cmp.latest.version if cmp.latest and amber else None
    release_provider = cmp.latest.provider_name if cmp.latest and not gray else None
    others = (
        currency.other_releases(version, releases, line)
        if not gray
        else currency.OtherReleases(None, None, None)
    )
    # D-39: the parentheses: the newest release overall when it isn't the arrow target.
    newer_line_release = (
        others.newest_stable
        if others.newest_stable and others.newest_stable != (update_to or version)
        else None
    )
    # D-36: only without any lifecycle evidence. D-44 points 6 and 7: a chart's own line
    # and chart-owned components get the tiers too (the chart arrow is unchanged, D-34).
    activity = (
        currency.release_line_activity(version, releases, assessment_date, chart=kind == "chart")
        if lc is None
        and recorded_phase is None
        and end_date is None
        and not stale
        and not config.old_lines_maintained
        else None
    )
    row = EvaluatedInstallation(
        installation_id=installation_id,
        kind=kind,
        parent_installation_id=parent_installation_id,
        product_id=product_id,
        product_display_name=product_name,
        recorded_version=version,
        version_complete=complete,
        provenance=provenance,
        evidence_validity=validity,
        owner_chart_installation_id=owner_chart_installation_id,
        is_os_layer=is_os_layer,
        lifecycle_status=status,
        lifecycle_provider=lc.provider_name if lc and not stale else None,
        lifecycle_note=lc.note if lc and not stale else None,
        support_ends_band=band,
        support_end_date=end_date,
        support_end_rule=rule,
        currency_band=currency_band,
        release_provider=release_provider,
        update_to=update_to,
        update_to_url=currency.release_page(update_to, releases),
        release_line=others.line_label,
        latest_in_line=others.latest_in_line,
        newest_stable=others.newest_stable,
        newer_line_release=newer_line_release,
        line_maintained=decision.maintained if decision and not gray else None,
        update_step=decision.step if decision and not gray else None,
        update_reason=decision.reason if decision and not gray else None,
        currency_note=currency_note if not stale else None,
        release_line_activity=activity,
        lifecycle_line=lifecycle.line_name(lc) if lc and not stale else None,
        support_note=support_note,
        same_line_update=False,
        newer_line_update=False,
        sort_key=policy.installation_sort_key(
            lifecycle_status=status,
            is_os_layer=is_os_layer,
            support_end_date=end_date,
            currency_band=currency_band,
            name=f"{product_name} {version or ''}",
        ),
    )
    return currency.classified(row)  # D-80


def update_items(
    installations: Iterable[EvaluatedInstallation],
    base_images: Iterable[EvaluatedBaseImage] = (),
) -> list[UpdateItem]:
    """Each installation with a newer release in its line or a newer line (D-80), once per
    installation ID, in sort-key order (D-37); then (D-72) each image with a newer tag, or
    unconfirmed. A content's newer version counts through its image, never on its own. An
    item with only a newer line has no arrow and reads in the parentheses style."""
    seen: set[str] = set()
    out: list[UpdateItem] = []
    for i in sorted(installations, key=lambda i: i.sort_key):
        if not currency.counts_as_update(i) or i.installation_id in seen:
            continue
        seen.add(i.installation_id)
        out.append(
            UpdateItem(
                installation_id=i.installation_id,
                product_display_name=i.product_display_name,
                recorded_version=i.recorded_version,
                update_to=i.update_to,
                update_basis=i.update_basis,
                chart_version=i.chart_version,
                newer_line_release=i.newer_line_release,
                same_line=i.same_line_update,
                newer_line=i.newer_line_update,
            )
        )
    for b in base_images:
        # M55: a custom build's base counts once on its own (`build_upgrades`).
        for item in (images.update_item(b), build_upgrades.base_update_item(b)):
            if item is not None and item.installation_id not in seen:
                seen.add(item.installation_id)
                out.append(item)
    return out


def band_date(installations: Sequence[EvaluatedInstallation], band: SupportEndsBand) -> date | None:
    """The support-end date of the most-at-risk installation with the rollup's band, so a
    date never sits beside a band it didn't produce (D-37). Gray: no date."""
    if band == SupportEndsBand.GRAY:
        return None
    setters = [i for i in installations if i.support_ends_band == band]
    return min(setters, key=lambda i: i.sort_key).support_end_date if setters else None


def summarize_risk(
    installations: Sequence[EvaluatedInstallation],
    *,
    name: str,
    base_images: Sequence[EvaluatedBaseImage] = (),
) -> dict[str, Any]:
    """RiskSummary fields for an owner from its own installations only; its base images
    add only their updates (D-72), as their support comes from their contents. A custom
    chart's rolled-up support (D-78) adds only its update."""
    updates = update_items(installations, base_images)
    installations = [i for i in installations if not i.support_from_images]
    band = policy.worst_support_ends_band(i.support_ends_band for i in installations)
    return {
        "lifecycle_status": policy.most_urgent_lifecycle(i.lifecycle_status for i in installations),
        "support_ends_band": band,
        "earliest_support_end_date": band_date(installations, band),
        "has_confirmed_update": bool(updates),
        "update_count": len(updates),
        "updates": updates,
        "unknown_evidence_count": sum(
            1 for i in installations if i.support_ends_band == SupportEndsBand.GRAY
        ),
        "sort_key": policy.platform_sort_key((i.sort_key for i in installations), name=name),
    }


class _Ctx:
    def __init__(
        self, products: Sequence[SoftwareProduct], evidence: EvidenceIndex, assessment_date: date
    ) -> None:
        self.products = list(products)
        self.by_id = {p.product_id: p for p in products}
        self.names = {p.product_id: p.display_name for p in products}
        self.chart_sources = helm.chart_sources(products)
        self.configs = {
            p.product_id: product_config(p, evidence.releases.get(p.product_id, ()))
            for p in products
        }
        self.evidence = evidence
        self.assessment_date = assessment_date
        # D-70: the catalog's software, as a known image's tag names it (M52).
        self.catalog = [
            image_contents.CatalogProduct(
                p.product_id,
                p.display_name,
                tuple(x for x in (p.lifecycle_source, p.release_source) if x),
                p.operating_system,
            )
            for p in products
            if p.package_type == PackageType.SOFTWARE
        ]
        # D-73: the catalog's image builds, and each image's short name (`arin-irrd4`).
        self.builds = builds.catalog(products)
        # D-76: each Helm chart's catalog versions and source.
        self.charts = chart_versions.catalog(products)
        self.image_names = {
            p.product_id: builds.image_name(p)
            for p in products
            if p.package_type == PackageType.IMAGE
        }
        # D-84: what overwritten tags ship, matched to the contents by variable.
        self.image_configs = image_config.Index(
            readings=self.evidence.image_configs,
            variables={
                p.product_id: p.version_variables
                for p in products
                if p.package_type == PackageType.IMAGE and p.version_variables
            },
            source_keys={c.product_id: image_config.source_keys(c.sources) for c in self.catalog},
            catalog=self.catalog,
        )

    def name(self, product_id: str) -> str:
        return self.names.get(product_id, product_id)

    def base_images(
        self, refs: Sequence[SoftwareInstallation], evaluated: Sequence[EvaluatedInstallation]
    ) -> list[EvaluatedBaseImage]:
        return images.evaluated_base_images(
            refs,
            evaluated,
            names=self.names,
            repositories={pid: prod.image_repository for pid, prod in self.by_id.items()},
            image_tags=self.evidence.image_tags,
            sources=self.builds.sources,
            catalog=self.builds,
            configs=self.image_configs,
        )

    def build_bases(
        self, rows: Sequence[EvaluatedBaseImage], evaluated: Sequence[EvaluatedInstallation]
    ) -> list[EvaluatedBaseImage]:
        """M55: each custom build's base, with its own currency (`build_upgrades`)."""
        out: list[EvaluatedBaseImage] = []
        for b in rows:
            if b.build and b.image_source == ImageSource.CUSTOM:
                inside = [e for e in evaluated if e.image_installation_id == b.installation_id]
                base = build_upgrades.build_base(
                    b,
                    inside,
                    self.builds,
                    names=self.image_names,
                    repositories={pid: prod.image_repository for pid, prod in self.by_id.items()},
                    tags=self.evidence.image_tags,
                    configs=self.image_configs,
                )
                b = b.model_copy(update={"base": base})
            out.append(b)
        return out

    def build_targets(
        self,
        installations: Sequence[EvaluatedInstallation],
        rows: Sequence[EvaluatedBaseImage],
        items: Sequence[SoftwareInstallation],
    ) -> list[EvaluatedInstallation]:
        """M55 (D-73): a finding inside a custom build gets its target from the image's newer
        builds, then its own layer: the team's software its own release, the base's contents
        a rebuild on the base's newer tag or build."""
        by_ref = {
            b.installation_id: b for b in rows if b.build and b.image_source == ImageSource.CUSTOM
        }
        phases = {x.installation_id: x.recorded_lifecycle_phase for x in items}
        out: list[EvaluatedInstallation] = []
        for e in installations:
            b = by_ref.get(e.image_installation_id or "")
            if b is None or policy.finding_code(e.support_ends_band, e.lifecycle_status) is None:
                out.append(e)
                continue
            base = b.base
            target = build_upgrades.target(
                e,
                b,
                self.builds,
                names=self.image_names,
                clears=partial(self.clears, e, phase=phases.get(e.installation_id)),
                base_named=partial(
                    self.tag_version,
                    self.by_id[base.product_id].image_repository
                    if base and base.product_id in self.by_id
                    else None,
                    product_id=e.product_id,
                ),
            )
            out.append(e.model_copy(update={"image_target": target}))
        return out

    def tag_version(self, repository: str | None, tag: str, product_id: str) -> str | None:
        """The version of `product_id` a known image's tag names (D-70: `14.18-bullseye`
        names PostgreSQL 14.18 and Debian 11), or None when the tag says nothing of it."""
        name = image_contents.known_name(repository)
        if name is None:
            return None
        reads, _ = image_contents.read_tag(name, tag)
        for r in reads:
            found = image_contents.match(r.product, self.catalog)
            if found is not None and found.product_id == product_id:
                return r.version
        return None

    def clears(self, e: EvaluatedInstallation, version: str, phase: LifecycleStatus | None) -> bool:
        """Would `version` of this content have no finding, on the same evidence?"""
        h = evaluate_installation(
            installation_id=e.installation_id,
            product_id=e.product_id,
            product_name=e.product_display_name,
            version=version,
            provenance=e.provenance,
            validity=EvidenceValidity(e.evidence_validity),
            is_os_layer=e.is_os_layer,
            recorded_phase=phase,
            evidence=self.evidence,
            assessment_date=self.assessment_date,
            config=self.config(e.product_id),
            kind=e.kind,
        )
        return policy.finding_code(h.support_ends_band, h.lifecycle_status) is None

    def image_targets(
        self,
        installations: Sequence[EvaluatedInstallation],
        base_images: Sequence[EvaluatedBaseImage],
        items: Sequence[SoftwareInstallation],
    ) -> list[EvaluatedInstallation]:
        """M52 (D-72, amends D-54): each content names its image, and a content with a
        finding gets its upgrade target through the image, never on its own."""
        by_ref = {b.installation_id: b for b in base_images}
        phases: dict[str, LifecycleStatus | None] = {}
        for x in items:
            phases[x.installation_id] = x.recorded_lifecycle_phase
            for d in x.runtime_dependencies:
                phases[d.dependency_id] = d.recorded_lifecycle_phase
        out: list[EvaluatedInstallation] = []
        for e in installations:
            b = by_ref.get(e.image_installation_id or "")
            if b is None:
                out.append(e)
                continue
            target: str | None = None
            # D-73: a custom image's targets come from the team's builds (not its tags).
            custom = b.image_source == ImageSource.CUSTOM
            code = policy.finding_code(e.support_ends_band, e.lifecycle_status)
            if not custom and code is not None:
                target = images.content_target(
                    e,
                    b,
                    named=partial(self.tag_version, b.repository, product_id=e.product_id),
                    clears=partial(self.clears, e, phase=phases.get(e.installation_id)),
                )
            out.append(
                e.model_copy(update={"image_reference": b.reference, "image_target": target})
            )
        return out

    def build_origins(
        self, installations: Sequence[EvaluatedInstallation], built: service_builds.Expanded
    ) -> list[EvaluatedInstallation]:
        """D-73: each content of a build says whether it came from the base or was added. An
        external build's own contents are neither: they carry no origin."""
        custom = ImageSource.CUSTOM
        out: list[EvaluatedInstallation] = []
        for e in installations:
            o = built.origins.get(e.installation_id)
            if o is not None and o[0] == "added" and self.builds.source(o[1][0]) != custom:
                o = None
            if o is not None:
                e = e.model_copy(
                    update={
                        "build_origin": o[0],
                        "from_build": builds.shown(o[1], self.image_names),
                    }
                )
            out.append(e)
        return out

    def chart_build(
        self,
        inst: SoftwareInstallation,
        charts: Mapping[str, ChartInstallation],
        k: builds.Key,
    ) -> tuple[SoftwareInstallation, service_builds.Expanded] | None:
        """M56 (D-73): a chart's build row as a reference row (its own ID, in the chart) and
        the build's contents; a stale chart context makes every content Gray (D-27). None
        when the catalog doesn't hold the build (the row is then evaluated as it stands)."""
        if k not in self.builds.builds:
            return None
        validity = helm.effective_validity(inst, charts, self.chart_sources)
        stale = validity == EvidenceValidity.STALE_CHART_CONTEXT
        ex = service_builds.expand(
            k,
            self.builds,
            self.image_names,
            rid=inst.installation_id,
            validity=validity if stale else None,
        )
        ref = ex.items[0].model_copy(
            update={
                "owner_chart_installation_id": inst.owner_chart_installation_id,
                "provenance": inst.provenance,
                "evidence_validity": validity,
                "chart_context": inst.chart_context,
            }
        )
        return ref, ex

    def chart_build_row(
        self,
        b: EvaluatedBaseImage,
        run: chart_versions.ChartImageRun,
        chart: ChartInstallation,
        evaluated: Sequence[EvaluatedInstallation],
    ) -> EvaluatedBaseImage:
        """D-76: an image a chart deploys. An external chart's image compares with the
        same-named image of the chart's newest stable version (D-34), read from the catalog
        when it holds that version, else from Artifact Hub's declaration; a custom image
        keeps the team's builds; an image the newest version can't speak for keeps its own
        registry tags. A custom chart's image compares as a container's build does (D-78)."""
        update: dict[str, Any] = {
            "build": True,
            "owner_chart_installation_id": chart.chart_installation_id,
            "provenance": run.provenance,
            "chart_image": run.name,
            "chart_override": run.own,
        }
        pid = chart.product_id
        product = self.by_id.get(pid)
        chart_name = product.display_name if product else pid
        if self.charts.is_custom(pid):
            return self.custom_chart_image(b, run, chart, update, chart_name)
        if b.image_source == ImageSource.CUSTOM:
            return b.model_copy(update=update)
        evidence = self.evidence.charts.get(pid)
        target = self.charts.version(pid, evidence.chart_version) if evidence is not None else None
        cur = (
            chart_versions.image_currency(
                run=run,
                target=target,
                chart_name=chart_name,
                names=self.image_names,
                tags_url=evidence.source_url if evidence is not None else None,
            )
            if target is not None
            else None
        )
        chart_version = target.version if target is not None else None
        pin = chart_builds.pin_of(run.provenance) if run.own else None
        if cur is None:
            refreshed = bool(self.evidence.releases.get(pid))
            if not chart_builds.uses_chart(product, evidence, chart_refreshed=refreshed):
                return b.model_copy(update=update)
            cmp = chart_builds.compare(
                k=builds.row_key(b.product_id, b.tag, b.digest, b.build_label is not None),
                image_name=self.image_names.get(b.product_id, b.product_id),
                repository=b.repository,
                provenance=run.provenance if run.own else VersionProvenance.CHART_DEFAULT,
                chart_product=product,
                chart_evidence=evidence,
            )
            cur, chart_version, pin = cmp.currency, cmp.chart_version, cmp.pin
        inside_newer = any(
            e.currency_band == CurrencyBand.AMBER
            for e in evaluated
            if e.image_installation_id == b.installation_id
        )
        return b.model_copy(
            update={
                **update,
                **_currency_fields(cur, rebuilt=b.rebuilt),
                # No chart comparison while a content has a newer version: the image
                # counts once, unconfirmed, so no update is lost (as D-72's tags).
                "update_unconfirmed": cur.band == CurrencyBand.GRAY and inside_newer,
                "update_basis": "chart",
                "chart_version": chart_version,
                "chart_pin": pin,
            }
        )

    def custom_chart_support(
        self,
        installations: Sequence[EvaluatedInstallation],
        base_images: Sequence[EvaluatedBaseImage],
        charts: Sequence[ChartInstallation],
    ) -> list[EvaluatedInstallation]:
        """D-78: a custom chart's row shows the rollup of the images it deploys (most urgent
        lifecycle, worst band, that band's earliest date) in place of Unknown, for display
        only (`support_from_images`): its images' contents already count."""
        custom = {c.chart_installation_id for c in charts if self.charts.is_custom(c.product_id)}
        out: list[EvaluatedInstallation] = []
        for e in installations:
            imgs = [
                b
                for b in base_images
                if e.kind == "chart"
                and e.installation_id in custom
                and b.owner_chart_installation_id == e.installation_id
            ]
            if imgs:
                band = policy.worst_support_ends_band(b.support_ends_band for b in imgs)
                dates = [b.support_end_date for b in imgs if b.support_ends_band == band]
                end = min((d for d in dates if d), default=None)
                status = policy.most_urgent_lifecycle(b.lifecycle_status for b in imgs)
                names = ", ".join(dict.fromkeys(b.chart_image or b.reference for b in imgs))
                e = e.model_copy(
                    update={
                        "lifecycle_status": status,
                        "support_ends_band": band,
                        "support_end_date": end,
                        "support_end_rule": None,
                        "support_from_images": True,
                        "support_note": f"From the images it deploys ({names}): a custom chart "
                        "has no support dates of its own.",
                        "release_line_activity": None,
                        "sort_key": policy.installation_sort_key(
                            lifecycle_status=status,
                            is_os_layer=False,
                            support_end_date=end,
                            currency_band=e.currency_band,
                            name=f"{e.product_display_name} {e.recorded_version or ''}",
                        ),
                    }
                )
            out.append(e)
        return out

    def custom_chart_image(
        self,
        b: EvaluatedBaseImage,
        run: chart_versions.ChartImageRun,
        chart: ChartInstallation,
        update: dict[str, Any],
        chart_name: str,
    ) -> EvaluatedBaseImage:
        """D-78: a custom chart's image compares as a container's build does (an external
        image with its registry tags, a custom image with the team's builds); the hover
        names the chart version that brings its newer tag, and an update the chart's own
        newer version already brings comes with it, never counted on its own."""
        versions = self.charts.versions.get(chart.product_id, {})
        chart_update = chart_versions.custom_update(
            chart_name, chart.chart_version, versions, self.image_names
        )
        newer_tag = b.update_to if b.currency_band == CurrencyBand.AMBER else None
        fix = chart_versions.custom_image_fix(
            chart_name=chart_name,
            run=run,
            newer_tag=newer_tag,
            installed=chart.chart_version,
            versions=versions,
            chart_update=chart_update.target if chart_update.update_available else None,
        )
        note = "\n".join(x for x in (b.currency_note, fix.note) if x) or None
        return b.model_copy(
            update={
                **update,
                "update_basis": "upstream",
                "currency_note": note,
                "chart_comes_with": fix.comes_with,
            }
        )

    def chart_row(
        self, row: EvaluatedInstallation, chart: ChartInstallation
    ) -> EvaluatedInstallation:
        """D-76: a custom chart's update is the newest version the catalog holds; an
        external chart's (D-34) says what its newer version brings when the catalog holds
        that version."""
        pid = chart.product_id
        versions = self.charts.versions.get(pid, {})
        name = self.name(pid)
        if not self.charts.is_custom(pid):
            newer = row.update_to or row.newer_line_release
            target = versions.get(newer.strip()) if newer else None
            if target is None:
                return row
            note = chart_versions.brings_note(
                name, versions.get(chart.chart_version.strip()), target, self.image_names
            )
            return row.model_copy(update={"currency_note": note})
        upd = chart_versions.custom_update(name, chart.chart_version, versions, self.image_names)
        band = policy.currency_band(
            update_available=upd.update_available,
            evidence_validity=EvidenceValidity(row.evidence_validity),
            version_complete=row.version_complete,
        )
        return row.model_copy(
            update={
                "currency_band": band,
                "release_provider": f"{name} versions (catalog)"
                if band != CurrencyBand.GRAY
                else None,
                "update_to": upd.target if band == CurrencyBand.AMBER else None,
                "update_to_url": None,
                "newer_line_release": None,
                "latest_in_line": None,
                "newest_stable": None,
                "currency_note": upd.note,
                "sort_key": policy.installation_sort_key(
                    lifecycle_status=row.lifecycle_status,
                    is_os_layer=False,
                    support_end_date=row.support_end_date,
                    currency_band=band,
                    name=f"{name} {row.recorded_version or ''}",
                ),
            }
        )

    def config(self, product_id: str) -> ProductConfig | None:
        return self.configs.get(product_id)

    def chart_note(self, product_id: str) -> str | None:
        """D-76: the custom-chart sentence on a chart row's hover."""
        return chart_versions.CUSTOM_CHART_NOTE if self.charts.is_custom(product_id) else None

    def installation(
        self, inst: SoftwareInstallation, charts: Mapping[str, ChartInstallation] | None = None
    ) -> list[EvaluatedInstallation]:
        """The installation followed by its runtime dependencies (same evidence validity).

        A chart-owned derived version is stale when its chart context changed (D-27)."""
        if charts:
            inst = inst.model_copy(
                update={
                    "evidence_validity": helm.effective_validity(inst, charts, self.chart_sources)
                }
            )
        out = [
            evaluate_installation(
                installation_id=inst.installation_id,
                product_id=inst.product_id,
                product_name=self.name(inst.product_id),
                version=inst.recorded_version,
                provenance=inst.provenance,
                validity=inst.evidence_validity,
                is_os_layer=inst.is_os_layer,
                recorded_phase=inst.recorded_lifecycle_phase,
                evidence=self.evidence,
                assessment_date=self.assessment_date,
                config=self.config(inst.product_id),
                owner_chart_installation_id=inst.owner_chart_installation_id,
            )
        ]
        for dep in inst.runtime_dependencies:
            out.append(
                evaluate_installation(
                    installation_id=dep.dependency_id,
                    product_id=dep.product_id,
                    product_name=self.name(dep.product_id),
                    version=dep.recorded_version,
                    provenance=dep.provenance,
                    validity=inst.evidence_validity,
                    is_os_layer=False,
                    recorded_phase=dep.recorded_lifecycle_phase,
                    evidence=self.evidence,
                    assessment_date=self.assessment_date,
                    config=self.config(dep.product_id),
                    kind="runtime_dependency",
                    parent_installation_id=inst.installation_id,
                )
            )
        return out

    def installations(
        self,
        items: Iterable[SoftwareInstallation],
        charts: Mapping[str, ChartInstallation] | None = None,
    ) -> list[EvaluatedInstallation]:
        return [e for inst in items for e in self.installation(inst, charts)]


def _currency_fields(cur: currency.ImageCurrency, *, rebuilt: bool) -> dict[str, Any]:
    """An `EvaluatedBaseImage`'s currency fields from one comparison."""
    return {
        "currency_band": cur.band,
        "tag_provider": cur.provider,
        "tags_url": cur.tags_url,
        "update_to": cur.update_to.name if cur.update_to else None,
        "update_to_pushed_on": cur.update_to.pushed_on if cur.update_to else None,
        "newer_line_tag": cur.newer_line.name if cur.newer_line else None,
        "newer_line_pushed_on": cur.newer_line.pushed_on if cur.newer_line else None,
        "tags_not_checked": None,
        "rebuilt": rebuilt,
        "currency_note": cur.note,
    }


def _team_name(team_id: str, teams: Mapping[str, str]) -> str:
    if team_id == UNASSIGNED_TEAM_ID:
        return UNASSIGNED_TEAM_NAME
    return teams.get(team_id, team_id)


def evaluate_platform(p: Platform, ctx: _Ctx, teams: Mapping[str, str]) -> EvaluatedPlatform:
    """A platform's own software (D-73: it never holds a container image)."""
    installations = [currency.classified(i) for i in ctx.installations(p.installations)]
    return EvaluatedPlatform(
        platform_id=p.platform_id,
        display_name=p.display_name,
        category=p.category,
        platform_model=p.platform_model,
        expandable=p.platform_model == "layered",
        team_id=p.team_id,
        team_name=_team_name(p.team_id, teams),
        jira_component=p.jira_component,
        installations=installations,
        assessment=p.assessment,
        **summarize_risk(installations, name=p.display_name),
    )


def evaluate_service(
    s: Service, ctx: _Ctx, teams: Mapping[str, str], platform_names: Mapping[str, str]
) -> EvaluatedService:
    profiles = {p.profile_id: p for p in s.component_profiles}
    users: dict[str, list[str]] = {}
    for i in s.instances:
        users.setdefault(i.component_profile_id, []).append(i.instance_id)

    instances: list[EvaluatedInstance] = []
    for i in s.instances:
        profile = profiles.get(i.component_profile_id)
        charts = profile.chart_installations if profile else []
        # D-74: each container's build, as a reference row over its full contents, first.
        running = service_builds.instance_builds(profile, i, ctx.builds)
        built = [
            service_builds.expand(
                r.key,
                ctx.builds,
                ctx.image_names,
                rid=service_builds.ref_id(r.container, r.key),
            )
            for r in running
        ]
        container_of = {service_builds.ref_id(r.container, r.key): r.container for r in running}
        items = [
            *(x for b in built for x in b.items),
            *(profile.installations if profile else []),
        ]
        chart_ids = {c.chart_installation_id for c in charts}
        chart_refs: list[SoftwareInstallation] = []
        origins: dict[str, tuple[builds.Origin, builds.Key]] = {}
        # D-73: the build's contents first, under its reference row (which goes to
        # `base_images`, never into `installations`); then independent software (each
        # followed by its runtime dependencies), then each chart followed by the components
        # it owns (M23).
        refs = images.references(items)
        ref_ids = {r.installation_id for r in refs}
        installations: list[EvaluatedInstallation] = []
        for ref in refs:
            installations.extend(
                e.model_copy(update={"image_installation_id": ref.installation_id})
                for e in ctx.installations(images.contents(items, ref.installation_id))
            )
        installations.extend(
            ctx.installations(
                [
                    x
                    for x in items
                    if x.owner_chart_installation_id not in chart_ids
                    and x.base_image is None
                    and x.owner_image_installation_id not in ref_ids
                ],
                helm.service_charts(s),
            )
        )
        chart_runs: dict[str, tuple[chart_versions.ChartImageRun, ChartInstallation]] = {}
        for chart in charts:
            cv = ctx.charts.version(chart.product_id, chart.chart_version)
            row = evaluate_installation(
                installation_id=chart.chart_installation_id,
                product_id=chart.product_id,
                product_name=ctx.name(chart.product_id),
                version=chart.chart_version,
                provenance="manual",
                validity=EvidenceValidity.UNVERIFIED,
                is_os_layer=False,
                recorded_phase=None,
                evidence=ctx.evidence,
                assessment_date=ctx.assessment_date,
                config=ctx.config(chart.product_id),
                kind="chart",
                currency_note=ctx.chart_note(chart.product_id),
            )
            installations.append(ctx.chart_row(row, chart))
            # D-76: the chart's images come from its catalog version (or the service's own
            # builds), each a build row in the chart over its contents.
            runs = chart_versions.chart_images(chart, cv, ctx.builds)
            context = helm.chart_context(chart, ctx.chart_sources)
            for run, x in zip(runs, chart_versions.rows(chart, runs, context), strict=True):
                deployed = ctx.chart_build(x, {chart.chart_installation_id: chart}, run.key)
                if deployed is None:
                    continue  # not a catalog build: the preview blocks it
                ref, ex = deployed
                chart_refs.append(ref)
                chart_runs[ref.installation_id] = (run, chart)
                origins.update(ex.origins)
                installations.extend(
                    e.model_copy(update={"image_installation_id": ref.installation_id})
                    for e in ctx.installations(ex.items[1:])
                )
        installations = ctx.build_origins(
            installations,
            service_builds.Expanded(
                origins={k: v for b in built for k, v in b.origins.items()} | origins
            ),
        )
        base_images = [
            ctx.chart_build_row(b, *chart_runs[b.installation_id], installations)
            if b.installation_id in chart_runs
            else b.model_copy(
                update={"build": True, "container": container_of.get(b.installation_id)}
            )
            if service_builds.is_build_row(b.installation_id)
            else b
            for b in ctx.base_images([*refs, *chart_refs], installations)
        ]
        base_images = ctx.build_bases(base_images, installations)
        installations = ctx.custom_chart_support(installations, base_images, charts)
        installations = images.mark_contents(installations, base_images)
        installations = build_upgrades.mark(installations, base_images, ctx.builds)
        installations = ctx.image_targets(installations, base_images, items)
        installations = ctx.build_targets(installations, base_images, items)
        # D-80: each row's same-line and newer-line facts from its final currency.
        installations = images.classified_installations(installations, base_images)
        base_images = [images.classified(b) for b in base_images]
        instances.append(
            EvaluatedInstance(
                instance_id=i.instance_id,
                display_name=i.display_name,
                hosting_platform_id=i.hosting_platform_id,
                hosting_platform_name=platform_names.get(
                    i.hosting_platform_id, i.hosting_platform_id
                ),
                environment=i.environment,
                component_profile_id=i.component_profile_id,
                profile_shared_with=[
                    x for x in users[i.component_profile_id] if x != i.instance_id
                ],
                installations=installations,
                base_images=base_images,
                containers=[
                    EvaluatedContainer(
                        name=r.container,
                        reference=builds.shown(r.key, ctx.image_names),
                        own=r.own,
                        base_image_id=service_builds.ref_id(r.container, r.key),
                        problem=b.problem,
                    )
                    for r, b in zip(running, built, strict=True)
                ],
                software_group=service_builds.software_group(i.component_profile_id, running),
                **summarize_risk(installations, name=i.display_name, base_images=base_images),
            )
        )
    every = [inst for i in instances for inst in i.installations]
    return EvaluatedService(
        service_id=s.service_id,
        display_name=s.display_name,
        team_id=s.team_id,
        team_name=_team_name(s.team_id, teams),
        jira_component=s.jira_component,
        customer_facing=s.customer_facing,
        instances=instances,
        assessment=s.assessment,
        **summarize_risk(
            every, name=s.display_name, base_images=[b for i in instances for b in i.base_images]
        ),
    )


# --- Jira ---

_WORK_FILTERS: dict[WorkFilter, frozenset[JiraWorkType | None] | None] = {
    WorkFilter.ALL: None,
    WorkFilter.FEATURE: frozenset({JiraWorkType.FEATURE}),
    WorkFilter.MAINTENANCE: frozenset({JiraWorkType.MAINTENANCE}),
    WorkFilter.UNPLANNED: frozenset({JiraWorkType.UNPLANNED}),
    WorkFilter.MAINTENANCE_UNPLANNED: frozenset({JiraWorkType.MAINTENANCE, JiraWorkType.UNPLANNED}),
}


def component_map(platforms: Sequence[Platform], services: Sequence[Service]) -> jira.ComponentMap:
    return jira.ComponentMap(
        services={s.jira_component: s.service_id for s in services if s.jira_component},
        platforms={p.jira_component: p.platform_id for p in platforms if p.jira_component},
        instances=[
            jira.InstanceRef(i.instance_id, s.service_id, i.hosting_platform_id)
            for s in services
            for i in s.instances
        ],
    )


def work_summaries(
    tickets: Sequence[JiraTicket], cmap: jira.ComponentMap
) -> dict[WorkFilter, list[JiraWorkSummary]]:
    deduped = jira.dedupe_tickets(tickets)
    out: dict[WorkFilter, list[JiraWorkSummary]] = {}
    for wf, types in _WORK_FILTERS.items():
        subset = deduped if types is None else [t for t in deduped if t.work_type in types]
        summaries = jira.summarize(subset, cmap)
        out[wf] = [summaries[b] for b in sorted(summaries)]
    return out


def snapshot_tickets(
    tickets: Sequence[JiraTicket], cmap: jira.ComponentMap
) -> list[SnapshotTicket]:
    """Each attributed ticket once, with the records it counts for (Home by month, D-46).
    Unattributed tickets count nowhere, as in Completed work."""
    out: list[SnapshotTicket] = []
    for t in jira.dedupe_tickets(tickets):
        a = jira.attribute(t, cmap)
        if not a.is_attributed:
            continue
        out.append(
            SnapshotTicket(
                key=t.key,
                resolved_on=t.resolved_at.date() if t.resolved_at else None,
                work_type=t.work_type,
                service_ids=sorted(a.service_ids),
                platform_ids=sorted(a.platform_ids),
            )
        )
    return out


# --- Snapshot ---


def _chart_facts(releases: Sequence[ReleaseEvidence]) -> dict[str, Any]:
    """D-33: a chart its publisher deprecated on Artifact Hub, with a link to its page."""
    deprecated = next((r for r in releases if r.chart_deprecated), None)
    return {
        "chart_deprecated": deprecated is not None,
        "chart_page_url": deprecated.source_url if deprecated else None,
    }


def build_snapshot(
    *,
    snapshot_id: str,
    assessment_date: date,
    generated_at: datetime,
    teams: Sequence[Team],
    products: Sequence[SoftwareProduct],
    platforms: Sequence[Platform],
    services: Sequence[Service],
    evidence: EvidenceIndex | None = None,
    tickets: Sequence[JiraTicket] = (),
    evidence_refreshed_at: datetime | None = None,
) -> ReportSnapshot:
    ctx = _Ctx(products, evidence or EvidenceIndex(), assessment_date)
    team_names = {t.team_id: t.display_name for t in teams}
    platform_names = {p.platform_id: p.display_name for p in platforms}
    evaluated_platforms = sorted(
        (evaluate_platform(p, ctx, team_names) for p in platforms), key=lambda p: p.sort_key
    )
    evaluated_services = sorted(
        (evaluate_service(s, ctx, team_names, platform_names) for s in services),
        key=lambda s: s.sort_key,
    )
    return ReportSnapshot(
        snapshot_id=snapshot_id,
        assessment_date=assessment_date,
        generated_at=generated_at,
        evidence_refreshed_at=evidence_refreshed_at,
        teams=[
            *(SnapshotTeam(team_id=t.team_id, display_name=t.display_name) for t in teams),
            SnapshotTeam(team_id=UNASSIGNED_TEAM_ID, display_name=UNASSIGNED_TEAM_NAME),
        ],
        products=[
            SnapshotProduct(
                product_id=p.product_id,
                display_name=p.display_name,
                package_type=p.package_type,
                has_source=bool(p.lifecycle_source or p.release_source),
                newest_line_policy_url=p.newest_line_policy_url if p.newest_line_only else None,
                orchestration=p.orchestration,
                operating_system=p.operating_system,
                **_chart_facts(ctx.evidence.releases.get(p.product_id, ())),
            )
            for p in products
        ],
        platforms=evaluated_platforms,
        services=evaluated_services,
        work_summaries=work_summaries(tickets, cmap := component_map(platforms, services)),
        tickets=snapshot_tickets(tickets, cmap),
    )
