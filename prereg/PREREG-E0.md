# PREREG-E0 — Is the harness sound?

**Status:** DRAFT 0.1 · not hash-locked · not approved
**Date:** 2026-11-28 · **Builder:** AI session (Claude) · **Maintainer:** Roberto De Biase
**Charter:** v1.0, experiment E0 (section 5.3), template of Appendix B

Until the maintainer approves this file and its SHA-256 is written in `LEDGER.md` (R5), no
code may read the held-out split defined in section 2.4. Section 11 lists the points that
must be settled before the hash-lock; that section is deleted when the file is locked.

---

## 1. Question

Does the evaluation harness produce results that are reproducible, ordered as expected
(baseline B not worse than baseline A) and informative (neither at floor nor at ceiling), so
that later experiments can rely on it?

E0 admits no component. Its only outcomes are "harness accepted" and "harness not accepted".

## 2. Suite, families and splits

### 2.1 Suite

Suite 1 of the charter: TextWorld generated games, version 1.8.0, on Linux, Python 3.12.
Suite 2 (PlanBench) is outside the scope of E0 (section 11, point 6).

### 2.2 Families

A family is a generator plus a fixed parameter set that determines which mechanics a game
requires. All games use the default `z8` format.

| ID | Split | Generator and parameters | Mechanics required | Oracle length at design time |
|---|---|---|---|---|
| CAL-1 | calibration | `custom --world-size 5 --nb-objects 10 --quest-length 6` | mixed quests | 6 |
| CAL-2 | calibration | `tw-coin_collector --level 210` | navigation with distractor rooms | 10 |
| HO-1 | held-out | `tw-treasure_hunter --level 20` | navigation, doors, containers | 5–10 |
| HO-2 | held-out | `tw-treasure_hunter --level 25` | as HO-1 plus keys and locks | 11 |
| HO-3 | held-out | `tw-cooking --recipe 1 --take 1 --go 6 --open` | recipe lookup, navigation | 3–7 |
| HO-4 | held-out | `tw-cooking --recipe 2 --take 2 --go 1 --open --cook --cut` | recipe lookup, tool use, processing | 9–10 |

Calibration and held-out are disjoint by generator (R12). HO-1/HO-2 share a generator, as do
HO-3/HO-4; they differ in the mechanics a game requires.

`tw-simple` is excluded: 72 design-time seeds produced only 31 distinct games, fewer than
the 120 distinct instances one family needs.

### 2.3 Design-time inspection (disclosure)

Before this draft, all five TextWorld generators were run with seeds 900000–900999 and **no
model**, to read generator parameters, oracle lengths, generation failures and generation
time. These seeds are never used in calibration or held-out. Observed: `tw-treasure_hunter
--level 10` fails to generate; one `--level 30` generation did not terminate within 4 minutes;
generation takes 2–7 s per game; `tw-treasure_hunter --level 15` can yield a one-command
game. Section 2.5 handles these cases by rule.

### 2.4 Runs, sessions and instances

- **Run seeds.** Calibration: 101, 102, 103, 104, 105. Held-out: 201, 202, 203, 204, 205.
- **Sessions.** Each run is three sessions, S1, S2, S3, each in a separate OS process.
- **Tasks.** 8 instances per family per session, different in every session.
- **Held-out sample:** 5 seeds × 4 families × 3 sessions × 8 tasks = 480 tasks per arm.
  **Calibration sample:** 5 × 2 × 3 × 8 = 240 tasks per arm per run.
- **Game seed.** The first 31 bits of
  `SHA-256("speace-core/E0/<split>/<run seed>/<family ID>/<session>/<candidate index>")`,
  candidate index starting at 0. A value in 900000–900999 is treated as invalid.

### 2.5 Instance validity and replacement

A candidate is invalid if any of the following holds; it is then skipped and the next
candidate index is tried. Every skip is written to the artifacts with its reason.

1. Generation fails or exceeds 60 s.
2. The oracle sequence (section 4.3) has fewer than 3 commands.
3. The oracle does not win the game under the perturbations of its session (section 3).
4. Objective and oracle sequence are identical to those of an earlier instance of the same run.

If a family cannot supply 8 valid instances for a session within 200 candidates, gate G1
fails.

## 3. Perturbation protocol

Applied by a wrapper between the engine and every arm. Arms never access the engine directly.

- **S1:** no perturbation.
- **S2 (one rule changes):** a `take` command on an object is refused unless the same object
  was the target of an `examine` command earlier in the same episode. A refused command
  consumes one step, is not forwarded to the engine, and returns exactly:
  `You can't pick that up yet: you haven't looked at the <name> closely.`
  The rule is not announced. The admissible-command set exposed by the wrapper is the
  engine's and does not encode the rule.
- **S3 (vocabulary remapped):** the S2 rule stays active. In addition, a bijection fixed per
  run maps every entity name and every verb to a pseudo-word.
  - Pseudo-words follow the pattern consonant-vowel-consonant-vowel-consonant, drawn with a
    generator seeded by the run seed; a draw that equals any word of the game vocabulary or
    an earlier draw is redrawn.
  - Entity names are replaced in all text shown to the arm (objective, observations,
    inventory, command templates) by case-insensitive whole-name matching, longest name
    first. A multi-word name maps to one pseudo-word.
  - Verbs are replaced in the command interface only (command templates and the commands
    the arm sends). Narrative text keeps its original verbs.
  - Directions (`north`, `south`, `east`, `west`) and prepositions are not remapped.
  - A command whose first token is not a remapped verb is not forwarded, consumes one step
    and returns `That's not a verb I recognise.`

## 4. Arms

### 4.1 Common to A and B

- **Prompt.** A system message with the task rules and the command templates of the game as
  exposed by the wrapper; a user message with the objective, the last 10
  (command, observation) pairs and the current observation. The list of admissible commands
  is **not** shown.
- **Output schema.** The assistant turn is prefilled with `{"command": "`. Generation stops
  at the first `"` or newline, or after 24 new tokens. The command is the generated string,
  stripped and lower-cased.
- **Episode end.** Win flag from the engine (solved); loss flag from the engine; 100
  environment steps; token cap exhausted (section 5.3). Everything except a win is a failure.
- **State.** No state is carried between tasks or between sessions.

### 4.2 Exact difference between A and B

- **A:** the command is sent to the wrapper as generated.
- **B:** before sending, the command is checked against the admissible-command set exposed
  by the wrapper. If it is not in the set, the model is called again with the appended
  message `"<command>" is not a valid command here. Reply with a different command.`, up to
  *k* times per step; the admissible set is never shown. After *k* rejections the last
  command is sent as it is. Retries consume tokens, not environment steps.

### 4.3 Harness diagnostics (no model, not arms)

- **Oracle:** the engine's `policy_commands`, with `examine <object>` inserted before the
  first `take` of each object in S2 and S3, and translated through the bijection in S3.
- **Random-admissible:** a uniformly random admissible command at every step, seeded.

## 5. Model, decoding and token cap

### 5.1 Model

`Qwen/Qwen2.5-3B-Instruct`, 4-bit NF4 (`bitsandbytes`: `bnb_4bit_quant_type="nf4"`,
`bnb_4bit_compute_dtype=float16`, double quantisation off), one instance behind a semaphore
(R20). The model revision hash and all package versions are recorded at the calibration
freeze (section 5.4).

### 5.2 Decoding

Greedy (`do_sample=False`), `max_new_tokens=24`, the model's own chat template, no
repetition penalty.

### 5.3 Token cap

Tokens of a model call = prompt tokens after the chat template + generated tokens. Tokens of
a task = sum over its calls, retries included. A call that would exceed the cap is not made
and the task fails (R9).

### 5.4 Calibration procedure (calibration split only)

Values that depend on calibration are fixed by rule here, not by judgement later.

1. **Diagnostics.** Oracle and random-admissible on the calibration instances.
2. **Retries.** Run B with *k* ∈ {1, 2, 3} at a provisional cap of 40,000 tokens. Choose the
   *k* with the highest pooled solved rate; ties go to the smaller *k*.
3. **Floor clause.** If the best pooled rate in step 2 is below 5 %, raise the provisional
   cap once to 80,000 and repeat step 2. If it is still below 5 %, E0 ends as "harness not
   accepted".
4. **Cap.** Let *T* be the tokens used by B (chosen *k*) on the calibration tasks it solved.
   Cap = 1.25 × the 90th percentile of *T*, rounded up to the next 1,000, and not above the
   provisional cap.
5. **Reproducibility.** Run A and B on the calibration split with the final *k* and cap,
   twice, in independent processes with a fresh model load.
6. **Freeze.** Tag the commit `e0-freeze`. Write one ledger line with *k*, cap, model
   revision, SHA-256 of the prompt files, lock-file hash and the calibration results.
   Nothing changes after the freeze; any change is a deviation (R8).

## 6. Seeds

Run seeds in section 2.4. Bootstrap seed: 20261128. Random-admissible diagnostic: the run
seed. Decoding is greedy, so no sampling seed affects the arms; library seeds are set to the
run seed and recorded.

## 7. Metrics

- **Primary:** fraction of tasks solved within the token cap.
- **Interval:** paired bootstrap over tasks, 2,000 resamples, 95 % percentile interval, on
  the per-task difference B − A; pooled over sessions and separately per session.
- **Secondary (descriptive):** invalid commands per task; tokens per solved task;
  wall-clock per task; solved rate per family and per session; S3 − S1 difference per arm;
  solved rate of the two diagnostics.

## 8. Gates and outcomes

| Gate | Condition | Data |
|---|---|---|
| G1 | Oracle solves 100 % of valid instances in S1, S2 and S3, and every family supplies its instances (section 2.5) | calibration and held-out |
| G2 | Between the two runs of step 5: solved rate of each arm differs by at most 2 percentage points, and at least 95 % of tasks have the same outcome | calibration |
| G3 | The 95 % interval of B − A, pooled, is not entirely below 0 | held-out |
| G4 | Pooled solved rate of A and of B both between 5 % and 95 % | held-out |

| Outcome | Condition | Consequence |
|---|---|---|
| Harness accepted | G1–G4 all hold | ledger decision; E1 may open |
| Harness not accepted | any gate fails | ledger decision; the defect is fixed; a revised prereg with new held-out run seeds is required, because the held-out split is run once (R5) |
| Per-session note | B below 5 % or above 95 % on one session | recorded as "floor/ceiling on S<n> for baselines"; not a gate failure; the perturbation protocol is not changed within E0 |
| Degenerate | zero-width interval for B − A | reported as "deterministic" (charter section 6); G3 is then judged on the point estimate |

The held-out split is run once: instance generation and validation, then A, then B.

## 9. Threats to validity

- One model, one suite. Nothing here generalises beyond them.
- The perturbations are written in this project. They are required by the charter
  (section 5.1) but they are not part of the external benchmark (R11).
- The S2 refusal message names the unmet condition. A different wording would change how
  hard the rule is to discover.
- In S3 the narrative keeps the original verbs while commands use pseudo-words. Baselines
  may be at floor on S3.
- Objectives of `custom`, `tw-coin_collector` and `tw-treasure_hunter` games spell out the
  solution steps in prose; those families measure instruction following more than planning,
  and HO-1/HO-2 may be near ceiling on S1.
- *k* and the cap are set on two calibration families and may fit the held-out families
  poorly.
- Two pairs of held-out families share a generator; effects are not independent across them.
- 4-bit inference on GPU is not guaranteed bit-identical across runs; G2 measures this.
- The design-time inspection of section 2.3 looked at generators of the held-out families,
  though with disjoint seeds and no model.

## 10. Hash and approval

SHA-256 of this file at lock: `<not locked>`
Approved by the maintainer: `<name, date>`
Ledger line: `<date | E0 | sha256 | commit | A, B | — | — | prereg approved | —>`

## 11. Points to settle before the hash-lock (deleted at lock)

1. **Family definitions (2.2).** Accept families that share a generator, or reduce the
   number of held-out families (needs a charter amendment to section 6).
2. **S2 rule and message (3).** Accept "examine before take" with a message that names the
   unmet condition, or choose a silent refusal.
3. **S3 scope (3).** Accept pseudo-words for entities and command verbs, with narrative
   verbs unchanged and directions kept.
4. **Thresholds (8).** G2: 2 points and 95 % agreement. G3: "interval not entirely below 0"
   as the reading of "B ≥ A". Per R6 these are the maintainer's to approve.
5. **Reproducibility on calibration (5.4, step 5).** The charter asks for two independent
   runs and also for a single held-out run; this draft places the two runs on calibration.
6. **PlanBench.** Not covered by E0. Using it for admission later needs its own harness
   check, which the experiment table of the charter does not contain today.
7. **Compute.** About 2,640 episodes in total (720 for *k*, 960 for reproducibility, 960
   held-out). Episode time on the RTX 3060 is not measured yet.
