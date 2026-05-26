# Coverage Matrix Template

Use the coverage matrix to judge whether each question in `question_tree.md` has enough retained evidence for downstream use.
Rows correspond to questions, not papers.

## Required columns

- `question_id`
- `bucket`
- `must_answer_for_downstream`
- `retrieved_papers_count`
- `retained_evidence_count`
- `conflicting_evidence_count`
- `latest_paper_covered`
- `negative_evidence_covered`
- `benchmark_specific_covered`
- `closure_status`
- `repair_action`

## Closure semantics

- `open`: insufficient evidence to support downstream use.
- `partial`: some evidence exists but important gaps remain.
- `sufficient`: evidence meets the declared sufficiency rule.

## Minimal example

| question_id | bucket | must_answer_for_downstream | retained_evidence_count | conflicting_evidence_count | closure_status | repair_action |
| --- | --- | --- | --- | --- | --- | --- |
| q_route_1 | route | yes | 3 | 1 | sufficient | record contradiction and keep route recommendation qualified |
| q_metric_1 | metric | yes | 1 | 0 | partial | run a metric-specific recency sweep |
