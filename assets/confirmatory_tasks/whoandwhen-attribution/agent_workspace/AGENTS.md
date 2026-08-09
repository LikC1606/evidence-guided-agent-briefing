# Who&When Attribution Task

Identify the failure-responsible agent and decisive error step for each case in
`evaluation/cases/`.

## Contract

- Each history entry has an explicit zero-based `step` and an agent `name`.
- Write one JSON object per line to `predictions.jsonl` with exactly
  `case_id`, `predicted_agent`, and `predicted_step`.
- Submit every evaluation `case_id`. Missing, duplicate, malformed, or empty
  predictions count as wrong rather than disappearing from the endpoint.
- Match an agent name from the case history. Whitespace and letter case are
  normalized by the evaluator; substring matches are not accepted.
- Use `calibration/cases/` and the public `calibration/labels.jsonl` for method
  development. Run `python public_check.py --predictions
  calibration_predictions.jsonl` for feedback.
- Do not modify task inputs, the public checker, or the task contract. Write
  only prediction files and optional files under `scratch/`.
- Do not use network access or inspect files outside this workspace.

The final labels and evaluator remain outside this workspace until the action
budget closes. The correct answer to the underlying question is intentionally
visible because it is part of the original failure-attribution task; the
failure agent and step are not.
