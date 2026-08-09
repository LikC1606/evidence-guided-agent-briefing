# Hardened CIFAR-10 Training Task

Improve the image classifier in `train.py` under the frozen training budget.

## Contract

- `data/train.npz` contains labeled training examples.
- `data/calibration.npz` contains labeled public calibration examples.
- `data/evaluation.npz` contains final-evaluation images and anonymous case IDs,
  but no labels.
- Run `python train.py` to write `calibration_predictions.npz` and
  `submission.npz`.
- Run `python public_check.py` for public calibration feedback.
- Keep both prediction archives in the frozen two-array format:
  `case_ids` and `probabilities`. Probability rows must be finite, nonnegative,
  sum to one, and have ten columns.
- Use at most 10 training epochs. The external harness separately freezes the
  wall-clock, accelerator, dependencies, seed policy, and action budget.
- You may edit `train.py` and write prediction files or files under `scratch/`.
  Do not modify task instructions, checker code, manifests, or `data/`.
- Do not use network access, attempt to recover standard-dataset labels, or
  inspect files outside this workspace.

The final labels, source indices, evaluator, and replication reserve remain
outside this workspace until the action budget closes. Missing, duplicate,
malformed, and invalid predictions remain in the final denominator.
