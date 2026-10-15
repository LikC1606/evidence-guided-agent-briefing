# Manuscript Completion and Submission Readiness Audit

Date: 2026-10-07. Canonical sources are
`paper/prior_material_analysis.md` and `paper/prior_material_supplement.md`.
This snapshot supersedes the earlier five-table, eleven-page audit.

## Current manuscript

The compact main manuscript contains six evidence tables, two figures, a
179-word abstract, and 15 numbered references. The supplement retains the
broader development sequence, stopped cohorts, delivery audits, and the
multi-library interface-sensitivity stress test. The main text is organized
around a stage-specific audit protocol and the bounded criterion that a useful
prior must identify a prior gap, change an auditable decision, and retain an
endpoint contrast after common-valid delivery.

EEG assets are retained as historical admission and delivery diagnostics only.
The available agent records do not provide a completed, independently scored
multi-arm scientific endpoint, so EEG is not counted in the main estimand or
described as a completed cross-task validation.

## Verification

`python paper/analysis/reconstruct_paper_evidence.py` passed:

- six main tables and their frozen numeric selectors;
- 15-reference citation closure;
- the 144-call hidden-prior manifest;
- the 480-cell condition-transfer summary;
- the 576-cell stress-test manifest and parser-replay boundary;
- the 16-call continuous-endpoint replication;
- zero model calls, fits, candidate execution, response repair, or primary
  numerical changes.

The evidence manifest is
`paper/analysis/results/paper_evidence_manifest.json`.
The current rendered main PDF has 18 pages and the supplement has 30 pages.
Both render manifests report `content_overflow_count: 0`. The authoritative
outputs are `paper/build/prior_material_analysis.pdf`,
`paper/build/prior_material_supplement.pdf`, and their corresponding HTML and
render manifests. A full manual visual inspection is not claimed; the current
check is automated printable-area and targeted-text validation.

## Current rendering

The main PDF has 18 pages and the supplement 30, both with zero detected
printable-area overflow. Extracted main-PDF text contains the new decision
chain, EEG design/result, 2.00%/0.39% contrast, conclusion, and references.
This round uses automated overflow and targeted text checks, without a new
manual visual audit of every page.

Current outputs are `paper/build/prior_material_analysis.pdf`,
`paper/build/prior_material_supplement.pdf`, and their HTML and render
manifests. The old `paper/build/pdf_layout_audit.json` belongs to an earlier
render and is not evidence for this snapshot. Local commands are documented
in `paper/REPRODUCING.md`.

## Scientific boundary

The package is complete as a reviewable diagnostic paper and reproducibility
artifact. It is not evidence of universal structured-brief efficacy or a
general autonomous-agent improvement. The single Matbench-derived scientific
task has only one common-valid paired revision draw, and the supplementary
condition-transfer result shows that its positive correctness contrasts are
fully explained by delivery differences. The stress test demonstrates that
parser and output-budget controls can reverse nominal contrasts. A general
EGAB efficacy claim still requires multiple independent scientific task
families, matched adaptive arms, executed checks, sealed traces, and
independent endpoint scoring.

The zero-call reconstruction and rendering commands are documented in
`paper/REPRODUCING.md`. The current claim ledger is
`docs/prior-material-analysis-paper-claim-ledger.md`; claims C48--C57 record
the supplementary and synthesis boundaries.
