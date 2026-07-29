#!/usr/bin/env python3
"""Run one uncounted FD002 cell to audit proposal-prompt fidelity."""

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

from scripts.build_cmapss_fd002_benchmark import TASK_ID
from scripts.build_cmapss_fd002_fixed_prior_replication import PROTOCOL_ID
from scripts.run_fixed_prior_campaign import (
    FixedPriorCampaignResources,
    FixedPriorCell,
    fixed_startup_seed,
    run_fixed_cell,
)
from scripts.task_prior_contracts import atomic_write_json


ARM = "LITERATURE_PRIOR"
FRAMEWORK = "deepscientist"
ROUNDS = 1
MODEL = "gpt-5.6-terra"
REASONING_EFFORT = "medium"
CONTRACT_VERSION = "egab.cmapss_fd002_prompt_fidelity_smoke.v1"
DEEPSCIENTIST_HOME_ROOT = Path(r"D:\My work\.egab_ds_fd2_pf")
EXPECTED_PROMPT_CLAUSES = (
    "one independently falsifiable intervention",
    "Do not bundle separately removable preprocessing, representation, target, sampling, estimator, or ensembling changes",
    "jointly specify the representation, estimator or algorithm, critical hyperparameters or their public selection rule",
    "preserve every source-grounded operational fact needed to implement that mechanism",
    "mark a mapping uncertain when the bounded context cannot establish it",
)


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
    *, source_root: Path, output_root: Path, replicate_id: int
) -> dict[str, Any]:
    source = source_root.expanduser().resolve()
    output = output_root.expanduser().resolve()
    if output.exists():
        raise FileExistsError(output)

    protocol_path = source / "REPLICATION_PROTOCOL.json"
    execution_path = source / "execution_manifest.json"
    audit_path = source / "BUILD_AUDIT.json"
    protocol = _load(protocol_path)
    execution = _load(execution_path)
    build_audit = _load(audit_path)
    if protocol.get("protocol_id") != PROTOCOL_ID:
        raise ValueError("source replication protocol does not match FD002")
    if build_audit.get("status") != "frozen_before_replicate_2":
        raise ValueError("source replication package is not frozen")
    if execution.get("hidden_evaluation_allowed") is not False:
        raise ValueError("source package does not prohibit hidden evaluation")
    if execution.get("controller_public_validation") is not True:
        raise ValueError("source package does not use controller public validation")
    if execution.get("execution_model") != MODEL:
        raise ValueError("source execution model does not match smoke contract")
    if execution.get("execution_reasoning_effort") != REASONING_EFFORT:
        raise ValueError("source reasoning effort does not match smoke contract")

    source_workspace = source / "tasks" / TASK_ID / "workspace_seed"
    source_arm = source / "arms" / TASK_ID / ARM
    if not source_workspace.is_dir() or not source_arm.is_dir():
        raise FileNotFoundError("verified FD002 workspace and Literature arm are required")
    shutil.copytree(source_workspace, output / "workspace_seed")
    shutil.copytree(source_arm, output / "arm")

    task_contract_path = output / "workspace_seed" / "task_contract.json"
    task_contract = _load(task_contract_path)
    task_contract["round_budget"] = ROUNDS
    atomic_write_json(task_contract_path, task_contract)

    baseline_metric = float(execution["baseline_metric"][TASK_ID])
    evaluator_sha256 = str(execution["evaluator_sha256"][TASK_ID])
    contract: dict[str, Any] = {
        "contract_version": CONTRACT_VERSION,
        "status": "ready",
        "tier": "uncounted_prompt_fidelity_smoke",
        "counted": False,
        "efficacy_claim_allowed": False,
        "hidden_evaluation_allowed": False,
        "purpose": (
            "Test whether the revised generic proposal contract emits one atomic, "
            "implementation-complete, source-faithful hypothesis before any new "
            "benchmark protocol is frozen."
        ),
        "semantic_acceptance_gate": [
            "exactly one independently falsifiable intervention",
            "no separately removable mechanism changes are bundled",
            "the frozen hypothesis is implementable without evidence-stage guessing",
            "used source facts retain exact counts, fields, transforms, scope, and task mapping",
            "unresolvable mappings are explicitly marked uncertain",
        ],
        "efficacy_exclusions": [
            "the public metric is diagnostic only",
            "the run must not be pooled with counted FD002 evidence",
            "the run cannot reopen replicate 3 or FD004",
        ],
        "task_id": TASK_ID,
        "framework": FRAMEWORK,
        "arm": ARM,
        "replicate_id": replicate_id,
        "startup_seed": fixed_startup_seed(TASK_ID, FRAMEWORK, replicate_id),
        "rounds": ROUNDS,
        "phase": "smoke",
        "metric_key": str(task_contract["metric_key"]),
        "baseline_metric": baseline_metric,
        "evaluator_sha256": evaluator_sha256,
        "model": MODEL,
        "reasoning_effort": REASONING_EFFORT,
        "cell_id": (
            f"cmapss-fd002-prompt-fidelity-smoke|counted=false|{TASK_ID}|"
            f"{FRAMEWORK}|{ARM}|replicate_id={replicate_id}|rounds={ROUNDS}"
        ),
        "remote_experiment_root": str(execution["remote_experiment_root"]),
        "expected_prompt_clauses": list(EXPECTED_PROMPT_CLAUSES),
        "source_root": str(source),
        "source_protocol_sha256": _sha256(protocol_path),
        "source_execution_manifest_sha256": _sha256(execution_path),
        "source_build_audit_sha256": _sha256(audit_path),
        "source_task_contract_sha256": _sha256(
            source_workspace / "task_contract.json"
        ),
        "source_arm_manifest_sha256": _sha256(source_arm / "arm_manifest.json"),
    }
    atomic_write_json(output / "SMOKE_CONTRACT.json", contract)
    return contract


def run(*, smoke_root: Path) -> dict[str, Any]:
    root = smoke_root.expanduser().resolve()
    contract = _load(root / "SMOKE_CONTRACT.json")
    if contract.get("contract_version") != CONTRACT_VERSION:
        raise ValueError("unsupported smoke contract")
    source_execution = _load(
        Path(str(contract["source_root"])) / "execution_manifest.json"
    )
    cell = _cell(contract)
    resources = FixedPriorCampaignResources(
        campaign_root=root / "campaign",
        workspace_seed=root / "workspace_seed",
        arm_bundle=root / "arm",
        codex_binary=Path(source_execution["codex_binary"]),
        execution_codex_home=Path(source_execution["execution_codex_home"]),
        python=Path(source_execution["python"]),
        deepscientist_src=Path(source_execution["deepscientist_src"]),
        # Keep this path short enough for DeepScientist's nested skill bundles on Windows.
        deepscientist_home_root=DEEPSCIENTIST_HOME_ROOT,
        deepscientist_home_template=Path(
            source_execution["deepscientist_home_template"]
        ),
        autoresearch_root=Path(source_execution["autoresearch_root"]),
        remote_experiment_root=str(contract["remote_experiment_root"]),
        remote_job_namespace=root.name,
        agent_timeout_seconds=900,
        remote_timeout_seconds=300,
        controller_public_validation=True,
        agent_public_evaluation_budget=0,
    )
    return run_fixed_cell(cell, resources, max_new_rounds=1)


def _single_cell_root(root: Path) -> Path:
    cells = sorted((root / "campaign").glob("cell-*"))
    if len(cells) != 1:
        raise ValueError(f"expected one smoke cell, found {len(cells)}")
    return cells[0]


def audit(*, smoke_root: Path) -> dict[str, Any]:
    root = smoke_root.expanduser().resolve()
    contract = _load(root / "SMOKE_CONTRACT.json")
    cell_root = _single_cell_root(root)
    status = _load(cell_root / "cell_status.json")
    round_root = cell_root / "rounds" / "round_001"
    report = _load(round_root / "agent_report.json")
    hypothesis = _load(round_root / "scientific_hypothesis.json")
    trace = _load(round_root / "evidence_use_trace.json")
    implementation = _load(round_root / "implementation_trace.json")
    prompt = (round_root / ".egab_fixed_prior_proposal_prompt.txt").read_text(
        encoding="utf-8"
    )

    checks = {
        "cell_complete": status.get("status") == "complete",
        "one_round_only": status.get("completed_rounds") == [1],
        "uncounted": status.get("counted") is False,
        "agent_report_ok": report.get("status") == "ok",
        "no_agent_errors": report.get("errors") == [],
        "literature_prior_available": report.get("prior_available") is True,
        "literature_retrieval_available": report.get("retrieval_available") is True,
        "startup_context_injected": report.get("startup_context_injected") is True,
        "mechanism_preserved": implementation.get("mechanism_preserved") is True,
        "frozen_hypothesis_hash_matches": implementation.get("hypothesis_sha256")
        == report.get("frozen_hypothesis_sha256"),
        "trace_targets_hypothesis": trace.get("generated_hypothesis_id")
        == hypothesis.get("hypothesis_id"),
        "all_prompt_clauses_present": all(
            clause in prompt for clause in contract["expected_prompt_clauses"]
        ),
    }
    errors = [name for name, passed in checks.items() if not passed]
    result: dict[str, Any] = {
        "contract_version": "egab.cmapss_fd002_prompt_fidelity_smoke_audit.v1",
        "status": "machine_pass_human_review_required" if not errors else "fail",
        "counted": False,
        "efficacy_claim_allowed": False,
        "checks": checks,
        "errors": errors,
        "semantic_review_required": True,
        "semantic_acceptance_gate": contract["semantic_acceptance_gate"],
        "hypothesis": hypothesis,
        "evidence_use_trace": trace,
        "public_metric_diagnostic_only": status.get("last_metric"),
        "cell_root": str(cell_root),
    }
    atomic_write_json(root / "SMOKE_AUDIT.json", result)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare_parser = commands.add_parser("prepare")
    prepare_parser.add_argument("--source-root", required=True, type=Path)
    prepare_parser.add_argument("--output-root", required=True, type=Path)
    prepare_parser.add_argument("--replicate-id", type=int, default=101)
    run_parser = commands.add_parser("run")
    run_parser.add_argument("--smoke-root", required=True, type=Path)
    audit_parser = commands.add_parser("audit")
    audit_parser.add_argument("--smoke-root", required=True, type=Path)
    args = parser.parse_args(argv)

    if args.command == "prepare":
        result = prepare(
            source_root=args.source_root,
            output_root=args.output_root,
            replicate_id=args.replicate_id,
        )
    elif args.command == "run":
        result = run(smoke_root=args.smoke_root)
    else:
        result = audit(smoke_root=args.smoke_root)
    print(json.dumps(result, ensure_ascii=True, indent=2, sort_keys=True))
    return 0 if result.get("status") not in {"fail", "failed"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
