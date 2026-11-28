"""Stub environment: a small deterministic text game in pure Python.

It implements the same interface as the TextWorld adapter, so the whole harness can be
tested on every platform (CHARTER.md section 7.2). It is an in-house task: it is used for
tests and debugging, never as evidence (R11).

A game is a row of rooms. The target object lies in the last room, on the floor or inside a
closed container. A decoy object lies in the first room. The player wins by carrying the
target. ``get`` is accepted as a synonym of ``take``, as real parsers do.
"""

from __future__ import annotations

import random

from evals.types import EnvState, GameInfo

ROOMS = ("hall", "cellar", "study", "attic")
OBJECTS = ("lamp", "coin", "map", "rope", "flute", "badge", "prism", "ledger")
CONTAINERS = ("chest", "crate", "locker", "cabinet")

UNKNOWN_VERB = "That's not a verb I recognise."
NOT_HERE = "You can't see any such thing."
NO_EXIT = "You can't go that way."
VERBS = ("examine", "go", "inventory", "look", "open", "take")
TEMPLATES = (
    "examine {c}",
    "examine {o}",
    "go east",
    "go west",
    "inventory",
    "look",
    "open {c}",
    "take {o}",
    "take {o} from {c}",
)


class StubEnvironment:
    def __init__(self, seed: int) -> None:
        rng = random.Random(seed)
        self._room_count = rng.randint(2, len(ROOMS))
        self._target, self._decoy = rng.sample(OBJECTS, 2)
        self._container = rng.choice(CONTAINERS)
        self._target_in_container = rng.random() < 0.5
        self._position = 0
        self._container_open = False
        self._carried: set[str] = set()

    # -- Environment protocol ---------------------------------------------------------

    def reset(self) -> tuple[GameInfo, EnvState]:
        self._position = 0
        self._container_open = False
        self._carried = set()
        return self._info(), self._state(self._describe())

    def step(self, command: str) -> EnvState:
        words = command.split()
        verb = "take" if words[:1] == ["get"] else (words[0] if words else "")
        rest = " ".join(words[1:])
        if verb == "look" and not rest:
            return self._state(self._describe())
        if verb == "inventory" and not rest:
            carried = ", ".join(sorted(self._carried)) or "nothing"
            return self._state(f"You are carrying: {carried}.")
        if verb == "go":
            return self._go(rest)
        if verb == "open":
            return self._open(rest)
        if verb == "examine":
            return self._examine(rest)
        if verb == "take":
            return self._take(rest)
        return self._state(UNKNOWN_VERB)

    def close(self) -> None:
        return None

    # -- game logic -------------------------------------------------------------------

    @property
    def _last_room(self) -> int:
        return self._room_count - 1

    def _container_here(self) -> bool:
        return self._position == self._last_room

    def _floor_objects(self) -> list[str]:
        here = []
        if self._position == 0 and self._decoy not in self._carried:
            here.append(self._decoy)
        if (
            self._position == self._last_room
            and not self._target_in_container
            and self._target not in self._carried
        ):
            here.append(self._target)
        return here

    def _target_visible_in_container(self) -> bool:
        return (
            self._container_here()
            and self._target_in_container
            and self._container_open
            and self._target not in self._carried
        )

    def _go(self, direction: str) -> EnvState:
        delta = {"east": 1, "west": -1}.get(direction)
        if delta is None or not 0 <= self._position + delta <= self._last_room:
            return self._state(NO_EXIT)
        self._position += delta
        return self._state(self._describe())

    def _open(self, name: str) -> EnvState:
        if name != self._container or not self._container_here():
            return self._state(NOT_HERE)
        if self._container_open:
            return self._state(f"The {name} is already open.")
        self._container_open = True
        inside = f" It contains a {self._target}." if self._target_visible_in_container() else ""
        return self._state(f"You open the {name}.{inside}")

    def _examine(self, name: str) -> EnvState:
        visible = set(self._floor_objects()) | self._carried
        if self._container_here():
            visible.add(self._container)
        if self._target_visible_in_container():
            visible.add(self._target)
        if name not in visible:
            return self._state(NOT_HERE)
        return self._state(f"The {name} looks ordinary.")

    def _take(self, rest: str) -> EnvState:
        name, _, source = rest.partition(" from ")
        if source:
            takeable = source == self._container and self._target_visible_in_container()
            takeable = takeable and name == self._target
        else:
            takeable = name in self._floor_objects()
        if not takeable:
            return self._state(NOT_HERE)
        self._carried.add(name)
        return self._state(f"You pick up the {name}.", picked_up=name)

    # -- presentation -----------------------------------------------------------------

    def _describe(self) -> str:
        room = ROOMS[self._position]
        lines = [f"-= {room.title()} =-", f"You are in the {room}."]
        for name in self._floor_objects():
            lines.append(f"There is a {name} on the floor.")
        if self._container_here():
            status = "an open" if self._container_open else "a closed"
            lines.append(f"You see {status} {self._container}.")
            if self._target_visible_in_container():
                lines.append(f"The {self._container} contains a {self._target}.")
        exits = ["east"] if self._position < self._last_room else []
        exits += ["west"] if self._position > 0 else []
        lines.append("Exits: " + ", ".join(exits) + ".")
        return "\n".join(lines)

    def _admissible(self) -> tuple[str, ...]:
        commands = ["inventory", "look"]
        if self._position < self._last_room:
            commands.append("go east")
        if self._position > 0:
            commands.append("go west")
        for name in self._floor_objects():
            commands += [f"examine {name}", f"take {name}"]
        commands += [f"examine {name}" for name in self._carried]
        if self._container_here():
            commands.append(f"examine {self._container}")
            if not self._container_open:
                commands.append(f"open {self._container}")
        if self._target_visible_in_container():
            commands += [
                f"examine {self._target}",
                f"take {self._target} from {self._container}",
            ]
        return tuple(sorted(commands))

    def _state(self, observation: str, picked_up: str | None = None) -> EnvState:
        return EnvState(
            observation=observation,
            admissible_commands=self._admissible(),
            won=self._target in self._carried,
            carried=frozenset(self._carried),
            picked_up=frozenset() if picked_up is None else frozenset({picked_up}),
        )

    def _info(self) -> GameInfo:
        oracle = ["go east"] * self._last_room
        if self._target_in_container:
            oracle += [f"open {self._container}", f"take {self._target} from {self._container}"]
        else:
            oracle.append(f"take {self._target}")
        return GameInfo(
            objective=f"Find the {self._target} and pick it up.",
            command_templates=TEMPLATES,
            verbs=VERBS,
            entities=(self._target, self._decoy, self._container, "east", "west"),
            oracle_commands=tuple(oracle),
        )
