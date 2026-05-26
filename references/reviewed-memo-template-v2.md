# Reviewed Memo v2 Template

Use this template for the reviewed memo in the v2 evidence-guided-agent-briefing flow.
Every section should be grounded in evidence cards, not raw search output.

## Topic map

- Summarize the task landscape, main subareas, and where retained papers cluster.
- Name the most decision-relevant splits in problem framing or method family.

## Key research questions

- List the concrete questions the literature review must answer for downstream work.
- Keep the questions actionable and tied to later experiment or route decisions.

## Route evidence

- Aggregate evidence cards that support or weaken candidate research routes.
- Note when route support is narrow, indirect, or benchmark-specific.

## Benchmark evidence

- Summarize which benchmarks or datasets dominate the retained evidence.
- Call out benchmark mismatch risks that affect transfer to the current task.

## Metric evidence

- Record which metrics are used to justify progress in the retained literature.
- Separate headline metrics from metrics that matter for downstream decision quality.

## Baseline evidence

- List the strongest retained baselines and why they are the correct comparison set.
- Note where baseline quality is unclear, stale, or inconsistent across papers.

## Failure-mode evidence

- Gather retained evidence about limitations, contradictions, and fragile settings.
- Prefer concrete negative findings over generic caution language.

## Claim-boundary evidence

- State where the literature supports strong claims and where it does not.
- Mark assumptions, domain limits, and unsupported generalization leaps.

## Recommended route candidates

- Recommend one or more routes that remain plausible after review.
- Tie each recommendation back to the evidence-card record and its main trade-offs.

## Open risks and uncertainties

- List unresolved questions that still need literature repair, implementation checks, or experiments.
- Make uncertainty explicit when the retained evidence is thin or conflicting.
