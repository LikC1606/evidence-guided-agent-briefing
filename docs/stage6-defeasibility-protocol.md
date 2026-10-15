# Stage 6: defeasibility framing diagnostic

Stage 6 tests whether a prior's explicit status as a fallible suggestion changes
its observable use. It is an exploratory follow-up to Stages 4 and 5, not a
confirmatory estimate and not a system-efficacy evaluation.

## Intervention

Use five single-generation arms: `base`, `matched_defeasible`,
`matched_authoritative`, `mismatched_defeasible`, and `mismatched_authoritative`.
The library-practice body is inherited byte-for-byte from the Stage-4 matched or
wrong-library bundle. Only the short framing paragraph changes within a
matched/mismatched pair. Defeasible framing calls the material a fallible,
library-level suggestion, asks the Agent to check applicability and abandon a
unit when the task or execution contradicts it. Authoritative framing calls the
units required rules and directs the Agent to apply them directly. The frames
are not token-matched and therefore estimate these complete bundles, including
wording and length. No hidden answer, evaluator detail or task-specific route is
added.

All material is placed before `BEGIN SOLUTION`, the placement selected after the
Stage-5 interface diagnostic. The system prompt, task text, delimiter, model,
temperature, evaluator, output parser and maximum output are fixed. Placement
and recency remain properties of the intervention; Stage 6 does not isolate a
semantic framing effect from those variables.

## Cohort and schedule

Reuse the eight tasks frozen for Stage 5, sampled without reading Stage-5
outcomes. This is a diagnostic reuse set, not independent evidence. Use two
models, one generation per task/arm/model, for 80 cells. Shuffle arms and model
order with frozen seeds 20261008 and 20261009. Use one shared API slot, at most
two transport attempts, a 90-second timeout, temperature 0.6, and a fixed
4096-token ceiling. Never expand a length response. Persist prompts, hashes,
returned text, reasoning, usage, finish reasons, code, parser result, timestamps,
and transport errors. Completed cells are never regenerated; a started but
unrecorded request blocks resumption for reconciliation.

## Endpoints and interpretation

Report original-parser correctness, complete XML wrappers, syntax failures,
empty/length outputs, known tokens and transport unknowns. Primary contrasts are
defeasible minus authoritative within matched and mismatched material, by model.
Report paired wins/losses/ties, exact paired sign tests descriptively, and
full-cohort missingness bounds. Secondary contrasts compare each framing arm to
base and matched to mismatched under the same frame. Also report a fixed-
candidate XML de-wrapper sensitivity separately; it changes scoring only and is
not a counterfactual trajectory.

Positive results would motivate a larger study recording contradiction-to-pivot
latency and post-contradiction repetition. They cannot establish anchoring,
harmful obedience, route choice, or a universal defeasibility benefit because
the cohort is small, reused, stochastic and endpoint-only.
