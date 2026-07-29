#!/usr/bin/env python3
"""Generate frozen V2 hidden fresh-GNW cases without evaluating methods."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_gnw_fresh_benchmark import (
    PROTOCOL_CONTRACT,
    _generate_case,
    _load_protocol,
    _sha256,
    _tree_sha256,
    _verify_assets,
)
from scripts.gnw_fresh_hidden_owner_launcher import (
    HIDDEN_CASE_IDS,
    TASK_ID,
    evaluator_sha256,
)


METHOD_PLAN_CONTRACT = "egab.gnw_fresh_state_hidden_plan.v2"


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _generate_slots(
    *,
    plan: dict[str, Any],
    protocol: dict[str, Any],
    assets: dict[str, Path],
    root: Path,
) -> list[dict[str, Any]]:
    slots = plan.get("case_slots")
    if not isinstance(slots, list) or tuple(
        row.get("case_id") for row in slots if isinstance(row, dict)
    ) != HIDDEN_CASE_IDS:
        raise ValueError("frozen V2 case slots are missing")
    selected: list[dict[str, Any]] = []
    for slot in slots:
        case_id = str(slot["case_id"])
        attempts: list[dict[str, Any]] = []
        accepted: dict[str, Any] | None = None
        for reserve_index, seed in enumerate(slot["reserve_random_seeds"], start=1):
            candidate_id = f"{case_id}-reserve-{reserve_index:02d}"
            candidate = {
                "case_id": candidate_id,
                "role": "hidden_confirmatory_v2_candidate",
                "source_network": str(slot["source_network"]),
                "random_seed": int(seed),
            }
            try:
                generated = _generate_case(
                    case=candidate,
                    protocol=protocol,
                    assets=assets,
                    root=root,
                )
            except ValueError as exc:
                match = re.fullmatch(
                    rf"{re.escape(candidate_id)} has only (\d+) source-network regulators",
                    str(exc),
                )
                if match is None:
                    raise
                attempts.append(
                    {
                        "reserve_index": reserve_index,
                        "random_seed": int(seed),
                        "status": "rejected_blind_structural_feasibility",
                        "source_regulator_count": int(match.group(1)),
                    }
                )
                continue
            attempts.append(
                {
                    "reserve_index": reserve_index,
                    "random_seed": int(seed),
                    "status": "selected_first_structurally_feasible",
                    "source_regulator_count": int(generated["source_regulator_count"]),
                }
            )
            generated["generated_candidate_id"] = candidate_id
            generated["case_id"] = case_id
            generated["role"] = "hidden_confirmatory_v2"
            generated["selected_reserve_index"] = reserve_index
            generated["selection_attempts"] = attempts
            accepted = generated
            break
        if accepted is None:
            raise RuntimeError(f"no structurally feasible frozen reserve for {case_id}")
        selected.append(accepted)
    return selected


def build(
    *,
    protocol_path: Path,
    method_plan_path: Path,
    gnw_root: Path,
    java: Path,
    output: Path,
) -> dict[str, Any]:
    protocol_file = protocol_path.expanduser().resolve()
    plan_file = method_plan_path.expanduser().resolve()
    root = output.expanduser().resolve()
    if root.exists():
        raise FileExistsError(root)
    protocol = _load_protocol(protocol_file)
    if protocol.get("contract_version") != PROTOCOL_CONTRACT:
        raise ValueError("unexpected GNW source protocol")
    plan = _load(plan_file)
    if (
        plan.get("contract_version") != METHOD_PLAN_CONTRACT
        or plan.get("status") != "frozen_before_hidden_generation"
        or plan.get("model_calls_allowed") is not False
        or tuple(plan.get("hidden_case_ids", [])) != HIDDEN_CASE_IDS
    ):
        raise ValueError("method plan is not frozen for these hidden cases")
    if plan.get("source_protocol_sha256") != _sha256(protocol_file):
        raise ValueError("method plan and source protocol disagree")

    assets = _verify_assets(
        protocol,
        gnw_root=gnw_root.expanduser().resolve(),
        java=java.expanduser().resolve(),
    )
    root.mkdir(parents=True)
    generated = _generate_slots(
        plan=plan, protocol=protocol, assets=assets, root=root
    )

    owner = root / "snapshot" / "owner_eval"
    agent = root / "snapshot" / "agent_seed"
    owner.mkdir(parents=True)
    agent.mkdir(parents=True)
    for row in generated:
        destination = owner / "hidden" / str(row["case_id"])
        destination.mkdir(parents=True)
        row["expression"].to_csv(
            destination / "expression.tsv",
            sep="\t",
            index=False,
            float_format="%.7f",
        )
        row["gold"].to_csv(destination / "gold.tsv", sep="\t", index=False)
    shutil.copy2(
        Path(__file__).with_name("gnw_fresh_hidden_owner_launcher.py"),
        owner / "launcher.py",
    )
    shutil.copy2(
        Path(__file__).with_name("directed_network_scorer.py"), owner / "scorer.py"
    )
    (agent / "method.py").write_text(
        'raise RuntimeError("frozen method upload is required")\n', encoding="utf-8"
    )

    manifest: dict[str, Any] = {
        "contract_version": "egab.gnw_fresh_hidden_build.v2",
        "status": "ready_for_immutable_remote_deployment",
        "task_id": TASK_ID,
        "protocol_id": protocol["protocol_id"],
        "source_protocol_sha256": _sha256(protocol_file),
        "method_plan_sha256": _sha256(plan_file),
        "methods_frozen_before_hidden_generation": True,
        "hidden_cases_generated": True,
        "hidden_case_ids": list(HIDDEN_CASE_IDS),
        "case_count": len(generated),
        "model_calls": 0,
        "metrics_computed": False,
        "evaluator_sha256": evaluator_sha256(owner),
        "owner_eval_sha256": _tree_sha256(owner),
        "agent_seed_sha256": _tree_sha256(agent),
        "cases": [
            {
                key: row[key]
                for key in (
                    "case_id",
                    "role",
                    "generated_candidate_id",
                    "source_network",
                    "random_seed",
                    "selected_reserve_index",
                    "selection_attempts",
                    "settings_sha256",
                    "model_sha256",
                    "raw_sha256",
                )
            }
            for row in generated
        ],
    }
    (root / "HIDDEN_BENCHMARK_MANIFEST.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--protocol", type=Path, required=True)
    parser.add_argument("--method-plan", type=Path, required=True)
    parser.add_argument("--gnw-root", type=Path, required=True)
    parser.add_argument("--java", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = build(
        protocol_path=args.protocol,
        method_plan_path=args.method_plan,
        gnw_root=args.gnw_root,
        java=args.java,
        output=args.output,
    )
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
