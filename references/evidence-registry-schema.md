# Evidence Registry Schema

Use the evidence registry to aggregate retained evidence-card fields into a machine-readable audit surface.
The registry complements per-paper cards and should be regenerated whenever retained evidence changes.

## Required fields

- `paper_id`: stable local identifier.
- `citation`: reviewer-readable citation string.
- `question_ids`: one or more linked question identifiers from `question_tree.md`.
- `primary_bucket`: primary decision bucket.
- `secondary_buckets`: optional additional decision buckets.
- `question`: the main question answered by this evidence entry.
- `core_finding`: compressed relevant finding.
- `benchmark`: benchmark, task, or dataset surface implicated by the evidence.
- `metric`: metric surface implicated by the evidence.
- `route_implication`: effect on route choice.
- `failure_implication`: effect on failure awareness.
- `claim_implication`: effect on claim scope or restraint.
- `supports_claims`: claims directly supported by this evidence.
- `contradicts_claims`: claims weakened or contradicted by this evidence.
- `benchmark_match_level`: e.g. `direct`, `partial`, `indirect`, `mismatch`.
- `metric_match_level`: e.g. `direct`, `partial`, `indirect`, `mismatch`.
- `transfer_risk`: transfer or generalization risk summary.
- `recency_flag`: e.g. `recent`, `stale`, `unknown`.
- `source_type`: e.g. `method_paper`, `benchmark_paper`, `negative_result`, `survey`, `scholarly`, `implementation`, `project_documentation`, `official_documentation`, `technical_documentation`, `local_artifact`.
- `confidence`: reviewer confidence in the extracted evidence.

## Notes

- `question_ids` is mandatory in v2.1 so that coverage can be computed at the question level.
- `supports_claims` and `contradicts_claims` should be short, normalized claim keys when possible.
- `benchmark_match_level`, `metric_match_level`, and `recency_flag` are required so the coverage and gap layers can detect weak support.
