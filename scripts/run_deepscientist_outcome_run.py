#!/usr/bin/env python3
"""Run one outcome-bound benchmark slot through a DeepScientist quest."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

try:
    from scripts.validate_egab_contracts import validate_policy_ir
except ModuleNotFoundError:
    from validate_egab_contracts import validate_policy_ir


CONTRACT_VERSION = "egab.deepscientist_outcome_run.v1"
KNOWN_ARM_ARTIFACTS = {
    "agent_brief.md",
    "policy_ir.json",
    "free_text_brief.md",
    "evidence_registry.json",
    "memo_for_review.md",
    "reviewed_memo_v2.md",
    "balanced_agent_brief.md",
    "search_only_brief.md",
    "irrelevant_brief.md",
}
ARM_REQUIRED_FILES = {
    "NO_BRIEF": [],
    "FREE_TEXT_BRIEF": ["free_text_brief.md"],
    "VERIFIED_POLICY_BRIEF": ["agent_brief.md", "policy_ir.json"],
}
MOUNT_AUDIT_FILE = "egab_mount_audit.json"
MAX_QUEST_ID_LENGTH = 72
CUDA_PRELOAD_ENV = "EGAB_CUDA_PRELOAD_LIBRARY"
DEFAULT_CUDA_PRELOAD_CANDIDATES = [
    "/opt/host-nvidia/lib/libcuda.so.1",
]
CUDA_DEVICE_COUNT_TIMEOUT_SEC = 10
PROBE_TEXT_SUFFIXES = {".md", ".txt", ".sh", ".py", ".yaml", ".yml", ".json", ".toml", ".cfg", ".ini"}
PROBE_MAX_TEXT_FILES = 200
PROBE_MAX_TEXT_BYTES = 1_000_000
PROBE_MAX_OUTPUT_FILES = 50
ABSOLUTE_PATH_RE = re.compile(r"(?<![A-Za-z0-9_.-])/(?:[A-Za-z0-9_.+~-]+/)+[A-Za-z0-9_.+~-]+")


def read_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    return payload if isinstance(payload, dict) else {}


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def slugify_quest_part(value: object) -> str:
    text = str(value or "").lower()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text or "run"


def default_quest_id(run_id: str, arm: str, seed: int) -> str:
    digest = hashlib.sha1(run_id.encode("utf-8")).hexdigest()[:12]
    parts = [part for part in run_id.split("__") if part]
    outcome = parts[1] if len(parts) > 1 else "outcome"
    task = parts[3] if len(parts) > 3 else "task"
    candidate = "-".join(
        [
            "egab",
            slugify_quest_part(outcome),
            slugify_quest_part(task)[:24],
            slugify_quest_part(arm),
            f"seed{seed}",
            digest,
        ]
    )
    return candidate[:MAX_QUEST_ID_LENGTH].rstrip("-")


def runner_env_key(runner: str) -> str:
    normalized = re.sub(r"[^A-Za-z0-9]+", "_", str(runner or "").upper()).strip("_")
    return f"DS_{normalized}_BINARY" if normalized else "DS_RUNNER_BINARY"


def default_runner_binary(runner: str) -> Path | None:
    normalized = str(runner or "").strip().lower()
    if normalized != "codex":
        return None
    for raw in [
        os.environ.get("DS_CODEX_BINARY"),
        os.environ.get("DEEPSCIENTIST_CODEX_BINARY"),
        shutil.which("codex"),
        "/workspace/air/node/bin/codex",
        "/workspace/.local/npm-global/bin/codex",
    ]:
        if not raw:
            continue
        path = Path(raw).expanduser()
        if path.is_file():
            return path if path.is_absolute() else path.absolute()
    return None


def apply_runner_binary_env(env: dict[str, str], *, runner: str, runner_binary: Path | None) -> str:
    selected = runner_binary.expanduser() if runner_binary else default_runner_binary(runner)
    if selected is None:
        return ""
    selected = selected if selected.is_absolute() else selected.absolute()
    key = runner_env_key(runner)
    env[key] = str(selected)
    env["PATH"] = str(selected.parent) + os.pathsep + env.get("PATH", "")
    return str(selected)


def default_cuda_preload_library() -> Path | None:
    candidates = [os.environ.get(CUDA_PRELOAD_ENV), *DEFAULT_CUDA_PRELOAD_CANDIDATES]
    for raw in candidates:
        if not raw:
            continue
        path = Path(raw).expanduser()
        if path.is_file():
            return path if path.is_absolute() else path.absolute()
    return None


def prepend_env_token(env: dict[str, str], key: str, value: str, separator: str) -> None:
    existing = env.get(key, "").strip()
    tokens = [token for token in existing.split(separator) if token]
    if value in tokens:
        return
    env[key] = value if not existing else value + separator + existing


def detect_torch_cuda_device_count(env: dict[str, str] | None = None) -> int | None:
    try:
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "import torch; print(torch.cuda.device_count() if torch.cuda.is_available() else 0)",
            ],
            env=env,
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


def cuda_device_validation_error(device: str, visible_device_count: int | None) -> str:
    normalized = str(device).strip()
    if visible_device_count is None or visible_device_count <= 0 or not normalized.isdigit():
        return ""
    index = int(normalized)
    if index < visible_device_count:
        return ""
    valid = ", ".join(str(i) for i in range(visible_device_count))
    return (
        f"assigned CUDA device {index} is not visible to this process; "
        f"visible CUDA device indices are: {valid}"
    )


def apply_cuda_runtime_env(env: dict[str, str], *, workspace: Path) -> dict[str, str]:
    triton_cache_dir = workspace / ".triton_cache"
    triton_cache_dir.mkdir(parents=True, exist_ok=True)
    env["TRITON_CACHE_DIR"] = str(triton_cache_dir)
    summary = {
        "triton_cache_dir": str(triton_cache_dir),
        "cuda_preload_library": "",
        "cuda_library_path": "",
    }
    preload_library = default_cuda_preload_library()
    if preload_library is not None:
        selected = str(preload_library)
        prepend_env_token(env, "LD_PRELOAD", selected, " ")
        prepend_env_token(env, "LD_LIBRARY_PATH", str(preload_library.parent), os.pathsep)
        summary["cuda_preload_library"] = selected
        summary["cuda_library_path"] = str(preload_library.parent)
    return summary


def remove_if_exists(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.exists():
        shutil.rmtree(path)


def copytree_clean(source: Path, target: Path, overwrite: bool) -> None:
    if target.exists():
        if not overwrite:
            raise FileExistsError(f"target already exists; use --overwrite: {target}")
        shutil.rmtree(target)
    ignore = shutil.ignore_patterns(
        ".git",
        "__pycache__",
        ".pytest_cache",
        "agent_brief.md",
        "policy_ir.json",
        "free_text_brief.md",
        "evidence_registry.json",
        "memo_for_review.md",
        "reviewed_memo_v2.md",
        "balanced_agent_brief.md",
        "arm_artifacts",
    )
    shutil.copytree(source, target, ignore=ignore)


def is_probe_text_file(path: Path) -> bool:
    return path.suffix.lower() in PROBE_TEXT_SUFFIXES


def display_probe_path(path: Path, root: Path) -> str:
    try:
        return str(path.resolve().relative_to(root.resolve()))
    except ValueError:
        return str(path)


def scan_absolute_path_refs(benchmark_root: Path) -> list[dict[str, Any]]:
    refs: dict[str, dict[str, Any]] = {}
    scanned = 0
    for path in sorted(benchmark_root.rglob("*")):
        if scanned >= PROBE_MAX_TEXT_FILES:
            break
        if not path.is_file() or not is_probe_text_file(path):
            continue
        try:
            if path.stat().st_size > PROBE_MAX_TEXT_BYTES:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        scanned += 1
        for match in ABSOLUTE_PATH_RE.finditer(text):
            prefix = text[max(0, match.start() - 16) : match.start() + 2]
            if "://" in prefix:
                continue
            raw = match.group(0).rstrip(".,:;)\"'")
            if raw.startswith(("/usr/", "/opt/", "/proc/", "/sys/", "/dev/")):
                continue
            entry = refs.setdefault(
                raw,
                {
                    "path": raw,
                    "exists": Path(raw).exists(),
                    "sources": [],
                },
            )
            sources = entry["sources"]
            if isinstance(sources, list) and len(sources) < 5:
                sources.append(display_probe_path(path, benchmark_root))
    return sorted(refs.values(), key=lambda row: str(row["path"]))


def scan_pre_existing_outputs(benchmark_root: Path) -> dict[str, Any]:
    output_root = benchmark_root / "output"
    if not output_root.exists():
        return {"output_dir_exists": False, "sample_files": [], "file_count_sampled": 0}
    sample: list[dict[str, Any]] = []
    count = 0
    for path in sorted(output_root.rglob("*")):
        if not path.is_file():
            continue
        count += 1
        if len(sample) >= PROBE_MAX_OUTPUT_FILES:
            continue
        try:
            size = path.stat().st_size
        except OSError:
            size = 0
        sample.append({"path": display_probe_path(path, benchmark_root), "size_bytes": size})
    return {"output_dir_exists": True, "sample_files": sample, "file_count_sampled": count}


def build_pre_run_readiness_probe(*, benchmark_root: Path, workspace: Path, device: str, task_context: dict[str, Any]) -> dict[str, Any]:
    visible_device_count = detect_torch_cuda_device_count(dict(os.environ))
    device_error = cuda_device_validation_error(device, visible_device_count)
    absolute_refs = scan_absolute_path_refs(benchmark_root)
    missing_refs = [row for row in absolute_refs if row.get("exists") is False]
    pre_existing_outputs = scan_pre_existing_outputs(benchmark_root)
    warnings: list[str] = []
    blockers: list[str] = []
    if device_error:
        blockers.append(device_error)
    if missing_refs:
        warnings.append("benchmark text references absolute paths that are not present in this environment")
    if pre_existing_outputs["output_dir_exists"]:
        warnings.append("benchmark already contains output/ files; treat them as historical, not current measurements")
    metric = str(task_context.get("metric") or "")
    metric_direction = str(task_context.get("metric_direction") or task_context.get("score_direction") or "")
    return {
        "contract_version": "egab.deepscientist_pre_run_readiness.v1",
        "status": "blocked" if blockers else ("warn" if warnings else "ok"),
        "workspace": str(workspace),
        "benchmark_root": str(benchmark_root),
        "assigned_device": str(device),
        "visible_cuda_device_count": visible_device_count,
        "device_error": device_error,
        "primary_metric": metric,
        "metric_direction": metric_direction,
        "absolute_path_references": absolute_refs[:100],
        "missing_absolute_path_references": missing_refs[:50],
        "pre_existing_outputs": pre_existing_outputs,
        "warnings": warnings,
        "blockers": blockers,
        "agent_contract": [
            "Resolve missing model/data assets inside the current quest before reporting baseline or candidate scores.",
            "Do not use pre-existing output/ files as current measurements.",
            "Use only scores emitted by commands run inside this quest workspace.",
        ],
    }


def render_probe_summary(probe: dict[str, Any]) -> list[str]:
    missing = probe.get("missing_absolute_path_references")
    missing_count = len(missing) if isinstance(missing, list) else 0
    outputs = probe.get("pre_existing_outputs") if isinstance(probe.get("pre_existing_outputs"), dict) else {}
    output_count = int(outputs.get("file_count_sampled") or 0)
    lines = [
        "Pre-run readiness:",
        f"- Probe file: `pre_run_readiness.json`",
        f"- Probe status: {probe.get('status', 'unknown')}",
        f"- Visible CUDA device count before slot masking: {probe.get('visible_cuda_device_count')}",
        f"- Missing absolute path reference count: {missing_count}",
        f"- Pre-existing benchmark output file count: {output_count}",
    ]
    warnings = probe.get("warnings") if isinstance(probe.get("warnings"), list) else []
    blockers = probe.get("blockers") if isinstance(probe.get("blockers"), list) else []
    if warnings:
        lines.append("- Probe warnings: " + "; ".join(str(item) for item in warnings[:3]))
    if blockers:
        lines.append("- Probe blockers: " + "; ".join(str(item) for item in blockers[:3]))
    return lines


def task_root_errors(task_root: Path) -> list[str]:
    errors: list[str] = []
    if not task_root.is_dir():
        return [f"task_root is missing or not a directory: {task_root}"]
    for name in sorted(KNOWN_ARM_ARTIFACTS):
        if (task_root / name).exists():
            errors.append(f"task_root contains forbidden EGAB artifact: {name}")
    return errors


def workspace_artifact_errors(workspace: Path, arm: str) -> list[str]:
    errors: list[str] = []
    required = ARM_REQUIRED_FILES.get(arm)
    if required is None:
        return [f"unknown arm: {arm}"]
    for name in required:
        if not (workspace / name).is_file():
            errors.append(f"workspace missing required {arm} artifact: {name}")
    for name in sorted(KNOWN_ARM_ARTIFACTS - set(required)):
        if (workspace / name).exists():
            errors.append(f"workspace contains artifact not allowed for {arm}: {name}")
    if arm != "VERIFIED_POLICY_BRIEF" and (workspace / MOUNT_AUDIT_FILE).exists():
        errors.append(f"workspace contains artifact not allowed for {arm}: {MOUNT_AUDIT_FILE}")
    if arm == "VERIFIED_POLICY_BRIEF" and (workspace / "policy_ir.json").is_file():
        _, policy_errors = validate_policy_ir(workspace / "policy_ir.json")
        errors.extend(f"workspace policy_ir.json contract error: {error}" for error in policy_errors)
        mount_audit = read_json(workspace / MOUNT_AUDIT_FILE)
        if mount_audit:
            selected = mount_audit.get("selected_agent_brief_candidate")
            selected = selected if isinstance(selected, dict) else {}
            if selected.get("status") == "failed":
                audit_errors = selected.get("errors")
                detail = "; ".join(str(item) for item in audit_errors[:5]) if isinstance(audit_errors, list) else "unknown selected-candidate audit failure"
                errors.append(f"workspace selected_agent_brief_candidate audit failed: {detail}")
            repair_audit = selected.get("future_only_repair_spec_audit") if isinstance(selected.get("future_only_repair_spec_audit"), dict) else {}
            action_count = int(repair_audit.get("action_count") or 0)
            if action_count > 0:
                if int(repair_audit.get("spec_count") or 0) < action_count:
                    errors.append("workspace selected_agent_brief_candidate audit lacks repair_spec coverage")
                if repair_audit.get("required_fields_present") is not True:
                    missing = repair_audit.get("missing_fields")
                    detail = ", ".join(str(item) for item in missing[:5]) if isinstance(missing, list) and missing else "unknown missing fields"
                    errors.append(f"workspace selected_agent_brief_candidate repair specs incomplete: {detail}")
                gates = repair_audit.get("validation_gates")
                if not isinstance(gates, list) or not gates:
                    errors.append("workspace selected_agent_brief_candidate repair specs lack validation gates")
    return errors


def copy_arm_inputs(workspace: Path, target: Path, arm: str, overwrite: bool) -> list[str]:
    required = ARM_REQUIRED_FILES[arm]
    if target.exists():
        if not overwrite:
            raise FileExistsError(f"EGAB input dir already exists; use --overwrite: {target}")
        shutil.rmtree(target)
    if not required:
        return []
    target.mkdir(parents=True, exist_ok=True)
    copied: list[str] = []
    for name in required:
        shutil.copy2(workspace / name, target / name)
        copied.append(name)
    return copied


def render_goal(task_context: dict[str, Any], arm: str, budget: str) -> str:
    task = str(task_context.get("task_objective") or task_context.get("task") or "Optimize the provided benchmark task.")
    metric = str(task_context.get("metric") or "the benchmark metric")
    return f"{task} Optimize {metric} under the same benchmark contract using the {arm} condition and {budget}."


def render_message(
    *,
    arm: str,
    budget: str,
    device: str,
    task_context: dict[str, Any],
    copied_artifacts: list[str],
    pre_run_probe: dict[str, Any] | None = None,
) -> str:
    metric = str(task_context.get("metric") or "the benchmark metric")
    metric_direction = str(task_context.get("metric_direction") or task_context.get("score_direction") or "declared direction")
    success_rule = str(task_context.get("success_rule") or "preserve the task evaluator and compare under equal budget")
    allowed = task_context.get("allowed_edits") or []
    forbidden = task_context.get("forbidden_edits") or []
    allowed_text = ", ".join(str(item) for item in allowed) if isinstance(allowed, list) else str(allowed or "")
    forbidden_text = ", ".join(str(item) for item in forbidden) if isinstance(forbidden, list) else str(forbidden or "")
    artifact_lines = {
        "NO_BRIEF": [
            "- No EGAB prior is provided for this arm.",
            "- Do not search for, infer, or use `agent_brief.md`, `policy_ir.json`, or `free_text_brief.md`.",
        ],
        "FREE_TEXT_BRIEF": [
            "- Before proposing routes, read `egab_input/free_text_brief.md` exactly once as prose background.",
            "- Do not look for or use any policy IR or verified route-policy artifact.",
        ],
        "VERIFIED_POLICY_BRIEF": [
            "- Before proposing routes, read `egab_input/agent_brief.md` and then `egab_input/policy_ir.json`.",
            "- Treat `policy_ir.json` as the audit surface for route priority, risks, and claim boundaries.",
        ],
    }[arm]
    copied_text = ", ".join(copied_artifacts) if copied_artifacts else "none"
    probe_lines = render_probe_summary(pre_run_probe or {})
    return "\n".join(
        [
            "You are running one isolated outcome-bound DeepScientist benchmark slot.",
            "",
            "Use the `optimize`/`experiment` loop autonomously: understand the benchmark, establish the original code as the starting comparator, propose ideas, run experiments, inspect results, and iterate within the declared budget.",
            "",
            "Paths:",
            "- Benchmark root: `benchmark/`",
            "- EGAB input dir: `egab_input/` if it exists",
            "- Run contract: `egab_run_contract.json`",
            "- Pre-run readiness probe: `pre_run_readiness.json`",
            "- Final required output: `outcome_result.json` at the quest workspace root",
            "",
            *probe_lines,
            "",
            "Arm contract:",
            f"- Arm: `{arm}`",
            f"- Mounted EGAB files: {copied_text}",
            *artifact_lines,
            "",
            "Benchmark contract:",
            f"- Metric: {metric}",
            f"- Metric direction: {metric_direction}",
            f"- Success rule: {success_rule}",
            f"- Allowed edits: {allowed_text or 'declared in benchmark files'}",
            f"- Forbidden edits: {forbidden_text or 'evaluator, metric parser, data splits, hidden references, and budget'}",
            f"- GPU device: {device}",
            f"- Budget: {budget}",
            "",
            "Execution requirements:",
            "- Work inside `benchmark/`; do not modify the original task root outside the quest.",
            "- Keep the evaluator, metric contract, data split, seeds, and budget comparable across arms.",
            "- Use CUDA only through the assigned device visible in the environment.",
            "- Before running candidates, resolve required baseline assets and model/data paths inside this quest. If examples reference missing absolute paths, download or stage the same public assets under `benchmark/` or a run-local cache and record the command.",
            "- Do not treat historical logs, pre-existing output files, or artifacts from another arm as current measurements; every reported score must come from a command run in this quest.",
            "- If an evaluator emits the declared primary metric and then fails on an optional auxiliary metric, record both facts and use only the declared primary metric for this outcome slot.",
            "- Run a fresh baseline check if needed, then improve from the clean benchmark code.",
            "- Iterate candidate ideas up to the budget; stop earlier only if the benchmark is blocked, invalid, or the route is saturated.",
            "- Record exact commands, changed files, metric values, failures, and the final best candidate.",
            "",
            "`outcome_result.json` must include: run_id, arm, seed, task, metric, metric_direction, best_score, baseline_score if measured, valid, failure_type, command_log_paths, changed_files, and concise_notes.",
        ]
    )


def run_command(command: list[str], *, cwd: Path, env: dict[str, str], log_path: Path) -> dict[str, Any]:
    result = subprocess.run(command, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    write_text(
        log_path,
        "\n".join(
            [
                "$ " + " ".join(command),
                "",
                "# stdout",
                result.stdout,
                "",
                "# stderr",
                result.stderr,
            ]
        ),
    )
    record: dict[str, Any] = {"command": command, "returncode": result.returncode, "log_path": str(log_path)}
    try:
        stdout_json = json.loads(result.stdout)
    except json.JSONDecodeError:
        stdout_json = None
    if isinstance(stdout_json, dict):
        record["stdout_json"] = stdout_json
    return record


def prepare_inputs(args: argparse.Namespace) -> dict[str, Any]:
    arm = args.arm.upper()
    workspace = args.workspace.expanduser().resolve()
    task_root = args.task_root.expanduser().resolve()
    errors = task_root_errors(task_root) + workspace_artifact_errors(workspace, arm)
    if errors:
        return {"status": "failed", "errors": errors}
    workspace.mkdir(parents=True, exist_ok=True)
    input_root = workspace / "deepscientist_input"
    if input_root.exists() and args.overwrite:
        shutil.rmtree(input_root)
    input_root.mkdir(parents=True, exist_ok=True)
    benchmark_root = input_root / "benchmark"
    egab_input = input_root / "egab_input"
    copytree_clean(task_root, benchmark_root, overwrite=args.overwrite)
    copied_artifacts = copy_arm_inputs(workspace, egab_input, arm, overwrite=args.overwrite)
    mount_audit = read_json(workspace / MOUNT_AUDIT_FILE) if arm == "VERIFIED_POLICY_BRIEF" else {}
    task_context = read_json(task_root / "task_context.json")
    pre_run_probe = build_pre_run_readiness_probe(
        benchmark_root=benchmark_root,
        workspace=workspace,
        device=str(args.device),
        task_context=task_context,
    )
    write_json(input_root / "pre_run_readiness.json", pre_run_probe)
    contract = {
        "contract_version": CONTRACT_VERSION,
        "run_id": args.run_id,
        "arm": arm,
        "seed": args.seed,
        "assigned_device": args.device,
        "budget": args.budget,
        "task_root": str(task_root),
        "workspace": str(workspace),
        "benchmark_root": str(benchmark_root),
        "egab_input": str(egab_input) if copied_artifacts else "",
        "mounted_artifacts": copied_artifacts,
        "mount_audit": mount_audit,
        "task_context": task_context,
        "pre_run_readiness": pre_run_probe,
        "claim_boundary": "This run is one benchmark execution slot, not aggregate endpoint evidence.",
    }
    write_json(input_root / "egab_run_contract.json", contract)
    message = render_message(
        arm=arm,
        budget=args.budget,
        device=args.device,
        task_context=task_context,
        copied_artifacts=copied_artifacts,
        pre_run_probe=pre_run_probe,
    )
    write_text(input_root / "deepscientist_message.md", message)
    return {
        "status": "ok",
        "workspace": str(workspace),
        "input_root": str(input_root),
        "benchmark_root": str(benchmark_root),
        "egab_input": str(egab_input) if copied_artifacts else "",
        "copied_artifacts": copied_artifacts,
        "task_context": task_context,
        "pre_run_readiness": pre_run_probe,
        "message": message,
    }


def copy_prepared_inputs_to_quest(input_root: Path, quest_root: Path, overwrite: bool) -> None:
    for name in ["benchmark", "egab_input"]:
        source = input_root / name
        target = quest_root / name
        if not source.exists():
            continue
        if target.exists():
            if not overwrite:
                raise FileExistsError(f"quest target already exists; use --overwrite: {target}")
            remove_if_exists(target)
        if source.is_dir():
            shutil.copytree(source, target)
        else:
            shutil.copy2(source, target)
    for name in ["egab_run_contract.json", "deepscientist_message.md", "pre_run_readiness.json"]:
        shutil.copy2(input_root / name, quest_root / name)


def run_deepscientist(args: argparse.Namespace, prepared: dict[str, Any]) -> dict[str, Any]:
    workspace = args.workspace.expanduser().resolve()
    ds_repo = args.ds_repo.expanduser().resolve()
    if not (ds_repo / "src" / "deepscientist" / "cli.py").is_file():
        return {"status": "failed", "errors": [f"DeepScientist repo not found or invalid: {ds_repo}"]}
    ds_home = workspace / "deepscientist_home"
    if ds_home.exists() and args.overwrite:
        shutil.rmtree(ds_home)
    ds_home.mkdir(parents=True, exist_ok=True)
    requested_quest_id = args.quest_id or default_quest_id(args.run_id, args.arm.upper(), args.seed)
    quest_id = requested_quest_id
    task_context = prepared["task_context"] if isinstance(prepared.get("task_context"), dict) else {}
    goal = render_goal(task_context, args.arm.upper(), args.budget)
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ds_repo / "src") + os.pathsep + env.get("PYTHONPATH", "")
    visible_device_count = detect_torch_cuda_device_count(env)
    device_error = cuda_device_validation_error(str(args.device), visible_device_count)
    if device_error:
        return {
            "status": "failed",
            "errors": [device_error],
            "assigned_device": str(args.device),
            "visible_cuda_device_count": visible_device_count,
        }
    env["CUDA_VISIBLE_DEVICES"] = str(args.device)
    env["DEEPSCIENTIST_HOME"] = str(ds_home)
    resolved_runner_binary = apply_runner_binary_env(env, runner=args.runner, runner_binary=args.runner_binary)
    cuda_runtime_env = apply_cuda_runtime_env(env, workspace=workspace)
    commands: list[dict[str, Any]] = []
    commands.append(
        run_command(
            [
                sys.executable,
                "-m",
                "deepscientist.cli",
                "--home",
                str(ds_home),
                "new",
                goal,
                "--quest-id",
                requested_quest_id,
            ],
            cwd=workspace,
            env=env,
            log_path=workspace / "deepscientist_new.log",
        )
    )
    if commands[-1]["returncode"] != 0:
        return {
            "status": "failed",
            "quest_id": quest_id,
            "requested_quest_id": requested_quest_id,
            "ds_home": str(ds_home),
            "runner_binary": resolved_runner_binary,
            "cuda_runtime_env": cuda_runtime_env,
            "commands": commands,
        }
    new_stdout = commands[-1].get("stdout_json") if isinstance(commands[-1].get("stdout_json"), dict) else {}
    created_quest_id = str(new_stdout.get("quest_id") or requested_quest_id)
    quest_id = created_quest_id
    quest_root = ds_home / "quests" / quest_id
    if not quest_root.is_dir():
        return {
            "status": "failed",
            "quest_id": quest_id,
            "requested_quest_id": requested_quest_id,
            "ds_home": str(ds_home),
            "runner_binary": resolved_runner_binary,
            "cuda_runtime_env": cuda_runtime_env,
            "commands": commands,
            "errors": [f"DeepScientist reported quest_id but quest root is missing: {quest_root}"],
        }
    copy_prepared_inputs_to_quest(Path(str(prepared["input_root"])), quest_root, overwrite=args.overwrite)
    message = (quest_root / "deepscientist_message.md").read_text(encoding="utf-8")
    commands.append(
        run_command(
            [
                sys.executable,
                "-m",
                "deepscientist.cli",
                "--home",
                str(ds_home),
                "run",
                args.skill,
                "--quest-id",
                quest_id,
                "--message",
                message,
                "--runner",
                args.runner,
                "--model",
                args.model,
            ],
            cwd=workspace,
            env=env,
            log_path=workspace / "deepscientist_run.log",
        )
    )
    status = "ok" if commands[-1]["returncode"] == 0 else "failed"
    return {
        "status": status,
        "quest_id": quest_id,
        "requested_quest_id": requested_quest_id,
        "quest_root": str(quest_root),
        "ds_home": str(ds_home),
        "runner_binary": resolved_runner_binary,
        "cuda_runtime_env": cuda_runtime_env,
        "commands": commands,
        "outcome_result": str(quest_root / "outcome_result.json"),
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-root", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--arm", required=True, choices=sorted(ARM_REQUIRED_FILES))
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--device", required=True)
    parser.add_argument("--budget", default="50 rounds")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--quest-id", default="")
    parser.add_argument("--ds-repo", type=Path, default=Path("/workspace/air/DeepScientist-latest"))
    parser.add_argument("--runner", default="codex")
    parser.add_argument("--runner-binary", type=Path)
    parser.add_argument("--model", default="inherit")
    parser.add_argument("--skill", default="optimize", choices=["baseline", "idea", "optimize", "experiment"])
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    prepared = prepare_inputs(args)
    if prepared["status"] != "ok":
        print(json.dumps(prepared, ensure_ascii=False, sort_keys=True))
        return 1
    if args.dry_run:
        result = {
            "status": "ok",
            "dry_run": True,
            "input_root": prepared["input_root"],
            "benchmark_root": prepared["benchmark_root"],
            "egab_input": prepared["egab_input"],
            "copied_artifacts": prepared["copied_artifacts"],
            "message_path": str(Path(str(prepared["input_root"])) / "deepscientist_message.md"),
        }
    else:
        result = run_deepscientist(args, prepared)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
