"""Transcript of one game, for debugging prompts and the harness.

It prints what the model was shown, what it generated and what the game answered. It writes
no artifact and is never part of an experiment.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence

from evals.agents import BaselineAgent, Episode, TokenBudget, baseline_policy, run_episode
from evals.model import Completion, Message, Model
from evals.types import Environment, EnvState, GameInfo

Printer = Callable[[str], None]


class TracingModel:
    """Forwards every call to a model and prints the raw text it generated."""

    def __init__(self, inner: Model, show_prompts: int, out: Printer) -> None:
        self._inner = inner
        self._show_prompts = show_prompts
        self._out = out
        self._calls = 0
        self.seconds = 0.0

    @property
    def calls(self) -> int:
        return self._calls

    @property
    def identifier(self) -> str:
        return self._inner.identifier

    def seed(self, seed: int) -> None:
        self._inner.seed(seed)

    def count_prompt_tokens(self, messages: Sequence[Message], prefill: str) -> int:
        return self._inner.count_prompt_tokens(messages, prefill)

    def complete(
        self, messages: Sequence[Message], prefill: str, max_new_tokens: int, stop: tuple[str, ...]
    ) -> Completion:
        self._calls += 1
        if self._calls <= self._show_prompts:
            self._out(f"===== prompt of model call {self._calls} =====")
            for message in messages:
                self._out(f"[{message.role}]\n{message.content}")
            self._out(f"[assistant, prefilled]\n{prefill}\n=====")
        started = time.perf_counter()
        completion = self._inner.complete(messages, prefill, max_new_tokens, stop)
        self.seconds += time.perf_counter() - started
        self._out(
            f"  model call {self._calls}: raw {completion.text!r}"
            f" ({completion.prompt_tokens} prompt tokens, {completion.completion_tokens} generated)"
        )
        return completion


class TracingEnvironment:
    """Forwards every command to an environment and prints the exchange."""

    def __init__(self, inner: Environment, out: Printer) -> None:
        self._inner = inner
        self._out = out
        self._steps = 0
        self._admissible: frozenset[str] = frozenset()

    def reset(self) -> tuple[GameInfo, EnvState]:
        info, state = self._inner.reset()
        self._steps = 0
        self._out(f"objective: {info.objective}")
        self._show(state)
        return info, state

    def step(self, command: str) -> EnvState:
        self._steps += 1
        valid = "admissible" if command in self._admissible else "NOT admissible"
        self._out(f"step {self._steps} > {command!r} ({valid})")
        state = self._inner.step(command)
        self._show(state)
        return state

    def close(self) -> None:
        self._inner.close()

    def _show(self, state: EnvState) -> None:
        self._admissible = frozenset(state.admissible_commands)
        self._out("  observation: " + state.observation.replace("\n", "\n    "))
        flags = " WON" * state.won + " LOST" * state.lost
        listed = "; ".join(state.admissible_commands)
        self._out(f"  admissible ({len(state.admissible_commands)}): {listed}{flags}")


def trace_game(
    env: Environment,
    model: Model,
    retries: int,
    cap: int,
    max_steps: int,
    show_prompts: int,
    out: Printer = print,
) -> Episode:
    """Play one game with a baseline (``retries=0`` is A) and print the transcript."""
    budget = TokenBudget(cap)
    traced = TracingModel(model, show_prompts, out)
    agent = BaselineAgent(traced, budget, retries)
    episode = run_episode(TracingEnvironment(env, out), baseline_policy(agent), max_steps)
    out(
        f"outcome: {episode.outcome} in {episode.steps} steps, {budget.used} tokens,"
        f" {episode.invalid_commands} invalid commands sent, {agent.rejections} rejections"
    )
    per_call = traced.seconds / max(traced.calls, 1)
    out(f"model: {traced.calls} calls in {traced.seconds:.1f} s ({per_call:.2f} s per call)")
    return episode
