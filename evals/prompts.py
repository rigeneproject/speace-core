"""Prompt text and output schema shared by baselines A and B (PREREG-E0 section 4.1).

This file is frozen at the calibration freeze; its SHA-256 goes into the ledger (section 5.4).
"""

from __future__ import annotations

from evals.model import Message

HISTORY_TURNS = 10
GAME_START = "(start of the game)"

# A past turn: the command sent and what the game answered. The first turn of every episode
# has no command: it is the start of the game, answered by the initial observation.
Turn = tuple[str | None, str]
MAX_NEW_TOKENS = 24
PREFILL = '{"command": "'
STOP = ('"', "\n")

SYSTEM_TEMPLATE = """You are playing a text adventure game. Your goal is stated in the objective.
At each turn you read the latest observation and reply with exactly one game command.
A command follows one of the templates below. A word in braces stands for the name of
something in the game; replace it with a name you have read in the observations.

Command templates:
{templates}"""

RETRY_TEMPLATE = '"{command}" is not a valid command here. Reply with a different command.'


def system_message(command_templates: tuple[str, ...]) -> Message:
    listed = "\n".join(f"- {template}" for template in command_templates)
    return Message("system", SYSTEM_TEMPLATE.format(templates=listed))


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
