#!/usr/bin/env python3
"""Generate a shell launch plan from an outcome-bound run matrix."""

from __future__ import annotations

import argparse
import json
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any


CONTRACT_VERSION = "egab.outcome_bound_launch_plan.v1"
ROOT = Path(__file__).resolve().parents[1]
TASK_ROOT_FORBIDDEN_ARTIFACTS = {
    "agent_brief.md",
    "balanced_agent_brief.md",
    "evidence_registry.json",
    "free_text_brief.md",
    "memo_for_review.md",
    "policy_ir.json",
    "reviewed_memo_v2.md",
}
CUDA_DEVICE_COUNT_TIMEOUT_SEC = 10
MOUNT_AUDIT_FILE = "egab_mount_audit.json"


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


def detect_torch_cuda_device_count() -> int | None:
    try:
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "import torch; print(torch.cuda.device_count() if torch.cuda.is_available() else 0)",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=CUDA_DEVICE_COUNT_TIMEOUT_SEC,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    text = result.stdout.strip().splitlines()[-1:] or [""]
    try:
        return int(text[0])
    except ValueError:
        return None


def device_pool_validation_error(devices: list[str], visible_device_count: int | None) -> str:
    if visible_device_count is None or visible_device_count <= 0:
        return ""
    invalid = [device for device in devices if str(device).isdigit() and int(str(device)) >= visible_device_count]
    if not invalid:
        return ""
    valid = ", ".join(str(index) for index in range(visible_device_count))
    return (
        f"device pool contains CUDA device(s) not visible to this process: {', '.join(invalid)}; "
        f"visible CUDA device indices are: {valid}"
    )


def parse_devices(raw: str, *, visible_device_count: int | None = None) -> list[str]:
    if str(raw or "").strip().lower() == "auto":
        if visible_device_count is None or visible_device_count <= 0:
            raise ValueError("--devices auto requires at least one visible CUDA device")
        return [str(index) for index in range(visible_device_count)]
    devices = [item.strip() for item in str(raw or "").split(",") if item.strip()]
    if not devices:
        raise ValueError("at least one device must be supplied")
    error = device_pool_validation_error(devices, visible_device_count)
    if error:
        raise ValueError(error)
    return devices


def parse_env(values: list[str]) -> dict[str, str]:
    env: dict[str, str] = {}
    for value in values:
        if "=" not in value:
            raise ValueError(f"--env values must use KEY=VALUE: {value}")
        key, raw = value.split("=", 1)
        key = key.strip()
        if not key:
            raise ValueError(f"--env key is empty: {value}")
        env[key] = raw
    return env


def format_scalar(value: Any) -> str:
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return str(value if value is not None else "")


def command_context(run: dict[str, Any]) -> dict[str, str]:
    context: dict[str, str] = {}
    for key, value in run.items():
        scalar = format_scalar(value)
        context[key] = scalar
        context[f"{key}_sh"] = shlex.quote(scalar)
    return context


def format_command(template: str, run: dict[str, Any]) -> str:
    try:
        return template.format(**command_context(run))
    except KeyError as exc:
        raise ValueError(f"unknown command-template placeholder: {exc.args[0]}") from exc


def build_launch_plan(
    *,
    matrix_path: Path,
    matrix: dict[str, Any],
    command_template: str,
    devices: list[str],
    max_parallel: int,
    env: dict[str, str],
) -> dict[str, Any]:
    runs: list[dict[str, Any]] = []
    for index, run in enumerate(matrix.get("runs") or []):
        if not isinstance(run, dict):
            continue
        assigned_device = devices[index % len(devices)]
        launch_batch = index // max(1, max_parallel) + 1
        scheduled = {
            **run,
            "assigned_device": assigned_device,
            "device_assignment_index": index % len(devices),
            "launch_batch": launch_batch,
        }
        scheduled["command"] = format_command(command_template, scheduled)
        runs.append(scheduled)
    return {
        "contract_version": CONTRACT_VERSION,
        "status": "ok",
        "source_matrix_json": display_path(matrix_path),
        "binding_slot_count": matrix.get("binding_slot_count", 0),
        "run_count": len(runs),
        "arms": sorted({str(run.get("arm") or "") for run in runs if run.get("arm")}),
        "profile_buckets": sorted({str(run.get("profile_bucket") or "") for run in runs if run.get("profile_bucket")}),
        "device_pool": devices,
        "max_parallel": max_parallel,
        "launch_mode": "parallel" if max_parallel > 1 else "serial",
        "env": env,
        "command_template": command_template,
        "matched_factors": matrix.get("matched_factors", {}),
        "validity_controls": [
            "launch plan is generated only after outcome task bindings validate separately",
            "CUDA_VISIBLE_DEVICES is assigned per scheduled run",
            "NO_BRIEF run manifests preserve an empty must_mount list",
            "commands are templates; benchmark execution success must be verified from logs and curated outcomes",
        ],
        "runs": runs,
        "claim_boundary": (
            "This launch plan is execution plumbing only. It is not endpoint evidence and does not support "
            "positive-effect probability claims until matched runs complete and pass curation."
        ),
    }


def workspace_contract_errors(runs: list[dict[str, Any]]) -> list[str]:
    errors: list[str] = []
    for index, run in enumerate(runs, start=1):
        workspace = Path(str(run.get("workspace") or "")).expanduser()
        run_id = str(run.get("run_id") or f"row_{index}")
        if not workspace.is_dir():
            errors.append(f"{run_id}: workspace is missing or not a directory: {workspace}")
            continue
        task_root = Path(str(run.get("task_root") or "")).expanduser()
        if not task_root.is_dir():
            errors.append(f"{run_id}: task_root is missing or not a directory: {task_root}")
        else:
            for name in sorted(TASK_ROOT_FORBIDDEN_ARTIFACTS):
                if (task_root / name).exists():
                    errors.append(f"{run_id}: task_root contains forbidden EGAB artifact: {name}")
        must_mount = run.get("must_mount") if isinstance(run.get("must_mount"), list) else []
        must_not_mount = run.get("must_not_mount") if isinstance(run.get("must_not_mount"), list) else []
        arm = str(run.get("arm") or "").upper()
        for relative in must_mount:
            if not (workspace / str(relative)).exists():
                errors.append(f"{run_id}: missing required mounted artifact: {relative}")
        for relative in must_not_mount:
            if (workspace / str(relative)).exists():
                errors.append(f"{run_id}: forbidden artifact present: {relative}")
        audit_path = workspace / MOUNT_AUDIT_FILE
        if arm != "VERIFIED_POLICY_BRIEF" and audit_path.exists():
            errors.append(f"{run_id}: forbidden artifact present: {MOUNT_AUDIT_FILE}")
        if arm == "VERIFIED_POLICY_BRIEF" and audit_path.is_file():
            errors.extend(selected_candidate_audit_errors(audit_path, run_id))
    return errors


def selected_candidate_audit_errors(audit_path: Path, run_id: str) -> list[str]:
    try:
        payload = read_json(audit_path)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        return [f"{run_id}: invalid {MOUNT_AUDIT_FILE}: {exc}"]
    selected = payload.get("selected_agent_brief_candidate")
    selected = selected if isinstance(selected, dict) else {}
    errors: list[str] = []
    if selected.get("status") == "failed":
        audit_errors = selected.get("errors")
        detail = "; ".join(str(item) for item in audit_errors[:5]) if isinstance(audit_errors, list) else "unknown selected-candidate audit failure"
        errors.append(f"{run_id}: workspace selected_agent_brief_candidate audit failed: {detail}")
    repair_audit = selected.get("future_only_repair_spec_audit") if isinstance(selected.get("future_only_repair_spec_audit"), dict) else {}
    action_count = int(repair_audit.get("action_count") or 0)
    if action_count > 0:
        if int(repair_audit.get("spec_count") or 0) < action_count:
            errors.append(f"{run_id}: workspace selected_agent_brief_candidate audit lacks repair_spec coverage")
        if repair_audit.get("required_fields_present") is not True:
            missing = repair_audit.get("missing_fields")
            detail = ", ".join(str(item) for item in missing[:5]) if isinstance(missing, list) and missing else "unknown missing fields"
            errors.append(f"{run_id}: workspace selected_agent_brief_candidate repair specs incomplete: {detail}")
        gates = repair_audit.get("validation_gates")
        if not isinstance(gates, list) or not gates:
            errors.append(f"{run_id}: workspace selected_agent_brief_candidate repair specs lack validation gates")
    return errors


def shell_env_exports(env: dict[str, str]) -> list[str]:
    return [f"export {key}={shlex.quote(value)}" for key, value in sorted(env.items())]


def write_shell(path: Path, plan: dict[str, Any]) -> None:
    lines = [
        "#!/usr/bin/env bash",
        "set -euo pipefail",
        "",
        f"# source_matrix_json: {plan['source_matrix_json']}",
        f"# run_count: {plan['run_count']}",
        f"# devices: {', '.join(str(device) for device in plan['device_pool'])}",
        f"# max_parallel: {plan['max_parallel']}",
        "",
        *shell_env_exports(plan.get("env", {})),
        "",
    ]
    if int(plan["max_parallel"]) <= 1:
        for run in plan["runs"]:
            lines.extend(
                [
                    f'echo "Running {run["run_id"]} on device {run["assigned_device"]}"',
                    "(",
                    "  set -euo pipefail",
                    f'  export CUDA_VISIBLE_DEVICES={shlex.quote(str(run["assigned_device"]))}',
                    f"  {run['command']}",
                    ")",
                    "",
                ]
            )
    else:
        lines.extend(["status=0", ""])
        for run in plan["runs"]:
            lines.extend(
                [
                    f'echo "Queueing {run["run_id"]} on device {run["assigned_device"]}"',
                    "(",
                    "  set -euo pipefail",
                    f'  export CUDA_VISIBLE_DEVICES={shlex.quote(str(run["assigned_device"]))}',
                    f"  {run['command']}",
                    ") &",
                    f"while (( $(jobs -rp | wc -l) >= {int(plan['max_parallel'])} )); do",
                    "  if ! wait -n; then",
                    "    status=1",
                    "  fi",
                    "done",
                    "",
                ]
            )
        lines.extend(["if ! wait; then", "  status=1", "fi", "exit \"$status\"", ""])
    path.write_text("\n".join(lines), encoding="utf-8")
    path.chmod(0o755)


def write_markdown(path: Path, plan: dict[str, Any]) -> None:
    lines = [
        "# Outcome-Bound Launch Plan",
        "",
        f"- Run count: `{plan['run_count']}`",
        f"- Binding slot count: `{plan['binding_slot_count']}`",
        f"- Devices: `{', '.join(plan['device_pool'])}`",
        f"- Max parallel: `{plan['max_parallel']}`",
        "",
        "| run_id | profile | outcome | task | arm | seed | device |",
        "| --- | --- | --- | --- | --- | ---: | --- |",
    ]
    for run in plan["runs"][:200]:
        lines.append(
            "| {run_id} | {profile_bucket} | {outcome_slot} | {task} | {arm} | {seed} | {assigned_device} |".format(
                **run
            )
        )
    if len(plan["runs"]) > 200:
        lines.append(f"| ... | ... | ... | ... | ... | ... | {len(plan['runs']) - 200} more rows omitted |")
    lines.extend(["", plan["claim_boundary"], ""])
    path.write_text("\n".join(lines), encoding="utf-8")


def write_workspace_manifests(plan: dict[str, Any]) -> None:
    for run in plan["runs"]:
        workspace = Path(str(run.get("workspace") or ""))
        if not workspace:
            continue
        write_json(
            workspace / "launch_manifest.json",
            {
                "contract_version": CONTRACT_VERSION,
                "run_id": run.get("run_id", ""),
                "assigned_device": run.get("assigned_device", ""),
                "launch_batch": run.get("launch_batch", ""),
                "command": run.get("command", ""),
                "env": plan.get("env", {}),
                "claim_boundary": plan["claim_boundary"],
            },
        )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matrix-json", type=Path, required=True)
    parser.add_argument("--command-template", required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--devices", default="0", help="Comma-separated device ids, or `auto` to use visible CUDA devices.")
    parser.add_argument("--max-parallel", type=int, default=1)
    parser.add_argument("--env", action="append", default=[], help="Environment variable assignment KEY=VALUE. Repeatable.")
    parser.add_argument("--allow-missing-mounts", action="store_true")
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.max_parallel < 1:
        raise SystemExit("--max-parallel must be >= 1")
    output_dir = args.output_dir.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "outcome_bound_launch_plan.json"
    shell_path = output_dir / "outcome_bound_launch_plan.sh"
    markdown_path = output_dir / "outcome_bound_launch_plan.md"
    if not args.overwrite:
        for path in [json_path, shell_path, markdown_path]:
            if path.exists():
                raise SystemExit(f"output already exists: {path}")
    try:
        matrix_path = args.matrix_json.expanduser().resolve()
        matrix = read_json(matrix_path)
        contract_errors = workspace_contract_errors([run for run in matrix.get("runs", []) if isinstance(run, dict)])
        if contract_errors and not args.allow_missing_mounts:
            payload = {
                "contract_version": CONTRACT_VERSION,
                "status": "failed",
                "source_matrix_json": display_path(matrix_path),
                "errors": contract_errors,
                "claim_boundary": (
                    "Launch generation requires arm artifact mount contracts to be satisfied unless "
                    "--allow-missing-mounts is set for dry planning."
                ),
            }
            write_json(json_path, payload)
            print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
            return 1
        plan = build_launch_plan(
            matrix_path=matrix_path,
            matrix=matrix,
            command_template=args.command_template,
            devices=parse_devices(args.devices, visible_device_count=detect_torch_cuda_device_count()),
            max_parallel=args.max_parallel,
            env=parse_env(args.env),
        )
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    write_json(json_path, plan)
    write_shell(shell_path, plan)
    write_markdown(markdown_path, plan)
    write_workspace_manifests(plan)
    print(
        json.dumps(
            {
                "status": "ok",
                "launch_plan_json": str(json_path),
                "launch_plan_sh": str(shell_path),
                "launch_plan_md": str(markdown_path),
                "run_count": plan["run_count"],
                "max_parallel": plan["max_parallel"],
            },
            ensure_ascii=False,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
