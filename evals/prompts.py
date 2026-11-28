"""Prompt text and output schema shared by baselines A and B (PREREG-E0 section 4.1).

This file is frozen at the calibration freeze; its SHA-256 goes into the ledger (section 5.4).
"""

from __future__ import annotations

from evals.model import Message

HISTORY_TURNS = 10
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


def user_message(objective: str, history: tuple[tuple[str, str], ...], observation: str) -> Message:
    """Objective, the last ``HISTORY_TURNS`` (command, result) pairs, current observation.

    The result of the most recent command is the current observation, so it is printed once,
    under its own heading.
    """
    lines = [f"Objective: {objective}", ""]
    recent = history[-HISTORY_TURNS:]
    if recent:
        lines.append("Recent turns:")
        for command, result in recent[:-1]:
            lines += [f"> {command}", result]
        lines += [f"> {recent[-1][0]}", ""]
    lines += ["Current observation:", observation]
    return Message("user", "\n".join(lines))


def assistant_reply(command: str) -> Message:
    """The assistant turn as it would read after a completed generation."""
    return Message("assistant", f'{PREFILL}{command}"}}')


def parse_command(generated: str) -> str:
    """Command from the text generated after the prefill: up to the first stop string."""
    end = min((i for i in (generated.find(s) for s in STOP) if i >= 0), default=len(generated))
    return " ".join(generated[:end].lower().split())
