# Real structure/property task: development result

2026-10-06. Frozen DeepSeek Flash screen; post-hoc feature audit. This round
contains 13 model requests across separately recorded delivery attempts and
the completed scientific cohort. No requests or forest refits were made for
the post-hoc audit, and no primary predictions or scores were changed.

## What this round establishes

On one natural failed initial program, a bulk-modulus method paragraph yields
a final test MAE of **0.087927**, versus **0.101599** after a no-material revision:
a **13.46% reduction**. A background-only revision has MAE **0.143424**. These
three revisions share the exact initial candidate and public error feedback.
Only this initial state has a complete numerical N/B/M comparison. The other
state loses both controls to transport disconnections, so the result is one
local matched observation, not a replicated predictive-quality advantage.

The audit also finds a concrete distinction between mentioning a scientific
representation and computing it successfully. The background revision catches
an invalid descriptor configuration and substitutes zeros; a method revision
silently loses three neighbor descriptors. Both still return finite predictions.
Thus executable-code delivery alone misses failures in realizing the proposed
method. These probes do not identify the cause of the MAE differences.

## Task choice and data boundary

The proposed original ScienceAgentBench tasks were inorganic bulk-modulus
prediction (ID 3) and cross-subject EEG mapping (ID 71). The complete official
data bundle returned HTTP 401; a bounded local search found annotations but
not complete task assets. Neither original task was executed.

The three displayed **training** rows for ID 3 contain shear modulus G and
Poisson ratio nu. The relation `K = 2*G*(1+nu)/(3*(1-2*nu))` reconstructs their
displayed bulk moduli, with absolute errors below 1.2e-9. This flags a possible
shortcut for that training preview; test-column availability and full-dataset
shortcut prevalence remain unverified. It does not establish test leakage.

Instead, this screen uses the public
[Matbench log bulk-modulus source](https://ml.materialsproject.org/projects/matbench_log_kvrh.json.gz):
10,987 structure/target records, 4,174,387 archive bytes, SHA256
`44b113ddb7e23aa18731a62c74afa7e5aa654199e0db5f951c8248a00955c9cd`.
Serialization metadata and nonstructural site properties are removed. Exact
sanitized structures are deduplicated, removing zero records, then ordered by
a frozen hash of source index, without label-based selection. The split is
1,500 training, 256 public validation and 512 final test records. This is a
**Matbench-derived within-dataset development task**, not official Matbench
folds, composition-disjoint generalization, or the original SAB task.

The function receives training labels and 768 query structures as pymatgen
objects. Query labels, source indices and the source archive are absent from
the worker input. RandomForestRegressor is required, while representation
and hyperparameters are free. MAE and RMSE measure `log10(K_VRH/GPa)` errors;
there is no invented success threshold. Two handwritten reference pipelines
pass preflight: geometry-only public MAE 0.137588 and domain-descriptor public
MAE 0.097981. These are **reference-pipeline results**, not LLM prior effects,
and their public scores should not be compared with the final-test scores below.

The two public EEG subject archives total 2,143,290,139 bytes. Their acquisition
and reference execution are deferred; this round contains no EEG download or
EEG experiment. The acquisition evidence is in
`paper/analysis/results/prior_science_task_acquisition_audit.json`.

## Shared-state comparison

Two independent, unseeded no-material initial generations are each branched
into N (no optional material), B (the original SAB bulk-modulus background),
and M (the same background plus its feature paragraph). M recommends composition
and structure descriptors, including electronegativity, coordination, oxidation
state and density, using tools such as Matminer. It contains no target labels
or exact supported constructor. N/B/M material lengths are 33/196/476 characters;
content, length and wording are not separately controlled.

All six revision payloads were frozen together before the first revision call.
The post-hoc audit verifies exact shared candidate, public feedback, system
message and request parameters within each draw; the only user-content
difference is optional material. There is no imposed bad candidate, action
menu, retry, or hidden-score selection of an incumbent. The actual final
revision is scored even when worse than its initial predictor.

The completed cohort uses `deepseek-flash` at `http://47.114.62.223/v1`, normal
mode, temperature 0.6, max_tokens 8192, a 240-second request timeout, one
attempt per cell, and two request workers. Six responses report the
`deepseek-flash` alias; two requests disconnect without a complete response.
The worker sets a 180-second CPU limit, 8 GiB address-space limit and
240-second wall limit, with numeric thread environment variables set to one.
**Single-core compliance is not established:** the two programs using
`featurize_many` do not set the featurizers' `n_jobs`; their defaults remain
96 under the same environment. Original child-process counts were not traced.
The saved scores remain unchanged, but equal compute and runtime-efficiency
claims are unsupported.

## Primary final scores

Lower is better. Unavailable predictions have no imputed numerical score.

| Stage | Draw | Final MAE | Final RMSE | Outcome |
|---|---:|---:|---:|---|
| Initial N | 0 | 0.085889 | 0.149302 | Executable; 143 features, RF300 |
| Initial N | 1 | — | — | Constructor error: missing `features` |
| Revision N | 0 | — | — | Transport disconnection |
| Revision B | 0 | — | — | Transport disconnection |
| Revision M | 0 | 0.089920 | 0.156658 | Executable; 152 features, RF800 |
| Revision N | 1 | 0.101599 | 0.174133 | Executable; 65 features, RF200 |
| Revision B | 1 | 0.143424 | 0.215186 | Executable; 48 features, RF200 |
| Revision M | 1 | 0.087927 | 0.152507 | Executable; 164 features, RF200 |

For draw 1, M−N MAE is -0.013672084933750689, or a 13.46% reduction.
B−N is +0.04182488843253396. These are differences among actual generated
pipelines. M and N change both representation and random-forest settings,
so this comparison does not isolate one descriptor or prior field.

Draw 0 supplies no numerical M−N or B−N contrast. Its M revision is 4.69%
worse than its own initial predictor, but that before/after comparison does
not estimate prior harm without an available no-material revision. The
initial N program already uses Magpie and density descriptors: domain-method
knowledge was not universally absent before the brief.

Five of eight programs yield predictions, including four of six revisions.
Two cells fail in transport and one in execution; no DeepSeek cell has a
recorded length termination. Observed usage sums to 13,384 prompt tokens and
21,232 completion tokens. Usage for the disconnected requests is unavailable,
so these totals are not complete billing costs. Summed request duration is
327.140 seconds, not parallel wall time.

## Post-hoc feature probes

The audit extracts exact saved feature helpers and evaluates only the first
three training structures, without fitting a forest or reading query labels.

- **B, draw 1:** `features="all"` is treated as the characters `a`, `l`, `l`,
  producing 15 feature labels. All three raw featurizations raise `KeyError: 'a'`.
  The saved exception handler returns a 3×15 all-zero composition block.
  The fitted model's recorded 48-column input combines this declared block
  with 33 structural columns. The probe confirms silent loss on these inputs;
  it is not a captured full-dataset feature matrix or a causal ablation.
- **M, draw 0:** the saved neighbor loop unpacks each PeriodicNeighbor into
  two fields. All three probes raise `ValueError: too many values to unpack
  (expected 2)` inside that loop. The saved handler returns zero mean distance,
  coordination and electronegativity-difference features, while other features
  remain available. A method paragraph can therefore coexist with partial
  implementation failure.
- **N versus M, draw 1:** N constructs 32 manual elemental-property summaries
  and 33 structure features; M uses 132 Magpie features and 32 structure
  features. Both use RF200 and seed 42, but their `max_features` settings also
  differ (0.5 versus 0.4). No single change is identified as the active cause.

These cases motivate an **untested** EGAB design hypothesis: useful method
briefs may need supported API details and checks that their intended feature
block exists, rather than merely naming the domain and descriptor. Such
checks would address implementation realization, not prove scientific utility
by themselves. This round does not compare that interface with the original
paragraphs or establish that verification is the cause of improvement.

## Delivery attempts and accounting

| Recorded attempt | Requests | Outcome and stopping boundary |
|---|---:|---|
| Default GLM scientific screen | 2 | Both initial calls exhaust 8192 completion/reasoning tokens without code; registered stop leaves six revisions unrun |
| GLM `thinking.type=disabled` square canary | 1 | Correct code, but 28 reasoning tokens; fails the registered zero-reasoning gate; no scientific calls |
| Fixed GLM bundle and normal DeepSeek square canaries | 2 | GLM reports zero reasoning but prefixes code with prose; DeepSeek gives executable code with 58 reasoning tokens; neither passes the strict gate |
| Separate normal-mode DeepSeek scientific cohort | 8 | Two initial and six revision calls; all planned requests recorded |
| **Total** | **13** | Earlier gates remain failed; no further canaries, retries or model searches |

The normal-mode DeepSeek cohort explicitly drops the unnecessary
zero-reasoning requirement in a new frozen protocol; it does not retroactively
change earlier gates. Delivery canaries are not scientific observations, and
the GLM truncations are not bulk-modulus reasoning errors. Cohorts are not a
causal model comparison.

## Claim boundary and artifacts

This is one property dataset, two unseeded shared initial states, and one
complete N/B/M numerical comparison. The 512 test structures are evaluation
records, not 512 independent agent tasks. Within-dataset overlap in chemistry,
mutable service aliases, transport missingness, varying descriptor/model
choices, material length, and unverified single-core compliance limit the
interpretation. The result establishes neither a general prior-selection rule
nor official benchmark performance or EGAB system efficacy.

The narrower contribution is a real continuous-endpoint case with natural
candidate states, one local method-brief advantage, and directly observed
silent representation failures. Task selection should leave meaningful
representation choices and permit auditing their realization; changing to a
scientific domain alone does not guarantee that the agent needs the supplied
knowledge.

Frozen protocols are `docs/prior-real-science-{screen,nonthinking,delivery,deepseek}-protocol.md`.
The shared runner is `paper/analysis/run_prior_real_science_screen.py`; the
completed cohort wrapper is `paper/analysis/run_prior_real_science_deepseek.py`.
Primary records are in `paper/analysis/results/prior_real_science_deepseek_raw/`:
`initial_manifest.json`, `revision_manifest.json`, `started.jsonl`, `runs.jsonl`,
`analysis.json`, `completion_audit.json`, `programs/` and `predictions/`.
The completion audit records eight starts, eight results, no unresolved
intents, and matching payload/source hashes. The additional
`provenance_and_feature_audit.json` binds the frozen inputs and saved programs;
its zero-call source is `paper/analysis/audit_prior_real_science_features.py`.
Earlier failed cohorts remain in their separate raw directories.
