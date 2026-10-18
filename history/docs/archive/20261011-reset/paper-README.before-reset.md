# When Does Prior Material Help an Agent?

This directory contains the compact, anonymized manuscript and its zero-call
evidence reconstruction. The paper studies when supplied prior material changes
a task-relevant decision, and separates target agreement, implementation
realization, delivery, recovery, and endpoint utility.

## Submission files

- `prior_material_analysis.md` — canonical manuscript.
- `prior_material_supplement.md` — supplementary cohorts and audit details.
- `REPRODUCING.md` — exact reconstruction and rendering commands.
- `../docs/prior-utility-audit-protocol.md` and
  `analysis/check_prior_utility_audit.py` — the zero-call PUA protocol and
  release check.
- `submission_manifest.json` — release file hashes and validation status.
- `../docs/prior-material-analysis-paper-claim-ledger.md` — claim-to-evidence
  ledger for the main manuscript.
- `../docs/prior-material-literature-evidence-matrix.md` — related-work evidence
  matrix with direct-agent versus adjacent-human boundaries.
- `analysis/reconstruct_paper_evidence.py` — zero-call evidence audit.
- `analysis/compute_prior_uncertainty.py` — descriptive interval and figure pass.
- `analysis/analyze_prior_validity_selection.py` — treatment-dependent validity
  partitions and planned-request operational-loss sensitivity; saved endpoints
  only, with no new model calls or candidate execution.
- `figures/` — source figures referenced by the manuscript.

The separate PDEAgent-Bench-derived screen completed 56 requests across seven
cases and four families. Its planned-loss advantage is dominated by validity
recovery; a post-hoc single-setting backend repair reproduces the strongest
recovered field. See Supplement S5.10 and
`../docs/prior-pde-cross-family-screen-result-20261007.md`. Original endpoints,
accounting, and program diagnostics are retained separately under `artifacts/`.
This does not establish a general numerical-method or EGAB advantage.

The manuscript uses no author, institution, or service-account identifiers.
The main evidence is frozen in `analysis/results/` and the associated raw
manifests. Reconstruction reads those files and makes no model calls, candidate
execution, refitting, or network request.

## Evidence boundary

The paper reports one multi-target source-to-target transfer cohort, four
authored diagnostic cohorts, one supplementary condition-transfer cohort, and
one registration-ready Matbench-derived
continuous-endpoint replication. They are separate studies;
their proportions are not pooled into a single treatment effect. Invalid,
empty, length-terminated, extraction-changed, and transport-unknown records
remain in planned denominators. Common-valid quality is a descriptive survivor
contrast; planned-request operational loss uses a declared failure cost.
Pre-specifying a validity rule does not remove treatment-dependent selection.

The evidence supports a finite-corpus policy-transfer result and a task-local
decision-boundary fit hypothesis. It does not establish a universal
structured-brief advantage, an internal anchoring mechanism, or general
autonomous-agent improvement. The claim ledger and literature evidence matrix
are in `../docs/`.

The supplement's S1.1--S1.2 sections define the prospective independent-task
contract, task-pair sizing unit, common-valid stopping rule, and the
`utility-unresolved` outcome. These sections are design requirements only; they
do not add endpoint results to the current paper.

Supplement S1.3 audits the existing four-draw revision records, shows their
different valid memberships despite equal delivery rates, and supplies a
constructed selection witness explicitly separated from model results. Its
small policy-loss contrasts are retrospective descriptive accounting, not new
scientific replication or a causal method-selection effect.

## Data and ethics statement

The experiments use authored prompts, synthetic diagnostic conventions, and a
publicly documented Matbench-derived task. No human-subject data, private user
content, or personal identifiers are used. Model-service responses are retained
only as research artifacts needed to audit the reported endpoint classes. The
paper treats delivery failures and competing reports as evidence boundaries,
not as evidence about hidden model cognition.
