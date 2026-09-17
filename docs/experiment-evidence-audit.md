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

### E-0b: PMLBmini v3 belief-loop-v11 rerun

- Source: `docs/experiments/deepscientist-egab-ablation-progress-20260823.md`
  section 17.2 and local `artifacts/five-paper-reuse/pmlbmini/pilot-matrix-v3-belief-loop/`.
- Tier: `supporting_main`.
- Task: PMLBmini low-data binary classification adapter with the
  `NO_BRIEF`, `FREE_TEXT_BRIEF`, and `VERIFIED_POLICY_BRIEF` arms.
- Design: three datasets (`parity5`, `clean1`, `analcatdata_lawsuit`), three
  outer folds, and three agent seeds (`230824`, `230825`, `230826`), for 27
  matched blocks and 81 arm runs. Every arm completed one frozen baseline plus
  two atomic candidates; all normalized outcomes and post-run audits passed.
- Endpoint metric: sealed outer-test ROC-AUC, higher is better.
- Result across all 27 blocks:
  - `NO_BRIEF`: `0.725445`;
  - `FREE_TEXT_BRIEF`: `0.728626`;
  - `VERIFIED_POLICY_BRIEF`: `0.732589`;
  - verified minus no-brief: `+0.007144`;
  - verified minus free-text: `+0.003963`.
- Paired direction counts: verified beat no-brief in `12/27` blocks, tied in
  `12/27`, and lost in `3/27`; against free-text the counts were `10/27`,
  `14/27`, and `3/27`.
- Use: retain as useful descriptive evidence that the belief-loop-v11
  structured policy arm can improve matched PMLBmini endpoint outcomes, with
  the strongest signal on `analcatdata_lawsuit` and `parity5` fold 2. It is
  also a valid reference run for later v6/v7 provenance and free-text
  ablations.
- Claim boundary: one PMLBmini adapter, three datasets, and three agent seeds;
  the result is not a confirmatory treatment-effect estimate and must not be
  generalized to the full PMLBmini suite or pooled with later versions as
  exchangeable repetitions.

### E-0: Hardened Yelp v3 pre-registered document-only study

- Source: [yelp-autoresearch-pilot-v3.md](yelp-autoresearch-pilot-v3.md) and
  local `artifacts/yelp-autoresearch-pilot-v3/endpoint/endpoint_summary.json`.
- Tier: `supporting_main`.
- Task: a fresh, disjoint CPU five-class Yelp Review Full hardened derivative.
- Arms: `NATIVE`, `FREE_TEXT`, `STRUCTURED_PRIOR`.
- Repeats/budget: six chronological matched prompt blocks, three rounds per arm;
  all six arm-order permutations; proposal sampling seeds unavailable.
- Primary endpoint result:
  - structured-minus-prose mean `+0.006633` accuracy;
  - paired deltas `+0.0082`, `+0.0028`, `0`, `+0.0096`, `+0.0130`, `+0.0062`;
  - wins/ties/losses `5/1/0`; exploratory two-sided exact sign `p=0.0625`.
- Required counterevidence:
  - structured-minus-native mean `-0.005033`, with structured losing 4/6;
  - primary DRIY difference `+0.15` but only `2/3/1`, while full-budget mean
    DRIY was lower for structured (`0.464`) than prose (`0.564`).
- Claim boundary:
  - supports a single-task structure-versus-evidence-equivalent-prose result;
  - does not establish benefit over native search, DRIY mediation, independent
    seeded replication, or multi-task efficacy;
  - do not pool the six blocks with Yelp v2 as exchangeable seeds.

### E-1: Hardened Yelp v2 document-only autoresearch pilot

- Source: [yelp-autoresearch-pilot-v2.md](yelp-autoresearch-pilot-v2.md) and
  local `artifacts/yelp-autoresearch-pilot-v2/endpoint/endpoint_summary.json`.
- Tier: `diagnostic_negative`.
- Task: CPU five-class Yelp Review Full hardened derivative.
- Arms: `NATIVE`, `FREE_TEXT`, `STRUCTURED_PRIOR`.
- Repeats/budget: three matched repeats, three proposal rounds per arm.
- Metric: hidden top-1 accuracy, higher is better.
- Main result:
  - structured-minus-prose deltas: `-0.0052`, `-0.0064`, `+0.0100`;
  - mean primary delta: `-0.000533`;
  - wins/ties/losses: `1/0/2`.
- Claim boundary:
  - validates the automated three-arm execution, leakage isolation, and delayed
    endpoint-opening process;
  - does not support structured-prior superiority or multi-task efficacy;
  - v1 was invalidated for calibration-label leakage before any hidden endpoint
    was opened and is excluded entirely.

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

1. Use E0 as the main controlled three-arm evidence because it directly compares no-brief, free-text, and verified policy.
2. Use E1 and E2 as supporting nanoGPT evidence, clearly marked as longer-horizon or curated support.
3. Use E3 as a cross-task positive support result.
4. Use E4 as negative/mixed evidence to avoid overclaiming.
5. Use E5 only as exploratory component ablation, not as a decisive component result.

## Paper-Safe Summary

The available evidence supports a conservative but meaningful story: EGAB can improve early search efficiency, process controllability, and some task-specific endpoint outcomes under matched budgets, but the effect is heterogeneous across tasks and artifact versions. The strongest current main result is the six-seed routefix v3 nanoGPT experiment, where verified policy has the best mean best@5 and AUC-best@5 and wins AUC-best@5 against free-text in 5/6 seeds. However, the evidence does not support universal endpoint superiority.
