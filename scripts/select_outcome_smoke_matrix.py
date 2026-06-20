#!/usr/bin/env python3
"""Select one clean matched three-arm smoke matrix from an outcome-bound matrix."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any


CONTRACT_VERSION = "egab.outcome_smoke_matrix.v1"
ROOT = Path(__file__).resolve().parents[1]
REQUIRED_ARMS = ("NO_BRIEF", "FREE_TEXT_BRIEF", "VERIFIED_POLICY_BRIEF")
GROUP_FIELDS = ("profile_bucket", "outcome_slot", "benchmark", "task", "seed")
STARTED_WORKSPACE_MARKERS = (
    "deepscientist_input",
    "ds_home",
    "outcome_result.json",
    "run_output.log",
    "deepscientist.log",
)
CSV_FIELDS = [
    "run_id",
    "profile_bucket",
    "outcome_slot",
    "benchmark",
    "task",
    "seed",
    "arm",
    "budget",
    "model_backend",
    "workspace",
    "task_root",
    "must_mount",
    "must_not_mount",
    "status",
]


def read_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return payload


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def display_path(path: Path) -> str:
    resolved = path.resolve()
    try:
        return str(resolved.relative_to(ROOT))
    except ValueError:
        return str(resolved)


def normalize_seed(value: object) -> str:
    if value in (None, ""):
        return ""
    try:
        return str(int(float(str(value))))
    except ValueError:
        return str(value)


def group_key(run: dict[str, Any]) -> tuple[str, str, str, str, str]:
    return (
        str(run.get("profile_bucket") or ""),
        str(run.get("outcome_slot") or ""),
        str(run.get("benchmark") or ""),
        str(run.get("task") or ""),
        normalize_seed(run.get("seed")),
    )


def key_payload(key: tuple[str, str, str, str, str]) -> dict[str, Any]:
    profile_bucket, outcome_slot, benchmark, task, seed = key
    payload: dict[str, Any] = {
        "profile_bucket": profile_bucket,
        "outcome_slot": outcome_slot,
        "benchmark": benchmark,
        "task": task,
        "seed": int(seed) if seed.isdigit() else seed,
    }
    return payload


def filters_payload(args: argparse.Namespace) -> dict[str, Any]:
    return {
        "profile_bucket": args.profile_bucket or "",
        "outcome_slot": args.outcome_slot or "",
        "benchmark": args.benchmark or "",
        "task": args.task or "",
        "seed": args.seed if args.seed is not None else "",
        "prefer_profile": args.prefer_profile or "",
        "prefer_task": args.prefer_task or "",
    }


def run_matches_filters(run: dict[str, Any], args: argparse.Namespace) -> bool:
    checks = [
        (args.profile_bucket, str(run.get("profile_bucket") or "")),
        (args.outcome_slot, str(run.get("outcome_slot") or "")),
        (args.benchmark, str(run.get("benchmark") or "")),
        (args.task, str(run.get("task") or "")),
    ]
    for expected, actual in checks:
        if expected and actual != expected:
            return False
    if args.seed is not None and normalize_seed(run.get("seed")) != str(args.seed):
        return False
    return True


def complete_runs_for_group(group_runs: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[str]]:
    arm_runs: dict[str, dict[str, Any]] = {}
    errors: list[str] = []
    for run in group_runs:
        arm = str(run.get("arm") or "")
        if arm not in REQUIRED_ARMS:
            continue
        if arm in arm_runs:
            errors.append(f"duplicate required arm in group: {arm}")
            continue
        arm_runs[arm] = run
    missing = [arm for arm in REQUIRED_ARMS if arm not in arm_runs]
    if missing:
        errors.append(f"missing required arms: {', '.join(missing)}")
    if errors:
        return [], errors
    return [dict(arm_runs[arm]) for arm in REQUIRED_ARMS], []


def started_markers(run: dict[str, Any]) -> list[str]:
    workspace_value = str(run.get("workspace") or "")
    if not workspace_value:
        return []
    workspace = Path(workspace_value).expanduser()
    markers = [marker for marker in STARTED_WORKSPACE_MARKERS if (workspace / marker).exists()]
    return markers


def group_started_markers(group_runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    started: list[dict[str, Any]] = []
    for run in group_runs:
        markers = started_markers(run)
        if markers:
            started.append(
                {
                    "run_id": run.get("run_id", ""),
                    "arm": run.get("arm", ""),
                    "workspace": run.get("workspace", ""),
                    "markers": markers,
                }
            )
    return started


def preference_score(
    key: tuple[str, str, str, str, str],
    *,
    args: argparse.Namespace,
) -> tuple[int, int, str, str, str, str, str]:
    profile_bucket, outcome_slot, benchmark, task, seed = key
    profile_score = 0 if args.prefer_profile and profile_bucket == args.prefer_profile else int(bool(args.prefer_profile))
    task_score = 0 if args.prefer_task and task == args.prefer_task else int(bool(args.prefer_task))
    return (profile_score, task_score, profile_bucket, outcome_slot, benchmark, task, seed)


def grouped_runs(runs: list[dict[str, Any]], args: argparse.Namespace) -> dict[tuple[str, str, str, str, str], list[dict[str, Any]]]:
    groups: dict[tuple[str, str, str, str, str], list[dict[str, Any]]] = {}
    for run in runs:
        if not run_matches_filters(run, args):
            continue
        key = group_key(run)
        if not all(key):
            continue
        groups.setdefault(key, []).append(run)
    return groups


def failure_payload(
    *,
    matrix_path: Path,
    args: argparse.Namespace,
    candidate_group_count: int,
    incomplete_groups: list[dict[str, Any]],
    started_groups: list[dict[str, Any]],
) -> dict[str, Any]:
    errors: list[str] = []
    if candidate_group_count == 0:
        errors.append("no run groups matched the supplied filters")
    elif incomplete_groups and not started_groups:
        errors.append("no matched group contains exactly one run for each required arm")
    elif started_groups:
        errors.append("all complete matched groups have started workspace markers; rerun with --allow-started-workspaces if intentional")
    else:
        errors.append("no eligible smoke group found")
    return {
        "contract_version": CONTRACT_VERSION,
        "status": "failed",
        "source_matrix_json": display_path(matrix_path),
        "required_arms": list(REQUIRED_ARMS),
        "group_fields": list(GROUP_FIELDS),
        "filters": filters_payload(args),
        "candidate_group_count": candidate_group_count,
        "incomplete_groups": incomplete_groups[:20],
        "started_groups": started_groups[:20],
        "errors": errors,
        "claim_boundary": (
            "A smoke matrix is execution plumbing only. It does not support positive-effect probability claims."
        ),
    }


def build_smoke_matrix(*, matrix_path: Path, matrix: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    runs = [run for run in matrix.get("runs", []) if isinstance(run, dict)]
    groups = grouped_runs(runs, args)
    incomplete_groups: list[dict[str, Any]] = []
    started_groups: list[dict[str, Any]] = []
    eligible_groups: list[tuple[tuple[str, str, str, str, str], list[dict[str, Any]]]] = []
    complete_group_count = 0
    for key, group_runs in sorted(groups.items(), key=lambda item: preference_score(item[0], args=args)):
        selected_runs, errors = complete_runs_for_group(group_runs)
        if errors:
            incomplete_groups.append({**key_payload(key), "errors": errors})
            continue
        complete_group_count += 1
        started = group_started_markers(selected_runs)
        if started and not args.allow_started_workspaces:
            started_groups.append({**key_payload(key), "started_runs": started})
            continue
        eligible_groups.append((key, selected_runs))
    if not eligible_groups:
        return failure_payload(
            matrix_path=matrix_path,
            args=args,
            candidate_group_count=len(groups),
            incomplete_groups=incomplete_groups,
            started_groups=started_groups,
        )
    selected_key, selected_runs = eligible_groups[0]
    selection = key_payload(selected_key)
    source_matched_factors = matrix.get("matched_factors", {})
    matched_factors: dict[str, Any] = {}
    if isinstance(source_matched_factors, dict):
        matched_factors.update(source_matched_factors)
    matched_factors.update(
        {
            "smoke_group_fields": list(GROUP_FIELDS),
            "smoke_profile_bucket": selection["profile_bucket"],
            "smoke_outcome_slot": selection["outcome_slot"],
            "smoke_benchmark": selection["benchmark"],
            "smoke_task": selection["task"],
            "smoke_seed": selection["seed"],
        }
    )
    validity_controls = list(matrix.get("validity_controls") or [])
    validity_controls.extend(
        [
            "smoke matrix selects one exact matched task/outcome/seed group across all required arms",
            "default selection excludes workspaces that already contain DeepScientist execution markers",
            "smoke outcomes validate execution plumbing only and must not be extrapolated as endpoint evidence",
        ]
    )
    return {
        "contract_version": CONTRACT_VERSION,
        "status": "ok",
        "source_matrix_json": display_path(matrix_path),
        "source_contract_version": matrix.get("contract_version", ""),
        "binding_slot_count": 1,
        "run_count": len(selected_runs),
        "arms": list(REQUIRED_ARMS),
        "matched_factors": matched_factors,
        "smoke_selection": {
            **selection,
            "required_arms": list(REQUIRED_ARMS),
            "group_fields": list(GROUP_FIELDS),
            "filters": filters_payload(args),
            "candidate_group_count": len(groups),
            "complete_group_count": complete_group_count,
            "eligible_group_count": len(eligible_groups),
            "allow_started_workspaces": bool(args.allow_started_workspaces),
            "started_workspace_markers": list(STARTED_WORKSPACE_MARKERS),
        },
        "validity_controls": validity_controls,
        "runs": selected_runs,
        "claim_boundary": (
            "This three-run smoke matrix tests benchmark execution, artifact isolation, and result collection only. "
            "It is not sufficient evidence for a positive-effect probability claim."
        ),
    }


def write_csv(path: Path, runs: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for run in runs:
            writer.writerow(
                {
                    field: json.dumps(run[field], ensure_ascii=False) if isinstance(run.get(field), list) else run.get(field, "")
                    for field in CSV_FIELDS
                }
            )


def write_markdown(path: Path, matrix: dict[str, Any]) -> None:
    if matrix["status"] != "ok":
        lines = [
            "# Outcome Smoke Matrix",
            "",
            f"- Status: `{matrix['status']}`",
            "",
            "## Errors",
            "",
        ]
        lines.extend(f"- {error}" for error in matrix.get("errors", []))
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return
    selection = matrix["smoke_selection"]
    lines = [
        "# Outcome Smoke Matrix",
        "",
        f"- Run count: `{matrix['run_count']}`",
        f"- Task: `{selection['task']}`",
        f"- Outcome slot: `{selection['outcome_slot']}`",
        f"- Seed: `{selection['seed']}`",
        "",
        "| run_id | arm | workspace |",
        "| --- | --- | --- |",
    ]
    for run in matrix["runs"]:
        lines.append("| {run_id} | {arm} | {workspace} |".format(**run))
    lines.extend(["", matrix["claim_boundary"], ""])
    path.write_text("\n".join(lines), encoding="utf-8")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matrix-json", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--profile-bucket")
    parser.add_argument("--outcome-slot")
    parser.add_argument("--benchmark")
    parser.add_argument("--task")
    parser.add_argument("--seed", type=int)
    parser.add_argument("--prefer-profile")
    parser.add_argument("--prefer-task")
    parser.add_argument("--allow-started-workspaces", action="store_true")
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    output_dir = args.output_dir.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "outcome_smoke_matrix.json"
    csv_path = output_dir / "outcome_smoke_matrix.csv"
    markdown_path = output_dir / "outcome_smoke_matrix.md"
    if not args.overwrite:
        for path in [json_path, csv_path, markdown_path]:
            if path.exists():
                raise SystemExit(f"output already exists: {path}")
    try:
        matrix_path = args.matrix_json.expanduser().resolve()
        matrix = read_json(matrix_path)
        smoke_matrix = build_smoke_matrix(matrix_path=matrix_path, matrix=matrix, args=args)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    write_json(json_path, smoke_matrix)
    write_markdown(markdown_path, smoke_matrix)
    if smoke_matrix["status"] == "ok":
        write_csv(csv_path, smoke_matrix["runs"])
    print(
        json.dumps(
            {
                "status": smoke_matrix["status"],
                "smoke_matrix_json": str(json_path),
                "smoke_matrix_csv": str(csv_path) if smoke_matrix["status"] == "ok" else "",
                "smoke_matrix_md": str(markdown_path),
                "run_count": smoke_matrix.get("run_count", 0),
                "errors": smoke_matrix.get("errors", []),
            },
            ensure_ascii=False,
            sort_keys=True,
        )
    )
    return 0 if smoke_matrix["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
