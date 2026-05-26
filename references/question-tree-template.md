# Question Tree Template

Use this template to define the decision-question structure before targeted retrieval.
Each entry should map to one downstream research-control question.

## Required fields

- `question_id`: stable identifier for cross-linking retrieval, evidence, and coverage artifacts.
- `bucket`: one primary bucket from `route`, `benchmark`, `metric`, `baseline`, `failure_mode`, or `claim_boundary`.
- `decision_target`: the concrete downstream decision this question informs.
- `question_text`: the exact question to be answered by retained evidence.
- `must_answer_for_downstream`: `yes` when downstream execution should be blocked or warned if unresolved.
- `evidence_sufficiency_rule`: what evidence level is required to treat the question as sufficiently covered.
- `notes`: optional reviewer context, scope limits, or terminology hints.

## Minimal example

```md
- question_id: q_route_1
  bucket: route
  decision_target: choose whether to use staged retrieval before experiment planning
  question_text: Does staged retrieval improve decision-useful literature coverage for broad agentic-science topics?
  must_answer_for_downstream: yes
  evidence_sufficiency_rule: at least two retained sources with one recent source or one explicit contradiction note
  notes: Distinguish workflow support from endpoint-performance support.
```
