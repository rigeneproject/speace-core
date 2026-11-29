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
and hash-locked. The harness, baselines A and B and the model backend exist, and the
backend has run on the maintainer's GPU. The first transcripts showed that the baselines
solve none of the sampled design-time games; the system prompt was rewritten in response.
Next step: a pilot on design-time games, to decide whether calibration can start or the
difficulty fixed in the preregistration has to be revised.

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

## Running with the real model (Linux or WSL2, NVIDIA GPU)

In WSL2, clone the repository inside the Linux file system rather than using the Windows
folder: the virtual environments of the two systems would otherwise share one `.venv`.

```
uv sync --locked --extra textworld --extra model
uv run pytest tests/test_hf_model.py
uv run python -m evals.run check-model --model hf
```

`check-model` loads Qwen2.5-3B-Instruct in 4-bit NF4, prints one raw completion, plays three
games of the stub environment and reports speed and peak GPU memory. It writes no artifact
and is not part of any experiment. The first run downloads the weights.

If it stops with "no CUDA device", the NVIDIA driver on the host is older than the CUDA
version the locked `torch` build needs; update the driver.

Experiments use `--model hf` in the `run` command shown above.

## Looking at one game

```
uv run python -m evals.run trace --env stub --seed 2 --model hf
uv run python -m evals.run trace --env textworld --family CAL-1 --seed 900001 \
    --session S1 S2 S3 --steps 25 --model hf
```

`trace` prints the prompts, the raw text of every model call, the commands and the
observations of one game, in each session listed. It writes no artifact and is not part of
any experiment. With the real engine it accepts only calibration families and design-time
seeds (900000-900999), so it can never show a game of a calibration or held-out run.

```
uv run python -m evals.run pilot --env textworld --family CAL-1 --seed 900100 --games 10 \
    --model hf
```

`pilot` plays several design-time games of a calibration family with the full budget, both
baselines, and prints one line per game and the number solved. It is for developing the
prompt and for seeing floor or ceiling before the long calibration. Its numbers are not
results and never set the retries or the token cap.

Experiments run on Linux (WSL2 on the maintainer's notebook), because TextWorld does not
support Windows. On Windows the harness runs with a stub environment and a stub model.
