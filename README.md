# speace-core

A preregistered, ablation-gated study of one question:

> Which mechanisms, added around a small local language model, make an agent measurably more
> reliable within an episode and more sample-efficient across sessions when rules or
> vocabulary change?

The repository starts empty. A mechanism enters `core/` only after a preregistered experiment
on an external benchmark shows that it improves an agent at equal model and equal token
budget. Every answer is acceptable, including "none".

## Read first

1. [`CHARTER.md`](CHARTER.md): purpose, binding rules R1-R22, scientific and engineering plan.
2. [`LEDGER.md`](LEDGER.md): every experiment and decision, append-only.
3. The open preregistration in `prereg/`, if any.

If a requested task conflicts with a rule of the charter, stop and report the conflict.

## Status

No component admitted. No experiment run. `PREREG-E0` (is the harness sound?) is approved
and hash-locked. The harness and baselines A and B exist and run with a stub model. Next
step: the real model backend, then the calibration procedure of the preregistration.

## Layout

| Path | Content |
|---|---|
| `evals/` | harness, environment adapters, perturbation wrapper, baselines A and B |
| `core/` | admitted components only (empty at start) |
| `candidates/` | one directory per component under test |
| `prereg/` | hash-locked preregistrations |
| `reports/` | experiment reports and review notes |
| `artifacts/` | result JSON with the metadata of R19 |
| `tests/` | unit and regression tests |

## Development

Python 3.12 and [uv](https://docs.astral.sh/uv/).

```
uv sync --locked
uv run ruff check .
uv run black --check .
uv run mypy --platform linux
uv run mypy --platform win32
uv run pytest
```

These are the checks CI runs on Ubuntu and Windows. `main` accepts changes only by pull
request with CI green on both (R18).

## Running the harness

```
uv run python -m evals.run run --split calibration --run-seed 101 --env stub \
    --arm B --retries 2 --cap 40000 --out artifacts/scratch
```

`run` selects the instances of one run and plays sessions S1, S2 and S3 in three separate
processes. Arms: `A`, `B`, and the model-free diagnostics `oracle` and `random`. With
`--env textworld` (Linux, after `uv sync --extra textworld`) the games are real TextWorld
games. The held-out split is refused until the calibration freeze exists, and an existing
artifact is never overwritten.

Experiments run on Linux (WSL2 on the maintainer's notebook), because TextWorld does not
support Windows. On Windows the harness runs with a stub environment and a stub model.
