# EGAB 历史方法卡：Evidence-Guided Experiment Planning

本卡保留早期文献先验编译流程，供历史复现。当前 EGAB 协作 Agent 的运行循环、
主 Agent 接口和可选经验见[系统说明](../docs/system.md)。

## Method Identity

The legacy **Evidence-Guided Experiment Planning** method is a document-only prior compiler
for autonomous research agents. The repository and CLI retain `EGAB`
as a compatibility identifier. It is **not a prompt-only skill**: the useful
unit is a frozen, verifiable prior plus a feedback ledger, not an untracked
literature summary.

The primary artifact is a short `AGENTS.md` rendered from three to seven
falsifiable prior cards. It changes attention and measurement order while
preserving every action and hypothesis allowed by the task contract.

## Inputs

- `task_context.json`: objective, endpoint, direction, budget, legal edits,
  observable controls, required reads, and forbidden information;
- frozen source snapshots with locators, exact spans, and SHA-256 hashes;
- `prior_cards.json` using `egab.prior_bundle.v1`;
- human or proxy review decisions made before the compared runs;
- optional pre-registered coverage, challenge, and holdout targets.

Never use current treatment/control outcomes, hidden labels, evaluator internals,
sibling-arm artifacts, or post-run traces to construct the prior for the same
comparison.

## Card Contract

Every card records `card_id`, `source_ids`, exact `source_spans`, a task-local
`role`, `claim`, `rival`, cheapest legal `test` with expected observation and
cost, `applicability`, `falsification`, `abstain_if`, provenance, separate
transfer assessments, and a frozen pre-run state. A card names what would make
it wrong; it never names a hidden answer or a closed candidate set.

Treat `strong`, `moderate`, and `weak` as qualitative transfer labels, not
probabilities. Preserve negative evidence and abstain when no applicable,
affordable, falsifiable test exists. Do not infer a nonlinear shape from one
activity contrast, and do not impose a domain-specific activity/shape floor in
the generic skill.

## Runtime Contract

Before each decision, the free-route agent reads the task program, execution
contract, and native feedback history. It selects any legal action, records why
that action should distinguish alternatives, and executes it. A common harness
or arm-blind annotator appends the verifier-side ledger event. Valid observations may support,
contradict, retire, or reopen a card; ambiguous, invalid, and missing
observations leave card state unchanged. A valid contradiction takes priority
over static source prose. Finalization is a required event, not another
measurement.

The ledger is never mounted into `NATIVE` or `FREE_TEXT`; otherwise the card
ontology would contaminate the controls. Freeze the annotation rubric before
runs, retain raw trace references, and report agreement when judgment is not
fully deterministic.

The reference implementation uses:

```bash
egab prior-render <task_root>/prior_cards.json \
  --task-contract <task_root>/task_context.json --overwrite
egab prior-free-text <task_root>/prior_cards.json \
  --task-contract <task_root>/task_context.json \
  --match-agents <task_root>/AGENTS.md --output-dir <task_root> --overwrite
egab prior-validate <task_root>/prior_cards.json \
  --task-contract <task_root>/task_context.json \
  --agents <task_root>/AGENTS.md --manifest <task_root>/prior_manifest.json \
  --free-text-prior <task_root>/free_text_prior.md \
  --free-text-manifest <task_root>/free_text_manifest.json \
  --native-manifest <task_root>/native_manifest.json \
  --require-reviewed
egab prior-workspace-audit \
  --workspace <run_root>/workspace --arm STRUCTURED_PRIOR \
  --bundle <task_root>/prior_cards.json \
  --manifest <task_root>/prior_manifest.json \
  --task-contract <task_root>/task_context.json \
  --output <run_root>/prior_workspace_audit.json
egab prior-ledger init --bundle <task_root>/prior_cards.json \
  --manifest <task_root>/prior_manifest.json \
  --task-contract <task_root>/task_context.json --agents <task_root>/AGENTS.md \
  --output <task_root>/belief_ledger.json --arm STRUCTURED_PRIOR --seed <seed>
```

Append events with `egab prior-ledger append`, attach frozen rubric/raw-trace
provenance with `egab prior-ledger annotate`, and aggregate a JSON/JSONL
run index with `egab prior-metrics --require-matched --require-frozen-artifacts`.
Use `egab prior-pilot`,
`egab prior-power`, `egab prior-cohort`, `egab prior-confirmatory`, `egab
prior-endpoints`, and `egab prior-gate` to verify mechanics, bind task-native
results, and freeze launch decisions before confirmatory execution. Initialize
the cohort from a complete outcome-free catalog, require independent review of
every mechanically eligible task, deduplicate copied task identities, and bind
the ready cohort into `egab prior-freeze`.

## Evaluation Contract

Use matched `NATIVE`, `FREE_TEXT`, and `STRUCTURED_PRIOR` arms. The primary
comparison is structured cards versus evidence-equivalent prose; native is a
secondary total-effect baseline. Keep source snapshots, card JSON, manifests,
and legacy policy files verifier-only in the primary document-only arm.

The primary process estimand is:

`DRIY@h = weighted resolved claim/rival distinctions through h / measured cost through h`.

Count a distinction only when a valid `matched_contrast` or pre-registered
equivalent discriminating test supplies an evidence reference and a state
change. Report coverage, matched yield, redundancy, post-contradiction repeats,
pivot latency, challenge/holdout coverage, finalization compliance, endpoint
quality, and audit failures separately. Use task-blocked paired inference and
retain an exclusion row for every omitted run.
Preserve endpoint values in native task units. Compare matched arms within a
task, then use equal-task signs relative to pre-registered task-local practical
and harm thresholds; never average incompatible raw endpoint scales.

## Outputs

Primary profile outputs:

- `prior_cards.json`, `prior_manifest.json`, and rendered `AGENTS.md`;
- `native_manifest.json` with an empty agent-visible artifact list;
- `free_text_prior.md` and `free_text_manifest.json` for the prose control;
- verifier-only `belief_ledger.json` with replayable round events and raw trace references;
- verifier-side recursive workspace audits bound to every run-index row;
- information-efficiency, power, gate, and endpoint summaries;
- complete/excluded run tables and a claim-boundary note.

Compatibility profile outputs (only when a downstream contract explicitly
requires them):

- `policy_ir.json` using `egab.policy_ir.v1`;
- `agent_brief.md` and `evidence_registry.json`;
- `egab.route_trajectory.v1`, `egab.valid_run_curation.v1`, and historical
  endpoint/process aggregators.

These compatibility artifacts must link to the prior manifest and must not
silently replace the document-only intervention.

## Supported Claims

With the required artifacts and matched-run curation, the method supports these
bounded claims:

- it represents source-grounded insight as falsifiable role/rival/test cards;
- it can change information allocation while preserving the legal action space;
- it makes source, review, feedback, and exclusion decisions auditable;
- it can support endpoint comparisons only under frozen matched conditions.

## Unsupported Claims

The method **does not support universal endpoint superiority** from one task,
one seed, or an unmatched comparison. It also does not support:

- independent human validation when review is only proxy review;
- the claim that GPT proxy review is equivalent to expert review;
- endpoint causality from exploratory component ablations;
- treating literature evidence as proof of the task's hidden mechanism;
- using post-run results to revise the treatment prior in the same ablation.

Post-run route trajectory or endpoint results must not be used to recompile the treatment brief for the same ablation.

## Failure Taxonomy

Record the raw trace, affected artifact, severity, and repair for:

- **retrieval mismatch**: source is generic, stale, or off-task;
- **weak route compilation**: compatibility route artifacts are vague or
  non-actionable;
- **card not applicable** or **card not falsifiable**;
- **brief ignored**: the agent did not load or operationalize the document;
- **invalid proposal**: an action violates the task contract;
- **prior anchoring**: valid contradiction did not cause a pivot;
- **endpoint variance**: process moved but endpoint is noisy;
- **post-hoc contamination**: current outcomes affected prior construction;
- **valid-run curation risk**: incomplete or unmatched evidence dominates.

The legacy `scripts/diagnose_egab_failures.py` helper can still diagnose
compatibility artifacts, but its heuristic output does not prove endpoint
causality.

## Review Boundary

Human review means a real human edits, approves, or scores the review surface.
Proxy review means another model reviews it and is not independent human validation.
Only claim human-in-the-loop behavior when a human action is recorded.

## Paper-Facing Interpretation

Report endpoint evidence, workflow/process evidence, and auditability evidence
in separate tables. The strongest conservative statement is that
Evidence-Guided Experiment Planning provides a source-grounded, falsifiable soft
prior for open-ended scientific agents; replicated matched runs are required
before claiming endpoint superiority or cross-task generalization.
