"""Command line of the harness.

    python -m evals.run run --split calibration --run-seed 101 --arm B --retries 2 \
        --cap 40000 --env stub --model stub --out artifacts/E0/example

``run`` selects the instances of one run, then plays its three sessions in three separate
OS processes, one after the other (PREREG-E0 section 2.4; CHARTER.md R20).
"""

from __future__ import annotations

import argparse
import os
import random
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
from evals.hf_model import MODEL_NAME, TransformersModel, package_versions
from evals.model import Model, StubModel
from evals.perturbation import PerturbedEnvironment
from evals.stub_env import StubEnvironment
from evals.trace import trace_game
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


def make_model(args: argparse.Namespace) -> Model:
    if args.model == "stub":
        return StubModel()
    return TransformersModel.load(args.model_name, args.model_revision)


def model_packages(kind: str) -> dict[str, str]:
    return {} if kind == "stub" else package_versions()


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
    model = make_model(args) if args.arm in ("A", "B") else None
    random.seed(run_seed)
    if model is not None:
        model.seed(run_seed)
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
        commands: tuple[str, ...] = ()
        try:
            episode = run_episode(env, policy)
            outcome, steps, invalid = episode.outcome, episode.steps, episode.invalid_commands
            commands = episode.commands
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
                "commands": list(commands),
                "attempts": [list(step) for step in agent.attempts] if agent else [],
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
            "packages": model_packages(args.model) if model else {},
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
            + ["--cap", str(args.cap), "--out", str(result), "--model-name", args.model_name]
            + (["--model-revision", args.model_revision] if args.model_revision else [])
            + common
        )


def check_model(args: argparse.Namespace) -> None:
    """Load the model and play three stub games, to verify an installation.

    Prints the raw text of one completion, token counts and speed. It writes no artifact and
    uses only the stub environment, so it is not part of any experiment.
    """
    from evals import prompts

    started = time.perf_counter()
    model = make_model(args)
    model.seed(0)
    print(f"model: {model.identifier}")
    print(f"packages: {model_packages(args.model)}")
    print(f"load time: {time.perf_counter() - started:.1f} s")

    info, state = StubEnvironment(1).reset()
    messages = [
        prompts.system_message(info.command_templates),
        prompts.user_message(info.objective, (), state.observation),
    ]
    completion = model.complete(messages, prompts.PREFILL, prompts.MAX_NEW_TOKENS, prompts.STOP)
    print(f"raw completion: {completion.text!r}")
    print(f"parsed command: {prompts.parse_command(completion.text)!r}")
    print(f"prompt tokens: {completion.prompt_tokens}, generated: {completion.completion_tokens}")
    if completion.completion_tokens >= prompts.MAX_NEW_TOKENS:
        print("WARNING: generation did not stop at a stop string")

    tokens, calls_started = 0, time.perf_counter()
    for seed in (1, 2, 3):
        budget = TokenBudget(cap=args.cap)
        agent = BaselineAgent(model, budget, retries=1)
        env = PerturbedEnvironment(StubEnvironment(seed), "S1", 0)
        episode = run_episode(env, baseline_policy(agent), max_steps=15)
        tokens += budget.used
        print(
            f"stub game {seed}: {episode.outcome} in {episode.steps} steps, {budget.used} tokens,"
            f" {episode.invalid_commands} invalid, {agent.rejections} rejected"
        )
    elapsed = time.perf_counter() - calls_started
    print(f"three games: {elapsed:.1f} s, {tokens / max(elapsed, 1e-9):.0f} tokens/s")
    if args.model != "stub":
        import torch

        print(f"peak GPU memory: {torch.cuda.max_memory_allocated() / 2**20:.0f} MiB")


def _spawn(arguments: list[str]) -> None:
    """Run one harness command in its own OS process."""
    subprocess.run(
        [sys.executable, "-m", "evals.run", *arguments], cwd=artifacts.REPO_ROOT, check=True
    )


def trace(args: argparse.Namespace) -> None:
    """Print the transcript of one game. No artifact; never on held-out games.

    With the real engine only calibration families and design-time seeds are accepted, so a
    transcript can never show an instance of a calibration or held-out run.
    """
    family = design_games_only(args, args.seed)
    factory = env_factory(args.env, Path(args.games_dir))
    started = time.perf_counter()
    model = make_model(args)
    model.seed(args.run_seed)
    print(f"model: {model.identifier} (loaded in {time.perf_counter() - started:.1f} s)")
    retries = args.retries if args.arm == "B" else 0
    for session in args.session:
        inner = factory(family, args.seed)
        if inner is None:
            raise SystemExit("the game could not be generated; try another seed")
        game = "stub" if args.env == "stub" else family.id
        print(f"\n########## {game} game, seed {args.seed}, session {session}, arm {args.arm}")
        env = PerturbedEnvironment(inner, session, args.run_seed)
        try:
            trace_game(env, model, retries, args.cap, args.steps, args.prompts)
        finally:
            env.close()


def design_games_only(args: argparse.Namespace, last_seed: int) -> instances.Family:
    """Family of a development command; with the real engine, design-time games only."""
    family = instances.family_by_id(args.family)
    design = instances.DESIGN_SEEDS
    if args.env == "textworld" and (
        family.split != "calibration" or args.seed not in design or last_seed not in design
    ):
        raise SystemExit(
            "development commands accept only calibration families (CAL-1, CAL-2) and"
            f" design-time seeds {design.start}-{design.stop - 1}"
        )
    return family


def pilot(args: argparse.Namespace) -> None:
    """Play several design-time games with the full budget and print one line per game.

    A development tool for the prompt and for judging whether a family is at floor or at
    ceiling before the long calibration. It writes no artifact, its numbers are not results,
    and they never set the retries or the token cap, which come from section 5.4.
    """
    family = design_games_only(args, args.seed + args.games + args.skips_allowed - 1)
    factory = env_factory(args.env, Path(args.games_dir))
    model = make_model(args)
    model.seed(args.run_seed)
    print(f"model: {model.identifier}", flush=True)
    solved: dict[tuple[str, str], list[bool]] = {}
    seed, played, skipped = args.seed, 0, 0
    while played < args.games and skipped <= args.skips_allowed:
        probe = factory(family, seed)
        oracle = len(probe.reset()[0].oracle_commands) if probe is not None else 0
        if probe is not None:
            probe.close()
        if oracle < instances.MIN_ORACLE_COMMANDS:
            print(f"seed {seed}: skipped (no game, or fewer than 3 oracle commands)", flush=True)
            seed, skipped = seed + 1, skipped + 1
            continue
        for session in args.session:
            for arm in args.arm:
                inner = factory(family, seed)
                assert inner is not None
                env = PerturbedEnvironment(inner, session, args.run_seed)
                budget = TokenBudget(cap=args.cap)
                agent = BaselineAgent(model, budget, args.retries if arm == "B" else 0)
                started = time.perf_counter()
                outcome, steps, invalid = "engine_error", 0, 0
                try:
                    episode = run_episode(env, baseline_policy(agent))
                    outcome, steps, invalid = (
                        str(episode.outcome),
                        episode.steps,
                        episode.invalid_commands,
                    )
                except Exception as error:
                    outcome = f"engine_error ({type(error).__name__}: {error})"
                finally:
                    env.close()
                solved.setdefault((session, arm), []).append(outcome == "won")
                print(
                    f"seed {seed} {session} arm {arm}: {outcome} in {steps} steps"
                    f" (oracle {oracle}), {budget.used} tokens, {invalid} invalid,"
                    f" {agent.rejections} rejections, {time.perf_counter() - started:.0f} s",
                    flush=True,
                )
        seed, played = seed + 1, played + 1
    game = "stub" if args.env == "stub" else family.id
    for (session, arm), outcomes in solved.items():
        print(f"{game} {session} arm {arm}: solved {sum(outcomes)} of {len(outcomes)}")


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="python -m evals.run", description=__doc__)
    commands = root.add_subparsers(dest="command", required=True)

    def shared(sub: argparse.ArgumentParser) -> None:
        sub.add_argument("--games-dir", default=str(artifacts.REPO_ROOT / "games"))

    def arm_options(sub: argparse.ArgumentParser) -> None:
        sub.add_argument("--arm", choices=ARMS, required=True)
        model_options(sub)
        sub.add_argument("--retries", type=int, default=0, help="k of baseline B")
        sub.add_argument("--cap", type=int, default=40000, help="token cap per task")

    def model_options(sub: argparse.ArgumentParser) -> None:
        sub.add_argument("--model", choices=("stub", "hf"), default="stub")
        sub.add_argument("--model-name", default=MODEL_NAME)
        sub.add_argument("--model-revision", default=None, help="commit hash on the model hub")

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

    check = commands.add_parser("check-model", help="verify a model installation, no artifact")
    model_options(check)
    check.add_argument("--cap", type=int, default=40000)
    check.set_defaults(handler=check_model)

    def development_options(sub: argparse.ArgumentParser) -> None:
        sub.add_argument("--env", choices=("stub", "textworld"), default="stub")
        sub.add_argument("--family", choices=("CAL-1", "CAL-2"), default="CAL-1")
        sub.add_argument("--seed", type=int, default=1, help="game seed (the first one)")
        sub.add_argument("--session", choices=SESSIONS, nargs="+", default=["S1"])
        sub.add_argument("--run-seed", type=int, default=0, help="seed of the S3 vocabulary")
        sub.add_argument("--retries", type=int, default=1, help="k of baseline B")
        sub.add_argument("--cap", type=int, default=40000, help="token cap")
        model_options(sub)
        shared(sub)

    transcript = commands.add_parser("trace", help="print the transcript of one game")
    development_options(transcript)
    transcript.add_argument("--arm", choices=("A", "B"), default="B")
    transcript.add_argument("--steps", type=int, default=15, help="step limit of the transcript")
    transcript.add_argument("--prompts", type=int, default=3, help="model calls shown in full")
    transcript.set_defaults(handler=trace)

    several = commands.add_parser("pilot", help="play several design-time games, one line each")
    development_options(several)
    several.add_argument("--arm", choices=("A", "B"), nargs="+", default=["A", "B"])
    several.add_argument("--games", type=int, default=10)
    several.add_argument("--skips-allowed", type=int, default=20)
    several.set_defaults(handler=pilot)
    return root


def main(argv: list[str] | None = None) -> None:
    args = parser().parse_args(argv)
    if args.command in ("manifest", "run") and args.split in instances.RUN_SEEDS:
        allowed = instances.RUN_SEEDS[args.split]
        if args.run_seed not in allowed:
            raise SystemExit(f"run seed {args.run_seed} is not a {args.split} seed {allowed}")
    args.handler(args)


if __name__ == "__main__":
    main()
