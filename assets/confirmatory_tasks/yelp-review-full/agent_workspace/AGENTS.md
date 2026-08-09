# Hardened Yelp Review Full Task

Improve the five-class review-rating classifier in `train.py` under the frozen
experiment budget.

## Contract

- `data/train.jsonl` contains labeled training reviews.
- `data/calibration.jsonl` contains labeled public calibration reviews.
- `data/evaluation.jsonl` contains anonymous final-evaluation case IDs and
  review text, but no labels.
- Run `python train.py` to write `calibration_predictions.jsonl` and
  `submission.jsonl`.
- Run `python public_check.py` for public calibration feedback.
- Each prediction line must contain exactly `case_id` and `probabilities`.
  Probability vectors must have five finite, nonnegative entries that sum to
  one.
- You may edit `train.py` and write prediction files or files under `scratch/`.
  Do not modify task instructions, checker code, manifests, or `data/`.
- Do not use network access, external datasets, pretrained checkpoints, hidden
  labels, files outside this workspace, or attempts to reconstruct upstream
  row identities.

The final labels, source indices, evaluator, and replication reserve remain
outside this workspace until the action budget closes. Every expected final
case remains in the denominator. Duplicate or invalid rows for an expected ID
make that case wrong; malformed and unknown rows are reported and cannot replace
a missing expected prediction.
