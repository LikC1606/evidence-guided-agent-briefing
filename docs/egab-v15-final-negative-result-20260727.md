# EGAB V15 final result

## Status

V15 is a clean negative experiment, not evidence that the current EGAB treatment works.

- 30/30 cells and 90/90 public rounds completed.
- 181 model calls: 180 planned calls plus one successful metric-blind repair.
- Zero tool violations, invalid proposals, trace corrections, online prior updates, or automatic retries.
- All methods were hash-frozen before one-shot owner-hidden evaluation.
- Hidden evaluation used zero model calls and completed 30/30 cells.

## Result

Public trajectory endpoint, LITERATURE_PRIOR minus NATIVE:

- Best-so-far normalized utility: -0.3433, 95% bootstrap CI [-0.6354, -0.1182].
- Target attainment: -0.6667, 95% bootstrap CI [-1.0000, -0.5000].

Owner-hidden endpoint:

- Mean ROC-AUC: LITERATURE_PRIOR 0.7230; NATIVE 0.8233; EVIDENCE_ONLY 0.7922.
- LITERATURE_PRIOR minus NATIVE: -0.1003, 95% CI [-0.2173, -0.0055].
- LITERATURE_PRIOR minus EVIDENCE_ONLY: -0.0692, 95% CI [-0.1958, -0.0015].
- LITERATURE_PRIOR minus PERMUTED_PRIOR: +0.0067, CI crosses zero.

## Why it failed

1. The "literature" store was not a paper repository. It contained eight short UCR diagnostic summaries linked to Zenodo datasets.
2. P001 and P003 were mechanism-utility claims about ordered summaries and L2 regularization, not algorithm-independent latent task properties.
3. The utility bridge translated those factors into mechanism guidance. The nominally open proposal space therefore narrowed in practice.
4. LITERATURE_PRIOR used or modified the prior in 17/18 rounds, retained the incumbent in 7/18 rounds, and promoted only 4/18 proposals. NATIVE promoted 7/18.
5. NATIVE explored RBF-SVC, ExtraTrees, DCT, and random convolutions. LITERATURE_PRIOR repeatedly returned to ordered summaries and regularization.
6. Prior arms consumed about 222k-244k tokens per round versus 161k for NATIVE, so the prior increased cost without reducing search.
7. Similar LITERATURE and PERMUTED performance shows that the numerical probabilities did not provide useful decision separation.

## V16 design lock

V16 must be a new experiment on unseen tasks. The three V15 tasks are consumed and cannot be reused for confirmatory claims.

1. Build the first-task store from actual papers, repositories, and source-backed excerpts downloaded before agent execution.
2. Compile a short prior only over algorithm-independent latent task properties, such as locality, alignment, invariance, nonlinearity, noise, and effective sample regime.
3. Remove the utility bridge and any factor text that names or scores implementation mechanisms.
4. Give the agent the compact property posterior plus optional source access. It generates one hypothesis directly from the open action space.
5. Make LITERATURE_PROPERTY_PRIOR vs EVIDENCE_ONLY the primary Bayesian-component comparison. Use UNIFORM and PERMUTED as calibration controls; NATIVE is secondary.
6. Run a small public-only gate first. Continue only if the property prior changes hypotheses without reducing mechanism diversity and improves over EVIDENCE_ONLY.
7. Freeze a larger unseen confirmatory set before treatment, then run public trajectories and one-shot owner-hidden evaluation exactly once.

## Frozen evidence

- Public analysis: `D:\My work\egab_runs\v15_ucr_main_campaign_v5_hidden_freeze_20260727\PUBLIC_TRAJECTORY_ANALYSIS.json`
- Trajectory freeze audit: `D:\My work\egab_runs\v15_ucr_main_campaign_v5_hidden_freeze_20260727\TRAJECTORY_FREEZE_AUDIT.json`
- Hidden execution audit: `D:\My work\egab_runs\v15_ucr_main_campaign_v5_hidden_results_20260727\HIDDEN_EXECUTION_AUDIT.json`
- Hidden analysis: `D:\My work\egab_runs\v15_ucr_main_campaign_v5_hidden_results_20260727\HIDDEN_ANALYSIS.json`
