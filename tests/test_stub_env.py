"""The stub environment behaves like a deterministic text game."""

from __future__ import annotations

from evals.stub_env import NOT_HERE, UNKNOWN_VERB, StubEnvironment


def test_oracle_wins_every_game() -> None:
    for seed in range(200):
        env = StubEnvironment(seed)
        info, state = env.reset()
        for command in info.oracle_commands:
            assert command in state.admissible_commands, (seed, command)
            state = env.step(command)
        assert state.won, seed


def test_same_seed_gives_the_same_game_and_reset_restarts_it() -> None:
    first, second = StubEnvironment(7), StubEnvironment(7)
    assert first.reset() == second.reset()
    first.step("go east")
    assert first.reset() == second.reset()


def test_rejections_change_nothing() -> None:
    env = StubEnvironment(3)
    _, initial = env.reset()
    assert env.step("frobnicate lamp").observation == UNKNOWN_VERB
    assert env.step("take unicorn").observation == NOT_HERE
    assert env.step("look").admissible_commands == initial.admissible_commands


def test_get_is_a_synonym_of_take() -> None:
    env = StubEnvironment(0)
    info, state = env.reset()
    decoy = info.entities[1]
    assert f"take {decoy}" in state.admissible_commands
    assert decoy in env.step(f"get {decoy}").carried
