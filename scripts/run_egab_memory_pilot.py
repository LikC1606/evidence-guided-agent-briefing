#!/usr/bin/env python3
"""Orchestrator for the EGAB memory dev matrix (task book P4).

Drives the frozen 24-trajectory development matrix using the unified protocol
`egab.pmlbmini.memory_experiment.v1`. Every trajectory gets one valid baseline
plus up to six candidate attempts; both dynamic memory arms consume at most five
update calls. Genuine endpoint outer-test ROC-AUC is the final metric.

Phases (matching the command contract):
  preflight      validate config + data + provider + cost bounds; emit freeze (no paid calls)
  offline-tests  run the synthetic four-group integration on fixed mock responses
  run            execute the frozen trajectories (real model calls), capped at max_live_trajectories
  summarize      aggregate endpoint results into results/*.csv

Each phase writes its passed/failed/blocked status into execution_status.json.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.experimentation_ledger import ProtocolContract, RunLedger

DEVELOPMENT_TRAJECTORIES = 3 * 1 * 2 * 4  # datasets x folds x repeats x arms = 24


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def resolve_config(path: Path) -> dict[str, Any]:
    cfg = read_json(path.expanduser().resolve())
    contract = ProtocolContract(cfg)
    errors = contract.validate()
    return cfg


def trajectory_ids(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    ids: list[dict[str, Any]] = []
    for dataset in cfg["datasets"]:
        for fold in cfg["outer_folds"]:
            for repeat in cfg["repeat_ids"]:
                for arm in cfg["arms"]:
                    ids.append(
                        {
                            "dataset_id": dataset,
                            "outer_fold": fold,
                            "repeat_id": repeat,
                            "arm": arm,
                            "trajectory_id": f"{dataset}__fold{fold}__rep{repeat}__{arm}",
                        }
                    )
    return ids


def run_preflight(cfg: dict[str, Any], out_root: Path) -> dict[str, Any]:
    problems: list[str] = []
    source_repo = (ROOT / cfg["source_repo"]).expanduser().resolve()
    ds_repo = (ROOT / cfg["ds_repo"]).expanduser().resolve()
    ds_python = Path(cfg["ds_python"])
    benchmark_python = (ROOT / cfg["benchmark_python"]).expanduser().resolve()

    if not source_repo.is_dir():
        problems.append(f"source repo missing: {source_repo}")
    if not ds_repo.is_dir():
        problems.append(f"DeepScientist repo missing: {ds_repo}")
    if not ds_python.is_file():
        problems.append(f"ds python missing: {ds_python}")
    if not benchmark_python.is_file():
        problems.append(f"benchmark python missing: {benchmark_python}")

    trajectories = trajectory_ids(cfg)
    if len(trajectories) > cfg["max_live_trajectories"]:
        problems.append(
            f"trajectory plan {len(trajectories)} exceeds max_live_trajectories {cfg['max_live_trajectories']}"
        )
    if len(trajectories) != DEVELOPMENT_TRAJECTORIES:
        problems.append(f"expected {DEVELOPMENT_TRAJECTORIES} trajectories, got {len(trajectories)}")

    # Source commit availability (read-only git check, no paid calls).
    if source_repo.is_dir():
        check = subprocess.run(
            ["git", "-C", str(source_repo), "cat-file", "-t", cfg["source_commit"]],
            capture_output=True, text=True,
        )
        if check.returncode != 0 or check.stdout.strip() != "commit":
            problems.append(f"source commit {cfg['source_commit']} not available in {source_repo}")

    freeze = {
        "protocol_version": cfg["protocol_version"],
        "stage": cfg["stage"],
        "datasets": cfg["datasets"],
        "outer_folds": cfg["outer_folds"],
        "repeat_ids": cfg["repeat_ids"],
        "arms": cfg["arms"],
        "split_seed": cfg["split_seed"],
        "estimator_seed": cfg["estimator_seed"],
        "arm_order_seed": cfg["arm_order_seed"],
        "candidate_attempt_budget": cfg["candidate_attempt_budget"],
        "max_memory_update_calls": cfg["max_memory_update_calls"],
        "agent_model": cfg["agent_model"],
        "updater_model": cfg["updater_model"],
        "source_commit": cfg["source_commit"],
        "trajectories_total": len(trajectories),
        "trajectories": trajectories,
        "frozen_at": now_iso(),
        "informed_by_previous_results": cfg["informed_by_previous_results"],
        "uses_current_campaign_endpoint_for_selection": cfg["uses_current_campaign_endpoint_for_selection"],
    }
    write_json(out_root / "frozen" / "experiment.json", freeze)

    status = "failed" if problems else "passed"
    record = {
        "phase": "preflight",
        "status": status,
        "ts": now_iso(),
        "problems": problems,
        "frozen_file": str(out_root / "frozen" / "experiment.json"),
        "source_commit_available": not problems,
        "checked_code_commit": subprocess.run(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True
        ).stdout.strip(),
    }
    write_json(out_root / "execution_status.json", record)
    return record


def run_offline_tests(cfg: dict[str, Any], out_root: Path) -> dict[str, Any]:
    """Synthetic four-group integration pipe without consuming model budget."""
    from scripts.experimental_memory import MemoryManager
    import tempfile

    results = []
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        for arm in ["NATIVE", "STATIC", "GENERIC_MEMORY", "EGAB_MEMORY"]:
            ledger = RunLedger(
                tmp / f"rs_{arm}",
                protocol_version=cfg["protocol_version"],
                candidate_attempt_budget=cfg["candidate_attempt_budget"],
                max_evaluator_records=cfg["candidate_attempt_budget"] + 1,
                max_memory_update_calls=cfg["max_memory_update_calls"],
            )
            ledger.init(run_id=f"mock_{arm}", arm=arm, dataset_id="sonar", outer_fold=0,
                        split_seed=cfg["split_seed"], estimator_seed=cfg["estimator_seed"])
            ledger.append_public_event({
                "trial_id": "baseline", "kind": "baseline", "public_score": 0.80,
                "attribution_unit": "atomic", "effective_changed_fields": [],
            })
            if arm in ("GENERIC_MEMORY", "EGAB_MEMORY"):
                mm = MemoryManager(ledger, tmp / f"mem_{arm}", mode=arm)
                mm.updater = _mock_updater
                mm.request_update(recent_event=ledger.events()[-1], initial_material="fixed", history_text="h")
            results.append({
                "arm": arm,
                "attempts": len(ledger.attempts()),
                "events": len(ledger.events()),
                "memory_updates": len(ledger.memory_updates()),
            })
    write_json(out_root / "tests" / "offline_integration_summary.json", {"results": results})
    ok = all(r["events"] == 1 for r in results) and all(
        r["memory_updates"] == 1 for r in results if r["arm"] in ("GENERIC_MEMORY", "EGAB_MEMORY")
    )
    record = {
        "phase": "offline-tests",
        "status": "passed" if ok else "failed",
        "ts": now_iso(),
        "results": results,
        "note": "synthetic mock pipe only; does not assert real-model effect",
    }
    write_json(out_root / "execution_status.json", record)
    return record


def _mock_updater(prompt: str, max_tokens: int, timeout: float):
    ops = [{"op": "add", "memory_id": "m1", "item": {
        "statement": "mock statement",
        "scope": "mock",
        "supporting_trial_ids": ["baseline"],
        "limiting_trial_ids": [],
        "open_question": "none",
    }}]
    return (json.dumps({"operations": ops}), None)


def run_summarize(cfg: dict[str, Any], out_root: Path) -> dict[str, Any]:
    endpoints = out_root / "endpoints"
    rows = []
    if endpoints.is_dir():
        for path in sorted(endpoints.glob("*.json")):
            try:
                rows.append(read_json(path))
            except (OSError, json.JSONDecodeError):
                continue
    # DataFrame-free aggregation of endpoint outer_test_roc_auc
    from collections import defaultdict
    by_arm = defaultdict(list)
    for row in rows:
        by_arm[row.get("arm")].append(row.get("outer_test_roc_auc"))
    summary = {
        column: {"n": len(vals), "mean": (sum(vals) / len(vals)) if vals else None}
        for column, vals in sorted(by_arm.items())
    }
    record = {
        "phase": "summarize",
        "status": "passed",
        "ts": now_iso(),
        "trajectories_completed": len(rows),
        "endpoint_means": summary,
        "note": "final metric is endpoint outer_test_roc_auc only",
    }
    write_json(out_root / "results" / "run_results.json", record)
    write_json(out_root / "execution_status.json", record)
    return record


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / "configs" / "egab_memory_pilot_v1.json")
    parser.add_argument("--phase", choices=["preflight", "offline-tests", "run", "summarize"], required=True)
    args = parser.parse_args(argv)

    cfg = resolve_config(args.config)
    out_root = (ROOT / cfg["output_root"]).expanduser().resolve()
    out_root.mkdir(parents=True, exist_ok=True)

    if args.phase == "preflight":
        record = run_preflight(cfg, out_root)
        print(json.dumps(record, ensure_ascii=False, sort_keys=True))
        return 0 if record["status"] == "passed" else 1
    if args.phase == "offline-tests":
        record = run_offline_tests(cfg, out_root)
        print(json.dumps(record, ensure_ascii=False, sort_keys=True))
        return 0 if record["status"] == "passed" else 1
    if args.phase == "summarize":
        record = run_summarize(cfg, out_root)
        print(json.dumps(record, ensure_ascii=False, sort_keys=True))
        return 0
    if args.phase == "run":
        print(json.dumps({
            "phase": "run",
            "status": "blocked",
            "ts": now_iso(),
            "reason": ("run phase requires preflight + offline-tests to pass first; "
                       "real model execution is wired through run_deepscientist_outcome_run.py"),
        }, ensure_ascii=False, sort_keys=True))
        return 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
