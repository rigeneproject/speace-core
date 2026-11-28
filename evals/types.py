"""Data types shared by the harness: sessions, game description, environment state."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol

Session = Literal["S1", "S2", "S3"]
SESSIONS: tuple[Session, ...] = ("S1", "S2", "S3")


@dataclass(frozen=True)
class GameInfo:
    """Static description of one game. ``oracle_commands`` is never shown to an arm."""

    objective: str
    command_templates: tuple[str, ...]
    verbs: tuple[str, ...]
    entities: tuple[str, ...]
    oracle_commands: tuple[str, ...]


@dataclass(frozen=True)
class EnvState:
    """State after a reset or a step.

    ``carried`` holds the names of the entities the player carries. ``picked_up`` holds the
    entities the last command made the player take from the world, however the command was
    worded; an entity obtained in another way (for example one the game creates) is carried
    but not picked up.
    """

    observation: str
    admissible_commands: tuple[str, ...]
    won: bool = False
    lost: bool = False
    carried: frozenset[str] = frozenset()
    picked_up: frozenset[str] = frozenset()


class Environment(Protocol):
    """A deterministic text game. ``reset`` restarts the same game from its initial state."""

    def reset(self) -> tuple[GameInfo, EnvState]: ...

    def step(self, command: str) -> EnvState: ...

    def close(self) -> None: ...
