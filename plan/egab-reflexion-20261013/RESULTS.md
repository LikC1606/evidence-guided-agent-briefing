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
