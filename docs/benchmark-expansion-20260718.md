# EGAB Benchmark Expansion

Date: 2026-07-18

## Goal

Find standard tasks on which a source-grounded task-start prior can improve a fixed research agent under a small multi-round budget. The task must not be selected using treatment outcomes.

## Canary Update

The leakage-isolated `newtonbench-fourier-hard-v0` native canary is complete.
Local DeepScientist with local Codex (`gpt-5.4`, medium) recovered the exact law
in two turns from one batch of 20 owner measurements: RMSLE `0.0`, functional
exact accuracy `1.0`, and 5,000 valid hidden evaluation points. The clean run
took `272.045 s` and used no prior. This task is rejected before treatment due
to native ceiling performance. The owner isolation and multi-turn adapter are
validated, but this result is not EGAB efficacy evidence.

Durable decision: `D:\My work\egab_runs\newtonbench_native_headroom_v1_20260718\HEADROOM_DECISION.md`.

The first AlgoTune runtime gate also passed at source commit
`dff9914c10800c7a031c9e8c3d4d1c8cd1b38906`. On the local Windows CPU, the
official Robertson Radau baseline took about `23.68-70.00 ms` per instance over
`n=64..65536`; the independent BDF reference took `18.68-57.94 ms`, and all
reference pairs agreed. The remote owner host already provides Python 3.11.11,
NumPy 1.26.4, SciPy 1.16.3, network namespaces, and private mount namespaces.
Proceed to a leakage-isolated two-round native adapter before any treatment.

That native adapter is now complete. Round 1 reached 100% public correctness
and `1.080x` mean speedup; round 2 reached 100% hidden correctness and `1.632x`
mean speedup. The initial raw hidden candidate-time CV was `9.39%`; a
pre-treatment timing calibration then pinned both workers to one CPU and used
five paired baseline/candidate ratios. The fixed final code retained 100%
hidden correctness, `1.644x` mean speedup, and `3.08%` paired speedup CV.
Robertson therefore passes the native headroom and timing gates and may proceed
to prior feasibility.

## Hard Gates

1. The editable hypothesis or program space is open, even if evaluation uses a fixed dataset.
2. The task has an objective owner-side metric and a clean public/hidden split.
3. A normal round should finish in at most 3 minutes; up to 8 minutes is acceptable for one high-value supporting task.
4. A native one-round pilot must improve over the starter while leaving meaningful headroom. Numerical-precision or near-SOTA native solutions are rejected.
5. The literature can support two or more composable factors without exposing the target implementation or hidden labels.
6. DeepScientist and AutoResearch can operate on the same files, budget, public feedback, and evaluator.
7. Task selection may use runtime, baseline stability, and `NATIVE` headroom only. It may not use any EGAB arm outcome.

## Recognition Gate

Recognition is supporting evidence, not a substitute for treatment-blind task screening. Repository counts below were checked on 2026-07-18; citation counts are approximate and date-sensitive.

A benchmark passes this gate if it has either a peer-reviewed top-tier or field-standard publication, or a mature community implementation with substantial independent use. The benchmark must still pass the runtime, headroom, leakage, and prior-feasibility gates above.

Recognition sources: [NewtonBench paper](https://arxiv.org/abs/2510.07172), [AlgoTune paper](https://arxiv.org/abs/2507.15887), [ADBench paper](https://proceedings.neurips.cc/paper_files/paper/2022/hash/cf93972b116ca5268827d575f2cc226b-Abstract-Datasets_and_Benchmarks.html), [MLGym paper](https://arxiv.org/abs/2502.14499), [Matbench paper](https://doi.org/10.1038/s41524-020-00406-3), [KernelBench paper](https://arxiv.org/abs/2502.10517), [LLM-SRBench paper](https://arxiv.org/abs/2504.10415), [MoleculeNet paper](https://doi.org/10.1039/C7SC02664A), [TDC paper](https://openreview.net/forum?id=8nvgnORnoWr), and [sbibm paper](https://proceedings.mlr.press/v130/lueckmann21a.html).

## Revised Priority Tasks

| Priority | Concrete task family | Recognition and verified evaluator evidence | Why it fits EGAB and DeepScientist | Main risk |
|---|---|---|---|---|
| 1 | [NewtonBench](https://github.com/HKUST-KnowComp/NewtonBench) medium/hard shifted laws | ICLR 2026; 152 stars; 324 tasks across 12 physics domains; native 10-turn interactive experimentation; up to 20 measurements per experiment; owner metrics include RMSLE and exact law recovery | The agent chooses experiments and writes an unrestricted law rather than selecting from a menu. A source-grounded prior can affect factor beliefs, experimental design, transforms, and stopping while the altered-universe construction leaves genuine uncertainty | The public repository contains exact laws in `modules/*/laws.py`. The agent must receive only a remote experiment API; canonical physics sources may otherwise cause harmful anchoring |
| 2 | [AlgoTune](https://github.com/oripress/AlgoTune) `ode_stiff_robertson`, `pde_burgers1d`, and `kalman_filter` | NeurIPS 2025; 109 stars; 154 math/physics/CS optimization tasks; datasets can target 100-250 ms reference runtime; scoring requires correct output and measures speedup | Open program synthesis with deterministic owner evaluation. Literature can support solver family, stiffness, sparsity, algebraic reformulation, vectorization, and tolerance factors; several factors can be composed in one implementation | The repository contains model solutions under `results/`; remove those and owner evaluator internals while retaining the public task and starter code needed by the agent |
| 3 | [ADBench](https://github.com/Minqi824/ADBench) `speech`, `satimage-2`, and `cardio` | NeurIPS 2022; 1,019 stars; 30 methods on 57 datasets; official metrics are ROC-AUC and PR-AUC; selected classical datasets are small enough for CPU pilots | The best anomaly detector depends on dimensionality, rarity, local/global structure, scaling, irrelevant features, and ensembling. The agent can write any scoring pipeline, so the hypothesis space remains open | The public package includes all labels and benchmark results. Use an owner-held split, rename packaged task files, block network access, and expose only validation feedback |
| 4 | [MLGym 3SATTime](https://github.com/facebookresearch/MLGym/blob/main/configs/tasks/3SATTime.yaml) | MLGym has 612 stars; the official starter takes `16.158s`, solves 24,000 instances, and exposes only `heuristic.py` | Rich prior over Jeroslow-Wang, MOM/DLIS, activity, polarity, clause weighting, and conflict signals; combinations matter; evaluation is fast | Official evaluator data must be divided into public development and owner-only test instances |
| 5 | [Matbench](https://github.com/materialsproject/matbench) `steels`, `expt_gap`, and `glass` | npj Computational Materials 2020; about 296 OpenAlex citations; 212 stars; official five-fold tasks use MAE for regression and ROC-AUC for classification. Sizes are 312, 4,604, and 5,680 | Composition descriptors, physically motivated transforms, small-data regularization, tree/linear model choice, and ensembling yield a concrete scientific prior. Classical CPU pipelines should iterate quickly | The complete labeled folds are public. The owner process must hold out labels and prevent package/network recovery of the original dataset |
| 6 | [KernelBench](https://github.com/ScalingIntelligence/KernelBench) Level 2 fusion tasks | ICML 2025; 1,140 stars; 100 Level 2 problems; randomized correctness checks plus measured speedup and `fast_p`; official multi-turn tooling exists | A hard objective endpoint with open CUDA/Triton code. Priors over fusion, memory traffic, launch overhead, tiling, coalescing, occupancy, and numerical tolerance are source-grounded and compositional | Requires fixed H100 hardware/software and warmup protocol; compilation failures and timing noise must be logged; public runs and timing results must not enter the agent context |
| 7 | [LLM-SRBench](https://github.com/deep-symbolic-mathematics/llm-srbench) LSR-Synth subset | ICML 2025 Oral; 113 stars; 239 anti-memorization problems across four scientific domains; official ID/OOD metrics include NMSE, R2, Kendall tau, and MAPE | The expression space is effectively unbounded and the benchmark was designed to resist trivial formula recall. It directly tests whether a literature prior improves scientific equation search | Native search configurations use up to 2,000 samples and 25 iterations. A subset is acceptable only if a runtime-capped protocol preserves the official hidden ID/OOD evaluation |
| 8 | [MoleculeNet](https://github.com/deepchem/moleculenet) / [TDC](https://github.com/mims-harvard/TDC) small molecular tasks | MoleculeNet, Chemical Science 2017, about 3,005 citations; TDC, NeurIPS Datasets and Benchmarks 2021, 1,263 stars. ESOL has 1,128 compounds, FreeSolv 642, Lipophilicity 4,200; DeepChem supports scaffold splits | Molecular descriptors, ECFP variants, physicochemical factors, scaffold shift, calibration, and tree/kernel models form a strong domain prior; fingerprint baselines are CPU-friendly | Use a fixed owner split and cached RDKit/DeepChem environment. Direct target-dataset papers and downloadable test labels must be excluded |
| 9 | [AIRS SolarWeekly](https://github.com/facebookresearch/airs-bench/blob/main/airsbench/tasks/rad/TimeSeriesForecastingSolarWeeklyMAE/metadata.yaml) and [Rideshare](https://github.com/facebookresearch/airs-bench/blob/main/airsbench/tasks/rad/TimeSeriesForecastingRideshareMAE/metadata.yaml) | AIRS-Bench has 104 stars and native hidden evaluators; tasks contain 137 and 2,304 series with MAE endpoints | Standard research-agent interface and clear priors over seasonality, scale normalization, robust local/global models, trend, and ensembling | Recognition is lower than the candidates above; full local runtime and native headroom remain unmeasured |
| 10 | [sbibm](https://github.com/sbi-benchmark/sbibm) lightweight tasks | AISTATS 2021; 275 Semantic Scholar citations; 10 benchmark tasks with 10 observations each, reference posteriors, and C2ST/MMD-style metrics | Open inference-program space and strong literature priors over summaries, transforms, proposals, likelihood-free families, and simulation budgets | Reference posterior samples ship with the package and must be owner-only. Because the endpoint itself is Bayesian inference, this is supporting evidence to avoid confusing EGAB's meta-level prior with the task posterior |

## Agent Fit Matrix

`High` means the benchmark can preserve an open hypothesis/program space and objective feedback with a modest adapter. Runtime labels are screening expectations unless an official measurement is stated.

| Benchmark | EGAB prior fit | DeepScientist fit | AutoResearch fit | Runtime status |
|---|---|---|---|---|
| NewtonBench | High | High | Medium: wrap the experiment API and `discovered_law.py` | No training; 10 model/tool turns |
| AlgoTune | High | High | High | 100-250 ms reference targets; full evaluator to measure |
| ADBench | High | High | High | Small CPU tasks expected fast; not yet measured locally |
| MLGym `3SATTime` | High | High | High | Official starter `16.158s` |
| Matbench composition tasks | High | High | High | CPU target below 3 minutes; not yet measured locally |
| KernelBench Level 2 | High | High | High | GPU execution is short; compile and noise overhead to measure |
| LLM-SRBench | High | High | Medium: native search loop needs a bounded wrapper | Native 25-iteration/2,000-sample settings are too slow |
| MoleculeNet/TDC small tasks | High | High | High | CPU fingerprint/tree target below 3 minutes; not yet measured |
| AIRS time series | Medium-high | High | Medium-high | Hidden evaluator available; full runtime unmeasured |
| sbibm | Medium-high | High | High | Lightweight tasks are plausible; simulator/sample budget to measure |

## Evidence Boundary

- A paper or repository used above to establish benchmark recognition is not automatically allowed as EGAB treatment evidence.
- Exclude benchmark leaderboards, benchmark result tables, target solutions, hidden labels, sibling agent trajectories, and papers that report the answer or best method on the exact target cell.
- Allow general domain and method literature that predates or is independent of the held-out target, including uncertainty or failure evidence.
- Freeze the source manifest before any treatment run. All arms share the same public task files and owner feedback; only the assigned prior artifact differs.

## Expanded Benchmark Pool

### Direct Research-Agent Benchmarks

| Benchmark | Scale or evaluator evidence | EGAB assessment | Decision |
|---|---|---|---|
| [NewtonBench](https://github.com/HKUST-KnowComp/NewtonBench) | 324 shifted-law tasks, 12 physics domains, 10 interactive turns, RMSLE and exact recovery | Best direct match to fast multi-round scientific discovery and an unrestricted hypothesis space | Highest-priority leakage-isolated pilot |
| [LLM-SRBench](https://github.com/deep-symbolic-mathematics/llm-srbench) | 239 anti-memorization equation-discovery tasks with ID/OOD evaluation | Excellent open-space scientific task and strong venue recognition | Runtime-gate a small LSR-Synth subset |
| [PDEAgentBench](https://github.com/YusanX/pde-agent-bench) | 645 cases, 11 PDE types, relative L2 error plus runtime, and multi-attempt feedback | Direct code-agent compatibility and objective scientific endpoint | Promising secondary source, but too new and each case can time out at 300 seconds |
| [HeurekaBench](https://github.com/mlbio-epfl/HeurekaBench) | ICLR 2026 real-data co-scientist benchmark; sc-HeurekaBench data are about 44 GB | Strong external scientific validity | Reject for the fast primary suite because setup and LLM judging dominate |
| [MLGym](https://github.com/facebookresearch/MLGym) | 13 open-ended AI research tasks; task-native evaluators | Best direct fit; use only lightweight algorithm/game/tabular tasks | Pilot `3SATTime` first |
| [AIRS-Bench](https://github.com/facebookresearch/airs-bench) | 20 tasks with train/test preparation, hidden evaluator, SOTA and normalized score | Strong standard endpoint and task metadata | Pilot SolarWeekly, Rideshare, SICK |
| [ScienceAgentBench](https://github.com/OSU-NLP-Group/ScienceAgentBench) | 102 tasks from 44 papers; all evaluators run in about 30 minutes on 8 threads | Excellent scientific generalization; many tasks are code/output correctness rather than iterative optimization | Use 2-3 lightweight prediction/feature tasks as secondary evidence |
| [BioML-bench](https://github.com/science-machine/biomlbench) | Polaris/Kaggle biomedical tasks with private answers and task-native grading | Very strong domain-prior story | Medium-speed supporting benchmark |
| [MLAgentBench](https://github.com/snap-stanford/MLAgentBench) | 13 end-to-end ML experimentation tasks | Native multi-round fit, but older tasks may saturate and several require Kaggle/GPU | Keep IMDB/house-price only as fallback |
| [EXP-Bench / Curie](https://github.com/Just-Curieous/Curie/tree/main/benchmark/exp_bench) | Real AI-paper experiment tasks with generated and judged evaluations | Very high conceptual fit | Setup/LLM judging too heavy for first main suite |
| [ResearchGym](https://github.com/Anikethh/ResearchGym) | Five paper-derived tasks; official runs are 12-24 hours, quick smoke is 6 minutes | Strong paper narrative, wrong runtime envelope | Follow-up only |
| [AutoLab](https://github.com/autolabhq/autolab) | 36 long-horizon tasks; objective verifier and hidden tests; 1-12 hour budgets | Strong algorithm-research surface | Only shortened adaptive-compression canary now |
| [MLE-bench](https://github.com/openai/mle-bench) | 75 Kaggle competitions with objective grading | Strong external validity | Too slow/heavy for current primary suite |
| [AIRA-dojo](https://github.com/facebookresearch/aira-dojo) | Research-agent harness with MLE-bench lite and quick-dev sets | Useful adapter and search infrastructure | Reuse harness ideas; do not make it the task source alone |
| [RE-Bench](https://github.com/METR/RE-Bench) | Long-horizon R&D tasks with protected owner scoring | Objective and credible | Too slow and hardware-sensitive |
| [PaperBench](https://github.com/openai/frontier-evals) | Paper reproduction under rubric grading | Strong high-level validation | Too expensive for iterative prior-effect estimation |
| [CORE-Bench](https://github.com/siegelz/core-bench) | Computational reproducibility benchmark | Good auditability | Environment setup dominates the treatment |
| [DiscoveryBench](https://github.com/allenai/discoverybench) | Real and synthetic data-driven hypothesis tasks with faceted evaluator | Strong domain-knowledge comparison | Better for discovery correctness than optimization trajectories |
| [BLADE](https://github.com/behavioral-data/BLADE) | 14 named datasets with expert transform/model decisions | Fast, literature-relevant statistical choices | Evaluator includes LM-dependent components and no final holdout yet |
| [DSBench](https://github.com/LiqiangJing/DSBench) | ICLR 2025 data analysis and data modeling tasks | Standard data-science endpoint | Task loop is less clearly multi-round |
| [InfiAgent-DABench](https://github.com/InfiAgent/InfiAgent) | ICML 2024 data-analysis agent benchmark | Fast and objective for analysis outputs | Prior may improve reasoning but not research optimization |
| [SocSci-Repro-Bench](https://github.com/malizad/SocSci-Repro-Bench) | 221 tasks from 54 papers with gold answers | Strong source/reproduction generalization | Mostly execution/recovery, not open optimization |
| [DiscoveryWorld](https://github.com/allenai/discoveryworld) | Interactive virtual scientific-discovery environment | Genuine sequential discovery | Different embodied action interface; adapter cost is high |
| [SciCode](https://github.com/scicode-bench/SciCode) | Scientific coding problems with tests | Fast and objective | Tests scientific coding knowledge more than experimental search |
| [LAB-Bench](https://github.com/Future-House/LAB-Bench) | Biology research capability questions | Strong knowledge benchmark | QA rather than autonomous experimentation |

### Fast Standard Evaluation Environments

| Environment | What it offers | EGAB use | Limitation |
|---|---|---|---|
| [AlgoTune](https://github.com/oripress/AlgoTune) | 154 numerical programs with correctness and speedup evaluation; configurable 100-250 ms reference datasets | Fast open code optimization with source-grounded numerical priors | Remove `results/` and owner evaluator internals from the agent-visible tree; retain the public starter interface |
| [ADBench](https://github.com/Minqi824/ADBench) | 57 anomaly datasets, 30 methods, ROC-AUC and PR-AUC | Fast data-dependent method/representation priors; use small classical datasets | Full public labels and historical results require owner-only repackaging |
| [Matbench](https://github.com/materialsproject/matbench) | 13 fixed materials tasks and folds; small composition tasks range from 312 to 5,680 samples | Strong domain prior and recognized scientific endpoint | Public labels require an owner-held evaluation fold |
| [KernelBench](https://github.com/ScalingIntelligence/KernelBench) | 250 Level 1-3 GPU programs; correctness and hardware speedup | Strong objective code-search endpoint with rapid H100 trials | Hardware variance and compilation make it a supporting, not first, pilot |
| [TFB](https://github.com/decisionintelligence/TFB) | PVLDB 2024 best-paper nominee; 1,722 stars; 27 multivariate datasets and standardized forecasting metrics | Stronger-recognition replacement or companion for AIRS time series | Freeze a small dataset and classical/lightweight model budget; the full suite is too expensive |
| [TimeEval](https://github.com/TimeEval/TimeEval) | PVLDB 2022 time-series anomaly toolkit with more than 700 datasets | Many objective anomaly tasks and diverse prior factors | Docker/setup overhead and broad suite size; ADBench is the simpler first anomaly pilot |
| [sbibm](https://github.com/sbi-benchmark/sbibm) | 10 simulation-based inference tasks, 10 observations per task, reference posteriors and sample metrics | Fast scientific algorithm search with a mature AISTATS benchmark | Reference samples must be hidden and the Bayesian endpoint can blur the paper terminology |
| [COCO/BBOB](https://github.com/numbbo/coco) | Mature numerical black-box optimization suite with deterministic target functions | Very fast open optimizer-code diagnostic | Generic function priors are weaker and named functions can become canonical; supporting evidence only |
| [Benchopt](https://github.com/benchopt/benchopt) | Reproducible optimization-solver benchmark framework | Useful for sparse regression or logistic solver code optimization | Individual benchmark recognition is lower than AlgoTune and evaluator packaging still needs work |
| [OpenML AutoML Benchmark](https://github.com/openml/automlbenchmark) | Reproducible tabular task/split/metric infrastructure | Small CPU tasks for feature/model priors | Task-specific literature priors can be weak |
| [TabArena](https://github.com/autogluon/tabarena) | Living tabular benchmark with standardized datasets | Objective hidden test and broad task sampling | Full benchmark is expensive; subset selection must be frozen |
| [OpenFE](https://github.com/IIIS-Li-Group/OpenFE) | Feature-generation benchmark and implementation | Tests whether priors improve transformation discovery | Method-specific framing may narrow the claim |
| [SRBench](https://github.com/cavalab/srbench) | 252 real and synthetic PMLB datasets, 14 SR plus 7 ML methods | Use real-world anonymous tasks to avoid canonical-equation leakage | Full methods are slow; a bounded local executor is needed |
| [HPOBench](https://github.com/automl/HPOBench) | Standard HPO objectives | Very fast startup-prior sensitivity test | Risks collapsing the paper into online Bayesian optimization |
| [YAHPO Gym](https://github.com/slds-lmu/yahpo_gym) | Surrogate HPO scenarios | Millisecond evaluation and many seeds | Finite/surrogate search is supporting evidence only |
| [LCBench](https://github.com/automl/LCBench) | Learning curves on OpenML tasks | Fast early-budget trajectory analysis | Same HPO-confound risk |
| [NAS-Bench-201](https://github.com/D-X-Y/NAS-Bench-201) | 15,625 architecture evaluations | Fast architecture-prior ablation | Finite candidate table conflicts with the open-hypothesis emphasis |
| [Design-Bench](https://github.com/brandontrabucco/design-bench) | Offline model-based design tasks | Continuous/infinite design spaces and hidden objective | Requires an agent adapter and has no natural public feedback loop |
| [BEELINE](https://github.com/Murali-group/Beeline) | GRN inference with AUPRC/AUROC/EPR and ground-truth networks | Excellent biology-prior and multi-algorithm task | Docker images and single-cell preprocessing are heavy |
| [DeepChem / MoleculeNet](https://github.com/deepchem/deepchem) and [TDC](https://github.com/mims-harvard/TDC) | Highly recognized molecular-property datasets, scaffold splits, and standard regression/classification metrics | Lightweight ESOL/FreeSolv/Lipophilicity alternatives with strong scientific priors | Need an owner split, fixed package cache, and test-label isolation |
| [PDEBench](https://github.com/pdebench/PDEBench) | Standard scientific-ML PDE datasets | Strong scientific priors and metrics | Training and data are too heavy for the primary suite |

## Screening Protocol

### Stage 1: Runtime and Evaluator Only

Prepare these tasks without any treatment arm, in order:

1. AlgoTune `ode_stiff_robertson` and `pde_burgers1d`.
2. ADBench `speech` and `satimage-2` with owner-held labels.
3. One nonseparable or noisy NewtonBench hard cell; do not reuse the saturated Fourier-law cell.
4. MLGym `3SATTime`.
5. Matbench `expt_gap` and `glass` with owner-held labels.
6. One KernelBench Level 2 fusion problem only after the H100 timing harness is fixed.

Measure setup time, one baseline evaluation, peak memory, determinism, and evaluator isolation. Prefer evaluation under 180 seconds; reject above 480 seconds.

### Stage 2: Treatment-Blind Native Headroom

Run only `NATIVE`. Use two rounds and one development seed for code/data tasks. For NewtonBench, use the native 10-turn protocol on three development trials from one owner-held law version; freeze different unseen law versions for treatment runs and discard the pilot trajectories. Keep tasks satisfying all of:

- for code/data tasks, round 1 closes between 10% and 80% of the baseline-to-reference gap and round 2 can still produce a measurable change;
- for NewtonBench, native exact recovery is neither 0/3 nor 3/3 and median RMSLE leaves measurable room;
- no development endpoint is within 1% of the task optimum/reference;
- repeated owner evaluation varies by at most 2% for deterministic tasks or 5% for stochastic tasks;
- no hidden data, target solution, or sibling result is visible.

This stage selects tasks without observing `EVIDENCE_ONLY`, `UNIFORM_PRIOR`, `LITERATURE_PRIOR`, or `PERMUTED_PRIOR`.

### Stage 3: Prior Feasibility

Before any treatment run, require:

- two to four source-grounded factors;
- at least one plausible factor conjunction;
- at least one uncertain or negative factor so the prior is not a disguised answer;
- exclusion of the benchmark's target solution, gold code, hidden labels, and direct target paper when it specifies the implementation;
- a calibrated literature prior that is not all `0.5` and does not exceed the existing calibration thresholds.

Then perform one treatment-blind route-collision audit. Compare the already
frozen robust factor implications with the frozen Native screening hypothesis,
without exposing Native artifacts to the prior compiler. Reject the task when
every robust non-neutral factor is already directly instantiated by the Native
hypothesis or explicit in the visible task contract. The audit may reject a
task, but it must not change factor text, evidence, or probabilities. Record all
rejections in the benchmark attrition table; do not silently replace them with
tasks selected from treatment outcomes.

Freeze three tasks only after these gates pass.

## Recommended Main Design

- At least two benchmarks and two tasks per benchmark for the first paper-facing run; expand to three domains after the pilot passes.
- Three seeds.
- Five frozen arms: `NATIVE`, `EVIDENCE_ONLY`, `UNIFORM_PRIOR`, `LITERATURE_PRIOR`, `PERMUTED_PRIOR`.
- Use the benchmark-native interaction budget when one exists: 10 turns for NewtonBench and four research rounds for code/data tasks. The prior is injected only at task start.
- Preserve benchmark-native primary endpoints: NewtonBench exact recovery plus RMSLE; AlgoTune correctness-conditioned speedup; ADBench ROC-AUC plus PR-AUC; Matbench MAE or ROC-AUC; KernelBench correctness plus speedup.
- Across tasks, report paired win/tie/loss and normalized endpoint deltas. Report best-so-far AUC only for tasks with genuine intermediate owner scores; do not replace NewtonBench's native endpoint with a synthetic per-turn score.
- Secondary metrics: round-1 gain where defined, rounds/time/tokens to threshold, factor-use trace, experiment efficiency, and invalid run rate.
- The same DeepScientist and AutoResearch adapters receive identical task files and public feedback.

## Current Recommendation

Start feasibility work in this order:

1. Package AlgoTune without `results/` or owner evaluator internals, retain its public starter interface, and runtime-gate `ode_stiff_robertson` first.
2. Package two ADBench classical datasets with owner-held labels and a CPU-only scorer.
3. Retain the NewtonBench adapter, but admit another cell only if a treatment-blind native screen leaves nonzero headroom; never run treatment on `newtonbench-fourier-hard-v0`.
4. Keep MLGym `3SATTime` and Matbench composition tasks as the next two recognized alternatives if native headroom is better.
5. Add one KernelBench Level 2 task as a hardware-backed supporting result after the CPU suite is stable.

The most defensible preliminary paper suite is therefore `NewtonBench + AlgoTune + ADBench/Matbench`, selected only after setup, leakage, runtime, and `NATIVE` headroom checks. AIRS and AutoLab remain fallback task sources rather than the default main experiment.

Do not run another glider-like named canonical system. Do not select the final tasks from EGAB outcomes.
