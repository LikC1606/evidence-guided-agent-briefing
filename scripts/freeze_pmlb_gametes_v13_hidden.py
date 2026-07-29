#!/usr/bin/env python3
"""Freeze the complete PMLB GAMETES V13 pilot before hidden evaluation."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any


METHOD_ROLES = (
    "raw_round1_candidate",
    "selected_round1",
    "selected_round2",
    "selected_round3",
)


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _attempt(cell_id: str) -> int:
    match = re.search(r"(?:^|\|)attempt=(\d+)(?:\||$)", cell_id)
    if match is None:
        raise ValueError(f"cell attempt is missing: {cell_id}")
    return int(match.group(1))


@dataclass(frozen=True)
class MethodSource:
    role: str
    path: Path
    expected_sha256: str
    public_metric: float | None


def _method_sources(cell: Path, rounds: int) -> tuple[list[MethodSource], dict[str, Any]]:
    sources: list[MethodSource] = []
    round1_report: dict[str, Any] | None = None
    for round_index in range(1, rounds + 1):
        round_root = cell / "rounds" / f"round_{round_index:03d}"
        report = _load(round_root / "agent_report.json")
        selection = report.get("public_selection")
        if not isinstance(selection, dict):
            raise ValueError(f"public selection is missing: {round_root}")
        final_hashes = selection.get("final_edit_sha256")
        if not isinstance(final_hashes, dict) or not isinstance(
            final_hashes.get("method.py"), str
        ):
            raise ValueError(f"selected method hash is missing: {round_root}")
        selected = round_root / "method.py"
        if _sha256(selected) != final_hashes["method.py"]:
            raise ValueError(f"selected method hash mismatch: {round_root}")
        sources.append(
            MethodSource(
                role=f"selected_round{round_index}",
                path=selected,
                expected_sha256=final_hashes["method.py"],
                public_metric=float(selection["final_metric"]),
            )
        )
        if round_index == 1:
            round1_report = report
            candidate_hashes = selection.get("candidate_edit_sha256")
            if not isinstance(candidate_hashes, dict) or not isinstance(
                candidate_hashes.get("method.py"), str
            ):
                raise ValueError(f"raw candidate hash is missing: {round_root}")
            candidate = round_root / "candidate_edit_surface" / "method.py"
            if _sha256(candidate) != candidate_hashes["method.py"]:
                raise ValueError(f"raw candidate hash mismatch: {round_root}")
            sources.append(
                MethodSource(
                    role="raw_round1_candidate",
                    path=candidate,
                    expected_sha256=candidate_hashes["method.py"],
                    public_metric=(
                        float(selection["candidate_metric"])
                        if selection.get("candidate_metric") is not None
                        else None
                    ),
                )
            )
    assert round1_report is not None
    sources.sort(key=lambda source: METHOD_ROLES.index(source.role))
    return sources, round1_report


def _copy_workspace(source: Path, train: Path, destination: Path) -> tuple[str, str]:
    destination.mkdir(parents=True)
    public = destination / "public"
    public.mkdir()
    shutil.copy2(source, destination / "method.py")
    shutil.copy2(train, public / "train.csv")
    return _sha256(destination / "method.py"), _sha256(public / "train.csv")


def freeze(*, public_root: Path, output: Path) -> dict[str, Any]:
    public = public_root.expanduser().resolve()
    root = output.expanduser().resolve()
    if root.exists():
        raise FileExistsError(root)
    execution = _load(public / "execution_manifest.json")
    pilot_plan = _load(public / "PUBLIC_PILOT_PLAN.json")
    if execution.get("contract_version") != "egab.pmlb_gametes_v13_execution.v1":
        raise ValueError("not a PMLB GAMETES V13 execution manifest")
    if execution.get("hidden_evaluation_allowed") is not False:
        raise ValueError("public execution manifest hidden boundary changed")
    if execution.get("treatment_outcomes_seen") is not False:
        raise ValueError("treatment outcomes were exposed before hidden freeze")
    if execution.get("automatic_retry") is not False:
        raise ValueError("automatic retry policy changed")
    task_ids = execution.get("task_ids")
    arms = execution.get("arms")
    frameworks = execution.get("frameworks")
    rounds = execution.get("rounds_per_trajectory")
    replicates = execution.get("trajectory_replicates_per_arm")
    if not isinstance(task_ids, list) or len(task_ids) != 2:
        raise ValueError("V13 pilot requires exactly two frozen tasks")
    if not isinstance(arms, list) or len(arms) != 4:
        raise ValueError("V13 pilot requires exactly four frozen arms")
    if frameworks != ["autoresearch"] or rounds != 3 or replicates != 3:
        raise ValueError("V13 framework, round, or replicate contract changed")
    plan_rows = pilot_plan.get("rows")
    if not isinstance(plan_rows, list):
        raise ValueError("public pilot rows are missing")
    expected_count = len(task_ids) * len(arms) * int(replicates)
    if len(plan_rows) != expected_count:
        raise ValueError("public pilot row count changed")

    protocol = str(execution.get("protocol_id") or "")
    campaign = public / "campaigns" / "development"
    complete: dict[tuple[str, str, int], list[tuple[Path, dict[str, Any]]]] = {}
    failed_attempts: list[dict[str, Any]] = []
    for directory in sorted(campaign.iterdir()):
        status_path = directory / "cell_status.json"
        if not status_path.is_file():
            continue
        status = _load(status_path)
        cell_id = str(status.get("cell_id") or "")
        if protocol and not cell_id.startswith(protocol + "|"):
            continue
        key = (
            str(status.get("task_id")),
            str(status.get("arm")),
            int(status.get("replicate_id")),
        )
        if status.get("status") == "failed":
            failed_attempts.append(
                {
                    "cell_id": cell_id,
                    "cell_root": str(directory),
                    "task_id": key[0],
                    "arm": key[1],
                    "replicate_id": key[2],
                    "attempt": _attempt(cell_id),
                    "completed_rounds": status.get("completed_rounds"),
                }
            )
            continue
        if status.get("status") == "complete":
            complete.setdefault(key, []).append((directory, status))

    validated: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str, int]] = set()
    for plan_row in sorted(
        plan_rows, key=lambda row: (int(row["batch"]), str(row["task_id"]))
    ):
        key = (
            str(plan_row["task_id"]),
            str(plan_row["arm"]),
            int(plan_row["replicate_id"]),
        )
        if key in seen_keys:
            raise ValueError(f"duplicate public plan condition: {key}")
        seen_keys.add(key)
        matches = complete.get(key, [])
        if len(matches) != 1:
            raise ValueError(f"expected one complete public cell for {key}, got {len(matches)}")
        cell, status = matches[0]
        if (
            status.get("framework") != "autoresearch"
            or status.get("counted") is not True
            or status.get("automatic_retry") is not False
            or status.get("completed_rounds") != [1, 2, 3]
            or status.get("round_budget") != 3
        ):
            raise ValueError(f"invalid completed public cell: {key}")
        methods, round1_report = _method_sources(cell, int(rounds))
        hypothesis = _load(cell / "rounds" / "round_001" / "scientific_hypothesis.json")
        trace = _load(cell / "rounds" / "round_001" / "evidence_use_trace.json")
        if str(plan_row["arm"]) == "LITERATURE_PRIOR" and (
            trace.get("prior_decision") not in {"used", "modified"}
            or not trace.get("property_ids_used")
        ):
            raise ValueError(f"Literature prior was not audibly used: {key}")
        round1_selection = round1_report["public_selection"]
        validated.append(
            {
                "plan_row": plan_row,
                "cell": cell,
                "status": status,
                "methods": methods,
                "hypothesis": hypothesis,
                "trace": trace,
                "candidate_valid": round1_selection.get("candidate_valid") is True,
            }
        )
    if seen_keys != set(complete):
        extras = sorted(set(complete) - seen_keys)
        raise ValueError(f"unexpected complete public cells: {extras}")

    root.mkdir(parents=True)
    hidden_rows: list[dict[str, Any]] = []
    evaluator_map = execution.get("evaluator_sha256")
    if not isinstance(evaluator_map, dict):
        raise ValueError("evaluator hash map is missing")
    for task_id in task_ids:
        seed = public / "tasks" / task_id / "workspace_seed"
        baseline = seed / "method.py"
        train = seed / "public" / "train.csv"
        workspace = root / "methods" / task_id / "BASELINE" / "baseline"
        method_hash, train_hash = _copy_workspace(baseline, train, workspace)
        hidden_rows.append(
            {
                "order": len(hidden_rows) + 1,
                "kind": "baseline",
                "task_id": task_id,
                "framework": None,
                "arm": "BASELINE",
                "replicate_id": None,
                "attempt": None,
                "method_role": "baseline",
                "method_sha256": method_hash,
                "train_sha256": train_hash,
                "local_workspace": str(workspace),
                "hidden_job_id": f"hidden-{task_id}-baseline",
            }
        )
    for item in validated:
        row = item["plan_row"]
        task_id = str(row["task_id"])
        arm = str(row["arm"])
        replicate_id = int(row["replicate_id"])
        train = public / "tasks" / task_id / "workspace_seed" / "public" / "train.csv"
        for source in item["methods"]:
            workspace = (
                root
                / "methods"
                / task_id
                / arm
                / f"replicate-{replicate_id}"
                / source.role
            )
            method_hash, train_hash = _copy_workspace(source.path, train, workspace)
            if method_hash != source.expected_sha256:
                raise ValueError(f"copied method hash mismatch: {workspace}")
            hidden_rows.append(
                {
                    "order": len(hidden_rows) + 1,
                    "kind": "trajectory",
                    "task_id": task_id,
                    "framework": "autoresearch",
                    "arm": arm,
                    "replicate_id": replicate_id,
                    "attempt": _attempt(str(item["status"]["cell_id"])),
                    "method_role": source.role,
                    "method_sha256": method_hash,
                    "train_sha256": train_hash,
                    "local_workspace": str(workspace),
                    "public_metric": source.public_metric,
                    "candidate_valid": item["candidate_valid"],
                    "source_cell_id": item["status"]["cell_id"],
                    "source_cell_root": str(item["cell"]),
                    "round1_hypothesis_id": item["hypothesis"].get("hypothesis_id"),
                    "round1_hypothesis_statement": item["hypothesis"].get("statement"),
                    "round1_prior_decision": item["trace"].get("prior_decision"),
                    "round1_property_ids_used": item["trace"].get("property_ids_used"),
                    "hidden_job_id": (
                        f"hidden-{task_id}-{arm.lower().replace('_', '-')}-"
                        f"r{replicate_id}-{source.role.replace('_', '-')}"
                    ),
                }
            )
    expected_hidden_rows = len(task_ids) + expected_count * len(METHOD_ROLES)
    if len(hidden_rows) != expected_hidden_rows:
        raise AssertionError("hidden row count mismatch")
    plan = {
        "contract_version": "egab.pmlb_gametes_v13_hidden_freeze.v1",
        "status": "frozen",
        "source_public_root": str(public),
        "source_protocol_id": protocol,
        "source_plan_sha256": _sha256(public / "PUBLIC_PILOT_PLAN.json"),
        "source_execution_sha256": _sha256(public / "execution_manifest.json"),
        "task_ids": task_ids,
        "frameworks": frameworks,
        "arms": arms,
        "replicate_ids": list(range(1, int(replicates) + 1)),
        "round_budget": rounds,
        "method_roles": list(METHOD_ROLES),
        "primary_method_role": "raw_round1_candidate",
        "fallback_method_role": "selected_round1",
        "endpoint_method_role": "selected_round3",
        "primary_metric": "paired_first_round_hidden_normalized_improvement",
        "normalization": "(hidden_roc_auc-baseline_hidden_roc_auc)/(1-baseline_hidden_roc_auc)",
        "evaluator_sha256": evaluator_map,
        "remote_experiment_root": execution.get("remote_experiment_root"),
        "model_calls_allowed": False,
        "automatic_retry": False,
        "treatment_outcomes_seen_before_freeze": False,
        "public_cell_count": expected_count,
        "failed_attempt_count": len(failed_attempts),
        "failed_attempts": failed_attempts,
        "row_count": len(hidden_rows),
        "rows": hidden_rows,
    }
    (root / "HIDDEN_CONFIRMATORY_PLAN.json").write_text(
        json.dumps(plan, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return plan


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = freeze(public_root=args.public_root, output=args.output)
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
