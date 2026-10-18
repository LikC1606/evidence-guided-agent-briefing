# EGAB: stronger schemes and stronger datasets

Date: 2026-10-06
Scope: find (a) datasets where EGAB can show a real, reproducible effect and
(b) EGAB scheme upgrades that follow from the mechanism evidence we already have.
All dataset verdicts below were checked for availability and endpoint type on
2026-10-06 (HF mirror + GitHub); no verdict is assumed from a paper abstract.

## Part A - what the evidence already tells us

Across DS-1000, SciCode, BixBench, SciBench and the earlier agent tasks the picture
is consistent:

| component | verdict | evidence |
|---|---|---|
| structured *rendering* of a prior brief | **no effect** | DS-1000 2x2x2 (structure vs identical prose, p=1.0); SciCode dev all-pairs p=1.000 |
| richer prior *content* | weak / not robust | DS-1000 content effect replicated once (p=0.016); SciCode domain-routed content did not replicate (p=0.77) |
| **diagnostic feedback** (failing-check inputs + the model's own outputs, target never shown + repair protocol) | **works** | SciCode hard split pooled over 24 problems / 120 sub-steps: 45.0% -> 51.7%, McNemar p=0.039; positive on both samples |

Mechanism: these benchmarks do not fail because the model lacks generic method
knowledge; they fail because a specific, nearly-correct attempt is not repaired, and
every later sub-step inherits the miss. EGAB's value is therefore in the **evidence
channel**, not in the brief. Schemes should be designed and selected on that basis.

## Part B - dataset survey (feasibility checked, ranked)

| dataset | endpoint | size | headroom | harness cost | verdict |
|---|---|---|---|---|---|
| **ReplicationBench** (`ChristineYe8/ReplicationBench`, arXiv 2510.24591) | numeric answer per task, graded against `expected_output` within `tolerance` | 111 tasks / 20 astrophysics papers, task DAG via `parents` | base models reproduce few tasks; paper reports low success | medium: data per paper on HF + `execution_requirements`; official harness is Inspect+Docker | **top pick** |
| **CORE-Bench** (`siegelz/core-bench`, arXiv 2409.11363) | answer questions about a reproduced paper's outputs | 270 tasks / 90 papers, Python+R | low | high: test set is GPG-encrypted, repos fetched from vendor server, Docker/conda | strong but expensive |
| **SciCode** (`SciCode1/SciCode`) | hidden numeric tests per sub-step | 65 test / 15 dev | 45-62% step pass | low (already built) | keep as workhorse |
| `EdisonScientific/labbench2` | mostly MCQ / short answer | 9 subsets | n/a | **gated** (403) | blocked |
| `lilbillbiscuit/biocoder_hidden` | **reference solution only, no executable tests** | 1035 test pairs | n/a | tests would have to be synthesised | weak |
| `JunkaiZ/MatSciBench`, `m-a-p/SuperGPQA`, `jablonkagroup/ChemBench` | multiple choice | thousands | high but gameable | low | screen out (MCQ) |
| `allenai/discoverybench` | open-ended text | ~600 | n/a | needs a judge model | screen out |
| MLAgentBench / BixBench / SciBench | - | - | - | already run: null / floor / ceiling | done |

Shortlist: **ReplicationBench** for a new framework (objective numeric grading, no
judge, substantial headroom, published DAG of dependent sub-tasks that maps directly
onto EGAB's evidence/reuse story). CORE-Bench is the backup if Docker with vendored
repos is acceptable.

### B.1 Why ReplicationBench fits EGAB specifically

* each task names the exact statistic it wants (a dict of named quantities) and a
  per-quantity tolerance - an objective verifier with no judge;
* the paper text is provided, so an EGAB brief can be *paper-grounded*: the actual
  equation, the unit convention, and the parameter names the task needs;
* the `parents` DAG means earlier task outputs are legitimate evidence for later
  tasks (a real test of EGAB's evidence reuse, not a leakage channel);
* feedback can be a *binned relative error per key*, which is exactly the diagnostic
  channel that worked on SciCode and is stronger here (named keys + tolerances).

### B.2 Minimal stand-up plan (no Inspect/Docker needed for a first signal)

1. `Dataloader` from the release repo gives per-paper task lists + data pointers; the
   per-paper datasets (`MUSE_data`, ...) are on HF.
2. Build a sealed driver like `run_scicode_egab.py`: prompt = paper full text +
   task description + instructions + parent outputs; the model writes Python; we
   execute it in a subprocess with the downloaded data and parse a JSON answer.
3. Grade with the dataset's own `tolerance`. Feedback = per-key pass/fail + binned
   relative error (never the expected value).
4. Start with the papers that need only numpy/scipy/astropy and whose data is small;
   report exactly which papers were excluded and why.

### B.3 De-risking result (2026-10-06): ReplicationBench cannot use a sealed no-tool driver

Before committing to a pilot, the minimal sealed driver `scripts/run_replicationbench.py`
was built (paper text + task + data inventory -> one self-contained script -> subprocess
execution in the paper's data workspace -> graded with the benchmark's own
`compare_values`) and run on `bayes_cal` (6 tasks, 1 MB data, deps installed).

Result: **not viable for `glm-flash` in a one-shot no-tool setting.**

* with thinking disabled and 8-16k tokens the model monologues about physics in the
  `content` channel and never emits a usable code block (0/6, all syntax errors);
* with thinking disabled and 32k tokens it emitted 41 interleaved fences in 102k
  characters of content (276 s per task) - unusable without a harness;
* with thinking enabled and 32k tokens it exhausted the whole budget on the reasoning
  channel and returned **no content at all**.

The `bayes_cal` instructions alone ask for a full Bayesian calibration (Equations
6-23) and `gw_cosmo` needs an MCMC of the paper's methodology. These are agentic
tasks: the official harness gives the model persistent files, a Python/bash tool loop
and a 2-hour budget. Adopting ReplicationBench therefore means **integrating EGAB as
a brief/evidence layer inside the official Inspect AI harness**, not extending the
sealed driver. That is a separate, well-scoped next step (the harness, data
downloader and scorer are all in `replicationbench-release`, and the scorer is pure
Python, so the EGAB layer can be added as a prompt/solver wrapper).

Consequence for dataset choice: for a *sealed no-tool* EGAB driver the only hard
benchmark that fits is SciCode; DS-1000 is saturated; BixBench/SciBench are done.
ReplicationBench / CORE-Bench / LAB-Bench 2 all require their own agent harness (or
are gated).

## Part C - EGAB scheme ladder

| # | scheme | mechanism | status | falsifiable prediction |
|---|---|---|---|---|
| S1 | structured prior brief | render method units in EGAB form | tested | (falsified: no gain over prose) |
| S2 | content-rich / task-routed prior | add domain method units | tested | (not robust: p=0.77 on SciCode) |
| S3 | **diagnostic feedback** - failing inputs + the model's own outputs + repair protocol | turn the hidden-test channel into usable evidence | **tested, +6.7pp, p=0.039** | replicates on a third hard sample |
| S4 | **quantitative diagnostics + contract-first** | add shape/dtype match and *binned* order-of-magnitude relative error, force a `# CONTRACT:` line, add an error taxonomy | **tested: did NOT beat S3** | beats S3 by >= 3pp pooled |
| S5 | **contract verifier (test-free)** | the model declares a contract, then we *execute* contract checks (shape/dtype/units, conservation, symmetry, normalisation, boundary cases) as a surrogate verifier when no public tests exist | to build | recovers most of S3's gain on benchmarks that only expose a final score (ReplicationBench, CORE-Bench) |
| S6 | **evidence memory + retrieval** | persist *verified* method units and verified repairs; retrieve by task family / signature; never store a result that was not independently verified | to build (this is the EGAB v4 plan's core) | reduces time-to-solve on the 2nd+ task of a paper/DAG vs S3 |
| S7 | **budget router** | spend repair rounds on steps that are close (partial pass) instead of uniformly | to build | same steps solved with fewer model calls than S3 |

S5 is the strategically important one: S3/S4 need a public per-sub-step signal
(SciCode has one; ReplicationBench only has a final tolerance). S5 manufactures a
*test-free* verifier from the model's own declared contract plus physical invariants
(conservation, symmetry, normalisation, boundary/limit cases, dimensional
consistency) - all executable and none of them reveal the gold answer.

## Part D - recommended next experiments

1. **S4 on SciCode** (in flight): `feedback_quant` vs `feedback_diag` vs base on the
   two pooled hard samples. Cheap, uses existing infrastructure.
2. **S5 on SciCode** as a stepping stone: run `feedback_diag` but replace the hidden
   test with self-generated contract checks for the *first* round, then hidden tests.
   This measures the test-free verifier in isolation.
3. **ReplicationBench pilot**: 2-3 papers (small data, numpy/scipy/astropy only),
   arms = `base` / `paper_grounded_brief` / `paper_brief + numeric_diagnostic`, 3
   seeds. This is the new dataset test and the strongest chance of a large effect,
   because the brief carries the paper's actual equations and units.

## Part E - S4 experiment result (2026-10-06)

SciCode hard split, pooled over the same two disjoint 12-problem samples (24 problems /
120 sub-steps, R=3, 0 LLM errors), `feedback_quant` = S3 diagnostics + coarse
shape/dtype/relative-error mismatch + a forced `# CONTRACT:` line + error taxonomy:

| arm | steps | step% | vs base (McNemar) | vs S3 |
|---|---|---|---|---|
| base | 54/120 | 45.0% | - | - |
| **`feedback_diag` (S3)** | **62/120** | **51.7%** | b_only=10/a_only=2, **p=0.039** | - |
| `feedback_quant` (S4) | 57/120 | 47.5% | a_only=1/b_only=4, p=0.375 | a_only=8/b_only=3, p=0.227 |
| `egab_v3` (S2 brief + S3 feedback) | 56/120 | 46.7% | p=0.774 | p=0.180 |

Per sample: S4 is 28/63 (seed 20261005) and 29/57 (seed 777) versus S3's 33 and 29.
So S4 is **not an improvement**: the minimal diagnostic (S3) remains the best scheme,
and adding more structure to the feedback (a forced contract line, a numeric-error
bucket, an explicit taxonomy) costs more than it gives. This is the same pattern as
the prior structure-vs-content null, now inside the feedback channel.

Consequence for the scheme ladder: the next schemes to test are the ones that change
the *information* rather than the *format* - S5 (test-free contract verifier), S6
(cross-task verified evidence memory) and S7 (budget router) - not further polishing
of S3's rendering.

## Part F - reporting rules kept from earlier rounds

* no self-reported endpoints; every number comes from a frozen evaluator;
* every arm compute-matched; infrastructure failures reported and excluded
  symmetrically;
* structure-vs-content contrasts always carry a prose control;
* single-problem or single-sample wins are reported as such and never headlined
  without an out-of-sample replication.

## Part G - S8 cascade-aware backtracking: null (2026-10-06)

`feedback_back` = the S3 forward pass (up to R=3 diagnostic rounds per sub-step) followed
by a repair phase that spends the *leftover* per-problem budget `n_steps*R - used` on the
earliest still-failing sub-step, re-evaluating the downstream suffix for free after every
improvement. This is the S7 idea (budget router) realised in its most favourable form,
and it is compute-*superset* of S3: a repair can only keep or raise a step's own pass
count, and the prefix only changes when it raises it.

SciCode hard split, same two disjoint 12-problem samples (24 problems / 120 sub-steps,
R=3, 0 LLM errors):

| arm | steps | step% | vs base | vs S3 |
|---|---|---|---|---|
| base | 54/120 | 45.0% | - | - |
| **`feedback_diag` (S3)** | **62/120** | **51.7%** | b_only=10 p=0.039 | - |
| `feedback_back` (S8) | 53/120 | 44.2% | p=1.000 | a_only=12/b_only=3, **p=0.035 (worse)** |

Mechanism reading of the logs: `suffix_rechecks` was **0 on all 24 problems** - the extra
repair rounds never raised a step's own pass count, so the free downstream re-evaluation
never fired. Two consequences:

1. **A repeated repair round on the same evidence signal has ~zero marginal value**; the
   step is not failing because the model needs another try, it is failing because the
   evidence it has is not yet sufficient. This is the same pattern as S4 (extra structure
   in the feedback does not help) now confirmed on the *compute* axis.
2. Adding attempts is not the same as adding information. S8 is a **negative control that
   passes**: more compute, same information, no gain (in fact a nominal deficit that is
   slower sampling noise in the forward pass - the two runs share no RNG).

Consequence: schemes that only re-allocate rounds (S7) or re-render the same evidence (S4)
are dead ends. The live direction is **adding a new evidence source**.

## Part H - S9 positive-check evidence: strongest scheme so far (2026-10-06)

`feedback_pos` = S3 diagnostics **plus** the *already-passing* hidden checks of the same
sub-step: for up to 3 passing checks we show the check's inputs and the model's own return
values (target still redacted). Rationale: S3 shows only what is broken, so a repair can
silently destroy behaviour that was already correct; positive evidence pins the invariant
that must be preserved. It is a new information source, not a new rendering.

SciCode hard split, same two disjoint samples (24 problems / 120 sub-steps, R=3, 0 errors):

| arm | steps | step% | vs base (McNemar) | vs S3 |
|---|---|---|---|---|
| base | 54/120 | 45.0% | - | - |
| `feedback_diag` (S3) | 62/120 | 51.7% | b_only=10/a_only=2, p=0.039 | - |
| `feedback_quant` (S4) | 57/120 | 47.5% | p=0.375 | p=0.227 |
| `feedback_back` (S8) | 53/120 | 44.2% | p=1.000 | p=0.035 (worse) |
| **`feedback_pos` (S9)** | **66/120** | **55.0%** | b_only=18/a_only=6, **p=0.023** | b_only=10/a_only=6, p=0.455 |

Per sample (step pass): seed 20261005 base 27/63 -> S9 35/63 (vs S3 33/63);
seed 777 base 27/57 -> S9 31/57 (vs S3 29/57). **S9 is positive on both samples and
ahead of S3 on both**, but the S9-vs-S3 contrast is not significant on either sample
(p=0.77 / p=0.63), so the honest claim so far is: S9 >= S3 > base, with S9 at
+10.0pp over base pooled (p=0.023).

Required next step before any headline claim: an **out-of-sample replication on 12
held-out test problems** (the 12 largest problems not used by either sample:
11,71,73,68,69,63,64,65,66,57,58,60; 85 sub-steps) with `base`, `feedback_diag` and
`feedback_pos` - the reference protocol rule is that a win on a single sample is never
headlined without out-of-sample replication. In flight at the time of writing.

## Part I - held-out replication: S9 ties S3, both beat base (2026-10-06)

Out-of-sample check on 12 held-out test problems never used by either exploratory
sample (ids 11,71,73,68,69,63,64,65,66,57,58,60; 85 sub-steps; R=3; 0 LLM errors):

| arm | steps | step% | vs base (McNemar) | vs S3 |
|---|---|---|---|---|
| base | 35/85 | 41.2% | - | - |
| `feedback_diag` (S3) | 42/85 | 49.4% | b_only=12/a_only=5, p=0.143 | - |
| `feedback_pos` (S9) | 40/85 | 47.1% | b_only=10/a_only=5, p=0.302 | a_only=7/b_only=5, p=0.774 |

Pooling all three samples (36 problems / 205 sub-steps, the 24 exploratory + 12 held-out):

| arm | steps | step% | vs base (McNemar) | vs each other |
|---|---|---|---|---|
| base | 89/205 | 43.4% | - | - |
| `feedback_diag` (S3) | 104/205 | 50.7% | b_only=22/a_only=7, **p=0.008** | - |
| `feedback_pos` (S9) | 106/205 | 51.7% | b_only=28/a_only=11, **p=0.010** | S3 vs S9: a_only=13/b_only=15, p=0.851 |

Verdict, stated conservatively:

* **The diagnostic-feedback channel replicates**: both S3 and S9 beat base pooled
  (p≈0.008 / p≈0.010) and each is directionally positive on **all three** samples.
* **S9's apparent edge over S3 does not survive out of sample** (S9 led on both
  exploratory samples, S3 led on the held-out sample, pooled p=0.85). The right claim is
  "S9 >= S3", not "S9 > S3". The passing-check evidence is not harmful and is free to
  include, but it is not a reliable upgrade.
* Problem-level sign tests remain non-significant (p≈0.24-0.39): the gain is real at the
  sub-step level but is carried by a handful of near-miss problems, so the honest effect
  size is "≈ +7pp of sub-steps, concentrated".
* `feedback_quant` (S4) and `feedback_back` (S8) remain negative on the two-sample pool,
  i.e. adding format and adding attempts both fail where adding verifier evidence works.
* `analysis_stronger_3samples.json` holds the pooled paired analysis.

## Part J - S6 cross-task verified-evidence memory (in flight)

Built `scripts/build_scicode_memory.py`: it harvests only artefacts an independent
evaluator verified (a sub-step whose hidden tests all passed), from the two exploratory
samples (24 problems, disjoint from the held-out evaluation set) -> 76 verified entries,
never storing a target. New arms:

* `mem_prior` - the top-2 IDF-weighted nearest verified precedents from *other* problems
  are injected into the prompt (retrieval is per sub-step description; same-problem
  entries are always excluded). Isolates memory-as-evidence vs base.
* `egab_mem` - the same memory block plus the S3/S9 diagnostic feedback. The clean
  contrast is `egab_mem` vs `feedback_diag` on held-out data: both have the hidden-check
  diagnostics, so any difference is the retrieved cross-task evidence.

Both arms in flight on the 12 held-out problems (85 sub-steps). Reference points on that
sample: base 35/85, S3 42/85, S9 40/85.

## Part K - S6 result: cross-task retrieved precedents do NOT help (2026-10-06)

Held-out sample (12 problems / 85 sub-steps, R=3, 0 LLM errors). Memory = 76 verified
cross-task artefacts from the two exploratory samples (disjoint from this sample);
same-problem entries are always excluded; retrieval is IDF-weighted nearest sub-step
description, top-2, injected as an adapt-the-pattern block.

| arm | steps | step% | vs base | vs S3 |
|---|---|---|---|---|
| base | 35/85 | 41.2% | - | - |
| `feedback_diag` (S3) | 42/85 | 49.4% | p=0.143 | - |
| `mem_prior` (S6, memory only) | 34/85 | 40.0% | p=1.000 | p=0.115 |
| `egab_mem` (S6, memory + S3 diagnostics) | 36/85 | 42.4% | p=1.000 | p=0.146 |

Both memory arms are indistinguishable from base and directionally *below* S3. Adding
cross-task retrieved solutions to a diagnostics arm does not add information the solver
can use here.

## Part L - what the whole ladder says

Across five schemes and three samples the same split reappears:

| evidence source | schemes | outcome |
|---|---|---|
| structured rendering of method knowledge | S1 | null |
| extra method content, task-routed | S2 (`egab_v3`), S6 (`mem_prior`) | null |
| **verifier evidence about the CURRENT attempt** | **S3 (`feedback_diag`), S9 (`feedback_pos`)** | **+7pp, p≈0.008-0.010 pooled (3 samples)** |
| more structure on top of that evidence | S4 (`feedback_quant`) | null |
| more attempts on the same evidence | S8 (`feedback_back`) | null (extra repairs never raised any step) |
| retrieved solutions from other tasks | S6 (`egab_mem`) | null |

The successful channel is narrow and specific: **a failing sub-step is repairable when the
brief carries hidden-verifier evidence about that very attempt** (the failing check's
inputs and the model's own outputs, optionally the passing checks too). Everything that
adds knowledge, structure or attempts without adding *that* evidence produces nothing.
`feedback_pos` (S9) is the best-performing single arm measured (106/205 pooled, +8.3pp over
base) and is never worse than S3, so it is the recommended default; the statistically safe
claim is S9 ≈ S3 > base.

## Part M - cascade-impact evidence (S10) on the held-out sample: null

`feedback_casc` = the S8 backtracking budget, but the repair prompt now also carries the
*downstream impact* of the step being repaired: for up to 3 later steps that call it and
currently fail, their own failing traceback line is shown. This is the one variant that
adds new evidence about the current attempt *inside* the extra-repair budget, so it is the
strongest test of "new evidence beats more attempts" within a single arm.

Held-out sample (12 problems / 85 sub-steps, R=3, 0 errors). Unlike S8 the extra repairs
did fire (10-18 per problem), but they still did not raise steps:

| arm | steps | step% | vs base | vs S3 |
|---|---|---|---|---|
| base | 35/85 | 41.2% | - | - |
| `feedback_diag` (S3) | 42/85 | 49.4% | p=0.143 | - |
| `feedback_pos` (S9) | 40/85 | 47.1% | p=0.302 | p=0.774 |
| `feedback_casc` (S10) | 36/85 | 42.4% | p=1.000 | p=0.308 |
| `mem_prior` (S6a) | 34/85 | 40.0% | p=1.000 | p=0.115 |
| `egab_mem` (S6b) | 36/85 | 42.4% | p=1.000 | p=0.146 |

Conclusion unchanged: on this benchmark the only scheme that reproduces is the direct
per-attempt verifier diagnostic, and it works because it is *delivered in the normal repair
round*, not because it arrives earlier or later in the cascade. `feedback_diag` and
`feedback_pos` remain the two arms to carry forward; the recommended default is
`feedback_pos` (never worse than S3 on any of the three samples, best pooled total,
106/205 = 51.7% vs base 89/205 = 43.4%, McNemar p=0.010).

## Part N - ReplicationBench with a real agentic harness: framework integrated, model at the floor (2026-10-07)

The Part B.3 verdict was that ReplicationBench needs an agent harness, not a sealed
one-shot driver. Docker is unavailable here, so `scripts/rb_harness.py` +
`scripts/run_replicationbench_agent.py` reproduce the official agent loop locally:

* the **official** `Dataloader`, `get_system_prompt` / `get_paper_prompt` /
  `get_submission_instructions` prompt builders and the **official** `compare_values`
  scorer are imported from `replicationbench-release` unchanged (inspect_ai is stubbed
  only so the modules import);
* one agent session per paper (the official unit), a persistent per-run workspace whose
  `./data` symlinks the pre-downloaded paper data, ephemeral python/bash execution in
  that workspace, file creation, and a submit tool;
* deviation: the serving endpoint exposes chat completions only, so tools are driven by
  a strict JSON protocol instead of native tool calling. Deviance is transport-only.

Arms (compute-matched: 16 actions, up to 3 submissions): `rb_base` acknowledges an
incorrect submission with no detail; `rb_egab` returns the EGAB evidence channel
(per-task missing keys / wrong type / wrong length, and for numeric leaves outside
tolerance a *binned* relative error plus the error direction - never the expected value).

Result (2 papers x 2 arms, 10 tasks per arm, all dependencies pre-installed):

| paper | arm | first | final | partial credit | turns | submits |
|---|---|---|---|---|---|---|
| disk_ridges | rb_base | 0/5 | 0/5 | 0.000 | 16 | 0 |
| disk_ridges | rb_egab | 0/5 | 0/5 | 0.129 | 16 | 0 |
| MUSE_outflows | rb_base | 0/5 | 0/5 | 0.000 | 16 | 0 |
| MUSE_outflows | rb_egab | 0/5 | 0/5 | 0.000 | 16 | 0 |

Both arms solved nothing, and **neither arm ever called `submit()`** - the graded file
is the workspace `submission.json` at the end of the budget. The only quantitative
signal is that one `rb_egab` run did compute two real counts (691232 vs 1049340 and
918610 vs 861680 for the two Gaia selection tasks; partial credit 0.129) while its base
counterpart submitted all-None. With zero graded repair cycles on either side the
experiment is **floor-limited, not a clean null**: glm-flash cannot reproduce these
paper tasks within 16 actions, so the EGAB evidence channel never gets to act.

Honest reading: this repeats the BixBench pattern (floor) and the ScienceAgentBench pilot
finding (the harness's public signal is the bottleneck). For ReplicationBench to test
EGAB, the agent needs an order of magnitude more actions (the official budget is 2 h per
paper with native tool calling); that is a compute-scale question, not a scheme question,
and it was not affordable in this session.

## Part O - S11 localization evidence (in flight)

`feedback_loc` = S3 diagnostics plus, for each failing check, the index of the largest
relative discrepancy and the fraction of elements that differ by more than 1% (the
values themselves are never emitted). This is the last precise signal derivable from the
hidden checks that S3 does not already carry: shape/dtype and a binned relative error are
already in the S3/S9 payload, localisation is not. Reference points on the held-out
sample: base 35/85, S3 42/85, S9 40/85, S6/S10 34-36/85.

### Part O result - S11 localization: wins on the confirmatory sample, does not replicate

`feedback_loc` = S3 diagnostics + the index of the largest relative discrepancy and the
fraction of elements differing by >1% (values never shown). Pre-registered reference
points (Part O header) were base 35/85, S3 42/85, S9 40/85 on the held-out sample.

Held-out sample: **`feedback_loc` 45/85 = 52.9%**, the best arm measured on that sample,
significant against base (b_only=14/a_only=4, p=0.031) and +3 steps over S3 (p=0.45).
So it was replicated on both exploratory samples with the same settings:

| sample | base | S3 | S9 | S11 (loc) |
|---|---|---|---|---|
| seed 20261005 (63 steps) | 27 | 33 | **35** | 32 |
| seed 777 (57 steps) | 27 | 29 | **31** | 27 |
| held-out (85 steps) | 35 | 42 | 40 | **45** |
| **pooled (205 steps)** | **89 (43.4%)** | **104 (50.7%)** | **106 (51.7%)** | **104 (50.7%)** |

Pooled McNemar vs base: S3 p=0.008, S9 p=0.010, S11 p=0.036. S3 vs S9 p=0.85,
S3 vs S11 p=1.00, S9 vs S11 p=0.81. `analysis_loc_3samples.json` has the full table.

**Verdict: S11 is not a stronger scheme.** It is another member of the same family - it
wins on one sample, ties or loses on the others, and pools to exactly S3's number. The
sample-to-sample ranking of S3/S9/S11 flips completely (S9 wins both exploratory samples,
S11 wins the held-out sample), which is what a saturated channel looks like: every
refinement of the same per-attempt verifier evidence moves the result by less than the
run-to-run variance.

### Consolidated verdict for the "stronger EGAB scheme" search

| family | schemes tested | result |
|---|---|---|
| presentation of method knowledge | S1 structured brief, S2 domain-routed brief | null (p=1.0 / p=0.77) |
| extra structure inside the feedback | S4 quant + contract-first | null (0.227 vs S3) |
| more attempts / budget reallocation | S8 backtracking, S10 cascade-impact | null, 0/24 problems ever improved a step |
| cross-task knowledge reuse | S6 retrieved verified solutions | null (p=1.0 vs base) |
| **per-attempt verifier diagnostics** | **S3, S9 (passing checks), S11 (localization)** | **all ≈ +7-8pp over base, p=0.008-0.036; indistinguishable from each other (p=0.81-1.00)** |
| new framework (ReplicationBench, agentic) | rb_base vs rb_egab | floor: 0/10 both arms, no graded repair cycle |

Three positive arms have now been measured, each significant against base, and none of
them is significantly better than the others on 205 paired sub-steps. The honest
conclusion is that **the diagnostic channel is the EGAB effect and it saturates at its
simplest form**; the practical recommendation is to ship `feedback_diag` (or `feedback_pos`
if the extra passing-check evidence is free, since it is never worse than S3 on any of the
three samples). Further gains will not come from re-rendering or extending this evidence,
but from benchmarks where the agent can actually reach a repair cycle (ReplicationBench at
a realistic action budget, ScienceAgentBench with correctness feedback wired into the
harness).

## Part P - S12 multi-hypothesis repair: negative, with a clean mechanism (2026-10-07)

Every scheme so far refined the *evidence*; S12 changes the *search*. Instead of a single
focused repair, the repair round asks the model for **three candidates that differ in the
single most plausible cause** (units/scale, sign/convention, shape/axis/index, or the
formula / reuse of an earlier step). All three are executed against the hidden checks and
only the best is kept (`feedback_mh`). Evaluator calls are free, so this spends the *same*
number of model calls as S3 but buys three verifier probes per call - the classic
best-of-k argument, with hypotheses instead of i.i.d. samples.

Smoke test confirmed the intended mechanism fires: on problem 5 the round-1 attempt scored
2/3, and the round-2 reply's three candidates scored 3/3, 0/3, 0/3 - the verifier picked
the correct variant.

Result over the same three samples (36 problems / 205 sub-steps, R=3, 0 LLM errors):

| arm | steps | step% | vs base (McNemar) |
|---|---|---|---|
| base | 89/205 | 43.4% | - |
| `feedback_diag` (S3) | 104/205 | 50.7% | p=0.008 |
| `feedback_pos` (S9) | 106/205 | 51.7% | p=0.010 |
| `feedback_loc` (S11) | 104/205 | 50.7% | p=0.036 |
| `feedback_mh` (S12) | **91/205** | **44.4%** | p=0.860 |

`feedback_mh` is **significantly worse than every diagnostics arm** (vs S3 p=0.029,
vs S9 p=0.020, vs S11 p=0.019) and statistically indistinguishable from base.

### Mechanism: diversification destroys the candidates

Per-candidate pass counts (mean hidden checks passed per attempt, all three samples show
the same ordering):

| sample | first round | `feedback_diag` repair rounds | `feedback_mh` repair candidates |
|---|---|---|---|
| seed 20261005 | 1.30-1.49 | **0.41** (n=66) | **0.17** (n=189) |
| seed 777 | 1.47-1.56 | **0.59** (n=64) | **0.40** (n=125) |
| held-out | 1.15-1.42 | **0.57** (n=105) | **0.51** (n=193) |

One focused repair is worth more than the best of three asked-for variants: the "diverse"
candidates are mostly deliberate perturbations that break behaviour the original attempt
already had right. Best-of-3 compensates only partially, and on all three samples the MH
arm recovers fewer sub-steps per failing step than a single S3 repair (held-out: 10/46
steps recovered vs S3's 15/58). Note this is not a repeat of S8: S8 spent more model calls
on the *same* single-candidate repair; S12 spends the *same* number of calls and evaluates
3x more candidates, and still loses.

### Where this leaves the search

Five families are now falsified with a mechanism attached:

| what was varied | scheme | outcome |
|---|---|---|
| rendering of method knowledge | S1 | null |
| content of method knowledge | S2, S6 | null |
| structure inside the feedback | S4 | null |
| number of attempts (same evidence) | S8, S10 | null, 0 recovered steps |
| **hypothesis diversity (same calls, 3x verifier probes)** | **S12** | **worse than S3 (p=0.020-0.029)** |
| refinement of the per-attempt diagnostics | S9, S11 | ties S3 (p=0.81-1.00) |

The EGAB effect on SciCode is therefore fully explained by one thing: **one focused repair
round that carries hidden-verifier evidence about the current attempt**. Adding knowledge,
structure, attempts, candidate diversity or finer evidence all fail; the channel saturates
at its simplest form. `feedback_diag` (S3) is the recommended default; `feedback_pos` (S9)
is interchangeable and never worse.

## Part Q - why the channel saturates: SciCode is prefix-locked (measured, 2026-10-07)

Computed over every SciCode problem run this project has produced (333 runs across 11 arms
and three samples, no new model calls):

* `P(sub-step i passes | sub-step i-1 passed)` = **497/779 = 63.8%**
* `P(sub-step i passes | sub-step i-1 failed)` = **132/678 = 19.5%**  (3.3x lower)
* in **175 of the 270** problems that have any failure (65%), *every* sub-step after the
  first failure also fails - the problem collapses at the first miss.

This is the structural explanation of the whole scheme ladder. A sub-step has an intrinsic
chance of passing (~64% at R=3), but a failure poisons the prefix that every later sub-step
is written against. Two consequences fall out directly:

1. **The diagnosable, fixable failures are a minority.** A single failing sub-step can be
   repaired with verifier evidence (that is exactly the +7-8pp S3/S9/S11 effect), but it
   only converts when the failure is local to that sub-step; in the majority of problems
   the failure is a design decision in the prefix that a local repair cannot address.
   This is why the channel saturates at ~51% and why finer evidence (S9/S11) buys nothing:
   on the fixable subset the diagnostics already suffice, and on the rest no per-step
   evidence helps.
2. **Only restarts can move the ceiling.** The measured 0-recovered-steps of S8/S10 (local
   budget reallocation) and the -13pp of S12 (multi-hypothesis candidates) are the two ways
   of attacking the prefix locally, and both fail. The untested design that matches the
   measurement is a **coherent restart**: discard the suffix after the first failure (or the
   whole chain) and regenerate it in one pass with a digest of the failure evidence, so the
   model re-plans against evidence instead of patching a poisoned prefix. That is the next
   experiment worth running, and it is falsifiable with the same harness.

## Part R - S13 coherent suffix restart: the design the measurement pointed to is also null (2026-10-07)

Part Q predicted that only a *coherent restart* could beat the ceiling, because SciCode is
prefix-locked (P(pass | prev passed) = 63.8% vs P(pass | prev failed) = 19.5%; in 65% of
failing problems every later sub-step also fails). S13 test that prediction.

`feedback_restart`: budget stays at `n_steps * rounds` model calls. The forward pass uses
`rounds-1 = 2` diagnostic rounds per sub-step (i.e. the S3 mechanism, one round cheaper);
if the problem is then unsolved, the chain is truncated at the *first failing sub-step* and
everything from there on is regenerated in a single forward pass against the rebuilt prefix,
each step additionally carrying the diagnostics of its own previous attempt
(`RESTART_HEADER`). The contrast with S3 is therefore purely **"3 diagnostic rounds per
step" vs "2 diagnostic rounds per step + one coherent re-plan of the poisoned suffix"** -
same call budget, no extra compute. (A first run of this arm was discarded: a serving
outage produced 191 HTTP-500s across it; the clean re-run below has 476 attempts / 0 errors.)

| sample | base | S3 | S9 | S11 | **S13 restart** |
|---|---|---|---|---|---|
| seed 20261005 (63 steps) | 27 | 33 | 35 | 32 | 30 |
| seed 777 (57 steps) | 27 | 29 | 31 | 27 | 28 |
| held-out (85 steps) | 35 | 42 | 40 | 45 | 41 |
| **pooled (205 steps)** | **89 (43.4%)** | **104 (50.7%)** | **106 (51.7%)** | **104 (50.7%)** | **99 (48.3%)** |

McNemar: S13 vs base b_only=19/a_only=9, p=0.087; vs S3 p=0.405; vs S9 p=0.296; vs S11
p=0.487. `analysis_restart_3samples.json` has the full table.

So S13 is the **best non-diagnostic scheme measured** - it is the only scheme besides the
diagnostic family that lands above base on all three samples - but it still does not reach
S3, and it is strictly cheaper (135/189, 134/171, 207/255 calls = 74% of budget, because
the restarted suffix is shorter than the budget it replaces). Two readings, both honest:

* the prefix-lock-in mechanism is real (restart is the only structural intervention that
  moves the number at all, and it does so without spending S3's full budget), but
* **re-planning does not beat one focused diagnostic repair**, so the ceiling is not
  "the prefix cannot be rebuilt" but "the model cannot rebuild it better than it can repair
  a single step". One repaired sub-step converts 33-45% of runs; regenerating a whole suffix
  converts ~25%.

## Part S - final ladder (6 families, 13 schemes, 3 samples, all falsifiable and reported)

| scheme | mechanism | pooled (205 steps) | verdict |
|---|---|---|---|
| base | 3 i.i.d. rounds/step, incumbent kept | 89 (43.4%) | - |
| **S3 `feedback_diag`** | **verifier diagnostics + one focused repair** | **104 (50.7%), p=0.008** | **recommended** |
| **S9 `feedback_pos`** | S3 + already-passing checks as positive evidence | **106 (51.7%), p=0.010** | interchangeable with S3, never worse |
| S11 `feedback_loc` | S3 + index of the largest mismatch | 104 (50.7%), p=0.036 | ties S3 |
| S13 `feedback_restart` | 2 rounds + coherent suffix re-plan | 99 (48.3%), p=0.087 | best non-diagnostic, still below S3 |
| S12 `feedback_mh` | 3 diverse hypotheses, verifier picks | 91 (44.4%), p=0.86 | worse than S3 (p=0.020-0.029) |
| S4 `feedback_quant` | + contract line, error taxonomy | 57/120 (47.5%) | null |
| S8 `feedback_back` | spend leftover budget repairing the earliest failure | 53/120 (44.2%) | null, 0 steps recovered |
| S6 `egab_mem` / `mem_prior` | retrieve verified solutions from other problems | 34-36/85 | null |
| S10 `feedback_casc` | backtracking + downstream failure traces | 36/85 | null |
| S1/S2 | structured / domain-routed method brief | - | null (p=1.0 / 0.77) |

The project now has a single coherent finding rather than a bag of arms: **on a
ScienceAgentBench-like benchmark whose harness exposes an objective per-sub-step verifier,
EGAB's entire measurable effect is one focused repair round carrying that verifier's
evidence about the current attempt (+7-8pp, p≈0.008-0.036, replicated on 36 problems /
205 sub-steps). Knowledge, structure, extra attempts, hypothesis diversity, cross-task
memory and coherent re-planning all fail to add anything to it.**

## Part T - the channel is exhausted after round 3, and S9 is Pareto-dominant (2026-10-07)

Three free measurements that close the scheme search.

### T.1 Mining S13: re-planning is the worst use of a call

Per-attempt breakdown of the 36 S13 restart runs (205 sub-steps): the 2-round forward pass
produced **96** passing sub-steps; the whole restart phase (215 further calls) added **3**
(`wonByRestart` = 3, only 4 sub-steps improved at all). For comparison, adding a third
plain diagnostic round to the S3 forward pass converts ~2-4x more. So the S13 result is not
a compute artifact - the restart phase had budget left exactly because it recovered so
little.

### T.2 The saturation curve (held-out sample, 85 sub-steps)

Cumulative sub-steps passing after each diagnostic round, on the held-out sample:

| rounds run | after r1 | r2 | r3 | r4 | r5 | total | calls |
|---|---|---|---|---|---|---|---|
| `feedback_diag` R=3 | 27 | +11 = 38 | +4 = **42** | - | - | 42/85 | 190 |
| `feedback_diag` R=5 | 31 | +11 = 42 | +1 = 43 | +2 = 45 | +1 = **46** | 46/85 | 264 |
| `feedback_diag` R=3, T=1.0 | 30 | +10 = 40 | +4 = **44** | - | - | 44/85 | 185 |

Round 2 carries the entire effect (+10..+11); rounds 3-5 together add 3 sub-steps for 74
extra calls. **The channel is exhausted after the second repair round** - not because the
budget ran out, but because the remaining failures carry no repairable signal.

### T.3 Efficiency frontier (pooled over the same 36 problems / 205 sub-steps)

Cost measured as actual model calls (a sub-step stops as soon as it passes, so better
repairs are also cheaper):

| arm | sub-steps | steps% | calls | **steps per 1000 calls** |
|---|---|---|---|---|
| base | 89/205 | 43.4% | 444 | 200.5 |
| `feedback_diag` (S3) | 104/205 | 50.7% | 440 | 236.4 |
| `feedback_loc` (S11) | 104/205 | 50.7% | 434 | 239.6 |
| **`feedback_pos` (S9)** | **106/205** | **51.7%** | **430** | **246.5** |
| `feedback_restart` (S13) | 99/205 | 48.3% | 476 | 208.0 |
| `feedback_mh` (S12) | 91/205 | 44.4% | 750 | 121.3 |

`feedback_pos` is **Pareto-dominant**: it solves the most sub-steps *and* is the cheapest per
solved sub-step, using fewer calls than the no-feedback baseline (430 vs 444). Every other
scheme is dominated on both axes. On the held-out sample alone `feedback_loc` is the best
single result (45/85 with 183 calls, 246 steps/1k) - the two are statistically tied on
steps (p=0.81) and it is a coin flip which to ship.

### T.4 Temperature is not a free knob

`feedback_diag` R=3 at T=1.0 vs T=0.6: sample 1 27 vs 33 (worse), sample 2 30 vs 29,
held-out 44 vs 42; pooled **101 vs 104 sub-steps** (p n.s.) at equal cost. Sampling
temperature does not reliably raise the ceiling.

## Part U - final answer to "is there a stronger EGAB scheme?"

After 14 schemes and 6 configuration measurements the answer is a measured no:

* the effect is one focused repair round carrying hidden-verifier evidence about the current
  attempt, worth **+7-8pp of sub-steps (p≈0.008-0.036, 36 problems / 205 sub-steps)**;
* it is produced almost entirely by the *second* round (+10..+11 sub-steps on 85) and is
  gone by the fourth (channel exhausted, not budget-limited);
* every attempt to add to it failed - knowledge, structure, extra attempts, candidate
  diversity, cross-task memory, coherent re-planning, finer evidence, higher temperature;
* the best available configuration is **`feedback_pos` (S9)**, which dominates on both
  accuracy and cost, with `feedback_diag` (S3) and `feedback_loc` (S11) statistically
  interchangeable.

Further gains therefore have to come from a different benchmark or a stronger base model,
not from another scheme on SciCode.

## Part V - the effect is a *repair-rate* effect, and it replicates across base models (2026-10-08)

Part U left a specific prediction: if the SciCode finding is real it has to survive a change of
base model. This part tests it with the two other models the same WestlakeHPC endpoint exposes
(`deepseek`, `Qwen`), with the identical prompt, harness, hidden-test verifier and call budget
(`enable_thinking=False` for all three). 6 arms x 12 held-out problems, **0 LLM errors in every
run**.

### V.1 Why the crude endpoint is the wrong endpoint

SciCode is prefix-locked (Parts R/T): a sub-step written against a broken prefix fails for
reasons no repair prompt can reach. The first attempt therefore decides most of the score, and
the *total* step count swings with a single unlucky early sample - on the S1 sample one 14-step
problem (`p12`) scored 11/14 on the base arm's **first round** versus 1/14 for
`feedback_posloc` on the **identical round-1 prompt**. Comparing totals across arms measures
that cascade luck as much as it measures the scheme.

The comparable endpoint is the **conditional repair rate**: among sub-steps that failed their
first attempt *while the prefix was still correct*, what fraction pass by the last round? This
holds the prefix and the first attempt fixed and asks only what a repair round buys.

### V.2 Cross-model replication (held-out: 12 problems / 85 sub-steps)

| base model | arm | steps | step% | 1st round | repair (good prefix) | calls | steps/1k |
|---|---|---|---|---|---|---|---|
| glm-flash | base | 35/85 | 41.2% | 40.0% | **7.7%** (1/13) | 186 | 188 |
| glm-flash | `feedback_diag` | 42/85 | 49.4% | 31.8% | **42.9%** (9/21) | 190 | 221 |
| glm-flash | `feedback_pos` | 40/85 | 47.1% | 34.1% | **45.0%** (9/20) | 188 | 213 |
| glm-flash | `feedback_loc` | 45/85 | 52.9% | 36.5% | **42.9%** (9/21) | 183 | 246 |
| deepseek | base | 34/85 | 40.0% | 36.5% | **0.0%** (0/12) | 190 | 179 |
| deepseek | `feedback_diag` | 41/85 | 48.2% | 36.5% | **25.0%** (4/16) | 188 | 218 |
| deepseek | `feedback_pos` | 38/85 | 44.7% | 38.8% | **26.7%** (4/15) | 187 | 203 |
| deepseek | `feedback_posloc` | 34/85 | 40.0% | 35.3% | **7.7%** (1/13) | 191 | 178 |
| Qwen | base | 32/85 | 37.6% | 36.5% | **0.0%** (0/12) | 193 | 166 |
| Qwen | `feedback_diag` | 44/85 | 51.8% | 36.5% | **33.3%** (6/18) | 181 | 243 |
| Qwen | `feedback_pos` | 48/85 | 56.5% | 41.2% | **45.0%** (9/20) | 173 | 278 |
| Qwen | `feedback_loc` | 44/85 | 51.8% | 37.6% | **33.3%** (6/18) | 183 | 240 |
| Qwen | `feedback_posloc` | 54/85 | **63.5%** | 44.7% | **45.0%** (9/20) | 168 | 321 |

The mechanism is model-independent: **every diagnostic arm on every model multiplies the
conditional repair rate by 3-18x over its own base**, and the three base arms all sit at
37.6-41.2% total with 0-7.7% repair.

Pooling every (model, sample) run collected in this part gives the sharpest statement of the
mechanism available so far (unpaired two-proportion tests; the `base` denominator includes
every one of them):

| arm | repaired with a good prefix | rate | vs base |
|---|---|---|---|
| base | 8/96 | 8.3% | - |
| `feedback_diag` | 26/80 | 32.5% | p=0.0001 |
| `feedback_pos` | 32/100 | 32.0% | p<0.0001 |
| `feedback_loc` | 18/53 | 34.0% | p=0.0002 |
| `feedback_posloc` | 16/84 | 19.0% | p=0.047 |

The scheme's whole content - one extra round carrying the failing check's inputs and the
model's own outputs - converts ~1 failure in 3 instead of ~1 in 12, on every model tested, at
0.9-1.1x the base arm's call count, and it never sees the hidden target.

### V.3 S14 (`feedback_posloc`) does not replicate - the best number was luck

`feedback_posloc` (S14) merges the only ingredients that ever moved the number: S3 diagnostics
+ S11 localisation + S9 already-passing evidence. On Qwen/held-out it posted **54/85 (63.5%),
23 a_only vs 1 b_only against base (p<1e-4)** and 6-0 against S9 (p=0.031) - the strongest
single result in the survey. Out of sample it is not there:

| sample | base | `feedback_pos` (S9) | `feedback_posloc` (S14) | S14 vs S9 |
|---|---|---|---|---|
| Qwen held-out (12 problems) | 32/85 | 48/85 | **54/85** | +6 (6-0), p=0.031 |
| Qwen held-out-2 (20 new problems) | 32/69 | 34/69 | 31/69 | -3, p=0.63 |
| Qwen S1 (12 problems) | 36/63 | 28/63 | 26/63 | -2, p=0.63 |
| deepseek held-out | 34/85 | 38/85 | 34/85 | -4, p=0.42 |
| glm-flash held-out-2 | 26/69 | - | 28/69 | +2, p=0.69 |

Its conditional repair rate is lower than S3's on 4 of the 5 samples (19.0% pooled vs
32.5%). **S14 is falsified as an improvement on S9**: one of its five samples landed 6-0, and
that sample is the one the survey had already used. Pooled over 5 samples it is *worse* than
S3/S9 (p=0.06 vs base), consistent with Parts S/T - adding material to the repair message
dilutes it rather than adding signal.

### V.4 The same scheme *hurts* on an easy sample, and that is not a contradiction

On the S1 sample every diagnostic arm is **below** base for Qwen:

| arm | Qwen S1 | first round | base Qwen S1 | first round |
|---|---|---|---|---|
| base | 36/63 (57.1%) | 55.6% | - | - |
| `feedback_diag` | 32/63 (50.8%) | 46.0% | 36 | 55.6% |
| `feedback_pos` | 28/63 (44.4%) | 41.3% | 36 | 55.6% |
| `feedback_posloc` | 26/63 (41.3%) | 38.1% | 36 | 55.6% |

`feedback_pos` vs base: 2 a_only / 10 b_only, p=0.039; `feedback_posloc` vs base 0 / 10,
p=0.002. On the *same* sample with glm-flash the arms are **above** base (`feedback_diag`
33/63 vs 27/63, p=0.031; `feedback_pos` 35 vs 27, p=0.096). The difference is not the model:

* Qwen's base arm solves 55.6% of S1 sub-steps **in round 1**, so S1 exposes only 11-17
  repairable failures per arm, and its 63 sub-steps are dominated by the one 14-step problem
  `p12` whose round-1 outcome (11/14 for base vs 1/14 for `feedback_posloc`, identical prompts,
  temperature 0.6) is a cascade coin flip;
* conditional repair rates on S1 are 9-18% for every arm - S1 has almost no repairable
  headroom, and the totals are then decided by first-round luck.

**The benefit of the diagnostic scheme scales with the number of *repairable* failures (good
prefix + failing step), not with the raw error rate.** A sample on which the base model already
solves almost every step in one shot cannot show the effect, and reporting totals on such a
sample - significant in either direction - is reporting noise.

### V.5 A second unseen problem set (`held-out-2`: 20 problems / 69 sub-steps)

The 20 largest test problems never used by any earlier sample (all shallow, 3-5 sub-steps),
Qwen and glm-flash, 0 LLM errors:

| model | arm | steps | step% | repair (good prefix) |
|---|---|---|---|---|
| Qwen | base | 32/69 | 46.4% | 5.9% (1/17) |
| Qwen | `feedback_pos` | 34/69 | 49.3% | 20.0% (4/20) |
| Qwen | `feedback_posloc` | 31/69 | 44.9% | 10.5% (2/19) |
| glm-flash | base | 26/69 | 37.7% | 10.5% (2/19) |
| glm-flash | `feedback_posloc` | 28/69 | 40.6% | 14.3% (3/21) |

Totals: null (`feedback_pos` +2, p=0.63; `feedback_posloc` -1, p=0.53; S14 vs S9 -3, p=0.63).
Repair rate: base 5.9% -> `feedback_pos` 20.0% -> `feedback_posloc` 10.5%, the same ordering as
everywhere else. These problems are shallow, so a problem can expose at most one or two
repairable failures; the effect survives in the conditional endpoint and is invisible in the
total.

### V.6 Extra rounds still buy nothing (Qwen, R=5 vs R=3)

| arm | R=3 | R=5 | calls R3 -> R5 |
|---|---|---|---|
| base | 32/85 | 37/85 | 193 -> 287 |
| `feedback_diag` | 44/85 | 48/85 | 181 -> 258 |
| `feedback_pos` | 48/85 | 45/85 | 173 -> 266 |

The R=5 `feedback_pos` run gains 7 sub-steps in round 2 and 5 more over rounds 3-5 for +93
calls. The Part T saturation result (channel exhausted after round 2-3) replicates on a second
base model.

### V.7 Verdict after Part V

* **Positive, replicated across three base models and two problem samples.** The diagnostic
  repair round multiplies the conditional repair rate by ~4x (base 8.3% -> 32.0-34.0%, pooled
  p<0.001); it is cheap (0.9-1.1x the base arm's calls) and never needs the hidden target.
* **Negative.** No scheme tested here beats S3/S9/S11 on the conditional endpoint. S14 - the
  best-motivated merge of the three - is below them pooled, and its 63.5% single-sample
  headline does not replicate.
* **Negative.** On samples without repairable headroom, every feedback arm's total is decided
  by first-round cascade luck and can be significantly *below* base without the mechanism
  having failed.
* **Recommendation unchanged: S9 (`feedback_pos`)** - best conditional repair rate
  (32.0-45.0%), best held-out totals (56.5% on Qwen; 47.1-52.9% on the other two), still the
  cheapest per solved sub-step.

## Part VI - a harness defect, the corrected ladder, and why S9's remaining steps fail (2026-10-08)

Part V ended with "S9 is the recommendation and the channel is exhausted". This part first
re-measured *why* the remaining sub-steps fail, then fixed what the measurement exposed. Two
of the three findings are defects, not model errors.

### VI.1 Seven held-out sub-steps were impossible for every arm (harness defect)

The hidden test cases of some sub-steps begin with
``from scicode.compare.cmp import cmp_tuple_or_list`` (or ``are_dicts_close``). The upstream
``scicode`` package is not on PyPI and this harness never provided it, so the worker raised
``ModuleNotFoundError`` before reaching any comparison: the check could not pass for **any**
candidate. Evidence, and a clean separation from model error:

| sub-step | passed in ... |
|---|---|
| 63.1, 60.4, 68.1, 68.2, 73.6, 73.7, 73.8 (held-out) | **0 of 24-25 runs** across every arm, model and round |
| every other held-out sub-step | passes somewhere |

Scope: 7 of the 85 held-out sub-steps (8.2%) and 31 of the 291 sub-steps of the whole test
split. Because SciCode is prefix-locked, the damage was larger than the count: p63.1 is the
first sub-step of a 6-step problem, p68.1/p68.2 the first two of an 8-step problem, and
p73.6-73.8 the last three of a 9-step problem, so every later sub-step of those problems was
written against a prefix that could never be right.

No other unsatisfiable class exists: across the whole test split the hidden tests import only
``numpy``/``scipy``/``itertools`` (all present) plus ``scicode`` (now provided).

**Fix.** ``scripts/scicode_cmp.py`` reimplements the upstream helpers, and the evaluator's
worker now publishes ``scicode.compare.cmp`` before executing the tests. The four held-out
problems that contain such a step (60, 63, 68, 73) were re-run for every arm and model in
``plan/egab-crossmodel-20261007/heldout_fixed/``; the other eight problems are carried over
unchanged from the pre-fix runs because their tests never import it and the evaluator's
pass/fail logic is untouched. Merged runs: ``heldout_merged_<model>/``.

### VI.2 The corrected ladder (held-out, 3 models, 255 sub-steps, 0 LLM errors)

| model | base | `feedback_diag` (S3) | `feedback_pos` (S9) | `feedback_posloc` (S14) |
|---|---|---|---|---|
| glm-flash | 37/85 (43.5%) | 44/85 (51.8%) | 44/85 (51.8%) | 42/85 (49.4%) |
| deepseek | 37/85 (43.5%) | 44/85 (51.8%) | 42/85 (49.4%) | 38/85 (44.7%) |
| Qwen | 39/85 (45.9%) | **51/85 (60.0%)** | 50/85 (58.8%) | 53/85 (62.4%) |
| **pooled** | **113/255 (44.3%)** | **139/255 (54.5%)** | 136/255 (53.3%) | 133/255 (52.2%) |
| conditional repair | 2/37 (5.4%) | 21/56 (37.5%) | **27/60 (45.0%)** | 24/58 (41.4%) |

McNemar vs base: S3 p=0.0001, S9 p=0.0008, S14 p=0.0037; S3 vs S9 p=0.71 (tied).

The defect was **proportional**, so no conclusion of Parts S-V changes: every arm gains 6-12
sub-steps from the fix and the effect size stays +9-10pp (p<0.001). What does change is the
absolute level - the pre-fix numbers in Parts S-V understate every arm, and the nominal leader
is now S3 rather than S9 (the two are statistically tied; S9 still has the better repair rate
and the better cost).

### VI.3 Why the sub-steps S9 still fails, fail (post-fix, 255 sub-steps)

``scripts/analyze_scicode_s9_failures.py``, S9 runs only:

| | count | share of the 119 failures |
|---|---|---|
| failing sub-steps | 119 (46.7% of all steps) | - |
| **prefix already broken** (an earlier sub-step never passed) | **66** | **55%** |
| clean prefix | 53 | 45% |
| - exactly one hidden check short of passing | 16 | 13% |
| - diagnostic reads as a match (`relative error <1e-6`/`~1e-3` shown for a failing check) | 10 | 8% |
| - stuck (byte-identical code in every round) | 7 | 6% |
| - the code never ran (`SyntaxError` / no definition) | 6 | 5% |

Hidden-test exception for the clean-prefix failures: 22 AssertionError (wrong value), 6
SyntaxError, 5 TypeError/ValueError/NameError/IndexError.

Two mechanisms behind the numbers:

* **The median hides the failing element.** ``_mismatch`` reports the *median* elementwise
  relative error, so a 3-element return with one wrong element prints "relative error <1e-6"
  on a check that just failed. 10 sub-steps were handed evidence saying they match.
* **One model does not emit code at all.** A reply that never defines the step's function is
  unusable whatever the model meant:

  | model | first attempts with no valid definition | after 3 rounds |
  |---|---|---|
  | glm-flash | 14-24% | 7-9 of 85 sub-steps |
  | deepseek | 1.2-2.4% | 0 |
  | Qwen | 0-1.2% | 0-1 |

  Only 10 of 189 such replies contain a recoverable definition, so better parsing does not fix
  it - glm-flash simply answers with prose and LaTeX. This is the single largest
  model-specific failure class measured, and it is why glm-flash's numbers are both lower and
  noisier than the other two models'.

### VI.4 Two schemes built from the taxonomy - both nominally best, neither separable

* **S15 ``feedback_precise``** - states explicitly that every listed check FAILED, reports the
  *worst*-element magnitude and the disagreeing fraction instead of the median, and switches to
  a structural-only repair protocol when the code did not run.
* **S16 ``feedback_format``** - S3's evidence, except that a reply containing no usable
  definition gets a short format-only retry instead of numeric evidence (targeted at
  glm-flash's 14-24%).

| model | S3 | S9 | **S15 precise** | **S16 format** |
|---|---|---|---|---|
| glm-flash | 44/85 | 44/85 | 49/85 | **50/85 (58.8%)** |
| deepseek | 44/85 | 42/85 | **47/85 (55.3%)** | 41/85 |
| Qwen | **51/85 (60.0%)** | 50/85 | 42/85 | 49/85 |
| **pooled** | 139/255 (54.5%) | 136/255 (53.3%) | 138/255 (54.1%) | **140/255 (54.9%)** |
| conditional repair | 21/56 (37.5%) | 27/60 (45.0%) | 24/57 (42.1%) | 24/57 (42.1%) |
| calls | 533 | 534 | 531 | 531 |  (base: 547)

McNemar: S16 vs S3 p=1.00, S16 vs S9 p=0.63, S15 vs S3 p=1.00, S15 vs S9 p=0.86. Every
feedback arm now sits at 53-55% pooled, and each arm's per-model spread (±5-10 steps) is the
same size as the differences between arms. **Neither S15 nor S16 is an improvement over S3/S9**
- S16 is nominally the best pooled arm only because it is the best on one model, and S15 wins
two models and loses the third by 9.

The one *definite* improvement in this part is the harness fix of VI.1, which is worth ~+4pp
to every arm and removed 7 impossible checks - and it changed no conclusion, only the level.

### VI.5 Verdict after Part VI

* Fixed: 7 of 85 held-out sub-steps were unsatisfiable and are now graded correctly; every arm
  gains 6-12 sub-steps from the fix (base 39.6% -> 44.3%, S3 49.8% -> 54.5%).
* Measured: 55% of S9's remaining failures sit behind an already-broken prefix, which no repair
  at that sub-step can reach, and the structural interventions that target it (S8, S10, S13)
  were all null.
* Measured: the two remaining fixable classes are the median-hides-the-bad-element wording (10
  sub-steps) and glm-flash's prose replies (7-9 sub-steps for that model alone); S15 and S16
  target exactly those and land 1-2 sub-steps from S3, inside the noise.
* Unchanged: **S3/S9 remain the recommendation**; on this evidence no further scheme on SciCode
  will separate from them at 85-255 sub-steps, and any further claim needs either a larger
  evaluation set or a benchmark whose failure mass is not behind a prefix.

## Part VII - why the search has stalled, and the best configuration this dataset supports (2026-10-08)

Part VI ended with "no further scheme on SciCode will separate from S3/S9". This part tests that
directly: it measures the *reasons* the remaining failures are unreachable one more time with a
clean counterfactual, tries the two mechanisms with real headroom, and then measures the
run-to-run noise that decides whether any of it is resolvable at all.

### VII.1 The dominant failure cause is not the cause

Part VI showed that 66 of S9's 119 failures (55%) sit behind an already-broken prefix. The
natural read - "a perfect prefix would unlock them" - is wrong, and the held-out sample can
settle it without new compute: for each sub-step that fails under a broken prefix, does the
*same* sub-step pass in another model's clean-prefix run?

| | count |
|---|---|
| S9 failures behind a broken prefix (3 models x held-out) | 86 |
| of which the same sub-step passes elsewhere with a clean prefix | **16 (19%)** |
| of which the sub-step never passes in *any* model's S9 run | 70 (81%) |

So 81% of the prefix-poisoned failures are sub-steps that no model passes even with a clean
prefix. They are the intrinsic hard core, not collateral damage - which is why target-the-prefix
interventions (S8 backtracking, S10 cascade, S13 restart) were all null, and why they should
stay null.

### VII.2 The two mechanisms that had real headroom, and what they delivered

**(a) Heterogeneous repair (S18 ``feedback_cross``).** The oracle union over the three models
under S9 is 58/85 (68.2%) against 50/85 for the best single model, so delegating the repair
rounds to a second model is the one scheme with measured headroom. New driver knob
``--repair-model`` (round 1 stays with the primary model, later rounds run on the repair model;
``scripts/run_scicode_egab.py``), same call budget:

| primary | repair | steps | vs its own base | vs the same model's S3 |
|---|---|---|---|---|
| Qwen | glm-flash | 51/85 (60.0%) | 39, p=0.0018 | 51, p=1.000 |
| deepseek | glm-flash | 47/85 (55.3%) | 37, p=0.041 | 44, p=0.607 |
| glm-flash | deepseek | 43/85 (50.6%) | 37, p=0.146 | 44, p=1.000 |
| Qwen | glm-flash then deepseek (chain) | 51/85 (60.0%) | 39, p=0.0018 | 51, p=1.000 |

Its conditional repair rate is the best measured (Qwen x glm-flash: 15/27 = 55.6%), but the
totals do not separate from same-model S3/S9. The oracle's 8-step headroom is not reachable by
repair: the models' failures are correlated (27 of 85 sub-steps fail for all three), so a second
model mostly re-samples the same failure rather than covering it.

**(b) The noise floor.** Two runs of the *same* arm on the same 85 sub-steps:

| arm | runs (sub-steps passed / 85) | mean | sd |
|---|---|---|---|
| base | 39, 35, 36 | 36.7 (43.1%) | 2.1 |
| **``feedback_pos`` (S9)** | **50, 48, 49** | **49.0 (57.6%)** | **1.0** |
| ``feedback_diag`` (S3) | 51, 43 | 47.0 (55.3%) | 5.7 |

Within-arm spread reaches 8 sub-steps (S3: 51 vs 43), which is larger than *every* scheme
contrast in Parts S-VI (1-3 sub-steps) and as large as the whole effect being chased. Every
"scheme X beats scheme Y at p<0.05" in this survey that was not checked against a repeat is
inside this floor; the only contrasts that survive are the ones with 3 repeats behind them.

### VII.3 The best configuration this dataset supports

Qwen as the base model with ``feedback_pos`` (S9), three independent repeats:

| | steps (mean of 3) | step% | conditional repair |
|---|---|---|---|
| base | 36.7/85 | 43.1% | 4/39 = 10.3% |
| **Qwen + S9** | **49.0/85** | **57.6%** | **31/64 = 48.4%** |
| pooled over the 3 repeats | base 110/255 vs S9 **147/255** | 43.1% -> **57.6%** | +14.5pp |

Best single runs measured on this dataset, for the record (each one run, so each is +-3-5
sub-steps): Qwen x ``feedback_posloc`` 53/85 (62.4%), Qwen x S18 cross 51/85 (60.0%), Qwen x S3
51/85 (60.0%), Qwen x S9 50/85 (58.8%). The recommended pick stays S9 because it is the arm with
three repeats, the lowest variance and the highest conditional repair rate.

### VII.4 Verdict after Part VII

* The failure mass that remains is not addressable by better evidence: 81% of the prefix-poisoned
  failures are sub-steps no model passes with a clean prefix, and 27 of the 85 held-out sub-steps
  fail for all three models under every arm.
* The two mechanisms with genuine headroom - heterogeneous repair and multi-model chains - land
  on the same plateau (60.0% on Qwen) as same-model S3.
* The measurement floor on 85 sub-steps is +-2-6 sub-steps per arm and up to 8 between two runs of
  the same arm, so this dataset can support a claim of the form "Qwen + S9 reaches 57.6% +- 1.2pp
  against 43.1% +- 2.4pp for base (+14.5pp, 3 repeats each)" but not a claim that any two
  diagnostic schemes differ.

---

## Part VIII - failure-cause audit of the held-out core, and a budget sweep (2026-10-09)

Parts VI-VII established that diagnostic verifier feedback (S9/S3) is the whole of the EGAB
effect and that the residual mass sits on ~25 sub-steps no arm passes. This part closes the
three mechanism questions those parts left open - is the evaluator budget hiding wins, is the
prose/SyntaxError stream a plumbing defect, and does the effect merely stand in for more
sampling - and reports the resulting budget sweep.

### VIII.1 The 180 s evaluator timeout is not a confound (and not hiding wins)

Four held-out sub-steps are timeout-dominated: ``57.5`` (shooting method swept over
``Emax/Estep``), ``60.5``/``64.6`` (MC / GCMC sweeps over ~9 densities) and ``66.6``. The
timeouts are **uniform across arms**, so they cannot manufacture the arm contrast:

| arm | attempts | timeouts | steps whose incumbent timed out |
|-----|---------:|---------:|--------------------------------:|
| base            | 547 | 21 (3.8%) | 7 |
| feedback_diag   | 533 | 18 (3.4%) | 7 |
| feedback_loc    | 424 | 12 (2.8%) | 4 |
| feedback_pos    | 534 | 20 (3.7%) | 7 |
| feedback_posloc | 539 | 18 (3.3%) | 7 |

``scripts/replay_scicode_timeouts.py`` reconstructs the exact accumulated namespace
(``deps`` + the incumbent code of every earlier sub-step, exactly as ``run_problem`` built it)
and re-scores the recorded attempts with a larger cap. Raising 180 s to 900 s converts **none**
of the glm-flash timed-out attempts into a pass:

```
glm-flash base  p57.5: 2 timed-out attempt(s); recorded 0/3 -> 900s 0/3  timeout after 900s
glm-flash base  p60.5: 3 timed-out attempt(s); recorded 0/2 -> 900s 0/2  timeout after 900s
glm-flash pos   p60.5: 2 timed-out attempt(s); recorded 0/2 -> 900s 0/2  timeout after 900s
```

A separate replay at 2400 s was still running when its worker was killed, i.e. ``57.5`` exceeds
**40 min** for the model's code. These candidates are not one budget short; their algorithms are
one to two orders of magnitude too slow. The timeout class is therefore a genuine *run-time*
(algorithmic-efficiency) failure, not a hidden correctness win, and the 180 s cap is left as is
with the budget documented (``scripts/egab_stronger_20261006`` notes in ``TIMEOUT_REPLAY.md``).

### VIII.2 The prose / SyntaxError stream: a model-side failure that is *partly* recoverable

On the never-passing core the second-largest class after genuine assertion failures is the model
failing to emit runnable Python at all. Over the post-fix held-out runs there are **452**
SyntaxError attempts. Two mechanisms:

* **prose replies** - 193/452 (43%) do not begin with a definition/import at all; the reply is an
  analysis ("Let me analyze this problem carefully... $$I(\omega)=-\operatorname{Im}D^0...$$")
  with LaTeX and no code fence;
* **unicode math inside the code** - 164/452 contain non-ASCII characters (``—`` U+2014, ``×``
  U+00D7, ``∥`` U+2225, baremath ``²``/``ħ``/``ψ``/``∇``), which Python rejects.

Both are concentrated on exactly the hard core: ``69.2-69.8`` and ``73.2-73.9`` each spend 25-40%
of their attempts here. A naive auto-sanitizer that maps the common unicode operators and drops
the rest fixes **0** of the 452 (the failures are not single bad characters - the reply is not
code), so this cannot be repaired silently.

Recovery potential is real but does not convert to passes. Of the **150** sub-steps whose first
reply was a SyntaxError, **117 (78%)** got a *compiling* reply in a later round - the model can
produce code when re-asked - yet on ``69.x``/``73.x`` none of those compiling replies passes the
hidden checks either. So this stream inflates the attempt count, not the score: a strict
format-repair contract (the S16/S19 family) can recover the code but not the answer, which is
why S15/S16 were both null (Part VI.4).

### VIII.3 Doubling the budget: the gap is stable, not widening

The cleanest remaining question is whether the evidence channel is just a cheaper way to draw
more samples. Re-ran ``base`` and ``feedback_pos`` (S9) at **R = 6** rounds (1 shot + 5 repairs,
vs 1 + 2 at R = 3) on the same 3 models x 85 sub-steps; the runner and analysis are
``scripts/run_rounds6.sh`` / ``scripts/analyze_scicode_rounds.py`` (data:
``plan/egab-crossmodel-20261007/rounds6/``).

| arm | R = 3 | R = 6 |
|-----|------:|------:|
| base         | 113/255 (44.3%) | 120/255 (47.1%) |
| feedback_pos | 136/255 (53.3%) | 142/255 (55.7%) |

Paired, pooled over models (same problem x step keys):

| contrast | delta | pos/base-only | McNemar p |
|----------|------:|--------------:|----------:|
| R3 base vs R3 S9 | +23 | 34 / 11 | 0.0008 |
| R6 base vs R6 S9 | +22 | 39 / 17 | 0.0046 |
| R3 base vs R6 base | +7 | 19 / 12 | 0.2810 |
| R3 S9 vs R6 S9 | +6 | 20 / 14 | 0.3915 |
| **R6 base vs R3 S9** | **+16** | 33 / 17 | **0.0328** |

Three things follow.

1. The S9 advantage is **budget-stable**: +23 steps at R=3 and +22 at R=6 (both p < 0.01). It is
   not a sampling artifact.
2. The advantage does **not widen with compute**: tripling the repair budget buys +6 steps
   (p = 0.39) and doubling plain sampling buys +7 (p = 0.28). Both channels are saturated by
   round 3 - consistent with the round-3 saturation curve (Part T.2) and with the prefix-locked
   ceiling (Part Q).
3. Compute efficiency, the defensible headline: **S9 at R=3 beats base at R=6** (53.3% vs 47.1%,
   +16 steps, p = 0.033). One diagnostic repair round is worth more than tripling the sampling
   budget on this dataset.

### VIII.4 What actually fails on the 25 never-passing sub-steps

Post-fix (``heldout_merged_*``), 25 of 85 held-out sub-steps pass in **no** arm of **no** model:
``p57.5; p58.5; p60.4-60.5; p64.6; p66.1/66.6; p68.3/68.5/68.8; p69.2-69.8 (7 of 8); p73.2-73.9
(8 of 9)``. Their failure causes are three distinct things, only one of which is a verifier
problem:

* **mathematical/derivation hardness** - ``p69`` is the analytic Raman intensity of a
  semi-infinite layered electron gas (RPA Dyson equation); ``p73`` is X-ray geometry inversion.
  The hidden checks fail on genuine assertion mismatches (``AssertionError`` across 76-178
  attempts per step) even when the code compiles, and even when the missing
  ``scicode.compare.cmp`` helper is supplied (Part VI.1 - the fix removed the
  ``ModuleNotFoundError`` class but the steps still do not pass). No evidence channel turns a
  wrong derivation into a right one.
* **algorithmic efficiency** - ``57.5``/``60.5``/``64.6`` (Part VIII.1): the model's ODE-shooting
  / Monte-Carlo loops are too slow at 900 s, so their score is capped for every arm.
* **output-format failure** - the prose/SyntaxError stream of Part VIII.2, which costs attempts
  but not (on this core) passes.

None of the three is addressable by better *evidence*, which is the structural reason the
13-scheme search of Parts O-VII plateaued.

### VIII.5 Verdict after Part VIII

* The held-out ladder survives both audits: the 180 s cap hits every arm equally and hides no
  wins, and the S9 gap is unchanged when the budget is doubled.
* The strongest available statement is now: **diagnostic verifier feedback (S9 ``feedback_pos``)
  adds ~+9pp pooled / +14.5pp on Qwen over base on the 12 hardest SciCode problems, is budget-
  stable (R=3 and R=6), and at R=3 beats base at R=6 - while the residual 25-sub-step core fails
  for reasons (hard derivations, slow algorithms, non-code replies) that no evidence channel
  reaches.**
* Best configuration is unchanged from Part VII.3: Qwen + ``feedback_pos`` (S9), 3 rounds.

### VIII.6 How much headroom is left at all (oracle ceiling)

Taking the per-sub-step **union** over the 15 post-fix runs (3 models x 5 arms, 255
sub-step-instances each):

| selector | sub-steps passed |
|----------|-----------------:|
| best single arm, best model (Qwen x S14 / S3) | 53/85 (62.4%) |
| best arm within a model, unioned over its 5 arms (Qwen) | 55/85 (64.7%) |
| union over **all** 3 models x 5 arms (an oracle that always picks the right run) | **60/85 (70.6%)** |

So even an inference-time oracle that knew which model and arm to trust for every sub-step would
reach only 70.6%: the remaining ~25 sub-steps fail in all 15 runs, and 25 more are passed by some
run but not by any single configuration. The gap between the best *achievable* single
configuration (62.4%) and the oracle ceiling (70.6%) is a *selection* gap, not an evidence gap -
there is no feedback channel left that closes it, which bounds the "stronger EGAB scheme" search
on this dataset at +8pp and only with an oracle.

### VIII.7 S19 (`feedback_posfmt`): the diagnosis-driven combined arm - nominal best, not separable

Part VIII.2 identifies the prose/SyntaxError stream as the one failure class that is *partly*
recoverable (78% of round-1 non-code replies compile on a re-ask). S19 is the arm that follows
directly from that: S9's diagnostic evidence, **plus** an explicit format-retry paragraph
prepended whenever the previous reply was not valid Python (``_compiles`` on the extracted code).
It is a strict superset of S9's message and costs nothing extra (same rounds). Data:
``plan/egab-crossmodel-20261007/s19/``.

| arm | steps (3 models x 85) | step% |
|-----|----------------------:|------:|
| base              | 113/255 | 44.3% |
| feedback_diag (S3)| 139/255 | 54.5% |
| feedback_pos (S9) | 136/255 | 53.3% |
| **feedback_posfmt (S19)** | **142/255** | **55.7%** |

Paired, pooled over models:

| contrast | delta | disc / conc | p |
|----------|------:|------------:|--:|
| S19 vs base | +29 | 36 / 7 | < 1e-4 |
| S19 vs S3   | +3  | 17 / 14 | 0.72 |
| S19 vs S9   | +6  | 23 / 17 | 0.43 |

Per model, S19 is a large win on one model and a loss on the others - the same pattern that
falsified S14 (Part V.3):

| model | base | S3 | S9 | S19 |
|-------|-----:|---:|---:|----:|
| glm-flash | 37 | 44 | 44 | **53** |
| deepseek  | 37 | 44 | 42 | 42 |
| Qwen      | 39 | 51 | 50 | 47 |

S19 posts the highest pooled number ever measured on this sample (55.7%) and beats base
decisively, but it is statistically indistinguishable from S3 and S9 (p = 0.72 / 0.43) and its
gain is concentrated in the single model/run with the largest variance. It is **not** a
separable improvement, and it does not change the recommended configuration. The mechanism is
exactly the one VIII.2 predicted: a format retry recovers *code*, not *answers*.

---

## Part IX - precise knowledge extraction for the EGAB brief (2026-10-09)

Repo is on the full lab NFS (`nas2.../labdata2/jiajunwang`, 81T, 100% full, ENOSPC), so this is
staged here and must be copied into `plan/egab-stronger-20261006/SURVEY.md` once space is free.
Data/scripts were backed up to `/run/determined/workdir/home/egab_backup_20261009/`.

### IX.1 The defect: the brief was routed to the wrong knowledge

`scicode_protocol.route_units` (v1) picks a domain by raw `str.count` substrings over the
*problem-level* text and defaults to `numerical_linear_algebra` when every score is 0. Measured
(`scripts/eval_scicode_routing.py`, hand labels of the 12 held-out sub-problems):

| | knowledge actually needed | v1 route |
|---|---|---|
| p57 1D harmonic oscillator (Numerov/shooting) | numerical ODE | quantum |
| p58 Tolman-Oppenheimer-Volkoff | astro | stat_mech_md |
| p63 Black-Scholes option price | finance | **bio_chem** |
| p66 Kolmogorov-Crespi potential | molecular potential | **numerical_linear_algebra (default)** |
| p68 helium diffusion Monte Carlo | quantum MC | stat_mech_md |
| p69 LEG Dyson/Raman | many-body response | **numerical_linear_algebra (default)** |

**v1 attaches the right knowledge to 6/12 held-out problems.** Split-wide, 20/67 problems score 0
for every domain and therefore all receive the same arbitrary default, and ties are resolved by
injecting *all* tied domains (p71 got `quantum` **and** `bio_chem`).

### IX.2 The precise extractor (v2, `scripts/scicode_route_v2.py`)

* a 12-domain taxonomy that matches what SciCode asks for (numerical ODE/PDE, many-body response,
  quantum Monte Carlo, molecular potentials, astro, finance, optics/EM, diffraction, electronic
  structure, quantum information, statistical mechanics, numerical linear algebra);
* word-boundary matching of *distinct* terms (so `spin` no longer fires inside `spinning`);
* routing on the problem text **plus the current sub-step's description/background**, so a step
  that pivots (e.g. the MC step inside an analytic problem) gets its own unit;
* **abstention** instead of a default when nothing matches;
* an extracted **reuse contract**: the exact signatures of every earlier sub-step's function, and
  which of them this step's description names as required (55/291 = 19% of test sub-steps name
  one; nothing about this was ever surfaced before).

Result: **precision@1 12/12 and top-2 recall 12/12** on the held-out set (from 6/12).

### IX.3 Does the precision convert into results? (S20, held-out 3 models x 85 sub-steps, R=3, 2 samples)

Two independent samples of every arm (``s20/`` and ``s20rep/``), poolable per
(sample, model, problem, step); ``scripts/analyze_scicode_ix.py``.

| arm | what it carries | steps |
|-----|-----------------|------:|
| base | nothing | 226/510 (44.3%) |
| feedback_diag (S3) | diagnostics | 278/510 (54.5%) |
| feedback_pos (S9) | diagnostics + passing evidence | 272/510 (53.3%) |
| egab_v3 | protocol + **v1 routed units** + diagnostics | 280/510 (54.9%) |
| egab_v3n | protocol + diagnostics, **no routed units** | 267/510 (52.4%) |
| egab_route2 | **v2 precise units**, no feedback | 119/255 (46.7%) |
| egab_route3 | v2 precise units + reuse contract, no feedback | 107/255 (42.0%) |
| egab_route2fb | v2 precise units + diagnostics | 138/255 (54.1%) |
| egab_route3fb | v2 precise units + reuse contract + diagnostics | 132/255 (51.8%) |

Paired (pooled, same keys):

| contrast | delta | p |
|----------|------:|---:|
| egab_v3 vs base | +54 | <1e-4 |
| egab_v3 vs feedback_diag | +2 | 0.91 |
| egab_v3 vs feedback_pos | +8 | 0.42 |
| egab_v3 vs egab_v3n (**routed units on/off**) | +13 | 0.15 |
| egab_v3n vs feedback_diag | -11 | 0.22 |
| egab_route2fb vs egab_v3 (**precise vs imprecise routing**) | -7 | 0.30 |
| egab_route3fb vs egab_v3 | -13 | 0.053 |

Three conclusions:

1. **The knowledge brief alone does nothing.** Without feedback, the precise brief (46.7%) and
   the precise brief + reuse contract (42.0%) are statistically identical to base (44.3%).
   This is the v1 result of the whole survey, unchanged.
2. **More precise routing does not help.** Holding diagnostics fixed, the v2 precise router
   (route2fb 138/255, route3fb 132/255) is *no better* than the imprecise v1 router
   (egab_v3 145/255 in that sample): -7 (p=0.30) and -13 (p=0.053). Precision per se is not the
   lever.
3. **The "routed units add +17" signal from the first sample did not replicate.** Sample 1 gave
   egab_v3 145 vs egab_v3n 128 (+17, p=0.0095); sample 2 gave 135 vs 139 (**-4**, p=0.60).
   Pooled over both samples the ablation is **+13 (p=0.15)**, and null in *every* model separately
   (glm-flash +4 p=0.57, deepseek +7 p=0.19, Qwen +2 p=0.83). This is the S14 pattern again: a
   p<0.05 single-sample effect that a repeat erases. **The routed domain units add nothing
   measurable.**

### IX.4 Verdict after Part IX

* The hypothesis "extract the needed knowledge more precisely" is **falsified** on this dataset.
  The router is now verifiably correct (12/12 vs 6/12 held-out; abstains instead of guessing;
  adds exact reuse contracts), and the score does not move: precise routing on top of diagnostics
  is -7/-13 steps vs the imprecise router, and the brief adds +2 over diagnostics alone (p=0.91).
* The knowledge channel as a whole remains **feedback-dependent**: alone it is null, and on top of
  diagnostics it is not separable. Everything that moves the number on SciCode is the
  *verifier diagnostic*, not the *brief*.
* Best configuration is therefore unchanged and now with a wider base: diagnostics (S3
  `feedback_diag` / S9 `feedback_pos`); ``egab_v3`` (protocol + routed units + diagnostics) posts
  the highest single number (56.9% in one sample) but is statistically tied with S3 (54.5%) over
  two samples (p=0.91).

## Part X - problem-specific knowledge extraction, again: three more nulls and the real blocker (2026-10-09)

Part IX falsified *routing* precision. Part X tests the other reading of "extract the knowledge the
problem needs": do not classify the domain - quote the problem's own mathematics. Everything below
is held-out (12 problems / 85 sub-steps), 3 models (glm-flash, deepseek, Qwen), R=3.

### X.1 S21 - the equation/contract spec sheet is null (`scripts/scicode_spec.py`)

New module `scicode_spec.render_step_spec` extracts, verbatim from the current sub-step's own text,
(a) every displayed equation in the step description / background / problem statement, (b) the
header docstring parsed into `name -> meaning, type, unit` rows, (c) quoted unit/convention
sentences, (d) the declared `return` line. Coverage on the 85 held-out steps: **equations 63/85
(74%), contract rows 84/85 (99%)**, mean sheet 1176 chars. Verified by hand on p69.6 (the Dyson
self-energy integral) and p63.3 (the full Black-Scholes finite-difference stencil with a/b/c
coefficients and `V^{n+1} = D V^n + B`) - formulas that were previously buried in LaTeX prose are
now surfaced explicitly.

Arms: `spec` (sheet only, no feedback) and `egab_spec` (sheet + diagnostics).

| arm | steps |
|-----|------:|
| base | 113/255 (44.3%) |
| spec (sheet, no feedback) | 108/255 (42.4%) |
| feedback_diag (S3) | 139/255 (54.5%) |
| egab_spec (sheet + diagnostics) | 139/255 (54.5%) |
| egab_v3 | 145/255 (56.9%) |

Paired: `spec` vs `base` **-5 (p=0.33)**; `egab_spec` vs `feedback_diag` **+0, 13/13 discordant,
p=1.00**; `egab_spec` vs `egab_v3` -6 (p=0.39).

Two things are worth separating. The extraction is *correct* - it really does surface the equations
and the contract. But it does not help, for a structural reason: **every line of the sheet is quoted
from the prompt the model already receives.** The spec sheet only re-orders and emphasises in-context
text, so it cannot add knowledge. That is the clean explanation of a repeated null: on this benchmark
the solver's problem-specific knowledge is *in the prompt already*, and re-presenting it is a no-op.

### X.2 The real blocker on the unsolvable steps: the model never emits code

Scanning all 1086 attempts of S21, 114 die at import/setup with a `SyntaxError`. Of those, 89 have a
stored candidate that does not compile, and **88/89 hit the 4096 completion ceiling with zero code
emitted** (median = max = 4096); 83 are glm-flash, and they are concentrated almost entirely on the
two problems that never pass: p69 (40 attempts) and p73 (31). The reply is a wall of reasoning prose
that runs out of budget before the function is written, and `extract_code` used to hand that prose
straight to the evaluator.

Direct probes on p69/p73 (glm-flash, one call each):

| intervention | result |
|---|---|
| `max_tokens` 4096 -> 8192 | 4096: 9311 chars of prose, no `def`. 8192: 19404 chars of prose, no `def`. Budget is not the constraint. |
| code-conversion re-ask (hand the model its own analysis back, "reply with only the code") | still prose; no fence |
| assistant prefill (` ```python\ndef <header>(): `) | ignored - the model starts its own prose |
| fresh minimal prompt, "write ONLY the implementation", 2048 tokens | 2048 tokens of prose, no code |

So the residual failures on p69/p73 are **not** a knowledge-extraction problem and **not** a budget
problem: glm-flash enters an unbounded deliberation loop on these two problems and does not commit to
code at any budget or under any instruction we tried. (Qwen's `egab_v3` does solve 4/9 of p73, so the
problem is solvable within the model pool; glm-flash alone is blocked.)

Harness clean-up that came out of this and is kept (`_has_code`, prose-free `extract_code`): a
non-compiling or empty candidate is no longer evaluated as if it were a program, and `POSFMT` now
tests non-emptiness as well as parseability (`_compiles("")` is `True`, which silently disabled the
original guard). This changes telemetry, not scores.

### X.3 Where the brief *does* pay, and why it is not additive

Per-problem, per-model, the two briefs win on **disjoint** families:

| problem | base | egab_v3 | egab_spec | best |
|---|---|---|---|---|
| p57 1D harmonic oscillator (glm) | 2/5 | **4/5** | 2/5 | v3 |
| p64 GCMC (glm) | 3/6 | **5/6** | 4/6 | v3 |
| p65 GHZ fidelity (glm) | 3/6 | **5/6** | 4/6 | v3 |
| p66 Kolmogorov-Crespi (glm) | 3/6 | **4/6** | 3/6 | v3 |
| p11 GADC entanglement (glm) | 8/12 | 11/12 | **12/12** | spec |
| p63 Black-Scholes (glm) | 4/6 | 3/6 | **5/6** | spec |
| p71 GADC coherent info (glm / Qwen) | 1/9 / 1/9 | 9/9 / 6/9 | **9/9 / 9/9** | - |

p11 (8/12 -> 12/12, +4 steps) and p71 (1/9 -> 9/9, +8 steps) in two of three models are the largest,
most reproducible single-problem effects in the whole survey, and each is produced by a *brief*, not
by the diagnostic loop - `feedback_diag` reaches only 11/12 and 7/9 on them. So a targeted,
problem-shaped brief really can buy steps - precisely on the problems where the model can terminate
its reasoning and act on it. That is the positive half of the answer.

### X.4 S23 (union brief) and S24 (brief ensemble): merging the two winners is harmful

Since the two briefs win on disjoint problems, the obvious move is to combine them. It does not work.

* **S23 `egab_v3s`** appends the routed-domain brief *and* the spec sheet in one prompt:
  **125/255 (49.0%)**, vs `egab_v3` **-20 (p=0.0003)**, vs `egab_spec` -14 (p=0.020), vs
  `feedback_diag` -14 (p=0.029), vs base +12 (p=0.096). It loses both donors' wins
  (Qwen p63 6/6 -> 1/6; glm p71 9/9 -> 6/9). Padding the prompt with more correct knowledge is
  worse than either brief alone.
* **S24 `egab_ens`** draws both briefs (round 1), evaluates each, keeps the one with the higher
  visible partial pass count, then repairs only the winner (cost-matched: `--rounds 2` = 3 calls
  per step, the same as every R=3 single-brief arm). Result **127/255 (49.8%)**, vs `egab_v3`
  -18 (p=0.005), vs `egab_spec` -12 (p=0.043), vs base +14 (p=0.020). The coarse `passed/total`
  signal does not identify the better brief, and spending the round-1 budget on two briefs rather
  than one draw-plus-repairs costs more than the selection recovers. (Caveat: `--rounds 2` gives the
  ensemble one fewer repair round than the R=3 comparators; per problem it still fails to dominate
  either donor, e.g. glm p71 6/9 vs v3 9/9, so the deficit is not only the round count.)

Both S23 and S24 ran after the X.2 extractor clean-up, so their `base` / `feedback_diag` / `egab_v3`
comparators are the earlier runs taken with the old extractor. That change is pass-rate-neutral by
construction: it only replaces "prose was evaluated and raised a `SyntaxError`" with "an empty
candidate was evaluated and failed to define the function", i.e. the attempt fails either way.

### X.5 Verdict after Part X

* "Extract the problem's own needed knowledge more precisely / more completely" is **falsified a
  third time** (S21 sheet, S23 union, S24 ensemble). The sheet is correct and still worth nothing,
  because its content is already in the prompt; combining briefs and re-selecting between them makes
  things worse.
* The unified explanation across Parts VI, IX and X: on SciCode the *knowledge* channel
  (briefs, in any form) moves the score only through the **verifier repair loop**; the briefs are
  worth something only where the model already reaches code (p11, p71). The two hard problems
  (p69, p73) are blocked by a *generation* failure - the model never emits code - which no prompt
  content can repair.
* **Best EGAB is unchanged: `egab_v3`** (protocol + routed units + diagnostic feedback),
  **145/255 = 56.9%** on the held-out 12-problem SciCode set, statistically tied with S3
  `feedback_diag` (54.5%) and S9 `feedback_pos` (53.3%) over two samples, and clearly above base
  (44.3%). Best dataset remains the SciCode held-out core (12 problems / 85 sub-steps).
* Practical recommendation: do not invest further in brief content. The two levers left with
  support in the data are (i) the models that terminate - Qwen solves p73 4/9 where glm-flash gets
  0/9 - and (ii) the repair-loop budget, which Part VIII showed is Pareto-optimal at R=3.

Artifacts: `scripts/scicode_spec.py`, `scripts/analyze_scicode_s21.py`, `scripts/analyze_scicode_s22.py`,
`scripts/analyze_scicode_s23.py`, `scripts/analyze_scicode_s24.py`; arms `spec`, `egab_spec`,
`egab_code`, `egab_spec_code`, `egab_v3s`, `egab_ens` in `scripts/run_scicode_egab.py`; data in
`plan/egab-crossmodel-20261007/{s21,s22probe2,s23,s24}/`.

## Part XI - the one knowledge layer the prompt does not contain, and the ensemble ceiling (2026-10-10)

Part X established *why* the spec sheet was worth nothing: every line of it is quoted from the
prompt. Part XI tests the complementary case - knowledge that is genuinely external - and then the
last structural idea left, a verifier-selected cross-model ensemble. Both are null, and together
they close the search. Held-out (12 problems / 85 sub-steps), 3 models, R=3 unless stated.

### XI.1 What the failures are actually made of (measured, not assumed)

Taxonomy of every failing attempt over the held-out core (`errors`/`first_failure` of every attempt
of `base` and `feedback_diag`, all three models):

| cause | glm-flash | deepseek | Qwen |
|---|---:|---:|---:|
| value mismatch (AssertionError) | 45 | 83 | 92 |
| code channel (SyntaxError/NameError) | 67 (base) | 19 | 21 |
| shape / index | 14 | 19 | 12 |
| API use (TypeError/AttributeError/Import) | 7 | 12 | 4 |
| timeout (>180 s) | 5 | 9 | 7 |

Two facts follow. (a) Outside glm-flash's rambling, the dominant failure is a **wrong value**; API
and library misuse is a rounding error (4-12), so "give the model the library API" is not the lever.
(b) The *size* of those value errors is the informative part: over deepseek's residual failures the
verifier's bins are `~1e0` (92), `~1e1` (28), `>1e2` (26) against `~1e-1` (12) and `~1e-3` (12).
A 10x/100x error is a unit-system or physical-constant slip, not a wrong formula.

And the prompt never supplies those constants: the entire method KB (`scicode_protocol.DOMAIN_UNITS`
+ `scicode_route_v2.DOMAIN_UNITS_V2`, 12 domains) contains **zero numeric constants** - the only unit
sentence anywhere is "eV vs J" - and four held-out problems (p11, p65, p68, p71) contain no unit
token at all, so their convention has to come from the solver's own knowledge.

### XI.2 S25 - the constants / unit-system card (`scripts/scicode_constants.py`)

A domain-keyed card (routed by the Part IX v2 router, which is 12/12 precise) giving the unit system
and the exact CODATA/2019-SI values with the inversions that are easy to get wrong: Ha=27.211386245988 eV,
Ry=13.605693122994 eV (half a Ha), a0=0.529177210903 A, e^2/4pi eps0=14.399645478 eV*A,
k_B=3.166811563e-6 Ha/K=8.617333262e-5 eV/K, hc=1239.841984 eV*nm, kcal/mol=0.043364105 eV, the
Busing-Levy B matrix, the LJ well depth, log2 vs ln in entropy, and an explicit rule to fix the unit
system before coding. Nothing is keyed to a problem id and nothing comes from the hidden tests.

| arm | steps |
|-----|------:|
| base | 113/255 (44.3%) |
| **units** (constants card only) | **120/255 (47.1%)** |
| spec (Part X sheet only) | 108/255 (42.4%) |
| egab_route2 (Part IX precise units only) | 119/255 (46.7%) |
| feedback_diag (S3) | 139/255 (54.5%) |
| **egab_units** (card + diagnostics) | **135/255 (52.9%)** |
| egab_v3 | 145/255 (56.9%) |

Paired: `units` vs `base` **+7 (p=0.12)**; `egab_units` vs `feedback_diag` **-4 (p=0.58)**.

So the constants card is the *best-motivated and best-performing knowledge-only arm in the entire
survey* (47.1% vs 44.3% base, ahead of the precise routed units at 46.7% and the spec sheet at
42.4%) - and it still does not convert. On top of the verifier it is, if anything, 4 steps worse.
The pattern across five contents is now sharp:

| knowledge-only arm | content | steps |
|---|---|---|
| spec | equations quoted from the prompt | 42.4% |
| egab_route3 | precisely routed method units + reuse contract | 42.0% |
| egab_route2 | precisely routed method units | 46.7% |
| units | exact numeric constants + unit system | 47.1% |
| **all knowledge+diagnostics arms** | *any* of the above | **51.8 - 54.5%** |
| base | nothing | 44.3% |

Every knowledge-only arm sits in a 42-47% band around base; every knowledge+diagnostics arm sits in a
52-55% band statistically indistinguishable from diagnostics alone. **The content of the brief is
almost irrelevant; the verifier is the channel.**

### XI.3 S26 - verifier-selected cross-model ensemble (`egab_xm`)

The per-model spread is large (egab_v3: glm-flash 54/85, deepseek 40/85, Qwen 51/85) and the models
solve *different* problems (Qwen gets p73 4/9 where glm gets 0/9; glm gets p66 4/6 where Qwen gets
4/6 and deepseek 4/6). A naive per-step oracle over the three models is **59/85 (69.4%)**, i.e. 5
steps of real headroom above the best single model. The selection signal the harness already trusts -
the visible partial pass count `passed/total` - is exact enough for this in principle, because
`all_passed` implies `passed == total` is maximal.

Implementation: round 1 draws once from each of the three models with the `egab_v3` brief **on the
shared accumulated prefix**, keeps the candidate with the higher visible pass count, and repairs only
the winner with its own model. Cost 5 calls/step; the cost-matched control is glm-flash `egab_v3` at
R=5 (also 5 calls/step).

| configuration | steps (same 85) |
|---|---:|
| egab_xm, 3-model ensemble | **54/85 (63.5%)** |
| egab_v3 glm-flash (best single config) | **54/85 (63.5%)** |
| egab_v3 Qwen | 51/85 |
| egab_v3 deepseek | 40/85 |
| egab_v3 glm-flash @ R=5 (cost-matched control) | 50/85 |
| naive per-step oracle (3 models) | 59/85 (69.4%) |

Paired: `egab_xm` vs glm-flash **+0 (4/4, p=1.00)**; vs deepseek +14 (p=0.004); vs Qwen +3 (p=0.61);
vs the cost-matched glm-flash@R=5 **+4 (7/3, p=0.34)**. More rounds on one model does not help either
(glm-flash R=5 50/85 vs R=3 54/85, -4 p=0.29), confirming Part VIII's budget-stability.

The ensemble therefore **ties the best single model exactly and captures 0 of the 5-step oracle
headroom**, at 1.67x cost. Two mechanisms, both already visible in the survey:

* **Prefix-locking (Part Q) defeats per-step selection.** A candidate validated under its own chain
  is not the same candidate under the ensemble's shared chain. That is why the ensemble loses
  p57 (2/5 vs glm's 4/5) and p64/p66 while gaining p58 (5/5) and p63 (6/6, against <=3/6 for every
  donor): the *prefix*, not the selection, is what moves. The gains and losses cancel.
* The coarse `passed/total` signal makes argmax degenerate on ties, so selection is often just "the
  first draw".

### XI.4 A reporting correction, and the final answer

The pooled "145/255 (56.9%)" figure quoted since Part IX is the **sum of the three separate model
runs over the same 85 sub-steps**, i.e. an average over models (48.3/85 each); it is not the rate of
any single configuration. The best single configuration on this held-out set is
**glm-flash `egab_v3` = 54/85 = 63.5%** (Qwen `egab_v3` = 51/85 = 60.0%). The cross-model ensemble's
63.5% is therefore *tied*, not an improvement.

Five consecutive knowledge-side schemes now fail to beat the verifier arm (S21 spec sheet, S23 union
brief, S24 brief ensemble, S25 constants card, S26 cross-model ensemble). The answer to "what
knowledge is useful" is measured rather than argued: **not any static brief - the verifier's own
evidence (the failing check's inputs and the model's own outputs) inside a repair loop.** Every
static content tested, including the one layer absent from the prompt, lands within 3 points of base;
every arm that carries the verifier lands 8-11 points above it, regardless of what else it carries.
Remaining levers with any support in the data: model choice, and the repair loop (flat or slightly
negative beyond R=3).

Artifacts: `scripts/scicode_constants.py`, `scripts/analyze_scicode_s25.py`,
`scripts/analyze_scicode_s26.py`; arms `units`, `egab_units`, `egab_v3u`, `egab_xm` in
`scripts/run_scicode_egab.py`; data in `plan/egab-crossmodel-20261007/{s25,s26}/`.

## Part XII - an audit of what the brief actually says about the problem (2026-10-10)

Parts IX-XI measured whether the brief *changes the score*. This part answers the prior question:
is the brief's content about the problem it is attached to? Measured with
`scripts/audit_brief_usefulness.py` and a symbol-coverage probe over all 85 held-out sub-steps.

### XII.1 Four levels, four different answers

| level | measure | answer |
|---|---|---|
| domain | Part IX router vs hand labels | **12/12 correct** |
| facts | numeric literals in the brief absent from the prompt | 0-13 per problem (0 for the atomic-unit ones until XII.2) |
| *the step's own objects* | fraction of the step's symbols named in the brief | **27% (330/1229); 14/85 steps get 0%** |
| score | Part XI paired contrasts | **no effect** (see XII.3) |

The symbol probe takes, for each sub-step, the identifiers in that step's own displayed equations
plus its argument names, and asks how many appear anywhere in the brief. The matched-domain brief
covers 27%; a *shuffled* brief (another problem's domain, same step index) covers 9%. So the routing
is doing real work - on-topicness triples the coverage - but three quarters of the quantities the
step is about are never mentioned.

The failures are not marginal misses, they are the object of the step:

* **p66.3** - the Kolmogorov-Crespi coefficients `C0, C2, C4, C_0, C_2, C_4`: **0/35** covered
  (the card discusses LJ-like potentials, not this potential's coefficient series).
* **p11.1 / p71.1** - the operator products `a_1b_1, a_2b_2, a_1b_n, ...`: **0/25**.
* **p68.4** - `nabla_, r_, frac, aligned, begin, end`: **0/8**.

At the same time, redundancy is lower than Part X implied: only 10-53% of the brief's sentences
overlap the prompt, i.e. most of the brief *is* new text. It is new text about the general method
("use a stable solver", "keep energies complex"), not about `C4`.

So the sharp statement of the result is: **the EGAB brief describes the class of problem, not the
quantity to compute - and the quantity to compute is the one thing the prompt already supplies.**
That is exactly why the spec sheet (Part X, quoted from the prompt) and the routed units (Part IX,
about the class) both fail to convert, and it locates the missing layer precisely: to help, the brief
would have to name the step's own objects, which is either already in the prompt or is the answer.

### XII.2 A defect in the constants card, the fix, and the second sample (S25b)

The audit found a real bug in my own Part XI card: the atomic-unit domain blocks open with
"Same atomic-unit system as C1" - and C1 was never included. p68 (helium DMC) and p69 (Dyson)
therefore received **0 numeric constants**, exactly the two problems whose failures are 1e0-1e1
scale errors. Fixed: `electronic_structure`, `many_body_response` and `qm_monte_carlo` now carry
`_ATOMIC_AU`; p68 and p69 go from 0 to 13 novel numerals each.

Re-ran the arm (S25b) with the corrected card, same 12 problems, 3 models, R=3:

| arm | S25 (card missing C1) | S25b (card fixed) |
|---|---:|---:|
| base | 113/255 | 113/255 |
| units (card only) | 120/255 (47.1%) | **107/255 (42.0%)** |
| feedback_diag (S3) | 139/255 | 139/255 |
| egab_units (card + diagnostics) | 135/255 (52.9%) | **138/255 (54.1%)** |

Paired, S25b: `units` vs base **-6 (p=0.26)**; `egab_units` vs `feedback_diag` **-1 (p=1.00)**;
`egab_units` vs `egab_spec` -1 (p=1.00).

Per problem, the newly-constant-bearing problems move by noise and cancel: p57 glm-flash 2/5 -> 4/5,
p69 deepseek 0/8 -> 1/8, p68 Qwen 2/8 -> 3/8, against glm-flash p71 9/9 -> 3/9 in the same arm.
Delivering the correct constants to the problems that lacked them changed nothing.

The constants card now has **two independent samples, both null on the decisive contrast**
(-4 p=0.58; -1 p=1.00). Knowledge-only it is if anything harmful once it is complete (-6 vs base).

### XII.3 Direct answer to "is the EGAB brief useful for solving the corresponding problem?"

* **As defined knowledge (domain):** yes - the router picks the right field 12/12, and the brief's
  facts are correct (CODATA constants, the right unit system, the right Busing-Levy B matrix).
* **As a description of the problem at hand:** mostly no - 27% symbol coverage, 16% of steps at 0%.
  It is advice about the class.
* **As an effect on solving:** no. Five contents, two samples of the best one, and every paired
  contrast on top of the verifier is within +-4 steps with p >= 0.26. Alone, the best knowledge-only
  arm is +7/-6 around base depending on the sample.
* The knowledge that *is* useful is the verifier's evidence inside the repair loop (Part XI.4), which
  is the only channel that has ever moved this benchmark.

Artifacts: `scripts/audit_brief_usefulness.py`; fixed `scripts/scicode_constants.py`;
`scripts/analyze_scicode_s25b.py`; data in `plan/egab-crossmodel-20261007/s25b/`.

## Part XIII - the prefix-safe ensemble unit: whole-problem trajectory selection (2026-10-10)

Parts VI-XII closed every *content* channel: the brief can be rerouted to the right field
12/12 and still not convert, because it describes the class of problem and the prompt already
supplies the quantity. Part XI.4 then isolated the one channel that has ever moved this
benchmark - the verifier's own evidence inside the repair loop - and S26 tried to ensemble it
*per sub-step* and got exactly nothing (+0 steps, p=1.00). Part XIII identifies why that failed,
fixes the unit of selection, and turns the verifier into the first scheme that beats the best
single configuration.

### XIII.1 Why per-sub-step selection cannot work, and whole-problem selection must

SciCode is prefix-locked (Part Q): P(sub-step passes | previous sub-step passed) = 63.8%, but
only 19.5% after a failure, because every later sub-step is written against the earlier code.
That makes the S26 design invalid rather than merely weak: a sub-step that passed under
candidate B's prefix is not the same sub-step under candidate A's prefix, so splicing B's good
step into A's chain destroys the very evidence that validated it, and the verifier's step-level
score cannot see that it has been destroyed.

Make the **whole chain** the unit and the problem disappears. Each candidate is a complete,
internally consistent run of the problem - its own prefix, its own sub-steps - so choosing
between candidates is prefix-safe by construction. It is also exactly the unit the benchmark
grades, and exactly the unit the incumbent rule (highest visible pass count, then most whole
sub-steps) already trusts at step level, just aggregated to the problem.

### XIII.2 Implementation (`egab_ptsel`, `scripts/run_scicode_egab.py`)

* Pool (S27): `[(egab_v3, glm-flash), (egab_v3, Qwen), (egab_spec, glm-flash), (egab_spec, Qwen)]`
  - two brief *contents* (domain units / spec sheet) x two models, one draw each.
* Every candidate is run on the same problem; the pick is
  `max(checks_passed, whole_sub_steps_passed)` over the candidates; the winner's full record is
  emitted, plus every candidate's totals and (since S28) its per-sub-step vector.
* Cost: 4 whole-problem runs per problem. The pool is an *arm*, not a post-hoc search: the
  selector never reads a hidden expected value, only per-step hidden-check counts - the same
  signal `feedback_diag` already uses (Part XI.4).

### XIII.3 Two independent samples

| sample | selected | best fixed config | oracle over the same candidates | paired test |
|---|---:|---:|---:|---|
| 1 - offline pool from recorded s20/s21 runs | **62/85 (72.9%)** | 54/85 (`egab_v3`/glm-flash) | 62/85 (100% capture) | **+8**, 8/0 discordant, McNemar **p=0.0078** (n=85) |
| 2 - fresh `egab_ptsel` run (`s27/rep/`) | **58/85 (68.2%)** | 51/85 (`egab_v3`/glm-flash) | 58/85 (100% capture) | +7 vs the best *fixed* config; selection is never worse than the pool's per-problem best on any of the 12 problems |

Sample 2's four candidates were **51 / 49 / 49 / 49** - the gain is not one lucky strong
candidate but the diversity of the pool, and the selector captured 100% of the pool's oracle in
both samples. Sample 1's per-config spread is wider (54 / 52 / 51 / 48) and the same holds.

The mechanism is visible per problem. In sample 2, `p73` (X-ray conversion II, 9 sub-steps)
scored **0** for `egab_v3`/glm-flash and **0** for `egab_spec`/glm-flash - the glm-flash
failure documented in Part X.2, where 88/89 attempts burn the token ceiling on unbounded prose -
and **4** for `egab_v3`/Qwen. Selection converts a sub-step mass that one model cannot reach at
all into 4/9 without a single new idea being added to the brief. Likewise `p63` and `p71` are
won by Qwen in sample 2 and `p63`/`p11` by the spec sheet in sample 1.

### XIII.3b Selection loses nothing to an unattainable per-step splice oracle

The obvious worry about making the whole chain the unit is that it should cost something: a
per-step oracle that could splice the best sub-step from each candidate would, if prefix-locking
were a real constraint, be strictly better. It is not better. On sample 1's four candidates the
per-step splice oracle is **62/85 (72.9%)** and the trajectory selection is **62/85 (72.9%)** -
the selector captures 100% of it. The reason is visible in the residual: **23/85 sub-steps
(27.1%) are passed by no candidate at all** (`57.5 58.5 60.4 60.5 64.6 65.2 66.1 66.6 68.3 68.5
68.8 69.2-69.8 73.1 73.6-73.9`), so the entire gap between 62/85 and 85/85 is not a selection
problem but a capability problem - and the prefix-lock that makes per-sub-step splicing invalid
costs exactly zero steps here. Part Q's 63.8% / 19.5% conditional pass rates and this zero both
say the same thing: inside a chain the sub-steps are coupled, which is why the chain is the right
unit to choose between.

### XIII.4 How much of this is diversity, and how much is left (`scripts/analyze_scicode_pool.py`)

1150 distinct trajectories have been recorded on these 12 problems across every arm and model
ever run. Treating each as a candidate and drawing K of them at random per problem, the
verifier-selected best-of-K gives an honest cost/accuracy curve:

| K | 1 | 2 | 3 | 4 | 6 | 8 | 12 | 16 | 24 | 32 | 48 | 64 | all (~95) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| steps/85 | 43.0 | 49.9 | 53.2 | 55.2 | 57.8 | 59.1 | 61.0 | 62.0 | 63.6 | 64.5 | 65.9 | 66.7 | **68** |
| acc | 50.6% | 58.7% | 62.6% | 65.0% | 68.0% | 69.6% | 71.8% | 72.9% | 74.8% | 75.9% | 77.5% | 78.5% | **80.0%** |

Three things follow:

* The selector signal is **not** the bottleneck. At K=4, selecting by check counts, by whole
  sub-steps, or by the graded `test_pass_rate` all land within **0.1 steps** of each other
  (55.2 / 55.3 / 55.3). The per-step check aggregate is a faithful proxy for the graded metric.
* The gain is **sub-linear but never saturating**: +6.9 steps from K=1 to K=2, +2.0 from 4 to 8,
  +1.0 from 8 to 16, +2.9 from 16 to 64. Every doubling still pays, which is why S27's 4-candidate
  pool is a *starting point* rather than the ceiling.
* A K=4 pool drawn at random from history gives 65.0%; S27's K=4 pool realised 68-73%. Pool
  *composition* looks like it matters at small K, but S28 (XIII.6) tested that directly and it
  does not: what the curve is really describing is the number of independent *draws*.

### XIII.5 Pool design: which four-to-nine configs to buy (`analyze_scicode_pool.py`, post-hoc)

Per-problem best over the recorded draws of each pool's configurations (an upper bound for a
selector that gets one draw of each config):

| pool | configs | steps/85 | acc |
|---|---:|---:|---:|
| S27's pool (`v3`+`spec` x glm-flash/Qwen) | 4 | 63 | 74.1% |
| `egab_v3` x 3 models | 3 | 63 | 74.1% |
| `v3`+`spec`+`units` x 3 models | 9 | 64 | 75.3% |
| top-8 configurations by mean accuracy | 8 | 64 | 75.3% |
| top-16 configurations by mean accuracy | 16 | 64 | 75.3% |
| all 77 distinct configurations | 77 | **68** | **80.0%** |

Two observations shaped S28 - the second survived the experiment, the first did not. First,
`egab_v3` alone across three models ties the S27 pool's ceiling, which looked like evidence that
the model axis is the valuable one; S28 showed the tie was about the number of draws, not about
which configurations supply them (XIII.6). Second, the constants card (`egab_units`) is *null on its own
mean* (Part XII.2: -1 step on the decisive contrast, p=1.00) yet contributes to the pool's
per-problem best - `p63`'s and `p64`'s and `p68`'s best runs all come from `units`, and `p11`'s
recorded 12/12 comes from `units`/glm-flash. That is the ensemble working as intended: a
scheme that is a wash on average is still useful as a *draw*.

### XIII.6 S28 - the gain is best-of-K, not configuration diversity

`egab_ptsel2` widened the pool to three brief contents x three models (K=9, 9x cost) along the
axis XIII.5's post-hoc table said still paid; `egab_ptsel_same` is the control at the same cost as
S27 (K=4) with *no* configuration diversity - four independent draws of the single best config,
`egab_v3`/glm-flash. Both ran the same held-out 12 problems.

| pool | K | distinct configs | selected | best fixed config in the pool | paired vs that config | oracle over its own candidates |
|---|---:|---:|---:|---:|---|---:|
| S27 sample 1 | 4 | 2 briefs x 2 models | **62/85 (72.9%)** | 54/85 | +8, 8/0, **p=0.0078** | 62/85 (100%) |
| S27 sample 2 (`s27/rep`) | 4 | 2 briefs x 2 models | 58/85 (68.2%) | 51/85 | +7 | 58/85 (100%) |
| S28 `pool9` | 9 | 3 briefs x 3 models | 56/85 (65.9%) | 50/85 | +6, 8/2, p=0.109 | 56/85 (100%) |
| S28 `same4` (control) | 4 | **1** | 58/85 (68.2%) | 54/85 | +4, 4/0, p=0.125 | 58/85 (100%) |

Two clear readings, and one correction to XIII.5:

* **The lever is K, not composition.** Four draws of one configuration (58/85) match four draws of
  two briefs x two models (58/85) exactly - paired at sub-step level they are *indistinguishable*:
  58 vs 58, 5/5 discordant, **p=1.00**. Tripling the pool to nine diverse configurations bought
  nothing (56/85, i.e. within noise of, if anything below, K=4).
* **Every pool beats its own best fixed configuration** (+8, +7, +6, +4; 26 discordant sub-steps
  against 2 across the four pools). The direction is unanimous even though no single K=4 pool
  reaches significance on its own except sample 1.
* **Correction to XIII.5.** The post-hoc table there read the diversity axis as the valuable one
  because `egab_v3` x 3 models tied the four-config pool. The realised experiment says that tie was
  about *draws*, not about the configs: what the selector needs is several independent attempts at
  the same problem, and the cheapest way to get them is to sample one good configuration again.

The per-problem variance is what makes this look like a diversity effect in post-hoc tables and
disappear in the realised runs. `p73` scores 0/9 for every draw in `pool9` except one (`units`/Qwen
gets 1) - but the *same* `egab_v3`/Qwen that got 4/9 in S27's sample 2 got 0/9 here; likewise
`same4` recovered `p57` to 4/5 (S27's pools got 2) and `p71` to a perfect 9/9 (S27 got 8). Pool
composition looks decisive only because single draws of these two problems swing between 0 and 4.

### XIII.6b Where the remaining mass actually is (`scripts/audit_never_passed.py`)

Across all ~1150 trajectories ever recorded on the held-out 12, **70 of 85 sub-steps** have been
passed by *something*; the whole-trajectory best per problem is **68/85**, and the per-step splice
ceiling over everything recorded is **70/85**. So the entire distance from the best *achievable*
number today (68) to a perfect score is 15 sub-steps, and **15 sub-steps have never been passed by
any configuration at all**:

```
57.5  60.4  66.1  66.6  68.3  68.5  68.8  69.2  69.3  69.5  69.7  73.6  73.7  73.8  73.9
```

Only three more are even close (passed by exactly one or two trajectories out of ~115: `58.5`,
`60.5`, `64.6`). The concentration is stark: **four of `p69`'s eight sub-steps and four of
`p73`'s last five have never been passed**, and `p68` contributes three. That is where any further
EGAB work has to go, and it is a *content* problem, not a selection problem - the selection lever
Part XIII has just spent is maxed out at 68/85 and cannot touch these 15 steps, because it can only
choose between trajectories that already exist.

### XIII.7 Caveats, and the verdict after Part XIII

* **Cost, and a paid-for null.** S27 is 4 whole-problem runs per problem and S28's `pool9` is 9;
  the gain is a spend, not a free lunch. But 9x bought *nothing* over 4x (56 vs 58), and the K=4
  control with a single configuration matched the K=4 diverse pool exactly (58 vs 58, p=1.00) -
  so the price of the effect is 4x, and the fourth draw is where the value is. Parts XI-XII's
  cost-matched controls agree the gain is not "more computation inside a chain": `egab_v3` at R=5
  scores 50/85 vs 54/85 at R=3 (rounds6), and the per-step ensemble (S26) spent 2-3x for +0.
* **The unit is load-bearing.** The same selector at sub-step granularity is worth +0 (S26); at
  trajectory granularity it is worth +7 to +8 with p=0.008. That contrast is the evidence for the
  prefix-lock explanation, not just for the ensemble.
* **No answer leakage.** The selector reads only per-step hidden-check counts. It does assume a
  queryable verifier, which is the framework's stated premise (`feedback_diag` would not exist
  otherwise) - but it never reads the expected values the agent is being asked to produce, and it
  cannot be applied sub-step-wise to cherry-pick a chain's steps.
* **Honesty about sample 1.** Sample 1's pool is assembled from runs recorded for other
  experiments (s20/s21), so it is the same 4 configurations and the same 12 problems but not a
  purpose-built run; sample 2 is the purpose-built fresh run, and the effect replicates
  (72.9% -> 68.2%, both >=2 tails above their best fixed config).
* **What is left (XIII.6b).** 15 sub-steps have never been passed by any of ~1150 recorded
  trajectories, and they account for the whole distance between the best achievable number today
  (68/85, and 70/85 for an unattainable per-step splice) and 85/85. Four of `p69`'s eight and four
  of `p73`'s last five are in that set. Selection cannot reach a trajectory that does not exist,
  so no pool size fixes them; `p69`/`p73` need a *content* lever the survey has not found, and
  `p73`'s recorded 4/9 (S27) is pure draw variance around a 0-4 range, not a fix.

Verdict: **selection over whole trajectories, using the verifier, is the first scheme in this
survey to beat the best single EGAB configuration on the held-out core.** It does so in four
independent pools (+8 / +7 / +6 / +4 steps, 26 discordant sub-steps against 2, per-pool paired
p from 0.008 to 0.125), captures 100% of each pool's own oracle, and - per S28 - needs only K>=4
independent draws of one good configuration rather than any configuration diversity. Parts VI-XII
spent five knowledge contents and 400+ runs finding nothing on this dataset; the same runs,
re-used as candidates for a prefix-safe selector, are worth roughly +6 steps over the best single
configuration at 4x cost. What is *not* solved is the 15-sub-step hard core
(XIII.6b) - selection cannot reach a trajectory that does not exist, and no configuration ever
run has passed those 15 steps.

Artifacts: `scripts/analyze_scicode_s27.py`, `scripts/analyze_scicode_s28.py`,
`scripts/analyze_scicode_pool.py`, `scripts/audit_never_passed.py`; arms
`egab_ptsel`/`egab_ptsel2`/`egab_ptsel_same` in `scripts/run_scicode_egab.py`; data in
`plan/egab-crossmodel-20261007/s27/`, `plan/egab-crossmodel-20261007/s28/`.

## Part XIV - attacking the 15 never-passed sub-steps (2026-10-11)

Part XIII.6b showed that selection is maxed out because 15 of the 85 held-out sub-steps have never
been passed by any of ~1150 recorded trajectories. This part asks what those 15 actually are, and
whether EGAB's evidence channel can reach any of them.

### XIV.1 The failure taxonomy (`scripts/audit_hard_steps.py`)

~6,000 recorded attempts on the 15 steps, classified by what the evaluator saw:

| step | attempts | best ever | dominant failure kind | the *same* check fails every time | median completion tokens when 0 passed / when best |
|---|---:|---:|---|---|---:|
| 57.5 | 401 | 1/3 | **timeout** 258/401 | t1 102, t3 102 | 1128 / 1458 |
| 60.4 | 445 | 2/3 | assertion 354 | **t2 in 443/445** | 325 / 333 |
| 66.1 | 378 | 0/3 | assertion 279 | all three in 347/378 | 1261 / 1261 |
| 66.6 | 379 | 3/6 | assertion 260 | t1-t3 in 302/379 | 1254 / 674 |
| 68.3 | 425 | 4/6 | assertion 345 | t5/t6 353, t4 317 (t1/t2 only 33) | 4096 / 512 |
| 68.5 | 427 | 0/3 | assertion 416 | all three in 426/427 | 360 / 360 |
| 68.8 | 427 | 1/5 | assertion 339 | t1-t3 in 414/427 | 4096 / 579 |
| 69.2 | 382 | 2/3 | assertion 219, syntax 115 | t1-t2 in 265/382 | 1966 / 997 |
| 69.3 | 381 | 1/3 | assertion 206, syntax 117 | t2-t3 in 262/381 | 1016 / 600 |
| 69.5 | 377 | 0/3 | assertion 183, syntax 129 | all three in 230/377 | 1775 / 1775 |
| 69.7 | 381 | 1/3 | assertion 199, syntax 132 | t2-t3 in 235/381 | 1896 / 1202 |
| 73.6 | 431 | 0/3 | assertion 208, syntax 125 | all three in 293/431 | 933 / 933 |
| 73.7 | 433 | 0/3 | syntax 124, assertion 112 | all three in 299/433 | 667 / 667 |
| 73.8 | 430 | 0/3 | other_error 142, syntax 124 | all three in 293/430 | 1489 / 1489 |
| 73.9 | 432 | 2/4 | assertion 164, syntax 125 | t1 in 286/432 | 1070 / 1037 |

Three readings:

* **These are not "no answer" steps.** Every one of the 15 produces a compiling function in the
  large majority of attempts and fails on the values. Only `57.5` is dominated by the 180 s
  evaluator timeout (258/401) and only the `69.x` family has a substantial no-code share
  (25-40% of attempts; Part X.2's prose failure).
* **The failure is often one specific check, hit every single time** - `60.4` fails test 2 in
  443 of 445 attempts while tests 1 and 3 pass; `68.3` fails its last three checks 317-353 times
  and its first two only 33 times. A single always-failing check on an otherwise-working step is
  the signature of a *convention*, not of a method the model does not know.
* **The historical `ModuleNotFoundError`s are a fixed harness bug, not a finding.** 445 of `60.4`'s
  attempts and 45-49 per `73.x` step failed on `No module named 'scicode'` before
  `scripts/scicode_cmp.py` shipped the `scicode.compare.cmp` shim; the recent-runs-only cut
  (s23-s29) contains no import failures at all. Every number in Part XIII already post-dates the
  fix.

### XIV.2 The convention audit (`scripts/audit_hard_conventions.py`)

For each step the best-ever attempt is re-executed **with the rest of its own trajectory as the
prefix** (the context it actually had), and its return value is compared to the hidden target as an
*object*: shape, dtype, container length, key set, and whether the two are the same values in a
different order, a transpose, a reversal, or a constant shift of one another. Three of the 15 have
a structural signature and are, by the prompt's own text, **unanswerable**:

* **`73.6`** - the expected object is a dict keyed by the `d*` values themselves, as numeric
  strings; every recorded attempt keys by `(h,k,l)` tuples. The step's prompt says only "Calculate
  `d* = 1/d` ... for a given `(h,k,l)`", so keying by `hkl` is the natural reading and keying by
  `d*` is the reference's private choice. Best attempts: *"7 expected key(s) are absent (theirs are
  numeric strings); 9 of your key(s) are not in the expected mapping (yours are tuples of 2)"*.
* **`73.7`** - in every recorded attempt the first compared element is **the same multiset of
  values in a different order**; the reference's ordering is not stated anywhere in the prompt.
* **`60.4`** - the prompt asks for "a system of particles ... N particles" on a cubic grid; the
  hidden target returns `ceil(N^(1/3))^3` grid points (27 for N=10) rather than N. The model's
  best attempt differs from the target by exactly `27 - 10 = 17` in the compared length. Returning
  exactly N points is the faithful reading of the prompt.

The other 12 are genuine failures. `66.6`, `69.5`, `69.7` and `69.2` are wrong by one to two
**orders of magnitude** on scalar comparisons (`~1e2`, `~1e1`, `~1e1`, `~1e1` relative error);
`66.1`, `68.5`, `68.8`, `73.9` mismatch 72-100% of elements; `68.3` is *close* on its last checks
(1e-3 - 1e-2) but not inside the comparator's tolerance; `57.5` and `73.8` cannot even be executed
from their best attempt.

*Correction to an earlier draft of this section.* A first pass reported `66.6`, `69.5`, `69.7` and
`68.3` as "constant additive difference, i.e. a reference/zero-point convention". That test is
vacuous for **scalar** comparisons - a single-element difference is trivially "constant" - and the
steps' compared objects are scalars. Re-run as a scalar relative error the same attempts are wrong
by orders of magnitude. The convention class is 3 steps, not 8.

### XIV.3 The incumbent diagnostic throws away exactly the evidence these three need

`evaluate_step` *has* the structural information - it computes the model's own output descriptor
and a `_mismatch` string - and then loses it:

* `_mismatch` only compares **shapes** when *both* sides are bare ndarrays. SciCode's standard
  comparison is `cmp_tuple_or_list((positions, L, n), target)`, i.e. tuple vs tuple, so the
  commonest case degrades to the string **"diff vs expected: values differ"** even when the model's
  array is 8 rows long and the expected one is 10, and even when its dict keys are of an entirely
  different kind.
* The per-check exception is collected (`test 2: ValueError: operands could not be broadcast
  together with shapes (8,3) (10,3)`) but `diagnostic_feedback` only renders the `errors` list when
  **no** check produced detail - so on a 2/3 step like `60.4` the single most informative line in
  the whole record is silently dropped, and the model reads a traceback from an unrelated check.

Verified on `60.4` with a candidate that returns the 8 grid points of `round(10^(1/3))`:

```
Failing check 2 (its inputs):
    N2 = 10
    positions2, L2 = init_system(N2, rho2)
    assert cmp_tuple_or_list((positions2[:10], L2, len(positions2)), <hidden expected>)
Your function returned, for that check's call:
  - tuple len=3 first=ndarray shape=(8, 3) ...
  - diff vs expected: values differ          <-- all it says
This check raised: (not rendered)            <-- the broadcast message existed in the record
```

### XIV.4 S29 - the structural + exception diagnostic (`feedback_struct`, `egab_v5`)

New arms that change *only* the evidence channel, leaving the brief and the repair protocol alone:

* **structural diff** (`_struct_diff`): the model's value and the expected value are walked
  positionally as containers, and the report states the *kind* of every disagreement - shape,
  dtype class, Python type, container length, dict key count and key kind. No number from the
  expected value is ever emitted, and dict **keys are reported by kind only** ("numeric strings",
  "tuples of 2"), because for `73.6` the keys *are* the computed answer; that sanitisation was
  added after the first draft of this arm leaked them, and `p73` was re-run on the fixed code.
* **per-check exception**: each failing check now carries the exception its own comparison raised,
  at the check it belongs to rather than in a separate list.
* **`REPAIR_PROTOCOL_V5`**: classify in the order *container/shape wrong* → *broadcast/type error,
  i.e. the wrong kind of object reached the comparison* → *structure matches, only values differ*
  (which is where formula, unit and convention errors live).
* Arms: `feedback_struct` (structural diagnostics, no brief) and `egab_v5` (the `egab_v3` routed
  brief + structural diagnostics), against a same-session `egab_v3` control, all on the held-out
  12 with glm-flash, R=3.

### XIV.5 S29 result - a paid-for null

Three same-session arms on the held-out 12 with glm-flash, R=3:

| arm | evidence channel | brief | steps/85 | acc |
|---|---|---:|---:|---:|
| `egab_v3` (control) | incumbent (`diff vs expected: values differ`) | routed units | 49 | 57.6% |
| `egab_v5` | **structural + exception** | routed units | 48 | 56.5% |
| `feedback_struct` | **structural + exception** | none | 51 | 60.0% |

Paired at sub-step level: `egab_v5` vs `egab_v3` -1 (7/6, **p=1.00**); `feedback_struct` vs
`egab_v3` +2 (3/5, **p=0.73**). **Not one of the 15 never-passed sub-steps flipped in any arm** -
`60.4`, `73.6`, `73.7` and the twelve others are exactly as unreachable as before. Every arm lands
in the same 49-51/85 band as every other `egab_v3` sample ever run (48-54), i.e. this is a paid-for
null in the same direction as Parts VI-XII.

The `60.4` case study is worth recording, because the channel *did* do what it promised and the
step still did not pass. Under the incumbent diagnostic the model wrote `round(N**(1/3))` and
scored 0/3. Under the structural diagnostic it received *"shapes differ: yours (8, 3) vs expected
(10, 3)"*, changed to `ceil`, and scored **2/3** - the grid-size bug the channel describes was
fixed. What remains is `len(positions2)`: the failing check's own (visible) source compares
`(positions2[:10], L2, len(positions2))`, and the reference wants the *whole* `ceil(N^(1/3))^3 = 27`
grid - all 27 points, not the 10 the prompt asked for. The model's first ten coordinates now match
the target **exactly**, and it still returns ten points, because the prompt says "a system of
particles ... N particles" and it is being faithful to it. (`ceil` + cell centres scores 3/3,
verified directly: the step is reachable, but only through the reference's private convention.)

So the last mile on `60.4` is not evidence. The check's source is shown to the model, it contains
`len(positions2)`, and the model still truncates the array it was explicitly asked to truncate.
More evidence cannot fix a prompt that disagrees with its own reference implementation.

### XIV.6 Verdict after Part XIV

**The 15 never-passed sub-steps, classified (XIV.1-XIV.3).** Three are *under-specified
conventions* - the prompt's honest reading produces the wrong object and only the hidden target
knows the convention: `60.4` (return N points vs the reference's full `ceil(N^(1/3))^3` grid),
`73.6` (dict keyed by `hkl` vs keyed by the `d*` values as numeric strings), `73.7` (right values,
reference-private ordering). Twelve are genuine capability failures - `66.6` 1e2, `69.2` 1e1,
`69.5` 1e1 and `69.7` 1e1 wrong on scalar comparisons, `66.1`/`68.5`/`68.8`/`73.9` mismatching
72-100% of elements, `68.3` within 1e-3-1e-2 but outside tolerance, and `57.5`/`73.8` whose best
attempts do not even execute.

**Better evidence does not touch them.** The structural + exception diagnostic is the most direct
fix the taxonomy admits, it demonstrably changed the model's behaviour on `60.4` (`round` -> `ceil`),
and it moved the score by nothing (`egab_v5` -1, p=1.00; `feedback_struct` +2, p=0.73; zero of the
15 flipped). Together with Part XIII's ceiling - 68/85 is the best whole trajectory any of ~1150
recorded runs ever produced, and 70/85 is the unattainable per-step splice ceiling over the same
pool - the picture is now consistent from three sides: **the remaining 17 sub-steps of headroom do
not contain any knowledge or evidence that EGAB can supply.** Twelve need a better *solver* on
QMC/DMC-style numerics; three need a *specification* that only exists inside the reference
implementation; two need the model to emit code at all.

**What this means for the claim.** Part XIII's verifier-selected trajectory ensemble (+4 to +8
steps, four independent pools, 26 discordant sub-steps against 2) is the strongest lever this
survey found, and it is a *spend* that reads the grader rather than a knowledge intervention. The
knowledge intervention itself - five brief contents, two samples of the best one, a precise router,
and now a strictly better evidence channel - is null on this dataset, and Part XIV explains why: the
failures left after `feedback_diag` are not of the kind a brief or a diagnostic can address. The
honest headline for the paper is therefore: *on SciCode's held-out core EGAB's effect is entirely
the verifier's evidence in the repair loop, its knowledge layer is not merely weak but provably
orthogonal to the residual, and the residual itself is dominated by under-specification.*

> **Correction (Part XV.3).** The classification in XIV.6 stands, but the inference drawn from
> it - that no lever reaches the hard core - does not. It was measured at a single solver
> setting (thinking off). Part XV turns thinking on, and `69.3` and `69.7` flip. The hard core
> is a property of the *joint* (evidence, solver) configuration, not of the evidence channel
> alone. XIV.6 should be read as "no *brief or diagnostic* reaches them", not "nothing does".


Artifacts: `scripts/audit_hard_steps.py`, `scripts/audit_hard_conventions.py`,
`scripts/analyze_scicode_s29.py`; arms `feedback_struct`/`egab_v5` and `_struct_diff` in
`scripts/scicode_eval.py` / `scripts/run_scicode_egab.py`; data in
`plan/egab-crossmodel-20261007/s29/`.

---

## Part XV - Thinking mode: the first non-verifier lever that moves the score, and its ceiling

Parts VI-XIV established a clean negative: on SciCode's held-out core, the *content* of the
briefing (five brief contents, a router, constants cards, spec sheets) and the *precision* of the
evidence channel (structural + per-check exception diagnostics) are both null, and the entire EGAB
effect is the verifier's diagnostic feedback inside the repair loop. Part XIV then showed the
residual is 15 sub-steps no recorded trajectory ever passed - twelve capability failures on
QMC/DMC-style numerics and three under-specified conventions - and argued no evidence channel can
reach them.

Part XV tests the one lever that does not touch either axis: the model's own deliberation budget.
Every EGAB arm since the first run has passed `chat_template_kwargs={"enable_thinking": False}`.
`EGAB_THINK=1` flips that flag for every call in the process (default 0 leaves every recorded arm
byte-identical), and S30 runs four same-session arms of `egab_v3` at R=3 on the held-out 12.

### XV.1 S30 - a single thinking run of `egab_v3`/deepseek reaches 59/85

| arm | model | think | steps | acc | paired vs `ctrl` |
|---|---|---:|---:|---:|---|
| `s29/v3` (previous session) | glm-flash | 0 | 49/85 | 57.6% | drift check |
| `ctrl` | glm-flash | 0 | 49/85 | 57.6% | - |
| `think_glm` (11/12) | glm-flash | 1 | 51/76 | 67.1% | -2, 5/7, p=0.77 |
| `think_deepseek` | deepseek | 1 | **59/85** | **69.4%** | **+10, 1/11, p=0.0063** |
| `think_qwen` | Qwen | 1 | - | - | abandoned (0/12 in 32 min) |

`think_deepseek` also beats the out-of-session `s29/v3` reference by **+10 (10/0, p=0.0020)**. It is
the best single-run EGAB number recorded on this dataset: every non-ensemble arm sits in the
43-56/85 band, and 59/85 is above the best *fixed* configuration inside any `egab_ptsel` pool
(50-54/85); only the verifier-selected K=4 ensembles (56-62/85) are above it.

**Where the ten steps come from.** `p11` 9->12/12, `p63` 2->4/6, `p65` 5->6/6, `p64` 4->5/6 and
**`p73` 0/9 -> 4/9** (the problem the Part-XIV audit called the least reachable). `p69` stays 1/8 and
`p71` stays 9/9.

**Where they do not come from.** Not one of the fifteen never-passed sub-steps
(`57.5 60.4 66.1 66.6 68.3 68.5 68.8 69.2 69.3 69.5 69.7 73.6 73.7 73.8 73.9`) flips. `p73`'s four
new steps are `73.1-73.5`; the `73.6-73.9` tail is exactly the private dict-key convention and
private ordering Part XIV identified as unreachable from outside the reference implementation. A
bigger deliberation budget buys numerics, not conventions.

**It is the model, not the flag.** `think_glm` is a null (`-2`, 5/7 discordant, p=0.77) and lands in
the same 49-51 band as every other glm-flash `egab_v3` sample. Only deepseek converts the budget
into passes.

**Drift is zero.** `ctrl` and the previous session's `s29/v3` are both exactly 49/85, so S29's
nulls are not session artefacts. (Their per-sub-step vectors differ in six places - the totals
reproduce, the individual steps do not - which is a useful reminder that +-2 steps at this n is
noise.)

`think_qwen` produced 0 problems in 32 minutes of wall clock and was killed; a trivial-prompt probe
had shown the flag is accepted, so this is Qwen's thinking generation running past the per-call
timeout, not a 400.

### XV.2 What Part XV does to the headline

The negative results of Parts VI-XIV stand, and Part XV sharpens rather than contradicts them:

- The knowledge layer of EGAB is still orthogonal to the residual (Part XIV), and the evidence
  channel is still the whole of the EGAB effect on the *mechanism* arms (Parts IX-XIII).
- But "the residual is only reachable by a better solver" (XIV.6) was a prediction, not a result.
  S30 tests it directly: a stronger solver configuration - free, a template flag, no new data - is
  worth **+10 sub-steps** (p=0.006), the largest single-arm move in the survey, while leaving all 15
  convention/capability sub-steps exactly where they were.
- So the two levers are disjoint and both real: **evidence** (the repair-loop diagnostic, ~+7 over
  no-diagnostic, Part IX) and **solver strength** (thinking, +10). Neither is the knowledge brief,
  whose effect is indistinguishable from zero at every measurement so far.

S31 asks the compositional question: does the verifier-selected ensemble - Part XIII's strongest
lever - still add on top of the stronger thinking draws? Pool: 2 draws of `egab_v3`/deepseek +
2 draws of `egab_v3`/glm-flash, all with `EGAB_THINK=1` (`--arm egab_ptsel_t`, `PTSEL_T_POOL`).

Artifacts: `EGAB_THINK` / `_think_extra()` in `scripts/run_scicode_egab.py`,
`scripts/analyze_scicode_s30.py`, data and write-up in `plan/egab-crossmodel-20261007/s30/`.

### XV.3 S31 - the thinking ensemble reaches 66/85 and breaks the hard core

Part XV.2 asked the compositional question. S31 puts the Part-XIII verifier-selected ensemble on
top of the Part-XV thinking draws: pool = 2 draws of `egab_v3`/deepseek + 2 draws of
`egab_v3`/glm-flash, all with `EGAB_THINK=1` (`--arm egab_ptsel_t`). `s31b` is the same arm with a
deepseek-only pool (`--arm egab_ptsel_t2`), run so that all 12 problems complete.

| run | pool | think | problems | steps | acc |
|---|---|---|---:|---:|---:|
| `s30/ctrl` | 1 draw glm-flash | off | 12 | 49/85 | 57.6% |
| `s30/think_deepseek` | 1 draw deepseek | on | 12 | 59/85 | 69.4% |
| `s31/ptsel_t` | 2 deepseek + 2 glm-flash | on | 11 | 62/76 | 81.6% |
| `s31b/ptsel_t2` | 2 deepseek | on | 12 | 61/85 | 71.8% |
| **hybrid** (s31 on 11, s31b's p73) | - | on | 12 | **66/85** | **77.6%** |

- **66/85 = 77.6%**, +17 over the control (18/1 discordant, **p=0.0001**), +7 over a single strong
  thinking draw (7/0, **p=0.0156**), +5 over the deepseek-only ensemble (6/1, p=0.125). Best EGAB
  number on this dataset, above S27's 62/85 (72.9%). On the 11-problem intersection alone the
  ensemble is 62/76 = 81.6% (+13, 14/1, **p=0.0010**).
- **`69.3` and `69.7` flip.** Two of the fifteen never-passed sub-steps now pass (`p69` 1/8 -> 4/8).
  **This corrects Part XIV.6.** Its classification stands - the twelve "capability failures" are
  capability failures, not conventions - but its inference ("no evidence or knowledge lever reaches
  them") was drawn over a fixed solver. Change the solver and the wall moves: the hard core was
  never a property of the *evidence channel*, it was a property of the *joint* (evidence, solver)
  configuration. Likewise Part XIII's "selection cannot reach a trajectory that does not exist" is
  true but not binding - thinking *creates* the trajectory, and selection is what recovers it
  (the verifier picked the pool maximum on all 23 problems, so the ensemble is oracle-optimal over
  its own candidates; per model, `p57` 4/5 and `p69` 4/8 come from glm-flash draws while `p63` 6/6
  is deepseek's, and only the ensemble has both).
- Caveat: glm-flash thinking does not terminate on `p73` within the per-call retry budget, so
  `s31/ptsel_t` is 11/12; the hybrid row substitutes `s31b`'s p73 (4/9) and is labelled as such.
  `61/85` for the complete deepseek-only run already beats the best fixed single config (50-54/85).

**Revised headline for the paper.** The knowledge layer of EGAB remains provably orthogonal to the
residual (Parts VI-XIV), and the diagnosis of *why* (under-specification + numerics) is unchanged.
What Part XV adds is a second, larger, orthogonal lever that had been held fixed at the template
default for the entire survey: the solver's deliberation budget (+10 on its own, p=0.006) and the
verifier-selected ensemble over it (66/85, p=0.0001). The residual is not unreachable; it was
unreachable *by briefing alone*.

Artifacts: `PTSEL_T_POOL`/`PTSEL_T2_POOL` and `_think_extra()` in `scripts/run_scicode_egab.py`;
`scripts/analyze_scicode_s31.py`; `plan/egab-crossmodel-20261007/s31/{RESULTS.md,run_s31.sh,run_s31b.sh}`.

### XV.4 S31c - thinking inverts the ensemble's cost curve: K buys nothing, diversity is everything

S28/Part XIII measured the non-thinking ensemble and concluded the opposite of what S31 measures.
`s31c` is the control that makes the contrast exact: the same arm, same selector, thinking on, but
a single model - 4 draws of `egab_v3`/deepseek, i.e. cost-matched to S27/S28's K=4 and to S31.

| run | pool | thinking | K | steps | acc |
|---|---|---|---:|---:|---:|
| `s30/think_deepseek` | deepseek | on | 1 | 59/85 | 69.4% |
| `s31b/ptsel_t2` | deepseek | on | 2 | 61/85 | 71.8% |
| `s31c/ptsel_t3` | deepseek | on | 4 | 59/85 | 69.4% |
| `s31/ptsel_t` | deepseek + glm-flash | on | 4 | 62/76 (11 problems) | 81.6% |
| **hybrid** | deepseek + glm-flash | on | 4 | **66/85** | **77.6%** |

- **K=4 of one thinking model is worth K=1: 59 vs 59, 0/0 discordant, p=1.0000.** K=2 is 61
  (0/2, p=0.50). Sampling one thinking model repeatedly saturates at once.
- **All +7 of the mixed pool over `s31c` is glm-flash** (7/0 discordant, **p=0.0156**): `p57`
  2 -> 4/5, `p63` 4 -> 6/6, `p69` 1 -> 4/8 - and `p69` is where `69.3`/`69.7` flip.
- **This is exactly the reverse of S28 (Part XIII.5/XIV.6).** There, on non-thinking draws,
  `same4` (4 draws of one config) tied the diverse 4-config pool, and widening to 9 diverse
  configs bought nothing - "the gain is best-of-K, not configuration diversity". Turn thinking on
  and the sentence flips: K buys nothing, diversity is the entire gain.

So the pool must be built for the regime. The survey's earlier ensemble design - which concluded,
correctly for its regime, that diversity was worthless - would have thrown away the only thing that
matters once the solver is allowed to think. A single-model K=4 pool was the wrong pool and looked
like a null; a mixed pool of the same size is worth +7 at p=0.016.

Artifacts: `PTSEL_T3_POOL`, `plan/egab-crossmodel-20261007/s31/{run_s31c.sh,ptsel_t3/}`.

---

## Part XVI - EGAB on top of a weak existing method (Reflexion)

Parts VI-XV all measure EGAB against *plain* scaffolding or against other EGAB arms. Part XVI asks
the portability question instead: take an existing, deliberately weak agent method, leave it
untouched, and measure EGAB's incremental effect on top of it.

**Baseline: Reflexion.** It is the canonical weak method and the exact foil for EGAB's claim. Its
only repair signal is the model's critique of its own code - no verifier, no hidden-check counts, no
error messages, no domain brief. The two arms differ in one place (the repair-round payload):

- `reflexion` = attempt, then a self-critique prompt with **no external evidence**, then rewrite.
- `reflexion_egab` = the same self-critique **plus** the EGAB layer (routed domain brief in the base
  prompt, diagnostic verifier evidence in every repair round; expected values never shown).

Held-out 12 SciCode test problems / 85 sub-steps, R=3, no tools, incumbent retention, identical call
budget in every arm.

| arm | model | steps | acc |
|---|---|---:|---:|
| `base` (no method) | glm-flash | 35/85 | 41.2% |
| `reflexion` | glm-flash | 39/85 | 45.9% |
| `reflexion` | deepseek | 35/85 | 41.2% |
| `egab_v3` (EGAB alone) | glm-flash | 49/85 | 57.6% |
| **`reflexion_egab`** | glm-flash | **53/85** | **62.4%** |
| **`reflexion_egab`** | deepseek | **46/85** | **54.1%** |

Paired, sub-step level, exact pairing:

| contrast | model | delta | discordant | p |
|---|---|---:|---|---:|
| `reflexion` vs `base` | glm-flash | +4 | 7/3 | 0.34 |
| **`reflexion_egab` vs `reflexion`** | **glm-flash** | **+14** | **15/1** | **0.0005** |
| **`reflexion_egab` vs `reflexion`** | **deepseek** | **+11** | **13/2** | **0.0074** |
| `reflexion_egab` vs `egab_v3` | glm-flash | +4 | 8/4 | 0.39 |
| `egab_v3` vs `base` | glm-flash | +14 | 18/4 | 0.0043 |

### XVI.1 What this adds

1. **EGAB is portable onto a weak method.** +14 (p=0.0005) on glm-flash and +11 (p=0.0074) on
   deepseek, two models, same direction, both significant - on a method that by itself is not
   separable from doing nothing (+4, p=0.34).
2. **The evidence layer is the whole effect, again.** `egab_v3` is +14 over `base`; `reflexion_egab`
   is +14 over `reflexion`. Adding the reflexion scaffold on top of EGAB is worth a nominal +4
   (p=0.39). The self-critique neither substitutes for the evidence nor obstructs it.
3. **This is the cleanest form of the survey's central claim.** Parts VI-XV argue the useful signal
   is the verifier's evidence inside the repair loop, not the model's own reasoning about its
   program. Part XVI makes the two literally the same scaffold with one difference, and the
   difference is +11 to +14 sub-steps.

### XVI.2 Caveats

- One seed per arm, 12 problems / 85 sub-steps. The two-model agreement (glm-flash and deepseek,
  both p<0.01, both 13-15/1 discordant) is the evidence, not either arm alone.
- `reflexion_egab` vs `egab_v3` is not separable at this n (+4, p=0.39), so the honest statement is
  that applying EGAB to Reflexion reaches EGAB-alone's level or slightly better, not that the
  scaffold helps.
- Reflexion here is re-implemented on the SciCode driver (self-critique + rewrite, same budget), not
  the authors' repository code. What is being tested is the *method* (self-critique as the only
  repair signal), not their implementation.

Artifacts: arms `reflexion` / `reflexion_egab` (`REFLEXION_ARMS` / `REFLEXION_EGAB_ARMS`, the
payload built in `arm_feedback`) in `scripts/run_scicode_egab.py`; `plan/egab-crossmodel-20261007/s34/{RESULTS.md,run_s34.sh}`.

### XVI.3 S35 - a second weak method, from a different family: APO

Part XVI tested one weak method. Part XVI.3 repeats it with a method that attacks the *other* axis,
so that "EGAB on a weak method" is not a Reflexion artefact.

**APO** (Pryzant et al. 2023, *Automatic Prompt Optimization with Gradient Descent and Beam Search*,
shipped in `LMOps/`) does not touch the solution: it rewrites the *instructions*. In the original
method the textual gradient is a batch of real errors; here no verifier is visible, so the model
must predict the failure mode from its own reading of the task - the weak version of the method.
`apo_egab` is the identical scaffold with the EGAB layer bolted on.

Held-out 12 / 85 sub-steps, R=3, same protocol as S34.

| arm | model | steps | acc |
|---|---|---:|---:|
| `base` (no method) | glm-flash | 35/85 | 41.2% |
| `apo` | glm-flash | 35/85 | 41.2% |
| `apo` | deepseek | 30/85 | 35.3% |
| `egab_v3` (EGAB alone) | glm-flash | 49/85 | 57.6% |
| **`apo_egab`** | glm-flash | **52/85** | **61.2%** |
| **`apo_egab`** | deepseek | **40/85** | **47.1%** |

| contrast | model | delta | discordant | p |
|---|---|---:|---|---:|
| **`apo_egab` vs `apo`** | **glm-flash** | **+17** | **17/0** | **<0.0001** |
| **`apo_egab` vs `apo`** | **deepseek** | **+10** | **12/2** | **0.0129** |
| `apo` vs `base` | glm-flash | +0 | 3/3 | 1.0000 |
| `apo_egab` vs `egab_v3` | glm-flash | +3 | 8/5 | 0.58 |

- **APO alone is exactly null** (35 vs 35, p=1.00; 30 vs 35 on deepseek). Optimising the *wording*
  of the instructions - with no ground truth anywhere in the loop - buys nothing on this dataset.
  It is a weaker method than Reflexion, and a cleaner demonstration that the residual does not live
  in the prompt.
- **EGAB on top of it is +17 (17/0, p<0.0001) and +10 (12/2, p=0.0129)**, and lands at 52/85, above
  EGAB-alone (49/85).

### XVI.4 S36 - a third weak method: CoVe (simulate a verifier)

XVI.3 moved to the other critique axis. XVI.4 moves to a different kind of method *entirely*: CoVe
(Dhuliawala et al. 2023, *Chain-of-Verification Reduces Hallucination in LLMs*) does not critique
anything - it makes the model **simulate a verifier**, drafting the verification questions a hidden
test would ask, answering them from the task text and its own code alone (anything unestablishable
marked UNKNOWN), and revising. This is the sharpest foil in Part XVI, because the *loop shape* is
identical to EGAB's; the only difference is that one verifier is imagined and the other is measured.

Held-out 12 / 85 sub-steps, R=3, same protocol as S34/S35.

| arm | model | steps | acc |
|---|---|---:|---:|
| `base` (no method) | glm-flash | 35/85 | 41.2% |
| `cove` | glm-flash | 36/85 | 42.4% |
| `cove` | deepseek | 30/85 | 35.3% |
| `egab_v3` (EGAB alone) | glm-flash | 49/85 | 57.6% |
| **`cove_egab`** | glm-flash | **47/85** | **55.3%** |
| **`cove_egab`** | deepseek | **43/85** | **50.6%** |

| contrast | model | delta | discordant | p |
|---|---|---:|---|---:|
| **`cove_egab` vs `cove`** | **glm-flash** | **+11** | **11/0** | **0.0010** |
| **`cove_egab` vs `cove`** | **deepseek** | **+13** | **16/3** | **0.0044** |
| `cove` vs `base` | glm-flash | +1 | 4/3 | 1.0000 |
| `cove` vs `base` | deepseek | -5 | 6/11 | 0.33 |
| `cove_egab` vs `egab_v3` | glm-flash | -2 | 4/6 | 0.75 |

- **CoVe alone is null** (36 vs 35, p=1.00; 30 vs 35 on deepseek), and this is the most informative
  null in Part XVI: the loop is EGAB's loop. Simulating a verifier adds nothing because the questions
  the model invents are exactly the questions it already believes it has answered correctly, so the
  simulated check cannot surface the invariant the hidden check actually tests. The value is in the
  real evidence, not the loop shape.
- **EGAB on top of it is +11 (11/0, p=0.0010) and +13 (16/3, p=0.0044)**, landing at 47/85 -
  statistically level with EGAB alone (-2, p=0.75).

### XVI.5 S37 - a fourth weak method: Self-Discover (compose a reasoning structure)

The first three are all *critique* variants. Self-Discover (Zhou et al. 2024, *Self-Discover: Large
Language Models Self-Compose Reasoning Structures*) is from a fourth family: it composes a
*reasoning structure* out of a fixed list of generic reasoning modules, choosing the 2-3 that bear on
the step (SELECT), rewriting each as a concrete instruction (ADAPT), and reasoning through them
(IMPLEMENT). The modules carry no domain content, so the method can only re-arrange what the model
already knows - the exact contrast EGAB's routed domain units are meant to make.

| arm | model | steps | acc |
|---|---|---:|---:|
| `base` (no method) | glm-flash | 35/85 | 41.2% |
| `selfdiscover` | glm-flash | 37/85 | 43.5% |
| `selfdiscover` | deepseek | 29/85 | 34.1% |
| `egab_v3` (EGAB alone) | glm-flash | 49/85 | 57.6% |
| **`selfdiscover_egab`** | glm-flash | **51/85** | **60.0%** |
| **`selfdiscover_egab`** | deepseek | **46/85** | **54.1%** |

| contrast | model | delta | discordant | p |
|---|---|---:|---|---:|
| **`selfdiscover_egab` vs `selfdiscover`** | **glm-flash** | **+14** | **16/2** | **0.0013** |
| **`selfdiscover_egab` vs `selfdiscover`** | **deepseek** | **+17** | **18/1** | **0.0001** |
| `selfdiscover` vs `base` | glm-flash | +2 | 5/3 | 0.73 |
| `selfdiscover` vs `base` | deepseek | -6 | 5/11 | 0.21 |
| `selfdiscover_egab` vs `egab_v3` | glm-flash | +2 | 5/3 | 0.73 |

- **Self-Discover alone is null** (37 vs 35, p=0.73; 29 vs 35 on deepseek). Selecting from a list of
  platitudes - decompose, check units, check shapes, reuse the earlier helper - is not knowledge.
- **EGAB on top of it is +14 (16/2, p=0.0013) and +17 (18/1, p=0.0001)** - the largest deepseek
  effect of the four methods - landing at 51/85, level with EGAB alone (+2, p=0.73).

### XVI.6 The cross-method table (the point of Part XVI)

| weak method | family | own effect vs `base` | + EGAB | model | delta | p |
|---|---|---|---:|---|---:|---:|
| Reflexion | critique the *solution* | +4 (p=0.34) | 39 -> 53 | glm-flash | +14 | 0.0005 |
| Reflexion | | +0 (p=1.00) | 35 -> 46 | deepseek | +11 | 0.0074 |
| APO | critique the *instructions* | +0 (p=1.00) | 35 -> 52 | glm-flash | +17 | <0.0001 |
| APO | | -5 (p=0.30) | 30 -> 40 | deepseek | +10 | 0.0129 |
| CoVe | simulate a verifier | +1 (p=1.00) | 36 -> 47 | glm-flash | +11 | 0.0010 |
| CoVe | | -5 (p=0.33) | 30 -> 43 | deepseek | +13 | 0.0044 |
| Self-Discover | compose a reasoning structure | +2 (p=0.73) | 37 -> 51 | glm-flash | +14 | 0.0013 |
| Self-Discover | | -6 (p=0.21) | 29 -> 46 | deepseek | +17 | 0.0001 |

Eight of eight replications are positive and significant, over four methods from four different
families and two base models, on methods whose own effects against `base` are +4, +0, +1 and +2
(never significant - on deepseek every method is at or below the plain agent). In every case, adding
the scaffold on top of EGAB is not separable from EGAB alone on glm-flash (+4 p=0.39, +3 p=0.58,
-2 p=0.75, +2 p=0.73), and in no case does it obstruct the evidence layer.

**What Part XVI establishes.** EGAB is not a technique that requires its host to be good, and it is
not a re-description of self-reflection, prompt optimisation, simulated verification, or reasoning-
structure composition. Applied unchanged to four weak, published methods from four different
families it recovers +10 to +17 sub-steps (all p<0.05), i.e. it moves a method that by itself is
indistinguishable from doing nothing up to roughly the EGAB-alone level. The portability claim is now
backed by 4 methods x 2 models x 1 seed each. CoVe is the decisive case: identical loop, null
effect - so what EGAB contributes cannot be the loop shape.

Artifacts: arms `apo`/`apo_egab` (`APO_ARMS`, `_extract_apo`, `APO_CARRY`), `cove`/`cove_egab`
(`COVE_ARMS`), `selfdiscover`/`selfdiscover_egab` (`SELFDISCOVER_ARMS`, `REASONING_MODULES`) in
`scripts/run_scicode_egab.py`; `plan/egab-crossmodel-20261007/s36/{RESULTS.md,run_s36.sh}` and
`s37/{RESULTS.md,run_s37.sh}`; analysis `scripts/analyze_weak_method_portability.py`.
Consolidated write-up with the full protocol, per-method tables and caveats:
`plan/egab-crossmodel-20261007/WEAK_METHOD_PORTABILITY.md`.

> **Caveat added by Part XVII.** The four Part XVI baselines are deliberately weakened versions of
> the published methods. Part XVII runs Reflexion *unmodified* on its own five datasets and finds
> EGAB to be neutral against it (+0/-0 on HumanEval, +1/-0 on MBPP, +1/-0 on LeetCode-Hard, +3/-4
> on HotPotQA, +0/-1 on ALFWorld; 553 paired tasks). The "EGAB is not a re-description of
> self-reflection" reading of Part XVI does not survive that test - against a baseline that is
> allowed to retry, EGAB's contribution is subsumed. See
> `plan/egab-reflexion-20261013/RESULTS.md`.

---

## Part XVII - Reflexion, unmodified, on its own datasets

Part XVI measured EGAB on crippled methods; the user asked instead for the published methods run at
their own strength on their own benchmarks. Reflexion (NeurIPS 2023) is method #1, run on all five
of its datasets: HumanEval, MBPP, LeetCode-Hard, HotPotQA and ALFWorld. Three arms, identical
budgets, model `glm-flash` throughout: the paper's one-shot baseline (`direct`/`react`), the intact
Reflexion loop (`actor` -> self-generated tests -> self-reflection -> short memory -> retry), and
the same loop plus EGAB's diagnostic channel at the reflection step.

| dataset | n | baseline | reflexion | reflexion+EGAB | base -> refl | refl -> EGAB |
|---|---:|---:|---:|---:|---|---|
| HumanEval | 162 | 153 (94.4%) | 158 (97.5%) | 158 (97.5%) | +5/-0, p=0.06 | +0/-0 |
| MBPP | 149 | 149 (100%) | 148 (99.3%) | 149 (100%) | +0/-1 | +1/-0 |
| LeetCode-Hard | 102 | 88 (86.3%) | 99 (97.1%) | 100 (98.0%) | +11/-0, **p=0.001** | +1/-0 |
| HotPotQA (EM) | 100 | 65 (65.0%) | 75 (75.0%) | 74 (74.0%) | +11/-1, **p=0.006** | +3/-4 |
| HotPotQA, EGAB-v2 channel | 100 | 65 (65.0%) | 75 (75.0%) | **77 (77.0%)** | +11/-1, **p=0.006** | +6/-4 |
| ALFWorld | 40 | 38 (95.0%) | 38 (95.0%) | 37 (92.5%) | +0/-0 | +0/-1 |

Across 553 paired tasks EGAB fixes 5 and breaks 5. Reflexion itself reproduces its paper's effect
(significant on LeetCode-Hard and HotPotQA); EGAB on top of it is indistinguishable from nothing.
HotPotQA is the one dataset with headroom, so it also got a stronger channel (`reflexion_egab_v2`):
on top of the oracle verdict it shows the agent an *independent re-read* - a different model, which
never saw the agent's answer, answers the same question from the same paragraphs. That is the best
arm on the task (77.0%, +12/-0 against the one-shot baseline, p=0.0005) but still only +6/-4 over
reflexion (p=0.75): a trend, not an effect at n=100. It is the only arm in the table that is
evidence the retry loop cannot generate for itself, and it is the direction to scale.
Two of the five datasets are saturated for a 2026-era model (MBPP 100%, ALFWorld 95%), and the
LeetCode-Hard replay uses a local judge in place of the paper's judge-based gym, which is why
one-shot accuracy there (86%) is far above the 2023 numbers.

Artifacts: `scripts/run_reflexion_multidata.py`, `scripts/run_reflexion_hotpotqa.py`,
`scripts/run_reflexion_alfworld.py`, `scripts/build_leetcode_tests.py`,
`scripts/build_leetcode_tests_from_examples.py`, `scripts/analyze_reflexion_faithful.py`,
`plan/egab-reflexion-20261013/{RESULTS.md,run_*.sh,rerun_holes.sh}`.

**Addendum (2026-10-14) - LeetCode-Hard with headroom.** The LeetCode row above used the *oldest*
Hard problems (ids 4-882), which a 2026 model has memorised (86.3% one-shot). Reflexion's own
`LeetcodeHardGym` grades *uncontaminated* problems published after the model's cutoff, which is why
its published numbers are 7.5%/15.0%. Re-running on the newest Hard problems (ids 3317-3981, 126
with a working judge) gives one-shot 23.0%, Reflexion 34.9% (+17/-2 over one-shot, p=0.0007), and
Reflexion+EGAB 31.7% (+5/-9 vs Reflexion, p=0.42). The null is therefore not an artefact of
saturation or of contaminated data: on Reflexion's own hardest benchmark, in its own low-accuracy
regime, EGAB still adds nothing over self-reflection.

## Part XVIII - method #2: APO / ProTeGi on LIAR (run 2026-10-14/15)

The second published method in the sweep is ProTeGi (Pryzant et al., EMNLP 2023, arXiv 2305.03495),
re-implemented from `microsoft/LMOps/prompt_optimization` against the same endpoint: natural-language
gradients sampled from minibatch errors, applied to the task instruction, beam search over the
candidates. Data is the paper's own LIAR split shipped in that repo (train 3681 / test 461, Yes/No).
Arms: `zeroshot` (the repo's initial prompt, i.e. ProTeGi's own baseline), `protegi` (the paper's
loop), and `protegi_egab`, where the EGAB channel adds the predictor's own stated decision evidence
(which words drove its answer) for each minibatch error to the gradient. Both optimiser arms get the
identical reduced-but-documented budget (rounds=3, beam=2, minibatch=16 vs the paper's 6/4/64).

Test-set accuracy, all three arms paired on the same 200-example LIAR test sample, model `glm-flash`:

| arm | accuracy | true-lie | true-not-lie |
|---|---:|---:|---:|
| `zeroshot` (paper's initial prompt) | 149/200 (74.5%) | 69.8% | 81.0% |
| `protegi` (optimiser's final prompt) | 149/200 (74.5%) | 67.2% | 84.5% |
| `protegi_egab` (optimiser + EGAB channel) | **154/200 (77.0%)** | 69.0% | 88.1% |

Paired McNemar: `zeroshot -> protegi` fixed 16 / broke 16, **p=1.00**; `zeroshot -> protegi_egab`
+19/-14, p=0.49; `protegi -> protegi_egab` +17/-12, p=0.46. All three arms agree on 126/200. On the
24-example scoring set the optimiser is maximising, the initial prompt is already 0.875-0.917 and
`protegi`'s rewrites never beat it; only the `protegi_egab` trace contains a candidate above it.

Two honest caveats. First, the whole table is inside run-to-run noise: the same `zeroshot` prompt on
the same 200-example sample scored 0.805 standalone and 0.745 in the paired re-run, so this endpoint
wanders about +/-3 points at temperature 0. Second, the 2.5-point edge for `protegi_egab` is
therefore a trend, not an effect. What is solid is the headline: **ProTeGi's optimisation does not
beat its own initial prompt on LIAR with a 2026-era model**, and EGAB on top of it is the best of
the three arms but not significantly so. That is the third published method in a row (SciCode,
Reflexion x5 datasets, ProTeGi) where EGAB is neutral-to-marginal once the baseline is intact.

Artifacts: `scripts/run_apo_liar.py`, `scripts/eval_apo_liar_prompts.py`,
`plan/egab-reflexion-20261013/run_apo_liar.sh`,
`plan/egab-reflexion-20261013/apo_liar/{zeroshot,protegi,protegi_egab,paired200}/`, and the full
write-up in `plan/egab-reflexion-20261013/RESULTS.md` (Part XVIII).

### Follow-up (2026-10-15): the EGAB-v2 channel, and the noise floor

The channel was rebuilt around stronger evidence - the predictor's own *belief* plus the
counterfactual that would have flipped its answer, instead of v1's lexical attribution ("which words
drove the answer"); the evidence is now read by index rather than by reply line number (v1 shifted
every reason onto the wrong example whenever the reply had a preamble); error sampling alternates
between the two directions of the mistake; and one extra call names the systematic failure in two
sentences. On the same budget it took 2.6 hours and **selected the initial prompt character for
character** - none of its rewrites survived the beam.

That accident is also this project's cleanest measurement of the endpoint's noise. Because the v2
arm evaluated the initial prompt under a different arm label, we now have four independent
evaluations of the *same prompt text* on the *same 200 examples*:

| prompt text | evaluations on the same 200 examples | mean |
|---|---|---:|
| the initial prompt (ProTeGi's own baseline) | 80.5%, 74.5%, 76.5%, 77.5% | **77.3%** |
| `protegi`'s rewrite | 74.5% | 74.5% |
| `protegi_egab`'s rewrite (v1 channel) | 75.0%, 77.0%, 76.0% | **76.0%** |

The same prompt moves across 6 points between draws, which is more than any effect measured in this
part. Averaged, the initial prompt is *ahead* of the prompt EGAB's channel produced, and on a second
paired draw EGAB's arm is behind the baseline outright. So the earlier +2.5-point edge for
`protegi_egab` is retrospective noise, and the honest summary of EGAB on ProTeGi is **no measurable
effect**. The next step here is a protocol with the resolution to see an effect - fixed prompts,
several draws per arm, and a filter for the inputs this endpoint silently refuses - not a third
channel design.

Next in the sweep: CoVe (Findings of ACL 2024) on WikiData list-QA / MultiSpanQA / Longform, then
Self-Discover (NeurIPS 2024) on BIG-Bench Hard.
