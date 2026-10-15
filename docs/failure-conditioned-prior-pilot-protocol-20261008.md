# Failure-conditioned, actionable, verifiable prior: pilot protocol

## Purpose

The completed vectorization run was a routine-task negative control: its
adaptive updater saw no materially new evidence and produced no measurable
endpoint difference. The earlier repair studies also mixed knowledge effects
with retrospective case selection and output delivery failures. This pilot
tests a narrower mechanism under a prospectively frozen cohort:

> A prior is useful when it maps an observable failure signature to a concrete,
> verifiable, reversible action that matches the current failure state.

The pilot is a development gate for a later confirmatory cohort. It is not an
EGAB efficacy claim and will not be pooled with Stage 8, API-boundary repair,
prior-diagnosis, or vectorization results.

## Frozen cohort

The six tasks in `artifacts/failure-conditioned-prior-pilot-20261008/tasks.json`
are synthetic but executable micro-tasks. They were selected before model calls
and cover two shape failures, one dtype failure, two return-contract failures,
and one metric-semantics failure. Every task has:

1. a visible task contract;
2. a deliberately faulty starter implementation;
3. a public failure signature obtained from that starter;
4. an independently written gold repair;
5. a verifier that checks the task contract and the numerical/interface result.

The starter and gold programs are authored before treatment calls. The verifier
does not inspect model output to select tasks, and no hidden answer, model
response, or endpoint result enters the prior text. The local audit must report
six failed starters and six repaired programs before any model call.

## Interventions

Each task is crossed with four prior conditions:

| Condition | Content | Mechanism tested |
|---|---|---|
| `no_prior` | no external material | native diagnosis and repair |
| `descriptive` | the same public fact about the failure, without a prescribed action | information/reminder without policy |
| `matched_actionable` | a conditional action tied to that task's public signature, plus a verification step | failure-conditioned actionable prior |
| `stale_actionable` | an equally concrete action imported from a different failure state | mismatch and negative transfer |

The matched and stale materials are intentionally short. They do not include a
reference program, hidden tests, expected score, or an instruction to copy a
specific output. The action is a hypothesis about the next operation; the
verifier remains independent. All arms receive identical task text, starter
code, public failure signature, model, temperature, token ceiling, and repair
budget.

## Execution plan

The pilot has 6 tasks × 4 prior conditions × 2 models = 48 cells. One initial
repair and one public-verification repair are requested per cell, so the planned
budget is 96 model calls. The first response receives the task, starter, and
prior. The second response receives only the fixed public verifier output and is
asked to return a complete revised program. The verifier output is generated
locally and is byte-identical across arms for a task. No adaptive prior update is
performed during the pilot.

The schedule, payload templates, source hashes, and call count must be frozen
before the first request. A started request with no recorded response consumes
its cell; it is not silently retried. Transport, length, format, and semantic
failure are separate outcomes. A response that contains the right idea but is
not a complete executable program remains a delivery failure in the primary
endpoint and is reported in a secondary mechanism audit.

Provider settings, if the pilot passes its local gate, are the existing Westlake
aliases (`deepseek-flash` and `glm-flash`), temperature 0.6, 8,192-token
ceiling, one attempt per call, and the current transport timeout. Credentials
are read only from the environment. No provider request is made by the
materialization script.

## Endpoints

The primary endpoint is **two-round recovery success**: the final returned
program passes the independent verifier within the fixed budget. The primary
analysis is the paired task-level difference between `matched_actionable` and
`no_prior`, with `stale_actionable` as the prespecified harm control.

Secondary endpoints are first-round repair success, calls to recovery, invalid
or empty delivery rate, verifier-passing programs that retain the faulty
operation, and contradiction-to-pivot latency on the second round. Report all
planned cells and denominator changes; do not condition the primary estimate on
successful parsing or transport.

The pilot gate for a confirmatory study is operational rather than statistical:

- all six starter failures and gold repairs pass the local audit;
- at least two task families show a matched-versus-no-prior separation in the
  pilot's paired outcomes;
- stale actionable material produces a measurable harm or extra-repair cost on
  at least one family without improving all families;
- no arm's apparent advantage is explained entirely by length, format, or
  transport failures.

If the gate fails, retain the result as a null or design diagnostic and revise
the task family before collecting more repeats. If it passes, preregister a new
confirmatory cohort with held-out tasks from the same four families and no pilot
task reuse.

## Validity and contamination audit

The materialization command is:

```bash
python scripts/build_failure_conditioned_prior_pilot.py
```

It writes the task catalog, randomized manifest, and `local_audit.json` under
`artifacts/failure-conditioned-prior-pilot-20261008/`. The audit checks that
each faulty starter fails, each gold repair passes, all programs parse, and no
descriptive prior contains answer/endpoint markers. The artifact hash is
recorded in the manifest before any model execution. The pilot must be stopped
if any source file, task hash, manifest cell, public probe, or verifier changes.

This cohort is deliberately finite and local. A positive result would identify
an actionable recovery regime, not establish general EGAB benefit. A null result
would show that even explicitly matched and verifiable actions do not reliably
improve these failure states under the tested budget. A stale-prior harm result
would provide the strongest direct evidence for treating prior fit as a first
class design variable.
