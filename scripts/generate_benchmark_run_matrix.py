#!/usr/bin/env python3
"""Generate matched arm/seed workspaces for external benchmark runs."""

from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
from pathlib import Path
from typing import Any


CONTRACT_VERSION = "egab.benchmark_run_matrix.v1"
PRIMARY_ARMS = ["NO_BRIEF", "FREE_TEXT_BRIEF", "VERIFIED_POLICY_BRIEF"]
DIAGNOSTIC_ARMS = ["SEARCH_ONLY", "IRRELEVANT_BRIEF"]
SOFT_PRIOR_ARMS = ["NO_PRIOR", "EVIDENCE_ONLY", "SOFT_PRIOR"]
BAYESIAN_PRIOR_ARMS = ["NO_PRIOR", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "EGAB_PRIOR"]
THEORY_ALIGNED_PRIOR_ARMS = [*BAYESIAN_PRIOR_ARMS, "PERMUTED_PRIOR"]

SOFT_PRIOR_MOUNT_RULES = {
    "NO_PRIOR": {
        "required": [],
        "forbidden": ["evidence.json", "prior.md", "prior.json", "sources"],
    },
    "EVIDENCE_ONLY": {
        "required": ["evidence.json", "sources"],
        "forbidden": ["prior.md", "prior.json"],
    },
    "SOFT_PRIOR": {
        "required": ["evidence.json", "sources", "prior.md", "prior.json"],
        "forbidden": [],
    },
}

ARM_CONTRACTS = {
    "NO_BRIEF": {
        "must_mount": [],
        "must_not_mount": [
            "agent_brief.md",
            "policy_ir.json",
            "evidence_registry.json",
            "memo_for_review.md",
            "reviewed_memo_v2.md",
        ],
        "purpose": "Baseline autonomous agent without EGAB context.",
    },
    "FREE_TEXT_BRIEF": {
        "must_mount": ["free_text_brief.md"],
        "must_not_mount": ["policy_ir.json", "agent_brief.md", "reviewed_memo_v2.md"],
        "purpose": "Controls for prose evidence context without verified policy structure.",
    },
    "VERIFIED_POLICY_BRIEF": {
        "must_mount": ["agent_brief.md", "policy_ir.json"],
        "must_not_mount": [],
        "purpose": "Tests verified evidence-to-policy briefing.",
    },
    "SEARCH_ONLY": {
        "must_mount": ["search_only_brief.md"],
        "must_not_mount": ["agent_brief.md", "policy_ir.json", "reviewed_memo_v2.md"],
        "purpose": "Separates retrieval from reviewed policy compilation.",
    },
    "IRRELEVANT_BRIEF": {
        "must_mount": ["irrelevant_brief.md"],
        "must_not_mount": ["agent_brief.md", "policy_ir.json", "evidence_registry.json", "reviewed_memo_v2.md"],
        "purpose": "Negative control for generic verbosity effects.",
    },
}

SOFT_PRIOR_ARM_CONTRACTS = {
    "NO_PRIOR": {
        "must_mount": SOFT_PRIOR_MOUNT_RULES["NO_PRIOR"]["required"],
        "must_not_mount": SOFT_PRIOR_MOUNT_RULES["NO_PRIOR"]["forbidden"],
        "purpose": "Baseline autonomous agent without task-prior artifacts.",
    },
    "EVIDENCE_ONLY": {
        "must_mount": SOFT_PRIOR_MOUNT_RULES["EVIDENCE_ONLY"]["required"],
        "must_not_mount": SOFT_PRIOR_MOUNT_RULES["EVIDENCE_ONLY"]["forbidden"],
        "purpose": "Controls for downloaded task-local evidence without prior compilation.",
    },
    "SOFT_PRIOR": {
        "must_mount": SOFT_PRIOR_MOUNT_RULES["SOFT_PRIOR"]["required"],
        "must_not_mount": SOFT_PRIOR_MOUNT_RULES["SOFT_PRIOR"]["forbidden"],
        "purpose": "Tests the advisory prior compiled from the identical evidence snapshot.",
    },
}

BAYESIAN_PRIOR_ARM_CONTRACTS = {
    "NO_PRIOR": {
        "must_mount": [],
        "must_not_mount": ["evidence.json", "prior.md", "prior.json", "sources"],
        "purpose": "Baseline autonomous agent without task-prior artifacts.",
    },
    "EVIDENCE_ONLY": {
        "must_mount": ["evidence.json", "sources"],
        "must_not_mount": ["prior.md", "prior.json"],
        "purpose": "Controls for frozen evidence without a route distribution.",
    },
    "UNIFORM_PRIOR": {
        "must_mount": ["evidence.json", "sources", "prior.md", "prior.json"],
        "must_not_mount": [],
        "purpose": "Controls for the same route menu with uniform probability mass.",
    },
    "EGAB_PRIOR": {
        "must_mount": ["evidence.json", "sources", "prior.md", "prior.json"],
        "must_not_mount": [],
        "purpose": "Tests frozen task-matched evidence-conditioned probability mass.",
    },
    "PERMUTED_PRIOR": {
        "must_mount": ["evidence.json", "sources", "prior.md", "prior.json"],
        "must_not_mount": [],
        "purpose": "Diagnostic control with frozen prior mass permuted across routes.",
    },
}

CSV_FIELDS = [
    "run_id",
    "benchmark",
    "task",
    "seed",
    "framework",
    "round",
    "arm",
    "budget",
    "model_backend",
    "execution_model",
    "control_model",
    "evaluator",
    "allowed_edit_surface",
    "starting_state",
    "evidence_snapshot_sha256",
    "arm_order_block",
    "workspace",
    "must_mount",
    "must_not_mount",
    "status",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmark", required=True)
    parser.add_argument("--task", required=True)
    parser.add_argument("--seed", action="append", type=int, dest="seeds", required=True)
    parser.add_argument("--budget", required=True)
    parser.add_argument("--model-backend", default="same model/backend")
    parser.add_argument("--agent", default="same downstream agent")
    parser.add_argument("--framework", action="append", dest="frameworks")
    parser.add_argument("--rounds", type=int, default=1)
    parser.add_argument("--control-model", default="gpt-5.6")
    parser.add_argument("--evaluator", default="same evaluator and metric parser")
    parser.add_argument("--allowed-edit-surface", default="same editable files")
    parser.add_argument("--starting-state", default="same starting code and data state")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--diagnostic-arms", default="")
    parser.add_argument(
        "--prior-mode",
        choices=["legacy-policy", "soft-prior", "bayesian-prior", "theory-aligned-prior"],
        default="legacy-policy",
    )
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args()


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or "task"


def parse_diagnostic_arms(value: str) -> list[str]:
    requested = {item.strip().upper() for item in value.split(",") if item.strip()}
    unknown = sorted(requested - set(DIAGNOSTIC_ARMS))
    if unknown:
        raise ValueError(f"unknown diagnostic arms: {', '.join(unknown)}")
    return [arm for arm in DIAGNOSTIC_ARMS if arm in requested]


def arm_list(diagnostic_arms: str, prior_mode: str = "legacy-policy") -> list[str]:
    if prior_mode == "theory-aligned-prior":
        if diagnostic_arms.strip():
            raise ValueError("diagnostic arms are fixed in theory-aligned-prior mode")
        return list(THEORY_ALIGNED_PRIOR_ARMS)
    if prior_mode in {"bayesian-prior", "theory-aligned-prior"}:
        if diagnostic_arms.strip():
            raise ValueError("diagnostic legacy-policy arms are not available in bayesian-prior mode")
        return list(BAYESIAN_PRIOR_ARMS)
    if prior_mode == "soft-prior":
        if diagnostic_arms.strip():
            raise ValueError("diagnostic legacy-policy arms are not available in soft-prior mode")
        return list(SOFT_PRIOR_ARMS)
    return [*PRIMARY_ARMS, *parse_diagnostic_arms(diagnostic_arms)]


def workspace_path(
    output_dir: Path,
    benchmark: str,
    task: str,
    arm: str,
    seed: int,
    framework: str = "generic",
    round_index: int = 1,
) -> Path:
    base = output_dir / "runs" / slugify(benchmark) / slugify(task)
    if framework == "generic" and round_index == 1:
        return base / f"{arm.lower()}_seed{seed}"
    return base / slugify(framework) / f"{arm.lower()}_seed{seed}" / f"round_{round_index:03d}"


def build_runs(
    args: argparse.Namespace,
    output_dir: Path,
    arms: list[str],
    arm_contracts: dict[str, dict[str, Any]] = ARM_CONTRACTS,
) -> list[dict[str, Any]]:
    frameworks = getattr(args, "frameworks", None) or ["generic"]
    rounds = getattr(args, "rounds", 1)
    if type(rounds) is not int or rounds < 1:
        raise ValueError("rounds must be a positive integer")
    if any(not isinstance(framework, str) or not framework.strip() for framework in frameworks):
        raise ValueError("framework names must be non-empty strings")
    if len(frameworks) != len(set(frameworks)):
        raise ValueError("framework names must be unique")
    expanded = frameworks != ["generic"] or rounds != 1
    control_model = getattr(args, "control_model", "gpt-5.6")
    runs: list[dict[str, Any]] = []
    for seed in args.seeds:
        for framework in frameworks:
            arm_order_block = (
                f"{slugify(args.benchmark)}__{slugify(args.task)}__{slugify(framework)}__seed{seed}"
            )
            for arm in arms:
                for round_index in range(1, rounds + 1):
                    workspace = workspace_path(
                        output_dir, args.benchmark, args.task, arm, seed, framework, round_index
                    )
                    contract = arm_contracts[arm]
                    if expanded:
                        run_id = (
                            f"{slugify(args.benchmark)}__{slugify(args.task)}__{slugify(framework)}__"
                            f"{arm.lower()}__seed{seed}__r{round_index:03d}"
                        )
                    else:
                        run_id = f"{slugify(args.benchmark)}__{slugify(args.task)}__{arm.lower()}__seed{seed}"
                    runs.append(
                        {
                            "run_id": run_id,
                            "benchmark": args.benchmark,
                            "task": args.task,
                            "seed": seed,
                            "framework": framework,
                            "round": round_index,
                            "arm": arm,
                            "budget": args.budget,
                            "model_backend": args.model_backend,
                            "execution_model": args.model_backend,
                            "control_model": control_model,
                            "evaluator": getattr(args, "evaluator", "same evaluator and metric parser"),
                            "allowed_edit_surface": getattr(
                                args, "allowed_edit_surface", "same editable files"
                            ),
                            "starting_state": getattr(
                                args, "starting_state", "same starting code and data state"
                            ),
                            "evidence_snapshot_sha256": "",
                            "arm_order_block": arm_order_block,
                            "agent": args.agent,
                            "workspace": str(workspace),
                            "must_mount": contract["must_mount"],
                            "must_not_mount": contract["must_not_mount"],
                            "purpose": contract["purpose"],
                            "status": "planned",
                        }
                    )
    return runs


def write_workspaces(runs: list[dict[str, Any]], overwrite: bool) -> None:
    for run in runs:
        workspace = Path(run["workspace"])
        if workspace.exists() and overwrite:
            shutil.rmtree(workspace)
        workspace.mkdir(parents=True, exist_ok=not overwrite)
        (workspace / "run_manifest.json").write_text(
            json.dumps(run, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )


def build_matrix(args: argparse.Namespace, output_dir: Path) -> dict[str, Any]:
    prior_mode = getattr(args, "prior_mode", "legacy-policy")
    arms = arm_list(args.diagnostic_arms, prior_mode)
    if prior_mode in {"bayesian-prior", "theory-aligned-prior"}:
        arm_contracts = BAYESIAN_PRIOR_ARM_CONTRACTS
    elif prior_mode == "soft-prior":
        arm_contracts = SOFT_PRIOR_ARM_CONTRACTS
    else:
        arm_contracts = ARM_CONTRACTS
    runs = build_runs(args, output_dir, arms, arm_contracts)
    frameworks = getattr(args, "frameworks", None) or ["generic"]
    rounds = getattr(args, "rounds", 1)
    validity_controls = [
        "all arms share matched benchmark, task, seed set, budget, model backend, and agent",
        "NO_BRIEF workspaces must not mount EGAB artifacts",
        "FREE_TEXT_BRIEF and VERIFIED_POLICY_BRIEF should use the same evidence fingerprint",
        "VERIFIED_POLICY_BRIEF must pass policy verification before downstream launch",
    ]
    if prior_mode == "bayesian-prior":
        validity_controls = [
            "all arms share matched seed, framework, execution model, budget, evaluator, and editable surface",
            "all arms share the same starting code and data state",
            "EVIDENCE_ONLY, UNIFORM_PRIOR, and EGAB_PRIOR use the same evidence snapshot",
            "UNIFORM_PRIOR and EGAB_PRIOR use identical route descriptions",
            "EVIDENCE_ONLY must not mount prior.md or prior.json",
        ]
    elif prior_mode == "soft-prior":
        validity_controls = [
            "all arms share matched seed, framework, execution model, budget, evaluator, and editable surface",
            "all arms share the same starting code and data state",
            "EVIDENCE_ONLY and SOFT_PRIOR must use the same evidence snapshot",
            "EVIDENCE_ONLY must not mount prior.md or prior.json",
        ]
    result = {
        "contract_version": CONTRACT_VERSION,
        "status": "ok",
        "prior_mode": prior_mode,
        **(
            {
                "matched_run_fields": [
                    "seed",
                    "framework",
                    "execution_model",
                    "budget",
                    "evaluator",
                    "allowed_edit_surface",
                    "starting_state",
                    "evidence_snapshot_sha256",
                ]
            }
            if prior_mode in {"soft-prior", "bayesian-prior"}
            else {}
        ),
        "arms": arms,
        "matched_factors": {
            "benchmark": args.benchmark,
            "task": args.task,
            "seed_set": args.seeds,
            "budget": args.budget,
            "model_backend": args.model_backend,
            "agent": args.agent,
            "frameworks": frameworks,
            "rounds": rounds,
            "execution_model": args.model_backend,
            "control_model": getattr(args, "control_model", "gpt-5.6"),
        },
        "validity_controls": validity_controls,
        "runs": runs,
    }
    if prior_mode == "theory-aligned-prior":
        result["primary_arms"] = list(BAYESIAN_PRIOR_ARMS)
        result["diagnostic_arms"] = ["PERMUTED_PRIOR"]
    return result


def write_csv(path: Path, runs: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for run in runs:
            writer.writerow(
                {
                    field: json.dumps(run[field], ensure_ascii=False) if isinstance(run[field], list) else run[field]
                    for field in CSV_FIELDS
                }
            )


def write_markdown(path: Path, matrix: dict[str, Any]) -> None:
    factors = matrix["matched_factors"]
    lines = [
        "# EGAB Benchmark Run Matrix",
        "",
        f"- Benchmark: {factors['benchmark']}",
        f"- Task: {factors['task']}",
        f"- Seeds: {', '.join(str(seed) for seed in factors['seed_set'])}",
        f"- Budget: {factors['budget']}",
        f"- Arms: {', '.join(matrix['arms'])}",
        f"- Frameworks: {', '.join(factors['frameworks'])}",
        f"- Rounds: {factors['rounds']}",
        "",
        "| run_id | framework | arm | seed | round | workspace | must mount | must not mount |",
        "|---|---|---|---:|---:|---|---|---|",
    ]
    for run in matrix["runs"]:
        lines.append(
            "| {run_id} | {framework} | {arm} | {seed} | {round} | {workspace} | {must_mount} | {must_not_mount} |".format(
                run_id=run["run_id"],
                framework=run["framework"],
                arm=run["arm"],
                seed=run["seed"],
                round=run["round"],
                workspace=run["workspace"],
                must_mount=", ".join(run["must_mount"]) or "-",
                must_not_mount=", ".join(run["must_not_mount"]) or "-",
            )
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    args = parse_args()
    output_dir = args.output_dir.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    try:
        matrix = build_matrix(args, output_dir)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    write_workspaces(matrix["runs"], args.overwrite)
    matrix_json = output_dir / "benchmark_run_matrix.json"
    matrix_csv = output_dir / "benchmark_run_matrix.csv"
    matrix_md = output_dir / "benchmark_run_matrix.md"
    matrix_json.write_text(json.dumps(matrix, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    write_csv(matrix_csv, matrix["runs"])
    write_markdown(matrix_md, matrix)
    print(
        json.dumps(
            {
                "status": "ok",
                "run_matrix_json": str(matrix_json),
                "run_matrix_csv": str(matrix_csv),
                "run_matrix_md": str(matrix_md),
                "run_count": len(matrix["runs"]),
            },
            ensure_ascii=False,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
