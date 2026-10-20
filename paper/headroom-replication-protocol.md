# Weak-Headroom Replication Protocol (frozen copy)

Committed copy of the run directory's `PROTOCOL.md` (sha256 `afae4f286212d3c7918d962d5023d772a4e67c13bb8cc8c97351cf6601c3abdd`), written before the batch started; only this header is added.

# Weak-Headroom Replication Protocol (2026-10-20)

This replication tests one question only: **does the weak-level gain of the compact
presentation over an empty bank reproduce across independent episodes?**

It is not a new experiment on new tasks, and it does not substitute for the target
expansion that the 20261020 result says is needed for statistical power.

## What is reused

- The 12 targets, byte-identical: `targets.json` records the sha256 of the original
  `experiment.json` and copies its target list verbatim.
- The operation bank, empty baseline bank and training demonstrations: `bank.json`,
  `empty_bank.json` and `examples.json` have the same sha256 as the original inputs.
- The host logic: `host.py` is the original runner plus a `--repeat` argument; the
  episode folder, identity check and result record carry the repeat index. No other
  behaviour changes.
- The repository: pinned at `d034c1a` (current `main`). `git diff f41835d d034c1a`
  touches only `paper/`, `tests/` and `pyproject.toml`; no runtime script differs.
- The request path: the local proxy at `http://127.0.0.1:18181/v1` with
  `deepseek-flash`, thinking enabled, reasoning effort `low`, temperature 0,
  32768 output tokens, 250 calls / 2M tokens / 5400 s per episode.
  `reliable_responses.py` is pinned as a local file this time; it is byte-identical
  to the shared copy the original transport loaded.

## Design

- Level: `weak` only — receipts-only history, no training demonstration.
- Arms: `baseline` (empty bank), `raw` (same source item, raw format), `egab`
  (same source item, compact format).
- Repeats: three independent episodes per (target, arm) cell. Fresh JVM per
  episode, no shared state, no restarts.
- 12 targets x 3 arms x 3 repeats = **108 episodes**.
- Execution order: shuffled with seed `20261021` before any run, 8 processes.

Repeats estimate provider nondeterminism and stability. They do not add targets.

## Outcomes (pre-registered)

- **Primary**: per target, the sum of the three repeats' best native scores. Paired
  egab-minus-baseline differences over the 12 targets, exact two-sided sign-flip
  test (zeros contribute no sign).
- **Secondary**: the same test for egab minus raw; target success where a target
  succeeds if at least two of its three repeats succeed (McNemar); episode-level
  success rates and win/tie/loss counts over the 36 episodes per arm (descriptive).
- **Sensitivity**: drop every target in which any episode of either arm ended on a
  per-request length stop, then rerun primary and secondary.
- **Length stops**: counted as ordinary failures in the primary analysis, as in the
  replicated protocol. The split into "reasoning exhaustion" and "visible
  repetition" is a descriptive, post-hoc classification and is reported separately.

## Exclusions and missing data

Only infrastructure errors are excluded. A target enters the primary test only when
all three repeats are present and usable in both arms; the dropped targets and the
reason are printed. Nothing is rerun or replaced.

## Decision rule

- `replicated`: primary p <= 0.05, mean gain > 0, and no target whose three-repeat
  best-score sum is below baseline's.
- `consistent_but_underpowered`: 0.05 < p <= 0.10, mean gain > 0, and at most one
  such target.
- `not_replicated`: otherwise.

No unlisted analysis changes this verdict; anything else is labelled exploratory.

## Power limitation, stated before the run

With 12 targets the exact sign-flip test has a floor. If k target-level differences
are nonzero and all point the same way, the two-sided p is `2 / 2**k`. Reaching
p <= 0.05 needs **k >= 6**. A replication that separates only four targets cannot
cross 0.05 no matter how many repeats are run. This protocol therefore reports k
and the floor explicitly; a positive but underpowered result triggers the planned
target expansion (new variations in the three signal task types), not more repeats.

## Integrity checks

Emitted by `summarize.py` before any outcome is read:

- all code and input pins match; every episode records the same experiment and
  runner sha256; the worktree HEAD equals the pin;
- every response reports `deepseek-flash`;
- `weak` episodes carry no demonstration;
- baseline selects no experience item, and raw/egab select the same item in every
  (target, repeat);
- usage completeness and reasoning-token coverage;
- share of model requests carrying the experience brief, per arm.

## Non-goals

New targets, a second model, the `mid`/`strong` levels, aggregate cost claims, and
any change to the 20261020 result or its frozen files.
