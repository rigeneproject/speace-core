"""TextWorld adapter. Linux and macOS only; ``textworld`` is imported when a game starts.

Games are generated with ``tw-make`` in a subprocess, so a generation that hangs can be
stopped at the time limit of PREREG-E0 section 2.5.

One step is one command: the parser would run ``take key. go west`` as two actions, so only
the first sentence of a command is sent to the engine.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from evals.types import EnvState, GameInfo

_STATUS_LINE = re.compile(r"\s*>?\s*-= [^\n]* =-\d+/\d+\s*$")
_BLANK_RUNS = re.compile(r"\n\s*\n+")
_SENTENCE_END = re.compile(r"\.|\bthen\b")


def first_sentence(command: str) -> str:
    """The part of a command the parser would run as its first action."""
    return _SENTENCE_END.split(command, maxsplit=1)[0].strip()


def clean_feedback(text: str, objective: str = "") -> str:
    """Drop the interpreter's prompt and status line, and the banner before the objective."""
    text = _STATUS_LINE.sub("", text)
    text = re.sub(r"\s*>\s*$", "", text)
    if objective and objective in text:
        text = text.split(objective, 1)[1]
    return _BLANK_RUNS.sub("\n\n", text).strip()


def generate_game(
    generator_args: Sequence[str], seed: int, game_file: Path, timeout_s: float
) -> bool:
    """Generate one game; ``False`` if generation fails or exceeds the time limit."""
    tw_make = Path(sys.executable).with_name("tw-make")
    command = [str(tw_make) if tw_make.exists() else (shutil.which("tw-make") or "tw-make")]
    command += [*generator_args, "--seed", str(seed), "--output", str(game_file), "--force"]
    game_file.parent.mkdir(parents=True, exist_ok=True)
    try:
        done = subprocess.run(command, capture_output=True, timeout=timeout_s, check=False)
    except subprocess.TimeoutExpired:
        return False
    return done.returncode == 0 and game_file.exists()


class TextWorldEnvironment:
    def __init__(self, game_file: Path) -> None:
        self._game_file = game_file
        self._env: Any = None
        self._objective = ""
        self._located: frozenset[str] = frozenset()
        self._carried: frozenset[str] = frozenset()

    def reset(self) -> tuple[GameInfo, EnvState]:
        import textworld

        if self._env is None:
            infos = textworld.EnvInfos(
                admissible_commands=True,
                command_templates=True,
                entities=True,
                facts=True,
                last_action=True,
                lost=True,
                objective=True,
                policy_commands=True,
                verbs=True,
                won=True,
            )
            self._env = textworld.start(str(self._game_file), request_infos=infos)
        state = self._env.reset()
        self._objective = str(state.objective or "").strip()
        self._located = self._carried = frozenset()
        info = GameInfo(
            objective=self._objective,
            command_templates=tuple(str(t) for t in state.command_templates),
            verbs=tuple(str(v) for v in state.verbs),
            entities=tuple(str(e) for e in state.entities),
            oracle_commands=tuple(str(c) for c in (state.policy_commands or ())),
        )
        return info, self._convert(state, initial=True)

    def step(self, command: str) -> EnvState:
        state, _, _ = self._env.step(first_sentence(command))
        return self._convert(state)

    def close(self) -> None:
        if self._env is not None:
            self._env.close()
            self._env = None

    def _convert(self, state: Any, initial: bool = False) -> EnvState:
        carried_now: set[str] = set()
        located_now: set[str] = set()
        for fact in state.facts or ():
            if fact.name in ("in", "on", "at") and len(fact.arguments) == 2:
                in_inventory = fact.name == "in" and fact.arguments[1].name == "I"
                (carried_now if in_inventory else located_now).add(str(fact.arguments[0].name))
        carried = frozenset(carried_now)
        # Picked up: carried now, and lying somewhere in the world before the command. An
        # object the game creates in the inventory (a prepared meal) had no location.
        picked_up = (carried - self._carried) & self._located
        self._carried, self._located = carried, frozenset(located_now)
        return EnvState(
            observation=clean_feedback(
                str(state.feedback or ""), self._objective if initial else ""
            ),
            admissible_commands=tuple(str(c) for c in (state.admissible_commands or ())),
            won=bool(state.won),
            lost=bool(state.lost),
            carried=carried,
            picked_up=picked_up,
        )
