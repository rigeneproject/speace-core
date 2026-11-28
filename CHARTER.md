# SPEACE-Core — Charter, Scientific Plan and Engineering Rules

**Version:** 1.0 · **Date:** 2026-11-28 · **Maintainer:** Roberto De Biase (Rigene Project)
**Working name:** `speace-core` (may be renamed; the rules do not depend on the name)
**Status:** binding from the first commit of the new repository. Place this file at the
repository root as `CHARTER.md`. Every contributor, human or AI agent, reads it before any work.

---

## 1. Purpose

Rebuild the cognitive core of SPEACE **from an empty repository**, admitting one mechanism at
a time, and only when a preregistered experiment on an external benchmark shows that the
mechanism improves an agent at equal model and equal token budget.

The project answers a question; it does not defend an architecture:

> Which mechanisms, added around a small local language model, make an agent measurably more
> reliable within an episode and more sample-efficient across sessions when rules or
> vocabulary change?

Every answer is acceptable, including "none" and "not the neural ones".

### 1.1 Why a new repository (evidence from `q_speace`, 2026-11-28)

| Finding | Source |
|---|---|
| A prototype passed all of its own gates while losing consolidated memory after one use | T263 |
| Removing spikes or freezing the criticality controller changed no decision | T263 E2, T264 A1 |
| The 80-unit neural circuit scored the same as its fallback | T250 |
| Learned rules did not transfer to a new sensor vocabulary and caused harm (77 vs 49 failures; decoy cost 12 vs 0) | T265 |
| The branching-ratio estimator was biased; the regulator saturated on stationary input | T265-B1 |
| CI had been red for 10 consecutive runs on `main` | PR #1 |
| Benchmarks were written together with the mechanisms they tested; some intervals had zero width | T251, T260 |

`q_speace` stays frozen as an archive and as a source of candidate mechanisms. Nothing is
migrated in bulk.

### 1.2 Non-goals

No claim of AGI, proto-AGI, consciousness or sentience. No quantum, radio, economy,
governance, IoNT or compliance modules. No physical or host-system actuation.

---

## 2. Definitions

- **Baseline:** an agent with no SPEACE mechanism (see §5.2).
- **Component:** one mechanism with one stated function and one hypothesis.
- **Arm:** a full agent configuration evaluated in an experiment.
- **Ablation:** the same arm with exactly one component removed or replaced by a null version.
- **Preregistration (prereg):** a file fixing question, arms, data splits, budget, metrics,
  thresholds and outcomes before any code touches the held-out split; hash-locked on approval.
- **Ledger:** `LEDGER.md`, the append-only record of every experiment and decision.

---

## 3. Binding rules

Violating a rule invalidates the affected result. Rules change only through §9.

### Evidence
- **R1 Empty start.** The first content is the benchmark harness and the baselines. No
  component exists until it is admitted.
- **R2 Admission.** A component enters `core/` only after a preregistered experiment in which
  the arm with it beats the same arm without it (§6), and the review (R6) is recorded.
- **R3 Removal.** A component whose ablation shows no effect in two consecutive experiments
  that include it is deleted from `core/` (kept in history, noted in the ledger).
- **R4 One mechanism at a time.** An experiment varies one component. No second component is
  developed while a decision on the first is pending.
- **R5 Prereg before code.** No harness or component code may read the held-out split before
  the prereg is approved by the maintainer and its SHA-256 is written in the ledger. The
  held-out split is run **once** per prereg.
- **R6 Author is not examiner.** Results are reviewed by a separate session or person that
  did not write the component, using the checklist in Appendix C. The component's author
  never writes its gate thresholds alone: the maintainer approves them.
- **R7 All outcomes are recorded.** Negative, null and harmful results enter the ledger with
  the same detail as positive ones. Nothing is rerun to "get a better number".
- **R8 Deviations.** Any change after hash-lock (prompt, threshold, budget, seed, code path)
  is listed in a "Deviations" section of the report and the result is labelled *post-hoc*.
  A post-hoc result cannot admit a component.

### Comparison fairness
- **R9 Same model, same budget.** All arms use the same model weights, quantisation, decoding
  parameters and per-task token cap. An arm that exhausts the cap fails the task.
- **R10 Mandatory baselines.** Every experiment includes baselines A and B (§5.2).
- **R11 External tasks only.** Admission evidence comes from benchmarks not authored in this
  project. In-house tasks are allowed for debugging and regression, never for admission.
- **R12 Calibration and held-out are disjoint** by task family, not only by instance.

### Language and claims
- **R13 Engineering names first.** Code and documents use the engineering name (for example
  "evidence counter with persistence threshold"). A bio-inspired alias may appear once in
  brackets. Module, class and metric names are never bio-inspired.
- **R14 No capability labels.** Reports state benchmark, baseline, delta and interval. The
  words in §1.2 are not used as results.
- **R15 English** for all code, documents and commit messages.

### Engineering
- **R16 Size budget.** `core/` ≤ 3,000 lines until the first component is admitted; each
  component ≤ 800 lines, tests excluded; exceeding either requires a
  ledger entry with the reason, approved before merge.
- **R17 Dependencies.** Each new runtime dependency needs a ledger line stating why the
  standard library or an existing dependency is insufficient.
- **R18 Green main.** `main` is protected: merge only by pull request with CI green on Linux
  and Windows (ruff, black, mypy for both platforms, full pytest). A red `main` blocks all
  other work until fixed.
- **R19 Reproducibility.** Every result artifact stores commit hash, prereg hash, seeds,
  model identifier and quantisation, token counts, wall-clock, and package lock hash. A
  result that cannot be regenerated from its artifact metadata is void.
- **R20 Resource envelope.** RTX 3060 Laptop (6 GB VRAM), 16 GB RAM. One model instance behind
  a semaphore; one heavy process at a time; non-model code < 250 MB RSS.
- **R21 Sandbox.** Agents act only inside benchmark environments. No shell, file-system or
  network actions on the host from agent output. Model output is untrusted input.
- **R22 Pace.** At most one experiment in the "running" state. A new prereg is not opened
  until the previous experiment has a ledger decision.

---

## 4. Roles

| Role | Who | May | May not |
|---|---|---|---|
| Maintainer | Roberto | approve preregs, decide admission/removal, amend the charter | skip review |
| Builder | an AI session or a person | write harness and components, run experiments | approve own thresholds, review own results |
| Reviewer | a different session or person | re-run from artifacts, audit against Appendix C | edit the component under review |

An AI agent starting a session reads, in order: `CHARTER.md`, `LEDGER.md`, the open prereg.
If the requested task conflicts with a rule, it stops and reports the conflict.

---

## 5. Scientific plan

### 5.1 Environment (default; confirmed in `PREREG-E0`)
- **Suite 1:** TextWorld generated games (text, sequential, partially observable).
  **Suite 2:** PlanBench. ALFWorld (text) and MiniGrid/BabyAI are later options.
- **Non-stationarity:** each run is three sessions in separate OS processes (S1 → S2 → S3).
  Between S1 and S2 one rule changes; between S2 and S3 object and verb names are remapped
  by a fixed random bijection. A wrapper applies the perturbations.
- **Model:** Qwen2.5-3B-Instruct, 4-bit NF4, fixed decoding parameters.
- **Execution platform:** TextWorld supports Linux and macOS only. Experiments run on Linux
  (WSL2 on the maintainer's notebook). On Windows the harness is exercised with a stub
  environment and the stub model (§7.2).

### 5.2 Baselines
- **A:** model with schema-constrained action output.
- **B:** A plus a standard verifier/retry loop (admissible-action check, up to *k* retries;
  *k* fixed on calibration).

### 5.3 Experiments, in order

| ID | Question | Arms beyond A, B | Gate to proceed | If the gate fails |
|---|---|---|---|---|
| E0 | Is the harness sound? | — | A and B reproduce within tolerance across two independent runs; B ≥ A; scores are neither at floor nor at ceiling | fix the harness; if scores stay at floor, raise the token cap once on calibration and record it |
| E1 | Does grounding plus belief revision beat verifier/retry? | C = verification layer (closed-vocabulary validation, retraction of contradicted facts, planner) | C > B (§6) | record; the layer is not admitted; go to E2 with B as the base |
| E2 | Does cross-session memory help? | D = base + persistent episodic/rule store | D > base on S2 and S3, no harm on S1 | record; memory not admitted |
| E3 | Does hypothesis induction from failures help under a new vocabulary? | base + induction (second-order prior, evidence accumulation) | arm > base on S3; decoy cost not above base | two design iterations at most, then close the line |
| E4 | Can the model propose the ontology and the kernel verify it? | base + model-proposed predicates and constraints, verified before use | arm > base with no hand-declared constraints | close the line |
| E5 | Does any neural or spiking mechanism have a causal role? | base + one mechanism with a stated function (for example bounded-compute arbitration) | arm > base **and** its null replacement changes outcomes | mechanism stays out; the question is closed until a new hypothesis is written |
| E6 | Does it replicate? | best admitted configuration | an independent rerun from the replication package reproduces the table | results are labelled "not replicated" |

"Base" is the best configuration admitted so far; if nothing is admitted, base is B.

### 5.4 Project-level stop rules
- If E1–E4 admit nothing, the project publishes the negative result and stops construction.
- If only E1 succeeds, the product is a verification layer; memory and learning lines become
  research notes, not code.
- No experiment is added to this table without a charter amendment (§9).

---

## 6. Statistical criteria (fixed)

- **Primary metric:** tasks solved within the token cap. One primary metric per experiment.
- **Sample:** ≥ 5 seeds × ≥ 4 held-out families × 3 sessions × ≥ 8 tasks.
- **Test:** paired bootstrap over tasks, 2,000 resamples, 95 % interval.
- **"X > Y" means both:** the interval of the difference excludes 0, **and** the difference is
  ≥ 5 percentage points absolute. Efficiency claims at equal success need ≥ 10 % fewer tokens.
- **Harm:** interval of the difference entirely below 0 on any session.
- **Degenerate cases:** a zero-width interval is reported as "deterministic" and cannot admit
  a component. Results at floor (< 5 % solved in all arms) or ceiling (> 95 %) are
  uninformative.
- **Secondary metrics** (invalid actions, tokens per solved task, wall-clock, S3 − S1 gain)
  are descriptive only.

---

## 7. Engineering plan

### 7.1 Repository layout
```
CHARTER.md  LEDGER.md  README.md  pyproject.toml
evals/        harness, environment adapters, perturbation wrapper, baselines A and B
core/         admitted components only (empty at start)
candidates/   one directory per component under test; deleted or promoted after decision
prereg/       PREREG-E<n>.md (hash-locked), prereg lock file
reports/      REPORT-E<n>.md, review notes
artifacts/    result JSON with the metadata of R19
tests/        unit and regression tests
```
`candidates/` code never imports from another candidate. `core/` never imports from
`candidates/` or `evals/`.

### 7.2 Tooling and CI
Python 3.12; ruff, black, mypy (checked for Linux and Windows), pytest. CI matrix
ubuntu + windows. A CPU-only stub model makes the full harness testable without a GPU.
A stub environment behind the same adapter interface makes it testable on Windows, where
TextWorld is unavailable; tests that need the real environment are skipped there with an
explicit platform marker, never silently.
No hard-coded user paths; no test depends on wall-clock timing.

### 7.3 Test policy
Each component ships with: unit tests, one test that fails when the component is replaced by
its null version, and a cold-start test if it persists state. Lifecycle state that is saved
must be restored and used at least three times in a test (the T263-1 class of defect).

### 7.4 Workflow for one experiment
1. Component proposal (Appendix A) → maintainer accepts or rejects.
2. Prereg written (Appendix B) → maintainer approves → hash in ledger.
3. Builder implements in `candidates/<name>/`; calibration split only.
4. Held-out run, once; artifacts stored.
5. Reviewer audits (Appendix C) and re-runs at least one seed from the artifact metadata.
6. Maintainer records the decision: admit (move to `core/`), reject (delete candidate), or
   close the line.

### 7.5 Reuse from `q_speace`
A mechanism may be ported only as a candidate under this workflow, rewritten to fit the
size budget, with its known defects from T263–T265 listed in the proposal.

---

## 8. Definition of done (per experiment)

Prereg hash in ledger · artifacts complete (R19) · report with deviations section · review
note · ledger decision · CI green · candidate directory promoted or removed.

---

## 9. Changing this charter

Amendments are made only between experiments, by the maintainer, as a versioned change with
a ledger line stating what changed and why. Statistical criteria (§6) cannot be amended
while a prereg is open.

---

## Appendix A — Component proposal (one page)

Name (engineering) · function in one sentence · hypothesis and expected effect on the primary
metric · null version used for ablation · origin (new, or `q_speace` module and its known
defects) · estimated size · new dependencies · what result would falsify it.

## Appendix B — Prereg template

1 Question · 2 Suites, families, calibration/held-out split · 3 Perturbation protocol ·
4 Arms and their exact differences · 5 Model, decoding, token cap and how the cap was set ·
6 Seeds · 7 Primary and secondary metrics · 8 Outcomes table (which condition means admit,
reject, harm, uninformative) · 9 Threats to validity · 10 Hash and approval line.

## Appendix C — Review checklist

- [ ] Prereg hash matches the ledger; held-out run exactly once.
- [ ] Arms differ only in the stated component; same model, decoding and token cap.
- [ ] Baselines A and B present and plausible (B ≥ A; no floor or ceiling).
- [ ] At least one seed re-run from artifact metadata gives the same numbers.
- [ ] Null-replacement test exists and fails without the component.
- [ ] Persisted state is restored and reused in a test.
- [ ] Intervals are not zero-width; primary metric meets both conditions of §6.
- [ ] Deviations listed; none affects admission.
- [ ] Names and wording follow R13–R15; size budget and dependencies follow R16–R17.

## Appendix D — Ledger entry format

`date | experiment | prereg sha256 | commit | arms | primary result (delta, 95 % CI) | review by | decision | notes`
