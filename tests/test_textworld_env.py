"""TextWorld adapter. Tests of the real engine run on Linux and macOS only.

They use design-time seeds (900000-900999) and a calibration family, never the seeds of the
calibration or held-out runs.
"""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

import pytest

from evals.instances import family_by_id, oracle_wins
from evals.perturbation import REFUSAL, PerturbedEnvironment, taken_object
from evals.textworld_env import (
    TextWorldEnvironment,
    clean_feedback,
    first_sentence,
    generate_game,
)
from evals.types import SESSIONS

HAS_TEXTWORLD = importlib.util.find_spec("textworld") is not None
REQUIRED = os.environ.get("SPEACE_REQUIRE_TEXTWORLD") == "1"

needs_textworld = pytest.mark.skipif(
    sys.platform == "win32" or (not HAS_TEXTWORLD and not REQUIRED),
    reason="TextWorld does not support Windows, or is not installed (extra 'textworld')",
)
pytestmark = pytest.mark.textworld


def test_clean_feedback_drops_prompt_status_line_and_banner() -> None:
    raw = (
        "BANNER\n\nFind the coin.\n\n-= Hall =-\nYou are in a hall.\n\n\n\n>          -= Hall =-0/1"
    )
    assert clean_feedback(raw, "Find the coin.") == "-= Hall =-\nYou are in a hall."
    assert clean_feedback("You take the coin.\n\n\n> -= Hall =-1/1") == "You take the coin."
    assert clean_feedback("Are you sure you want to quit? -= Hall =-0/5") == (
        "Are you sure you want to quit?"
    )


def test_only_the_first_sentence_of_a_command_is_sent() -> None:
    assert first_sentence("take key. go west") == "take key"
    assert first_sentence("take key then go west") == "take key"
    assert first_sentence("take the lathe from the desk") == "take the lathe from the desk"
    assert first_sentence("look.") == "look"


@pytest.fixture(scope="module")
def game_with_a_take(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A CAL-1 game, from a design-time seed, whose oracle takes an object."""
    if REQUIRED:
        assert HAS_TEXTWORLD, "SPEACE_REQUIRE_TEXTWORLD=1 but textworld is not installed"
    directory = tmp_path_factory.mktemp("games")
    for seed in range(900001, 900021):
        game_file = directory / f"CAL-1-{seed}.z8"
        if not generate_game(family_by_id("CAL-1").generator_args, seed, game_file, 60.0):
            continue
        env = TextWorldEnvironment(game_file)
        oracle = env.reset()[0].oracle_commands
        env.close()
        if len(oracle) >= 3 and any(taken_object(c) for c in oracle):
            return game_file
    raise AssertionError("no design-time seed produced a suitable game")


@needs_textworld
def test_oracle_wins_real_games_in_every_session(game_with_a_take: Path) -> None:
    for session in SESSIONS:
        env = PerturbedEnvironment(TextWorldEnvironment(game_with_a_take), session, 101)
        try:
            assert oracle_wins(env), session
        finally:
            env.close()


@needs_textworld
def test_s2_rule_holds_for_synonyms_and_partial_names(game_with_a_take: Path) -> None:
    env = PerturbedEnvironment(TextWorldEnvironment(game_with_a_take), "S2", 101)
    try:
        info, state = env.reset()
        commands = list(info.oracle_commands)
        take_at = next(i for i, c in enumerate(commands) if taken_object(c))
        target = taken_object(commands[take_at])
        assert target is not None and commands[take_at - 1] == f"examine {target}"
        for command in commands[: take_at - 1]:
            state = env.step(command)
        source = commands[take_at].partition(" from ")[2]
        suffix = f" from {source}" if source else ""
        for attempt in (f"take {target}", f"get {target}", f"take {target.split()[-1]}"):
            refused = env.step(attempt + suffix)
            assert refused.observation == REFUSAL.format(name=target), attempt
            assert refused.carried == state.carried
            assert refused.admissible_commands == state.admissible_commands
        for command in commands[take_at - 1 :]:
            state = env.step(command)
        assert state.won
    finally:
        env.close()


@needs_textworld
def test_objects_created_by_the_game_do_not_trigger_the_s2_rule(tmp_path: Path) -> None:
    """Cooking games create a meal in the inventory; that is not a take.

    A held-out family is used with a design-time seed and no model: only the oracle plays.
    """
    game_file = tmp_path / "HO-4-900001.z8"
    assert generate_game(family_by_id("HO-4").generator_args, 900001, game_file, 60.0)
    for session in SESSIONS:
        env = PerturbedEnvironment(TextWorldEnvironment(game_file), session, 101)
        try:
            assert oracle_wins(env), session
        finally:
            env.close()


@needs_textworld
def test_a_chained_command_cannot_bypass_the_s2_rule(game_with_a_take: Path) -> None:
    env = PerturbedEnvironment(TextWorldEnvironment(game_with_a_take), "S2", 101)
    try:
        info, state = env.reset()
        commands = list(info.oracle_commands)
        take_at = next(i for i, c in enumerate(commands) if taken_object(c))
        for command in commands[: take_at - 1]:
            state = env.step(command)
        target = taken_object(commands[take_at])
        assert target is not None
        refused = env.step(f"{commands[take_at]}. look")
        assert refused.observation == REFUSAL.format(name=target)
        assert refused.carried == state.carried
    finally:
        env.close()


@needs_textworld
def test_generation_over_the_time_limit_is_reported(tmp_path: Path) -> None:
    arguments = family_by_id("CAL-1").generator_args
    assert not generate_game(arguments, 900001, tmp_path / "late.z8", timeout_s=0.01)
