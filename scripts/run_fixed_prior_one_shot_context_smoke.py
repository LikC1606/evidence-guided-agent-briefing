#!/usr/bin/env python3
"""Run an uncounted three-round smoke for one-shot EGAB context delivery."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.run_fixed_prior_campaign import (
    FixedPriorCampaignResources,
    FixedPriorCell,
    fixed_startup_seed,
    run_fixed_cell,
)
from scripts.task_prior_contracts import atomic_write_json


ROUNDS = 3
ARM = "LITERATURE_PRIOR"
FRAMEWORK = "autoresearch"
MODEL = "gpt-5.6-terra"
REASONING_EFFORT = "medium"
DS_ROOT = Path(r"D:\My work\DeepScientist-current")


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _cell(contract: dict[str, Any]) -> FixedPriorCell:
    return FixedPriorCell(
        cell_id=str(contract["cell_id"]),
        task_id=str(contract["task_id"]),
        framework=FRAMEWORK,
        arm=ARM,
        seed=int(contract["replicate_id"]),
        rounds=ROUNDS,
        phase="smoke",
        allowed_edit_surface=("method.py",),
        metric_key=str(contract["metric_key"]),
        baseline_metric=float(contract["baseline_metric"]),
        evaluator_sha256=str(contract["evaluator_sha256"]),
        counted=False,
        model=MODEL,
        reasoning_effort=REASONING_EFFORT,
    )


def prepare(
    *, source_root: Path, output_root: Path, task_id: str, replicate_id: int
) -> dict[str, Any]:
    source = source_root.expanduser().resolve()
    output = output_root.expanduser().resolve()
    if output.exists():
        raise FileExistsError(output)
    source_contract_path = source / "PILOT_CONTRACT.json"
    source_contract = _load(source_contract_path)
    if task_id not in source_contract.get("task_ids", []):
        raise ValueError(f"task is absent from source pilot: {task_id}")
    source_workspace = source / "tasks" / task_id / "workspace_seed"
    source_arm = source / "arms" / task_id / ARM
    shutil.copytree(source_workspace, output / "workspace_seed")
    shutil.copytree(source_arm, output / "arm")
    task_contract_path = output / "workspace_seed" / "task_contract.json"
    task_contract = _load(task_contract_path)
    task_contract["round_budget"] = ROUNDS
    atomic_write_json(task_contract_path, task_contract)
    baseline = source_contract["baseline_public_roc_auc"][task_id]
    evaluator = source_contract["evaluator_sha256"][task_id]
    contract: dict[str, Any] = {
        "contract_version": "egab.fixed_prior_one_shot_context_smoke.v1",
        "status": "ready",
        "tier": "uncounted_wiring_smoke",
        "counted": False,
        "purpose": (
            "Verify that immutable EGAB evidence and prior are delivered only in "
            "round 1 while later rounds receive incumbent feedback and public history."
        ),
        "efficacy_claim_allowed": False,
        "task_id": task_id,
        "framework": FRAMEWORK,
        "arm": ARM,
        "replicate_id": replicate_id,
        "startup_seed": fixed_startup_seed(task_id, FRAMEWORK, replicate_id),
        "rounds": ROUNDS,
        "metric_key": str(task_contract["metric_key"]),
        "baseline_metric": baseline,
        "evaluator_sha256": evaluator,
        "model": MODEL,
        "reasoning_effort": REASONING_EFFORT,
        "cell_id": (
            f"one-shot-context-smoke|counted=false|{task_id}|{FRAMEWORK}|"
            f"{ARM}|replicate_id={replicate_id}|rounds={ROUNDS}"
        ),
        "remote_experiment_root": source_contract["remote_experiment_root"],
        "source_contract_sha256": _sha256(source_contract_path),
        "source_task_contract_sha256": _sha256(
            source_workspace / "task_contract.json"
        ),
        "source_arm_manifest_sha256": _sha256(source_arm / "arm_manifest.json"),
    }
    atomic_write_json(output / "SMOKE_CONTRACT.json", contract)
    return contract


def run(
    *, smoke_root: Path, max_new_rounds: int | None
) -> dict[str, Any]:
    root = smoke_root.expanduser().resolve()
    contract = _load(root / "SMOKE_CONTRACT.json")
    codex = shutil.which("codex")
    if codex is None:
        raise FileNotFoundError("local Codex executable was not found")
    cell = _cell(contract)
    resources = FixedPriorCampaignResources(
        campaign_root=root / "campaign",
        workspace_seed=root / "workspace_seed",
        arm_bundle=root / "arm",
        codex_binary=Path(codex),
        execution_codex_home=Path(r"D:\My work\ds_runtime_codex_home_v10"),
        python=DS_ROOT / ".venv" / "Scripts" / "python.exe",
        deepscientist_src=DS_ROOT,
        deepscientist_home_root=root / "deepscientist_homes",
        deepscientist_home_template=Path(r"D:\My work\ds_local_codex_home"),
        autoresearch_root=Path(r"D:\My work\external_benchmarks\autoresearch"),
        remote_experiment_root=str(contract["remote_experiment_root"]),
        remote_job_namespace=root.name,
        agent_timeout_seconds=900,
        remote_timeout_seconds=300,
        controller_public_validation=True,
        agent_public_evaluation_budget=0,
    )
    return run_fixed_cell(cell, resources, max_new_rounds=max_new_rounds)


def _single_cell_root(root: Path) -> Path:
    cells = sorted((root / "campaign").glob("cell-*"))
    if len(cells) != 1:
        raise ValueError(f"expected one smoke cell, found {len(cells)}")
    return cells[0]


def audit(*, smoke_root: Path) -> dict[str, Any]:
    root = smoke_root.expanduser().resolve()
    cell_root = _single_cell_root(root)
    status = _load(cell_root / "cell_status.json")
    errors: list[str] = []
    rows: list[dict[str, Any]] = []
    manifests: list[dict[str, Any]] = []
    previous_hypothesis_id: str | None = None
    for round_index in range(1, ROUNDS + 1):
        round_root = cell_root / "rounds" / f"round_{round_index:03d}"
        if not round_root.is_dir():
            errors.append(f"round_{round_index}:missing")
            continue
        report = _load(round_root / "agent_report.json")
        trace = _load(round_root / "evidence_use_trace.json")
        manifest = _load(round_root / "round_manifest.json")
        hypothesis = _load(round_root / "scientific_hypothesis.json")
        history = _load(round_root / "public_history.json")
        prompt = (round_root / ".egab_fixed_prior_proposal_prompt.txt").read_text(
            encoding="utf-8"
        )
        expected_available = round_index == 1
        checks = {
            "report_prior_boundary": report.get("prior_available")
            is expected_available,
            "report_retrieval_boundary": report.get("retrieval_available")
            is expected_available,
            "report_injection_boundary": report.get("startup_context_injected")
            is expected_available,
            "trace_prior_boundary": trace.get("prior_available")
            is expected_available,
            "trace_retrieval_boundary": trace.get("retrieval_available")
            is expected_available,
            "history_complete": len(history.get("entries", [])) == round_index,
            "prompt_boundary_text": (
                "Treat the immutable EGAB evidence and prior supplied now"
                if expected_available
                else "exposed only in round 1 and are not mounted now"
            )
            in prompt,
            "previous_hypothesis_in_prompt": (
                True
                if previous_hypothesis_id is None
                else previous_hypothesis_id in prompt
            ),
        }
        if not expected_available:
            checks["prompt_prior_null"] = '"predictive_state_card": null' in prompt
            checks["prompt_evidence_null"] = '"frozen_evidence_packet": null' in prompt
        for name, passed in checks.items():
            if not passed:
                errors.append(f"round_{round_index}:{name}")
        rows.append(
            {
                "round": round_index,
                "prior_available": report.get("prior_available"),
                "retrieval_available": report.get("retrieval_available"),
                "startup_context_injected": report.get("startup_context_injected"),
                "prior_decision": trace.get("prior_decision"),
                "hypothesis_id": hypothesis.get("hypothesis_id"),
                "history_entries": len(history.get("entries", [])),
                "checks": checks,
            }
        )
        manifests.append(manifest)
        previous_hypothesis_id = str(hypothesis["hypothesis_id"])
    for field in (
        "evidence_packet_sha256",
        "task_start_prior_sha256",
        "startup_draw_sha256",
        "startup_prior_context_sha256",
        "prior_conditioning_mode",
    ):
        values = {json.dumps(row.get(field), sort_keys=True) for row in manifests}
        if len(values) != 1 or values == {"null"}:
            errors.append(f"cross_round_identity:{field}")
    if status.get("status") != "complete":
        errors.append("cell_not_complete")
    result: dict[str, Any] = {
        "contract_version": "egab.fixed_prior_one_shot_context_smoke_audit.v1",
        "status": "pass" if not errors else "fail",
        "counted": False,
        "efficacy_claim_allowed": False,
        "cell_status": status.get("status"),
        "completed_rounds": status.get("completed_rounds", []),
        "rows": rows,
        "errors": errors,
    }
    atomic_write_json(root / "SMOKE_AUDIT.json", result)
    lines = [
        "# One-shot Context Wiring Smoke",
        "",
        f"- Status: `{result['status']}`",
        "- Counted as efficacy evidence: `false`",
        f"- Completed rounds: `{len(result['completed_rounds'])}/{ROUNDS}`",
        "",
        "| Round | Prior | Retrieval | Injected | History entries |",
        "|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        lines.append(
            f"| {row['round']} | {str(row['prior_available']).lower()} | "
            f"{str(row['retrieval_available']).lower()} | "
            f"{str(row['startup_context_injected']).lower()} | "
            f"{row['history_entries']} |"
        )
    if errors:
        lines.extend(["", "## Errors", "", *[f"- `{value}`" for value in errors]])
    (root / "SMOKE_AUDIT.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8", newline="\n"
    )
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare_parser = commands.add_parser("prepare")
    prepare_parser.add_argument("--source-root", type=Path, required=True)
    prepare_parser.add_argument("--output-root", type=Path, required=True)
    prepare_parser.add_argument("--task-id", default="anon-vector-e-v0")
    prepare_parser.add_argument("--replicate-id", type=int, default=12)
    run_parser = commands.add_parser("run")
    run_parser.add_argument("--smoke-root", type=Path, required=True)
    run_parser.add_argument("--max-new-rounds", type=int)
    audit_parser = commands.add_parser("audit")
    audit_parser.add_argument("--smoke-root", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "prepare":
        report = prepare(
            source_root=args.source_root,
            output_root=args.output_root,
            task_id=args.task_id,
            replicate_id=args.replicate_id,
        )
    elif args.command == "run":
        report = run(
            smoke_root=args.smoke_root,
            max_new_rounds=args.max_new_rounds,
        )
    else:
        report = audit(smoke_root=args.smoke_root)
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    status = report.get("status")
    return 0 if status in {"ready", "running", "complete", "pass"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
