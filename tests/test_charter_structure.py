"""Structural rules of CHARTER.md that can be checked mechanically.

Covers the import boundaries of section 7.1 and the size budget of R16.
"""

from __future__ import annotations

import ast
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CORE_DIR = REPO_ROOT / "core"
CANDIDATES_DIR = REPO_ROOT / "candidates"

CORE_LINE_BUDGET = 3000
COMPONENT_LINE_BUDGET = 800

# R16: a budget may be exceeded only with an approved ledger entry. Map the directory
# (relative to the repository root, POSIX style) to its approved limit and cite the entry.
APPROVED_BUDGET_EXCEPTIONS: dict[str, int] = {}


def python_files(directory: Path) -> list[Path]:
    return sorted(p for p in directory.rglob("*.py") if "__pycache__" not in p.parts)


def imported_modules(path: Path) -> set[str]:
    """Absolute module names imported by a file (relative imports stay inside the package)."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            modules.add(node.module)
    return modules


def top_level(module: str) -> str:
    return module.split(".", 1)[0]


def line_count(directory: Path) -> int:
    return sum(len(p.read_text(encoding="utf-8").splitlines()) for p in python_files(directory))


def budget_for(directory: Path, default: int) -> int:
    key = directory.relative_to(REPO_ROOT).as_posix()
    return APPROVED_BUDGET_EXCEPTIONS.get(key, default)


def candidate_dirs() -> list[Path]:
    return sorted(p for p in CANDIDATES_DIR.iterdir() if p.is_dir() and p.name != "__pycache__")


def test_layout_directories_exist() -> None:
    for name in ("core", "evals", "candidates", "prereg", "reports", "artifacts", "tests"):
        assert (REPO_ROOT / name).is_dir(), f"missing directory required by section 7.1: {name}"
    for name in ("CHARTER.md", "LEDGER.md", "README.md", "pyproject.toml"):
        assert (REPO_ROOT / name).is_file(), f"missing file required by section 7.1: {name}"


def test_core_does_not_import_candidates_or_evals() -> None:
    violations = [
        f"{path.relative_to(REPO_ROOT).as_posix()} imports {module}"
        for path in python_files(CORE_DIR)
        for module in sorted(imported_modules(path))
        if top_level(module) in {"candidates", "evals"}
    ]
    assert not violations, violations


def test_candidates_do_not_import_each_other() -> None:
    violations: list[str] = []
    for candidate in candidate_dirs():
        own_prefix = f"candidates.{candidate.name}"
        for path in python_files(candidate):
            for module in sorted(imported_modules(path)):
                if top_level(module) != "candidates":
                    continue
                if module == own_prefix or module.startswith(own_prefix + "."):
                    continue
                violations.append(f"{path.relative_to(REPO_ROOT).as_posix()} imports {module}")
    assert not violations, violations


def test_core_size_budget() -> None:
    limit = budget_for(CORE_DIR, CORE_LINE_BUDGET)
    assert line_count(CORE_DIR) <= limit, f"core/ exceeds {limit} lines (R16)"


def test_candidate_size_budget() -> None:
    over = [
        f"{candidate.name}: {line_count(candidate)} lines"
        for candidate in candidate_dirs()
        if line_count(candidate) > budget_for(candidate, COMPONENT_LINE_BUDGET)
    ]
    assert not over, over


def test_boundary_checker_detects_a_violation(tmp_path: Path) -> None:
    """Guard against a checker that passes because it sees nothing."""
    offender = tmp_path / "offender.py"
    offender.write_text(
        "import evals.harness\nfrom candidates.other import thing\nfrom . import sibling\n",
        encoding="utf-8",
    )
    assert imported_modules(offender) == {"evals.harness", "candidates.other"}
