# Explicit facts versus feature construction: matched-state sensor factorial

2026-10-06. Freeze sources, materials, array permissions and 80 payloads before
requests. Earlier HAR/MotionSense outcomes are known; this is an exploratory
follow-up on reused datasets and all saved DeepSeek initial states, not fresh
task selection, unseen-data confirmation or an independently discovered theory.

## Question and closest-work boundary

The no-material initial programs already compute invariant magnitudes and
often vector differences. The full method package nevertheless sometimes
improves endpoint quality. Does its value come from repeating physical
identities, from explicit representation-construction suggestions, or their
combination under the same valid parent program and public feedback?

ExpeL, Agent Workflow Memory and Memory Transfer Learning already retain
procedural/programming guidance (primary-body reads recorded in
`docs/prior-operational-record-related-work.md`). Facts versus procedures is
not itself a novel concept. The present intervention measures generated
scientific endpoints, complete factorial coverage and knowledge-use redundancy.
Operational suggestions implicitly convey physical knowledge, so this design
isolates text modules, not independently manipulable mental knowledge states.

## Fixed sample and endpoints

- Include every DeepSeek initial state in both completed sensor batches:
  UCI HAR native/rotated draws 0--1; MotionSense native/rotated draws 0--2.
  All ten states are executable. Keep their original public feedback without
  new feedback from revisions. No outcome-based parent selection.
- Two service aliases, DeepSeek-Flash and GLM-Flash, receive identical parent
  programs/feedback. GLM's parents come from DeepSeek; this measures revision
  of common states rather than GLM's full autonomous generation workflow.
- UCI training/validation remain 558/251 sampled windows. Primary query is
  the official test's 2947 windows from nine held-out participants, already
  evaluated on previous programs. MotionSense retains 1382/449/921 windows.
  No target metric from earlier studies enters prompts or worker inputs.
- Native/rotated deployment regimes and prior training/validation rotations
  are unchanged. HAR test uses the earlier fixed seed 611301; MotionSense
  query uses 612102. No new rotation is chosen after seeing outcomes.
- Fixed ExtraTrees and free build_features interface remain unchanged:
  160 trees, min_samples_leaf=2, max_features=1.0, random_state=611203,
  one thread, 1--256 features, identical feature meanings across arbitrary
  positive batches. AST restriction and 90 s/5 GiB/120 s limits persist.
  This is not an OS sandbox. Query truth stays outside generated workers.

## Two-slot text intervention

Each payload supplies two modules in a fixed order:

G: generic physical/signal context + generic summarization context.
F: explicit rotation identities + generic summarization context.
O: generic physical/signal context + specific vector feature constructions.
FO: explicit rotation identities + specific vector feature constructions.

F states preserved lengths, inner products, angles and constant-rotation vector
differences, without recommending summaries. O recommends concrete vector
magnitude/difference, temporal-angle and cross-vector series and their
summaries, without stating a rotation law or transfer condition. G contexts
remain truthful, useful general background. All modules mention the common
feature budget/API conventions through the shared task and system prompt.

For each slot separately, active/control word and character counts must be
within 10% before freezing. Do not use token padding or label-derived text.
This controls gross length, not tokenization, semantics or information amount.
Freeze exact text and word/character counts. The two-module combination is
literal; no arm-dependent connective, priority instruction or material order.

Ten parent states times two models times four arms gives 80 one-attempt calls.
All payloads precede generation. Shuffle with seed 613101, use two concurrent
requests, temperature .6, 32,768 completion tokens, normal streaming mode,
common 8-MiB stream bound and 480-second socket timeout at the authorized
`http://47.114.62.223/v1`. No API seed or immutable backend version exists.
Do not retry, repair, change materials/budgets or append draws. Every started
request gets a terminal record; retain complete-code execution failures and
length terminations separately from transport failures and unrun slots.

## Analysis

All final predictions and terminal records precede query scoring. Primary
endpoint is macro F1 across the six dataset-specific classes. Do not merge
HAR and MotionSense windows or pretend the regimes/draws are independent tasks.

Prespecified pair contrasts by dataset/model/regime:
F-G, O-G, FO-F, FO-O and FO-G. Report draw-level values and complete/planned
counts; arithmetic means over complete pairs only, never score imputation.

For each complete four-arm block compute:

```text
fact_main = ((F - G) + (FO - O)) / 2
construction_main = ((O - G) + (FO - F)) / 2
interaction = FO - F - O + G
```

Only complete quadruples contribute to these factorial quantities. Keep
coverage and all missing arms visible; pair subsets cannot substitute for
quadruples. These are descriptive average response contrasts for exact text
packages and common initial states, not internally measured knowledge uptake,
mediation, population main effects or task-level confidence intervals.

Secondary: validation endpoint, executable delivery, feature count, rotation
sensitivity, per-participant F1, prompt/completion/reasoning usage. Report costs
without claiming equal actual inference compute or net savings. Program
inspection can annotate observables but cannot identify the causal role of
one changed feature without a separate computational intervention.

Audit exact sources/payloads/materials/shared parent feedback, full SSE,
query-label exclusion, all predictions and post-call scoring without refits or
new calls. Close the batch at 80 terminal records or a recorded service stop.
Never restart a live request because an observation times out; never regenerate
a started slot with missing outcome. All failures and reversals stay in the
paper, which remains incomplete for broad transfer and top-tier contribution.
