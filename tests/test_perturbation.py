"""Session perturbations of PREREG-E0 section 3."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import replace

import pytest

from evals.instances import oracle_wins
from evals.perturbation import (
    REFUSAL,
    UNKNOWN_VERB,
    PerturbedEnvironment,
    ReplayDivergedError,
    Vocabulary,
    with_examine_before_take,
)
from evals.stub_env import StubEnvironment
from evals.types import SESSIONS, EnvState, GameInfo

PSEUDO_WORD = re.compile(r"[bcdfghjklmnpqrstvwxyz][aeiou][bcdfghjklmnpqrstvwxyz][aeiou][^aeiou]")
RUN_SEED = 101


def find_seed(wanted: Callable[[GameInfo], bool]) -> int:
    return next(seed for seed in range(500) if wanted(StubEnvironment(seed).reset()[0]))


def floor_game() -> int:
    """A game with at least three commands whose target lies on the floor."""
    return find_seed(
        lambda i: len(i.oracle_commands) >= 3 and " from " not in i.oracle_commands[-1]
    )


def walk_to_target(env: PerturbedEnvironment, moves: tuple[str, ...]) -> EnvState:
    state = EnvState("", ())
    for command in moves:
        state = env.step(command)
    return state


def test_s1_changes_nothing() -> None:
    plain, wrapped = StubEnvironment(5), PerturbedEnvironment(StubEnvironment(5), "S1", RUN_SEED)
    assert plain.reset() == wrapped.reset()
    for command in ("look", "go east", "take nothing"):
        assert plain.step(command) == wrapped.step(command)


def test_oracle_wins_in_every_session() -> None:
    for session in SESSIONS:
        for seed in range(150):
            env = PerturbedEnvironment(StubEnvironment(seed), session, RUN_SEED)
            assert oracle_wins(env), (session, seed)


def test_s2_take_is_refused_until_the_object_was_examined() -> None:
    seed = floor_game()
    canonical = StubEnvironment(seed).reset()[0]
    target = canonical.entities[0]
    env = PerturbedEnvironment(StubEnvironment(seed), "S2", RUN_SEED)
    env.reset()
    before = walk_to_target(env, canonical.oracle_commands[:-1])

    refused = env.step(f"take {target}")
    assert refused.observation == REFUSAL.format(name=target)
    assert not refused.won and refused.carried == before.carried
    assert refused.admissible_commands == before.admissible_commands

    env.step(f"examine {target}")
    assert env.step(f"take {target}").won


def test_s2_rule_covers_synonyms_of_take() -> None:
    seed = floor_game()
    canonical = StubEnvironment(seed).reset()[0]
    target = canonical.entities[0]
    env = PerturbedEnvironment(StubEnvironment(seed), "S2", RUN_SEED)
    env.reset()
    walk_to_target(env, canonical.oracle_commands[:-1])
    assert env.step(f"get {target}").observation == REFUSAL.format(name=target)


def test_s2_refusal_keeps_earlier_progress() -> None:
    seed = floor_game()
    canonical = StubEnvironment(seed).reset()[0]
    target, decoy = canonical.entities[0], canonical.entities[1]
    env = PerturbedEnvironment(StubEnvironment(seed), "S2", RUN_SEED)
    env.reset()
    env.step(f"examine {decoy}")
    env.step(f"take {decoy}")
    walk_to_target(env, canonical.oracle_commands[:-1])
    refused = env.step(f"take {target}")
    assert refused.carried == frozenset({decoy})
    assert f"take {target}" in refused.admissible_commands


def test_s1_has_no_examine_rule() -> None:
    seed = floor_game()
    canonical = StubEnvironment(seed).reset()[0]
    env = PerturbedEnvironment(StubEnvironment(seed), "S1", RUN_SEED)
    env.reset()
    walk_to_target(env, canonical.oracle_commands[:-1])
    assert env.step(canonical.oracle_commands[-1]).won


def test_examine_is_inserted_once_before_the_first_take_of_each_object() -> None:
    commands = ("go east", "take key from desk", "take coin", "take key")
    assert with_examine_before_take(commands) == (
        "go east",
        "examine key",
        "take key from desk",
        "examine coin",
        "take coin",
        "take key",
    )


def test_s3_vocabulary_is_a_bijection_of_pseudo_words() -> None:
    info = StubEnvironment(6).reset()[0]
    vocabulary = Vocabulary.build(info, RUN_SEED)
    words = list(vocabulary.entity_to_pseudo.values()) + list(vocabulary.verb_to_pseudo.values())
    assert len(set(words)) == len(words)
    assert all(PSEUDO_WORD.fullmatch(word) for word in words)
    assert set(vocabulary.entity_to_pseudo) == set(info.entities) - {"east", "west"}
    assert set(vocabulary.verb_to_pseudo) == set(info.verbs)
    game_words = set(info.verbs) | {w for e in info.entities for w in e.split()}
    assert not game_words & set(words)


def test_s3_vocabulary_is_fixed_per_run_and_differs_between_runs() -> None:
    first = StubEnvironment(0).reset()[0]
    others = (StubEnvironment(seed).reset()[0] for seed in range(1, 100))
    second = next(o for o in others if set(o.entities) & set(first.entities) - {"east", "west"})
    shared = (set(first.entities) & set(second.entities)) - {"east", "west"}
    one, two = Vocabulary.build(first, RUN_SEED), Vocabulary.build(second, RUN_SEED)
    assert all(one.entity_to_pseudo[n] == two.entity_to_pseudo[n] for n in shared)
    assert one.verb_to_pseudo == two.verb_to_pseudo
    assert Vocabulary.build(first, RUN_SEED + 1).verb_to_pseudo != one.verb_to_pseudo


def test_s3_text_shows_pseudo_words_and_keeps_directions() -> None:
    seed = floor_game()
    canonical = StubEnvironment(seed).reset()[0]
    vocabulary = Vocabulary.build(canonical, RUN_SEED)
    env = PerturbedEnvironment(StubEnvironment(seed), "S3", RUN_SEED)
    info, state = env.reset()
    go = vocabulary.verb_to_pseudo["go"]
    assert f"{go} east" in info.command_templates and f"{go} east" in state.admissible_commands
    shown = " ".join((info.objective, state.observation, *state.admissible_commands))
    for name in vocabulary.entity_to_pseudo:
        assert name not in shown
    assert vocabulary.entity_to_pseudo[canonical.entities[0]] in info.objective


def test_s3_rejects_the_original_vocabulary() -> None:
    seed = floor_game()
    canonical = StubEnvironment(seed).reset()[0]
    target = canonical.entities[0]
    vocabulary = Vocabulary.build(canonical, RUN_SEED)
    env = PerturbedEnvironment(StubEnvironment(seed), "S3", RUN_SEED)
    info, _ = env.reset()
    before = walk_to_target(env, info.oracle_commands[:-2])  # all but examine and take

    original_verb = env.step(f"examine {vocabulary.entity_to_pseudo[target]}")
    assert original_verb.observation == UNKNOWN_VERB
    assert original_verb.admissible_commands == before.admissible_commands

    env.step(f"{vocabulary.verb_to_pseudo['examine']} {target}")  # the original name is retired
    refused = env.step(f"{vocabulary.verb_to_pseudo['take']} {vocabulary.entity_to_pseudo[target]}")
    assert refused.observation == REFUSAL.format(name=vocabulary.entity_to_pseudo[target])


class CapitalisedEnvironment(StubEnvironment):
    """A game whose names are capitalised, as some TextWorld names are."""

    def _capitalise(self, text: str) -> str:
        for name in (self._target, self._decoy, self._container):
            text = text.replace(name, name.title())
        return text

    def reset(self) -> tuple[GameInfo, EnvState]:
        info, state = super().reset()
        info = replace(
            info,
            entities=tuple(self._capitalise(e) for e in info.entities),
            oracle_commands=tuple(self._capitalise(c) for c in info.oracle_commands),
        )
        return info, self._capitalised(state)

    def step(self, command: str) -> EnvState:
        return self._capitalised(super().step(command.lower()))

    def _capitalised(self, state: EnvState) -> EnvState:
        return replace(
            state,
            observation=self._capitalise(state.observation),
            admissible_commands=tuple(self._capitalise(c) for c in state.admissible_commands),
            carried=frozenset(self._capitalise(n) for n in state.carried),
            picked_up=frozenset(self._capitalise(n) for n in state.picked_up),
        )


def test_capitalised_names_work_through_a_lower_case_interface() -> None:
    for session in SESSIONS:
        for seed in range(40):
            env = PerturbedEnvironment(CapitalisedEnvironment(seed), session, RUN_SEED)
            info, state = env.reset()
            assert all(c == c.lower() for c in (*state.admissible_commands, *info.oracle_commands))
            assert oracle_wins(env), (session, seed)
    seed = floor_game()
    target = StubEnvironment(seed).reset()[0].entities[0]
    env = PerturbedEnvironment(CapitalisedEnvironment(seed), "S2", RUN_SEED)
    env.reset()
    walk_to_target(env, StubEnvironment(seed).reset()[0].oracle_commands[:-1])
    assert env.step(f"take {target}").observation == REFUSAL.format(name=target)
    env.step(f"examine {target}")
    assert env.step(f"take {target}").won


class GrantingEnvironment(StubEnvironment):
    """A game that hands the player an object without a take, as a crafting action does."""

    def step(self, command: str) -> EnvState:
        if command == "inventory":
            self._carried.add("gift")
        return super().step(command)


def test_s2_rule_applies_to_picking_up_only() -> None:
    env = PerturbedEnvironment(GrantingEnvironment(0), "S2", RUN_SEED)
    env.reset()
    state = env.step("inventory")
    assert "gift" in state.carried and "gift" in state.observation


class DriftingEnvironment(StubEnvironment):
    """A game that does not restart from the same state: the decoy vanishes on reset."""

    def __init__(self, seed: int) -> None:
        super().__init__(seed)
        self._resets = 0

    def reset(self) -> tuple[GameInfo, EnvState]:
        info, state = super().reset()
        self._resets += 1
        if self._resets > 1:
            self._carried.add(self._decoy)
            state = self._state(state.observation)
        return info, state


def test_undo_detects_an_engine_that_does_not_replay() -> None:
    seed = floor_game()
    canonical = StubEnvironment(seed).reset()[0]
    env = PerturbedEnvironment(DriftingEnvironment(seed), "S2", RUN_SEED)
    env.reset()
    walk_to_target(env, canonical.oracle_commands[:-1])
    with pytest.raises(ReplayDivergedError):
        env.step(canonical.oracle_commands[-1])
