"""Statistics and decision rules of PREREG-E0 sections 5.4, 7 and 8. Standard library only."""

from __future__ import annotations

import math
import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

BOOTSTRAP_SEED = 20261128
BOOTSTRAP_RESAMPLES = 2000
FLOOR = 0.05
CEILING = 0.95
REPRODUCIBILITY_MAX_RATE_GAP = 0.02
REPRODUCIBILITY_MIN_AGREEMENT = 0.95
CAP_PERCENTILE = 0.90
CAP_MARGIN = 1.25
CAP_ROUNDING = 1000


@dataclass(frozen=True)
class Interval:
    point: float
    low: float
    high: float

    @property
    def zero_width(self) -> bool:
        return self.low == self.high


def solved_rate(solved: Sequence[bool]) -> float:
    return sum(solved) / len(solved)


def paired_bootstrap(
    treatment: Sequence[bool],
    control: Sequence[bool],
    resamples: int = BOOTSTRAP_RESAMPLES,
    seed: int = BOOTSTRAP_SEED,
) -> Interval:
    """95 % percentile interval of the solved-rate difference, resampling tasks in pairs."""
    if len(treatment) != len(control) or not treatment:
        raise ValueError("paired bootstrap needs two non-empty samples of the same tasks")
    differences = [int(t) - int(c) for t, c in zip(treatment, control, strict=True)]
    n = len(differences)
    rng = random.Random(seed)
    means = sorted(sum(rng.choices(differences, k=n)) / n for _ in range(resamples))
    low = means[math.floor(0.025 * resamples)]
    high = means[math.ceil(0.975 * resamples) - 1]
    return Interval(sum(differences) / n, low, high)


def percentile_nearest_rank(values: Sequence[float], fraction: float) -> float:
    """Smallest value with at least ``fraction`` of the sample at or below it."""
    if not values:
        raise ValueError("percentile of an empty sample")
    ordered = sorted(values)
    return ordered[max(1, math.ceil(fraction * len(ordered))) - 1]


def token_cap(tokens_of_solved_tasks: Sequence[int], provisional_cap: int) -> int:
    """Section 5.4 step 4: 1.25 x the 90th percentile, rounded up to 1,000, capped."""
    p90 = percentile_nearest_rank(tokens_of_solved_tasks, CAP_PERCENTILE)
    rounded = math.ceil(CAP_MARGIN * p90 / CAP_ROUNDING) * CAP_ROUNDING
    return min(rounded, provisional_cap)


def select_retries(solved_rate_by_k: Mapping[int, float]) -> int:
    """Section 5.4 step 2: highest pooled solved rate; ties go to the smaller k."""
    best = max(solved_rate_by_k.values())
    return min(k for k, rate in solved_rate_by_k.items() if rate == best)


def at_floor(rate: float) -> bool:
    return rate < FLOOR


def informative(rate: float) -> bool:
    """Gate G4 for one arm: neither at floor nor at ceiling."""
    return FLOOR <= rate <= CEILING


def reproducible(first: Sequence[bool], second: Sequence[bool]) -> bool:
    """Gate G2 for one arm: two runs of the same tasks agree within the thresholds."""
    if len(first) != len(second) or not first:
        raise ValueError("reproducibility needs two non-empty runs of the same tasks")
    n = len(first)
    agreeing = sum(a == b for a, b in zip(first, second, strict=True))
    solved_gap = abs(sum(first) - sum(second))
    # Compared as counts, so a gap of exactly 2 points is not lost to rounding.
    return (
        solved_gap <= REPRODUCIBILITY_MAX_RATE_GAP * n + 1e-9
        and agreeing >= REPRODUCIBILITY_MIN_AGREEMENT * n - 1e-9
    )


def not_worse(difference: Interval) -> bool:
    """Gate G3: the interval of B - A is not entirely below 0.

    A zero-width interval is deterministic and is judged on its point estimate.
    """
    if difference.zero_width:
        return difference.point >= 0
    return difference.high >= 0
