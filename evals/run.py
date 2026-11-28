"""Command line of the harness.

    python -m evals.run run --split calibration --run-seed 101 --arm B --retries 2 \
        --cap 40000 --env stub --model stub --out artifacts/E0/example

``run`` selects the instances of one run, then plays its three sessions in three separate
OS processes, one after the other (PREREG-E0 section 2.4; CHARTER.md R20).
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from evals import artifacts, instances
from evals.agents import (
    BaselineAgent,
    Policy,
    TokenBudget,
    baseline_policy,
    oracle_policy,
    random_admissible_policy,
    run_episode,
)
from evals.model import Model, StubModel
from evals.perturbation import PerturbedEnvironment
from evals.stub_env import StubEnvironment
from evals.types import SESSIONS, Environment

ARMS = ("A", "B", "oracle", "random")
FREEZE_FILE = artifacts.REPO_ROOT / "prereg" / "E0-FREEZE.json"


class HeldOutGuardError(RuntimeError):
    """The held-out split was requested before the calibration freeze (R5)."""


def check_split_allowed(split: str) -> None:
    if split == "held-out" and not FREEZE_FILE.is_file():
        raise HeldOutGuardError(
            "the held-out split is run once, after the calibration freeze; "
            f"{FREEZE_FILE.name} does not exist"
        )


def env_factory(kind: str, games_dir: Path) -> instances.EnvFactory:
    if kind == "stub":
        return lambda family, seed: StubEnvironment(seed)

    from evals.textworld_env import TextWorldEnvironment, generate_game

    def textworld_factory(family: instances.Family, seed: int) -> Environment | None:
        game_file = games_dir / f"{family.id}-{seed}.z8"
        if not game_file.exists() and not generate_game(
            family.generator_args, seed, game_file, instances.GENERATION_TIMEOUT_S
        ):
            return None
        return TextWorldEnvironment(game_file)

    return textworld_factory


def make_model(kind: str) -> Model:
    if kind == "stub":
        return StubModel()
    raise NotImplementedError(f"model backend {kind!r} is not available in this version")


def build_manifest(args: argparse.Namespace) -> None:
    check_split_allowed(args.split)
    factory = env_factory(args.env, Path(args.games_dir))
    chosen, skips = instances.select_instances(args.split, args.run_seed, factory)
    payload = instances.manifest(args.split, args.run_seed, chosen, skips)
    payload["env"] = args.env
    artifacts.write_new(Path(args.out), payload)


def play_session(args: argparse.Namespace) -> None:
    manifest = artifacts.read(Path(args.manifest))
    check_split_allowed(manifest["split"])
    run_seed = int(manifest["run_seed"])
    factory = env_factory(manifest["env"], Path(args.games_dir))
    model = make_model(args.model) if args.arm in ("A", "B") else None
    tasks: list[dict[str, Any]] = []
    for entry in manifest["instances"]:
        if entry["session"] != args.session:
            continue
        family = instances.family_by_id(entry["family_id"])
        inner = factory(family, int(entry["game_seed"]))
        if inner is None:
            raise RuntimeError(f"game of a selected instance cannot be generated: {entry}")
        env = PerturbedEnvironment(inner, args.session, run_seed)
        budget = TokenBudget(cap=args.cap)
        agent: BaselineAgent | None = None
        policy: Policy
        if model is not None:
            agent = BaselineAgent(model, budget, args.retries if args.arm == "B" else 0)
            policy = baseline_policy(agent)
        elif args.arm == "oracle":
            policy = oracle_policy
        else:
            policy = random_admissible_policy(run_seed)
        started = time.perf_counter()
        try:
            episode = run_episode(env, policy)
            outcome, steps, invalid = episode.outcome, episode.steps, episode.invalid_commands
        except Exception as error:  # an engine failure is a result, not a crash (R7)
            outcome, steps, invalid = "engine_error", 0, 0
            entry = {**entry, "error": f"{type(error).__name__}: {error}"}
        finally:
            env.close()
        tasks.append(
            {
                **entry,
                "outcome": outcome,
                "solved": outcome == "won",
                "steps": steps,
                "tokens": budget.used,
                "invalid_commands": invalid,
                "verifier_rejections": agent.rejections if agent else 0,
                "wall_clock_s": round(time.perf_counter() - started, 3),
            }
        )
    payload = {
        "metadata": {
            **artifacts.run_metadata(),
            "experiment": "E0",
            "process_id": os.getpid(),
            "split": manifest["split"],
            "run_seed": run_seed,
            "session": args.session,
            "arm": args.arm,
            "env": manifest["env"],
            "model": model.identifier if model else "none",
            "retries": args.retries if args.arm == "B" else 0,
            "token_cap": args.cap,
            "tokens_total": sum(t["tokens"] for t in tasks),
            "wall_clock_s": round(sum(t["wall_clock_s"] for t in tasks), 3),
        },
        "tasks": tasks,
    }
    artifacts.write_new(Path(args.out), payload)


def run_all(args: argparse.Namespace) -> None:
    check_split_allowed(args.split)
    out = Path(args.out)
    manifest_file = out / f"manifest-{args.split}-{args.run_seed}.json"
    common = ["--games-dir", args.games_dir]
    if not manifest_file.exists():
        _spawn(
            ["manifest", "--split", args.split, "--run-seed", str(args.run_seed)]
            + ["--env", args.env, "--out", str(manifest_file)]
            + common
        )
    for session in SESSIONS:
        result = out / f"{args.split}-{args.run_seed}-{args.arm}-{args.label}-{session}.json"
        _spawn(
            ["session", "--manifest", str(manifest_file), "--session", session]
            + ["--arm", args.arm, "--model", args.model, "--retries", str(args.retries)]
            + ["--cap", str(args.cap), "--out", str(result)]
            + common
        )


def _spawn(arguments: list[str]) -> None:
    """Run one harness command in its own OS process."""
    subprocess.run(
        [sys.executable, "-m", "evals.run", *arguments], cwd=artifacts.REPO_ROOT, check=True
    )


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="python -m evals.run", description=__doc__)
    commands = root.add_subparsers(dest="command", required=True)

    def shared(sub: argparse.ArgumentParser) -> None:
        sub.add_argument("--games-dir", default=str(artifacts.REPO_ROOT / "games"))

    def arm_options(sub: argparse.ArgumentParser) -> None:
        sub.add_argument("--arm", choices=ARMS, required=True)
        sub.add_argument("--model", choices=("stub",), default="stub")
        sub.add_argument("--retries", type=int, default=0, help="k of baseline B")
        sub.add_argument("--cap", type=int, default=40000, help="token cap per task")

    def split_options(sub: argparse.ArgumentParser) -> None:
        sub.add_argument("--split", choices=("calibration", "held-out"), required=True)
        sub.add_argument("--run-seed", type=int, required=True)
        sub.add_argument("--env", choices=("stub", "textworld"), required=True)

    manifest = commands.add_parser("manifest", help="select the instances of one run")
    split_options(manifest)
    manifest.add_argument("--out", required=True)
    shared(manifest)
    manifest.set_defaults(handler=build_manifest)

    session = commands.add_parser("session", help="play one session of one arm")
    session.add_argument("--manifest", required=True)
    session.add_argument("--session", choices=SESSIONS, required=True)
    arm_options(session)
    session.add_argument("--out", required=True)
    shared(session)
    session.set_defaults(handler=play_session)

    run = commands.add_parser("run", help="manifest, then S1, S2, S3 in separate processes")
    split_options(run)
    arm_options(run)
    run.add_argument("--label", default="run1", help="distinguishes repeated runs")
    run.add_argument("--out", required=True, help="output directory")
    shared(run)
    run.set_defaults(handler=run_all)
    return root


def main(argv: list[str] | None = None) -> None:
    args = parser().parse_args(argv)
    if args.command != "session" and args.split in instances.RUN_SEEDS:
        allowed = instances.RUN_SEEDS[args.split]
        if args.run_seed not in allowed:
            raise SystemExit(f"run seed {args.run_seed} is not a {args.split} seed {allowed}")
    args.handler(args)


if __name__ == "__main__":
    main()
