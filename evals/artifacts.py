"""Result artifacts with the metadata required by CHARTER.md R19."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
PREREG_NAME = "PREREG-E0.md"


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git_commit() -> str:
    try:
        done = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True, check=False
        )
    except OSError:
        return "unknown"
    return done.stdout.strip() if done.returncode == 0 else "unknown"


def prereg_hash() -> str:
    """Hash of the preregistration as recorded in ``prereg/LOCK``."""
    for line in (REPO_ROOT / "prereg" / "LOCK").read_text(encoding="utf-8").splitlines():
        digest, _, name = line.partition("  ")
        if name.strip() == PREREG_NAME:
            return digest
    raise LookupError(f"{PREREG_NAME} is not hash-locked")


def run_metadata() -> dict[str, str]:
    return {
        "commit": git_commit(),
        "prereg_sha256": prereg_hash(),
        "lock_sha256": sha256_file(REPO_ROOT / "uv.lock"),
        "prompts_sha256": sha256_file(REPO_ROOT / "evals" / "prompts.py"),
    }


def write_new(path: Path, payload: Any) -> None:
    """Write a JSON artifact. An existing artifact is never overwritten (R7)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")


def read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))
