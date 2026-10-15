"""Open the sealed endpoint only after the frozen Westlake search succeeds."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts import score_prior_vectorization_autoresearch as scorer
from scripts.run_prior_vectorization_autoresearch import atomic_write_json


EXPECTED_FREEZE = "sha256:60df8037fdfa688b30823db180515882dcc48412cf48b7f205f291d46c0487a2"
EXPECTED_PROTOCOL = "sha256:8957c834664125da75b566278eff2f827c0ac5fc828ea0003d74fb2246858ed3"


def verify_recovery(recovery_root: Path, search_root: Path):
    record_path = recovery_root / "recovery_record.json"
    record = json.loads(record_path.read_text())
    if record["search_root"] != str(search_root) or record["freeze_hash"] != EXPECTED_FREEZE:
        raise ValueError("Recovery record does not match the frozen search")
    for key in ("inventory", "audit", "amendment"):
        entry = record[key]
        if scorer.sha256_file(Path(entry["path"])) != entry["sha256"]:
            raise ValueError(f"Recovery {key} hash differs")
    inventory = json.loads(Path(record["inventory"]["path"]).read_text())
    audit = json.loads(Path(record["audit"]["path"]).read_text())
    if audit.get("status") != "ok" or audit.get("endpoint_opened") is not False:
        raise ValueError("Recovery audit has not passed with a sealed endpoint")
    if audit.get("completed_rounds_replayed") != inventory["completed_before"]:
        raise ValueError("Recovery audit did not replay every completed round")
    for relative, expected in inventory["immutable_artifact_hashes"].items():
        path = scorer.safe_child(search_root, relative, "recovery artifact")
        if not path.is_file() or scorer.sha256_file(path) != expected:
            raise ValueError(f"Pre-recovery artifact changed: {relative}")
    for raw_path, expected in record["patched_source_hashes"].items():
        if scorer.sha256_file(Path(raw_path)) != expected:
            raise ValueError("Patched recovery source differs from the recorded version")
    return {
        "record_path": str(record_path), "record_sha256": scorer.sha256_file(record_path),
        "amendment": record["amendment"], "audit": record["audit"],
        "original_failed_exit_retained": True,
        "scope": "Recovered execution with a disclosed state-conversion amendment; not an uninterrupted replication",
    }


def finalize(search_root: Path, materialized_root: Path, output_root: Path, control_root: Path,
             recovery_root: Path | None = None):
    recovery = verify_recovery(recovery_root, search_root) if recovery_root is not None else None
    exit_path = (recovery_root if recovery_root is not None else search_root) / "process_exit.json"
    if not exit_path.is_file() or json.loads(exit_path.read_text()).get("returncode") != 0:
        raise ValueError("Search has not exited successfully; endpoint remains sealed")
    plan = json.loads((search_root / "search_plan.json").read_text())
    if plan.get("freeze_hash") != EXPECTED_FREEZE:
        raise ValueError("Search freeze differs from the approved streaming replication")
    protocol = plan["preregistration"]
    if protocol.get("sha256") != EXPECTED_PROTOCOL or scorer.sha256_file(Path(protocol["path"])) != EXPECTED_PROTOCOL:
        raise ValueError("Frozen analysis protocol differs")
    if (plan.get("repeats"), plan.get("rounds_per_arm"), plan.get("proposal_count")) != (24, 3, 288):
        raise ValueError("Search denominator differs from the frozen replication")
    scorer.assert_disjoint(output_root, search_root, materialized_root, control_root)
    contract_path = control_root / "analysis_contract.json"
    if contract_path.exists() or (output_root.exists() and any(output_root.iterdir())):
        raise ValueError("Prior contract or endpoint output exists; refusing a second opening")
    search = scorer.verify_search(search_root)
    materialized = scorer.verify_materialization(materialized_root)
    contract = {
        "contract_version": scorer.CONTRACT_VERSION,
        "frozen_before_endpoint": True,
        "search_complete_hash": search["search_complete_hash"],
        "freeze_hash": search["freeze_hash"],
        "materialization_manifest_hash": materialized["sha256"],
        "primary_comparison": "ADAPTIVE_PRIOR - STATIC_CARDS",
        "endpoint_name": "correctness_gated_geometric_mean_median_runtime_seconds",
        "metric_direction": "lower",
        "practical_relative_improvement": 0.05,
        "harm_relative_increase": 0.05,
        "alpha": 0.05,
        "minimum_valid_blocks": 24,
        "bootstrap_samples": 10000,
        "frozen_protocol_sha256": EXPECTED_PROTOCOL,
    }
    if recovery is not None:
        contract["execution_recovery"] = recovery
    atomic_write_json(contract_path, contract)
    args = scorer.parse_args([
        "--search-root", str(search_root), "--materialized-root", str(materialized_root),
        "--output-root", str(output_root), "--analysis-contract", str(contract_path), "--open",
    ])
    result = scorer.run(args)
    record = {
        "status": "complete", "finished_utc": datetime.now(timezone.utc).isoformat(),
        "freeze_hash": search["freeze_hash"], "analysis_contract_hash": scorer.sha256_file(contract_path),
        "endpoint_opened": result["endpoint_opened"],
        "observation_count": result["observation_count"],
        "valid_observation_count": result["valid_observation_count"],
        "recommendation": result["analysis"]["primary"]["recommendation"],
        "endpoint_output": str(output_root), "claim_scope": result["claim_scope"],
    }
    if recovery is not None:
        record["execution_recovery"] = recovery
    atomic_write_json(control_root / "followup_complete.json", record)
    return record


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--search-root", type=Path, required=True)
    parser.add_argument("--materialized-root", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--control-root", type=Path, required=True)
    parser.add_argument("--recovery-root", type=Path)
    parser.add_argument("--wait", action="store_true")
    args = parser.parse_args(argv)
    search, materialized, output, control = (
        getattr(args, name).resolve() for name in ("search_root", "materialized_root", "output_root", "control_root")
    )
    control.mkdir(parents=True, exist_ok=True)
    recovery_root = args.recovery_root.resolve() if args.recovery_root is not None else None
    try:
        if args.wait:
            process_root = recovery_root if recovery_root is not None else search
            pid = json.loads((process_root / "launch_record.json").read_text())["wrapper_pid"]
            while not (process_root / "process_exit.json").is_file():
                try:
                    os.kill(pid, 0)
                except ProcessLookupError as exc:
                    raise ValueError("Search process disappeared without an exit record; endpoint remains sealed") from exc
                time.sleep(30)
        result = finalize(search, materialized, output, control, recovery_root)
    except (OSError, ValueError, RuntimeError, KeyError) as exc:
        result = {"status": "failed", "error": str(exc),
                  "finished_utc": datetime.now(timezone.utc).isoformat(),
                  "endpoint_output": str(output)}
        atomic_write_json(control / "followup_failure.json", result)
        print(json.dumps(result, sort_keys=True), flush=True)
        return 1
    print(json.dumps(result, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
