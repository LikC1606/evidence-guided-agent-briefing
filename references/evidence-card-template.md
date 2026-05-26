# Evidence Card Template

Use one Markdown field block per retained paper.

## Required fields

- `paper_id`: stable local identifier for cross-referencing logs, notes, and memo citations.
- `citation`: short citation string that a reviewer can recognize without opening the source manager.
- `primary_bucket`: one fixed v2 bucket that captures the paper's main decision value.
- `secondary_buckets`: optional additional buckets supported by direct evidence from the same paper.
- `question`: the concrete research question this card helps answer.
- `core_finding`: the shortest faithful statement of the paper's relevant result.
- `benchmark`: benchmark, dataset, or task context tied to the finding.
- `metric`: metric or metrics used to support the finding.
- `route_implication`: how the result changes route selection or experiment prioritization.
- `failure_implication`: what failure pattern, caveat, or operational hazard the result suggests.
- `claim_implication`: what claim is supported, weakened, or must be restricted.
- `transfer_risk`: expected risk when applying the finding to a new domain, scale, or setup.
- `confidence`: reviewer confidence in this card after reading the source.

## Minimal example

```md
paper_id: lbv2-001
citation: Doe et al., 2024, Retrieval Pipelines for Scientific Agents
primary_bucket: route
secondary_buckets: [baseline, claim_boundary]
question: Does staged retrieval improve literature coverage without exploding noise?
core_finding: Two-stage retrieval improved relevant-paper recall while reducing duplicate downstream screening.
benchmark: Internal review benchmark over three agentic-science topics
metric: recall@screening, reviewer precision
route_implication: Prefer staged retrieval before memo synthesis.
failure_implication: Single-pass search missed terminology variants in two topics.
claim_implication: Supports staged retrieval for broad topics, not guaranteed for narrow well-scoped topics.
transfer_risk: Moderate; benchmark is small and topic-sensitive.
confidence: medium
```
