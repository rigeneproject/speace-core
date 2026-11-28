"""Hash-lock of preregistrations (CHARTER.md R5 and R8).

Every line of ``prereg/LOCK`` is ``<sha256>  <file name>``, the format of ``sha256sum``.
A locked file whose bytes change fails this test; such a change must go through R8.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

PREREG_DIR = Path(__file__).resolve().parent.parent / "prereg"
LOCK_FILE = PREREG_DIR / "LOCK"
HEX_DIGITS = frozenset("0123456789abcdef")


def locked_entries() -> list[tuple[str, str]]:
    if not LOCK_FILE.is_file():
        return []
    entries: list[tuple[str, str]] = []
    for line in LOCK_FILE.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        digest, name = line.split(maxsplit=1)
        entries.append((digest, name.strip()))
    return entries


def test_lock_entries_are_well_formed() -> None:
    for digest, name in locked_entries():
        assert len(digest) == 64 and set(digest) <= HEX_DIGITS, digest
        assert "/" not in name and "\\" not in name, name
        assert (PREREG_DIR / name).is_file(), f"locked file is missing: {name}"


def test_locked_files_are_unchanged() -> None:
    changed = [
        name
        for digest, name in locked_entries()
        if hashlib.sha256((PREREG_DIR / name).read_bytes()).hexdigest() != digest
    ]
    assert not changed, f"hash-locked preregistrations were modified: {changed}"


def test_every_prereg_is_locked_or_marked_draft() -> None:
    locked = {name for _, name in locked_entries()}
    for path in sorted(PREREG_DIR.glob("PREREG-*.md")):
        if path.name in locked:
            continue
        head = path.read_text(encoding="utf-8")[:400]
        assert "DRAFT" in head, f"{path.name} is neither locked nor marked DRAFT"
