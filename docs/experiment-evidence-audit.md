# Experiment Evidence Audit for Paper Draft

This note classifies existing EGAB experiment artifacts by paper trust level. It prevents the manuscript from treating exploratory, incomplete, stale, or diagnostic runs as main evidence.

## Evidence Tiers

| Tier | Meaning | Allowed manuscript use |
|---|---|---|
| `primary_main` | Matched arms, complete enough for the stated budget, clear metric, and summarized with claim boundaries. | Main experiment table and core claim, with limitations. |
| `supporting_main` | Matched or curated evidence that supports the mechanism but has shorter horizon, older artifact version, or smaller seed count. | Supporting table or appendix. |
| `diagnostic_negative` | Shows failure modes or task limitations. | Limitation/error-analysis section. |
| `exploratory_component` | Component ablation with incomplete seeds or partial runs. | Exploratory component table only; no strong causal endpoint claim. |
| `reference_only` | Useful provenance but not suitable for claims. | Internal reference only. |

## Trusted / Usable Results

### E7: Glider-dynamics sampled-state hidden confirmation

- Source: `D:/My work/egab_runs/glider_dynamics_hidden_confirmatory_v1_20260730`.
- Tier: `supporting_main` as a second benchmark-family hidden replication.
- Task: open symbolic discovery of a two-state glider vector field.
- Frameworks: DeepScientist and AutoResearch.
- Methods: 24 frozen public-selected methods; 24/24 valid one-shot hidden evaluations on an 80-row owner-only split.
- Metric: mean NMSE, lower is better; reported effects are Uniform minus Literature, so positive favors Literature.
- Main result:
  - DeepScientist hidden effect: `+0.187788` (public: `+0.111868`).
  - AutoResearch hidden effect: `+0.202875` (public: `+0.144112`).
  - Equal-framework hidden effect: `+0.195331`.
  - All 24 methods were scored exactly once with zero model calls, no retries, and no selective reruns.
- Mechanism detail:
  - Literature-only-true stratum effect: `+0.861810` in both frameworks.
  - Shared-true effects are negative: `-0.055330` and `-0.918495`.
  - Pair signs are mixed (`1/3/2` and `2/2/2` positive/tie/negative); two-sided sign-test `p=1.0`.
  - Leave-one-estimable-pair-out effects are positive in `4/5` DeepScientist slices and `3/5` AutoResearch slices.
  - The corresponding ranges are `[-0.027665, +0.403240]` and `[-0.026749, +0.419921]`; pair-level robustness therefore fails.
- Claim boundary:
  - Supports positive expected hidden utility from changing the task-start prior distribution on a second benchmark family and in two frameworks.
  - Does not support a per-run, majority-run, or pair-robust improvement claim; the effect is concentrated in differing-state strata.
  - One hidden split, six pairs per framework, and singleton strata preclude a broad population or formal significance claim.
  - DeepScientist retains the documented old public-label physical-isolation limitation; AutoResearch is the independently clean replication.
- Result audit: `docs/egab-glider-dynamics-hidden-confirmatory-v1-result-20260730.md`.
- Offline sensitivity artifact: `D:/My work/egab_runs/glider_dynamics_paper_readiness_analysis_20260730`.

### E6: Fresh-GNW sampled-state hidden confirmation

- Source: `D:/My work/egab_runs/gnw_fresh_state_hidden_confirmatory_v2_20260730`.
- Tier: `primary_main` for the bounded mechanism claim.
- Task: de novo gene-regulatory-network inference on three preregistered hidden GNW networks.
- Frameworks: DeepScientist and AutoResearch.
- Arms: `UNIFORM_PRIOR` and `LITERATURE_PRIOR` sampled once at task start; open downstream method space.
- Methods/cases: 24 frozen public-selected methods, 3 hidden cases, and 72/72 valid method-case evaluations.
- Metric: AUPRC, higher is better.
- Main result:
  - DeepScientist hidden Literature-minus-Uniform effect: `+0.015810`.
  - AutoResearch hidden Literature-minus-Uniform effect: `+0.015816`.
  - Public-to-hidden effect retention: `94.9%` and `93.2%`.
  - Discordant stratum contribution: `97.0%` and `99.5%`; all discordant method-case effects are positive.
  - All leave-one-hidden-case and estimable leave-one-public-pair effects remain positive.
- Claim boundary:
  - This is the strongest current evidence for the sampled-state prior mechanism.
  - It supports held-out generalization inside one GNW benchmark family, not cross-task EGAB effectiveness.
  - Exact method reuse and shared hidden cases make method-case sign tests descriptive rather than independent significance tests.
- Paper-readiness audit: `docs/egab-gnw-paper-readiness-analysis-20260730.md`.

### E0: Three-arm routefix v3 pilot, nanoGPT, six seeds

- Source: `<local-workspace>/autoresearch/paper_experiments/egab_three_arm_pilot_20260530T034844Z/03_analysis/routefix_v3_six_seed_aggregate/summary.md`
- Tier: `primary_main`
- Task: AutoResearch nanoGPT free-route optimization.
- Arms: `NO_BRIEF`, `FREE_TEXT_BRIEF`, `VERIFIED_POLICY_BRIEF_ROUTEFIX_V3`.
- Seeds: 131, 141, 151, 161, 171, 181.
- Budget: 5 candidate rounds per arm.
- Metric: validation bpb, lower is better.
- Main result:
  - V3 mean best@5 = 4.028895 vs free-text 4.059050 vs no-brief 4.120341.
  - V3 mean AUC-best@5 = 4.110701 vs free-text 4.166783 vs no-brief 4.212835.
  - V3 vs no-brief: best@5 wins 4/6, AUC wins 4/6.
  - V3 vs free-text: best@5 wins 3/6, AUC wins 5/6.
  - Bootstrap 95% CI for V3 vs no-brief AUC-best@5 delta: [0.011713, 0.203977].
- Claim boundary:
  - Supports a search-efficiency / early-trajectory claim.
  - Endpoint superiority is suggestive but heterogeneous.
  - Do not claim median best@5 superiority because free-text has slightly better median endpoint.

### E1: 100-round nanoGPT matched main table, three seeds

- Source: `<local-workspace>/_cleanup_archive/paper_submission_data_rcts_autoresearch_20260524_removed_20260524T160430Z/tables/MAIN_TABLE_E1_best_auc_3seeds.md`
- Tier: `supporting_main`
- Task: AutoResearch nanoGPT 100-round optimization.
- Arms: control vs treatment.
- Seeds: 60, 63, 72.
- Metric: validation bpb, lower is better.
- Main result:
  - Treatment wins 3/3 seeds on best@100.
  - Mean endpoint delta reported in source table: control − treatment = 0.010008 bpb.
  - Treatment improves best@10/20/50/100 and AUC@10/20/50/100 for all three listed seeds.
- Claim boundary:
  - Useful as longer-horizon supporting evidence.
  - Source notes seed 72 is post-patch request-isolated primary, while seeds 60/63 are legacy supporting. Therefore this should not be the sole top-line claim unless the paper explains provenance.

### E2: 10-round curated nanoGPT route/process table

- Source: `<local-workspace>/autoresearch/paper_experiments/egab_valid_run_curation_v1/valid_run_summary.md`
- Tier: `supporting_main`
- Task: AutoResearch nanoGPT.
- Arms: `CONTROL_FREE`, `FULL_BRIEF_FREE`.
- Seeds: 48, 50, 52, 54.
- Budget: 10 rounds.
- Main result:
  - Mean best validation bpb: control 4.0532 vs full brief 3.9126.
  - Mean invalid proposal rate: control 0.0750 vs full brief 0.0250.
  - Mean route entropy: control 1.0716 vs full brief 0.4886.
- Claim boundary:
  - Supports process-control and early-budget endpoint trends.
  - Does not isolate free-text vs structured policy and should be described as brief/no-brief support rather than full component proof.

### E3: ProteinBinding V6 execution-guardrails paired analysis

- Source: `<local-workspace>/autoresearch/paper_experiments/proteinbinding_autoresearch_egab_20260523T104321Z/V6_EXECUTION_GUARDRAILS_ANALYSIS_N5.md`
- Tier: `supporting_main`
- Task: AutoSOTA-derived ProteinBinding.
- Arms: `CONTROL_FREE`, `FULL_BRIEF_FREE`.
- Seeds/repeats: 5 paired repeats.
- Budget: 3 rounds per arm.
- Metric: per-interface Pearson, higher is better.
- Main result:
  - Treatment wins 5/5.
  - Mean treatment-control delta = +0.032773.
  - 95% t interval = [+0.020135, +0.045411].
  - Control crashes = 3, treatment crashes = 0.
- Claim boundary:
  - Supports within-task route-prior and proposal-robustness improvement.
  - Does not prove universal endpoint superiority.

### E4: BinaryClassEval V17 paired analysis

- Source: `<local-workspace>/autoresearch/paper_experiments/binaryclasseval_egab_20260524/V17_PAIRED_R5_ANALYSIS_N5.md`
- Tier: `diagnostic_negative`
- Task: AutoSOTA-derived BinaryClassEval.
- Arms: `CONTROL_FREE`, `FULL_BRIEF_FREE`.
- Seeds: 220, 221, 222, 223, 224.
- Budget: 5 rounds per arm.
- Metric: target subgroup net benefit, higher is better.
- Main result:
  - Treatment wins 2/5 on best@5.
  - Mean best@5 delta = -0.003874.
  - Mean AUC@5 delta = -0.002490.
  - No crashes in either arm.
- Claim boundary:
  - Important negative evidence: EGAB does not reliably improve endpoint score on this task.
  - Use to support honest heterogeneity and failure analysis.

### E5: Component ablation, nanoGPT, partial seeds

- Source: `<local-workspace>/_cleanup_archive/paper_submission_data_rcts_autoresearch_20260524_removed_20260524T160430Z/tables/E2_component_ablation_all_available.csv`
- Tier: `exploratory_component`
- Arms: no-doc, search-only, full-brief, irrelevant-brief.
- Main result:
  - Seed 73 complete for search-only and full-brief at 30 rounds; no-doc and irrelevant are incomplete.
  - Seed 73 best val bpb: search-only 1.031744, full-brief 1.031937, no-doc 1.106195, irrelevant 1.105501.
  - Seed 74 is mostly incomplete.
- Claim boundary:
  - Supports that task-relevant evidence matters relative to no-doc/irrelevant in one partial component setting.
  - Does not prove full-brief is better than search-only; on seed 73 search-only is slightly better.

## Recommended Main-Text Role

1. Use E6 as the main mechanism experiment for the current sampled-state prior.
2. Use E7 as the second-family hidden replication, with the mixed pair signs and stratum concentration shown explicitly.
3. Use E0 as practical early-search evidence because it directly compares no-brief, free-text, and verified policy.
4. Use E1 and E2 as supporting nanoGPT evidence, clearly marked as longer-horizon or curated support.
5. Use E3 as an older cross-task positive result and E4 as negative/mixed evidence.
6. Use E5 only as exploratory component ablation, not as a decisive component result.

## Paper-Safe Summary

The evidence now supports two separate statements. First, fresh GNW and glider-dynamics hidden experiments give bounded support for the sampled-state prior mechanism across two benchmark families and two agent frameworks. The glider result is heterogeneous, sensitive to individual pair removal, and concentrated in differing-state strata, so it supports an expected-utility claim rather than pair-level robustness, per-run improvement, or broad statistical significance. Second, older practical experiments show that EGAB can improve early search efficiency, process controllability, and some task-specific endpoints, with clear task heterogeneity. Broader benchmark coverage and larger independently sampled task blocks are still required for a general effectiveness claim.
