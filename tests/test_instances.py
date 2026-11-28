"""Families, seeds and instance selection of PREREG-E0 sections 2.2, 2.4 and 2.5."""

from __future__ import annotations

import hashlib
from collections import Counter

import pytest

from evals import instances
from evals.instances import Family, InsufficientInstancesError, game_seed, select_instances
from evals.stub_env import StubEnvironment
from evals.types import SESSIONS, Environment


def stub_factory(family: Family, seed: int) -> Environment | None:
    return StubEnvironment(seed)


def test_game_seed_is_the_first_31_bits_of_the_sha256() -> None:
    assert game_seed("calibration", 101, "CAL-1", "S1", 0) == 1186947079
    assert game_seed("held-out", 205, "HO-4", "S3", 199) == 1150068981
    digest = hashlib.sha256(b"speace-core/E0/held-out/201/HO-1/S2/3").hexdigest()
    assert game_seed("held-out", 201, "HO-1", "S2", 3) == int(digest[:8], 16) >> 1


def test_families_match_the_preregistration() -> None:
    by_split = Counter(f.split for f in instances.FAMILIES)
    assert by_split == {"calibration": 2, "held-out": 4}
    generators = {
        split: {f.generator_args[0] for f in instances.families_of(split)} for split in by_split
    }
    assert generators["calibration"] == {"custom", "tw-coin_collector"}
    assert generators["held-out"] == {"tw-treasure_hunter", "tw-cooking"}
    assert not generators["calibration"] & generators["held-out"]


def test_run_seeds_are_disjoint_and_outside_the_design_range() -> None:
    calibration, held_out = instances.RUN_SEEDS["calibration"], instances.RUN_SEEDS["held-out"]
    assert calibration == (101, 102, 103, 104, 105) and held_out == (201, 202, 203, 204, 205)
    assert not set(calibration) & set(held_out)
    assert range(900000, 901000) == instances.DESIGN_SEEDS


def test_selection_supplies_eight_valid_instances_per_family_and_session() -> None:
    chosen, skips = select_instances("calibration", 101, stub_factory)
    assert len(chosen) == 2 * 3 * 8
    for session in SESSIONS:
        for family in instances.families_of("calibration"):
            indexes = [i.index for i in chosen if (i.family_id, i.session) == (family.id, session)]
            assert indexes == list(range(8))
    assert {s.reason for s in skips} <= {"oracle_too_short", "duplicate"}
    assert (chosen, skips) == select_instances("calibration", 101, stub_factory)


def test_selected_instances_are_distinct_and_long_enough() -> None:
    chosen, _ = select_instances("calibration", 102, stub_factory)
    games = [StubEnvironment(i.game_seed).reset()[0] for i in chosen]
    assert len({(g.objective, g.oracle_commands) for g in games}) == len(chosen)
    assert all(len(g.oracle_commands) >= 3 for g in games)


def test_failed_generation_is_skipped_with_its_reason() -> None:
    def flaky(family: Family, seed: int) -> Environment | None:
        return None if seed % 2 else StubEnvironment(seed)

    chosen, skips = select_instances("calibration", 101, flaky)
    assert len(chosen) == 48 and all(i.game_seed % 2 == 0 for i in chosen)
    assert any(s.reason == "generation_failed" for s in skips)


def test_design_seeds_are_never_used(monkeypatch: pytest.MonkeyPatch) -> None:
    first = game_seed("calibration", 101, "CAL-1", "S1", 0)
    monkeypatch.setattr(instances, "DESIGN_SEEDS", range(first, first + 1))
    chosen, skips = select_instances("calibration", 101, stub_factory)
    assert first not in {i.game_seed for i in chosen}
    assert skips[0].reason == "design_seed" and skips[0].game_seed == first


def test_a_family_without_enough_instances_fails_the_selection() -> None:
    with pytest.raises(InsufficientInstancesError):
        select_instances("calibration", 101, lambda family, seed: None)
