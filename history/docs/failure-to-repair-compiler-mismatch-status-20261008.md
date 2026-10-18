# Prospective mismatch probe: execution status

The experiment now has complete request accounting. After readiness recovered,
the 25 remaining cells returned model responses; the eleven earlier consumed
cells were not repeated. Updated results and the research decision are in
`failure-to-repair-compiler-mismatch-results-20261008.md`. The outage narrative
below records the earlier interruption, not the current pending state.

## What was admitted

The v3 protocol uses three code micro-tasks: row normalization, iterative-solver
return contract, and floating-point centering. NumPy and SciPy are available in
the admitted PDE runtime; sklearn is not. The unrun v2 cohort and its artifacts
were retained. The replacement cohort corrected a dtype-task wording ambiguity
and an inaccurate public row-sum observation before any v3 request.

Local execution established three matched failures and three valid candidates.
Scoring distinguishes validated recovery, mismatch validity, AST preservation,
exact text preservation, harmful executable edits, and failed delivery. Six
states × two models × three arms give 36 frozen cells. The manifest hash is
`76c7b218a13d566878e3337dbcfd6bf397752b66448950a92c09bb148df5d96b`.

## Earlier service observations and consumed cells

The experiment explicitly used `http://47.114.62.223/v1` and the configured
environment credential. `GET /models` returned HTTP 200 and listed both frozen
model aliases. Previous successful Stokes experiments used this same endpoint,
credential source, and the deepseek-flash alias. This excludes a mistaken base
URL or an unlisted model alias as the observed problem; it does not identify
the upstream cause.

| Status | Cells |
|---|---:|
| Planned | 36 |
| Started and consumed | 11 |
| Recorded HTTP 502/503 failures | 10 |
| Interrupted started cell, response unknown | 1 |
| Unissued | 25 |
| Model responses available | 0 |

The runner was terminated after repeated provider failures. The interrupted
cell is scipy-return-005::matched:glm-flash:COMPILED; it is recorded as
transport-unknown and must not be replayed. Four separate, single-attempt
stream-readiness probes (glm-flash, deepseek-flash, deepseek, glm) also returned
HTTP 502/503. These probes are troubleshooting requests, not experimental cells.

All 36 cells remained in the manifest during interruption. Subsequently, fresh
streaming and non-streaming probes returned READY for both frozen models;
only the 25 previously unissued cells were run. Issued failures remain in the
planned denominator. `resume_exit.json` records complete execution and primary
analysis, and `unissued_cells.json` is now empty. Provider failures remain
unobserved behavioral outcomes, rather than evidence of prior harm or benefit.

## Interpretation boundary

This remains a small micro-task study with experimenter-supplied applicability
gates, explicitly labelled mismatched RAW material, one request per cell, and no
generation-time execution tools. Even a complete positive result would identify
response behavior under supplied gate/preserve instructions, rather than an
autonomous learned compiler or general PDE transfer. The completed cohort
observes code preservation without an observed numerical or harmful-edit
advantage after a separately labelled format-extraction replay.

Artifacts: `artifacts/failure-repair-mismatch-probe-20261008-v3/` contains the
frozen manifest, states, exact requests, local acceptance traces, run and start
records, interruption audit, provider checks, campaign_status.json, and
unissued_cells.json. No credentials are archived.
