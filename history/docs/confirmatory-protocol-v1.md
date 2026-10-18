# Evidence-Guided Experiment Planning: Confirmatory Protocol v1

This protocol is the frozen analysis boundary for the simplified
Evidence-Guided Experiment Planning paper. It is separate from the legacy
EGAB evidence-to-policy pipeline.

## Research Question

Under a fixed task contract, downstream agent, model/backend, tool interface,
and measurement budget, does a compact source-grounded prior improve the
agent's decision-relevant information yield beyond an evidence-equivalent
prose brief, without restricting the legal hypothesis or action space?

## Formal Contract

For each task, define `C = (H, O, B, Y, F)`:

- `H`: legal hypothesis and action space;
- `O`: task-visible observations and feedback interface;
- `B`: measurement, round, time, token, and retry budget;
- `Y`: benchmark-native endpoint and direction;
- `F`: forbidden files, hidden labels, evaluator details, and edits.

The treatment artifact is a frozen document `G` made of prior cards. The
primary intervention requires `A_G(s) = A_NATIVE(s)`: the prior may affect
attention and ordering, but it may not filter legal actions, expose an answer
class, prescribe an equation, or mount a controller.

## Arms

| Arm | Agent-visible addition | Comparison role |
|---|---|---|
| `NATIVE` | No prior document | Cold-start baseline |
| `FREE_TEXT` | Evidence-equivalent prose brief | Controls for extra content and source knowledge |
| `STRUCTURED_PRIOR` | Evidence-equivalent falsifiable cards rendered as `AGENTS.md` | Tests the structured soft-prior interface |

`prior_cards.json`, source snapshots, `prior_manifest.json`, card-indexed belief
ledgers, `policy_ir.json`, and mount manifests are verifier-only in
the primary document-only experiment. They must not be readable by the
downstream agent. `IRRELEVANT_PRIOR` and deliberately wrong priors are
diagnostic stress tests, not primary arms.

Compute DRIY from raw action/feedback traces using one pre-registered mapping
for all arms. Prefer deterministic harness annotation. If judgment is required,
blind model or human annotators to arm, independently re-annotate a pre-declared
sample, report agreement, and retain the source trace reference for every ledger
event. Human annotation is optional. Agent self-report cannot be the sole
annotation source for the primary process metric.

Generate the prose control with `egab prior-free-text` from the same frozen
bundle used by `egab prior-render`. Freeze `free_text_manifest.json`, including
the task, source, bundle, rendered-text hashes and visible-word balance. The
prose renderer must not expose card JSON, manifests, snapshot paths, or card
IDs as a runtime structure.
`egab prior-render` also freezes `native_manifest.json`; its visible-artifact
list must be empty and both treatment documents must be explicitly forbidden.

## Frozen Factors

Within every task/seed block, hold constant:

- task instance, split, public artifact visibility, and evaluator;
- downstream agent prompt, model, backend, reasoning settings, and tools;
- launcher, environment, seed derivation, retry policy, and allowed edits;
- round/measurement, wall-clock, token, GPU, and API budgets;
- evidence fingerprint and approximate visible token count for `FREE_TEXT` and
  `STRUCTURED_PRIOR`;
- inclusion, exclusion, and contamination rules.

Randomize arm execution order within each block. Create a clean workspace for
every arm/seed. Run `egab prior-workspace-audit` after staging and before the
first action; retain the verifier-side report and artifact hashes. The report
must not be stored inside the agent-visible workspace.

## Prior Construction Freeze

Construct all treatment artifacts before any current-ablation run completes.
Record:

- task-contract hash;
- source IDs, exact source spans, retrieval date, and source hashes;
- card JSON hash and rendered `AGENTS.md` hash;
- card-construction prompt/version and reviewer type;
- review actions and abstention state;
- generation and review cost.

Human review is not a launch requirement. An outcome-independent automated or
model-assisted gate is allowed when its rubric and inputs are frozen and its
status is recorded as `automated_preflight` or `proxy_reviewed`. It must not be
described as independent human or domain-expert validation.

Current treatment/control endpoint results, debug traces, and exclusion
decisions from the same ablation must not alter the frozen cards.

## Primary Estimand

Define a task-specific decision unit as a pre-registered claim/rival contrast.
Let `R_h` be the weighted number of decision units resolved by horizon `h` and
`K_h` the measured cost through that horizon. The primary process metric is:

`DRIY@h = R_h / K_h`

where resolution requires a valid observation from a `matched_contrast` or
pre-registered `equivalent_discriminating_test`, an evidence reference, and a
state-changing card update that supports the claim, supports the rival, or
retires the card with an override reason. The denominator includes every
measurement cost through the horizon, including invalid or ambiguous attempts.
If a task cannot define reliable decision units, report matched-contrast yield
and factor coverage separately and mark DRIY unavailable.

The primary comparison is `STRUCTURED_PRIOR - FREE_TEXT` at the first half of
the declared budget. `STRUCTURED_PRIOR - NATIVE` is a secondary total-effect
comparison.

The reference implementation computes the first-half metric with
`egab prior-metrics` from a frozen JSON/JSONL run index. It fails closed when a
bundle, snapshot, manifest, or ledger cannot be validated; it does not silently
drop malformed rows. Use `--require-matched --require-frozen-artifacts` for
every confirmatory aggregate.
Supplying `task_contract` and `visible_prior` in each run-index row enables the
full rendered-artifact hash check in addition to bundle/manifest binding.
Every confirmatory row must also supply `workspace` and `workspace_audit`.
The same flag replays the recursive workspace visibility scan, requires valid
ledger annotation provenance, and rejects agent-self-reported card labels as
the sole primary DRIY annotation. Its summary is the executable contract report
consumed by the confirmatory gate.

## Secondary Metrics

Process metrics:

- factor/role coverage by horizon;
- matched-contrast rate;
- redundant or non-discriminating measurement rate;
- card-triggered rival-interaction coverage;
- measurements spent after a valid contradiction;
- contradiction-to-pivot latency;
- challenge/holdout coverage;
- finalization and uncertainty-ledger compliance;
- brief load/read/use rate.

Endpoint metrics:

- benchmark-native score and direction;
- exact recovery or pass rate when available;
- best-at-budget and AUC-over-rounds;
- time/cost-to-best.

Audit metrics:

- artifact and source hash match;
- forbidden-file exposure (must be zero);
- contract and verifier pass rate;
- complete/matched run status;
- explicit exclusion reason for every omitted run.

## Sample Size and Power

Freeze the confirmatory candidate universe before screening with `egab
prior-cohort init`. The catalog may expose task mechanics needed for selection,
including task identity, family, execution profile, endpoint name/direction,
resource budget, and executability. It must not contain baseline values,
treatment values, arm outcomes, deltas, effect sizes, p-values, or win rates.

Screen every mechanically eligible task against the fixed criteria: sequential
decisions, a bounded budget, observable feedback, identical legal action space
across arms, a task-native endpoint with freezable evaluator/parser, feasible
public prior sources, and no dependence on hidden answers. The screen may be an
independent human/domain review or a frozen `automated_preflight`; disclose the
latter as an automated proxy, not human validation. Run `egab prior-cohort
evaluate` only after every row and the outcome-use attestation are complete. The
command collapses copied roots to one task identity and uses a seeded
family-round-robin rule; it does not rank tasks by expected or observed
treatment gain. Require at least six selected tasks, three task families, two
execution modes, and two domain packs unless a stricter registration is frozen.

The candidate catalog, cohort specification, and ready cohort report are all
confirmatory inputs. Keep excluded candidates and reasons in the report. Do
not repair a coverage failure after looking at pilot effects; expand the
outcome-free candidate universe and restart cohort review instead.

For the bundled MLAgentBench-derived vectorization candidate, run `egab
prior-task-vectorization` before catalog construction. The materialization
contract hashes separate `agent_workspace` and `verifier_bundle` surfaces.
Expose only the former during the action budget. The verifier ignores
`submission.csv`, rejects non-NumPy imports and invalid outputs, uses distinct
deterministic cases, pins numerical-library threads and CPU affinity when
supported, and reports the geometric mean of per-case median runtimes only
after every correctness check passes. Freeze the exact environment lock,
evaluator, config, and hardware in the confirmatory specification. This is a
derived hardened task, not an official MLAgentBench leaderboard score. Its
materializer status is mechanical evidence only and cannot by itself satisfy
the separate frozen cohort-screening requirement.

For the A2P Who&When-derived attribution candidate, run `egab
prior-task-whoandwhen` on the frozen Algorithm-Generated source checkout. Audit
all source cases before selection, mechanically exclude only malformed cases or
agent/step label-history conflicts, and rank eligible identities using the
registered seed plus relative source path only. Freeze the 12-case public
calibration, 24-case verifier-only evaluation, and remaining replication-reserve
partition. Expose whitelisted question, answer, and trajectory fields but not
raw source identity or attribution labels. The endpoint is strict joint exact
agent-and-zero-based-step accuracy; substring matches are invalid and every
missing, duplicate, malformed, or empty prediction remains in the denominator.
This is a hardened derivative rather than an official A2P score, and its final
labels and source audit must remain outside all agent mounts.

For the MLAgentBench-derived CIFAR-10 candidate, require a pre-existing official
dataset and run `egab prior-task-cifar10`; no confirmatory preparation step may
download it. Verify the audited task-source SHA-256 values and standard dataset
MD5 values before unpickling. Partition the source train split into labeled
training/public calibration sets and the source test split into unlabeled final
evaluation/hidden replication reserve sets using only the registered seed,
split name, and source index. Final submissions contain anonymous IDs and ten
probabilities in a size- and header-bounded no-pickle NPZ contract. Invalid,
duplicate, and missing rows remain in the denominator. Freeze the 10-epoch
ceiling, wall-clock, accelerator, PyTorch stack, seed policy, data hashes, and
verifier. A static `--check-only` pass without materialized data is not a cohort
candidate.

For the CPU text-classification candidate, require the pinned Hugging Face Yelp
Review Full snapshot and run `egab prior-task-yelp`; no preparation step may
download data. Verify the snapshot commit plus README/train/test content hashes
before Parquet parsing. Select the 15,000 training, 2,500 public-feedback
calibration, 5,000 final evaluation, and 5,000 replication-reserve rows using
only the registered seed, split name, and source index. In v2, expose only
`case_id,text` for calibration and evaluation. Keep calibration labels and its
scorer in a harness-only `calibration_bundle`; keep final labels, source indices,
and the endpoint parser verifier-only. Freeze the strict size- and line-bounded
five-probability JSONL parser. Keep every expected case in the denominator:
duplicate or invalid rows for an expected ID make that case wrong, while
malformed and unknown rows are reported and cannot replace a missing expected
prediction. Freeze Python, NumPy, SciPy, scikit-learn, CPU allocation,
wall-clock, seed policy, and action budget across arms. The endpoint is a
hardened deterministic subset accuracy, not an official Yelp leaderboard
result. A static `--check-only` pass is not an executable task.

For the autoresearch pilot, freeze all three matched arms and rounds with
`egab prior-yelp-autoresearch --freeze-only`, then run with `--resume`. The
search runner must have no verifier argument, and candidate processes must not
see the harness labels, host workspace, network interfaces, sibling runs, or
hidden endpoint. Open the endpoint only with
`egab prior-yelp-autoresearch-score` after `search_complete.json` records every
arm. Recompute artifact integrity with the scorer's `--verify-existing` mode.
The outcome-blind feasibility decisions and rejected local alternatives are
recorded in the [candidate audit](confirmatory-task-candidate-audit-20260809.md).

Use a pilot only to estimate paired variance, task heterogeneity, and
within-task seed correlation. Do not use pilot endpoint results to select
confirmatory tasks or rewrite cards.

For a continuous primary metric, the rough paired sample-size guide for 80%
power at two-sided alpha `0.05` is:

`n_pairs ~= 7.84 / d^2`

This gives about 32 pairs for `d=0.5`, 49 for `d=0.4`, and 88 for `d=0.3`.
The target is 48-64 matched pairs across at least six independent tasks. If
resources permit, repeat a held-out subset with a second downstream model.
Binary exact-recovery endpoints require substantially more pairs and are not
the sole primary endpoint in this protocol.

Before launching the confirmatory batch, require a pre-registered practical
effect threshold `delta_practical` and predictive probability of at least `0.8`
that the primary process effect exceeds that threshold. Otherwise extend the
development pilot or narrow the claim.

Encode this freeze with `egab prior-power`. The tool records the design effect,
rough formula, pair recommendation, practical effect, harm threshold, paired
variance, task heterogeneity, and within-task seed correlation. Its output is a
planning artifact, not permission to choose tasks from observed pilot outcomes.

After the pilot gate returns `GO`, encode the complete pre-run registration as
`egab.prior_confirmatory_spec.v1` and run `egab prior-freeze`. The command
requires the specification, complete initial task workspace trees, and every referenced arm, source, execution,
endpoint, and analysis file to be tracked by one clean Git commit. It validates
the three task profiles, binds the outcome-blind catalog/spec/report hashes,
requires exact cohort-to-study task and candidate hashes, checks the power and pilot
thresholds, verifies task and family coverage, and deterministically randomizes
arm order within each task/seed block. Only an
`egab.prior_confirmatory_freeze.v1` report with
`status=ready` and `launch_authorized=true` permits the first treatment action.
Keep the freeze report and schedule verifier-side.

## Statistical Analysis

Use task-blocked paired permutation tests as the default robust analysis, with
a hierarchical mixed-effects sensitivity analysis when the task count permits.
Report per-task/per-seed values, paired deltas, confidence intervals, and
win/tie/loss counts. Use one primary process metric; adjust secondary metrics
for multiplicity or label them descriptive. Report heterogeneity and a
prediction interval rather than only a pooled mean.

The executable analysis is `egab prior-confirmatory`. It gives every task equal
weight, flips signs at the task cluster for the two-sided randomization test,
and resamples task clusters for the confidence interval. Pair-weighted results
are sensitivity summaries only. The confirmatory gate requires this frozen
analysis through `--analysis-report`.

Analyze benchmark-native outcomes with `egab prior-endpoints`. Every
observation binds its raw result artifact, parser, evaluator, task contract,
workspace audit, execution fingerprint, and run-index identity. Freeze a
practical and harm threshold in the task's native unit. Compute direction-
normalized matched deltas within each task, average only across seeds of that
same task, and use an exact task-level sign test against the task-specific
practical thresholds. Never pool raw magnitudes across tasks whose endpoint
units or scales differ. Invalid evaluator outputs remain explicit excluded
blocks and count toward the frozen exclusion-rate gate.

Invalid proposals are process outcomes. Exclude only runs that violate the
pre-registered contamination or completeness contract, and keep every
excluded row in `excluded_runs_audit.csv`.

## Go / No-Go Gates

1. **Contract gate**: schema, hash, mount, leakage, and action-space audits
   pass for every arm.
2. **Development gate**: synthetic/replay tasks show improved decision-relevant
   yield and recover from deliberately wrong priors.
3. **Pilot gate**: structured prior improves the primary process metric over
   prose in at least two of three task families without exceeding the
   pre-declared harm threshold.
4. **Confirmatory gate**: the primary process effect is positive under the
   frozen analysis; endpoint claims are upgraded only if matched endpoint
   uncertainty supports them.
5. **Replication gate**: direction is reproduced on a held-out task family or
   second model before making cross-task/general claims.

Run the mechanics gate first with `egab prior-pilot`. Evaluate the later gates
with `egab prior-gate --stage pilot|confirmatory|replication`; the command reads
the contract/development audit and frozen paired deltas, and returns nonzero on
`NO_GO` unless invoked in report-only mode.
Pass the frozen endpoint analysis through `--endpoint-report`. A successful
process gate without `ENDPOINT_SUPPORTED` emits claim scope `process_only`;
only a supported endpoint report can upgrade it to `process_and_endpoint`.

If the prose arm matches the structured arm, claim source-context benefit only.
If process metrics improve but endpoint scores tie, claim workflow control and
information allocation, not endpoint superiority. If endpoint improves without
the predicted process change, report a task-specific endpoint result and do
not claim the proposed mechanism.

## Evidence Boundary

The v8c, v9, v10, and hardened Yelp v2 records remain development or diagnostic
evidence. Yelp v2 contains one task and three repeated searches; its mean
`STRUCTURED_PRIOR - FREE_TEXT` endpoint delta is `-0.000533` with
wins/ties/losses `1/0/2`. It does not support a structured-prior superiority
claim. These records must not be silently pooled with the confirmatory sample
or used to alter the treatment artifact. Legacy route-policy and five-arm
experiments remain separate studies.
