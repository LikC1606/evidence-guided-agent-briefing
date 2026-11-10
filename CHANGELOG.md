# Changelog

## Unreleased

- Repository synchronization (2026-11-10): link the current manuscript, system documentation and experiment index; bundle 473 frozen reports, configurations and public receipts with hashes, including the later ScienceWorld/ALFWorld negative results and the database scope-repair ledger. The ALFWorld notice-position study's 216 episodes can now be recomputed from repository files.
- ALFWorld development interface revision 6 adds bounded public evidence, command delivery checks, a bounded re-ask and a wider frozen task pool. Fix legal argument-free observation commands and the analyzer's association of a superseded request with its re-ask followup. Frozen experimental outcomes remain unchanged.

- ScienceAgentBench sealing: `EGAB_SAB_IMAGE_SUFFIX` gives a harness run its own per-task image names, and `seal_eval.py --parallel-groups N` scores N arm groups at once (each with its own suffix, `--cache_level instance` so the harness cleanup cannot force-remove another group's images, then removes its own images). Without a suffix, harness runs still take the checkout lock.
- ScienceAgentBench adapter: `llm_lock` (run-spec path) serializes model calls across parallel runners, for providers with a per-account concurrency limit. Matched runner: `proposal_retry_max_delay_seconds` turns the retry delay into exponential backoff (doubling up to the cap, reset on success). `seal_eval.py` takes several experiment directories and `--output`, rejects duplicate arm/seed/task entries, and uses a unique harness run id per sealing (the old id collided across directories, so the harness could reuse stale reports). glm-flash pilot results: `plan/sab-pilot-glm-20260929/results.md`.

- ScienceAgentBench adapter (`scripts/scienceagentbench_egab_adapter.py`): one round is one self-debug step scored by execution stage (0 no program, 1 install failed, 2 runtime error, 3 no output, 4 ran with output). Programs run in the official base image with only `benchmark/datasets` mounted; dependency images come from the official per-task Dockerfile built from an import stub and are cached by import set. Base and `Direct-Knowledge` (new arm, `use_knowledge`) follow official self-debug (revise the last program, stop on an unchanged revision); EGAB revises the incumbent with the three-event window and the task's `domain_knowledge` as a withdrawable prior (`build_prior`). New `sab` preset: Base, Direct-Knowledge, EGAB, EGAB-NoPrior. `scripts/scienceagentbench/seal_eval.py` scores submissions with the official harness afterwards (Base/Direct submit the last program, EGAB the incumbent); `scripts/scienceagentbench/run_harness.py` routes only image builds through the build proxy and serializes harness runs, because the harness names per-task images by instance id only.
- Minimal controller: `allow_repeat_actions` (one action may run every round) and `stop_at_threshold` (stop once `best_score` reaches `quality_threshold`, `stop_reason: quality_reached`); both off by default and settable from the run spec.

- AgentHPOBench adapter: opt-in evaluation cache (`eval_cache_dir` in the run spec). Scores are keyed by task, seed, canonical config, and an evaluator fingerprint (task and shared `tasks/main` sources, the runtime script, and device env such as `EGAB_AGENTHPOBENCH_CPU_ONLY`/`CUDA_VISIBLE_DEVICES`); hits return the stored metrics with `cache_hit: true` and still spend budget. `run.json` reports `eval_cache` hits/misses. Across the saved DeepSeek runs, 443 of 758 evaluations (58%) repeated an already-scored (task, seed, config) and all 131 repeated keys scored identically. Clear the cache after upgrading benchmark libraries outside `tasks/main`.

- Compact proposer view carries less repeated text: window events drop empty defaults (`failure: null`, empty `target_hypotheses`/`guidance_refs`, `incumbent_event: false`) while masked outcomes stay explicit nulls; `proposal_reason` is clipped to `MAX_COMPACT_REASON_CHARS` (240); `incumbent_anchor` drops its reason when the incumbent event is in the window; contradicted/withdrawn `prior_status` items drop their guidance text; empty `hint_actions` and uniform `action_costs` are omitted. The AgentHPOBench adapter also omits uniform `action_costs` (and its prompt rule) and an empty `current_vs_best`. On a saved noisygl step-5 request this is 6207 -> 3948 chars. When current equals best (the normal case now that edits start from the incumbent), the adapter also drops `best_config`, `current_score`, and the zero `current_objective_delta`, and drops `minimum_evidence_gain` when it is 0; the prompt rules that explain those fields are included only when they are present (6207 -> 3916 chars).

- Minimal controller v17: the three-event window keeps the event that produced the current incumbent (`incumbent_event`) plus the two latest, under true feedback only; `max_unsupported_prior_actions` withdraws the prior (every item `withdrawn`) after N prior-bound actions with no supported item, and `prior_metrics` gains `guidance_withdrawn`. The matched runner defaults the cap to 2 and records `quality_threshold` and the cap in `run.json`.
- Matched runner: the `paired` block now reports each primary metric separately under `metrics` (`gain_over_baseline`, `incumbent_auc`, and, when every run has a `quality_threshold`, `cost_to_success` censored at budget + 1 with success counts), each with mean difference, wins/losses/ties, and a sign test. Positive always means better than the reference.

- AgentHPOBench adapter: `egab_view: superset` gives EGAB exactly Base's request and prompt (full trial history, native action order, shared `BASE_INSTRUCTIONS`) plus EGAB fields only: per-trial action, proposer reason, and outcome (`improved`/`not_improved`), `best_score`, and prior fields when a prior is supplied. The Base prompt now states that `current_config` is the incumbent. `compact` remains the default.
- Matched runner v14: `EGAB-Superset`, `EGAB-Superset-NoPrior`, and a seeded uniform `Random` arm; `superset` preset (`Base`, `Random`, `EGAB-NoPrior`, `EGAB-Superset-NoPrior`); `proposal_retry_delay_seconds` waits after a provider error before retrying; `experiment.json` gains a `paired` block comparing every arm with Base on matched seeds (mean gain and incumbent_auc difference, wins/losses/ties, exact sign test), repeated on fallback-free pairs as `clean`.

- AgentHPOBench adapter: each action now edits the incumbent instead of the last evaluated config. A trial becomes the incumbent only when it clears the shared acceptance margin; results report `active_candidate`/`active_score`. Previously regressions compounded (a bad step became the parent of every later edit), which penalized arms that made an early bad move.
- AgentHPOBench adapter: fixed the optimization direction (runtime metadata says `higher`, the adapter compared against `higher_is_better` and minimized AUC tasks); task metric names are mapped onto the evaluator's keys (`roc_auc` -> `test_auc`). Added the `run_agenthpobench_sequential_pilot.py` runtime the adapter imports; when a task declares no direction, loss/error-style metric names (loss, MSE, RMSE, MAE, WAPE, FID, WQL) are minimized instead of defaulting to higher-is-better.
- Codex proposals are parsed with `parse_last_message`, which recovers the object when an OpenAI-compatible gateway replays the first stream delta (`{"{"...`); history records `parse_repaired`.

- AgentHPOBench adapter: the EGAB prompt no longer tells the proposer to follow the first entry of `legal_actions`; it states the list is a controller heuristic, not a recommendation, and that changing any factor is allowed. The hand-written same-factor search rules are only given with the `decision_focus` cue. `route_order: neutral` presents actions in native order. Codex `Base` now uses its own native prompt (full public trial log, no EGAB fields or rules) instead of the EGAB prompt with an empty summary. Proposals report `presented_rank`, `presented_count`, and `fixed_order_agreement`.
- Matched runner v13: `EGAB-NeutralOrder` arm and `diagnostic` preset (`EGAB`, `EGAB-NeutralOrder`, `No-reflection`); `process_metrics` gains `first_choice_rate` and `fixed_order_agreement_rate`. Controller v16 records the rank fields in history.

- Matched runner v12: arms come from an `ARM_SPECS` table and the input's `arms` field (a list, or the `default`/`factorial` preset). The `factorial` preset adds a 2x2 prior-by-feedback design on the same EGAB proposer (`EGAB`, `EGAB-NoPrior`, `EGAB-MaskedFeedback`, `EGAB-NoPrior-MaskedFeedback`); `EGAB-IrrelevantPrior` is an attention control that needs `irrelevant_prior` in the run spec. `experiment.json` gains a `factorial` block with per-block and mean prior effect, feedback effect, and interaction on `gain_over_baseline` and the new `incumbent_auc`; `summary.csv` gains `incumbent_auc`, `arm_prior`, `arm_feedback`.
- Minimal controller v15: `masked` and `randomized` views also hide `best_candidate`.

- Minimal controller v14: the proposer sees a projected `compact` view by default (incumbent/current contrast, three-event window with a reduced field set, prior and `prior_status`, belief ledger, legal actions, budget). Duplicates (`best_action`/`best_route`) and audit metadata (hashes, diagnostic mode/seed) are no longer shown to the proposer. `route_memory`, `decision_focus` (with `feedback_signal`), and `search_metrics` are opt-in `summary_cues` for ablation; `summary_view: legacy` reproduces the v13 summary. `masked` mode now also hides `incumbent_anchor`.
- AgentHPOBench adapters forward optional cue fields and describe them in the prompt only when the view includes them; route ranking falls back to the recent window when `route_memory` is off.

- Minimal controller v13: controller-settled `prior_status` per guidance item is shown every round, so contradicted recommendations stay visible after cold start; actions bind to guidance via route hints or `guidance_refs`; `prior_metrics` counts retries of contradicted guidance; masked/randomized diagnostics also hide prior status; the coverage bonus is paid once per hypothesis.
- AgentHPOBench adapter: sends `prior_status`, accepts nullable `guidance_refs` in the strict schema, and keeps ranking open prior hints after cold start.

- Minimal controller v12: belief updates are gated on the outcome the proposer observed (previously the next action's result); ledger truncation keeps recent entries instead of dropping weakened ones first; executors can report `active_candidate`/`active_score`; failed proposals are retried with an optional fixed-order fallback; runs report `budget_spent`, `proposal_failures`, and `fallback_count`. Removed the unused `_action_priority`.
- Matched runner applies proposal retry (default 3) and fixed-order fallback to every arm; `max_proposal_attempts: 1` with `proposal_fallback: none` restores the old behavior.
- AgentHPOBench adapters: the acceptance margin is shared by every arm, the TabMini v3 adapter reports the incumbent it actually edits from, and step directories no longer collide on retry.

- Renamed the user-facing method and Codex skill to Evidence-Guided Experiment Planning while retaining the `egab` CLI and repository slug for compatibility.
- Replaced the primary route-policy intervention with frozen source snapshots, falsifiable prior cards, a deterministic `AGENTS.md`, and a replayable belief ledger.
- Added evidence-equivalent `FREE_TEXT`, `STRUCTURED_PRIOR`, and `NATIVE` evaluation contracts with first-half DRIY as the primary process estimand.
- Added prose rendering, manifest binding, fail-closed aggregation, a deterministic wrong-prior/anchoring/all-pairs pilot, power planning, and staged go/no-go tools.
- Added machine-readable schemas, an audited chemistry example, focused protocol tests, and wheel/repository release checks for the new artifacts.
- Added recursive three-arm workspace preflight, frozen audit reports, and strict aggregation/gate binding to prevent agent-visible artifact contamination.
- Added hash-bound task-native endpoint observations, equal-task endpoint inference, and explicit `process_only` versus `process_and_endpoint` claim gating.
- Added a clean-commit confirmatory freeze contract that binds all pre-run inputs, enforces power/readiness gates, and emits a deterministic three-arm schedule.
- Added an outcome-blind task-cohort contract with prohibited-result-field scans, independent review, task-identity deduplication, deterministic coverage selection, and confirmatory-freeze binding.
- Added a no-download Yelp Review Full hardened task with pinned source hashes, label/text-independent CPU subset selection, verifier-only final labels and reserve data, strict JSONL scoring, and isolated-wheel checks.

## 0.1.0 - 2026-05-29

First release candidate for the GitHub-ready EGAB reproducibility package.

Included:

- editable install support with `python -m pip install -e .` and the `egab` console command;
- offline `egab self-test` command for collaborator preflight checks;
- standard `Makefile` commands for local development checks;
- wheel build and isolated wheel install acceptance checks;
- three-arm artifact isolation for `NO_BRIEF`, `FREE_TEXT_BRIEF`, and `VERIFIED_POLICY_BRIEF`;
- optional diagnostic arms for `IRRELEVANT_BRIEF` and `SEARCH_ONLY`;
- pipeline and batch gates for retrieval quality, brief compilation, arm-artifact generation, policy verification, and repair planning;
- process metrics, endpoint metrics, matched-arm comparison, and experiment-report generation;
- executable Codex skill instructions in `SKILL.md`;
- collaborator handoff in `docs/collaborator-handoff.md`;
- versioned schemas for policy IR, route trajectory, valid-run curation, failure diagnosis, experiment protocol, process metrics, endpoint metrics, matched-arm comparison, and experiment reports;
- post-run audit, valid-run curation, and failure diagnosis scripts;
- pytest test suite and GitHub Actions CI;
- GitHub issue templates, PR template, security policy, and contribution guide.
