# Real scientific prior replication protocol

**Version:** v0.1
**Freeze date:** 2026-10-07
**Purpose:** replicate the continuous-endpoint prior comparison on an
independent set of initial agent generations without changing the task data,
split, evaluator, or material text.

## Question

Does a domain-method brief improve a generated scientific predictor after the
same initial candidate and public validation feedback are supplied to matched
revision branches? The estimand is local to the fixed Matbench-derived
bulk-modulus task. It is not a claim about ScienceAgentBench, materials science
in general, or autonomous research.

## Frozen task and material

Use the already frozen and hash-checked assets from
`prior_real_science_deepseek_raw/`: 1,500 training structures, 256 public
validation structures, and 512 final structures from the Matbench
`log10(K_VRH)` source. Query labels, source indices, and the source archive are
unavailable to the model. The evaluator and subprocess limits are unchanged.

The three optional-material arms are exactly the existing text:

- **N:** no optional material;
- **B:** the original bulk-modulus background paragraph from the ScienceAgentBench
  instance-3 annotation;
- **M:** B plus the original feature paragraph.

No text is rewritten after inspecting a response. The B/M paragraphs contain no
current labels, test values, evaluator code, or hidden answers.

## Design

Use `deepseek-flash` in normal mode at `http://47.114.62.223/v1`, temperature
0.6, `max_tokens=8192`, one request per cell, and at most two concurrent
requests. Four independent initial N generations are made (draws 0--3). Each
initial program is then copied verbatim into three revision branches N/B/M;
each branch receives the same initial code and public execution feedback for
that draw. All twelve revision cells are run, including a branch whose initial
program failed to execute. No response retry, model switch, output expansion,
or hidden-score selection is permitted.

Before model calls, execute one deterministic reference predictor using the
same domain information named by M (Magpie composition descriptors,
stoichiometry, density, volume-per-atom, and element count with a fixed random
forest). This reference is an information-control artifact, not an agent arm;
its public and final scores are reported separately and never used to choose a
model branch.

## Primary endpoints

For every cell retain planned-denominator delivery, execution validity,
RandomForest use, public MAE/RMSE, final MAE/RMSE, runtime, and reported token
usage. The primary contrasts are paired M−N and B−N final MAE among draws where
both predictors are valid, together with the delivery difference over all four
draws. Lower MAE is better. A missing or invalid predictor has no imputed
numerical score.

Report each draw separately, then the finite common-valid subset. The four
initial generations are repeated stochastic draws of one task, not independent
scientific problems; do not pool them as independent observations or conduct a
significance test. The deterministic reference is not evidence that the model
used the brief.

## Stop and interpretation rules

If all four initial candidates fail to deliver, stop after the initial screen
and record the unrun revisions. Otherwise run all twelve revisions. A positive
M−N contrast is evidence for a local generated-pipeline outcome only when the
paired programs are both valid; a delivery-only gain is reported separately.
Feature counts, model hyperparameters, and implementation changes remain part
of the generated-pipeline endpoint. They do not identify a single descriptor
or causal mechanism.

## Artifacts

Runner: `paper/analysis/run_prior_real_science_replication.py`.

Raw outputs: `paper/analysis/results/prior_real_science_replication_raw/`.

The protocol, manifests, source hashes, raw responses, generated programs,
predictions, and zero-call analysis are retained together. This cohort may be
used as a replication section only if all planned cells and provenance checks
complete; otherwise it remains a registered incomplete screen.
