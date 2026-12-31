"""Canonical band, lifecycle, ranking, and rollup rules (SPEC §5). Pure functions."""

import calendar
import re
from collections.abc import Iterable, Mapping
from datetime import date

from tps.schemas.common import (
    CurrencyBand,
    EvidenceValidity,
    FindingCode,
    LifecycleStatus,
    SupportEndRule,
    SupportEndsBand,
)
from tps.schemas.snapshot import ReportRollup, SortKey

RUNWAY_MONTHS = 6

# D-39 automatic update check: is the installed release line maintained?
# Step 2: this many stable releases in the line after its successor's first stable release.
LINE_MAINTAINED_MIN_RELEASES = 2
# Step 3: this share of older lines got a stable release after their successor's first.
PARALLEL_LINES_MIN_SHARE = 0.5


def add_calendar_months(start: date, months: int) -> date:
    """Add calendar months, clamping the day to the target month's last day."""
    total = (start.month - 1) + months
    year, month = start.year + total // 12, total % 12 + 1
    return date(year, month, min(start.day, calendar.monthrange(year, month)[1]))


# --- Findings ---


def finding_code(band: SupportEndsBand, status: LifecycleStatus) -> FindingCode | None:
    """The single most severe finding for an installation's band and lifecycle, or None.

    Red covers EOL with a date, so one installation never yields two findings.
    Update availability and Gray/Unknown are not findings.
    """
    if band == SupportEndsBand.RED:
        return FindingCode.SUPPORT_ENDED
    if status == LifecycleStatus.EOL:
        return FindingCode.EOL
    if band == SupportEndsBand.AMBER:
        return FindingCode.SUPPORT_ENDS_SOON
    if status == LifecycleStatus.EXTENDED:
        return FindingCode.EXTENDED
    return None


# --- Support-ends band (dates only) ---


def support_ends_band(
    *,
    assessment_date: date,
    support_end_date: date | None,
    evidence_validity: EvidenceValidity,
    open_ended: bool = False,
) -> SupportEndsBand:
    """`open_ended` (D-79): the lifecycle evidence says the line is supported and names no
    end date. With no date from any rule that is No end yet, never Unknown or Green."""
    if evidence_validity == EvidenceValidity.STALE_CHART_CONTEXT:
        return SupportEndsBand.GRAY
    if support_end_date is None:
        return SupportEndsBand.OPEN if open_ended else SupportEndsBand.GRAY
    if support_end_date < assessment_date:
        return SupportEndsBand.RED
    if support_end_date <= add_calendar_months(assessment_date, RUNWAY_MONTHS):
        return SupportEndsBand.AMBER
    return SupportEndsBand.GREEN


# --- Lifecycle status ---


def lifecycle_status(
    *,
    assessment_date: date,
    support_end_date: date | None,
    phase: LifecycleStatus | None,
    is_supported: bool | None,
    recorded_phase: LifecycleStatus | None,
    evidence_validity: EvidenceValidity,
) -> LifecycleStatus:
    """Upstream evidence first; the manually recorded phase is only a fallback."""
    if evidence_validity == EvidenceValidity.STALE_CHART_CONTEXT:
        return LifecycleStatus.UNKNOWN
    if support_end_date is not None and support_end_date < assessment_date:
        return LifecycleStatus.EOL
    if phase is not None and phase != LifecycleStatus.UNKNOWN:
        return phase
    if is_supported is False:
        return LifecycleStatus.EOL
    if is_supported is True:
        return LifecycleStatus.SUPPORTED
    if recorded_phase is not None:
        return recorded_phase
    return LifecycleStatus.UNKNOWN


# --- Version currency ---


def currency_band(
    *,
    update_available: bool | None,
    evidence_validity: EvidenceValidity,
    version_complete: bool = True,
) -> CurrencyBand:
    if (
        evidence_validity == EvidenceValidity.STALE_CHART_CONTEXT
        or not version_complete
        or update_available is None
    ):
        return CurrencyBand.GRAY
    return CurrencyBand.AMBER if update_available else CurrencyBand.GREEN


# --- K3s / RKE2 ---

_DISTRO_REVISION = {"k3s": re.compile(r"\+k3s\d+$"), "rke2": re.compile(r"\+rke2r\d+$")}
_MINOR_LINE = re.compile(r"^v?(\d+)\.(\d+)")


def is_k3s_rke2(product_id: str) -> bool:
    return product_id in _DISTRO_REVISION


def is_complete_version(product_id: str, version: str | None) -> bool:
    """K3s/RKE2 versions need their distribution revision. Advisory only (SPEC §2.9)."""
    if not is_k3s_rke2(product_id):
        return True
    return version is not None and bool(_DISTRO_REVISION[product_id].search(version.strip()))


def minor_line(version: str) -> tuple[int, int] | None:
    m = _MINOR_LINE.match(version.strip())
    return (int(m[1]), int(m[2])) if m else None


def k3s_rke2_support_end(
    *,
    vendor_date: date | None,
    version: str,
    minor_release_dates: Mapping[tuple[int, int], date],
) -> tuple[date | None, SupportEndRule | None]:
    """Earlier of the vendor date and the N/N−1/N−2 date (D-16).

    A minor line leaves N−2 when the third newer minor is released. That date only
    exists once the release has shipped: it is never projected. Ties go to vendor.
    """
    rule_date = None
    line = minor_line(version)
    if line is not None:
        rule_date = minor_release_dates.get((line[0], line[1] + 3))
    if rule_date is not None and (vendor_date is None or rule_date < vendor_date):
        return rule_date, SupportEndRule.N_MINUS_2
    if vendor_date is not None:
        return vendor_date, SupportEndRule.VENDOR
    return None, None


# --- Ranking ---

LIFECYCLE_URGENCY: dict[LifecycleStatus, int] = {
    LifecycleStatus.EOL: 0,
    LifecycleStatus.EXTENDED: 1,
    LifecycleStatus.MAINTENANCE: 2,
    LifecycleStatus.UNKNOWN: 3,
    LifecycleStatus.SUPPORTED: 4,
}


def installation_sort_key(
    *,
    lifecycle_status: LifecycleStatus,
    is_os_layer: bool,
    support_end_date: date | None,
    currency_band: CurrencyBand,
    name: str,
) -> SortKey:
    """Lifecycle urgency → OS layer first → earliest support end → has update → name."""
    return (
        LIFECYCLE_URGENCY[lifecycle_status],
        0 if is_os_layer else 1,
        support_end_date or date.max,
        0 if currency_band == CurrencyBand.AMBER else 1,
        name.casefold(),
    )


def platform_sort_key(installation_keys: Iterable[SortKey], *, name: str) -> SortKey:
    """A platform ranks by its most urgent installation (its own layers only)."""
    heads = [(k[0], k[1], k[2], k[3]) for k in installation_keys]
    a, b, c, d = min(heads, default=(LIFECYCLE_URGENCY[LifecycleStatus.UNKNOWN], 1, date.max, 1))
    return (a, b, c, d, name.casefold())


# --- Rollups ---

_BAND_SEVERITY: dict[SupportEndsBand, int] = {
    SupportEndsBand.RED: 0,
    SupportEndsBand.AMBER: 1,
    SupportEndsBand.GRAY: 2,
    SupportEndsBand.OPEN: 3,
    SupportEndsBand.GREEN: 4,
}


def most_urgent_lifecycle(statuses: Iterable[LifecycleStatus]) -> LifecycleStatus:
    return min(statuses, key=LIFECYCLE_URGENCY.__getitem__, default=LifecycleStatus.UNKNOWN)


def worst_support_ends_band(bands: Iterable[SupportEndsBand]) -> SupportEndsBand:
    """Red → Amber → Gray (unknown) → No end yet (D-79) → Green; no items is Gray."""
    return min(bands, key=_BAND_SEVERITY.__getitem__, default=SupportEndsBand.GRAY)


def rollup(
    *,
    support_bands: Iterable[SupportEndsBand],
    currency_bands: Iterable[CurrencyBand] = (),
) -> ReportRollup:
    counts = dict.fromkeys(SupportEndsBand, 0)
    for band in support_bands:
        counts[band] += 1
    return ReportRollup(
        red_count=counts[SupportEndsBand.RED],
        amber_count=counts[SupportEndsBand.AMBER],
        green_count=counts[SupportEndsBand.GREEN],
        gray_count=counts[SupportEndsBand.GRAY],
        open_count=counts[SupportEndsBand.OPEN],
        confirmed_update_count=sum(1 for c in currency_bands if c == CurrencyBand.AMBER),
    )
