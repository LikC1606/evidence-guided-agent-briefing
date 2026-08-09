from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from scripts.prior_protocol import (
    BUNDLE_VERSION,
    CARD_VERSION,
    build_free_text_manifest,
    build_manifest,
    build_native_manifest,
    render_free_text_prior,
    render_prior,
    sha256_file,
    sha256_payload,
    source_fingerprint,
    write_json,
)


ROOT = Path(__file__).resolve().parents[1]
ARMS = ["NATIVE", "FREE_TEXT", "STRUCTURED_PRIOR"]


def make_bundle(task_root: Path, task_id: str) -> dict[str, Any]:
    snapshot = task_root / "source_snapshots" / "S001.txt"
    snapshot.parent.mkdir(parents=True, exist_ok=True)
    passage = f"A matched intervention can distinguish the mechanism for {task_id}."
    snapshot.write_text(passage + "\n", encoding="utf-8")
    source = {
        "source_id": "S001",
        "title": "Frozen synthetic mechanism source",
        "locator": "https://example.test/frozen-mechanism",
        "snapshot_path": "source_snapshots/S001.txt",
        "snapshot_hash": sha256_file(snapshot),
        "snapshot_kind": "content",
        "spans": [passage],
    }

    def card(index: int) -> dict[str, Any]:
        return {
            "contract_version": CARD_VERSION,
            "card_id": f"E{index:03d}",
            "source_ids": ["S001"],
            "role": f"Mechanism factor {index}",
            "claim": f"Factor {index} produces a stable directional response.",
            "rival": f"Factor {index} is null under the matched intervention.",
            "test": {
                "design": f"Run matched contrast {index}",
                "cost": 2,
                "expected_observation": "A repeatable directional difference",
            },
            "applicability": ["The factor is independently adjustable"],
            "falsification": ["A repeated valid matched null"],
            "abstain_if": ["The factor is absent"],
            "provenance": {
                "source_spans": [passage],
                "source_fingerprint": source_fingerprint([source]),
                "review_status": "human_reviewed",
                "reviewer_type": "human",
            },
            "priority": {"decision_relevance": 0.9 - index * 0.1, "criticality": "important"},
            "transfer": {
                "source_reliability": "high",
                "task_fit": "moderate",
                "transfer_uncertainty": "moderate",
            },
            "state": "unresolved",
            "evidence_count": 0,
            "contradiction_count": 0,
        }

    return {
        "contract_version": BUNDLE_VERSION,
        "task_id": task_id,
        "prior_version": "confirmatory-v1",
        "objective": "Resolve matched distinctions under a fixed measurement budget.",
        "runtime": {
            "required_reads": ["program.md", "feedback.json"],
            "budget": 8,
            "budget_unit": "measurements",
            "finalization_rule": "Submit after the final scheduled measurement.",
        },
        "sources": [source],
        "cards": [card(index) for index in range(1, 4)],
        "review": {"status": "human_reviewed", "reviewer_type": "human"},
        "abstention": {"active": False, "reason": ""},
    }


def freeze_task(root: Path, index: int) -> dict[str, Any]:
    task_id = f"task-{index}"
    task_root = root / "tasks" / task_id
    bundle = make_bundle(task_root, task_id)
    workspace = task_root / "workspace"
    workspace.mkdir()
    (workspace / "program.md").write_text(
        f"Run the frozen measurement program for {task_id}.\n", encoding="utf-8"
    )
    bundle_path = task_root / "prior_cards.json"
    task_contract = task_root / "task_context.json"
    write_json(bundle_path, bundle)
    write_json(task_contract, {"task_id": task_id, "action_space": "all legal measurements"})
    structured = render_prior(bundle)
    prose = render_free_text_prior(bundle)
    structured_path = task_root / "AGENTS.md"
    prose_path = task_root / "free_text_prior.md"
    structured_path.write_text(structured, encoding="utf-8")
    prose_path.write_text(prose, encoding="utf-8")
    structured_manifest = task_root / "prior_manifest.json"
    prose_manifest = task_root / "free_text_manifest.json"
    native_manifest = task_root / "native_manifest.json"
    write_json(structured_manifest, build_manifest(bundle, task_contract, structured))
    write_json(prose_manifest, build_free_text_manifest(bundle, task_contract, prose, structured))
    write_json(native_manifest, build_native_manifest(bundle, task_contract))
    family = f"family-{(index - 1) % 3 + 1}"
    return {
        "task_id": task_id,
        "task_family": family,
        "cohort_catalog_key": sha256_payload({"candidate": task_id}),
        "cohort_identity_hash": sha256_payload({"identity": task_id}),
        "eligibility_rationale": "Selected from frozen task mechanics before treatment outcomes exist.",
        "outcome_blind": True,
        "workspace_root": workspace.relative_to(root).as_posix(),
        "budget": {"value": 8, "unit": "measurements"},
        "artifacts": {
            "task_contract": task_contract.relative_to(root).as_posix(),
            "prior_bundle": bundle_path.relative_to(root).as_posix(),
            "structured_prior": structured_path.relative_to(root).as_posix(),
            "structured_manifest": structured_manifest.relative_to(root).as_posix(),
            "free_text_prior": prose_path.relative_to(root).as_posix(),
            "free_text_manifest": prose_manifest.relative_to(root).as_posix(),
            "native_manifest": native_manifest.relative_to(root).as_posix(),
        },
        "endpoint": {
            "name": "benchmark_score",
            "unit": "score",
            "direction": "max",
            "practical_effect": 0.1,
            "harm_threshold": 0.05,
            "evaluator": {"id": "frozen-evaluator-v1", "path": "execution/evaluator.py"},
            "parser": {"id": "frozen-parser-v1", "path": "execution/parser.py"},
        },
    }


def build_repository(
    root: Path,
    *,
    task_count: int = 6,
    dirty: bool = False,
    stale_cohort: bool = False,
) -> Path:
    execution = root / "execution"
    analysis = root / "analysis"
    execution.mkdir(parents=True)
    analysis.mkdir(parents=True)
    (root / "protocol.md").write_text("# Frozen confirmatory protocol\n", encoding="utf-8")
    (execution / "prompt.md").write_text("Use the frozen task contract.\n", encoding="utf-8")
    (execution / "tools.json").write_text('{"tools": ["measure"]}\n', encoding="utf-8")
    (execution / "launcher.py").write_text("print('frozen launcher')\n", encoding="utf-8")
    (execution / "evaluator.py").write_text("def evaluate(value): return value\n", encoding="utf-8")
    (execution / "parser.py").write_text("def parse(value): return float(value)\n", encoding="utf-8")
    (analysis / "task-selection.md").write_text(
        "Select by pre-run mechanics and resource feasibility.\n", encoding="utf-8"
    )
    (analysis / "annotation-rubric.md").write_text("Map matched contrasts without arm labels.\n", encoding="utf-8")
    (analysis / "exclusion-rules.md").write_text("Exclude only frozen contamination failures.\n", encoding="utf-8")
    write_json(
        analysis / "power-plan.json",
        {
            "contract_version": "egab.prior_power_plan.v1",
            "status": "ok",
            "design": {
                "alpha_two_sided": 0.05,
                "practical_effect": 0.1,
                "harm_threshold": 0.05,
            },
            "recommendation": {"recommended_pairs": 54, "minimum_tasks": 6},
            "warnings": [],
        },
    )
    write_json(
        analysis / "pilot-gate.json",
        {
            "contract_version": "egab.prior_go_no_go.v1",
            "status": "ok",
            "stage": "pilot",
            "recommendation": "GO",
            "parameters": {
                "practical_effect": 0.1,
                "harm_threshold": 0.05,
                "alpha": 0.05,
                "minimum_families": 3,
            },
            "gates": [
                {"name": "contract_gate", "status": "pass", "reasons": []},
                {"name": "development_gate", "status": "pass", "reasons": []},
                {"name": "pilot_gate", "status": "pass", "reasons": []},
            ],
        },
    )
    tasks = [freeze_task(root, index) for index in range(1, task_count + 1)]
    task_catalog = analysis / "task-catalog.json"
    task_selection = analysis / "task-selection.json"
    task_cohort = analysis / "task-cohort.json"
    write_json(
        task_catalog,
        {
            "contract_version": "egab.task_catalog.v1",
            "tasks": [
                {"task_id": task["task_id"], "task_family": task["task_family"]}
                for task in tasks
            ],
        },
    )
    write_json(
        task_selection,
        {
            "contract_version": "egab.prior_task_cohort_spec.v1",
            "cohort_id": "synthetic-confirmatory-cohort",
        },
    )
    cohort_tasks = tasks[:-1] if stale_cohort else tasks
    cohort_payload = {
        "contract_version": "egab.prior_task_cohort.v1",
        "status": "ready",
        "launch_eligible": True,
        "cohort_id": "synthetic-confirmatory-cohort",
        "source_spec_hash": sha256_file(task_selection),
        "source_catalog_hash": sha256_file(task_catalog),
        "counts": {"selected_task_count": len(cohort_tasks)},
        "selected": [
            {
                "task_id": task["task_id"],
                "task_family": task["task_family"],
                "catalog_key": task["cohort_catalog_key"],
                "identity_hash": task["cohort_identity_hash"],
            }
            for task in cohort_tasks
        ],
    }
    cohort_payload["cohort_hash"] = sha256_payload(cohort_payload)
    write_json(task_cohort, cohort_payload)
    spec = {
        "contract_version": "egab.prior_confirmatory_spec.v1",
        "study_id": "synthetic-confirmatory-v1",
        "stage": "confirmatory",
        "repository": {"root": "."},
        "protocol": "protocol.md",
        "arms": ARMS,
        "primary_estimand": "STRUCTURED_PRIOR - FREE_TEXT on pre-registered DRIY@h",
        "randomization_seed": "frozen-randomization-v1",
        "seeds": [str(seed) for seed in range(1, 10)],
        "execution": {
            "agent_id": "synthetic-agent",
            "agent_version": "v1",
            "model_id": "synthetic-model-v1",
            "backend_id": "synthetic-backend-v1",
            "reasoning_setting": "fixed",
            "prompt": "execution/prompt.md",
            "tool_config": "execution/tools.json",
            "launcher": "execution/launcher.py",
            "retry_policy": "one retry for infrastructure failure only",
            "resource_budget": {
                "wall_clock_seconds": 3600,
                "token_budget": 100000,
                "api_cost_limit": 100,
                "gpu_hours_limit": 10,
            },
        },
        "analysis": {
            "task_catalog": "analysis/task-catalog.json",
            "task_cohort": "analysis/task-cohort.json",
            "power_plan": "analysis/power-plan.json",
            "pilot_gate": "analysis/pilot-gate.json",
            "task_selection_rules": "analysis/task-selection.json",
            "annotation_rubric": "analysis/annotation-rubric.md",
            "exclusion_rules": "analysis/exclusion-rules.md",
            "primary_horizon_fraction": 0.5,
            "alpha": 0.05,
            "minimum_families": 3,
            "max_visible_word_delta": 0.15,
            "minimum_review_status": "human_reviewed",
        },
        "tasks": tasks,
    }
    spec_path = root / "freeze-spec.json"
    write_json(spec_path, spec)
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=Freeze Test",
            "-c",
            "user.email=freeze@example.test",
            "commit",
            "-qm",
            "freeze inputs",
        ],
        cwd=root,
        check=True,
    )
    if dirty:
        (execution / "prompt.md").write_text("Changed after the freeze commit.\n", encoding="utf-8")
    return spec_path


def run_freeze(spec: Path, output: Path, *extra: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            str(ROOT / "egab.py"),
            "prior-freeze",
            str(spec),
            "--output",
            str(output),
            *extra,
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )


def validate_artifact(payload: dict[str, Any]) -> None:
    schema = json.loads((ROOT / "schemas" / "prior_confirmatory_freeze.schema.json").read_text())
    Draft202012Validator(schema).validate(payload)


def test_confirmatory_freeze_binds_inputs_and_builds_deterministic_schedule(tmp_path: Path) -> None:
    spec = build_repository(tmp_path)
    first_output = tmp_path / "freeze-a.json"
    second_output = tmp_path / "freeze-b.json"

    first = run_freeze(spec, first_output)
    second = run_freeze(spec, second_output)

    assert first.returncode == 0, first.stderr or first.stdout
    assert second.returncode == 0, second.stderr or second.stdout
    first_payload = json.loads(first_output.read_text(encoding="utf-8"))
    second_payload = json.loads(second_output.read_text(encoding="utf-8"))
    validate_artifact(first_payload)
    assert first_payload == second_payload
    assert first_payload["status"] == "ready"
    assert first_payload["launch_authorized"] is True
    assert first_payload["repository"]["tracked_clean"] is True
    assert first_payload["counts"] == {
        "task_count": 6,
        "task_family_count": 3,
        "seed_count": 9,
        "matched_pair_count": 54,
        "run_count": 162,
    }
    assert len(first_payload["schedule"]) == 54
    assert all(set(row["arm_order"]) == set(ARMS) for row in first_payload["schedule"])
    assert first_output.with_suffix(".md").is_file()


def test_confirmatory_freeze_blocks_underpowered_task_set(tmp_path: Path) -> None:
    spec = build_repository(tmp_path, task_count=3)
    output = tmp_path / "freeze.json"

    result = run_freeze(spec, output, "--report-only")

    assert result.returncode == 0, result.stderr or result.stdout
    payload = json.loads(output.read_text(encoding="utf-8"))
    validate_artifact(payload)
    assert payload["status"] == "blocked"
    assert payload["launch_authorized"] is False
    assert any("power_target" in blocker for blocker in payload["blockers"])


def test_confirmatory_freeze_blocks_dirty_tracked_inputs(tmp_path: Path) -> None:
    spec = build_repository(tmp_path, dirty=True)
    output = tmp_path / "freeze.json"

    result = run_freeze(spec, output, "--report-only")

    assert result.returncode == 0, result.stderr or result.stdout
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["status"] == "blocked"
    assert any("tracked_worktree" in blocker for blocker in payload["blockers"])


def test_confirmatory_freeze_rejects_nonprimary_arm_contract(tmp_path: Path) -> None:
    spec_path = build_repository(tmp_path)
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    spec["arms"] = ["NATIVE", "STRUCTURED_PRIOR"]
    write_json(spec_path, spec)
    output = tmp_path / "freeze.json"

    result = run_freeze(spec_path, output)

    assert result.returncode == 1
    assert "spec.arms must equal" in result.stdout
    assert not output.exists()


def test_confirmatory_freeze_blocks_stale_task_cohort(tmp_path: Path) -> None:
    spec = build_repository(tmp_path, stale_cohort=True)
    output = tmp_path / "freeze.json"

    result = run_freeze(spec, output, "--report-only")

    assert result.returncode == 0, result.stderr or result.stdout
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["status"] == "blocked"
    assert any("task_cohort_contract" in blocker for blocker in payload["blockers"])
