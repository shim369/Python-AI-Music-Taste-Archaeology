from __future__ import annotations

import pytest

from music_taste.config import AnalysisThresholds
from music_taste.services.analysis.stats import (
    Finding,
    additional_needed,
    bootstrap_mean_difference,
    classify_difference,
    wilson_interval,
    z_value,
)

T = AnalysisThresholds()


def test_z_value_for_95_percent() -> None:
    assert z_value(0.95) == pytest.approx(1.95996, abs=1e-4)


@pytest.mark.parametrize(
    ("k", "n", "low", "high"),
    [
        (0, 10, 0.0, 0.2775),
        (5, 10, 0.2366, 0.7634),
        (10, 10, 0.7225, 1.0),
    ],
)
def test_wilson_interval_known_values(k: int, n: int, low: float, high: float) -> None:
    lo, hi = wilson_interval(k, n, 0.95)
    assert lo == pytest.approx(low, abs=1e-4)
    assert hi == pytest.approx(high, abs=1e-4)


@pytest.mark.parametrize(("k", "n"), [(0, 0), (-1, 5), (6, 5)])
def test_wilson_interval_rejects_invalid_input(k: int, n: int) -> None:
    with pytest.raises(ValueError):
        wilson_interval(k, n, 0.95)


def test_bootstrap_is_reproducible_and_contains_point_estimate() -> None:
    a, b = [1, 1, 1, 0, 1, 1], [0, 0, 1, 0, 0, 0]
    first = bootstrap_mean_difference(a, b, confidence_level=0.95, samples=2000, seed=1)
    second = bootstrap_mean_difference(a, b, confidence_level=0.95, samples=2000, seed=1)

    diff, low, high = first
    assert first == second
    assert diff == pytest.approx(5 / 6 - 1 / 6)
    assert low <= diff <= high


def test_bootstrap_requires_both_groups() -> None:
    with pytest.raises(ValueError):
        bootstrap_mean_difference([], [1], confidence_level=0.95, samples=100, seed=1)


@pytest.mark.parametrize(
    ("n_a", "n_b", "low", "high", "expected"),
    [
        (4, 10, 0.2, 0.6, Finding.INSUFFICIENT_DATA),  # below min_group_size=5
        (5, 5, 0.01, 0.6, Finding.HIGHER),
        (5, 5, -0.6, -0.01, Finding.LOWER),
        (20, 20, -0.08, 0.09, Finding.NO_PRACTICAL_DIFFERENCE),
        (5, 5, -0.3, 0.4, Finding.UNCLEAR),
        (5, 5, 0.0, 0.4, Finding.UNCLEAR),  # touching zero is not enough
    ],
)
def test_classify_difference(
    n_a: int, n_b: int, low: float, high: float, expected: Finding
) -> None:
    assert classify_difference(n_a, n_b, low, high, T) is expected


def test_additional_needed() -> None:
    assert additional_needed(2, T) == 3
    assert additional_needed(9, T) == 0
