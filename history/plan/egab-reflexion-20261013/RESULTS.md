# Part XVII - Reflexion, unmodified, on its own datasets, with EGAB bolted on

Status: run 2026-10-13/14. Model `glm-flash` for every arm of every dataset.
Work copy: `/run/determined/workdir/home/egab_work/evidence-guided-agent-briefing-latest`.

## What this is (and what it is not)

Part XVI put EGAB on *crippled* versions of four published methods against SciCode. The direction
the user set for Part XVII is different and stricter:

> use each published method at its paper-faithful strength, on the dataset its own paper
> evaluates on, and measure what EGAB adds on top.

Part XVII starts with the first of those methods, **Reflexion** (Shinn et al., NeurIPS 2023,
arXiv 2303.11366, DOI 10.52202/075280-0377). Reflexion's own datasets are
ALFWorld, HotPotQA, HumanEval, MBPP and LeetCode-Hard, so all five are run here.

## The three arms

Reflexion's published loop is kept intact and is identical in the two Reflexion arms:

1. **actor** - one LLM call per trial over the task text;
2. **self-evaluation** - for code, the agent writes its own unit tests, syntax-filters them and
   runs them against its own solution (no hidden test is ever visible);
3. **self-reflection** - on failure the agent writes a natural-language reflection, which is kept
   in a short memory (1200 chars) and prepended to the next trial;
4. a fixed trial budget, identical across arms.

| arm | what it is |
|---|---|
| `direct` / `react` | Reflexion's own baseline: one attempt, no self-tests, no reflection |
| `reflexion` | the full published loop above |
| `reflexion_egab` | the identical loop, plus the EGAB diagnostic channel at the reflection step |

EGAB changes exactly one thing: what the agent is told when it failed. It is given the outcome of
its own output against the *hidden* check - for code, the inputs the hidden checks used and the
agent's own return values for them (never the expected values); for HotPotQA, the oracle's verdict
plus how much of the evidence the agent cited is really supporting; for ALFWorld, a trace-derived
briefing of the actions that changed nothing and the task-relevant objects it never touched.
Expected values, gold answers, gold support sets and reference plans are never shown in any arm.

## Results (glm-flash, paired on the tasks every arm finished)

| dataset | n | baseline | `reflexion` | `reflexion_egab` | baseline -> reflexion | reflexion -> EGAB |
|---|---:|---:|---:|---:|---|---|
| HumanEval | 162 | 153 (94.4%) | 158 (97.5%) | 158 (97.5%) | +5 / -0, p=0.0625 | +0 / -0, p=1.0 |
| MBPP | 149 | 149 (100%) | 148 (99.3%) | 149 (100%) | +0 / -1, p=1.0 | +1 / -0, p=1.0 |
| LeetCode-Hard | 102 | 88 (86.3%) | 99 (97.1%) | 100 (98.0%) | +11 / -0, **p=0.0010** | +1 / -0, p=1.0 |
| HotPotQA (EM) | 100 | 65 (65.0%) | 75 (75.0%) | 74 (74.0%) | +11 / -1, **p=0.0063** | +3 / -4, p=1.0 |
| ALFWorld | 40 | 38 (95.0%) | 38 (95.0%) | 37 (92.5%) | +0 / -0, p=1.0 | +0 / -1, p=1.0 |

Because HotPotQA is the only dataset here with real headroom, it got a third EGAB channel
(`reflexion_egab_v2`), to test whether EGAB fails on this task by accident or by design:

| HotPotQA arm | evidence shown at the reflection step | resolved | first-trial | vs reflexion |
|---|---|---:|---:|---|
| `react` | none (one attempt) | 65/100 (65.0%) | 65 (65.0%) | -11/+1, p=0.0063 |
| `reflexion` | its own reflection only | 75/100 (75.0%) | 64 (64.0%) | - |
| `reflexion_egab` | oracle verdict + citation overlap + the titles it cited that the oracle does not treat as supporting | 74/100 (74.0%) | 68 (68.0%) | +3/-4, p=1.0 |
| `reflexion_egab_v2` | the above *plus an independent re-read*: a different model, which never saw the agent's answer, answers the same question from the same paragraphs and reports its own supporting titles | **77/100 (77.0%)** | 65 (65.0%) | +6/-4, p=0.75 |

(`+a / -b` is the paired McNemar count: tasks the second arm fixed / tasks it broke. `baseline` is
`direct` for the code datasets and `react` for HotPotQA and ALFWorld.)

**Headline: EGAB adds nothing measurable on top of an intact Reflexion loop.** Across five
datasets, on 553 paired tasks, EGAB fixes 5 tasks and breaks 5. Reflexion itself is a real method
here: it beats the one-shot baseline significantly on LeetCode-Hard (+11/-0) and HotPotQA
(+11/-1), which is exactly the effect its paper reports.

**This is the interesting part of the result, not an accident.** In Part IX-XV, EGAB earned +15
substeps (66/85 vs 43/68, p=0.0001) on SciCode - but that comparison was EGAB against a *one-shot*
agent. Give that same agent a self-reflection retry loop with the same token budget and the
diagnostic evidence stops mattering. EGAB's benefit and self-reflection's benefit overlap almost
completely: both make the agent re-examine a specific, already-known failure instead of retrying
blind. Part XVI, which measured EGAB on *deliberately weakened* published methods, therefore
overstates the portable effect; on faithfully-run baselines the honest number is ~0.

## Per-dataset notes

- **HumanEval (164)** - saturated for this model: 94% one-shot, 97.5% after reflection. The only
  remaining headroom is 4 tasks.
- **MBPP (150)** - fully saturated (100% / 99.3% / 100%). Treat as a control, not as evidence.
- **LeetCode-Hard (129 fetched, 113 with a working offline judge)** - the paper's own environment is
  `LeetcodeHardGym` (40 Hard problems), which grades by submitting to LeetCode's judge and needs a
  signed-in session, so it cannot be replayed offline. This run reuses the protocol (Hard problems,
  Python `pass@1`) with a local judge: an LLM writes a reference `class Solution` that must pass
  its own generated checks (74 problems) or the statement's official examples (39 more) before the
  problem is kept. All arms see identical checks, so arm contrasts are valid; absolute numbers are
  not comparable to the paper's. One-shot is 86% here, so this is a *weak* judge by LeetCode
  standards - a modern model passes the examples of a Hard problem far more often than GPT-4 did
  in 2023.
- **HotPotQA (100 sampled from the 7,405-row distractor validation split)** - the only dataset with
  real headroom left (one-shot 65%). Reflexion gains +11/-1; EGAB is neutral (+3/-4); the stronger
  `reflexion_egab_v2` channel, which adds an independent re-read of the same paragraphs by a
  second model, is the best arm on the task (77.0%, and +12/-0 against the one-shot baseline,
  p=0.0005) but still only +6/-4 over reflexion (p=0.75) - a trend, not an effect at n=100. The
  failures are content failures the model repeats: it commits to a wrong entity (`Nebraska
  Cornhuskers` instead of the women's basketball team) and neither self-reflection, the
  citation-overlap diagnostic, nor a second reader's dissent reliably dislodges it.
- **ALFWorld (40 of the 134 `eval_out_of_distribution` games)** - saturated (95%) for this model;
  there is no room in which any arm can differ. Note the paper's headline (130/134 for
  ReAct+Reflexion, "22% improvement over ReAct") is a 2023 GPT-3/PaLM result.

## Protocol caveats

- The `reflexion` arms get their failure signal from the hidden check (code) or the environment
  verdict (HotPotQA/ALFWorld) rather than from their own self-evaluation. Both Reflexion arms share
  this, so the EGAB contrast is unaffected, but it makes the Reflexion arms slightly stronger than
  the paper's.
- 128 early records died on `HTTP 429 user_concurrency` from the shared WestlakeHPC endpoint and
  were pruned and re-run at 4 concurrent slots; a handful of tasks (HumanEval/47, HumanEval/116,
  and ~9 LeetCode tasks) never completed and are excluded by the paired (common-subset) analysis.
- The MBPP `reflexion_egab` arm was written before a fix that stopped the evidence channel from
  filtering out the model's own return values; 25 of its 150 rows carry the older, thinner
  evidence. MBPP is saturated in all three arms, so nothing here depends on it.

## Reproduce

```bash
cd <work copy>
PY=/run/determined/workdir/data/EGABnew/artifacts/pmlbmini-venv/bin/python
ALF=/run/determined/workdir/home/egab_work/alfworld-venv/bin/python
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/scripts" EGAB_LLM_SLOTS=4

bash plan/egab-reflexion-20261013/rerun_holes.sh          # code datasets, all three arms
bash plan/egab-reflexion-20261013/run_hotpotqa.sh
bash plan/egab-reflexion-20261013/run_alfworld.sh
$PY scripts/run_reflexion_hotpotqa.py --arm reflexion_egab_v2 --trials 4 --limit 100 \
    --outdir plan/egab-reflexion-20261013/hotpotqa/reflexion_egab_v2
$PY scripts/analyze_reflexion_faithful.py                  # the table above
```

Data: `plan/egab-reflexion-20261013/data/` (HumanEval, sanitized MBPP, HotPotQA distractor
validation, LeetCode-Hard + its offline judge). ALFWorld lives in
`/run/determined/workdir/home/egab_work/alfworld-data` (`ALFWORLD_DATA`).

Provenance of the data files (all fetched through the HF mirror `hf-mirror.com`):
`HumanEval.jsonl.gz` from `openai/human-eval` (GitHub API, base64), `mbpp.jsonl` and
`sanitized-mbpp.json` from `Muennighoff/mbpp`, the HotPotQA rows from `hotpotqa/hotpot_qa`
(distractor / validation) - the raw 27 MB parquet is git-ignored, the run files are not.
`leetcode_hard.jsonl` comes from the public LeetCode GraphQL endpoint
(`scripts/fetch_leetcode_hard.py`), and `leetcode_hard_tests.jsonl` is the offline judge built from
it (`scripts/build_leetcode_tests.py`, then `scripts/build_leetcode_tests_from_examples.py`).

## Where this leaves the portability claim

1. On faithfully-run Reflexion - the fair test the user asked for - EGAB is not additive. Its
   benefit is subsumed by self-reflection once the baseline is allowed to retry.
2. The Part IX-XV SciCode numbers are real but must be described as *EGAB vs a one-shot agent*,
   not as *EGAB vs the published method*.
3. If EGAB is to beat a retrying baseline it has to contribute something the retry loop cannot
   generate on its own - for example evidence the agent cannot obtain by re-reading its own trace
   (an execution oracle, a counterexample search, an independent verification pass) rather than a
   summary of a failure the agent already knows about.

The one arm built on that principle - `reflexion_egab_v2`, whose evidence is an independent
re-read of the same inputs by a different model - is the only arm in the whole table that is both
the best on its dataset and better than the baseline against which it was measured (+12/-0,
p=0.0005 against the one-shot agent; +6/-4, p=0.75 against reflexion). It is the direction worth
scaling, at more samples and on the datasets where the baseline still has room.

## Next method in this series

Method #2 of the published-baseline sweep is APO/ProTeGi (EMNLP 2023), then CoVe and Self-Discover
- each on its own paper dataset (LIAR/Ethos/Jailbreak/AR-Sarcasm for APO, WikiData list-QA,
MultiSpanQA and Longform for CoVe, BIG-Bench Hard for Self-Discover). Part XVI already showed EGAB
is positive on deliberately weakened versions of all four; the Part XVII protocol requires the
unmodified versions on the original data.

# Part XVIII - method #2: APO / ProTeGi on LIAR (run 2026-10-14/15)

The second published method in the sweep is **ProTeGi / APO** (Pryzant et al., *Automatic Prompt
Optimization with "Gradient Descent" and Beam Search*, EMNLP 2023, arXiv 2305.03495,
DOI 10.18653/v1/2023.emnlp-main.494), re-implemented from
`microsoft/LMOps/prompt_optimization`. Its own dataset is the LIAR split shipped in that repo
(train 3681 / test 461, Yes/No). It is a *prompt optimiser*, not a retry loop: it never re-runs a
hard example, it rewrites the instruction. Natural-language gradients are sampled from minibatch
errors, applied to the task instruction, and the candidates go through beam search.

Arms, identical budget in both optimiser arms:

- `zeroshot`  - the repo's initial prompt for LIAR, no optimisation (ProTeGi's own baseline).
- `protegi`   - the paper's textual-gradient loop.
- `protegi_egab` - the same loop, with the EGAB channel spliced into the gradient step: for every
  minibatch error the optimiser is additionally shown the predictor's *own stated decision
  evidence* - which words of the statement drove the answer it gave - elicited from the predictor
  itself. That is evidence about the failing cases that the (true label, predicted label) pair
  alone does not contain.

Budget note: the paper's defaults (rounds=6, beam=4, minibatch=64, 4 gradients, 8 MC samples, UCB
evaluation with a 2048-sample budget per round) cost ~12k model calls per run on this endpoint, so
the driver keeps the algorithm and the shape of every hyper-parameter but reduces the numbers
(rounds=3, beam=2, minibatch=16, scoring set 24). The identical reduced budget is spent on both
optimiser arms, so the ProTeGi-vs-ProTeGi+EGAB contrast is unaffected.

## Test-set accuracy, paired on one 200-example LIAR test sample (glm-flash)

| arm | accuracy | true-lie | true-not-lie |
|---|---:|---:|---:|
| `zeroshot` (paper's initial prompt) | 149/200 (**74.5%**) | 69.8% | 81.0% |
| `protegi` (optimiser's final prompt) | 149/200 (**74.5%**) | 67.2% | 84.5% |
| `protegi_egab` (optimiser + EGAB channel) | 154/200 (**77.0%**) | 69.0% | 88.1% |

Paired McNemar on the same 200 examples (1-2 examples were unanswerable on this endpoint and are
counted as wrong for the arm that hit them):

- `zeroshot -> protegi`: fixed 16 / broke 16, **p=1.00** - the optimiser changes *which* 16
  examples it gets wrong and gains nothing overall.
- `zeroshot -> protegi_egab`: fixed 19 / broke 14, p=0.49.
- `protegi -> protegi_egab`: fixed 17 / broke 12, p=0.46.

All three arms agree on 126/200; no contrast in this table is significant.

## The optimiser's own training trace

On the 24-example scoring set the score the optimiser is maximising, the initial prompt is already
0.875-0.917 and candidate rewrites essentially never beat it:

- `protegi`: r0 `[0.917]`, r1 `[0.875, .833, .792x3, .708]`, r2 `[0.917, .875, .833, .792x4, .75x3, .708, .667, .375]`, r3 `[0.917, .917, .875x2, .833, .75x2, .708, .667, .375]`
- `protegi_egab`: r0 `[0.875]`, r1 `[0.875, .833, .792, .75, .667, .333]`, r2 `[.917, .917, .875x2, .833x4, .792x3, .708]`, r3 `[.958, .875x2, .833x4, .75, .708x2]`

The `protegi_egab` trace does contain one candidate (0.958) that beats the initial prompt, which
`protegi`'s trace never does - the EGAB channel at least gives the optimiser something to climb on.

## Reproducibility caveat (important)

The same `zeroshot` prompt on the same 200-example sample scored **0.805** in the standalone run
and **0.745** in this paired re-run; the standalone `protegi_egab` test run scored 0.750 against
0.770 here. The endpoint is not deterministic at temperature 0, so run-to-run noise on LIAR is
about +/-3 points. Every number in the paired table above is a single draw, and the 2.5-point
`protegi_egab` edge is *inside* that noise band - it is a trend, not an effect. The paired design
is what makes the contrast interpretable at all (all three arms see the identical examples).

## Verdict

ProTeGi's rewrites do not beat its own initial prompt on LIAR with a 2026-era model: the
optimisation is a wash (74.5% -> 74.5% paired; 0.805 -> 0.750 standalone). EGAB on top of it is
nominally the best of the three (77.0%) but not significantly. As with Reflexion, EGAB's
mechanism - telling the agent precisely what its own failure was - is largely information the
baseline can already obtain; here it is the *optimiser* rather than a retry loop that already has
the true labels, so the marginal value of the model's own decision evidence is small.

Artifacts: `scripts/run_apo_liar.py`, `scripts/eval_apo_liar_prompts.py`,
`plan/egab-reflexion-20261013/run_apo_liar.sh`,
`plan/egab-reflexion-20261013/apo_liar/{zeroshot,protegi,protegi_egab,paired200}/`.

## Addendum A - LeetCode-Hard again, this time with headroom (2026-10-14)

The first LeetCode row above is a *contaminated* replay: it used ids 4-882, the oldest Hard
problems in the pool, which a 2026 model has memorised, and one-shot accuracy was 86.3%. Reflexion's
paper does not do that. Its `LeetcodeHardGym` deliberately grades **uncontaminated** problems -
those published after the evaluated model's knowledge cutoff (`paths-in-matrix-whose-sum-is
-divisible-by-k` marks the first uncontaminated problem) - which is why the published numbers are
7.5% (GPT-4) and 15.0% (Reflexion+GPT-4).

Re-running the same protocol on the *newest* free Hard problems (ids 3317-3981, fetched with
`--newest`; 164 fetched, 126 with a working offline judge) finally puts this benchmark in that
regime - and it is the first experiment in this whole programme that is faithful, has real
headroom, and can still separate the arms:

| arm | resolved | first-trial |
|---|---:|---:|
| `direct` (one attempt) | 29/126 (23.0%) | 29 (23.0%) |
| `reflexion` (4 trials, self-reflection) | **44/126 (34.9%)** | 26 (20.6%) |
| `reflexion_egab` (same loop + EGAB evidence) | 40/126 (31.7%) | 27 (21.4%) |

Paired, on the 126 tasks every arm finished:

- `direct` -> `reflexion`: **+17 / -2, p=0.0007** - Reflexion's published effect, reproduced at last
  on its own benchmark, in the low-accuracy regime where the paper measured it.
- `reflexion` -> `reflexion_egab`: **+5 / -9, p=0.42** - EGAB is, if anything, slightly behind.
- `direct` -> `reflexion_egab`: +14 / -3, p=0.013.

So the conclusion of Part XVII does not depend on saturation, on a weak judge, or on contaminated
data. Given 126 genuinely unseen Hard problems, a 23% one-shot baseline and a retry loop that lifts
it to 35%, the diagnostic evidence still buys nothing over the agent's own reflection. The
mechanism EGAB relies on - telling the agent precisely what its own solution did wrong - is already
extracted by a retrying agent from the failure it can see.

An endpoint note that matters for reproducing this: on this API,
`chat_template_kwargs.enable_thinking=false` does not suppress deliberation, it moves it into
`content` (the `reasoning` field goes empty), and a small `max_tokens` makes the model spend the
whole budget deliberating and return an empty `content`. The LeetCode driver therefore runs with
the flag on; the classification driver (APO below) runs with it off.

# Addendum B - the EGAB-v2 channel, and a direct measurement of the noise floor (2026-10-15)

Addendum A left `protegi_egab` nominally ahead of `protegi` (+2.5 points, p=0.46) but inside the
run-to-run wobble of this endpoint. This addendum closes both loose ends: it rebuilds the EGAB
channel around a stronger kind of evidence, and it measures the wobble directly.

## What changed in the channel

Four changes, all inside the evidence step; ProTeGi's loop, the minibatch, the gradient, the apply
step and the budget rule are untouched.

1. **Knowledge evidence instead of lexical evidence.** v1 asked the predictor "which words drove
   that answer", which for a fact-checker is close to useless - the answer was not driven by words,
   it was driven by something the model believed. v2 asks for the belief and for the counterfactual:
   `ASSUMED: <what you took for granted>; CHECK: <the fact that would have flipped your answer>`.
2. **An explicit diagnosis.** One extra call reads the minibatch's own evidence back and names the
   systematic mistake in at most two sentences. On a sample of three real errors it produced:
   "its ASSUMED clause simply asserts the negation of the statement, so any claim that runs counter
   to its background beliefs is rejected even when it is accurate". That sentence is exactly the
   material a rewrite needs.
3. **The evidence is read by index, not by line number.** v1 mapped the reply's *lines* onto the
   examples, so a one-line preamble in the reply shifted every reason onto the wrong example and
   dropped the last one. v2 parses the leading `<n>.`.
4. **Balanced error sampling.** v2 alternates between the examples wrongly called a lie and the
   examples wrongly cleared, instead of taking a random slice, on the grounds that a *systematic*
   mistake is better seen from both directions.

The channel costs two extra calls per gradient step, which against a round that evaluates every
candidate on a 24-example scoring set is small but not zero.

## What the run did

`protegi_egab_v2` ran with the identical budget (rounds=3, beam=2, minibatch=16, 24-example scoring
set) and took 2.6 hours.

The run also exposed an endpoint pathology worth recording: a subset of LIAR inputs cannot be
answered *at all* on this API, and membership is per-string rather than per-length or per-topic -
neighbouring inputs return in seconds while the same handful of strings fails on every retry. The
request either hangs until the read timeout or burns every available token on deliberation and
returns an empty completion at every ceiling; the client's token-ceiling expansion (3072 to 6144 to
12288 to 24576) does not save it. Eighteen such examples were identified during
the v2 run, and since retrying a round cannot help when the offending example sits in the *fixed*
scoring set, they are counted as wrong for every candidate, which keeps the ranking within a round
intact while shrinking the effective scoring set from 24 to about 11 by the last round.

With that degraded scoring signal the beam never kept a rewrite: **the prompt the optimizer
finally selected is the initial prompt, character for character**. Round 1's best candidate (0.833)
was "Based on the Context and any additional information provided, decide whether the Statement is
false (Yes) or true (No)" - a paraphrase, not a diagnosis - and it did not survive the last round.

## The noise floor, measured rather than assumed

The v2 arm evaluated the initial prompt under a different arm label, which makes the run an
accidental but clean experiment: four independent evaluations of *the same prompt text* on *the
same 200 examples*.

| prompt text | evaluations on the same 200 examples | mean |
|---|---|---:|
| the initial prompt (ProTeGi's own baseline) | 80.5%, 74.5%, 76.5%, 77.5% | **77.3%** |
| `protegi`'s rewrite | 74.5% | 74.5% |
| `protegi_egab`'s rewrite (v1 channel) | 75.0%, 77.0%, 76.0% | **76.0%** |
| `protegi_egab_v2` (which *is* the initial prompt) | 77.5% | - |

The identical prompt ranges over 6 points (74.5 to 80.5) in four draws. That is the resolution of
this experiment, and it is larger than every difference in this report. Averaged, the initial
prompt (77.3%) is *ahead* of the prompt EGAB's channel produced (76.0%); on the second paired draw
EGAB's arm is behind the baseline outright (`zeroshot -> protegi_egab`: +15/-16, p=1.00).

## Verdict

The v2 channel is a strictly better *instrument* - it elicits the belief instead of the vocabulary,
it reads its evidence by index, and it states the failure mode explicitly, where v1 merely listed
lexical attributions. That instrument did not make EGAB win on LIAR, and the earlier +2.5-point
"gain" for `protegi_egab` is now explained: the same prompt scores anywhere in a 6-point band on
this endpoint, so a single-draw 2.5-point edge carries no information.

The honest summary of EGAB on ProTeGi is therefore **no measurable effect**, and the correct next
step is not a third channel design but an evaluation protocol with the resolution to see one: fixed
prompts, several draws per arm, and a per-string filter for the inputs this endpoint silently
refuses.

Artifacts: `scripts/run_apo_liar.py` (arms `protegi_egab` and `protegi_egab_v2`),
`scripts/eval_apo_liar_prompts.py` (paired evaluation, `--arms` and repeatable `--outdir`),
`plan/egab-reflexion-20261013/run_apo_liar_v2.sh`,
`plan/egab-reflexion-20261013/apo_liar/{protegi_egab_v2,paired200,paired200_rep2}/`.
