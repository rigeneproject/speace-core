# Ledger

Append-only record of every experiment and decision (CHARTER.md section 2, R7).
Entries are never edited or removed; a correction is a new entry that cites the old one.

Format (Appendix D):

`date | experiment | prereg sha256 | commit | arms | primary result (delta, 95 % CI) | review by | decision | notes`

A dash marks a field that does not apply to the entry.

---

2026-11-28 | — | — | root commit | — | — | — | Charter v1.0 adopted by the maintainer | Values confirmed before adoption: minimum effect 5 percentage points (section 6); size budget 3,000 lines for `core/` and 800 per component (R16); Suite 1 TextWorld, Suite 2 PlanBench (section 5.1); neural and spiking mechanisms stay at E5 (section 5.3).

2026-11-28 | — | — | root commit | — | — | — | Execution platform fixed before adoption | TextWorld supports Linux and macOS only. Experiments run on Linux (WSL2 on the maintainer's notebook); Windows CI exercises the harness with a stub environment and the stub model. Written into sections 5.1 and 7.2 of the charter before the first commit, so it is part of v1.0 and not an amendment.

2026-11-28 | — | — | scaffold | — | — | — | Repository scaffold proposed | Layout of section 7.1, CI matrix of section 7.2, structural tests for the import boundaries (section 7.1) and the size budget (R16). Runtime dependencies: none (R17). Development tools: ruff, black, mypy, pytest, managed with uv; `uv.lock` is the package lock of R19. No component, harness or baseline code yet (R1).
