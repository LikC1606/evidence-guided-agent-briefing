# Analysis Artifacts

These outputs are non-confirmatory analyses for the prior-material paper.
The current compact manuscript is `paper/prior_material_analysis.md`, with
`paper/prior_material_supplement.md` and `paper/REPRODUCING.md`. Its five tables
and standalone figure are reconstructed by
`paper/analysis/reconstruct_paper_evidence.py`; exact selectors and hashes are
in `paper_evidence_manifest.json`, and seed-wise values are in
`paper_utility_figure_data.csv`. `submission_readiness_audit.md` describes the
current package. Other reports below retain the development history.

`literature_analysis.md` summarizes the coded evidence matrix;
`benchmark_reanalysis.md` reads the frozen EGAB aggregate;
`task_heterogeneity.md` decomposes frozen DS-1000 per-task outcomes;
`factorial_contrasts.csv` separates content and feedback contrasts;
`prior_component_analysis.md` audits v1/v2 material components;
`mechanism_simulation.md` reports a synthetic sensitivity model.
`real_agent_pilot.md` reports the exploratory DeepSeek/GLM-Flash DS-1000 pilot;
the `real_agent_pilot_*.csv` files provide arm, contrast, and task-level tables.
`stage2_mismatched_pilot.md` reports the outcome-blind 16-task matched versus
mismatched-prior study; `stage2_mismatched_*.csv` provide its summaries, and
`stage2_raw/` preserves the two-model JSONL run records.
`stage2_replicates.md` summarizes the same-cohort repeat; the
`stage2_replicates_*.csv` files report replicate contrasts and task-level
directional stability, while `stage3_raw/` preserves the repeat JSONL records.
