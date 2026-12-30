from datetime import date

import pytest
from report_fixtures import NOW, lifecycle

from tps.domain import lifecycle as lc
from tps.schemas.inventory import ManualLifecycleEntry

D = date
RHEL8 = dict(
    maintenance_from=D(2024, 5, 31),
    support_end_date=D(2029, 5, 31),
    extended_end_date=D(2032, 5, 31),
)


@pytest.mark.parametrize(
    ("on", "extended", "phase", "end"),
    [
        (D(2023, 1, 1), False, "supported", D(2029, 5, 31)),
        (
            D(2026, 6, 1),
            False,
            "maintenance",
            D(2029, 5, 31),
        ),  # SPEC: Maintenance, Green
        (
            D(2030, 1, 1),
            False,
            "maintenance",
            D(2029, 5, 31),
        ),  # policy turns this into EOL
        (
            D(2026, 6, 1),
            True,
            "maintenance",
            D(2032, 5, 31),
        ),  # purchased: real end is eoes
        (D(2030, 1, 1), True, "extended", D(2032, 5, 31)),
    ],
)
def test_effective_dates(on, extended, phase, end):
    out = lc.effective(
        lifecycle("rhel", "8", **RHEL8), assessment_date=on, extended_purchased=extended
    )
    assert (out.phase, out.support_end_date) == (phase, end)


def test_extended_purchased_without_extended_date_keeps_normal_end():
    ev = lifecycle("x", "1", D(2025, 1, 1))
    out = lc.effective(ev, assessment_date=D(2026, 1, 1), extended_purchased=True)
    assert out.support_end_date == D(2025, 1, 1)


def test_stated_phase_wins_and_dateless_passes_is_supported():
    ev = lifecycle("x", "1", D(2030, 1, 1), phase="extended")
    assert (
        lc.effective(ev, assessment_date=D(2026, 1, 1), extended_purchased=False).phase
        == "extended"
    )
    bare = lc.effective(
        lifecycle("x", "1", is_supported=False),
        assessment_date=D(2026, 1, 1),
        extended_purchased=False,
    )
    assert (bare.phase, bare.support_end_date, bare.is_supported) == (None, None, False)


def test_match_precedence_manual_then_provider_then_fallback():
    provider = lifecycle("k3s", "1.30", provider_name="Rancher Government")
    fallback = lifecycle("k3s", "1.30", is_fallback=True, provider_name="K8s")
    fallback_only = lifecycle("k3s", "1.29", is_fallback=True, provider_name="K8s")
    manual = lc.manual_evidence(
        "k3s",
        [ManualLifecycleEntry(version_line="1.30", support_end_date=D(2026, 1, 1))],
        NOW,
    )
    evs = [fallback, provider, fallback_only]
    assert lc.match(evs, "v1.30.4+k3s1") is provider
    assert lc.match(evs, "v1.30.4+k3s1", manual).provider_name == "Manual"
    assert lc.match(evs, "v1.29.1+k3s1") is fallback_only
    assert lc.match(evs, "v1.31.0+k3s1") is None


def test_match_accepts_dot_x_lines():
    assert lc.match([lifecycle("r", "2.9.x")], "2.9.3").version_line == "2.9.x"
