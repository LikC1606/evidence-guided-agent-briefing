# Real scientific task development screen

2026-10-06, v0.1. Freeze before any model calls. This is a new development
cohort, not an extension or rescore of earlier frozen experiments.

## Task selection and source

The two initial candidates were ScienceAgentBench instances 3 and 71. The
official complete bundle returned HTTP 401. A bounded local asset search
located only the annotation snapshot, not the required datasets. Instance 3's
preview also includes shear modulus and Poisson ratio; applying
K = 2 G (1 + nu) / (3 (1 - 2 nu)) reconstructs its three displayed bulk moduli
within 1.2e-9. This is a potential scientific-feature shortcut, not a measured
full-dataset contamination rate. Neither original SAB task is called runnable.

Use public Matbench `matbench_log_kvrh` instead, fetched from
https://ml.materialsproject.org/projects/matbench_log_kvrh.json.gz.
Archive SHA-256: 44b113ddb7e23aa18731a62c74afa7e5aa654199e0db5f951c8248a00955c9cd.
It contains 10,987 structures and log10 bulk-modulus targets. The source is
Matbench, not the gated SAB data; the prediction and split below are a
Matbench-derived CPU development task, not an official five-fold score.
EEG remains a separately recorded acquisition candidate; no replacement EEG
data or synthetic EEG is silently introduced.

## Complete task and data boundary

Predict log10(K_VRH), with K_VRH in GPa, from crystal structures. The learned
regressor is RandomForestRegressor; structure/composition representations and
hyperparameters are unrestricted within the CPU budget. This retains the SAB
candidate's model family while changing its data, target units and split.
Any finite conforming prediction is scored by MAE and RMSE; no arbitrary binary
success threshold or particular feature list is imposed.

Remove nonstructural site properties and serialization metadata from inputs.
Deduplicate byte-identical sanitized structures, retaining their first source
row without examining labels. Rank the remaining source indices by a fixed
SHA-256 seed, take 1,500 training, 256 public-validation, and 512 final-test
rows, and leave all other rows unused. Report duplicate counts. This is a
within-dataset split, not composition-disjoint or external generalization.

All arms receive identical schema, train labels, input objects, libraries,
resource bounds and permitted outputs. The model writes
fit_predict(train_structures, train_y, query_structures), taking pymatgen
Structure objects and returning predictions for all queries. Runtime receives
no validation/test labels, source IDs or complete source archive. Evaluator
labels remain host-side. This is credential-free subprocess isolation for
nonadversarial generated code, not an adversarial security guarantee.

Two handwritten legal pipelines establish task executability: a geometric
representation and a composition-descriptor-plus-density representation.
Evaluate them on public validation only before model calls. Do not require
the domain representation to win as an eligibility condition. The experiment
does not use their code or predictions as model input.

## Material and fixed schedule

Generate two initial N candidates independently with no added material. Score
only public validation and provide the same candidate and public feedback to
all three revision branches within each draw:

- N: no optional material.
- B: the bulk-modulus background paragraph from SAB instance 3.
- M: the same background plus that instance's original feature paragraph,
  recommending composition/structure descriptors and giving examples.

Use the original annotation text, not advice rewritten after inspecting agent
outputs. This is a content-addition comparison; B/M lengths are not matched.
The material contains no current target predictions, exact code, hidden
constants, or final-test information. Supplying library/descriptor examples
does not guarantee useful features or implementation.

Maximum 8 planned calls: 2 initial plus 2 draws x 3 revisions. Initial payloads
are frozen before calls; all six revision payloads are frozen together after
public feedback is computed, before any revision call. Randomize branch order
with a fixed seed. If neither initial response delivers an executable legal
predictor, stop at the two-call delivery screen and record the unrun branches.
Do not infer a knowledge effect from this stop. Otherwise run every branch,
including branches from a missing initial candidate.

GLM-Flash, http://47.114.62.223/v1, temperature 0.6, max_tokens 8192,
240-second request timeout, one attempt, at most two concurrent calls.
No content retry, automatic output-budget expansion, model switching, or
unlogged diagnostic API calls. Strict bare-code or one complete code fence;
length termination is unavailable output even if a partial fragment parses.
Execution: one CPU thread, 180 CPU seconds, 8 GiB address space, 240 seconds
wall time per program. Training and featurization count toward this bound.

## Outcomes and stop rule

Freeze every delivered final program and its predictions before opening the
final-test metrics. Score the actual revision, not an incumbent selected using
hidden results. Record prediction validity, RandomForest use, errors, runtime,
public/final MAE and RMSE, prompt/completion tokens and request time. Missing
outputs remain missing; no valid-only aggregate substitutes for delivery rates.
Report N/B/M differences per common initial draw. Separate valid-predictor
quality differences from missing-to-valid delivery differences. No significance
test, population effect, mechanism mediation or independent-task claim follows
from one property dataset and two unseeded draws.

The screen can show a numerical-quality change on a genuine prediction problem,
a redundancy result, an implementation failure, or an unusable service. It
cannot show general scientific reasoning, causal discovery, universal prior
conditions, a reliable selector, or deployed EGAB gains. Finish the fixed
screen and record all outcomes; do not select new tasks based on M beating N.

Artifacts: paper/analysis/results/prior_real_science_screen_raw/.
Runner: paper/analysis/run_prior_real_science_screen.py.
