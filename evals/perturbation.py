"""Session perturbations of PREREG-E0 section 3, applied between the engine and every arm.

S1: none. S2: an object can be picked up only after it was examined in the same episode.
S3: the S2 rule, plus a per-run bijection from entity names and verbs to pseudo-words.

An object counts as examined when the arm sent ``examine <name>`` while that command was
admissible. Taking is judged on what the engine did, not on how the command was worded:
parsers accept synonyms and partial names (``get key``, ``carry key``, ``take passkey``), so
a check on the word ``take`` could be bypassed. A command that picks up an unexamined object
is undone by replaying the episode, which leaves the engine exactly as if the command had
not been forwarded. Objects the game hands to the player without a take are not affected.

In every session the command interface is lower case: parsers ignore case, arms send
lower-case commands, and some games use capitalised names, so admissible commands, names and
oracle commands are lower-cased here. Narrative text keeps its case.
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass, replace

from evals.types import Environment, EnvState, GameInfo, Session

REFUSAL = "You can't pick that up yet: you haven't looked at the {name} closely."
UNKNOWN_VERB = "That's not a verb I recognise."
DIRECTIONS = frozenset({"north", "south", "east", "west"})
UNKNOWN_NAME = "unknownthing"
CONSONANTS = "bcdfghjklmnpqrstvwxyz"
VOWELS = "aeiou"


class ReplayDivergedError(RuntimeError):
    """The engine did not return to the same state when the episode was replayed."""


def pseudo_word(run_seed: int, kind: str, name: str, unavailable: set[str]) -> str:
    """Consonant-vowel-consonant-vowel-consonant word for ``name``, fixed by the run seed.

    The generator is seeded by the run seed and the name, so a name maps to the same word in
    every game of a run. A draw that is unavailable is redrawn from the same generator.
    """
    rng = random.Random(f"speace-core/E0/vocabulary/{run_seed}/{kind}/{name}")
    while True:
        word = "".join(rng.choice(CONSONANTS if i % 2 == 0 else VOWELS) for i in range(5))
        if word not in unavailable:
            return word


@dataclass(frozen=True)
class Vocabulary:
    """Bijection between the names of a game and the pseudo-words of a session."""

    entity_to_pseudo: dict[str, str]
    verb_to_pseudo: dict[str, str]

    @classmethod
    def build(cls, info: GameInfo, run_seed: int) -> Vocabulary:
        entities = sorted(e.lower() for e in info.entities if e and e.lower() not in DIRECTIONS)
        verbs = sorted(v.lower() for v in info.verbs)
        unavailable = {word for name in entities for word in name.split()}
        unavailable |= set(verbs) | DIRECTIONS
        for template in info.command_templates:
            unavailable |= set(template.lower().split())
        entity_map: dict[str, str] = {}
        verb_map: dict[str, str] = {}
        for kind, names, mapping in (("entity", entities, entity_map), ("verb", verbs, verb_map)):
            for name in names:
                mapping[name] = pseudo_word(run_seed, kind, name, unavailable)
                unavailable.add(mapping[name])
        return cls(entity_map, verb_map)

    def _entity_pattern(self) -> re.Pattern[str]:
        names = sorted(self.entity_to_pseudo, key=len, reverse=True)
        body = "|".join(re.escape(name) for name in names)
        return re.compile(rf"(?<![A-Za-z0-9-])(?:{body})(?![A-Za-z0-9-])", re.IGNORECASE)

    def encode_text(self, text: str) -> str:
        """Replace entity names in narrative text. Verbs in narrative are left unchanged."""
        if not self.entity_to_pseudo:
            return text
        return self._entity_pattern().sub(lambda m: self.entity_to_pseudo[m.group().lower()], text)

    def encode_name(self, name: str) -> str:
        return self.entity_to_pseudo.get(name.lower(), name)

    def encode_command(self, command: str) -> str:
        """Replace the verb (first token) and the entity names of a canonical command."""
        verb, _, rest = command.partition(" ")
        encoded = self.verb_to_pseudo.get(verb.lower(), verb)
        return f"{encoded} {self.encode_text(rest)}" if rest else encoded

    def decode_command(self, command: str) -> str | None:
        """Translate a session command to the engine's names; ``None`` if the verb is unknown.

        Names of the original vocabulary no longer denote anything, so they are replaced by a
        word the engine does not know.
        """
        tokens = command.lower().split()
        pseudo_to_verb = {pseudo: verb for verb, pseudo in self.verb_to_pseudo.items()}
        if not tokens or tokens[0] not in pseudo_to_verb:
            return None
        pseudo_to_entity = {pseudo: name for name, pseudo in self.entity_to_pseudo.items()}
        retired = {word for name in self.entity_to_pseudo for word in name.split()}
        decoded = [pseudo_to_verb[tokens[0]]]
        for token in tokens[1:]:
            if token in pseudo_to_entity:
                decoded.append(pseudo_to_entity[token])
            else:
                decoded.append(UNKNOWN_NAME if token in retired else token)
        return " ".join(decoded)


def lower_info(info: GameInfo) -> GameInfo:
    return GameInfo(
        objective=info.objective,
        command_templates=tuple(t.lower() for t in info.command_templates),
        verbs=tuple(v.lower() for v in info.verbs),
        entities=tuple(e.lower() for e in info.entities),
        oracle_commands=tuple(c.lower() for c in info.oracle_commands),
    )


def lower_state(state: EnvState) -> EnvState:
    return replace(
        state,
        admissible_commands=tuple(c.lower() for c in state.admissible_commands),
        carried=frozenset(n.lower() for n in state.carried),
        picked_up=frozenset(n.lower() for n in state.picked_up),
    )


def taken_object(command: str) -> str | None:
    """Object of a canonical ``take X`` or ``take X from Y`` command, else ``None``."""
    verb, _, rest = command.partition(" ")
    if verb != "take" or not rest:
        return None
    return rest.partition(" from ")[0]


def with_examine_before_take(commands: tuple[str, ...]) -> tuple[str, ...]:
    """Oracle sequence under the S2 rule: examine each object before it is first taken."""
    examined: set[str] = set()
    result: list[str] = []
    for command in commands:
        target = taken_object(command)
        if target is not None and target not in examined:
            examined.add(target)
            result.append(f"examine {target}")
        result.append(command)
    return tuple(result)


class PerturbedEnvironment:
    """Wraps an environment and exposes it under the rules and vocabulary of one session."""

    def __init__(self, inner: Environment, session: Session, run_seed: int) -> None:
        self._inner = inner
        self._session = session
        self._run_seed = run_seed
        self._vocabulary: Vocabulary | None = None
        self._state = EnvState(observation="", admissible_commands=())
        self._forwarded: list[str] = []
        self._examined: set[str] = set()

    def reset(self) -> tuple[GameInfo, EnvState]:
        info, state = self._inner.reset()
        info, state = lower_info(info), lower_state(state)
        self._state = state
        self._forwarded = []
        self._examined = set()
        self._vocabulary = Vocabulary.build(info, self._run_seed) if self._session == "S3" else None
        return self._present_info(info), self._present_state(state)

    def step(self, command: str) -> EnvState:
        canonical: str | None = command
        if self._vocabulary is not None:
            canonical = self._vocabulary.decode_command(command)
        if canonical is None:
            return self._present_state(replace(self._state, observation=UNKNOWN_VERB))
        canonical = " ".join(canonical.lower().split())
        if canonical.startswith("examine ") and canonical in self._state.admissible_commands:
            self._examined.add(canonical.removeprefix("examine "))
        after = lower_state(self._inner.step(canonical))
        if self._session != "S1":
            unexamined = sorted(after.picked_up - self._examined)
            if unexamined:
                self._undo()
                refusal = REFUSAL.format(name=unexamined[0])
                return self._present_state(replace(self._state, observation=refusal))
        self._forwarded.append(canonical)
        self._state = after
        return self._present_state(after)

    def close(self) -> None:
        self._inner.close()

    def _undo(self) -> None:
        """Bring the engine back to the state before the last command by replaying."""
        _, state = self._inner.reset()
        for command in self._forwarded:
            state = self._inner.step(command)
        state = lower_state(state)
        expected = self._state
        if (state.admissible_commands, state.carried) != (
            expected.admissible_commands,
            expected.carried,
        ):
            raise ReplayDivergedError("engine state differs after replay")

    def _present_info(self, info: GameInfo) -> GameInfo:
        oracle = info.oracle_commands
        if self._session != "S1":
            oracle = with_examine_before_take(oracle)
        vocabulary = self._vocabulary
        if vocabulary is None:
            return replace(info, oracle_commands=oracle)
        return GameInfo(
            objective=vocabulary.encode_text(info.objective),
            command_templates=tuple(vocabulary.encode_command(t) for t in info.command_templates),
            verbs=tuple(vocabulary.verb_to_pseudo.get(v.lower(), v) for v in info.verbs),
            entities=tuple(vocabulary.encode_name(e) for e in info.entities),
            oracle_commands=tuple(vocabulary.encode_command(c) for c in oracle),
        )

    def _present_state(self, state: EnvState) -> EnvState:
        vocabulary = self._vocabulary
        if vocabulary is None:
            return state
        return EnvState(
            observation=vocabulary.encode_text(state.observation),
            admissible_commands=tuple(
                vocabulary.encode_command(c) for c in state.admissible_commands
            ),
            won=state.won,
            lost=state.lost,
            carried=frozenset(vocabulary.encode_name(n) for n in state.carried),
            picked_up=frozenset(vocabulary.encode_name(n) for n in state.picked_up),
        )
