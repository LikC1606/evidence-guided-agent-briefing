# EGAB on further ScienceAgentBench-like research frameworks (round 2)

Date: 2026-09-30
Backend: WestlakeHPC `glm-flash` (OpenAI-compatible `/v1/chat/completions`, no tools)
Scope: extend the EGAB multi-framework programme beyond MLGym / RE-Bench /
mini-swe-agent-ProgramBench / ScienceAgentBench / AgentHPOBench / PMLB-mini by
applying the EGAB layer to three further research-agent frameworks and measuring
its effect with objective, executable endpoints.

Reporting standard: honest. Every endpoint below is computed from a frozen
evaluator that the agent cannot see or write; no endpoint is self-reported.
Section 2 reports two independent **negative content-control results** that change
the reading of the whole programme, so they are stated first among the findings:
EGAB's structured rendering does not beat a prose rendering of the same evidence,
and a stronger "protocol" treatment (EGAB-2) does not either.

## 1. Frameworks added

| Framework | What it measures | Objective endpoint | Status |
|---|---|---|---|
| **DS-1000** | data-science code generation (Pandas/Numpy/SciPy/sklearn/Matplotlib/PyTorch) | hidden unit tests per problem | full 2x2x2, 68 problems x 8 arms |
| **BixBench** | bioinformatics analysis over the paper's raw data capsules | benchmark `str_verifier` / `range_verifier` | 3 arms, 8 questions |
| **SciBench** | college physics/chemistry/maths problem solving | gold numeric answer, 1% tolerance | screened out (base at ceiling) |

Two design points are common to all three:

* **No tool access.** The model is called through a plain completions endpoint, so
  it cannot read the hidden tests, the dataset, or the gold file. This removes the
  leakage class that tool-using harnesses have to police.
* **Compute-matched arms.** Every arm gets the same number of model calls per
  task. A treatment arm is only credited for what the same budget buys.

### 1.1 The EGAB layer, as applied

DS-1000 uses a 2x2x2 design so the *brief content*, the *brief rendering* and the
*feedback channel* can each be separated:

|  | no feedback | feedback |
|---|---|---|
| no brief | `base` | `feedback` |
| structured (EGAB) brief | `prior` | `egab` |
| same evidence as prose | `free_text` | `free_text_feedback` |

* **brief content** = per-library method units (documentation-level idioms), with
  an explicit "the task contract overrides this" clause;
* **brief rendering** = the EGAB structured form (`prior`/`egab`) versus the
  *identical information* written as ordinary prose (`free_text`/`free_text_feedback`)
  - the contrast that isolates structure from content;
* **feedback** = the previous attempt's hidden-test failures, plus incumbent
  retention (a later round that scores worse never replaces the incumbent).

BixBench carries a `free_text` arm with the same intent.

Section 2.3 adds a second structural treatment, **EGAB-2** (`egab_v2` /
`free_text_v2`): the brief becomes a procedure with a routing table, a selection
contract and a mandatory per-unit self-check, with the prose arm receiving the
identical sentences flattened. Its content is also enriched (six "Apply when /
Do / Check" units per library instead of four), so it tests structure *and*
content richness at once.

## 2. DS-1000

Start from the 864/1000 problems whose reference solution passes in this
environment, draw three disjoint stratified samples (12 per library x 6 libraries
per seed, three seeds), and pool them: 72 problems, evaluated at three model
calls per arm per problem. `pass@1` is the first sample; `pass@budget` is the
incumbent (best hidden-test score, ties to the earlier round).

Four problems (p726 Scipy, p885 sklearn, p284 Pandas, p612 Matplotlib) repeatedly
hit backend read timeouts in at least one arm and could not be completed on the
full budget in every arm, so they are **excluded symmetrically**; every arm below
is measured on the same 68 error-free problems. Catching this mattered: an early
run of `free_text_feedback` was truncated by 429s and scored 48/72 until those
records were re-run (see section 6).

| arm | pass@1 | pass@budget | per-test pass | mean model calls |
|---|---|---|---|---|
| base | 58/68 (0.853) | 60/68 (0.882) | 93/108 (0.861) | 1.26 |
| free_text | 58/68 (0.853) | 64/68 (0.941) | 99/108 (0.917) | 1.21 |
| prior | 59/68 (0.868) | 65/68 (0.956) | 101/108 (0.935) | 1.22 |
| feedback | 57/68 (0.838) | 65/68 (0.956) | 103/108 (0.954) | 1.21 |
| egab | 61/68 (0.897) | 66/68 (0.971) | 104/108 (0.963) | 1.13 |
| free_text_feedback | 60/68 (0.882) | 66/68 (0.971) | 104/108 (0.963) | 1.15 |
| egab_v2 (EGAB-2, sec. 2.3) | 61/68 (0.897) | 67/68 (0.985) | 106/108 (0.981) | 1.15 |
| free_text_v2 (prose control for EGAB-2) | 58/68 (0.853) | **68/68 (1.000)** | 108/108 (1.000) | 1.18 |

Paired exact sign tests against `base` (two-sided):

| arm | pass@1 | pass@budget |
|---|---|---|
| free_text | 3W / 3L / 62T, p=1.00 | 4W / 0L / 64T, p=0.125 |
| prior | 5W / 4L / 59T, p=1.00 | 5W / 0L / 63T, p=0.063 |
| feedback | 3W / 4L / 61T, p=1.00 | 6W / 1L / 61T, p=0.125 |
| egab | 4W / 1L / 63T, p=0.38 | **6W / 0L / 62T, p=0.031** |
| free_text_feedback | 4W / 2L / 62T, p=0.69 | **6W / 0L / 62T, p=0.031** |
| egab_v2 | 4W / 1L / 63T, p=0.38 | **7W / 0L / 61T, p=0.016** |
| free_text_v2 | 5W / 5L / 58T, p=1.00 | **8W / 0L / 60T, p=0.008** |

`base` fails 8 of the 68 problems. Every brief-bearing arm repairs between four
and six of those eight and **breaks none of the sixty problems `base` already
solves** - and so does `feedback`. So the movement is a set of gains against zero
losses, not a redistribution of a fixed success count. The gains are modest in
absolute terms (six problems) and only two arms clear a two-sided p<0.05; the
tests are reported so the reader can weigh that.

### 2.1 Structure versus content - the negative control

Each pair below holds the *information* fixed and varies only the presentation:

| contrast | pass@1 | pass@budget |
|---|---|---|
| egab vs free_text_feedback (structured vs prose, with feedback) | 3W / 2L / 63T, p=1.00 | **0W / 0L / 68T, p=1.00** |
| prior vs free_text (structured vs prose, no feedback) | 5W / 4L / 59T, p=1.00 | 1W / 0L / 67T, p=1.00 |
| egab vs feedback (brief present vs absent, on top of feedback) | 5W / 1L / 62T, p=0.22 | 1W / 0L / 67T, p=1.00 |
| free_text_feedback vs free_text (feedback present vs absent, on top of prose) | 5W / 3L / 60T, p=0.73 | 2W / 0L / 66T, p=0.50 |

The first row is decisive for the method claim: `egab` and `free_text_feedback`
produce **identical incumbents on all 68 problems** (66/68 each, zero discordant
pairs). `prior` similarly beats `free_text` by a single problem. That is, on this
benchmark the EGAB *rendering* - the structured method units, the anchor/override
scaffolding - contributes nothing measurable over the same evidence written as
prose. Whatever gain appears over `base` is carried by the **evidence content and
the feedback window**, not by EGAB's structure or formatting.

This is a negative result for the "structure is the active ingredient" reading and
it also explains the round-1 pattern: what looked like a method-structure effect
was most plausibly the *content* of the injected prior.

### 2.2 Where the gain lives

| library | n | base | free_text | free_text_feedback | prior | feedback | egab |
|---|---|---|---|---|---|---|---|
| Numpy | 12 | 9 | 10 | **12** | 10 | **12** | **12** |
| Pytorch | 12 | 8 | 10 | 10 | **11** | 10 | 10 |
| Scipy | 11 | 10 | **11** | **11** | **11** | 10 | **11** |
| Pandas | 11 | **11** | **11** | **11** | **11** | **11** | **11** |
| sklearn | 11 | **11** | **11** | **11** | **11** | **11** | **11** |
| Matplotlib | 11 | **11** | **11** | **11** | **11** | **11** | **11** |

The effect lives in the three computational libraries (Numpy, PyTorch, SciPy) and
is absent from the three "API-shaped" ones, which `base` already solves.

Three further readings:

1. **The brief acts on the first shot.** `egab`'s *first* sample is correct on
   61/68 = 0.897 against 58/68 = 0.853 for `base`, with no feedback used. But note
   `feedback` alone is *below* `base` on the first shot (57/68): the first-shot
   lift is the evidence, not the feedback window.
2. **The feedback window converts near-misses.** `feedback` - no brief at all -
   is no better than `base` on the first shot yet ends 5 problems higher, which is
   what a current-versus-incumbent window is supposed to do.
3. **Cost-to-success improves.** The arms reach a higher incumbent in fewer calls:
   1.26 mean calls for `base` down to 1.13 for `egab`. Under a fixed budget this
   is the endpoint the method claims, and it moves with the score.

Boundary: this benchmark is close to the model's ceiling (`base` already solves
88% at budget), so the headroom is 8 problems out of 68 and the absolute gain is
+6. A harder benchmark does not automatically help - see BixBench below.

### 2.3 Testing the structure hypothesis directly: EGAB-2

Section 2.1 showed that round-2's EGAB structure changed nothing, so we built the
strongest structural treatment we could defend and re-ran the contrast
(`scripts/ds1000_protocol_v2.py`). EGAB-2 turns the brief into a *procedure*:

1. a **routing table** ("if the scaffold ... then read U#" ) placed before the units,
   so unit selection is explicit rather than inferred;
2. a **selection contract** - route to at least one and at most three units, ignore
   the rest - which round-2's flat list did not have;
3. a **mandatory self-check** - each unit carries a Check the model must confirm, and
   the continuation must open with a `# brief: U<ids>` line naming the routed units.

The content was also enriched for *both* v2 arms (six units per library instead of
four, each with an explicit "Apply when" and "Check"). `free_text_v2` receives the
identical sentences flattened into prose with no table, no unit ids and no routing
instruction, so the pair still isolates presentation.

| contrast | pass@1 | pass@budget |
|---|---|---|
| egab_v2 vs free_text_v2 (protocol vs prose, same v2 content) | 6W / 3L / 59T, p=0.51 | **0W / 1L / 67T, p=1.00** |
| egab_v2 vs egab (EGAB-2 vs round-2 structured) | 2W / 2L / 64T, p=1.00 | 2W / 1L / 65T, p=1.00 |
| egab_v2 vs free_text_feedback (EGAB-2 vs round-2 prose control) | 4W / 3L / 61T, p=1.00 | 2W / 1L / 65T, p=1.00 |

Reading, honestly:

* **EGAB-2 does not beat its own prose control.** 0 wins, 1 loss, 67 ties on
  `pass@budget`. The routing table, the selection contract and the forced
  self-check - the most structural devices in the whole programme - bought
  nothing; the prose rendering of the same content was the single best arm in the
  table (**68/68**).
* **What did help was the content.** Both v2 arms beat their v1 counterparts
  (`egab` 66 -> `egab_v2` 67; `free_text` 64 -> `free_text_v2` 68), and the v2
  pair repairs 7-8 of `base`'s 8 failures against zero regressions. Adding an
  explicit "when to apply" condition and a "what to check" step to each unit is
  the operative change; whether it is printed as a table or as prose is not.
* **A first-shot signal survives, but is not significant.** On `pass@1` the
  structured arms lead the prose arms (`egab_v2` 61/68 and `egab` 61/68 versus
  `free_text_v2` 58/68 and `free_text_feedback` 60/68), i.e. 6W/3L, p=0.51. It is
  the one direction in which structure has ever looked favourable here, it is
  underpowered, and it does not translate into a budget advantage.

So this attempt to make EGAB exceed the prose control **failed on its own
pre-registered criterion**, and we report it as such rather than redefining the
endpoint after the fact. EGAB-2 does exceed round-2's `free_text_feedback`
(67 vs 66) and `egab` (67 vs 66) by one problem, but by less than its matched
prose control, so that margin is not evidence for the structure.

## 3. SciBench (screened out)

A stratified pilot (one problem per source, 9 sources) with the `base` arm solved
**9/9** problems. These are published textbook problems, so the model plausibly
answers from memory rather than by analysis, and there is no headroom for any
prior or feedback channel to act on. We therefore did not spend the remaining
budget on a full run and report the screen instead:
`scibench/screening_base_persource1.jsonl`.

## 4. BixBench

8 questions over 6 capsules (stratified across categories, objectively verified),
three arms, three model calls per arm per question. Only `CapsuleData-*/` is
extracted into a workspace; the gold answers never touch disk.

| question | mode | native | free_text | egab | gold |
|---|---|---|---|---|---|
| bix-16 (Spearman % significant) | range | **Y** | **Y** | **Y** | (20, 25) |
| bix-16 (strongest negative corr. gene) | str | n | n | n | CDKN1A |
| bix-18 (colony-area ratio) | range | n | n | n | (25, 30) |
| bix-20 (benign CHIP proportion) | range | n | n | n | (0.80, 1.00) |
| bix-22 (gene length vs expression) | range | n | n | n | (0.045, 0.055) |
| bix-26 (KEGG pathways) | str | n | n | n | 3 |
| bix-27 (consensus-cluster samples) | range | n | n | n | (160, 180) |
| bix-27 (PCA variance) | range | n | n | n | (88, 89) |

| arm | incumbent correct | programs that ran | mean rounds | backend timeouts |
|---|---|---|---|---|
| native | 1/8 | 6/8 | 2.50 | 2 |
| free_text | 1/8 | 6/8 | 2.50 | 2 |
| egab | 1/8 | 5/8 | 2.25 | 3 |

Paired sign tests: `free_text` 0W/0L/8T (p=1.0), `egab` 0W/0L/8T (p=1.0) on both
endpoints. **No effect is detectable.** All three arms solve exactly the same
single question and fail the other seven.

Reading: this is a capability floor, not a null that flatters either side. The
agent can open the right files and run a pipeline (`ran_any` 5-6 of 8), but the
analysis is hard: on the strongest-negative-correlation question every arm
answered `CCND1` where the gold answer is the related `CDKN1A` - the method was
right and the data handling was not. Two of the eight questions (`bix-27`
consensus clustering, `bix-22` gene-length correlation) are exactly the kind of
multi-step filtering problem an advisory brief should help with, and the briefs
did not help on either.

Caveats: 2-3 of 8 questions per arm were truncated by repeated LLM read timeouts
(240 s x 5 retries) and are counted as failures above; excluding them gives
1/6, 1/6 and 1/5 - still identical. The brief-leakage audit flagged one program,
which on inspection is a false positive: it names an absolute path inside its own
workspace. Genuine attempts to read the gold answer, the question file or the
capsule notebooks: **0**.

## 5. Cross-framework read

| framework | endpoint | base | best treatment | effect | verdict |
|---|---|---|---|---|---|
| DS-1000 | pass@budget, 68 problems | 0.882 | **1.000** (free_text_v2) | 8 paired wins, 0 losses, p=0.008 | significant, no regressions |
| DS-1000 | structure contrast (round 2) | - | egab vs free_text_feedback | 0W/0L/68T (identical incumbents) | **negative: rendering adds nothing** |
| DS-1000 | structure contrast (EGAB-2) | - | egab_v2 vs free_text_v2 | 0W/1L/67T | **negative again: protocol loses to its prose control** |
| BixBench | objective accuracy, 8 questions | 0.125 | 0.125 | 0W/0L/8T | null - capability floor |
| SciBench | gold numeric answer, 9-problem pilot | 1.000 | not run | - | no headroom; screened out |

Put together with round 1 (ScienceAgentBench, MLGym, RE-Bench, ProgramBench) the
picture is now narrower than round 1 alone suggested:

1. **What pays is task-specific evidence, not EGAB's structure.** On DS-1000 a
   prose rendering of the same method units is statistically indistinguishable
   from the EGAB-structured rendering (identical incumbents, 0 discordant pairs),
   and a deliberately stronger structural treatment (EGAB-2: routing table +
   selection contract + forced self-check) *lost* to its own prose control
   (0W/1L/67T). The lift over `base` is real but it is a *content* effect: the
   brief supplies non-obvious, task-specific practice that the base model lacks.
2. **The feedback window is a second, separate source of lift.** `feedback` (no
   brief) matches every brief-bearing arm at budget, and converts first-shot
   near-misses into incumbents. Its effect is also not attributable to structure.
3. **The size of any effect is set by the remaining headroom.** SciBench is the
   limit case (9/9 with no brief at all). DS-1000 sits just below it, and the
   significant +6/68 is roughly the gap the base model leaves open.
4. **It does not pay where the task is far above the model.** BixBench is the
   capability floor: every arm lands on 1/8.
5. **Where it does act, it acts on efficiency as well as score.** DS-1000 treatment
   arms reach a higher incumbent in fewer model calls - 1.26 for `base` against
   1.13-1.18 for the brief arms - the cost-to-success claim, surviving a fixed budget.
6. **Enriching the evidence keeps paying; enriching the structure does not.** Adding
   an explicit "apply when" and "check" line to each unit moved both v2 arms to the
   top of the table (67 and 68 of 68), while the structural wrapper around the same
   text moved nothing.

The honest summary of round 2: EGAB is not a general improvement layer over a
fixed proposer, **and its distinctive structured rendering is not the reason it
helps where it helps**. What the experiments support is a narrower claim - an
injected, task-specific evidence brief plus a public-feedback window raises a
budgeted search when there is headroom, and the brief's information content, not
its presentation, is doing the work. Two independent structural treatments (the
round-2 units and the EGAB-2 protocol) each failed to beat a matched prose control;
the only change that raised the ceiling was adding more, better-specified evidence.

## 6. Limitations

* **The structure/content contrast is the load-bearing caveat.** `free_text` and
  `free_text_v2` render the same sentences with the scaffolding stripped, so the
  pairs isolate presentation, but the arms are still different strings and could
  differ in tokenisation or emphasis. Two structural designs failed to beat their
  prose controls, so the honest reading is that the *measured* structured advantage
  is nil here, not that structure can never matter.
* **DS-1000 is saturated for the best arm.** `free_text_v2` reaches 68/68, so no
  arm can show a higher score on this problem set and the remaining headroom for any
  structure contrast is zero on the top arm. A decisive structure test needs either a
  harder benchmark or a much larger problem set, not another re-rendering.
* `glm-flash` is a single backend; nothing here separates the brief's effect from
  the proposer's willingness to follow it.
* DS-1000 is evaluated at n=68 problems, BixBench at n=8 questions. The DS-1000
  effect clears a two-sided exact sign test at p=0.031 for two of five treatment
  arms and sits at p=0.06-0.13 for the rest; it is a +6-problem change on a
  benchmark the base model already solves at 88%. Multiple arms are compared and
  no multiplicity correction is applied.
* **Infrastructure attrition, handled explicitly.** Four DS-1000 problems were
  dropped because they repeatedly hit backend read timeouts in at least one arm;
  they are excluded from every arm, so no arm is penalised relative to another.
  During collection one `free_text_feedback` pass was throttled (HTTP 429) and
  scored 48/72 before the truncated records were detected and re-run; the reported
  number is from the error-free pass. Raw `runs_*.jsonl` retain the per-attempt
  error fields so the audit is reproducible.
* Library-version drift: DS-1000 was authored against older library versions. We
  calibrated by requiring the reference solution to pass (864/1000) and sampled
  only from those, so version drift cannot be confused with agent behaviour.
* The BixBench capsule notebooks (the paper's own executed analysis) are never
  extracted into a workspace, and every agent program is audited for attempts to
  read outside the working directory; the audit result is reported in section 4.
* Two of the 14 selected BixBench questions need R/Bioconductor (`bix-26`
  enrichment, `bix-49` apeglm shrinkage) and are excluded from the analysis
  because no R toolchain exists on this host.

## 7. Reproducing

All drivers are committed under `scripts/` and share one client
(`scripts/egab_llm_client.py`) that talks to the WestlakeHPC
OpenAI-compatible endpoint using the key in `~/.codex/auth.json`.

```bash
PY=artifacts/bixbench-venv2/bin/python          # analysis sandbox for agents
CLIENT=artifacts/pmlbmini-venv/bin/python       # driver interpreter

# DS-1000: 6 arms x 72 problems, 3 model calls each
# (three disjoint stratified samples, pooled; results append to the same file)
for SEED in 20260929 20260930 20261001; do
  for ARM in base free_text free_text_feedback prior feedback egab egab_v2 free_text_v2; do
    $CLIENT scripts/run_ds1000_egab.py --arm $ARM \
        --per-library 4 --seed $SEED --rounds 3 --jobs 2
  done
done

# BixBench: 3 arms x 8 questions, 3 model calls each
$CLIENT scripts/run_bixbench_egab.py --prepare --per-category 2 --max-questions 8
$CLIENT scripts/run_bixbench_egab.py --arm {native,free_text,egab} \
    --per-category 2 --max-questions 8 --rounds 3 --jobs 1

# SciBench screen (base arm only)
$CLIENT scripts/run_scibench_egab.py --arm base --per-source 1 --rounds 1

# aggregation (writes analysis.json / analysis.md, incl. the structure contrasts)
$CLIENT scripts/analyze_multiframework_r2.py
```

The driver is resumable: re-running an arm skips problems already in its
`runs_*.jsonl`, so a run interrupted by the harness can simply be relaunched.
Records whose attempts all carry `error` fields should be pruned and re-run (or
excluded) before analysis; `analyze_multiframework_r2.py` excludes the four
affected DS-1000 problems symmetrically.

Supporting modules: `scripts/ds1000_eval.py` (isolated unit-test runner),
`scripts/ds1000_protocol_v2.py` (EGAB-2 protocol brief and its prose renderer),
`scripts/scibench_eval.py` (numeric answer check), `scripts/bixbench_tasks.py`
(task selection, briefs, official-style verifiers).

Environment notes: `artifacts/external` and `artifacts/pmlbmini-venv` are
symlinks into the pre-existing `data/EGABnew` checkout, which holds the heavy
third-party checkouts. `artifacts/bixbench-venv2` is a purpose-built analysis
sandbox (numpy/pandas/scipy/scikit-learn/statsmodels/openpyxl/matplotlib) used to
execute agent-written programs. Python 3.10, no GPU, no Docker required.

Concurrency: the shared WestlakeHPC account tolerates about six concurrent
requests (16 concurrent probes gave 10x200/6x429). The client takes one of
`EGAB_LLM_SLOTS` file-lock slots per call, so several arm processes can share the
budget safely; runs with `--jobs 4` produced appreciable 429 attrition, so
`--jobs 2` is the safe setting. Long-running runs must be started as a foreground
session because background processes are reaped in this environment.
