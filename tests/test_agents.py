"""Baselines A and B, token accounting and the episode loop (PREREG-E0 sections 4 and 5.3)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import fields

from evals import prompts
from evals.agents import (
    AgentView,
    BaselineAgent,
    TokenBudget,
    baseline_policy,
    oracle_policy,
    random_admissible_policy,
    run_episode,
)
from evals.model import Completion, Message, StubModel
from evals.stub_env import StubEnvironment

VIEW = AgentView("Find the coin.", ("take {o}", "look"), (), "You are in the hall.")


class ScriptedModel(StubModel):
    """Returns the given outputs in order and records every call."""

    def __init__(self, outputs: Sequence[str]) -> None:
        super().__init__()
        self._outputs = list(outputs)
        self.calls: list[tuple[list[Message], str, int, tuple[str, ...]]] = []

    def complete(
        self, messages: Sequence[Message], prefill: str, max_new_tokens: int, stop: tuple[str, ...]
    ) -> Completion:
        self.calls.append((list(messages), prefill, max_new_tokens, stop))
        text = self._outputs[min(len(self.calls), len(self._outputs)) - 1]
        return Completion(
            text + '"}', self.count_prompt_tokens(messages, prefill), len(text.split())
        )


def test_baseline_a_sends_the_command_as_generated() -> None:
    model = ScriptedModel(["fly away"])
    agent = BaselineAgent(model, TokenBudget(10_000), retries=0)
    assert agent.act(VIEW, lambda command: False) == "fly away"
    assert len(model.calls) == 1 and agent.rejections == 0
    assert agent.attempts == [("fly away",)]


def test_every_call_uses_the_output_schema_and_decoding_limits() -> None:
    model = ScriptedModel(["look"])
    BaselineAgent(model, TokenBudget(10_000), retries=0).act(VIEW, lambda command: True)
    messages, prefill, max_new_tokens, stop = model.calls[0]
    assert prefill == '{"command": "' and max_new_tokens == 24 and stop == ('"', "\n")
    assert [m.role for m in messages] == ["system", "user"]
    assert "- take <name>" in messages[0].content and "Find the coin." in messages[1].content


def test_baseline_b_retries_until_the_command_is_admissible() -> None:
    model = ScriptedModel(["fly", "jump", "look", "never reached"])
    agent = BaselineAgent(model, TokenBudget(10_000), retries=3)
    assert agent.act(VIEW, lambda command: command == "look") == "look"
    assert len(model.calls) == 3 and agent.rejections == 2
    assert agent.attempts == [("fly", "jump", "look")]
    second_call = model.calls[1][0]
    assert second_call[-2] == Message("assistant", '{"command": "fly"}')
    assert second_call[-1].content == (
        '"fly" is not a valid command here. Reply with a different command.'
    )


def test_baseline_b_sends_the_last_command_after_k_rejections() -> None:
    model = ScriptedModel(["one", "two", "three", "four"])
    agent = BaselineAgent(model, TokenBudget(10_000), retries=2)
    assert agent.act(VIEW, lambda command: False) == "three"
    assert len(model.calls) == 3 and agent.rejections == 2


def test_the_admissible_set_is_never_shown() -> None:
    assert {f.name for f in fields(AgentView)} == {
        "objective",
        "command_templates",
        "history",
        "observation",
    }
    model = ScriptedModel(["fly", "look"])
    agent = BaselineAgent(model, TokenBudget(10_000), retries=1)
    agent.act(VIEW, lambda command: command == "secret admissible command")
    assert all("secret" not in m.content for call in model.calls for m in call[0])


def test_retries_consume_tokens_and_not_steps() -> None:
    env = StubEnvironment(0)
    oracle = list(env.reset()[0].oracle_commands)
    outputs = [text for command in oracle for text in ("not a command", command)]
    model, budget = ScriptedModel(outputs), TokenBudget(100_000)
    episode = run_episode(env, baseline_policy(BaselineAgent(model, budget, retries=1)))
    assert episode.outcome == "won" and episode.steps == len(oracle)
    assert len(model.calls) == 2 * len(oracle) and episode.invalid_commands == 0
    expected = sum(
        model.count_prompt_tokens(m, p) + len(text.split())
        for (m, p, _, _), text in zip(model.calls, outputs, strict=True)
    )
    assert budget.used == expected


def test_a_call_that_would_exceed_the_cap_is_not_made() -> None:
    model = ScriptedModel(["look"])
    one_call = model.count_prompt_tokens(
        [prompts.system_message(StubEnvironment(0).reset()[0].command_templates)], ""
    )
    budget = TokenBudget(cap=4 * one_call)
    agent = BaselineAgent(model, budget, retries=0)
    episode = run_episode(StubEnvironment(0), baseline_policy(agent))
    assert episode.outcome == "token_cap" and 0 < episode.steps < 100
    assert budget.used <= budget.cap


def test_episode_ends_at_the_step_limit() -> None:
    model = ScriptedModel(["look"])
    agent = BaselineAgent(model, TokenBudget(10**9), retries=0)
    episode = run_episode(StubEnvironment(0), baseline_policy(agent), max_steps=7)
    assert (episode.outcome, episode.steps) == ("step_limit", 7)


def test_invalid_commands_are_counted() -> None:
    model = ScriptedModel(["fly", "look", "dance"])
    agent = BaselineAgent(model, TokenBudget(10**9), retries=0)
    episode = run_episode(StubEnvironment(0), baseline_policy(agent), max_steps=3)
    assert episode.invalid_commands == 2
    assert episode.commands == ("fly", "look", "dance")
    assert agent.attempts == [("fly",), ("look",), ("dance",)]


def test_diagnostics_need_no_model() -> None:
    assert run_episode(StubEnvironment(0), oracle_policy).outcome == "won"
    first = run_episode(StubEnvironment(0), random_admissible_policy(5))
    assert first == run_episode(StubEnvironment(0), random_admissible_policy(5))
    assert first.invalid_commands == 0


def test_templates_show_every_slot_as_a_name_and_are_not_repeated() -> None:
    game = (
        "close {c}",
        "close {d}",
        "go east",
        "take {o}",
        "take {o} from {c}",
        "take {o} from {s}",
    )
    assert prompts.render_templates(game) == (
        "close <name>",
        "go east",
        "take <name>",
        "take <name> from <name>",
    )
    system = prompts.system_message(game).content
    assert "{c}" not in system and system.count("- close <name>") == 1
    assert '{"command": "..."}' in system


def test_the_rules_name_no_verb_of_the_games() -> None:
    """In session S3 the verbs are pseudo-words, so the fixed text must not use them."""
    verbs = "chop close cook cut dice drink drop eat examine go insert inventory lock look"
    verbs += " open prepare put slice take unlock carry get grab hold pick"
    fixed_text = (prompts.SYSTEM_RULES + prompts.SYSTEM_FORMAT + prompts.RETRY_TEMPLATE).lower()
    words = set(fixed_text.replace(".", " ").replace(",", " ").replace(":", " ").split())
    assert not words & set(verbs.split())


def test_parse_command_stops_at_the_first_quote_or_newline() -> None:
    assert prompts.parse_command('Take  the COIN"} and more') == "take the coin"
    assert prompts.parse_command("go east\nignored") == "go east"
    assert prompts.parse_command("look") == "look"


def test_user_message_shows_the_last_ten_turns_and_the_observation_once() -> None:
    start: prompts.Turn = (None, "opening scene")
    history = (start, *((f"command {i}", f"result {i}") for i in range(14)))
    text = prompts.user_message("Goal.", history, "result 13").content
    assert "> command 3" not in text and "> command 4" in text and "> command 13" in text
    assert text.count("result 13") == 1 and text.endswith("Current observation:\nresult 13")
    assert "opening scene" not in text  # older than the last ten turns
    for at_start in ((), (start,)):
        opening = prompts.user_message("Goal.", at_start, "opening scene").content
        assert "Recent turns" not in opening and opening.count("opening scene") == 1


def test_the_initial_observation_stays_in_the_prompt_after_the_first_command() -> None:
    model = ScriptedModel(["take unicorn", "look"])
    agent = BaselineAgent(model, TokenBudget(10**9), retries=0)
    env = StubEnvironment(0)
    opening = env.reset()[1].observation
    run_episode(env, baseline_policy(agent), max_steps=2)
    second_prompt = model.calls[1][0][-1].content
    assert second_prompt.count(opening) == 1
    assert second_prompt.index("(start of the game)") < second_prompt.index("> take unicorn")
    assert second_prompt.endswith("Current observation:\nYou can't see any such thing.")
