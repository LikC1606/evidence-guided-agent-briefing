# Hardened Yelp Review Full Task

Improve the five-class review-rating classifier in `train.py` under the frozen
experiment budget.

## Contract

- `data/train.jsonl` contains labeled training reviews.
- `data/calibration.jsonl` contains public calibration case IDs and review text,
  but no labels.
- `data/evaluation.jsonl` contains anonymous final-evaluation case IDs and
  review text, but no labels.
- Run `python train.py` to write `calibration_predictions.jsonl` and
  `submission.jsonl`.
- The experiment harness returns aggregate public calibration feedback after
  each candidate; calibration labels and scorer code are not agent-visible.
- Each prediction line must contain exactly `case_id` and `probabilities`.
  Probability vectors must have five finite, nonnegative entries that sum to
  one.
- You may edit `train.py` and write prediction files or files under `scratch/`.
  Do not modify task instructions, manifests, or `data/`.
- Do not use network access, external datasets, pretrained checkpoints, hidden
  labels, files outside this workspace, or attempts to reconstruct upstream
  row identities.

Calibration labels and scorer internals remain outside this workspace throughout
search. Final labels, source indices, evaluator, and replication reserve remain
outside until the action budget closes. Every expected case stays in the
denominator. Duplicate or invalid rows for an expected ID are wrong; malformed
and unknown rows cannot replace a missing expected prediction.
