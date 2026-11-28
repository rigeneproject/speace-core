"""Statistics and decision rules of PREREG-E0 sections 5.4, 7 and 8."""

from __future__ import annotations

import pytest

from evals import stats
from evals.stats import Interval


def test_bootstrap_is_deterministic_and_centred_on_the_difference() -> None:
    control = [i % 2 == 0 for i in range(200)]
    treatment = [solved or i % 5 == 0 for i, solved in enumerate(control)]
    first = stats.paired_bootstrap(treatment, control)
    assert first == stats.paired_bootstrap(treatment, control)
    assert first.point == pytest.approx(0.10)
    assert 0 < first.low < first.point < first.high


def test_identical_arms_give_a_zero_width_interval() -> None:
    arm = [True, False] * 50
    interval = stats.paired_bootstrap(arm, arm)
    assert interval == Interval(0.0, 0.0, 0.0) and interval.zero_width


def test_bootstrap_needs_the_same_tasks_in_both_arms() -> None:
    with pytest.raises(ValueError):
        stats.paired_bootstrap([True], [True, False])
    with pytest.raises(ValueError):
        stats.paired_bootstrap([], [])


def test_token_cap_rule() -> None:
    tokens = [1000 * i for i in range(1, 11)]
    assert stats.percentile_nearest_rank(tokens, 0.90) == 9000
    assert stats.token_cap(tokens, provisional_cap=40_000) == 12_000  # 1.25 x 9,000 -> 11,250
    assert stats.token_cap(tokens, provisional_cap=10_000) == 10_000
    assert stats.token_cap([8000], provisional_cap=40_000) == 10_000


def test_retries_tie_goes_to_the_smaller_k() -> None:
    assert stats.select_retries({1: 0.40, 2: 0.45, 3: 0.45}) == 2
    assert stats.select_retries({1: 0.40, 2: 0.40, 3: 0.40}) == 1


def test_floor_and_ceiling_boundaries() -> None:
    assert stats.informative(24 / 480) and not stats.informative(23 / 480)
    assert stats.informative(456 / 480) and not stats.informative(457 / 480)
    assert stats.at_floor(0.049) and not stats.at_floor(0.05)


def test_reproducibility_thresholds() -> None:
    first = [True] * 50 + [False] * 50
    assert stats.reproducible(first, [True] * 52 + [False] * 48)  # gap of exactly 2 points
    assert not stats.reproducible(first, [True] * 53 + [False] * 47)
    shuffled = [False] * 3 + [True] * 47 + [True] * 3 + [False] * 47
    assert stats.solved_rate(shuffled) == stats.solved_rate(first)
    assert not stats.reproducible(first, shuffled)  # same rate, 94 % agreement


def test_b_not_worse_than_a() -> None:
    assert stats.not_worse(Interval(-0.01, -0.04, 0.02))
    assert not stats.not_worse(Interval(-0.03, -0.06, -0.01))
    assert stats.not_worse(Interval(0.0, 0.0, 0.0))
    assert not stats.not_worse(Interval(-0.02, -0.02, -0.02))
