# Reproducing the compact prior-material paper

The canonical manuscript is `paper/prior_material_analysis.md`. The previous
7,339-word draft is retained as `paper/prior_material_analysis_legacy_20261007.md`.
The supplement keeps the broader development sequence. Run commands from the
repository root.

## Zero-call reconstruction

Regenerate the treatment-dependent validity audit from the frozen scored records:

```sh
python paper/analysis/analyze_prior_validity_selection.py
```

It verifies 16 request payloads and nine saved prediction hashes, reports four
validity partitions, and separates common-valid quality from planned-request
loss under explicit shared failure costs. It does not rescore, fit, execute
candidates, or contact a model. The output is
`paper/analysis/results/prior_validity_selection.json`. Its constructed
counterexample is not a model experiment; targeted checks are:

```sh
python -m unittest discover -s paper/analysis -p 'test_prior_validity_selection.py'
```

Then reconstruct the paper evidence:

```sh
python paper/analysis/reconstruct_paper_evidence.py
```

The command uses only the saved analyses and raw manifests. It performs zero
model calls, zero fits, and zero candidate execution. It checks:

| Main result | Frozen evidence | Planned requests |
|---|---|---:|
| Table 1: multi-target transfer | `paper/analysis/results/prior_tabular_transfer_raw/analysis.json` | 864 |
| Table 2: mapping × formula factorial | `paper/analysis/results/prior_information_factorial_analysis.json` | 96 |
| Table 3: closed-menu field ablation | `paper/analysis/results/prior_field_ablation_arm_summary.csv` | 320 |
| Table 4: open-prior fit | `paper/analysis/results/open_prior_fit_inference.json` | 352 |
| Table 5: revision destinations | `paper/analysis/results/prior_target_identifiability_analysis.json` | 288 |
| Table 6: continuous scientific replication | `paper/analysis/results/prior_real_science_replication_raw/analysis.json` | 16 |

The reconstruction also checks the 144-call hidden-prior manifest, all four
cohort source hashes, the 43 length-terminated target-identifiability replies,
the 56 extraction changes, the GLM inverse acceptance decomposition, and the
480-cell supplementary condition-transfer summary, the 576-cell multi-library
stress-test manifest and parser-replay boundary, the validity-selection audit
and its frozen source hashes, and the 16-reference
citation closure. It writes
`paper/analysis/results/paper_evidence_manifest.json` with the manuscript hash,
selectors, planned denominators, and source hashes.

The zero-call uncertainty and figure pass is:

The methodological release check is also zero-call:

```sh
python paper/analysis/check_prior_utility_audit.py
```

It verifies the three Prior Utility Audit gates, their matched controls, the
six reconstructed main tables, and the bounded claim ledger entry.

The prospective independent-task contract is documented in Supplement S1.1--S1.2.
It specifies independent task-pair units, outcome-blind sizing, the
abstraction-by-condition interaction, and the common-valid stopping rule. It is
not part of the current endpoint evidence. The claim ledger and literature
evidence matrix are `docs/prior-material-analysis-paper-claim-ledger.md` and
`docs/prior-material-literature-evidence-matrix.md`.

```sh
python paper/analysis/compute_prior_uncertainty.py
```

It reads only the frozen arm totals, writes
`paper/analysis/results/prior_uncertainty_summary.csv`, and regenerates the two
main-paper SVGs under `paper/figures/`. The reported intervals are descriptive
95% Wilson arm intervals and Newcombe difference intervals; they are not pooled
population effects or significance tests.

The task-level sensitivity pass for the primary transfer is also zero-call:

```sh
python paper/analysis/analyze_tabular_task_sensitivity.py
```

It resamples the twelve frozen target datasets, writes
`paper/analysis/results/prior_tabular_task_sensitivity.json`, and reports
descriptive bootstrap and leave-one-target-out summaries. It performs no model
calls, fitting, or candidate execution.

The successful field-ablation recovery is in
`prior_field_ablation_raw_westlake_20261004/`. The earlier 401 `Invalid token`
attempt in `prior_field_ablation_raw/` is retained as an authentication
failure and is not pooled with model decisions. Do not rerun the stopped or
historical model-call scripts during reconstruction.

## PDE screen audit

The completed 56-request screen and its original endpoint are under
`artifacts/pde-prior-cross-family-screen-20261007/`. The separate audit makes
zero model calls and performs no candidate execution or rescoring. Use a fresh
output directory because completed audits are not overwritten:

```sh
../.cache/egab-pde-runtime/env/bin/python \
paper/analysis/audit_prior_pde_screen.py \
--search-root artifacts/pde-prior-cross-family-screen-20261007 \
--output-root artifacts/pde-prior-cross-family-audit-reproduction
```

`trace_prior_pde_stokes.py` and `probe_prior_pde_stokes_backend.py` are separate
post-hoc program diagnostics. Each executes two saved/intervened programs in
the admitted isolated runtime, uses no model calls or reference scoring, and
requires its own fresh output root. Their existing outputs, original endpoint
records, and claim boundaries are documented in
`docs/prior-pde-cross-family-screen-result-20261007.md`. The main reconstruction
checks the saved summaries and prediction artifacts without executing them.

## Rendering

Install the pinned renderer dependencies in an isolated environment:

```sh
python -m pip install -r paper/requirements-render.txt
```

The workspace's existing pure-dependency invocation is:

```sh
PYTHONPATH=../.cache/egab-paper-render-pure-deps \
../.cache/deepscientist-full-tools-v2.1.16/linux-x64/python/science/bin/python \
paper/render_manuscript.py
```

Render the supplement separately:

```sh
PYTHONPATH=../.cache/egab-paper-render-pure-deps \
../.cache/deepscientist-full-tools-v2.1.16/linux-x64/python/science/bin/python \
paper/render_manuscript.py --supplement
```

The renderer writes HTML/PDF and a manifest under `paper/build/`. The manifest
records source, dependency, figure, HTML and PDF hashes, page count, and
printable-area overflow. A valid render has `content_overflow_count: 0`.
The compact manuscript is designed for approximately 10–12 A4 pages; the
historical supplement is intentionally longer.

## Historical utility figure

The supplement's standalone utility-transfer figure can be regenerated without
calls or fitting:

```sh
python paper/analysis/reconstruct_paper_evidence.py --figure
```

This reads frozen predictions in `prior_utility_transfer_raw/` and writes
`paper/figures/prior_utility_transfer.{svg,pdf,png}`. The figure belongs to the
supplement and is not used as evidence for Tables 1–4.

## Interpretation boundaries

The transfer cohort, four diagnostic cohorts, and supplementary condition-transfer cohort are distinct studies. Request counts are
planned denominators; invalid, empty, length-terminated, extraction-changed,
and transport-unknown records are not silently converted to correct or zero.
Separate generations are not within-run transitions. The field ablation's
`boundary`, `check`, and `full` arms are cumulative bundles; no host-executed
check is observed. GLM-Flash's all-correct ablation cells are finite ceilings,
not capability ceilings. The report and acceptance contrasts include candidate
state and delivery differences, so they do not identify internal anchoring,
trust, attention, or a causal single-field effect.

The evidence supports a task-local decision-boundary fit hypothesis. It does
not validate a universal structured brief, an autonomous EGAB system, or a
cost-optimal prior selector. Broader EEG, sensor, search, and scientific
repair studies remain indexed in the supplement and claim ledger; they are not
pooled with the compact main results. The supplementary multi-library stress
test is likewise a parser/output-budget sensitivity audit, not a coding-task
treatment effect.
