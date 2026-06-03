# Repair Template Schema

`batch-gate` repair templates are a JSON object from `missing_check` names to repair guidance strings.

Each value should be a non-empty string containing `Template:` so the generated `repair_plan.md` clearly separates reusable guidance from task-specific failed rows.

Recommended keys:

- `arm_manifest_schema`
- `task_relevance`
- `good_rounds`
- `not_too_thin`
- `multi_source_coverage`
- `implementation_coverage`
- `negative_or_failure_coverage`
- `retrieval_artifacts_present`
- `first_route_item_present`
- `actionable_route_step`
- `route_evidence_link`
- `route_claim_boundary`
- `route_scope_guard`
- `evidence_pool_mismatch`
- `no_brief_contamination`
- `route_taxonomy_mismatch`

The recommended-key list is loaded from `configs/missing_check_registry.json`. Pass `--missing-check-registry <json>` to validate against a project-specific registry. Registry keys must be non-empty and unique; empty or duplicate recommended keys fail validation instead of being treated as coverage warnings.

Validate a template file before a batch run:

```bash
egab batch-gate --print-config-example
egab batch-gate --validate-repair-templates configs/my_repair_templates.json
egab batch-gate --validate-repair-templates configs/my_repair_templates.json --missing-check-registry configs/missing_check_registry.json
```

`--print-config-example` emits a JSON object with editable `repair_templates` and `missing_check_registry` examples.

Validation failures block batch execution. Missing recommended keys and unknown keys are reported as warnings, not failures, so collaborators can add project-specific checks while still seeing coverage gaps.

`retrieval-quality` also reads the same registry and reports `repair_template_missing_checks`, the subset of failed retrieval checks that have repair-template coverage. This helps detect when a quality gate can fail with no corresponding repair guidance.

`batch-gate` writes the same idea into `repair_plan.md` as `Repair-template coverage: covered/failed`, computed over the missing checks that actually appear in the current batch. The machine-readable `batch_pipeline_gate_report.json` also includes `repair_template_coverage` with covered count, total failed missing-check count, coverage ratio, covered checks, uncovered checks, and the optional `min_required_coverage_ratio`. If the uncovered list is not `<none>`, add templates or update the registry before assigning repair work. Use `--min-repair-template-coverage <ratio>` to make low coverage fail the batch for CI.
