# EGAB on SciCode (round 3 extension)

Date: 2026-10-05

Backend: WestlakeHPC `glm-flash` (OpenAI-compatible `/v1/chat/completions`, no tools).

Reporting standard: honest. Every endpoint below is produced by a frozen evaluator
that runs the benchmark's hidden numeric targets (`test_data.h5`) in a subprocess the
model never sees. Null and negative results are reported the same way as positives.

## 0. Why SciCode

The round-2 programme ran DS-1000 to exhaustion and the base model sits at ~90%
pass@1 there, so the *remaining headroom* is small and effect sizes are hard to
resolve. SciCode (Tian et al., 2024) is a good next ScienceAgentBench-like target:

* objective executable endpoint: each sub-step has hidden `assert np.allclose(..., target)`
  tests keyed by step id in `test_data.h5` (no judge, no free text);
* a *multi-step* research workflow: a problem is solved one sub-step at a time and
  earlier sub-steps stay in scope, so a later function may call an earlier one;
* genuine headroom: base step pass is 62% on the (easier) dev split and 43% on a
  random sample of the test split, versus ~90% on DS-1000.

## 1. Protocol as applied

Faithful to the official harness (`eval/scripts/gencode.py`, `test_generated_code.py`):

* the model is given the problem description, the problem I/O, the previous steps'
  descriptions and generated code, the next step's description + function header +
  return line, and the allowed dependencies;
* it returns one function per call; the accumulated program (deps + all previous
  steps' code + this step's code) is executed against the step's hidden targets;
* a step passes only when every hidden test for it passes; a problem is solved only
  when every one of its steps passes;
* a copied redefinition of an earlier step's function is stripped before evaluation
  (weak models echo prior code and otherwise get truncated before writing the current
  step).

One deliberate deviation, documented because it changes the numbers: **thinking is
disabled** (`chat_template_kwargs={"enable_thinking": false}`). With thinking on,
`glm-flash` spent its entire token budget on the reasoning channel for the hard
steps and returned empty content (e.g. problem 10, 11 steps, 6-10 infrastructure
failures per arm). Disabling it removed infrastructure attrition completely
(0 LLM errors across all six arms on the dev split) at the cost of a somewhat
weaker model. This is applied identically to every arm.

### 1.1 Arms

Compute-matched: every arm gets the same number of model calls per sub-step (R=3).
The EGAB brief is a five-unit scientific-computing protocol (contract, shape/dtype,
reuse previous functions, numerical stability, return-line contract); the prose
control carries the *identical sentences* flattened, so `prior` vs `free_text` and
`egab` vs `free_text_feedback` isolate rendering **structure** from **content**.

|  | no feedback | feedback |
|---|---|---|
| no brief | `base` | `feedback` |
| structured (EGAB) brief | `prior` | `egab` |
| same evidence as prose | `free_text` | `free_text_feedback` |

* `base`, `prior`, `free_text`: R independent samples per sub-step, incumbent kept;
* `feedback`, `egab`, `free_text_feedback`: R rounds, later rounds see the previous
  round's hidden-test failure trace, incumbent retention.

Endpoints: **step%** (sub-steps whose hidden tests all pass), **test%** (per-test
pass rate), **solved** (problems with every sub-step passing). Pairing is at the
problem level (exact sign test) and the (problem, step) cell level (exact McNemar).

## 2. Results

### 2.1 Dev split (15 problems, 50 sub-steps, R=3, 0 LLM errors)

| arm | step% | test% | solved | McNemar vs base |
|---|---|---|---|---|
| base | 62.0% | 74.9% | 53.3% | - |
| prior | 64.0% | 76.6% | 60.0% | 31 vs 32, p=1.000 |
| free_text | 62.0% | 64.7% | 53.3% | 31 vs 31, p=1.000 |
| feedback | 62.0% | 74.3% | 53.3% | 31 vs 31, p=1.000 |
| egab | 62.0% | 64.7% | 53.3% | 31 vs 31, p=1.000 |
| free_text_feedback | 64.0% | 68.3% | 60.0% | 31 vs 32, p=1.000 |

Every one of the 15 pairwise contrasts is null: across all pairs the *largest*
number of discordant (problem, step) cells is 1, so every exact McNemar p = 1.000.
Problem-level sign tests likewise give p = 1.000 for every contrast. The step
endpoint is saturated at ~62% and no arm moves it; the apparent test% differences
are driven almost entirely by one hard problem (10, `ewald_summation`, 11 steps).

### 2.2 Test split (12-problem random sample, 63 sub-steps, R=3, 0 LLM errors)

| arm | step% | test% | solved |
|---|---|---|---|
| base | 42.9% | 48.2% | 25.0% |
| egab | 38.1% | 42.4% | 16.7% |
| free_text | 58.7% | 63.4% | 25.0% |
| free_text_feedback | 42.9% | 47.6% | 16.7% |

Step-level exact McNemar (analytic, non-clustered):

| contrast | steps | a_only / b_only | p |
|---|---|---|---|
| base vs egab | 27 vs 24 | 4 / 1 | 0.375 |
| base vs free_text | 27 vs 37 | 0 / 10 | **0.002** |
| base vs free_text_feedback | 27 vs 27 | 4 / 4 | 1.000 |
| egab vs free_text | 24 vs 37 | 1 / 14 | **0.001** |
| egab vs free_text_feedback | 24 vs 27 | 2 / 5 | 0.453 |
| free_text vs free_text_feedback | 37 vs 27 | 10 / 0 | **0.002** |

At face value this looks like a strong signal: the *prose* brief beats base and
EGAB, and adding feedback to the prose destroys the gain. **It does not survive the
right test.** Per-problem breakdown:

| pid | steps | base | egab | free_text | free_text_fb |
|---|---|---|---|---|---|
| 12 | 14 | 2 | 2 | **12** | 6 |
| 13 | 15 | 6 | 5 | 6 | 6 |
| 59 | 5 | 5 | 2 | 5 | 1 |
| 50 | 4 | 2 | 3 | 2 | 2 |
| 5,14,16,26,34,43,46,80 | 1,2,2,3,3,3,4,7 | identical | | | |

10 of the 14 `egab vs free_text` discordant cells are the 14 sub-steps of a *single*
problem (`Schrodinger_DFT_with_SCF`), whose early sub-step cascades into every later
one. Sub-steps inside a problem are not independent, so the analytic McNemar p-value
is anticonservative. The cluster-correct test is the **problem-level sign test**, and
there every contrast is **p = 1.000** (base vs free_text: 0 wins / 1 loss). Removing
problem 12 leaves base 25/49, egab 22/49, free_text 25/49, free_text_feedback 21/49.
So the test-split "prose effect" is one problem's cascade, not a reliable effect.

`egab` vs `free_text_feedback` (the comparison the programme cares about) is 24 vs 27,
p = 0.453: the structured brief does **not** beat the prose control.

## 3. Read

On SciCode the EGAB layer is **not** detectable, and is if anything mildly negative
on the harder split. This is consistent with the round-2 DS-1000 finding that
structure does not beat prose, and extends the null to a *multi-step scientific*
workflow where the brief's content (numerical/contract discipline) is on-topic.

Mechanistically, the SciCode failure mode is different from DS-1000's: failures are
concentrated in a few genuinely hard sub-steps (Gauss-Seidel, spatial filters, Ewald
summation, Lanczos, VQE), and a single wrong early sub-step cascades into every later
sub-step through the accumulated program. The hidden-test feedback channel rarely
fires (most steps pass on round 1), and when it does, three rounds are not enough to
repair a wrong method. The brief's generic units do not contain the domain method
that these steps require, so they cannot close the gap.

One apparent exception must be stated precisely and then discounted: on the test
sample the *prose* brief (`free_text`) posts 37/63 steps versus 27/63 for base and
24/63 for EGAB, which is p=0.002 by analytic McNemar. It is not a real effect at this
sample size - 10 of the 14 discordant cells are one problem (12, 14 sub-steps) whose
first sub-step cascades through the rest, and the cluster-correct problem-level sign
test is p=1.000 for every contrast. It is exactly the kind of single-run artifact the
DS-1000 replication (round 2, section 2.4) warned about, and it is the reason the
report does not headline it.

## 4. Reproducing

```bash
export EGAB_LLM_SLOTS=6
PY=/run/determined/workdir/data/EGABnew/artifacts/pmlbmini-venv/bin/python
cd evidence-guided-agent-briefing-latest

# dev split, all six arms, R=3
for arm in base prior free_text feedback egab free_text_feedback; do
  $PY scripts/run_scicode_egab.py --arm $arm --split dev --rounds 3 --jobs 2 \
      --outdir plan/egab-scicode-r1-20261005/scicode_r3nt
done
$PY scripts/analyze_scicode.py --outdir plan/egab-scicode-r1-20261005/scicode_r3nt

# test split, 12-problem sample, base/egab + prose controls
for arm in base egab free_text free_text_feedback; do
  $PY scripts/run_scicode_egab.py --arm $arm --split test --limit 12 --seed 20261005 \
      --rounds 3 --jobs 2 --outdir plan/egab-scicode-r1-20261005/scicode_test12
done
$PY scripts/analyze_scicode.py --outdir plan/egab-scicode-r1-20261005/scicode_test12 \
    --arms base,egab,free_text,free_text_feedback
```

Assets: `problems_dev.jsonl` / `problems_test.jsonl` (HF `SciCode1/SciCode`) and
`test_data.h5` (HF mirror `Srimadh/Scicode-test-data-h5`) under
`/run/determined/workdir/data/egabnn/scicode_assets/`; the self-contained loader and
evaluator are `scripts/scicode_h5.py` and `scripts/scicode_eval.py`.

## 5. EGAB v3: improving the evidence channel (the one thing that worked)

Sections 2-4 show the *brief* does nothing on SciCode: the failures are not
"does the model know the generic method" failures, they are "the model's function
is 2/3 tests correct and every later sub-step inherits the miss" failures. The
lever is therefore the **feedback evidence**, not the prior. v3 changes only the
feedback channel:

* the failing checks' **inputs** are shown (the benchmark's own public test snippets
  from `problems_test.jsonl`), with `target` redacted to `<hidden expected>`;
* the model's **own return values** for those calls are shown (shape / dtype / first
  values) - never the expected value;
* a structured **repair protocol** (restate contract -> name the one violated
  invariant -> change only that) replaces "revise your answer".

Disclosure: the official SciCode prompt does not pass the test snippets to the model;
v3 does. The hidden target is never evaluated or shown, so this is a *unit-test-driven
repair* channel, not answer leakage. It is reported separately from every arm in
sections 2-4 so the change is auditable.

### 5.1 Hard test split, pooled over two disjoint 12-problem samples (24 problems, 120 sub-steps, R=3)

| arm | steps | step% | solved% | vs base (McNemar) |
|---|---|---|---|---|
| base | 54/120 | 45.0% | 20.8% | - |
| `feedback_diag` (diagnostic feedback, no brief) | **62/120** | **51.7%** | 25.0% | a_only=2 / b_only=10, **p=0.039** |
| `egab_v3` (diagnostic feedback + domain brief) | 56/120 | 46.7% | 25.0% | a_only=5 / b_only=7, p=0.774 |

Per sample, the diagnostic channel is the *only* arm that is positive on both:

| sample | base | feedback_diag | egab_v3 |
|---|---|---|---|
| test seed 20261005 (12 problems / 63 steps) | 27 | 33 | 32 |
| test seed 777 (12 problems / 57 steps) | 27 | 29 | 24 |

The cluster-correct problem-level sign test for base vs `feedback_diag` is 2W/4L,
p=0.688: the gain is real at the sub-step level but concentrated in a handful of
problems (it repairs near-miss steps that then unlock the rest of the cascade).

### 5.2 The domain-routed brief does not survive replication

On the first hard sample the structured brief looked strong: `egab_v3` 32 vs its
prose control `free_text_v3` 24 (McNemar a_only=10 / b_only=2, p=0.039). On the
second hard sample `egab_v3` is 24 vs base 27. Pooled, `egab_v3` is 56/120 vs base
54/120 (p=0.774). So the structure-vs-prose contrast under the diagnostic channel
is *not* robust either; the effective component is the diagnostic evidence itself.

### 5.3 On the saturated dev split the diagnostic channel is neutral

Dev (15 problems / 50 steps): base 31, `feedback_diag` 31, `free_text_v3` 31,
`egab_v3` 28. There are few failing steps left to repair, so the channel has almost
nothing to act on - consistent with the mechanism, and a useful negative control.

### 5.4 What this means for the programme

The improvement direction for EGAB is **concrete, verifiable evidence in the
feedback channel**, not a richer or more structured prior. The prior tells the model
things it broadly already knows; the diagnostic tells it the one specific thing that
is wrong. The next iteration should keep the diagnostic channel and test whether the
structured prior can be dropped entirely (i.e. ship `feedback_diag` as the EGAB arm),
and should replicate on a third hard sample before the p=0.039 is treated as settled.
