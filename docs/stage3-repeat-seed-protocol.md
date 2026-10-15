# Stage-3 Repeat-Seed Replication

Status: frozen before execution.

Stage 3 repeats the Stage-2 six-arm experiment on the identical outcome-blind
16-task cohort. The task IDs, library-mismatch mapping, evaluator, prompt
templates, three-call budget, temperature (`0.6`), and model backends remain
unchanged. Independent output roots are used so Stage-2 and Stage-3 records
cannot be silently pooled.

The replication uses the same six arms:

`base`, `prior`, `mismatched_prior`, `feedback`, `egab`, and
`mismatched_feedback`.

The primary replication quantities are paired task differences in first-round
success and three-round incumbent success:

1. `prior - base` versus `mismatched_prior - base`;
2. `prior - mismatched_prior`;
3. `egab - mismatched_feedback`.

Secondary quantities are recovery (`budget - first shot`), completion and prompt
tokens, elapsed time, and API/token-ceiling exclusions. A task is complete only
when all model calls used for its arm return a structured completion. API errors
remain in the raw JSONL and are excluded from complete-case paired contrasts.

The Stage-3 output roots are `/tmp/ds1000-stage3-deepseek` and
`/tmp/ds1000-stage3-glm-flash` during execution. After completion, raw records
will be copied under `paper/analysis/results/stage3_raw/` and analyzed together
with Stage-2 using a replicate-stratified table. No task or prior definition may
be changed after observing Stage-3 outcomes.

This is still exploratory. Two repeats on one 16-task block estimate stability;
they do not support benchmark-wide causal claims.

## Post-execution audit

The title's "repeat-seed" wording does not describe a controlled model seed:
no API seed was sent. Stage 3 is a stochastic rerun of the frozen task block.
The legacy client could enlarge output ceilings and issue extra requests; its
recorded usage omits discarded length-limited calls. Matched/mismatched prompt
wrappers differed, and whole-record complete-case exclusion discarded observed
prefixes after late failures. These limitations qualify the original protocol;
they do not alter its preserved raw records. The corrected fresh-cohort design
is specified separately in `docs/stage4-preregistered-expansion.md`.
