"""End-to-end runs of the harness with the stub environment and the stub model."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from evals import artifacts, run

R19_FIELDS = {
    "commit",
    "prereg_sha256",
    "lock_sha256",
    "run_seed",
    "model",
    "token_cap",
    "tokens_total",
    "wall_clock_s",
}


def harness(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "evals.run", *arguments],
        cwd=artifacts.REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def run_arm(out: Path, arm: str) -> subprocess.CompletedProcess[str]:
    return harness(
        *("run", "--split", "calibration", "--run-seed", "101", "--env", "stub"),
        *("--arm", arm, "--retries", "2", "--cap", "3000", "--out", str(out)),
        *("--games-dir", str(out / "games")),
    )


def session_files(out: Path, arm: str) -> list[Path]:
    return sorted(out.glob(f"calibration-101-{arm}-run1-S*.json"))


def test_three_sessions_run_in_three_processes_with_full_metadata(tmp_path: Path) -> None:
    done = run_arm(tmp_path, "B")
    assert done.returncode == 0, done.stderr
    payloads = [json.loads(p.read_text(encoding="utf-8")) for p in session_files(tmp_path, "B")]
    assert [p["metadata"]["session"] for p in payloads] == ["S1", "S2", "S3"]
    assert len({p["metadata"]["process_id"] for p in payloads}) == 3
    for payload in payloads:
        metadata = payload["metadata"]
        assert set(metadata) >= R19_FIELDS
        assert metadata["prereg_sha256"] == artifacts.prereg_hash()
        assert metadata["retries"] == 2 and metadata["arm"] == "B"
        assert len(payload["tasks"]) == 16
        assert all("game_seed" in task and "tokens" in task for task in payload["tasks"])
        for task in payload["tasks"]:
            steps, attempts = task["steps"], task["attempts"]
            assert len(task["commands"]) == steps
            assert [step[-1] for step in attempts[:steps]] == task["commands"]
            # The cap can end a task during a retry: that step was generated but not sent.
            unfinished = len(attempts) - steps
            assert unfinished == 0 or (unfinished == 1 and task["outcome"] == "token_cap")
            rejected = sum(len(step) - 1 for step in attempts) + unfinished
            assert rejected == task["verifier_rejections"]
        assert all(task["tokens"] <= 3000 for task in payload["tasks"])


def test_oracle_solves_every_selected_instance(tmp_path: Path) -> None:
    assert run_arm(tmp_path, "oracle").returncode == 0
    tasks = [
        task
        for path in session_files(tmp_path, "oracle")
        for task in json.loads(path.read_text(encoding="utf-8"))["tasks"]
    ]
    assert len(tasks) == 48 and all(task["solved"] for task in tasks)
    assert all(task["commands"] and task["attempts"] == [] for task in tasks)


def test_runs_are_reproducible_and_artifacts_are_never_overwritten(tmp_path: Path) -> None:
    first, second = tmp_path / "first", tmp_path / "second"
    assert run_arm(first, "A").returncode == 0 and run_arm(second, "A").returncode == 0
    for one, two in zip(session_files(first, "A"), session_files(second, "A"), strict=True):
        tasks_one = json.loads(one.read_text(encoding="utf-8"))["tasks"]
        tasks_two = json.loads(two.read_text(encoding="utf-8"))["tasks"]
        for a, b in zip(tasks_one, tasks_two, strict=True):
            a.pop("wall_clock_s"), b.pop("wall_clock_s")
        assert tasks_one == tasks_two
    before = session_files(first, "A")[0].read_bytes()
    assert run_arm(first, "A").returncode != 0
    assert session_files(first, "A")[0].read_bytes() == before


def test_held_out_is_refused_before_the_calibration_freeze(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(run, "FREEZE_FILE", tmp_path / "E0-FREEZE.json")
    arguments = ["--split", "held-out", "--run-seed", "201", "--env", "stub"]
    with pytest.raises(run.HeldOutGuardError):
        run.main(["manifest", *arguments, "--out", str(tmp_path / "manifest.json")])
    with pytest.raises(run.HeldOutGuardError):
        run.main(["run", *arguments, "--arm", "A", "--out", str(tmp_path)])
    assert list(tmp_path.iterdir()) == []


def test_a_run_seed_of_the_other_split_is_refused(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        run.main(
            ["manifest", "--split", "calibration", "--run-seed", "201", "--env", "stub"]
            + ["--out", str(tmp_path / "manifest.json")]
        )
