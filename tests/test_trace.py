"""The transcript tool prints the exchange and changes nothing in it."""

from __future__ import annotations

from collections.abc import Sequence

import pytest

from evals import run
from evals.agents import BaselineAgent, TokenBudget, baseline_policy, run_episode
from evals.model import Message, StubModel
from evals.stub_env import StubEnvironment
from evals.trace import trace_game


def scripted(outputs: Sequence[str]) -> StubModel:
    remaining = list(outputs)

    def responder(messages: Sequence[Message]) -> str:
        return remaining.pop(0) if len(remaining) > 1 else remaining[0]

    return StubModel(responder)


def test_transcript_shows_prompts_raw_completions_commands_and_observations() -> None:
    env = StubEnvironment(2)
    oracle = env.reset()[0].oracle_commands
    lines: list[str] = []
    episode = trace_game(
        env, scripted(["fly", *oracle]), 1, 10_000, max_steps=10, show_prompts=2, out=lines.append
    )
    text = "\n".join(lines)
    assert episode.outcome == "won"
    assert "===== prompt of model call 1 =====" in text and "prompt of model call 3" not in text
    assert "[system]" in text and "- take <name>" in text and '{"command": "' in text
    assert "model call 1: raw 'fly\"'" in text
    assert '"fly" is not a valid command here.' in text  # the retry prompt is model call 2
    assert f"step 1 > {oracle[0]!r} (admissible)" in text
    assert "admissible (" in text and "WON" in text
    assert "outcome: won in 2 steps" in text and "1 rejections" in text
    assert "model: 3 calls in" in text


def test_tracing_does_not_change_the_episode() -> None:
    outputs = ["fly", "look", "go east", "dance", "take nothing"]
    traced = trace_game(StubEnvironment(3), scripted(outputs), 1, 5_000, 8, 0, lambda line: None)
    agent = BaselineAgent(scripted(outputs), TokenBudget(5_000), retries=1)
    assert traced == run_episode(StubEnvironment(3), baseline_policy(agent), max_steps=8)


def test_trace_command_plays_the_listed_sessions(capsys: pytest.CaptureFixture[str]) -> None:
    arguments = ["trace", "--env", "stub", "--seed", "2", "--model", "stub", "--steps", "4"]
    run.main([*arguments, "--session", "S1", "S3"])
    printed = capsys.readouterr().out
    assert "model: stub" in printed and printed.count("objective: Find the") == 2
    assert "session S1, arm B" in printed and "session S3, arm B" in printed
    assert "session S2" not in printed and printed.count("outcome:") == 2


def test_pilot_prints_one_line_per_game_and_a_summary(capsys: pytest.CaptureFixture[str]) -> None:
    run.main(["pilot", "--env", "stub", "--seed", "0", "--games", "3", "--model", "stub"])
    printed = capsys.readouterr().out
    games = [line for line in printed.splitlines() if line.startswith("seed ") and " arm " in line]
    assert len(games) == 6 and all("(oracle " in line and "tokens" in line for line in games)
    assert "skipped" in printed  # stub seeds 2 and 3 have fewer than three oracle commands
    assert "stub S1 arm A: solved" in printed and "stub S1 arm B: solved" in printed


@pytest.mark.parametrize("command", ["trace", "pilot"])
def test_development_commands_refuse_held_out_families_and_run_seeds(command: str) -> None:
    with pytest.raises(SystemExit):  # held-out families are not even offered
        run.main([command, "--env", "textworld", "--family", "HO-1", "--seed", "900001"])
    with pytest.raises(SystemExit, match="design-time"):
        run.main([command, "--env", "textworld", "--family", "CAL-1", "--seed", "12345"])


def test_pilot_stays_inside_the_design_time_seeds() -> None:
    arguments = ["pilot", "--env", "textworld", "--family", "CAL-2", "--seed", "900990"]
    with pytest.raises(SystemExit, match="design-time"):
        run.main([*arguments, "--games", "10"])
