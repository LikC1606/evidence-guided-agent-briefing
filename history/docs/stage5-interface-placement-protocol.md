# Stage 5: prospective placement diagnostic

Exploratory follow-up motivated by Stage-4 wrapper failures. Freeze this protocol,
code, exact prompts, dataset hash and schedule locally before Stage-5 requests.
This is not an external preregistration or an independent confirmatory cohort.

## Question and intervention

Does moving identical library advice from after the final open code delimiter
to before `BEGIN SOLUTION` change code packaging or correctness?
Five arms: `base`, `matched_after`, `matched_before`, `mismatched_after`,
`mismatched_before`. The after arms reproduce Stage-4 first-round prompts exactly.
The before arms relocate the entire unchanged advisory block. The task text,
system message, advisory instruction, material bytes, parser, model settings and
evaluator are held fixed within each before/after pair. Position necessarily
changes local delimiter context and recency; these effects are not separated.
The two sources of material differ in content and length, so their difference
does not identify pure relevance. No task-specific recommendations are authored.

## Cohort, schedule and budget

Using `random.Random(20261006)`, sample two IDs from each sorted Stage-4 library
list, in the cohort's library order. Do not read model outcomes for selection.
These eight previously reference-gated tasks are reused, not held-out evidence.
The sample size is a diagnostic resource cap, not a power calculation. Use both
DeepSeek and GLM-Flash, one generation per task/arm/model: 80 cells.
Shuffle arms independently within each task/model using seed 20261007 and
alternate model order across tasks. Execute serially with one shared API slot.
Temperature 0.6, fixed max_tokens=4096, no API seed, at most two transport
attempts, timeout 90 seconds, no token-ceiling expansion, no feedback.
Persist full returned text, reasoning, request usage/model metadata, prompt hash,
original code, evaluator result and timestamps. Transport failure is unknown,
empty length output is an observed failure. No outcome-dependent retries or
task replacement. A started but unrecorded request blocks automatic resumption
for manual reconciliation; completed cells are never regenerated.

## Endpoints and analysis fixed before generation

For each model/arm report success, transport unknown, full XML wrapper count,
syntax failure count, empty output and length count; known returned prompt and
completion tokens and unknown usage counts remain resource proxies.

Primary contrasts are before minus after separately for each material source:
(1) full XML-wrapper occurrence, (2) original-parser correctness. Report paired
wins/losses/ties, differences and full-cohort missingness bounds. Report
two-sided exact paired sign/McNemar p-values descriptively, without interpreting
non-significance as equivalence; the small exploratory family has no adjustment.
No outcome-based early stopping or expansion.

Secondary contrasts compare the two before arms with base and with each other.
Also score a predeclared fixed-candidate parser sensitivity: strip only a complete
outer `<code> ... </code>` wrapper after the unchanged legacy Markdown extractor;
execute the enclosed code unchanged. Report this score separately. No selection
by correctness and no model repairs. This identifies candidate scoring
sensitivity, not a changed trajectory. Do not condition primary estimates on
nonempty outputs, absence of wrappers or success under either parser.

Publish individual task outcomes with library and perturbation-family labels.
Do not pool stages or models. One draw per cell and eight reused tasks cannot
establish a stable population effect, route following, anchoring, or the causal
effect of changing reasoning/output budget. Actual billed cost and unreturned
server computation are not available.
