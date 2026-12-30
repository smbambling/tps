from datetime import date

import pytest

from tps.domain import policy as p
from tps.schemas.common import (
    CurrencyBand as C,
)
from tps.schemas.common import (
    EvidenceValidity as V,
)
from tps.schemas.common import (
    LifecycleStatus as L,
)
from tps.schemas.common import (
    SupportEndRule as R,
)
from tps.schemas.common import (
    SupportEndsBand as B,
)

TODAY = date(2026, 6, 15)


@pytest.mark.parametrize(
    ("start", "months", "expected"),
    [
        (date(2026, 1, 15), 6, date(2026, 7, 15)),
        (date(2026, 8, 31), 6, date(2027, 2, 28)),
        (date(2027, 8, 31), 6, date(2028, 2, 29)),
        (date(2026, 12, 1), 1, date(2027, 1, 1)),
    ],
)
def test_add_calendar_months(start, months, expected):
    assert p.add_calendar_months(start, months) == expected


# --- Support-ends band (SPEC §5, D-5: dates only) ---
@pytest.mark.parametrize(
    ("end", "validity", "expected"),
    [
        (date(2026, 6, 14), V.VALID, B.RED),  # before assessment date
        (date(2026, 6, 15), V.VALID, B.AMBER),  # on assessment date
        (date(2026, 12, 15), V.VALID, B.AMBER),  # exactly +6 months, inclusive
        (date(2026, 12, 16), V.VALID, B.GREEN),  # just past window
        (date(2029, 5, 31), V.VALID, B.GREEN),  # RHEL Maintenance example
        (None, V.VALID, B.GRAY),  # no usable date
        (date(2026, 6, 1), V.STALE_CHART_CONTEXT, B.GRAY),  # stale beats date
        (date(2026, 7, 1), V.UNVERIFIED, B.AMBER),
    ],
)
def test_support_ends_band(end, validity, expected):
    assert (
        p.support_ends_band(
            assessment_date=TODAY, support_end_date=end, evidence_validity=validity
        )
        == expected
    )


def test_support_ends_band_ignores_supported_flag():
    # Dates only: no date means gray even if upstream says unsupported.
    assert (
        p.support_ends_band(
            assessment_date=TODAY, support_end_date=None, evidence_validity=V.VALID
        )
        == B.GRAY
    )


# --- Lifecycle status (D-5) ---
@pytest.mark.parametrize(
    ("end", "phase", "supported", "recorded", "validity", "expected"),
    [
        (date(2026, 1, 1), L.SUPPORTED, True, None, V.VALID, L.EOL),  # past end date
        (date(2029, 5, 31), L.MAINTENANCE, True, None, V.VALID, L.MAINTENANCE),
        (None, L.EXTENDED, None, None, V.VALID, L.EXTENDED),
        (None, None, False, None, V.VALID, L.EOL),
        (None, None, True, None, V.VALID, L.SUPPORTED),
        (None, None, None, L.MAINTENANCE, V.VALID, L.MAINTENANCE),  # recorded fallback
        (
            None,
            L.SUPPORTED,
            None,
            L.EOL,
            V.VALID,
            L.SUPPORTED,
        ),  # upstream beats recorded
        (None, None, None, None, V.VALID, L.UNKNOWN),
        (date(2030, 1, 1), L.SUPPORTED, True, None, V.STALE_CHART_CONTEXT, L.UNKNOWN),
    ],
)
def test_lifecycle_status(end, phase, supported, recorded, validity, expected):
    assert (
        p.lifecycle_status(
            assessment_date=TODAY,
            support_end_date=end,
            phase=phase,
            is_supported=supported,
            recorded_phase=recorded,
            evidence_validity=validity,
        )
        == expected
    )


# --- Version currency (D-7) ---
@pytest.mark.parametrize(
    ("update", "validity", "complete", "expected"),
    [
        (True, V.VALID, True, C.AMBER),
        (False, V.VALID, True, C.GREEN),
        (None, V.VALID, True, C.GRAY),
        (True, V.STALE_CHART_CONTEXT, True, C.GRAY),
        (False, V.VALID, False, C.GRAY),  # incomplete K3s/RKE2 version
    ],
)
def test_currency_band(update, validity, complete, expected):
    assert (
        p.currency_band(
            update_available=update,
            evidence_validity=validity,
            version_complete=complete,
        )
        == expected
    )


# --- K3s/RKE2 (D-16) ---
@pytest.mark.parametrize(
    ("product", "version", "expected"),
    [
        ("k3s", "v1.30.4+k3s1", True),
        ("k3s", "1.30.4", False),
        ("rke2", "v1.30.4+rke2r2", True),
        ("rke2", "v1.30.4+k3s1", False),
        ("postgresql", "15.2", True),  # not a K3s/RKE2 product
        ("k3s", None, False),
    ],
)
def test_is_complete_version(product, version, expected):
    assert p.is_complete_version(product, version) is expected


RELEASES = {
    (1, 29): date(2023, 12, 13),
    (1, 30): date(2024, 4, 17),
    (1, 31): date(2024, 8, 13),
    (1, 32): date(2024, 12, 11),
}


@pytest.mark.parametrize(
    ("vendor", "line", "expected"),
    [
        # N+3 (1.32) released before vendor date -> rule sets the date.
        (date(2025, 6, 28), "v1.29.5+k3s1", (date(2024, 12, 11), R.N_MINUS_2)),
        # Vendor date earlier than N+3 release.
        (date(2024, 10, 1), "1.29", (date(2024, 10, 1), R.VENDOR)),
        # N+3 (1.33) not released: vendor date only, never projected.
        (date(2025, 10, 28), "v1.30.4+k3s1", (date(2025, 10, 28), R.VENDOR)),
        (None, "v1.30.4+k3s1", (None, None)),
        (None, "v1.29.1+rke2r1", (date(2024, 12, 11), R.N_MINUS_2)),
        # Tie goes to vendor.
        (date(2024, 12, 11), "1.29", (date(2024, 12, 11), R.VENDOR)),
        # Unparseable line: vendor only.
        (date(2025, 1, 1), "latest", (date(2025, 1, 1), R.VENDOR)),
    ],
)
def test_k3s_rke2_support_end(vendor, line, expected):
    assert (
        p.k3s_rke2_support_end(
            vendor_date=vendor, version=line, minor_release_dates=RELEASES
        )
        == expected
    )


# --- Sort keys (SPEC §5 ranking; urgency EOL→Extended→Maintenance→Unknown→Supported) ---
def _key(status, os=False, end=None, band=C.GREEN, name="x"):
    return p.installation_sort_key(
        lifecycle_status=status,
        is_os_layer=os,
        support_end_date=end,
        currency_band=band,
        name=name,
    )


def test_lifecycle_urgency_order():
    order = [L.SUPPORTED, L.UNKNOWN, L.EOL, L.MAINTENANCE, L.EXTENDED]
    assert sorted(order, key=lambda s: _key(s)) == [
        L.EOL,
        L.EXTENDED,
        L.MAINTENANCE,
        L.UNKNOWN,
        L.SUPPORTED,
    ]


def test_sort_tie_breakers():
    keys = {
        "os": _key(L.MAINTENANCE, os=True, end=date(2030, 1, 1)),
        "early": _key(L.MAINTENANCE, end=date(2027, 1, 1)),
        "late_update": _key(L.MAINTENANCE, end=date(2028, 1, 1), band=C.AMBER),
        "late": _key(L.MAINTENANCE, end=date(2028, 1, 1)),
        "no_date": _key(L.MAINTENANCE),
    }
    assert sorted(keys, key=keys.get) == [
        "os",
        "early",
        "late_update",
        "late",
        "no_date",
    ]


def test_sort_name_is_final_and_case_insensitive():
    assert _key(L.EOL, name="Alpha") < _key(L.EOL, name="beta")


def test_platform_sort_key_uses_most_urgent_installation():
    inst = [
        _key(L.SUPPORTED, end=date(2030, 1, 1)),
        _key(L.EXTENDED, end=date(2031, 1, 1)),
    ]
    a = p.platform_sort_key(inst, name="a")
    assert a[:4] == _key(L.EXTENDED, end=date(2031, 1, 1))[:4]
    assert a[4] == "a"
    empty = p.platform_sort_key([], name="b")
    assert empty > a
    assert empty[0] == p.LIFECYCLE_URGENCY[L.UNKNOWN]


# --- Rollups ---
def test_most_urgent_lifecycle():
    assert (
        p.most_urgent_lifecycle([L.SUPPORTED, L.MAINTENANCE, L.UNKNOWN])
        == L.MAINTENANCE
    )
    assert p.most_urgent_lifecycle([]) == L.UNKNOWN


@pytest.mark.parametrize(
    ("bands", "expected"),
    [
        ([B.GREEN, B.RED, B.AMBER], B.RED),
        ([B.GREEN, B.AMBER], B.AMBER),
        ([B.GREEN, B.GRAY], B.GRAY),
        ([B.GREEN], B.GREEN),
        ([], B.GRAY),
    ],
)
def test_worst_support_ends_band(bands, expected):
    assert p.worst_support_ends_band(bands) == expected


def test_rollup_counts():
    r = p.rollup(
        support_bands=[B.RED, B.RED, B.AMBER, B.GREEN, B.GRAY],
        currency_bands=[C.AMBER, C.GREEN, C.GRAY, C.AMBER, C.GREEN],
    )
    assert (r.red_count, r.amber_count, r.green_count, r.gray_count) == (2, 1, 1, 1)
    assert r.confirmed_update_count == 2
