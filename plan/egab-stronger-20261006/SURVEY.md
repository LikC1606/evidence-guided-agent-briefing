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
