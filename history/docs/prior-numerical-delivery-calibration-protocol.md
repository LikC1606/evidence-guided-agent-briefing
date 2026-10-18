# Numerical program delivery calibration

2026-10-06. Separate interface development check, fixed before requests. Neither
the closed 20-call EEG campaign nor its budgets/decisions are changed.

Two independent requests, one each to deepseek-flash and glm-flash, use
http://47.114.62.223/v1, temperature .6, max_tokens32768, normal mode and a
480-second HTTP timeout. Make one attempt per model, run both, never expand
or retry. Save intent, complete response, usage, returned alias, code and result.

Use exactly the same task-neutral numerical task: implement a fully specified
centered ridge predictor with repetition averaging and alpha3.0. Arrays contain
stimulus, repetition and feature axes, with arbitrary feature dimensions and
source query repetition counts. Inputs are synthetic and have no real scientific
labels, optional materials, source performance claims or scientific outcome
selection. Check a normal case and a constant-source degenerate case against
the specified NumPy solve, shape and finite values in a fresh subprocess.

Use the existing static numerical import/action gate (not OS isolation), one
CPU thread, 30 CPU seconds, 45 wall seconds and 4 GiB per program. Passing means
a stop-terminated reply, extracted executable program and both numerical checks
passing. Report auxiliary reasoning and its token count; neither is a gate.
Retain unknown transport and absent usage rather than treating them as zero.

For a subsequent new scientific cohort, choose deepseek-flash if it passes,
otherwise glm-flash if it passes, otherwise select neither. This is an interface
check, not evidence that a harder task will deliver or a causal model comparison.
Common settings must be frozen across the scientific material conditions, and
scientific execution failures must still be retained. Two checks do not estimate
general code-delivery reliability. Scientific task outcomes cannot choose the
service setting, its budget or a favorable cohort.

Artifacts: paper/analysis/results/prior_numerical_delivery_calibration_raw/.
Runner: paper/analysis/calibrate_prior_numerical_delivery.py.
