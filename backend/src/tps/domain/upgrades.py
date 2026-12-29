"""Upgrades due (D-53, D-54, D-56): which installations need upgrade work. Pure; facts
already on the evaluated installations, nothing new ranked.

An installation needs upgrade work in the first band that holds it: past its support
end or EOL (support-ends band Red, or the EOL phase with no date), support ends within 6
months (Amber), a Likely unsupported release line (D-36), or another confirmed newer
release (version currency Amber, D-39). The Software page's filter lists all four bands
per version (`is_due`); the Platforms and Services filter uses the first three per record
(`is_record_due`, a record's own software only): a newer release alone is not upgrade
work there. Priorities lists those records in Where to focus (D-56).

D-72: a base image row's newer tag is its update (its contents hold its findings); a
content's newer version comes with its image and is never an update of its own.
"""

from collections.abc import Iterable

from tps.domain import currency, report
from tps.schemas.common import CurrencyBand, FindingCode, ReleaseLineTier, UpgradeBand
from tps.schemas.snapshot import EvaluatedInstallation

RECORD_BANDS = (UpgradeBand.PAST_END, UpgradeBand.ENDS_SOON, UpgradeBand.LIKELY_UNSUPPORTED)


def band(i: EvaluatedInstallation) -> UpgradeBand | None:
    """The installation's Upgrades due band, or None when it needs no upgrade work. Past
    end holds Where to focus's "support ended" and "EOL" findings (an EOL phase with no
    date too), Ends soon its "ends within 6 months"."""
    if i.kind == "base_image":
        # D-72: an image's support comes from its contents (they hold the finding); only
        # its newer tag is its own upgrade work.
        return UpgradeBand.UPDATE if i.currency_band == CurrencyBand.AMBER and i.update_to else None
    code = report.finding_code(i)
    if code in (FindingCode.SUPPORT_ENDED, FindingCode.EOL):
        return UpgradeBand.PAST_END
    if code == FindingCode.SUPPORT_ENDS_SOON:
        return UpgradeBand.ENDS_SOON
    a = i.release_line_activity
    if a is not None and a.tier == ReleaseLineTier.LIKELY_UNSUPPORTED:
        return UpgradeBand.LIKELY_UNSUPPORTED
    if currency.counts_as_update(i) and i.update_to:  # a content's comes with its image
        return UpgradeBand.UPDATE
    return None


def is_due(i: EvaluatedInstallation) -> bool:
    """The Software page's Upgrades due filter: any of the four bands."""
    return band(i) is not None


def record_band(i: EvaluatedInstallation) -> UpgradeBand | None:
    """The band for a record's upgrade work: a newer release alone does not count."""
    b = band(i)
    return b if b in RECORD_BANDS else None


def is_record_due(installations: Iterable[EvaluatedInstallation]) -> bool:
    """The Platforms and Services Upgrades due filter: the record's own software."""
    return any(record_band(i) is not None for i in installations)
