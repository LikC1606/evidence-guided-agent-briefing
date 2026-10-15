# Evidence-gap-directed second search

## Decision

Do not promote the gap-priority retrieval prior. At equal additional search
budgets, it scores 30/38 against the generic follow-up's 34/38. No response is
helped and four are harmed in this run. This exposed 38-response branch provides
no basis for continued prompt-only optimization.

The four differences do not all demonstrate retrieval-policy harm: one has
identical final requests, and another rejects a candidate despite retrieving the
needed relationship. Final interpretation and sampling variability remain
material confounders.

## Frozen comparison

Retain all 38 original answers from 19 confusion questions, unchanged labels.
Both arms receive exactly the same historical first-search records, initial
query, and prior model's condition-audit string. The malformed historical audit
is passed unchanged in both arms. Previous verdicts, labels and other answer
candidates are excluded from prompts.

Each arm generates a fresh planner, uses one additional Google query, then
generates a fresh verdict. `generic_followup` may seek any useful missing factual
information. `egab_gap_followup` prioritizes an unresolved explicit identifying
condition and keeps the proposed candidate in the query. Only the retrieval
policy differs in planner prompts. Both outputs have the same two flat fields:
target condition and search query.

Both final prompts use the same original decision policy and source-record
format. They receive initial and filtered additional records, with IDs S1–S3
and N1–N3 respectively. They receive neither the audit nor the target condition
or planner rationale. This tests retrieval conditional on a shared audit, not
the full process of constructing that audit.

Exact identical new queries within a task share a fresh response. Historical
second searches are not reused. The known benchmark-host and copied-question
filter applies symmetrically. No missing organic result is refilled.

## Results

| Metric | Generic follow-up | Gap-priority follow-up |
| --- | ---: | ---: |
| Correct responses | 34/38 | 30/38 |
| Accuracy | 89.47% | 78.95% |
| Correct candidates accepted | 17/19 | 15/19 |
| Incorrect candidates rejected | 17/19 | 15/19 |
| Both answers correct, by question | 15/19 | 11/19 |
| New model calls | 76 | 76 |
| Logical additional searches | 38 | 38 |
| New model tokens | 63,810 | 68,818 |
| Pipeline tokens including shared history | 118,084 | 123,092 |

Paired net: −4 responses, 0 helped and 4 harmed. Exact question-level sign-flip
diagnostic p=0.125. The frozen engineering screen fails. The gap policy costs
7.85% more new model tokens and 4.24% more logical pipeline tokens.

There are 152 actual new model calls, 132,628 actual tokens and 72 physical search
requests. Four identical-query pairs explain the difference from 76 logical
searches. The physical requests are split 37/35 according to arm order; that
split is not a search-efficiency result. Both arms are charged one logical
additional search on every task.

All 76 final predictions are valid. Each arm has five tasks without additional
organic evidence. Each removes one benchmark-paper result. That result copies
the Auckland city question and is never passed to final verdicts.

Job `127658` completed on `nv-h100-022`, CPU only, in 3 minutes 7 seconds, exit
`0:0`. DeepSeek uses the configured `47.114.62.223` endpoint, temperature 0.5,
maximum 2048 tokens. Recorded planner/final requests, filtered search responses,
reuse provenance, predictions and usage pass the artifact audit.

## What the new evidence shows

**Clinton:** the generic query includes educational context and Yale, retrieving
degree records. The gap query quotes the proposed master's/New York conjunction
and retrieves Columbia employment and snippets about other people. The final
model confuses affiliation with the requested education. A query containing all
keywords need not retrieve the required relation.

**Hooker:** both searches retrieve a direct record that he was the father of
Mrs. John D. Rockefeller 3rd. The gap verdict nevertheless rejects Huntington
Hooker because it omits the first name already supplied in the question. The
retrieval gap is addressed; the naming interpretation fails.

**Musk:** a quoted name/institution query returns University of Michigan
investment news mentioning Musk's lawsuit. The result concerns co-occurrence,
not graduation. The final explanation explicitly acknowledges he did not
graduate from Michigan yet accepts the surname, contrary to the identifying
condition rule.

**Auckland university:** both arms issue the same query, share the same empty
additional evidence, and have identical final model requests. One final answer
is True and the other False. This difference cannot be credited to retrieval.
Three other identical-query pairs agree. The question was already flagged as
ambiguous; removing both of its answers gives generic 32/36 versus gap 29/36.
This posthoc sensitivity leaves primary labels and results unchanged.

## Boundary and next work

This is one stochastic experiment on repeatedly exposed development data, with
19 correlated question pairs, ambiguous labels and possible unrecognized
retrieval contamination. It is not independent validation, full EGAB, or the
original adaptive FIRE reproduction. The prior also differs in wording and
length, so its unique structural contribution is not isolated.

Generic planners already choose missing conditions. The extra gap-priority
instruction does not reliably improve that choice, and even useful new evidence
can be mishandled by the final judge. Further prompt tuning on these 38 answers
is therefore poorly supported. The next evaluation should first establish
stable answer semantics and relation resolution, preferably on original FIRE
claim tasks with clearer statement/label meaning. No gain from that prospective
change is claimed.

Runner: `scripts/run_fire_gap_search.py`.
Artifacts: `artifacts/fire-gap-search-20261016/` contains the manifest, summary,
audit, mechanism review, raw searches and all recorded model calls. Historical
scripts and successful outputs were preserved.
