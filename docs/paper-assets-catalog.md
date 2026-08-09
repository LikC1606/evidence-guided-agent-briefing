# Paper Assets Catalog

This catalog fixes the paper-facing figures and tables for the current EGAB draft. It is intentionally conservative: figures and tables should support the claim that EGAB can improve early search efficiency and process controllability under matched budgets, not that it universally improves final endpoint scores.

## Claim Boundary

- Writing guardrail: [paper-story-lock.md](paper-story-lock.md) is the source of truth for the paper thesis, contribution boundary, unsupported claims, and DeepScientist direct/proxy wording.
- Isolation guardrail: [artifact-isolation-contract.md](artifact-isolation-contract.md) is the source of truth for arm mounts, read-order expectations, pre-run checks, post-run audits, and exclusion rules.
- Task-identity guardrail: [deepscientist-task-family-mapping.md](deepscientist-task-family-mapping.md) is the source of truth for DeepScientist direct/proxy/unavailable labels and proxy caption wording.
- Table guardrail: [warm-start-table-templates.md](warm-start-table-templates.md) is the source of truth for target-lock, warm-start summary, mechanism, paired-delta, and valid-run curation table shapes.
- Target-lock guardrail: [target-lock-pre-registration.md](target-lock-pre-registration.md) is the source of truth for frozen threshold, metric direction, target rule, and censoring behavior.
- Artifact-bundle guardrail: [gpu-ready-artifact-manifests.md](gpu-ready-artifact-manifests.md) is the source of truth for pre-run task bundles, required files, manifest fields, and GPU handoff criteria.
- Analysis guardrail: [no-gpu-analysis-dry-run.md](no-gpu-analysis-dry-run.md) is the source of truth for mock analysis inputs, existing CLI chain, and dry-run success criteria.
- Reviewer-defense guardrail: [reviewer-defense-and-gpu-handoff.md](reviewer-defense-and-gpu-handoff.md) is the source of truth for reviewer objections, go/no-go rules, matched GPU launch order, and post-run table filling.
- Claim ledger: [paper-claim-ledger.md](paper-claim-ledger.md) is the source of truth for supported, planned, proxy-only, and unsupported claims.
- Asset-smoke guardrail: [deepscientist-asset-status-and-smoke-plan.md](deepscientist-asset-status-and-smoke-plan.md) is the source of truth for current local direct/proxy/unavailable task status and smoke-fill actions.
- GPU budget guardrail: [gpu-run-budget-sheet.md](gpu-run-budget-sheet.md) is the source of truth for minimal/preferred/fallback run blocks, launch priority, and stop rules.
- Failure-writing guardrail: [failure-result-writing-templates.md](failure-result-writing-templates.md) is the source of truth for conservative wording when results are weak, mixed, censored, proxy-only, contaminated, or unavailable.
- Evidence surface: both process and endpoint evidence are available; process/search-efficiency evidence is the primary surface.
- Comparability verdict: the six-seed nanoGPT routefix v3 experiment remains the cleanest legacy-policy matched evidence; the pre-registered Yelp v3 study is the cleanest document-only structure-versus-prose result, but remains a single-task pilot and trails native search.
- Supported claim: EGAB operationalizes human/literature insight as an auditable pre-run prior and can improve early search trajectory under matched budgets.
- Unsupported claim: current evidence does not prove universal endpoint superiority or independent human validation.
- Escalation path: strengthen claims with more independent tasks and matched repeats, a frozen repeat-construction or blinded proxy-review audit, and a completed component ablation across the same blocks. Human review is optional.

## Main-Text Figures

| ID | Figure | Paper role | Source / build path | Status | Required caution |
|---|---|---|---|---|---|
| F1 | EGAB pipeline | Shows the method: evidence retrieval, reviewed memo, agent brief/policy, downstream agent, trace audit. | Create from method text in `docs/paper-draft.md`. | Needed | Do not imply EGAB is the downstream AI scientist. |
| F2 | Main nanoGPT search trajectory | Shows best-so-far validation bpb across five rounds for `NO_BRIEF`, `FREE_TEXT_BRIEF`, and `VERIFIED_POLICY_BRIEF_ROUTEFIX_V3`. | `<local-workspace>/autoresearch/paper_experiments/egab_three_arm_pilot_20260530T034844Z/03_analysis/routefix_v3_six_seed_stats/figures/trajectory_mean_se.png` | Existing | Present as early-budget search efficiency, not final dominance. |
| F3 | Paired delta with bootstrap CI | Shows paired uncertainty for V3 vs no-brief and free-text. | `<local-workspace>/autoresearch/paper_experiments/egab_three_arm_pilot_20260530T034844Z/03_analysis/routefix_v3_six_seed_stats/figures/paired_delta_bootstrap_ci.png` | Existing | State that some endpoint CIs cross zero. |
| F4 | Per-seed heterogeneity | Shows seed-level wins/losses for the main three-arm experiment. | `<local-workspace>/autoresearch/paper_experiments/egab_three_arm_pilot_20260530T034844Z/03_analysis/routefix_v3_six_seed_stats/figures/per_seed_best_delta.png` | Optional main / appendix | Use to explain heterogeneity, not as a headline result. |

## Main-Text Tables

| ID | Table | Paper role | Source | Placement | Required caution |
|---|---|---|---|---|---|
| T1 | Related-work comparison | Establishes the missing controlled prior-ablation interface. | `docs/paper-ready-related-work.md` | Main related work | Keep short; avoid broad survey-style sprawl. |
| T2 | Main three-arm nanoGPT summary | Headline matched experiment: means/medians for best@5, AUC-best@5, crash rate. | `docs/paper-draft.md` and routefix v3 summary artifact. | Main experiments | Use `val_bpb` lower-is-better labels. |
| T3 | Main paired deltas | Reports paired deltas, bootstrap intervals, and wins. | `<local-workspace>/autoresearch/paper_experiments/egab_three_arm_pilot_20260530T034844Z/03_analysis/routefix_v3_six_seed_stats/bootstrap_paired_summary.csv` | Main experiments | Avoid strong significance language. |
| T4 | DeepScientist task-family transfer summary | Reports Agent Failure Attribution, LLM Inference Acceleration, and AI Text Detection warm-start validation. | Planned from [warm-start-table-templates.md](warm-start-table-templates.md) and `docs/deepscientist-aisb-run-matrix.md`. | Main experiments after runs complete | Label all proxy scores as public-dev/proxy unless organizer hidden replay is available. |
| T5 | Supporting evidence summary | Compresses 100-round nanoGPT, process-control, ProteinBinding, BinaryClassEval, and component ablation. | `docs/experiment-evidence-audit.md` | Appendix bridge | Label legacy, negative, and exploratory results explicitly. |
| T6 | Valid-run curation protocol | Shows inclusion/exclusion rules and prevents contaminated-run concerns. | `docs/paper-draft.md` Section 4.3 | Appendix / methods | Keep as protocol, not result. |
| T7 | Hardened Yelp v3 document-only study | Reports the pre-registered primary structured-minus-prose comparison, all six chronological blocks, and DRIY diagnostics. | [yelp-autoresearch-pilot-v3.md](yelp-autoresearch-pilot-v3.md) | Main experiments plus limitations | Report `+0.006633`, `5/1/0`, and structured-minus-native `-0.005033` together; do not imply universal prior benefit or DRIY mediation. |
| T8 | Hardened Yelp v2 precursor | Reports the mixed three-block precursor and the experimental defects corrected by v3. | [yelp-autoresearch-pilot-v2.md](yelp-autoresearch-pilot-v2.md) | Appendix / limitations | Report `-0.000533` and `1/0/2`; do not pool v2 and v3 as nine exchangeable seeds. |

## Appendix Assets

| ID | Asset | Use |
|---|---|---|
| A1 | 100-round nanoGPT table | Longer-horizon support; useful but not the sole main claim because of provenance differences. |
| A2 | Process-control table | Supports mechanism via invalid proposals and route entropy. |
| A3 | ProteinBinding table | Cross-task positive support; frame as task-specific. |
| A4 | BinaryClassEval table | Negative/mixed evidence; strengthens claim discipline. |
| A5 | Component ablation table | Exploratory evidence that task-relevant evidence matters; not decisive component attribution. |
| A6 | Artifact manifest and valid-run audit | Reproducibility support for reviewer trust; use [gpu-ready-artifact-manifests.md](gpu-ready-artifact-manifests.md) for bundle fields. |
| A7 | DeepScientist task-family process table | Reports brief-read, evidence-use, evaluator-pass, submission-valid, and hidden-reference isolation for Agent Failure Attribution, LLM Inference Acceleration, and AI Text Detection. |
| A8 | DeepScientist asset status and smoke plan | Current local direct/proxy/unavailable task status and pre-run smoke checklist; use [deepscientist-asset-status-and-smoke-plan.md](deepscientist-asset-status-and-smoke-plan.md) as planning support, not result evidence. |
| A9 | GPU run budget sheet | Pre-run execution plan for minimal/preferred/fallback GPU packages; use [gpu-run-budget-sheet.md](gpu-run-budget-sheet.md) as planning support, not result evidence. |
| A10 | Failure-result writing templates | Appendix guardrail for mixed or weak results; use [failure-result-writing-templates.md](failure-result-writing-templates.md) to keep wording conservative. |
| A11 | T1/T3 proxy smoke protocol | No-GPU proxy-smoke protocol for current local runnable surfaces; use [t1-t3-proxy-smoke-protocol.md](t1-t3-proxy-smoke-protocol.md) for claim boundaries and stop rules. |
| A12 | Brief/policy quality rubric | No-GPU artifact-quality scoring surface; use [brief-policy-quality-rubric.md](brief-policy-quality-rubric.md) to support prior auditability claims. |
| A13 | No-GPU proxy readiness report | Records that T1/T3 skeleton arm exposure passes while placeholder brief quality fails; use [no-gpu-proxy-readiness-report.md](no-gpu-proxy-readiness-report.md) as readiness evidence only. |
| A14 | Yelp v2 integrity audit | Records v1 leakage invalidation, harness-only calibration labels, delayed endpoint opening, report hashes, and zero exclusions. |
| A15 | Yelp v3 process and endpoint integrity package | Records the six arm-order permutations, 18 AST traces and belief ledgers, DRIY report, delayed endpoint opening, 18 endpoint report hashes, and zero exclusions. |

## Recommended Paper Figure Set

For an eight-page paper, use three or four main figures:

1. F1 pipeline figure in Method.
2. F2 trajectory figure in Experiments.
3. F3 paired delta CI figure in Experiments or Appendix if space is tight.
4. Optional compact DeepScientist task-family transfer panel if all three paper-facing task-family runs complete.

Keep F4 and appendix tables as backup for reviewer concerns about heterogeneity, failed tasks, and component attribution.

## Caption Requirements

- State the task, arms, seed count, budget, and metric direction in every experimental caption.
- Say whether the result is matched, supporting, diagnostic, or exploratory.
- For nanoGPT, use "validation bits-per-byte (`val_bpb`; lower is better)".
- For ProteinBinding, use "per-interface Pearson; higher is better".
- For BinaryClassEval, use "target subgroup net benefit; higher is better".
- For DeepScientist AISB, label scores as "public-dev" unless organizer hidden replay was performed.
- For Yelp v2, use "hardened derivative top-1 accuracy" and state that it is one task with three repeated searches.
- Do not use captions that imply universal improvement.
