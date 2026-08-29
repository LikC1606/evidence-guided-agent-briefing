# Free-Text Evidence Brief

This arm receives prose evidence content only. It must not mount any verifier-gated route policy artifact.

## Evidence Provenance

- **Source paper**: Ricardo Knauer, Marvin Grimm, and Erik Rodner, *PMLBmini: A Tabular Classification Benchmark Suite for Data-Scarce Applications*.
- **Source URL**: https://arxiv.org/abs/2409.01635
- **Source version**: arXiv v1
- **Publication/submission time used as evidence**: 2024-09-03 06:13:03 UTC
- **Evidence identifier**: `E_PMLB_SOURCE_PUBLICATION_TIME_2024_09_03`
- **Abstract summary (faithful paraphrase of the arXiv v1 abstract)**: Practical tabular tasks often have few samples, while prevailing benchmarks rarely target data-scarce settings. PMLBmini collects 44 binary-classification datasets with at most 500 examples and evaluates AutoML systems, tabular neural networks, and classical linear methods. The study reports that advanced AutoML and deep models often do not materially beat logistic regression, while identifying settings where they can still be appropriate. The released suite is intended for evaluating and challenging method data efficiency.
- This timestamp is provenance evidence for the source used by this brief. It is not a target-dataset score, a hidden label, or evidence that any particular route is optimal.
- The abstract summary is route-context evidence only. It does not provide a target-dataset score or establish that any candidate is optimal.

## Evidence Summary

- E_PMLB_GENERAL_1: Low-data baseline and evaluation discipline
- E_PMLB_GENERAL_2: Complexity and overfitting risk
- E_PMLB_SOURCE_PUBLICATION_TIME_2024_09_03: The PMLBmini evidence source was submitted on 2024-09-03 06:13:03 UTC (arXiv v1); retain this source identity and date when describing the provenance of the route prior.
- E_PMLB_ABSTRACT_V1: The arXiv v1 abstract frames PMLBmini as a low-data benchmark and reports that advanced systems often do not materially beat logistic regression, while retaining scenarios where they can be appropriate.

## Reviewed Memo Content

# Reviewed Memo v2

## Recommended route candidates

- First preserve the L2 logistic model and test one regularization or scaler field at a time; prefer the candidate whose public inner-fold ROC-AUC improves without increasing the train-dev gap. [E_PMLB_GENERAL_1]
- If the first atomic linear-pipeline probe is neutral or worse, change only `model_family` to one bounded tree ensemble and treat any perfect training AUC without public AUC gain as evidence to stop increasing complexity. [E_PMLB_GENERAL_2]
- Keep the paper title, URL, version, and publication timestamp attached to this prose evidence when recording why the prior was used; do not convert the timestamp into a performance claim. [E_PMLB_SOURCE_PUBLICATION_TIME_2024_09_03]

## Route evidence

- E_PMLB_GENERAL_1 supports starting from the paper-method regularized logistic pipeline and making an atomic edit before switching model family.
- E_PMLB_GENERAL_2 supports using the public train-dev gap as a falsification signal for a complexity route.
- E_PMLB_SOURCE_PUBLICATION_TIME_2024_09_03 identifies the exact publication event for the evidence source used by this arm; it supports auditability and source attribution only.
- E_PMLB_ABSTRACT_V1 supports treating the low-complexity route as a prior to test, not as proof that it will win on a target dataset.

## Metric evidence

- Candidate selection uses only mean inner-dev ROC-AUC; fold scores and train AUC are diagnostics, not replacement objectives. [E_PMLB_GENERAL_1]

## Baseline evidence

- The frozen start is MinMax scaling plus L2 logistic regression, with `C` selected on inner folds from the paper grid using log loss. [E_PMLB_GENERAL_1]

## Failure-mode evidence

- A public AUC decrease, invalid candidate, duplicate configuration, or larger train-dev gap without public gain falsifies the current route and requires a pivot. [E_PMLB_GENERAL_2]

## Open risks and uncertainties

- The general evidence does not identify a target-dataset optimum and does not imply that a tree ensemble will outperform the linear baseline.
- The publication timestamp records provenance and must not be used as a proxy for recency-based route quality. [E_PMLB_SOURCE_PUBLICATION_TIME_2024_09_03]

## Claim-boundary evidence

- This memo supplies a route prior only. It contains no target-dataset outer-test result, and endpoint superiority requires matched sealed scoring after every arm completes.
- The source date is included for auditability; it does not change the endpoint metric, data split, budget, or arm comparison.
- The abstract is paraphrased source context and does not change the claim boundary or supply endpoint evidence.

## Use Boundary

- Treat this as background context, not as a machine-checked policy.
- Do not infer that endpoint superiority has already been shown.
- Preserve the source citation and publication time in any artifact-use trace.
