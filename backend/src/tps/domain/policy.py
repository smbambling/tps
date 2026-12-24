import calendar
from datetime import date
from typing import Optional
from tps.schemas.common import EvidenceValidity, RunwayBand


def add_calendar_months(start_date: date, months: int) -> date:
    """Add exact calendar months, clamping day to the target month's last valid day."""
    total_months = (start_date.month - 1) + months
    year = start_date.year + (total_months // 12)
    month = (total_months % 12) + 1
    max_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(start_date.day, max_day))


def classify_runway(
    *,
    assessment_date: date,
    eol_date: Optional[date],
    is_supported: Optional[bool],
    evidence_validity: EvidenceValidity,
) -> RunwayBand:
    """
    Canonical deadline policy:
      - GRAY:  Evidence is stale (e.g., chart context changed) or insufficient.
      - RED:   Support ended strictly before assessment_date, or explicitly unsupported with no future date.
      - AMBER: Support ends on assessment_date or within 6 calendar months.
      - GREEN: Support deadline is strictly beyond 6 calendar months.
    """
    if evidence_validity == EvidenceValidity.STALE_CHART_CONTEXT:
        return RunwayBand.GRAY

    if eol_date is not None:
        if eol_date < assessment_date:
            return RunwayBand.RED
        six_month_horizon = add_calendar_months(assessment_date, 6)
        if eol_date <= six_month_horizon:
            return RunwayBand.AMBER
        return RunwayBand.GREEN

    if is_supported is False:
        return RunwayBand.RED

    return RunwayBand.GRAY


_BAND_URGENCY_RANK: dict[RunwayBand, int] = {
    RunwayBand.RED: 0,
    RunwayBand.AMBER: 1,
    RunwayBand.GREEN: 2,
    RunwayBand.GRAY: 3,
}


def installation_sort_key(
    *,
    runway_band: RunwayBand,
    is_os_layer: bool,
    eol_date: Optional[date],
    update_available: Optional[bool],
) -> tuple[int, int, str, int]:
    """
    Deterministic ordering for platforms and installations:
      1. Lifecycle runway urgency (Red -> Amber -> Green -> Gray)
      2. OS layer priority when tied (0 for OS layer, 1 for non-OS)
      3. Earliest recorded support-end date (ISO string, or '9999-12-31' if None)
      4. Confirmed available update (0 if True, 1 otherwise)
    """
    return (
        _BAND_URGENCY_RANK[runway_band],
        0 if is_os_layer else 1,
        eol_date.isoformat() if eol_date is not None else "9999-12-31",
        0 if update_available is True else 1,
    )
