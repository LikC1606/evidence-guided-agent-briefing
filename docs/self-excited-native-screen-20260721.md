# Self-Excited Oscillator Native Screen

Date: 2026-07-21

## Decision

`self_excited_oscillator` passes the treatment-blind task-suitability screen for
both AutoResearch and DeepScientist, but it is **not admitted to an EGAB
treatment arm**. The frozen task-start factor prior is `abstain`: only
`F_LINEAR_RATE` is informative, while the remaining mechanism probabilities do
not pass the non-neutral calibration gate. This is a task-admission result, not
evidence of EGAB efficacy.

## Frozen Conditions

- Task contract: `D:\My work\egab_runs\unseen_mechanism_suite_v1_20260718\tasks\self_excited_oscillator\prior_task_contract.json`
- Source package: `D:\My work\egab_runs\unseen_mechanism_suite_v1_20260718\source_packages_v3\self_excited_oscillator`
- Task-start prior: `D:\My work\egab_runs\unseen_mechanism_suite_v1_20260718\source_packages_v3\self_excited_oscillator\literature_task_start_prior.json`
- Admission compiler: `D:\My work\egab_runs\unseen_mechanism_suite_v1_20260718\compiler_v3\self_excited_oscillator`
- Owner evaluator SHA-256: `49ef75c0f6f11b34ba366d6878d242480bc34a98cad9db0e13f968b4721aec48`
- Baseline owner `mean_nmse`: `4.344306988408577`

Both native screens mounted an empty control packet and allowed one open
proposal-and-execution round. No literature source, sibling arm, hidden label,
or endpoint result was visible during route generation.

## Results

| Framework | Public `mean_nmse` | Owner `mean_nmse` | Solved | Protocol |
|---|---:|---:|---:|---|
| Baseline | `10.095867577516849` | `4.344306988408577` | 1/2 | Frozen generic quadratic fit |
| AutoResearch NATIVE | `2.7341247779239803e-28` | `5.161728226101643e-29` | 2/2 | Passed |
| DeepScientist NATIVE | `2.7341247779239803e-28` | `5.161728226101643e-29` | 2/2 | Passed |

Both agents independently produced the same sparse odd-polynomial structure:

```text
rate_x = 10*y + 3.33333333333332*x - 3.33333333333332*x**3
rate_y = -0.1*x
```

This demonstrates large native headroom and fast task convergence. It does not
demonstrate that a literature prior caused the improvement.

## Reproducibility Paths

- AutoResearch native round: `D:\My work\egab_runs\self_excited_native_screen_v1_20260721\autoresearch_r1`
- DeepScientist native round: `D:\My work\egab_runs\self_excited_native_screen_v1_20260721\deepscientist_r1`
- AutoResearch report: `autoresearch_r1\native_report.json`
- DeepScientist report: `deepscientist_r1\native_report.json`
- Owner endpoint metrics are stored under each run's `owner_endpoint\metrics.json`.

## Interpretation

The task itself is suitable for multi-round scientific equation discovery: the
native agent can identify an open compositional mechanism quickly and still
has measurable baseline headroom. The bottleneck is prior calibration, not
agent execution. Adding a source that explicitly names the canonical oscillator
would violate the current leakage policy and is not an admissible repair.

Next route: retain this task as a native/headroom canary and screen a different
held-out mechanism task whose frozen source corpus supplies at least two
non-neutral, action-separating factors before launching any treatment arm.
