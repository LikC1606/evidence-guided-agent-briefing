# Free-Text Evidence Brief

This arm receives prose evidence content only. It must not mount any verifier-gated route policy artifact.

## Paper Metadata Evidence

- **Title**: *PMLBmini: A Tabular Classification Benchmark Suite for Data-Scarce Applications*
- **Authors**: Ricardo Knauer, Marvin Grimm, Erik Rodner
- **Source**: https://arxiv.org/abs/2409.01635v1
- **Version**: arXiv v1
- **Submission time**: 2024-09-03 06:13:03 UTC
- **Abstract summary (faithful paraphrase of the arXiv v1 abstract)**: Practical tabular tasks often have few samples, while prevailing benchmarks rarely target data-scarce settings. PMLBmini collects 44 binary-classification datasets with at most 500 examples and evaluates AutoML systems, tabular neural networks, and classical linear methods. The study reports that advanced AutoML and deep models often do not materially beat logistic regression, while identifying settings where they can still be appropriate. The released suite is intended for evaluating and challenging method data efficiency.
- **Evidence boundary**: Paper identity, date, authorship, and abstract content are route-context evidence only. They are not target-dataset endpoint results and do not establish that any candidate is optimal.

## Evidence Summary

- E_PMLB_GENERAL_1: Low-data baseline and evaluation discipline
- E_PMLB_GENERAL_2: Complexity and overfitting risk
- E_PMLB_PAPER_METADATA_V1: Paper title, authors, arXiv v1 submission time, and abstract summary

## Reviewed Memo Content

# Reviewed Memo v2

## Recommended route candidates

- First preserve the L2 logistic model and test one regularization or scaler field at a time; prefer the candidate whose public inner-fold ROC-AUC improves without increasing the train-dev gap. [E_PMLB_GENERAL_1]
- If the first atomic linear-pipeline probe is neutral or worse, change only `model_family` to one bounded tree ensemble and treat any perfect training AUC without public AUC gain as evidence to stop increasing complexity. [E_PMLB_GENERAL_2]

## Route evidence

- E_PMLB_GENERAL_1 supports starting from the paper-method regularized logistic pipeline and making an atomic edit before switching model family.
- E_PMLB_GENERAL_2 supports using the public train-dev gap as a falsification signal for a complexity route.

## Metric evidence

- Candidate selection uses only mean inner-dev ROC-AUC; fold scores and train AUC are diagnostics, not replacement objectives. [E_PMLB_GENERAL_1]

## Baseline evidence

- The frozen start is MinMax scaling plus L2 logistic regression, with `C` selected on inner folds from the paper grid using log loss. [E_PMLB_GENERAL_1]

## Failure-mode evidence

- A public AUC decrease, invalid candidate, duplicate configuration, or larger train-dev gap without public gain falsifies the current route and requires a pivot. [E_PMLB_GENERAL_2]

## Open risks and uncertainties

- The general evidence does not identify a target-dataset optimum and does not imply that a tree ensemble will outperform the linear baseline.

## Claim-boundary evidence

- This memo supplies a route prior only. It contains no target-dataset outer-test result, and endpoint superiority requires matched sealed scoring after every arm completes.

## Use Boundary

- Treat this as background context, not as a machine-checked policy.
- Do not infer that endpoint superiority has already been shown.
