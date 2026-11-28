"""Families, seeds and instance selection of PREREG-E0 sections 2.2, 2.4 and 2.5."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Any, Literal

from evals.perturbation import PerturbedEnvironment
from evals.types import SESSIONS, Environment, Session

Split = Literal["calibration", "held-out"]

TASKS_PER_SESSION = 8
MAX_CANDIDATES = 200
MIN_ORACLE_COMMANDS = 3
DESIGN_SEEDS = range(900000, 901000)
GENERATION_TIMEOUT_S = 60.0

RUN_SEEDS: dict[Split, tuple[int, ...]] = {
    "calibration": (101, 102, 103, 104, 105),
    "held-out": (201, 202, 203, 204, 205),
}


@dataclass(frozen=True)
class Family:
    id: str
    split: Split
    generator_args: tuple[str, ...]


FAMILIES: tuple[Family, ...] = (
    Family(
        "CAL-1",
        "calibration",
        ("custom", "--world-size", "5", "--nb-objects", "10", "--quest-length", "6"),
    ),
    Family("CAL-2", "calibration", ("tw-coin_collector", "--level", "210")),
    Family("HO-1", "held-out", ("tw-treasure_hunter", "--level", "20")),
    Family("HO-2", "held-out", ("tw-treasure_hunter", "--level", "25")),
    Family(
        "HO-3", "held-out", ("tw-cooking", "--recipe", "1", "--take", "1", "--go", "6", "--open")
    ),
    Family(
        "HO-4",
        "held-out",
        ("tw-cooking", "--recipe", "2", "--take", "2", "--go", "1", "--open", "--cook", "--cut"),
    ),
)

# Returns ``None`` when the game cannot be generated within the time limit.
EnvFactory = Callable[[Family, int], Environment | None]


class InsufficientInstancesError(RuntimeError):
    """A family could not supply its instances within the candidate limit (gate G1)."""


@dataclass(frozen=True)
class Instance:
    family_id: str
    session: Session
    index: int
    candidate: int
    game_seed: int


@dataclass(frozen=True)
class Skip:
    family_id: str
    session: Session
    candidate: int
    game_seed: int
    reason: str


def families_of(split: Split) -> tuple[Family, ...]:
    return tuple(f for f in FAMILIES if f.split == split)


def family_by_id(family_id: str) -> Family:
    return next(f for f in FAMILIES if f.id == family_id)


def game_seed(split: Split, run_seed: int, family_id: str, session: Session, candidate: int) -> int:
    """First 31 bits of the SHA-256 of the instance path (PREREG-E0 section 2.4)."""
    text = f"speace-core/E0/{split}/{run_seed}/{family_id}/{session}/{candidate}"
    return int.from_bytes(hashlib.sha256(text.encode("utf-8")).digest()[:4], "big") >> 1


def oracle_wins(env: Environment) -> bool:
    """Play the oracle sequence of ``env`` and report whether the game is won."""
    info, state = env.reset()
    for command in info.oracle_commands:
        state = env.step(command)
    return state.won


def _invalid_reason(
    env: Environment | None, session: Session, run_seed: int, seen: set[tuple[str, tuple[str, ...]]]
) -> str | None:
    """Rules 1-4 of PREREG-E0 section 2.5, in order. Registers the game when it is valid."""
    if env is None:
        return "generation_failed"
    try:
        info, _ = env.reset()
        if len(info.oracle_commands) < MIN_ORACLE_COMMANDS:
            return "oracle_too_short"
        if not oracle_wins(PerturbedEnvironment(env, session, run_seed)):
            return "oracle_failed"
        key = (info.objective, info.oracle_commands)
        if key in seen:
            return "duplicate"
        seen.add(key)
        return None
    finally:
        env.close()


def select_instances(
    split: Split, run_seed: int, factory: EnvFactory, tasks_per_session: int = TASKS_PER_SESSION
) -> tuple[list[Instance], list[Skip]]:
    """Valid instances of one run, in a fixed order, and every skipped candidate."""
    instances: list[Instance] = []
    skips: list[Skip] = []
    seen: set[tuple[str, tuple[str, ...]]] = set()
    for session in SESSIONS:
        for family in families_of(split):
            chosen = 0
            for candidate in range(MAX_CANDIDATES):
                if chosen == tasks_per_session:
                    break
                seed = game_seed(split, run_seed, family.id, session, candidate)
                if seed in DESIGN_SEEDS:
                    reason: str | None = "design_seed"
                else:
                    reason = _invalid_reason(factory(family, seed), session, run_seed, seen)
                if reason is None:
                    instances.append(Instance(family.id, session, chosen, candidate, seed))
                    chosen += 1
                else:
                    skips.append(Skip(family.id, session, candidate, seed, reason))
            if chosen < tasks_per_session:
                raise InsufficientInstancesError(
                    f"{family.id} {session}: {chosen} valid in {MAX_CANDIDATES} candidates"
                )
    return instances, skips


def manifest(split: Split, run_seed: int, instances: list[Instance], skips: list[Skip]) -> Any:
    return {
        "split": split,
        "run_seed": run_seed,
        "instances": [asdict(i) for i in instances],
        "skips": [asdict(s) for s in skips],
    }
