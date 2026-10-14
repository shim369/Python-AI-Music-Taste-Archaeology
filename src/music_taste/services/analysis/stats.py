"""Small, dependency-free statistics helpers (NumPy + stdlib only).

The analysis deliberately avoids p-values. Every estimate comes with its sample size
and an interval, and a difference is only called a tendency when the interval
excludes zero. Thresholds come from `AnalysisThresholds` so the UI can show them.
"""

from __future__ import annotations

import enum
import math
from statistics import NormalDist

import numpy as np
from numpy.typing import ArrayLike

from music_taste.config import AnalysisThresholds


class Finding(enum.StrEnum):
    INSUFFICIENT_DATA = "insufficient_data"
    HIGHER = "higher"
    LOWER = "lower"
    NO_PRACTICAL_DIFFERENCE = "no_practical_difference"
    UNCLEAR = "unclear"


def z_value(confidence_level: float) -> float:
    return NormalDist().inv_cdf((1 + confidence_level) / 2)


def wilson_interval(successes: int, n: int, confidence_level: float) -> tuple[float, float]:
    """Wilson score interval for a proportion; well-behaved for small n and rates near 0 or 1."""
    if n <= 0:
        raise ValueError("n must be positive")
    if not 0 <= successes <= n:
        raise ValueError("successes must be between 0 and n")
    z = z_value(confidence_level)
    p = successes / n
    denom = 1 + z**2 / n
    centre = (p + z**2 / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def bootstrap_mean_difference(
    a: ArrayLike,
    b: ArrayLike,
    *,
    confidence_level: float,
    samples: int,
    seed: int,
) -> tuple[float, float, float]:
    """Difference of means (a - b) with a percentile bootstrap interval.

    Works for 0/1 outcomes (like-rate) and for 1-5 scores. Seeded for reproducibility.
    """
    xa = np.asarray(a, dtype=float)
    xb = np.asarray(b, dtype=float)
    if xa.size == 0 or xb.size == 0:
        raise ValueError("both groups need at least one observation")
    rng = np.random.default_rng(seed)
    resampled_a = rng.choice(xa, size=(samples, xa.size), replace=True).mean(axis=1)
    resampled_b = rng.choice(xb, size=(samples, xb.size), replace=True).mean(axis=1)
    diffs = resampled_a - resampled_b
    alpha = (1 - confidence_level) / 2
    low, high = np.quantile(diffs, [alpha, 1 - alpha])
    return float(xa.mean() - xb.mean()), float(low), float(high)


def classify_difference(
    n_a: int, n_b: int, ci_low: float, ci_high: float, thresholds: AnalysisThresholds
) -> Finding:
    if min(n_a, n_b) < thresholds.min_group_size:
        return Finding.INSUFFICIENT_DATA
    if ci_low > 0:
        return Finding.HIGHER
    if ci_high < 0:
        return Finding.LOWER
    if -thresholds.practical_zero <= ci_low and ci_high <= thresholds.practical_zero:
        return Finding.NO_PRACTICAL_DIFFERENCE
    return Finding.UNCLEAR


def additional_needed(n: int, thresholds: AnalysisThresholds) -> int:
    return max(0, thresholds.min_group_size - n)
