# Agent Brief

This brief is compiled from the reviewed memo and task context. It is an execution guide, not a literature survey.
Machine-readable route policy: `policy_ir.json`.

## Task objective

- Select two atomic pipeline interventions after a paper-method L2 logistic regression baseline.

## Task context

- `benchmark`: PMLBmini paper-compatible low-data binary classification adapter
- `metric`: mean inner-dev ROC-AUC; higher is better
- `budget`: one frozen paper-method baseline plus two candidate evaluations
- `task_regime`: binary tabular classification with at most 500 observations and high overfitting risk
- `allowed_edits`: ["candidate.json"]
- `forbidden_edits`: ["evaluator", "public data", "outer-test data", "split manifest", "seed", "metric", "budget"]
- `resource_limits`: CPU only, one thread, exactly three public evaluator calls
- `success_rule`: maximize public ROC-AUC without using sealed outer-test information

## Task Execution Contract Appendix

These source-derived constraints override generic summary wording during downstream execution.

### Field Preservation

- Preserve fields `E_PMLB_GENERAL_1`, `E_PMLB_GENERAL_2`, `budget`, `contract_version`, `data_split_hints`, `evaluator`, `evidence_ids`, `forbidden_edits`, `metric`, `model_family`, `seed`, `task_profile`; do not collapse them into generic labels. Evidence: endpoint claims still require comparable downstream runs.", "contract_version": "egab.task_profile.v1", "data_split_hints": ["- First preserve the L2 logistic model and test one regularization or scaler field at a time;", "prefer the candidate whose public inner-fold ROC-AUC improves without increasing the train-dev gap.", "- If the first atomic linear-pipeline probe is neutral or worse, change only `model_family` to one bounded tree ensemble and treat any perfect training AUC without public AUC...", "- E_PMLB_GENERAL_2 supports using the public train-dev gap as a falsification signal for a complexity route.", "- Candidate selection uses only mean inner-dev ROC-AUC;"], "evidence_ids": ["E_PMLB_GENERAL_1", "E_PMLB_GENERAL_2"], "forbidden_edits": ["evaluator", "public data", "outer-test data", "split manifest", "seed", "metric", "budget"], "metric": ["mean inner-dev ROC-AUC;
- Preserve fields `E_PMLB_GENERAL_1`, `E_PMLB_GENERAL_2`, `FM_REVIEWED_PUBLIC_AUC_DECREASE_INVALID_CANDIDATE_DUPLICATE`, `FM_REVIEWED_THE_GENERAL_EVIDENCE_DOES_NOT_IDENTIFY`, `category`, `detection_hint`, `evidence_ids`, `metric_control`, `mitigation`, `mode`, `mode_id`, `reviewed_failure`; do not collapse them into generic labels. Evidence: [E_PMLB_GENERAL_2]", "mode_id": "FM_REVIEWED_PUBLIC_AUC_DECREASE_INVALID_CANDIDATE_DUPLICATE", "route_family": "reviewed_memo_route", "source": "reviewed_memo"}, {"category": "reviewed_failure", "detection_hint": "Check this risk during the first comparable validation before expanding the route.", "evidence_ids": ["E_PMLB_GENERAL_1", "E_PMLB_GENERAL_2"], "mitigation": "Keep the patch reversible, preserve evaluator/data/budget contracts, and pivot if the risk appears.", "mode": "The general evidence does not identify a target-dataset optimum and does not imply that a tree ensemble will outperform the linear baseline.", "mode_id": "FM_REVIEWED_THE_GENERAL_EVIDENCE_DOES_NOT_IDENTIFY", "route_family": "reviewed_memo_route", "source": "reviewed_memo"}, {"category": "metric_control", "detection_hint": "A candidate or next-round plan improves an auxiliary/proxy metric while the declared prim...

### Output Format

- Candidate output must respect this public contract. Required fields: `allowed_edits`, `benchmark`, `budget`, `evaluator`, `forbidden_edits`, `metric`, `seed`. Evidence: {"allowed_edits": ["candidate.json"], "benchmark": "PMLBmini paper-compatible low-data binary classification adapter", "budget": "one frozen paper-method baseline plus two candidate evaluations", "forbidden_edits": ["evaluator", "public data", "outer-test data", "split manifest", "seed", "metric", "budget"], "metric": "mean inner-dev ROC-AUC;
- Candidate output must respect this public contract. Required fields: `action_templates`, `all_routes`, `diagnostic_prior`, `pivot_equal_budget_no_gain`, `pivot_invalid_output_or_artifact`, `pivot_narrow_slice_gain`, `pivot_primary_metric_not_improved`, `pivot_resource_integrity_failure`, `pivot_route_trajectory_drift`, `pivot_trigger_ids`. Evidence: {"diagnostic_prior": {"action_templates": [{"pivot_trigger_ids": ["pivot_primary_metric_not_improved", "pivot_route_trajectory_drift", "pivot_invalid_output_or_artifact", "pivot_equal_budget_no_gain", "pivot_narrow_slice_gain", "pivot_resource_integrity_failure"], "scope": "all_routes", "steps": ["Lock metric/baseline/output/edit-surface contract before editing.", "Select one evidence-linked route and one mechanism to test.", "Run the smallest comparable validation that can falsify the route.", "Decide refine/repair/pivot using the declared primary metric before auxiliary or proxy metrics.", "Record selected_route_id, mechanism_under_test, execution mode, validation gates, and route drift status before the next round.", "Record required artifacts, then refine or pivot using the pivot triggers."], "template_id": "template_first_round_diagnostic", "validation_gate_ids": ["gate_metric_ba...
- Candidate output must respect this public contract. Required fields: `contract_version`, `diagnostic_prior`, `diagnostic_questions`, `dq_edit_surface`, `dq_metric_contract`, `dq_output_contract`, `dq_route_mechanism`, `question`, `question_id`, `why`. Evidence: they are not endpoint evidence.", "contract_version": "egab.diagnostic_prior.v1", "diagnostic_questions": [{"question": "What exact metric, direction, baseline/comparison, budget, seeds, and evaluator define a valid improvement?", "question_id": "dq_metric_contract", "why": "Prevents optimizing a proxy or changing the comparison target."}, {"question": "What exact output artifact, format, schema, and answer granularity will the evaluator parse?", "question_id": "dq_output_contract", "why": "Prevents invalid submissions from being mistaken for weak routes."}, {"question": "Which code/data/config surfaces are allowed and which are forbidden?", "question_id": "dq_edit_surface", "why": "Prevents leakage and non-comparable route execution."}, {"question": "Which single mechanism is being tested, and which evidence IDs justify it?", "question_id": "dq_route_mechanism", "why": "Prevents keyw...
- Candidate output must respect this public contract. Required fields: `action`, `condition`, `pivot_invalid_output_or_artifact`, `pivot_primary_metric_not_improved`, `pivot_route_trajectory_drift`, `trigger_id`. Evidence: diagnose the primary-metric failure once, then repair or pivot.", "condition": "Auxiliary/proxy metrics improve but the declared primary metric is neutral, worse, invalid, or unavailable.", "trigger_id": "pivot_primary_metric_not_improved"}, {"action": "Relabel as a new/free route, record evidence IDs and validation gates, or return to the highest-ranked evidence-linked route.", "condition": "The selected mechanism, route family, execution mode, or success criterion changes without a labeled route transition.", "trigger_id": "pivot_route_trajectory_drift"}, {"action": "Repair the contract or relabel as a downgraded route before continuing.", "condition": "Output contract check fails, required artifacts are missing, or the route is only a weaker proxy.", "trigger_id": "pivot_invalid_output_or_artifact"}, {"action": "Diagnose mechanism failure once, then pivot to the next evidence-linke...
- Candidate output must respect this public contract. Required fields: `acceptable_source_kinds`, `contamination_guard`, `evidence_to_extract`, `local_artifact`, `official_baseline`, `output_or_submission_contract`, `query_seed`, `reference_implementation`, `required_before_downstream`, `requirement_id`. Evidence: do not infer hidden answers from samples.", "evidence_to_extract": ["required artifact names", "column or field schema", "answer granularity", "parser failure conditions"], "query_seed": "public only first roc-auc without atomic better binary submission output schema parser sample", "required_before_downstream": true, "requirement_id": "src_output_contract", "role": "output_or_submission_contract"}, {"acceptable_source_kinds": ["official_baseline", "starter_code", "reference_implementation", "local_artifact"], "contamination_guard": "Baseline code is implementation context, not endpoint evidence.", "evidence_to_extract": ["valid run command", "baseline score contract", "editable surfaces", "required dependencies and resource assumptions"], "query_seed": "public only first roc-auc without atomic better binary baseline starter code reference implementation", "required_before_downstream"...
- Candidate output must respect this public contract. Required fields: `acceptable_source_kinds`, `contamination_guard`, `evidence_to_extract`, `github_issue`, `implementation_note`, `official_docs`, `public_data_schema_or_metadata`, `query_seed`, `required_before_downstream`, `requirement_id`. Evidence: do not include hidden labels or private test answers.", "evidence_to_extract": ["input fields and types", "case identifiers", "split/group/subpopulation indicators", "known missingness or edge cases"], "query_seed": "public only first roc-auc without atomic better binary data schema public sample metadata split", "required_before_downstream": true, "requirement_id": "src_public_data_schema", "role": "public_data_schema_or_metadata"}, {"acceptable_source_kinds": ["scholarly_paper", "official_docs", "github_issue", "implementation_note"], "contamination_guard": "Mechanism evidence supports route priority only, not endpoint superiority.", "evidence_to_extract": ["mechanism applicability conditions", "known failure modes", "implementation constraints", "negative or contradictory evidence"], "query_seed": "public only first roc-auc without atomic better binary mechanism failure mode implem...

### Forbidden Fields

- Do not use fields `contract_version`, `diagnostic_prior`, `diagnostic_questions`, `dq_edit_surface`, `dq_metric_contract`, `dq_output_contract`, `dq_route_mechanism`, `question`, `question_id`, `why` for prediction. Evidence: they are not endpoint evidence.", "contract_version": "egab.diagnostic_prior.v1", "diagnostic_questions": [{"question": "What exact metric, direction, baseline/comparison, budget, seeds, and evaluator define a valid improvement?", "question_id": "dq_metric_contract", "why": "Prevents optimizing a proxy or changing the comparison target."}, {"question": "What exact output artifact, format, schema, and answer granularity will the evaluator parse?", "question_id": "dq_output_contract", "why": "Prevents invalid submissions from being mistaken for weak routes."}, {"question": "Which code/data/config surfaces are allowed and which are forbidden?", "question_id": "dq_edit_surface", "why": "Prevents leakage and non-comparable route execution."}, {"question": "Which single mechanism is being tested, and which evidence IDs justify it?", "question_id": "dq_route_mechanism", "why": "Prevents keyw...
- Do not use fields `FM_ARTIFACTLESS_ROUTE_CLAIM`, `FM_ROUTE_TRAJECTORY_DRIFT`, `FM_UNGROUNDED_ROUTE_EXPANSION`, `after_candidate_run`, `fail_action`, `gate_execution_artifacts`, `gate_id`, `gate_route_trajectory_adherence`, `linked_failure_mode_ids`, `mechanism_under_test`, `pass_condition`, `primary_route_id`, `question`, `reviewed_memo_route_1`, `selected_route_id`, `stage` for prediction. Evidence: do not use it as endpoint evidence.", "gate_id": "gate_execution_artifacts", "linked_failure_mode_ids": ["FM_ARTIFACTLESS_ROUTE_CLAIM"], "pass_condition": "The route execution contract artifacts are present and auditable.", "question": "Do required execution artifacts exist for the route execution mode?", "stage": "after_candidate_run"}, {"fail_action": "Label the round as route drift or downgraded execution before treating it as EGAB-prior feedback.", "gate_id": "gate_route_trajectory_adherence", "linked_failure_mode_ids": ["FM_ROUTE_TRAJECTORY_DRIFT", "FM_UNGROUNDED_ROUTE_EXPANSION"], "pass_condition": "The next-round plan either preserves the evidence-linked mechanism or explicitly records a labeled pivot/free-route alternative.", "primary_route_id": "reviewed_memo_route_1", "question": "Does the round record selected_route_id, mechanism_under_test, evidence IDs, execution mode, an...

### Drift Guards

- Do not change an extracted index basis, output schema, identity field, or valid value set in the downstream prompt.
- Do not collapse task-specific identity fields into generic role labels when source artifacts expose a specific name/identity field.
- Do not infer answers outside the extracted valid output domain unless the downstream run records a new free-route contract.

## Diagnostic prior

- Missing core task fields: none.
- Before the first route, lock metric/baseline, output contract, allowed edit surface, and required artifacts.
- Metric priority: primary metric is `mean inner-dev ROC-AUC; higher is better`; auxiliary metrics are diagnostic only.
  - Auxiliary, proxy, slice, validity, or resource metrics may diagnose mechanisms...
- Trajectory control: each round must record selected route, mechanism, evidence IDs, primary-metric feedback, and drift status.
  - Required fields include: round_id, selected_route_id, route_label, mechanism_under_test, supporting_evidence_ids.
- Validation gate: Are metric direction, baseline/comparison, budget, seeds, evaluator, and success rule locked?
  - If failed: Stop route execution and repair task_context or validation harness before optimizing.
- Validation gate: If primary and auxiliary metrics disagree, is the next decision governed by the declared primary metric?
  - If failed: Do not continue a route only because an auxiliary/proxy metric improved; diagnose once, then repair or pivot.
- Validation gate: Does the candidate produce the exact output artifact, format, schema, and answer granularity expected by the evaluator?
  - If failed: Repair output contract first; do not interpret endpoint feedback from invalid outputs.
- Validation gate: Does the route have evidence IDs, a transferable mechanism anchor, and an allowed edit surface?
  - If failed: Downgrade to exploratory execution or request memo repair instead of presenting it as EGAB-prioritized.
- Pivot trigger: Auxiliary/proxy metrics improve but the declared primary metric is neutral, worse, invalid, or unavailable. -> Do not continue the route on auxiliary evidence alone; diagnose the primary-metric failure once...
- Pivot trigger: The selected mechanism, route family, execution mode, or success criterion changes without a labeled route transition. -> Relabel as a new/free route, record evidence IDs and validation gates...
- Source requirement: benchmark_contract; extract metric name and direction, baseline/comparison rule.
- Source requirement: output_or_submission_contract; extract required artifact names, column or field schema.
- Source requirement: baseline_or_starter_code; extract valid run command, baseline score contract.

## Preferred route

- First preserve the L2 logistic model and test one regularization or scaler field at a time; prefer the candidate whose public inner-fold ROC-AUC improves without increasing the train-dev gap. [E_PMLB_GENERAL_1]
  - Mechanism anchor: output_parsing_validation
  - Required execution mode: `training_or_finetuning`
  - Supporting evidence IDs: E_PMLB_GENERAL_1
  - Allowed edit surface: candidate.json
  - Do not edit: evaluator, public data, outer-test data, split manifest, seed, metric, budget
  - Budget/resource guard: one frozen paper-method baseline plus two candidate evaluations; CPU only, one thread, exactly three public evaluator calls
  - Metric/success guard: mean inner-dev ROC-AUC; higher is better; maximize public ROC-AUC without using sealed outer-test information
  - Context fit: PMLBmini paper-compatible low-data binary classification adapter; binary tabular classification with at most 500 observations and high overfitting risk
  - Scope guard: Use the smallest reversible patch that tests one mechanism; do not combine unrelated mechanisms in the first candidate.
  - Pivot rule: If invalid, crashes, or no improvement under the budget, diagnose and pivot before expanding scope.
  - Risk control: Use a small reversible patch and diagnose before scaling; A public AUC decrease, invalid candidate, duplicate configuration, or larger train-dev gap without public gain falsifies the current route and requires a pivot. [E_PMLB_GENERAL_2]
  - Claim boundary: This memo supplies a route prior only. It contains no target-dataset outer-test result, and endpoint superiority requires matched sealed scoring after every arm completes.

## Execution contract

- Required execution mode: `training_or_finetuning`.
- Required artifacts: train_config.json, training_log.txt, checkpoint_or_adapter_manifest.json, evaluation_report.json.
- Downgrade rule: do not substitute a weaker proxy as the same route; new route label required=True; allowed_without_review=False.
- Forbidden shortcut: Do not report configuration-only changes as training unless logs and checkpoints/adapters are produced.
- Forbidden shortcut: Do not reuse stale checkpoints without a manifest that records provenance and compatibility.
- Forbidden shortcut: Do not claim the preferred route was executed unless the required artifacts exist.
- Forbidden shortcut: Do not change evaluator, data, metric parser, budget, or hidden-reference access rules to satisfy the route.

## Evidence-to-context fit

- Evidence IDs: E_PMLB_GENERAL_1, E_PMLB_GENERAL_2
- E_PMLB_GENERAL_1 supports starting from the paper-method regularized logistic pipeline and making an atomic edit before switching model family.
- E_PMLB_GENERAL_2 supports using the public train-dev gap as a falsification signal for a complexity route.

## Route-evidence mechanism bindings

- Primary binding: reviewed_memo_route_1; Reviewed route candidate 1; supporting_evidence_ids=E_PMLB_GENERAL_1; linked_mechanisms=output_parsing_validation.
- Detailed mechanism cards and evidence-link audit are in `agent_brief_audit.md`, `policy_ir.json`, and `route_evidence_mechanism_bindings.json`.

## Allowed alternatives

- If the first atomic linear-pipeline probe is neutral or worse, change only `model_family` to one bounded tree ensemble and treat any perfect training AUC without public AUC gain as evidence to stop increasing complexity. [E_PMLB_GENERAL_2]
  - Mechanism anchor: output_parsing_validation
  - Required execution mode: `training_or_finetuning`
  - Supporting evidence IDs: E_PMLB_GENERAL_2
  - Allowed edit surface: candidate.json
  - Do not edit: evaluator, public data, outer-test data, split manifest, seed, metric, budget
  - Budget/resource guard: one frozen paper-method baseline plus two candidate evaluations; CPU only, one thread, exactly three public evaluator calls
  - Metric/success guard: mean inner-dev ROC-AUC; higher is better; maximize public ROC-AUC without using sealed outer-test information
  - Context fit: PMLBmini paper-compatible low-data binary classification adapter; binary tabular classification with at most 500 observations and high overfitting risk
  - Scope guard: Use the smallest reversible patch that tests one mechanism; do not combine unrelated mechanisms in the first candidate.
  - Pivot rule: If invalid, crashes, or no improvement under the budget, diagnose and pivot before expanding scope.
  - Risk control: Use a small reversible patch and diagnose before scaling; A public AUC decrease, invalid candidate, duplicate configuration, or larger train-dev gap without public gain falsifies the current route and requires a pivot. [E_PMLB_GENERAL_2]
  - Claim boundary: This memo supplies a route prior only. It contains no target-dataset outer-test result, and endpoint superiority requires matched sealed scoring after every arm completes.

## Metric and baseline contract

- Candidate selection uses only mean inner-dev ROC-AUC; fold scores and train AUC are diagnostics, not replacement objectives. [E_PMLB_GENERAL_1]
- The frozen start is MinMax scaling plus L2 logistic regression, with `C` selected on inner folds from the paper grid using log loss. [E_PMLB_GENERAL_1]

## Known failure modes and risk controls

- A public AUC decrease, invalid candidate, duplicate configuration, or larger train-dev gap without public gain falsifies the current route and requires a pivot....
- The general evidence does not identify a target-dataset optimum and does not imply that a tree ensemble will outperform the linear baseline.: Keep the patch reversible...
- Metric priority inversion: Treat the route as non-improving for continuation decisions; diagnose once, then repair or pivot under the primary metric contract.
- Route trajectory drift: Record the drift, relabel the route, and require evidence IDs plus validation gates before using the round as EGAB-prior evidence.
- Output contract mismatch: Extract the output contract before editing and run a schema/format check before endpoint scoring.
- Metric or baseline misalignment: Lock metric direction, baseline, budget, seeds, and evaluator before judging any route.

## Claim restrictions

- Evidence IDs: E_PMLB_GENERAL_1, E_PMLB_GENERAL_2
- This memo supplies a route prior only. It contains no target-dataset outer-test result, and endpoint superiority requires matched sealed scoring after every arm completes.

## Round policy

- Start with the preferred route only if its assumptions match the task context and resource limits.
- Use the smallest reversible patch that tests one mechanism.
- Use the declared primary metric as the continuation criterion; auxiliary metrics can explain failures but cannot override it.
- Before the next round, record selected route, mechanism, evidence IDs, validation gates, and whether the route drifted.
- If a candidate fails, diagnose whether to refine, repair, pivot, or abandon the route.
- Do not treat searched evidence or reviewed memo text as endpoint proof; endpoint claims require comparable downstream runs.
