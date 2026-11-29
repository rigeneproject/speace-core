"""Baselines A and B, the two model-free diagnostics, and the episode loop (PREREG-E0 section 4)."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from evals import prompts
from evals.model import Message, Model
from evals.types import Environment, EnvState, GameInfo

MAX_STEPS = 100
Outcome = Literal["won", "lost", "step_limit", "token_cap", "engine_error"]


class TokenCapExhaustedError(Exception):
    """The next model call would exceed the per-task token cap (R9)."""


@dataclass
class TokenBudget:
    cap: int
    used: int = 0


@dataclass(frozen=True)
class AgentView:
    """Everything an arm may read. It holds neither the oracle nor the admissible commands."""

    objective: str
    command_templates: tuple[str, ...]
    history: tuple[prompts.Turn, ...]
    observation: str


@dataclass(frozen=True)
class StepContext:
    step: int
    view: AgentView
    info: GameInfo
    state: EnvState


Policy = Callable[[StepContext], str]


class BaselineAgent:
    """Baseline A (``retries=0``) and baseline B (``retries=k``).

    The only difference: B checks the command against the admissible set and, when it is not
    in the set, asks the model again, up to ``retries`` times per step. The set is never shown.
    """

    def __init__(self, model: Model, budget: TokenBudget, retries: int) -> None:
        self._model = model
        self._budget = budget
        self._retries = retries
        self.rejections = 0
        # One entry per step: every command generated at that step. The last one was sent,
        # unless the token cap ended the task before that step was complete.
        self.attempts: list[tuple[str, ...]] = []

    def act(self, view: AgentView, is_admissible: Callable[[str], bool]) -> str:
        messages = [
            prompts.system_message(view.command_templates),
            prompts.user_message(view.objective, view.history, view.observation),
        ]
        generated = [self._generate(messages)]
        self.attempts.append(tuple(generated))
        for _ in range(self._retries):
            if is_admissible(generated[-1]):
                break
            self.rejections += 1
            messages.append(prompts.assistant_reply(generated[-1]))
            retry = prompts.RETRY_TEMPLATE.format(command=generated[-1])
            messages.append(Message("user", retry))
            generated.append(self._generate(messages))
            self.attempts[-1] = tuple(generated)
        return generated[-1]

    def _generate(self, messages: list[Message]) -> str:
        """One model call. It is not made if its worst case would exceed the cap."""
        upper_bound = self._model.count_prompt_tokens(messages, prompts.PREFILL)
        upper_bound += prompts.MAX_NEW_TOKENS
        if self._budget.used + upper_bound > self._budget.cap:
            raise TokenCapExhaustedError
        completion = self._model.complete(
            messages, prompts.PREFILL, prompts.MAX_NEW_TOKENS, prompts.STOP
        )
        self._budget.used += completion.prompt_tokens + completion.completion_tokens
        return prompts.parse_command(completion.text)


def baseline_policy(agent: BaselineAgent) -> Policy:
    def policy(context: StepContext) -> str:
        admissible = frozenset(context.state.admissible_commands)
        return agent.act(context.view, lambda command: command in admissible)

    return policy


def oracle_policy(context: StepContext) -> str:
    commands = context.info.oracle_commands
    return commands[context.step] if context.step < len(commands) else "look"


def random_admissible_policy(seed: int) -> Policy:
    rng = random.Random(seed)

    def policy(context: StepContext) -> str:
        return rng.choice(sorted(context.state.admissible_commands) or ["look"])

    return policy


@dataclass(frozen=True)
class Episode:
    outcome: Outcome
    steps: int
    invalid_commands: int
    commands: tuple[str, ...] = ()


def run_episode(env: Environment, policy: Policy, max_steps: int = MAX_STEPS) -> Episode:
    """Play one game. Only ``won`` counts as solved."""
    info, state = env.reset()
    history: list[prompts.Turn] = [(None, state.observation)]
    invalid = 0

    def ended(outcome: Outcome) -> Episode:
        commands = tuple(command for command, _ in history if command is not None)
        return Episode(outcome, len(commands), invalid, commands)

    for step in range(max_steps):
        view = AgentView(info.objective, info.command_templates, tuple(history), state.observation)
        try:
            command = policy(StepContext(step, view, info, state))
        except TokenCapExhaustedError:
            return ended("token_cap")
        invalid += command not in state.admissible_commands
        state = env.step(command)
        history.append((command, state.observation))
        if state.won:
            return ended("won")
        if state.lost:
            return ended("lost")
    return ended("step_limit")
