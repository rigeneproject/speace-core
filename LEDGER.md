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

2026-11-28 | E0 | e51cc4281425fe3b1caf3e42d5a58fe45f148d48064cea0288511c07ccfb2bf5 | prereg lock | A, B | — | — | PREREG-E0 approved by the maintainer and hash-locked | Thresholds of section 8 approved (R6). Approved readings of the charter are listed in section 10 of the prereg: "B ≥ A" as an interval not entirely below 0; the two independent runs on the calibration split; PlanBench outside E0; held-out families sharing a generator; S2 and S3 as written. `tw-simple` excluded for lack of distinct games. Hash recorded in `prereg/LOCK` and checked by `tests/test_prereg_lock.py`.

2026-11-28 | E0 | — | harness | — | — | — | Runtime dependency added: textworld 1.8.0, as an optional extra that is not installed on Windows | R17: TextWorld is the external benchmark of Suite 1 (R11) and nothing in the standard library can replace it. The harness itself uses the standard library only.

2026-11-28 | E0 | e51cc4281425fe3b1caf3e42d5a58fe45f148d48064cea0288511c07ccfb2bf5 | harness | A, B; diagnostics: oracle, random-admissible | — | — | Harness implemented; no model has been run | `evals/`: environment interface, stub environment, TextWorld adapter, session perturbations, instance selection, baselines A and B, statistics, runner; a stub model only, the real model backend is a later change. Model-free development checks, which are not experiment results: the oracle won 240 of 240 calibration instances (run seeds 101-105, sessions S1-S3, no candidate skipped), and all 30 valid games of the four held-out families generated from design-time seeds 900500-900507 (2 further games had fewer than 3 oracle commands). Held-out run seeds were not used. One test in CI generates a game of held-out family HO-4 from design-time seed 900001 and plays only the oracle. The diagnostics of section 5.4 step 1 are to be rerun on the maintainer's machine before the freeze.

2026-11-28 | E0 | e51cc4281425fe3b1caf3e42d5a58fe45f148d48064cea0288511c07ccfb2bf5 | harness | — | — | — | Implementation notes on PREREG-E0; the maintainer decides whether each is a clarification or a deviation under R8 | All were fixed before any model call. (1) S2 rule: a take is detected from the engine state (an object that lay in the world and is now carried), not from the word "take", because the parser accepts "get", "carry", "hold" and partial names. A violating command is forwarded and then undone by replaying the episode, with a check that the replay reaches the same state; the prereg says "not forwarded". An object counts as examined when `examine <name>` was sent while admissible. (2) One command per step: only the first sentence of a command reaches the engine, in every session, because the parser runs "a. b" as two actions. (3) The command interface is lower case in every session; some games use capitalised names. (4) S3: words of the original entity names are replaced by an unknown word in commands. (5) Pseudo-words come from a generator seeded by run seed and name, so a name maps to the same word in all games of a run; a pseudo-word can coincide with an English word. (6) Token cap: a call is not made when tokens used + prompt tokens + 24 exceeds the cap. (7) 90th percentile: nearest rank. (8) Prompt: the result of the latest command is printed once, as the current observation. (9) Observations: the interpreter's banner, prompt and status line are removed. (10) An engine error during a task is recorded as outcome `engine_error` and counts as a failure.
