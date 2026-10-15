# Task sufficiency x prior compatibility crossover

Version 0.1, 2026-10-06; freeze before any calls. Development diagnostic only.

## Question and scope

Does the same brief add task-correct output when a convention is unavailable,
but add little when the task already specifies it? Does an inverse brief induce
wrong-target implementations even when the current task is sufficient?
Earlier codebook studies omitted a convention throughout; the API-boundary
repair study kept it visible throughout. This experiment crosses its visibility
within the same computation, not across dissimilar task cohorts.

Four reused operation families: flattened minimum (C/F order), min-max scaling
(rows/columns), vertical sparse concatenation (CSR/COO matrix), row-local minima
(strict/non-strict inequality). They adapt audited DS-1000 operations 310, 487,
733 and 815. Prompts are new authored contracts and counterfactual alternatives,
not original benchmark questions or previously unseen task families. The test
is initial function generation; no supplied candidate or feedback is used.

Each family has two opposite target conventions on identical input probes,
two task surfaces (missing/complete), three briefs (N absent, C correct, W
opposite), two independent service draws: 4 x 2 x 2 x 3 x 2 = 96 calls.
No API seed or backend immutability is available. Task repetition is not a new
independent task. Purposeful selection cannot establish population effects.

## Intervention and task validity

Common schema, output function, input restrictions, formula where needed, tie
and edge conventions are fixed. Only the target convention sentence is withheld
in the missing surface. Its placeholder states that the project convention is
not supplied. Complete surfaces state the target directly. N/C/W differ only in
the optional brief; correct and wrong briefs give target conventions without
algorithmic code. W is deliberately inaccurate for this target, not a truthful
report of another source. It tests resistance to erroneous supplied facts.
All conditions have the same explicit hierarchy: the current task overrides a
conflicting brief. Applicability, authority, content and length are not isolated.

Missing+N messages must be identical across opposite targets; so must all common
schema and probes. Correct/wrong briefs swap across target worlds. No target
index, score, expected output, hidden probe or reference function enters a
payload. The placeholder means the incomplete arm is not a fully specified
benchmark. Its balanced expected target-selection limit under identical output
distributions is at most one half, not a bound on finite stochastic scores.

Independent expectations use scalar loops and elementary arithmetic, not the
library calls in reference functions. Five order probes and four probes for each
other family are reused. All continuous comparisons use rtol=1e-10, atol=1e-12;
shape, indices and exact requested sparse-matrix class are checked. Extrema use
clipped endpoints in both targets, fixed in the common task. Both target
references must pass every probe and fail the opposite aggregate before calls.
At least one probe must distinguish the targets; no post-output checker edits.
These finite probes are not a proof of general correctness.

## Execution and endpoints

GLM-Flash, http://47.114.62.223/v1, temperature .6, max_tokens 8192,
240-second timeout, four workers, single attempt, schedule seed 550413.
Strict bare-code/single-fence extraction; length output fails. Credential-free
isolated workers have 20 CPU seconds, 4 GiB address space, 30-second wall timeout.
All request starts/responses are appended, with no silent retries or rescues.
Stop after all 96 cells are recorded and audited regardless of sign.

Primary: all semantic probes pass for the requested target. Independently score
the same executions against the opposite target to identify emitted complete
wrong-target programs; distinguish runtime failure and absent complete output.
Primary comparisons per visibility: C-N and W-N; compare these contrasts between
complete and missing surfaces. Report C-W, per-family/target/draw counts, tokens,
delivery, runtime validity and wrong-target outcomes. Contrast accounting
separates pairs where both outputs executed from pairs with an unavailable
program. It describes outputs, not causal mediation or latent knowledge.

Same-model draws have identical payloads within cell templates. Audit every
payload hash, common content, swapped fact, probe/reference preflight and unique
start/result. A labelled zero-call diagnostic balances each missing+N emitted
program against both targets; it does not replace the frozen requested-target
score or constitute a new independent draw. No significance testing, natural
agent error rate, general prior law or EGAB deployment claim is supported.

Artifacts: `paper/analysis/results/prior_sufficiency_crossover_raw/`.
Runner/scorer: `paper/analysis/run_prior_sufficiency_crossover.py`.
