"""Prompt text and output schema shared by baselines A and B (PREREG-E0 section 4.1).

This file is frozen at the calibration freeze; its SHA-256 goes into the ledger (section 5.4).
"""

from __future__ import annotations

import re

from evals.model import Message

HISTORY_TURNS = 10
GAME_START = "(start of the game)"

# A past turn: the command sent and what the game answered. The first turn of every episode
# has no command: it is the start of the game, answered by the initial observation.
Turn = tuple[str | None, str]
MAX_NEW_TOKENS = 24
PREFILL = '{"command": "'
STOP = ('"', "\n")

SLOT = "<name>"
_GAME_SLOT = re.compile(r"\{[^}]*\}")

# The rules name no game verb: in session S3 the verbs of the game are pseudo-words.
SYSTEM_RULES = """You are playing a text adventure game by sending one command per turn.

Each message gives you the objective, your recent turns and the current observation. In the
recent turns, a line that starts with ">" is a command you sent; the lines after it are the
answer of the game.

Rules:
1. The objective often lists several steps. Do them in the order given, one command per
   turn. Read your recent turns to see which steps are already done, then send the command
   for the next step.
2. You can only act on things that are in the place where you are now, or that you have
   with you.
3. When the answer of the game shows that a command did not work, do not send that command
   again: send a different one.

A command must follow one of the templates below. Replace each <name> with the name of a
thing, written as it appears in the observations.
"""

SYSTEM_FORMAT = """
Your reply is a JSON object with exactly one key: {"command": "..."}. Write the whole
command in that one string, the first word together with the names. Add no other key."""

RETRY_TEMPLATE = '"{command}" is not a valid command here. Reply with a different command.'


def render_templates(command_templates: tuple[str, ...]) -> tuple[str, ...]:
    """Templates of the game with every typed slot shown as ``<name>``, without repeats.

    The game writes slots as type letters in braces (``take {o} from {c}``); a small model
    copies the letter into its command. Templates that differ only in the type become one.
    """
    rendered = (_GAME_SLOT.sub(SLOT, template) for template in command_templates)
    return tuple(dict.fromkeys(rendered))


def system_message(command_templates: tuple[str, ...]) -> Message:
    listed = "\n".join(f"- {template}" for template in render_templates(command_templates))
    return Message("system", f"{SYSTEM_RULES}{listed}\n{SYSTEM_FORMAT}")


def user_message(objective: str, history: tuple[Turn, ...], observation: str) -> Message:
    """Objective, the last ``HISTORY_TURNS`` (command, result) pairs, current observation.

    The result of the most recent turn is the current observation, so it is printed once,
    under its own heading. The start of the game counts as a turn: without it the initial
    observation, which describes where the player is, would be lost after the first command.
    """
    lines = [f"Objective: {objective}", ""]
    recent = history[-HISTORY_TURNS:]
    if recent and (len(recent) > 1 or recent[-1][0] is not None):
        lines.append("Recent turns:")
        for index, (command, result) in enumerate(recent):
            lines.append(GAME_START if command is None else f"> {command}")
            if index < len(recent) - 1:
                lines.append(result)
        lines.append("")
    lines += ["Current observation:", observation]
    return Message("user", "\n".join(lines))


def assistant_reply(command: str) -> Message:
    """The assistant turn as it would read after a completed generation."""
    return Message("assistant", f'{PREFILL}{command}"}}')


def parse_command(generated: str) -> str:
    """Command from the text generated after the prefill: up to the first stop string."""
    end = min((i for i in (generated.find(s) for s in STOP) if i >= 0), default=len(generated))
    return " ".join(generated[:end].lower().split())
