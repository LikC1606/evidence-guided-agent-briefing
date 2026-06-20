#!/usr/bin/env python3

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "egab.py"


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def write_source_task(root: Path) -> None:
    root.mkdir(parents=True)
    task_context = {
        "task_objective": "Improve DeepScientist performance on a public benchmark.",
        "benchmark": "Public benchmark with hidden labels.",
        "metric": "accuracy, higher is better.",
        "budget": "50 rounds",
        "allowed_edits": ["prompting strategy", "prediction parser"],
        "forbidden_edits": ["hidden labels", "evaluator", "data files"],
    }
    (root / "task_context.json").write_text(json.dumps(task_context, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (root / "agent_brief.md").write_text(
        "# Agent Brief\n\n"
        "Primary route: use evidence-linked route planning before implementation.\n"
        "Evidence IDs: E_PUBLIC\n",
        encoding="utf-8",
    )
    (root / "evidence_registry.json").write_text(
        json.dumps(
            [
                {
                    "evidence_id": "E_PUBLIC",
                    "title": "Public benchmark method note",
                    "source": "https://example.org/public-method",
                    "summary": "Use benchmark-visible structure before complex changes.",
                    "route_families": ["benchmark_structure"],
                }
            ],
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (root / "policy_ir.json").write_text(
        json.dumps(
            {
                "contract_version": "egab.policy_ir.v1",
                "task": "Improve public benchmark performance.",
                "task_context": task_context,
                "review_status": {
                    "contract_version": "egab.review_status.v1",
                    "review_bridge_required": True,
                    "status": "proxy_reviewed",
                    "verified_policy_ready": True,
                    "sources": ["reviewed_memo_v2.md"],
                },
                "route_taxonomy": {
                    "mode": "dynamic_task_derived",
                    "lm_domain_pack_used": False,
                    "task_anchor_terms": ["public benchmark", "accuracy"],
                },
                "task_profile": {
                    "contract_version": "egab.task_profile.v1",
                    "objective": "Improve public benchmark performance.",
                    "present_core_fields": ["benchmark", "metric", "budget", "allowed_edits", "forbidden_edits"],
                    "missing_core_fields": [],
                    "metric_direction": "higher_is_better",
                    "output_contract_hints": ["submission.csv with benchmark-visible IDs"],
                    "data_split_hints": ["public benchmark split"],
                    "resource_hints": ["fixed local resource budget"],
                },
                "diagnostic_prior": {
                    "contract_version": "egab.diagnostic_prior.v1",
                    "metric_priority_policy": {
                        "contract_version": "egab.metric_priority_policy.v1",
                        "primary_metric": "accuracy",
                        "metric_direction": "higher_is_better",
                        "primary_success_rule": "higher accuracy under the same public benchmark contract",
                        "auxiliary_metric_policy": "Auxiliary metrics are diagnostic only and must not override the primary metric.",
                        "conflict_resolution_rules": [
                            "If auxiliary metrics improve but accuracy does not, treat the route as non-improving.",
                            "Continue only when primary accuracy improves or the next step repairs the primary metric contract.",
                        ],
                        "required_feedback_fields": [
                            "round_id",
                            "selected_route_id",
                            "primary_metric_value",
                            "primary_metric_delta",
                            "primary_metric_valid",
                            "auxiliary_metrics",
                            "decision",
                            "decision_basis",
                        ],
                    },
                    "trajectory_control": {
                        "contract_version": "egab.trajectory_control.v1",
                        "primary_route_id": "route_benchmark_structure",
                        "known_route_ids": ["route_benchmark_structure"],
                        "downstream_free_route_allowed": True,
                        "free_route_requires_label": True,
                        "required_round_record_fields": [
                            "round_id",
                            "selected_route_id",
                            "route_label",
                            "mechanism_under_test",
                            "supporting_evidence_ids",
                            "required_execution_mode",
                            "required_artifacts_status",
                            "validation_gate_results",
                            "primary_metric_feedback",
                            "route_drift_status",
                            "next_decision",
                        ],
                        "adherence_checks": [
                            "The selected route matches an evidence-linked route_id or is labeled as a free-route alternative.",
                            "The next decision cites primary-metric feedback and validation-gate status.",
                        ],
                        "drift_conditions": [
                            "The route optimizes an auxiliary metric while primary-metric feedback is neutral, worse, invalid, or absent.",
                            "The mechanism or success criterion changes without a new route label.",
                        ],
                        "correction_actions": [
                            "Diagnose once, then refine only if primary-metric feedback supports the same mechanism.",
                            "Mark unlabeled route drift as downgraded for EGAB-effect claims.",
                        ],
                    },
                    "source_requirements": [
                        {
                            "requirement_id": "src_benchmark_contract",
                            "role": "benchmark_contract",
                            "required_before_downstream": True,
                            "acceptable_source_kinds": ["official_docs", "local_artifact"],
                            "query_seed": "public benchmark metric output format validation split",
                            "evidence_to_extract": ["metric name and direction", "output format"],
                            "contamination_guard": "Do not use hidden labels or post-run endpoint scores.",
                        }
                    ],
                    "validation_gates": [
                        {
                            "gate_id": "gate_output_contract",
                            "question": "Does the candidate produce the exact output artifact expected by the evaluator?",
                            "pass_condition": "Parser check passes before scoring.",
                            "fail_action": "Repair output contract before endpoint scoring.",
                        }
                    ],
                    "pivot_triggers": [
                        {
                            "trigger_id": "pivot_equal_budget_no_gain",
                            "condition": "Comparable validation is neutral or worse.",
                            "action": "Diagnose once, then pivot.",
                        }
                    ],
                    "action_templates": [
                        {
                            "template_id": "template_first_round_diagnostic",
                            "scope": "all_routes",
                            "steps": ["Lock contract, test one mechanism, validate, then pivot or refine."],
                            "validation_gate_ids": ["gate_output_contract"],
                            "pivot_trigger_ids": ["pivot_equal_budget_no_gain"],
                        }
                    ],
                },
                "route_clusters": [
                    {
                        "route_id": "route_benchmark_structure",
                        "family": "benchmark_structure",
                        "label": "Benchmark-visible structure route",
                        "description": "Exploit public task structure without hidden labels.",
                        "supporting_evidence_ids": ["E_PUBLIC"],
                    }
                ],
                "pivot_rules": ["Pivot if public-structure route produces invalid output."],
                "claim_boundaries": ["Evidence supports route priority only, not endpoint superiority."],
                "known_failure_modes": [
                    {
                        "mode_id": "FM_OUTPUT_CONTRACT_MISMATCH",
                        "mode": "Output contract mismatch",
                        "route_family": "all_routes",
                        "evidence_ids": ["E_PUBLIC"],
                        "detection_hint": "Candidate output differs from evaluator expectations.",
                        "mitigation": "Run a parser/schema check before scoring.",
                    }
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (root / "source_docs").mkdir()
    (root / "source_docs" / "benchmark.md").write_text(
        "# Benchmark Public Notes\n\nPublic metric and baseline implementation details.\n",
        encoding="utf-8",
    )


def test_resource_prior_package_builds_queryable_frozen_index(tmp_path: Path) -> None:
    source = tmp_path / "source"
    write_source_task(source)

    completed = run_cli("resource-prior-package", str(source), "--overwrite")

    payload = json.loads(completed.stdout)
    assert completed.returncode == 0, payload
    assert payload["status"] == "ok"
    package = source / "resource_prior"
    assert (package / "resource_manifest.json").is_file()
    assert (package / "resource_index.sqlite").is_file()
    assert (package / "query_resource_index.py").is_file()
    assert (package / "execution_contracts.json").is_file()
    assert (package / "resource_prior_facts.json").is_file()
    assert (package / "resource_prior_facts.md").is_file()
    assert (package / "resource_prior_playbook.json").is_file()
    assert (package / "resource_prior_playbook.md").is_file()
    manifest = json.loads((package / "resource_manifest.json").read_text(encoding="utf-8"))
    assert manifest["mode"] == "resource-prior"
    assert manifest["pre_run_only"] is True
    assert manifest["runtime_refresh_allowed"] is False
    assert manifest["route_portfolio"][0]["family"] == "benchmark_structure"
    contracts = json.loads((package / "execution_contracts.json").read_text(encoding="utf-8"))
    assert contracts["contract_version"] == "egab.execution_contract_bundle.v1"
    playbook = json.loads((package / "resource_prior_playbook.json").read_text(encoding="utf-8"))
    assert playbook["contract_version"] == "egab.resource_prior_playbook.v1"
    assert playbook["pre_run_only"] is True
    assert playbook["metric_priority_policy"]["contract_version"] == "egab.metric_priority_policy.v1"
    assert playbook["trajectory_control"]["contract_version"] == "egab.trajectory_control.v1"
    assert any("facts --type output_contract" in item["command"] for item in playbook["query_plan"])
    assert playbook["startup_sequence"]
    assert playbook["round_loop"]
    packaged_brief = (package / "EGAB_AGENT_BRIEF.md").read_text(encoding="utf-8")
    assert "## Runtime Control Appendix" in packaged_brief
    assert "Primary metric: accuracy" in packaged_brief
    assert "Trajectory Control" in packaged_brief

    query = subprocess.run(
        [sys.executable, str(package / "query_resource_index.py"), "routes"],
        cwd=package,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert query.returncode == 0, query.stderr
    rows = json.loads(query.stdout)
    assert rows[0]["route_family"] == "benchmark_structure"

    failure_query = subprocess.run(
        [sys.executable, str(package / "query_resource_index.py"), "failures", "--limit", "20"],
        cwd=package,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert failure_query.returncode == 0, failure_query.stderr
    failure_rows = json.loads(failure_query.stdout)
    resource_types = {row["resource_type"] for row in failure_rows}
    assert "failure_mode" in resource_types
    assert "validation_gate" in resource_types
    assert "action_template" in resource_types
    assert "metric_priority_policy" in resource_types
    assert "trajectory_control" in resource_types

    source_query = subprocess.run(
        [sys.executable, str(package / "query_resource_index.py"), "sources", "--limit", "20"],
        cwd=package,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert source_query.returncode == 0, source_query.stderr
    source_rows = json.loads(source_query.stdout)
    assert any(row["resource_type"] == "source_requirement" for row in source_rows)

    playbook_query = subprocess.run(
        [sys.executable, str(package / "query_resource_index.py"), "search", "startup_protocol", "--limit", "20"],
        cwd=package,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert playbook_query.returncode == 0, playbook_query.stderr
    playbook_rows = json.loads(playbook_query.stdout)
    assert any(row["resource_type"] == "resource_prior_playbook" for row in playbook_rows)


def test_resource_prior_package_preserves_task_execution_contracts(tmp_path: Path) -> None:
    source = tmp_path / "source"
    write_source_task(source)
    (source / "source_docs" / "who_when_contract.md").write_text(
        "\n".join(
            [
                "# Public Task Contract",
                "",
                "Visible history must be rendered with 0-based step indices: Step {idx} | {name}: message.",
                "Preserve the `role` and `name` fields for every visible history message; do not collapse `name` into `role`.",
                "Prediction output fields are `current_step` and `current_agent`.",
                "The selected agent must come from the same visible step as `current_step`.",
                "",
                "Valid step-agent pairs:",
                "Step 0 | Excel_Expert: inspected the spreadsheet.",
                "Step 1 | Plot_Expert: made the chart.",
                "",
            ]
        ),
        encoding="utf-8",
    )

    completed = run_cli("resource-prior-package", str(source), "--overwrite")

    payload = json.loads(completed.stdout)
    assert completed.returncode == 0, payload
    package = source / "resource_prior"
    task_contract = json.loads((package / "task_execution_contract.json").read_text(encoding="utf-8"))
    assert task_contract["contract_version"] == "egab.task_execution_contract.v1"
    assert task_contract["status"] == "ok"
    assert any(row["basis"] == "0-based" for row in task_contract["indexing_contracts"])
    preserved_fields = {
        field
        for row in task_contract["field_preservation_contracts"]
        for field in row["required_fields"]
    }
    assert {"role", "name"}.issubset(preserved_fields)
    assert task_contract["valid_value_contracts"]

    packaged_brief = (package / "EGAB_AGENT_BRIEF.md").read_text(encoding="utf-8")
    assert "Task Execution Contract Appendix" in packaged_brief
    assert "0-based" in packaged_brief
    assert "`role`" in packaged_brief
    assert "`name`" in packaged_brief
    assert "Valid step-agent pairs" in packaged_brief

    query = subprocess.run(
        [sys.executable, str(package / "query_resource_index.py"), "search", "task_execution_contract", "--limit", "20"],
        cwd=package,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert query.returncode == 0, query.stderr
    rows = json.loads(query.stdout)
    resource_types = {row["resource_type"] for row in rows}
    assert "task_execution_contract" in resource_types
    assert "indexing_contract" in resource_types
    assert "field_preservation_contract" in resource_types


def test_extract_resource_prior_facts_feeds_package_index(tmp_path: Path) -> None:
    source = tmp_path / "source"
    write_source_task(source)
    public_assets = source / "public_assets"
    public_assets.mkdir()
    (public_assets / "sample_submission.csv").write_text(
        "case_id,prediction\n1,A\n",
        encoding="utf-8",
    )

    extracted = run_cli("extract-resource-prior-facts", str(source), "--overwrite")

    payload = json.loads(extracted.stdout)
    assert extracted.returncode == 0, payload
    assert payload["status"] == "ok"
    facts_path = source / "resource_prior_facts.json"
    assert facts_path.is_file()
    facts = json.loads(facts_path.read_text(encoding="utf-8"))
    assert facts["contract_version"] == "egab.resource_prior_facts.v1"
    fact_types = {row["fact_type"] for row in facts["facts"]}
    assert "metric_contract" in fact_types
    assert "output_contract" in fact_types

    built = run_cli("resource-prior-package", str(source), "--overwrite")
    assert built.returncode == 0, built.stdout
    package = source / "resource_prior"
    query = subprocess.run(
        [sys.executable, str(package / "query_resource_index.py"), "facts", "--limit", "20"],
        cwd=package,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert query.returncode == 0, query.stderr
    rows = json.loads(query.stdout)
    assert any(row["resource_type"] == "source_fact" for row in rows)
    assert any("prediction" in row["summary"].lower() for row in rows)

    typed_query = subprocess.run(
        [sys.executable, str(package / "query_resource_index.py"), "facts", "--type", "output_contract", "--limit", "20"],
        cwd=package,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert typed_query.returncode == 0, typed_query.stderr
    typed_rows = json.loads(typed_query.stdout)
    assert typed_rows
    assert all("output_contract" in row["content"] for row in typed_rows)


def test_resolve_resource_prior_sources_from_source_requirements(tmp_path: Path) -> None:
    source = tmp_path / "source"
    write_source_task(source)
    public_assets = source / "public_assets"
    public_assets.mkdir()
    (public_assets / "sample_submission.csv").write_text(
        "case_id,prediction\n1,A\n",
        encoding="utf-8",
    )
    retrieval_dir = source / "retrieval"
    retrieval_dir.mkdir()
    (retrieval_dir / "raw_results.jsonl").write_text(
        json.dumps(
            {
                "title": "Public benchmark starter code and output schema",
                "url": "https://example.org/starter-code",
                "abstract": "Starter code documents baseline command, submission output schema, metric, and validation split.",
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    resolved = run_cli("resolve-resource-prior-sources", str(source), "--overwrite")

    payload = json.loads(resolved.stdout)
    assert resolved.returncode == 0, payload
    assert payload["status"] == "ok"
    spec_path = source / "resource_prior_sources.json"
    report_path = source / "resource_prior_source_resolution.json"
    assert spec_path.is_file()
    assert report_path.is_file()
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    assert spec["contract_version"] == "egab.resource_prior_source_spec.v1"
    assert spec["sources"]
    assert any(row["requirement_id"] == "src_benchmark_contract" for row in spec["sources"])
    assert any(row["kind"] == "local_path" for row in spec["sources"])
    assert any(row["kind"] == "url" for row in spec["sources"])
    local_only = {**spec, "sources": [row for row in spec["sources"] if row["kind"] == "local_path"]}
    spec_path.write_text(json.dumps(local_only, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    collected = run_cli("collect-resource-prior-sources", str(source), "--overwrite")

    collected_payload = json.loads(collected.stdout)
    assert collected.returncode == 0, collected_payload
    collected_sources = collected_payload["sources"]
    assert any(item.get("requirement_id") == "src_benchmark_contract" for item in collected_sources)
    assert any(item.get("evidence_to_extract") for item in collected_sources)


def test_resource_source_resolution_quality_accepts_resolved_required_sources(tmp_path: Path) -> None:
    source = tmp_path / "source"
    write_source_task(source)
    public_assets = source / "public_assets"
    public_assets.mkdir()
    (public_assets / "sample_submission.csv").write_text(
        "case_id,prediction\n1,A\n",
        encoding="utf-8",
    )

    resolved = run_cli("resolve-resource-prior-sources", str(source), "--overwrite")
    assert resolved.returncode == 0, resolved.stdout

    quality = run_cli("evaluate-resource-source-resolution", str(source))

    payload = json.loads(quality.stdout)
    assert quality.returncode == 0, payload
    assert payload["status"] == "ok"
    assert payload["checks"]["required_requirements_covered"] is True
    assert payload["checks"]["no_unresolved_required_requirements"] is True
    assert payload["covered_requirement_ids"] == ["src_benchmark_contract"]


def test_resource_source_resolution_quality_rejects_unresolved_required_source(tmp_path: Path) -> None:
    source = tmp_path / "source"
    write_source_task(source)
    (source / "resource_prior_sources.json").write_text(
        json.dumps(
            {
                "contract_version": "egab.resource_prior_source_spec.v1",
                "pre_run_only": True,
                "runtime_refresh_allowed": False,
                "sources": [],
                "unresolved_requirements": [
                    {
                        "requirement_id": "src_benchmark_contract",
                        "role": "benchmark_contract",
                        "required_before_downstream": True,
                    }
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (source / "resource_prior_source_resolution.json").write_text(
        json.dumps(
            {
                "contract_version": "egab.resource_prior_source_resolution.v1",
                "status": "needs_sources",
                "unresolved_requirements": [
                    {
                        "requirement_id": "src_benchmark_contract",
                        "role": "benchmark_contract",
                        "required_before_downstream": True,
                    }
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    quality = run_cli("evaluate-resource-source-resolution", str(source))

    payload = json.loads(quality.stdout)
    assert quality.returncode == 1
    assert payload["status"] == "failed"
    assert payload["checks"]["required_requirements_covered"] is False
    assert payload["checks"]["no_unresolved_required_requirements"] is False
    assert "src_benchmark_contract" in payload["required_missing_requirement_ids"]


def test_collect_resource_prior_sources_feeds_package_index(tmp_path: Path) -> None:
    source = tmp_path / "source"
    write_source_task(source)
    public_assets = source / "public_assets"
    public_assets.mkdir()
    (public_assets / "baseline.csv").write_text(
        "case_id,public_signal\n1,benchmark-visible-pattern\n",
        encoding="utf-8",
    )
    (source / "resource_prior_sources.json").write_text(
        json.dumps(
            {
                "sources": [
                    {
                        "kind": "local_path",
                        "source_id": "public-baseline-csv",
                        "path": "public_assets/baseline.csv",
                        "role": "public_database",
                        "requirement_id": "src_benchmark_contract",
                        "evidence_to_extract": ["metric name and direction", "output format"],
                        "contamination_guard": "Do not use hidden labels or post-run endpoint scores.",
                        "allowed_use": "pre-run implementation planning",
                    }
                ]
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    collected = run_cli("collect-resource-prior-sources", str(source), "--overwrite")

    collected_payload = json.loads(collected.stdout)
    assert collected.returncode == 0, collected_payload
    assert collected_payload["status"] == "ok"
    assert collected_payload["collected_count"] == 1
    assert (source / "resource_prior_download_manifest.json").is_file()
    stored = Path(collected_payload["sources"][0]["stored_path"])
    assert stored.is_file()

    built = run_cli("resource-prior-package", str(source), "--overwrite")
    assert built.returncode == 0, built.stdout
    package = source / "resource_prior"
    assert (package / "resource_prior_download_manifest.json").is_file()
    query = subprocess.run(
        [sys.executable, str(package / "query_resource_index.py"), "search", "public-baseline-csv"],
        cwd=package,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert query.returncode == 0, query.stderr
    rows = json.loads(query.stdout)
    assert any(row["resource_type"] == "downloaded_source" for row in rows)

    quality = run_cli(
        "evaluate-resource-prior-quality",
        str(source),
        "--require-downloaded-source",
    )
    quality_payload = json.loads(quality.stdout)
    assert quality.returncode == 0, quality_payload
    assert quality_payload["status"] == "ok"
    assert quality_payload["checks"]["downloaded_source_present"] is True
    assert quality_payload["checks"]["source_requirement_content_fact_coverage"] is True
    assert quality_payload["checks"]["playbook_contract"] is True
    assert quality_payload["checks"]["playbook_indexed"] is True
    assert quality_payload["checks"]["metric_priority_policy_present"] is True
    assert quality_payload["checks"]["trajectory_control_present"] is True
    assert quality_payload["checks"]["playbook_metric_priority_present"] is True
    assert quality_payload["checks"]["playbook_trajectory_control_present"] is True
    assert quality_payload["content_covered_requirement_ids"] == ["src_benchmark_contract"]
    assert quality_payload["resource_types"]["downloaded_source"] == 1
    facts_md = (source / "resource_prior" / "resource_prior_facts.md").read_text(encoding="utf-8")
    assert "Requirement Coverage" in facts_md
    assert "`src_benchmark_contract`" in facts_md

    requirement_query = subprocess.run(
        [
            sys.executable,
            str(package / "query_resource_index.py"),
            "facts",
            "--requirement-id",
            "src_benchmark_contract",
            "--limit",
            "20",
        ],
        cwd=package,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert requirement_query.returncode == 0, requirement_query.stderr
    requirement_rows = json.loads(requirement_query.stdout)
    assert requirement_rows
    assert all("src_benchmark_contract" in row["content"] for row in requirement_rows)


def test_resource_prior_quality_rejects_policy_only_requirement_coverage(tmp_path: Path) -> None:
    source = tmp_path / "source"
    write_source_task(source)
    for path in (source / "source_docs").glob("*"):
        path.unlink()
    (source / "source_docs").rmdir()

    built = run_cli("resource-prior-package", str(source), "--overwrite")
    assert built.returncode == 0, built.stdout

    quality = run_cli("evaluate-resource-prior-quality", str(source))

    payload = json.loads(quality.stdout)
    assert quality.returncode == 1
    assert payload["status"] == "failed"
    assert payload["checks"]["source_requirement_fact_coverage"] is True
    assert payload["checks"]["source_requirement_content_fact_coverage"] is False
    assert payload["covered_requirement_ids"] == ["src_benchmark_contract"]
    assert payload["content_covered_requirement_ids"] == []
    assert payload["content_missing_requirement_ids"] == ["src_benchmark_contract"]


def test_resource_prior_quality_requires_downloaded_source_when_requested(tmp_path: Path) -> None:
    source = tmp_path / "source"
    write_source_task(source)
    built = run_cli("resource-prior-package", str(source), "--overwrite")
    assert built.returncode == 0, built.stdout

    quality = run_cli(
        "evaluate-resource-prior-quality",
        str(source),
        "--require-downloaded-source",
    )

    payload = json.loads(quality.stdout)
    assert quality.returncode == 1
    assert payload["status"] == "failed"
    assert payload["checks"]["downloaded_source_present"] is False
    assert "--require-downloaded-source set" in "; ".join(payload["errors"])


def test_materialize_resource_prior_package_passes_audit(tmp_path: Path) -> None:
    source = tmp_path / "source"
    package = tmp_path / "downstream_package"
    write_source_task(source)
    built = run_cli("resource-prior-package", str(source), "--overwrite")
    assert built.returncode == 0, built.stdout

    completed = run_cli(
        "materialize-downstream-package",
        str(package),
        "--source-task-root",
        str(source),
        "--mode",
        "resource-prior",
        "--overwrite-mounted-artifacts",
    )

    payload = json.loads(completed.stdout)
    assert completed.returncode == 0, payload
    assert payload["status"] == "ok"
    assert (package / "EGAB_AGENT_BRIEF.md").is_file()
    assert (package / "resource_index.sqlite").is_file()
    assert (package / "execution_contracts.json").is_file()
    assert (package / "resource_prior_playbook.md").is_file()
    assert (package / "egab_mount_manifest.json").is_file()
    manifest = json.loads((package / "egab_mount_manifest.json").read_text(encoding="utf-8"))
    assert manifest["mode"] == "resource-prior"
    assert "resource_index.sqlite" in manifest["mount_files"]
    assert "execution_contracts.json" in manifest["mount_files"]
    assert "resource_prior_playbook.md" in manifest["mount_files"]
    assert manifest["required_first_read"] == ["resource_prior_playbook.md", "RESOURCE_PRIOR_GUIDE.md"]
    assert "read resource_prior_playbook.md" in manifest["startup_instruction"]


def test_materialize_resource_prior_rejects_hash_mismatch(tmp_path: Path) -> None:
    source = tmp_path / "source"
    package = tmp_path / "downstream_package"
    write_source_task(source)
    built = run_cli("resource-prior-package", str(source), "--overwrite")
    assert built.returncode == 0, built.stdout
    with (source / "resource_prior" / "resource_index.jsonl").open("a", encoding="utf-8") as handle:
        handle.write('{"resource_id": "tampered"}\n')

    completed = run_cli(
        "materialize-downstream-package",
        str(package),
        "--source-task-root",
        str(source),
        "--mode",
        "resource-prior",
        "--overwrite-mounted-artifacts",
    )

    payload = json.loads(completed.stdout)
    assert completed.returncode == 1
    assert payload["status"] == "failed"
    assert any("hash mismatch for resource_index.jsonl" in error for error in payload["audit"]["errors"])


def test_artifact_contract_accepts_resource_prior_arm(tmp_path: Path) -> None:
    source = tmp_path / "source"
    write_source_task(source)
    built = run_cli("resource-prior-package", str(source), "--overwrite")
    assert built.returncode == 0, built.stdout
    arm_root = tmp_path / "arm_artifacts" / "EGAB_RESOURCE_PRIOR"
    arm_root.mkdir(parents=True)
    for path in (source / "resource_prior").iterdir():
        if path.is_file():
            target = arm_root / path.name
            target.write_bytes(path.read_bytes())

    completed = run_cli("artifact-contract", str(tmp_path))

    payload = json.loads(completed.stdout)
    assert completed.returncode == 0, payload
    assert payload["status"] == "ok"
    assert payload["checked_arms"] == ["EGAB_RESOURCE_PRIOR"]
