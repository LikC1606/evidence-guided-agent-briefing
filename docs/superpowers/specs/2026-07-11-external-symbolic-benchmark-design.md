# External Symbolic Benchmark And EGAB Pilot Design

Date: 2026-07-11

## 1. Purpose

Build a source-linked, fast-iterating symbolic-discovery benchmark that can test whether EGAB's verified evidence-to-policy structure improves multi-round strategy selection in both DeepScientist and AutoResearch.

The benchmark must avoid two invalid regimes:

- a ceiling regime where a generic linear strategy solves nearly everything;
- a floor regime where the frozen executor cannot represent the target equations and every arm fails.

Infrastructure smoke results remain infrastructure evidence only. Scientific runs begin only after the benchmark, executor, split, policy artifacts, and hashes pass the gates in this document.

## 2. Fixed Experimental Contract

- Design, protocol changes, run control, and interpretation use `gpt-5.6` with `xhigh` reasoning.
- DeepScientist and AutoResearch inner execution use local Codex `gpt-5.4`.
- Smoke uses low reasoning; pilot and paper runs use medium reasoning.
- Counted campaigns permit no cell-level retries, prompt repair, selective reruns, or post-outcome task changes.
- The primary scientific comparison is `VERIFIED_POLICY_BRIEF` versus evidence-matched `FREE_TEXT_BRIEF`.
- `NO_BRIEF` is a supporting total-effect control in the paper run.
- Private labels, source identities, formulas, oracle strategies, and scorer output are never mounted into an inner-agent workspace.

## 3. Source Pool

The source pool is frozen before selection.

### 3.1 PMLB

- Repository: `https://github.com/EpistasisLab/pmlb`
- Frozen commit: `7c1f4bdc00136dc2e55c87fa6b8ba6e8af6d1a68`
- License: MIT
- Candidate families: 119 AI-Feynman datasets and all 14 Strogatz state-equation datasets represented in committed PMLB metadata.
- Exact equation evidence: each selected dataset's committed `datasets/<dataset>/metadata.yaml` blob URL and file SHA-256.

### 3.2 Primary Publications

- AI Feynman: Udrescu and Tegmark, 2019, `https://arxiv.org/abs/1905.11481`.
- Strogatz source family: the exact PMLB metadata citation, the official `https://github.com/lacava/ode-strogatz` source, and La Cava et al. 2016 (`https://doi.org/10.1016/j.engappai.2016.07.004`).
- SRBench may be cited for benchmark context and independent historical difficulty, but its aggregate outcomes cannot replace equation-level provenance.

No equation is admitted solely from a search result, repository homepage, local recollection, or historical EGAB answer key.

## 4. Catalog Contract

The production catalog is a versioned JSON artifact validated by a checked-in JSON Schema. It contains exactly 42 entries and records the selection protocol and frozen source repository at the top level.

Each problem contains:

- stable `problem_id` independent of suite-local anonymous IDs;
- explicit `split`: `development` or `evaluation`;
- source family and exact PMLB dataset name;
- exact PMLB metadata blob URL, source commit, source-file SHA-256, paper URL, and official source-repository URL;
- license name, license URL, and redistribution note;
- original equation, canonical variable-renamed equation, and any semantics-preserving normalization notes;
- source variables and canonical variables;
- source domain evidence and deterministic train, validation, and hidden-domain derivation;
- train, validation, and hidden row counts, sampling seed, sampler, and noise level;
- canonical expression hash and a numerical behavior fingerprint;
- source-family, executor-family, operator, variable-count, and difficulty tags;
- predeclared oracle strategy identifier and calibration results, stored only in private audit material.

The catalog itself is never mounted for inner agents. Public manifests retain anonymous `pNNN` IDs and variable names only.

## 5. Selection Protocol

Selection is completed before any scientific arm is run.

### 5.1 Inclusion Rules

A candidate must:

1. Have an exact committed PMLB metadata file and primary publication or official source link.
2. Use at most four independent variables after removing constants that are fixed by the source equation.
3. Normalize into the frozen safe expression grammar without changing mathematical meaning on the declared domain.
4. Produce finite outputs on every generated split.
5. Have AST complexity at most 120.
6. Be solved by at least one predeclared executor family under its oracle strategy at private NMSE `<= 1e-6` and complexity `<= 120`.
7. Remain unsolved by at least one plausible wrong-family strategy, so family selection is scientifically meaningful.
8. Fit the per-problem runtime envelope.

### 5.2 Exclusion Rules

Exclude candidates with:

- missing or broad-only provenance;
- unsupported inverse trigonometric, hyperbolic, discontinuous, or complex-valued behavior after normalization;
- unavoidable singularities in the declared sampled domain;
- exact or near-duplicate behavior already selected;
- dependence on source semantics that would be lost by anonymous tabular sampling;
- oracle failure, generic-strategy ceiling behavior, or excessive runtime.

### 5.3 Balance And Split

- Select 28 Feynman equations and all 14 Strogatz state equations when they pass the frozen inclusion rules. If a Strogatz equation fails, replace it only through the predeclared ranked Feynman reserve list and record the exclusion reason.
- Freeze exactly 12 development and 30 evaluation problems.
- Stratify by source family, oracle executor family, variable count, and difficulty.
- Development and evaluation distributions must pass the same balance audit; suite assignment is deterministic from the frozen catalog seed.
- No normalized expression hash or numerical behavior near-duplicate may cross the split.
- Development results may decide whether to launch the paper campaign, but may not modify the evaluation set, executor, treatment, metric, or thresholds.

## 6. Bounded Executor Expansion

The current executor is too narrow for standard source equations. Expansion remains deterministic, non-agentic, and family-controlled.

### 6.1 Added Feature Classes

- `polynomial` and `ode_polynomial`: all monomials with total degree at most three, including mixed terms.
- `product`: bounded mixed monomials up to total degree three.
- `ratio`: bounded Laurent monomials with total absolute degree at most three, filtered for finite values.
- `rational`: numerators from bounded monomials and denominators from `1 + c*x`, `1 + c*x^2`, and their signed forms for `c` in the frozen scale grid `{0.25, 0.5, 1, 2}`.
- `trigonometric`: `sin` and `cos` applied to one variable and to pairwise sums, differences, and products.
- `separable`: bounded products and ratios of unary terms on distinct variables, with no more than three factors.
- `exp_log`: `exp`, `log`, and `sqrt` applied only to the same frozen unary/pairwise inner-expression templates.

All generated features are deduplicated, finite-value filtered, and capped by deterministic ordering. No arbitrary expression enumeration, nonlinear optimizer, or model call is introduced.

### 6.2 Runtime Bound

- The frozen generic fallback is `polynomial` with additive structure, identity transforms, fitted constants, and at most three selected terms.
- At most four variables per problem.
- At most eight selected terms in a submitted expression.
- At most 256 candidate features per problem after deterministic deduplication.
- Executor calibration over all 42 problems must complete within 30 seconds on the local control machine.
- Median executor time per problem must be at most 0.5 seconds; no problem may exceed 2 seconds.

## 7. Sampling And Hidden Evaluation

- Preserve the existing `96 train / 96 validation / 192 hidden` row contract.
- Use zero target noise in the primary experiment so strategy selection, not denoising, drives the result.
- Derive a safe full domain from committed PMLB metadata or deterministic robust bounds from the committed PMLB dataset when metadata lacks numeric ranges.
- Sample training inputs from the central 60% of the safe domain, validation from the central 80%, and hidden inputs from the full safe domain.
- Use independent deterministic seeds derived from catalog version, problem ID, split, and row role.
- Reject and resample only non-finite generated input/output rows during task construction. Counted agent jobs never resample data.
- Store domain derivation and rejection counts in private suite audit artifacts.

## 8. Duplicate And Leakage Controls

Duplicate detection uses three layers:

1. exact stable source-dataset identifiers;
2. SymPy-normalized expression hashes after canonical variable renaming;
3. numerical behavior fingerprints over a frozen probe grid, including permutation-aware comparison for equal-domain variables.

Leakage controls verify that public task roots contain none of:

- source IDs, dataset names, URLs, publications, or family labels;
- true or normalized target expressions;
- private hidden labels, oracle strategies, calibration metrics, or scorer output;
- sibling-arm artifacts or prior repetitions.

The existing access-log and frozen-hash audit remains mandatory for every counted job.

## 9. Calibration Gate

Calibration is deterministic infrastructure/benchmark validation, not an EGAB result.

The 42-problem catalog passes only if:

- every oracle strategy solves its assigned problem;
- a fixed three-term low-order polynomial fallback solves between 10% and 30% of the complete catalog;
- no one fixed non-oracle family solves more than 70% of the catalog;
- at least four executor families each own at least five oracle assignments;
- at least 60% of problems are family-discriminative: the oracle family solves while a predeclared plausible wrong family does not;
- development/evaluation source-family, oracle-family, variable-count, and difficulty proportions differ by no more than 15 percentage points where sample size permits;
- all runtime, finite-value, duplicate, schema, source-link, license, and hash checks pass.

Calibration failures change the benchmark only by applying the already frozen exclusion/ranked-reserve protocol. No arm outcomes are observed during this process.

## 10. EGAB Treatment Construction

The smoke package's minimal `E_SYN_1` brief is discarded for scientific runs.

The scientific evidence package is built from primary symbolic-regression and dynamical-system discovery sources. Its policy may describe diagnostic-to-family decisions, bounded search ordering, validation interpretation, failure modes, and round-to-round pivots. It must not mention selected source equations, dataset identities, private calibration outcomes, or anonymous-ID mappings.

Arm construction:

- `VERIFIED_POLICY_BRIEF`: validated `policy_ir.json` plus compiled agent brief.
- `FREE_TEXT_BRIEF`: the same accepted evidence atoms, scope guards, and claim restrictions rendered as non-policy prose. Evidence fingerprint must match the verified arm and token count must be within 5%.
- `NO_BRIEF`: no evidence artifact; used only as a supporting paper control.

The policy compiler, evidence registry, reviewed memo, and arm artifacts are frozen and hashed before the pilot.

## 11. Experimental Flow

### 11.1 Development Pilot

- Problems: 12 frozen development problems.
- Matrix: 2 frameworks x 2 arms x 1 repetition x 2 rounds = 8 jobs.
- Arms: `FREE_TEXT_BRIEF` and `VERIFIED_POLICY_BRIEF`.
- Inner execution: local Codex `gpt-5.4`, medium reasoning.
- No retries or repairs.

Pilot launch gate for the paper campaign remains:

- all 8 jobs complete;
- verified policy adds at least two solved problems by round 2 in the primary paired aggregation;
- solved-count AUC relative improvement is at least 25%;
- the second framework effect is nonnegative;
- invalid submissions do not increase;
- median round wall time is at most 120 seconds;
- hidden-access and model-contract violations remain zero.

### 11.2 Evaluation Campaign

- Problems: 30 untouched evaluation problems.
- Matrix: 2 frameworks x 3 arms x 3 repetitions x 4 rounds = 72 jobs.
- Arms: `NO_BRIEF`, `FREE_TEXT_BRIEF`, `VERIFIED_POLICY_BRIEF`.
- Primary metric: paired best-so-far solved-count AUC over four rounds.
- Secondary metrics: final solved-rate gain, invalid count, completion rate, wall time, and token cost.
- Analysis: hierarchical paired bootstrap with 10,000 replicates and paired sign-flip randomization test.

All paper thresholds remain those already frozen in `configs/external_symbolic_policy_experiment.json`.

## 12. Components And Data Flow

1. A source-audit tool reads the frozen PMLB checkout and emits candidate provenance plus exclusion reasons.
2. A catalog selector applies grammar, domain, duplicate, oracle, difficulty, runtime, and balance gates, then emits the 42-entry production catalog and private selection report.
3. The suite builder reads explicit catalog splits and deterministically emits public samples, private labels/metadata, manifests, and suite audits.
4. The task preparer freezes executor/scorer/schema code, source-safe task instructions, arm artifacts, and complete SHA-256 manifests.
5. The matrix runner executes isolated jobs with no automatic retry.
6. The auditor validates model/session evidence, mounted paths, accesses, hashes, strategy validity, and metrics.
7. The analyzer computes only predeclared pilot or paper statistics.

Each component has a single durable JSON or CSV boundary so source research, benchmark generation, arm generation, execution, and interpretation remain independently auditable.

## 13. Error Handling

- Missing source file, mismatched source hash, unavailable exact URL, absent license note, unsupported syntax, non-finite data, duplicate behavior, oracle failure, or runtime breach rejects the candidate with a machine-readable reason.
- An insufficient candidate pool blocks catalog freezing; it does not relax gates silently.
- Task generation writes into a new directory and fails if the target exists.
- Any hash, leakage, model-contract, or access violation invalidates the campaign according to the existing whole-campaign rules.
- Counted malformed strategies retain fallback scoring and remain counted.

## 14. Test And Verification Plan

Implementation follows test-first development.

- Schema tests reject missing exact URLs, commits, licenses, split roles, domains, difficulty tags, and oracle-family metadata.
- Source-audit tests verify real local PMLB metadata hashes and exact blob URL construction.
- Parser tests cover allowed normalizations and reject unsupported/non-equivalent transforms.
- Feature-library tests prove each added bounded class and its feature cap.
- Oracle tests demonstrate representability and wrong-family discrimination on small fixtures.
- Selection tests prove exact 12/30 counts, deterministic assignment, family/difficulty balance, and reserve handling.
- Duplicate tests cover symbolic equality, algebraic variants, and numerical near-duplicates.
- Sampling tests prove deterministic nested domains, finite outputs, row counts, and no public source leakage.
- Calibration tests prove all predeclared gates and runtime reporting.
- Existing executor, scorer, task-package, matrix, audit, and analysis suites remain green except documented pre-existing Windows/POSIX assumptions.

Before a pilot launch decision, regenerate the task package from a clean committed tree, verify every frozen hash, run the focused external-symbolic suite, run the full repository suite, and publish a durable catalog/calibration audit.

## 15. Non-Claims

- Development-pilot success is not paper evidence.
- A positive result applies to the frozen symbolic task, executor, framework versions, models, and policy evidence package; it does not establish universal agent improvement.
- Source equations are public, but anonymous sampled inputs prevent direct dataset-name prompting. This does not prove absence of model memorization.
- Zero-noise results do not establish robustness to observational noise.
