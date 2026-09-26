#!/usr/bin/env python3
"""Run one outcome-bound benchmark slot through a DeepScientist quest."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import signal
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

import yaml

try:
    from scripts.collect_deepscientist_outcome import build_benchmark_manifest, collect_outcome, sha256_file
    from scripts.validate_egab_contracts import validate_policy_ir
except ModuleNotFoundError:
    from collect_deepscientist_outcome import build_benchmark_manifest, collect_outcome, sha256_file
    from validate_egab_contracts import validate_policy_ir

try:
    from scripts.experimental_memory import MemoryManager
    from scripts.experimentation_ledger import RunLedger
    from scripts.memory_delivery import MemoryDeliveryMonitor
    from scripts.memory_consumption_audit import audit_run, write_delivery_trace
    from scripts.memory_updater import make_codex_updater
except ModuleNotFoundError:
    import importlib
    _mods = {}
    for _name, _mod in (("experimental_memory", "experimental_memory"),
                        ("experimentation_ledger", "experimentation_ledger"),
                        ("memory_delivery", "memory_delivery"),
                        ("memory_consumption_audit", "memory_consumption_audit"),
                        ("memory_updater", "memory_updater")):
        _mods[_name] = importlib.import_module(_mod)
    MemoryManager = _mods["experimental_memory"].MemoryManager
    RunLedger = _mods["experimentation_ledger"].RunLedger
    MemoryDeliveryMonitor = _mods["memory_delivery"].MemoryDeliveryMonitor
    audit_run = _mods["memory_consumption_audit"].audit_run
    write_delivery_trace = _mods["memory_consumption_audit"].write_delivery_trace
    make_codex_updater = _mods["memory_updater"].make_codex_updater

MEMORY_ARMS = {"EGAB_MEMORY", "GENERIC_MEMORY", "EGAB_DYNAMIC", "EGAB_GENERIC_UPDATE", "EGAB_SELECTIVE_UPDATE"}


CONTRACT_VERSION = "egab.deepscientist_outcome_run.v1"
KNOWN_ARM_ARTIFACTS = {
    "agent_brief.md",
    "article.txt",
    "policy_ir.json",
    "free_text_brief.md",
    "route_brief.md",
    "evidence_registry.json",
    "memo_for_review.md",
    "reviewed_memo_v2.md",
    "balanced_agent_brief.md",
    "search_only_brief.md",
    "irrelevant_brief.md",
    "evidence_provenance.json",
    "current_auto.md",
    "reviewed_reference.md",
    "direct_brief.md",
}
ARM_REQUIRED_FILES = {
    "NO_BRIEF": [],
    "NO_TEXT": [],
    "ARTICLE": ["article.txt"],
    "REVERSE_TEXT": ["route_brief.md"],
    "RANDOM_TEXT": ["route_brief.md"],
    "FREE_TEXT_BRIEF": ["free_text_brief.md"],
    "IRRELEVANT_BRIEF": ["irrelevant_brief.md"],
    "SEARCH_ONLY": ["search_only_brief.md"],
    "VERIFIED_POLICY_BRIEF": ["agent_brief.md", "policy_ir.json"],
    "NATIVE": [],
    "STATIC": ["egab_brief.md"],
    "GENERIC_MEMORY": ["egab_brief.md"],
    "EGAB_MEMORY": ["egab_brief.md"],
    "CURRENT_AUTO": ["current_auto.md"],
    "REVIEWED_REFERENCE": ["reviewed_reference.md"],
    "DIRECT_CONTENT": ["direct_brief.md"],
    "EGAB_STATIC": ["agent_brief.md"],
    "EGAB_GENERIC_UPDATE": ["agent_brief.md"],
    "EGAB_DYNAMIC": ["agent_brief.md"],
    "EGAB_SELECTIVE_UPDATE": ["agent_brief.md"],
}
ARM_OPTIONAL_FILES = {
    "FREE_TEXT_BRIEF": ["evidence_provenance.json"],
    "NO_BRIEF": [],
    "NO_TEXT": [],
    "ARTICLE": [],
    "REVERSE_TEXT": [],
    "RANDOM_TEXT": [],
    "IRRELEVANT_BRIEF": [],
    "SEARCH_ONLY": [],
    "VERIFIED_POLICY_BRIEF": [],
    "NATIVE": [],
    "STATIC": [],
    "GENERIC_MEMORY": ["memory_context.md"],
    "EGAB_MEMORY": ["memory_context.md"],
    "CURRENT_AUTO": [],
    "REVIEWED_REFERENCE": [],
    "DIRECT_CONTENT": [],
    "EGAB_STATIC": [],
    "EGAB_GENERIC_UPDATE": ["memory_context.md"],
    "EGAB_DYNAMIC": ["memory_context.md"],
    "EGAB_SELECTIVE_UPDATE": ["memory_context.md"],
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
    # Keep the run-specific digest even when the readable task/arm prefix is
    # longer than DeepScientist's quest-id limit. Without this, retries for
    # long arm names can silently reuse the prior durable quest.
    if len(candidate) > MAX_QUEST_ID_LENGTH:
        suffix = f"-{digest}"
        candidate = f"{candidate[:MAX_QUEST_ID_LENGTH - len(suffix)]}{suffix}"
    return candidate.rstrip("-")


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


def runner_version(runner_binary: Path | None) -> str:
    if runner_binary is None or not runner_binary.is_file():
        return ""
    try:
        result = subprocess.run(
            [str(runner_binary), "--version"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    if result.returncode != 0:
        return ""
    return result.stdout.strip().splitlines()[0] if result.stdout.strip() else ""


def executable_version(executable: Path | None) -> str:
    if executable is None or not executable.is_file():
        return ""
    try:
        result = subprocess.run(
            [str(executable), "--version"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    if result.returncode != 0:
        return ""
    output = result.stdout.strip() or result.stderr.strip()
    return output.splitlines()[0] if output else ""


def default_deepscientist_repo() -> Path:
    candidates: list[Path] = []
    configured = os.environ.get("DEEPSCIENTIST_REPO", "").strip()
    if configured:
        candidates.append(Path(configured).expanduser())
    launcher = shutil.which("ds")
    if launcher:
        node_root = Path(launcher).absolute().parent.parent
        candidates.append(node_root / "lib" / "node_modules" / "@researai" / "deepscientist")
    candidates.append(Path("/workspace/air/DeepScientist-latest"))
    for candidate in candidates:
        if (candidate / "src" / "deepscientist" / "cli.py").is_file():
            return candidate
    return candidates[0] if candidates else Path("/workspace/air/DeepScientist-latest")


def resolve_deepscientist_import_root(ds_repo: Path) -> Path:
    """Return the source root required by DeepScientist prompt resources."""
    source_root = ds_repo.expanduser().resolve() / "src"
    if (source_root / "deepscientist" / "cli.py").is_file():
        return source_root
    raise FileNotFoundError(
        "DeepScientist source checkout is required because its prompt resources live under src; "
        f"not found under {source_root}"
    )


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
        "article.txt",
        "free_text_brief.md",
        "route_brief.md",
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
    optional = ARM_OPTIONAL_FILES.get(arm, [])
    for name in required:
        if not (workspace / name).is_file():
            errors.append(f"workspace missing required {arm} artifact: {name}")
    for name in sorted(KNOWN_ARM_ARTIFACTS - set(required) - set(optional)):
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


def live_execution_contract_errors(args: argparse.Namespace) -> list[str]:
    errors: list[str] = []
    model = str(args.model or "").strip()
    if not model or model.lower() == "inherit":
        errors.append("live DeepScientist runs require an explicit non-inherit --model")
    if int(args.max_evaluations or 0) <= 0:
        errors.append("live DeepScientist runs require a positive --max-evaluations")
    benchmark_python = getattr(args, "benchmark_python", None)
    if benchmark_python is not None and not benchmark_python.expanduser().is_file():
        errors.append(f"benchmark Python executable does not exist: {benchmark_python}")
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
    for name in [*required, *(name for name in ARM_OPTIONAL_FILES.get(arm, []) if (workspace / name).is_file())]:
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
    max_evaluations: int = 0,
    benchmark_python: str = "",
) -> str:
    metric = str(task_context.get("metric") or "the benchmark metric")
    metric_direction = str(task_context.get("metric_direction") or task_context.get("score_direction") or "declared direction")
    success_rule = str(task_context.get("success_rule") or "preserve the task evaluator and compare under equal budget")
    allowed = task_context.get("allowed_edits") or []
    forbidden = task_context.get("forbidden_edits") or []
    allowed_text = ", ".join(str(item) for item in allowed) if isinstance(allowed, list) else str(allowed or "")
    forbidden_text = ", ".join(str(item) for item in forbidden) if isinstance(forbidden, list) else str(forbidden or "")
    free_text_provenance_lines = (
        [
            "- Read `egab_input/evidence_provenance.json` exactly once after the prose brief.",
            "- Use the cited paper source and publication timestamp as provenance evidence for the prose; do not treat recency as evidence of score, route quality, or optimality.",
            "- Name both `free_text_brief.md` and `evidence_provenance.json` in `artifact_use_trace`, including every available source-identity field: title, authors, version, timestamp, and abstract summary when present.",
        ]
        if "evidence_provenance.json" in copied_artifacts
        else []
    )
    artifact_lines = {
        "NO_BRIEF": [
            "- No EGAB prior is provided for this arm.",
            "- Do not search for, infer, or use `agent_brief.md`, `policy_ir.json`, or `free_text_brief.md`.",
        ],
        "NO_TEXT": [
            "- No evidence text or EGAB prior is provided for this arm.",
            "- Do not search for, infer, or use sibling-arm article, route brief, agent brief, or policy artifacts.",
        ],
        "ARTICLE": [
            "- Before proposing routes, read `egab_input/article.txt` exactly once as the source paper.",
            "- This arm receives the paper only: do not look for or use a reviewed memo, route brief, policy IR, or sibling-arm artifact.",
            "- Derive any experiment route from the paper and public benchmark contract without treating paper-reported target results as current endpoint evidence.",
        ],
        "REVERSE_TEXT": [
            "- Before proposing routes, read `egab_input/route_brief.md` exactly once as prose background.",
            "- Preserve its presented route order when choosing interventions; no paper, policy IR, or verified route artifact is available.",
        ],
        "RANDOM_TEXT": [
            "- Before proposing routes, read `egab_input/route_brief.md` exactly once as prose background.",
            "- Use the route statements in their presented order; no paper, policy IR, or verified route artifact is available.",
        ],
        "FREE_TEXT_BRIEF": [
            "- Before proposing routes, read `egab_input/free_text_brief.md` exactly once as prose background.",
            *free_text_provenance_lines,
            "- Do not look for or use any policy IR or verified route-policy artifact.",
        ],
        "VERIFIED_POLICY_BRIEF": [
            "- Before proposing routes, read `egab_input/agent_brief.md` and then `egab_input/policy_ir.json`.",
            "- Treat `policy_ir.json` as the audit surface for route priority, risks, and claim boundaries.",
        ],
        "SEARCH_ONLY": [
            "- Before proposing routes, read `egab_input/search_only_brief.md` exactly once.",
            "- Treat it as unreviewed search evidence; no reviewed memo or verifier-gated policy is available.",
        ],
        "IRRELEVANT_BRIEF": [
            "- Before proposing routes, read `egab_input/irrelevant_brief.md` exactly once.",
            "- This is a negative-control brief. Use only routes that independently fit the benchmark contract.",
        ],
        "NATIVE": [
            "- No external material is provided. Use your own search and reflection capabilities under the benchmark contract.",
        ],
        "STATIC": [
            "- Before proposing routes, read `egab_input/egab_brief.md` exactly once as fixed background material.",
            "- The material is frozen and does not change across proposals.",
        ],
        "GENERIC_MEMORY": [
            "- Before proposing routes, read `egab_input/egab_brief.md` as fixed background material.",
            "- After each committed public evaluation, an updated `egab_input/memory_context.md` is delivered into the next proposal input; use it for your next actions.",
        ],
        "EGAB_MEMORY": [
            "- Before proposing routes, read `egab_input/egab_brief.md` as fixed background material.",
            "- After each committed public evaluation, an updated `egab_input/memory_context.md` (conditional, evidence-referenced memory) is delivered into the next proposal input; use it for your next actions.",
        ],
        "CURRENT_AUTO": [
            "- Before proposing routes, read `egab_input/current_auto.md` exactly once as fixed background material.",
            "- The material is the frozen auto-generated content for this task; use it only as prior knowledge, never as verified endpoint evidence.",
            "- Do not look for or use any reviewed reference, policy IR, or sibling-arm artifact.",
        ],
        "REVIEWED_REFERENCE": [
            "- Before proposing routes, read `egab_input/reviewed_reference.md` exactly once as fixed background material.",
            "- The material is the frozen, reviewed reference template for this task; use it only as prior knowledge, never as verified endpoint evidence.",
            "- Do not look for or use any auto content, policy IR, or sibling-arm artifact.",
        ],
        "DIRECT_CONTENT": [
            "- Before proposing routes, read `egab_input/direct_brief.md` exactly once as fixed background material.",
            "- Use it only as prior knowledge, not as verified endpoint evidence.",
            "- Do not look for any sibling-arm artifact.",
        ],
        "EGAB_STATIC": [
            "- Before proposing routes, read `egab_input/agent_brief.md` exactly once as fixed background material.",
            "- Treat the material as frozen structured content that does not change across proposals.",
            "- Treat each method unit's `source_support_status` and `task_evidence_status` as distinct: source status records what the cited source supports, task evidence status records what is established within this task.",
            "- Do not look for any sibling-arm artifact.",
        ],
        "EGAB_GENERIC_UPDATE": [
            "- Before proposing routes, read `egab_input/agent_brief.md` as fixed background material.",
            "- After each committed public evaluation, an updated `egab_input/memory_context.md` is delivered into the next proposal input; use it for your next actions.",
        ],
        "EGAB_DYNAMIC": [
            "- Before proposing routes, read `egab_input/agent_brief.md` as fixed background material.",
            "- After each committed public evaluation, an updated `egab_input/memory_context.md` (conditional, evidence-referenced memory) is delivered into the next proposal input; use it for your next actions.",
        ],
        "EGAB_SELECTIVE_UPDATE": [
            "- Before proposing routes, read `egab_input/agent_brief.md` as fixed background material.",
            "- A local update is applied only when new feedback is attributable (measurement supports/rebuts a method's condition) and only while budget remains; otherwise the brief is retained unchanged. The delivered `egab_input/memory_context.md` reflects only accepted, attributable changes.",
        ],
    }[arm]
    copied_text = ", ".join(copied_artifacts) if copied_artifacts else "none"
    probe_lines = render_probe_summary(pre_run_probe or {})
    task_slug = str(task_context.get("task_slug") or "").lower()
    task_text = str(task_context.get("task") or task_context.get("task_objective") or "")
    is_yelp = "yelp" in task_slug or "yelp" in task_text.lower()
    if is_yelp:
        scoring_source_lines = [
            "Scoring source (yelp):",
            "- The benchmark writes `calibration_predictions.jsonl` and `submission.jsonl` via `benchmark/train.py`; top-1 accuracy is NOT computed by any script inside `benchmark/`.",
            "- Score each candidate exactly once with the frozen calibration verifier, running from the materialized verifier bundle:",
            "    `cd /run/determined/workdir/data/EGABnew/artifacts/m0-check/yelp-task-v1/calibration_bundle && <benchmark-python> public_check.py --workspace $(pwd)`",
            "- The command reads the current quest workspace's `calibration_predictions.jsonl` (from `$(pwd)/benchmark`) and prints the verifier-derived `top1_accuracy`.",
            "- Use that printed value as the `--metric-value` for `egab_record.py record`. Run `train.py` first so the calibration predictions reflect the candidate, then score, then restore `calibration_predictions.jsonl`/`submission.jsonl` to the frozen manifest baseline if they changed.",
            "- Do NOT treat the absence of an in-benchmark scorer as a blocked benchmark; the verifier above is the required scoring source.",
        ]
    else:
        scoring_source_lines = []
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
            f"- Maximum evaluator records: {max_evaluations if max_evaluations > 0 else 'not declared'}",
            f"- Benchmark Python: {benchmark_python or 'runner environment default'}",
            *scoring_source_lines,
            "",
            "Execution requirements:",
            "- Work inside `benchmark/`; do not modify the original task root outside the quest.",
            "- Keep the evaluator, metric contract, data split, seeds, and budget comparable across arms.",
            "- Use CUDA only through the assigned device visible in the environment.",
            "- Run evaluator commands with the declared Benchmark Python when one is provided; do not install or change benchmark dependencies inside the quest.",
            "- Before running candidates, resolve required baseline assets and model/data paths inside this quest. If examples reference missing absolute paths, download or stage the same public assets under `benchmark/` or a run-local cache and record the command.",
            "- Do not treat historical logs, pre-existing output files, or artifacts from another arm as current measurements; every reported score must come from a command run in this quest.",
            "- If an evaluator emits the declared primary metric and then fails on an optional auxiliary metric, record both facts and use only the declared primary metric for this outcome slot.",
            "- Run a fresh baseline check if needed, then improve from the clean benchmark code.",
            "- This is a matched benchmark slot, not a literature-review task: after verifying the supplied benchmark contract, run the untouched baseline and then the declared atomic candidate evaluations directly. Do not spend the slot on unrelated scouting, broad literature search, or user-preference questions.",
            "- A valid run must produce exactly the declared maximum evaluator records: one untouched baseline followed by distinct atomic candidates.",
            "- The budget is counted from successfully appended records in `benchmark/evaluation_history.jsonl`, not evaluator command attempts. A schema, parser, or atomic-transition rejection appends no record and does not consume the budget; correct the candidate and continue.",
            "- Build each next candidate from the current `benchmark/candidate.json` and change exactly one allowed field. Do not reset another field while making that change.",
            "- If the benchmark is blocked or no legal distinct candidate exists before that count, write an invalid outcome with the failure reason; an early-stopped run cannot enter matched endpoint scoring.",
            "- Record every evaluation with the mounted helper, never by writing JSON by hand. Do NOT hand-edit `benchmark/evaluation_history.jsonl` or `outcome_result.json`; the schema is enforced by the helper and any hand-written file will be treated as invalid.",
            "- To commit one evaluation, run: `python benchmark/egab_record.py record --candidate-id <id> --metric-value <finite number> --kind baseline|candidate` (from the quest workspace root). The first committed record must be the untouched baseline; each later record is one distinct atomic candidate. Pass the metric value exactly as measured by the verifier endpoint for this candidate.",
            "- At the end, write the final outcome with: `python benchmark/egab_record.py finish --artifact-trace '<json array naming every EGAB artifact actually read>' --changed-files '<json array of changed paths>' --command-log-paths '<json array>' --notes '<short run summary>'`. The finish command reads the run contract for run_id/arm/seed/metric and computes baseline/best itself, so the outcome is always schema-correct.",
            "- The helper reads `egab_run_contract.json` next to it to fix the seed/metric/direction; do not pass or override those values.",
            "- For tasks whose benchmark regenerates derived outputs on every train run (for example yelp's `calibration_predictions.jsonl` and `submission.jsonl`): never hand-edit those derived output files. Only edit the training script (`train.py`) that regenerates them, score the candidate, then restore each derived output file to its original frozen content (the manifest-hash baseline) before finishing, so the immutable-file audit passes.",
            "- Record exact commands, changed files, metric values, failures, and the final best candidate.",
            "",
            "`outcome_result.json` must include: run_id, arm, seed, task, metric, metric_direction, baseline_score, best_score, valid, failure_type, command_log_paths, changed_files, artifact_use_trace, and concise_notes.",
            "- `artifact_use_trace` must name every EGAB artifact actually read and state how it affected route or candidate selection; use an explicit empty trace for NO_BRIEF or NO_TEXT.",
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


def run_command_until_outcome(
    command: list[str],
    *,
    cwd: Path,
    env: dict[str, str],
    log_path: Path,
    outcome_path: Path,
    post_outcome_grace_seconds: float,
) -> dict[str, Any]:
    """Run DeepScientist and end a stuck control stage after its required outcome exists."""
    stdout_path = log_path.with_suffix(log_path.suffix + ".stdout.tmp")
    stderr_path = log_path.with_suffix(log_path.suffix + ".stderr.tmp")
    outcome_detected_at: float | None = None
    terminated_after_outcome = False
    started_at = time.monotonic()
    with stdout_path.open("w", encoding="utf-8") as stdout_handle, stderr_path.open(
        "w", encoding="utf-8"
    ) as stderr_handle:
        process = subprocess.Popen(
            command,
            cwd=cwd,
            env=env,
            stdout=stdout_handle,
            stderr=stderr_handle,
            text=True,
            start_new_session=True,
        )
        while process.poll() is None:
            if outcome_path.is_file():
                if outcome_detected_at is None:
                    outcome_detected_at = time.monotonic()
                elif time.monotonic() - outcome_detected_at >= post_outcome_grace_seconds:
                    terminated_after_outcome = True
                    os.killpg(process.pid, signal.SIGTERM)
                    try:
                        process.wait(timeout=30)
                    except subprocess.TimeoutExpired:
                        os.killpg(process.pid, signal.SIGKILL)
                        process.wait(timeout=30)
                    break
            time.sleep(1)
        returncode = process.wait()
    stdout = stdout_path.read_text(encoding="utf-8", errors="replace")
    stderr = stderr_path.read_text(encoding="utf-8", errors="replace")
    stdout_path.unlink(missing_ok=True)
    stderr_path.unlink(missing_ok=True)
    write_text(
        log_path,
        "\n".join(
            [
                "$ " + " ".join(command),
                "",
                f"# terminated_after_outcome: {str(terminated_after_outcome).lower()}",
                f"# elapsed_seconds: {time.monotonic() - started_at:.3f}",
                "",
                "# stdout",
                stdout,
                "",
                "# stderr",
                stderr,
            ]
        ),
    )
    return {
        "command": command,
        "returncode": returncode,
        "log_path": str(log_path),
        "outcome_detected": outcome_detected_at is not None,
        "terminated_after_outcome": terminated_after_outcome,
        "post_outcome_grace_seconds": post_outcome_grace_seconds,
    }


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
    # egab material lives inside the benchmark workdir so the agent's relative
    # ``egab_input/...`` references resolve (agent cwd == quest benchmark root).
    egab_input = benchmark_root / "egab_input"
    copytree_clean(task_root, benchmark_root, overwrite=args.overwrite)
    # Mount the schema-safe recording helper so agents never hand-craft the
    # evaluation_history.jsonl / outcome_result.json (the #1 Stage-A failure cause).
    _egab_record_src = Path(__file__).resolve().parents[1] / "scripts" / "egab_record.py"
    if _egab_record_src.is_file():
        shutil.copy2(_egab_record_src, benchmark_root / "egab_record.py")
    copied_artifacts = copy_arm_inputs(workspace, egab_input, arm, overwrite=args.overwrite)
    mount_audit = read_json(workspace / MOUNT_AUDIT_FILE) if arm == "VERIFIED_POLICY_BRIEF" else {}
    task_context = read_json(task_root / "task_context.json")
    benchmark_manifest = build_benchmark_manifest(benchmark_root, task_context)
    benchmark_manifest_path = input_root / "benchmark_manifest.json"
    write_json(benchmark_manifest_path, benchmark_manifest)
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
        "benchmark_manifest": "benchmark_manifest.json",
        "benchmark_manifest_sha256": sha256_file(benchmark_manifest_path),
        "benchmark_content_hash": benchmark_manifest["benchmark_content_hash"],
        "mount_audit": mount_audit,
        "runner": args.runner,
        "runner_model": args.model,
        "runner_reasoning_effort": args.reasoning_effort,
        "runner_binary": str(args.runner_binary.expanduser().resolve()) if args.runner_binary else "",
        "runner_version": runner_version(args.runner_binary.expanduser().resolve()) if args.runner_binary else "",
        "benchmark_python": str(args.benchmark_python.expanduser().absolute()) if args.benchmark_python else "",
        "benchmark_python_version": executable_version(args.benchmark_python.expanduser().absolute()) if args.benchmark_python else "",
        "max_evaluations": args.max_evaluations,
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
        max_evaluations=args.max_evaluations,
        benchmark_python=str(args.benchmark_python.expanduser().absolute()) if args.benchmark_python else "",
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
        "benchmark_manifest": str(benchmark_manifest_path),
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
    for name in ["egab_run_contract.json", "deepscientist_message.md", "pre_run_readiness.json", "benchmark_manifest.json"]:
        shutil.copy2(input_root / name, quest_root / name)


def configure_deepscientist_runner(ds_home: Path, runner: str, model: str, reasoning_effort: str) -> Path:
    path = ds_home / "config" / "runners.yaml"
    if not path.is_file():
        raise FileNotFoundError(f"DeepScientist runner config is missing after quest creation: {path}")
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"DeepScientist runner config must be an object: {path}")
    runner_config = payload.get(runner)
    if not isinstance(runner_config, dict):
        raise ValueError(f"DeepScientist runner config lacks {runner}: {path}")
    runner_config["model"] = model
    if runner == "codex":
        runner_config["model_reasoning_effort"] = reasoning_effort
        codex_home = os.environ.get("CODEX_HOME")
        if codex_home:
            runner_config["config_dir"] = str(Path(codex_home).expanduser().resolve())
        # A single failed provider request should be surfaced to the collector instead
        # of spending the whole slot on exponential retries.
        runner_config["retry_on_failure"] = False
        runner_config["retry_max_attempts"] = 1
    path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    return path



def _memory_initial_material(quest_root: Path, arm: str) -> str:
    """Return the frozen brief text used as the updater's initial material."""
    if arm in {"EGAB_DYNAMIC", "EGAB_GENERIC_UPDATE", "EGAB_SELECTIVE_UPDATE"}:
        brief = quest_root / "benchmark" / "egab_input" / "agent_brief.md"
    else:
        brief = quest_root / "benchmark" / "egab_input" / "egab_brief.md"
    if brief.is_file():
        return brief.read_text(encoding="utf-8", errors="replace")
    return ""


def _make_memory_monitor(args: argparse.Namespace, quest_root: Path) -> Any:
    """Build a MemoryDeliveryMonitor for EGAB/GENERIC arms, or None otherwise."""
    arm = args.arm.upper()
    if arm not in MEMORY_ARMS:
        return None
    mode = "EGAB_MEMORY" if arm in {"EGAB_MEMORY", "EGAB_DYNAMIC"} else "GENERIC_MEMORY"
    selective = arm == "EGAB_SELECTIVE_UPDATE"
    ledger = RunLedger(
        args.workspace / "memory_state",
        protocol_version=CONTRACT_VERSION,
        candidate_attempt_budget=max(args.max_evaluations - 1, 0),
        max_evaluator_records=args.max_evaluations or 0,
        max_memory_update_calls=max(args.max_evaluations, 0),
    )
    try:
        ledger.init(run_id=args.run_id, arm=arm, dataset_id="", outer_fold=0,
                    split_seed=args.seed, estimator_seed=args.seed)
    except Exception as exc:  # ledger already exists; reuse it
        pass
    manager = MemoryManager(ledger, args.workspace / "memory_state" / "memory_versions", mode=mode)
    updater_model = (getattr(args, "memory_updater_model", None) or getattr(args, "model", None) or "glm-flash")
    manager.updater = make_codex_updater(
        model=updater_model,
        cwd=args.workspace,
        timeout=getattr(args, "updater_timeout_seconds", 120.0) or 120.0,
    )
    early = args.max_evaluations if args.max_evaluations else 0
    threshold = early if early else 0
    monitor = MemoryDeliveryMonitor(
        manager=manager,
        history_path=quest_root / "benchmark" / "evaluation_history.jsonl",
        output_path=quest_root / "benchmark" / "egab_input" / "memory_context.md",
        initial_material=_memory_initial_material(quest_root, arm),
        selective=selective,
        max_evaluations=args.max_evaluations,
    )
    return monitor


def _start_memory_delivery_thread(monitor: Any) -> tuple[threading.Thread, threading.Event]:
    """Start a daemon thread that keeps memory_context.md in sync with the live quest."""
    stop = threading.Event()
    def _run() -> None:
        while not stop.is_set():
            try:
                monitor.poll()
            except Exception:
                pass
            stop.wait(1.0)
    thread = threading.Thread(target=_run, name="memory-delivery", daemon=True)
    thread.start()
    return thread, stop


def run_deepscientist(args: argparse.Namespace, prepared: dict[str, Any]) -> dict[str, Any]:
    workspace = args.workspace.expanduser().resolve()
    contract_errors = live_execution_contract_errors(args)
    if contract_errors:
        return {"status": "failed", "errors": contract_errors}
    ds_repo = args.ds_repo.expanduser().resolve()
    try:
        deepscientist_import_root = resolve_deepscientist_import_root(ds_repo)
    except FileNotFoundError as error:
        return {"status": "failed", "errors": [str(error)]}
    ds_home = workspace / "deepscientist_home"
    if ds_home.exists() and args.overwrite:
        shutil.rmtree(ds_home)
    ds_home.mkdir(parents=True, exist_ok=True)
    requested_quest_id = args.quest_id or default_quest_id(args.run_id, args.arm.upper(), args.seed)
    quest_id = requested_quest_id
    task_context = prepared["task_context"] if isinstance(prepared.get("task_context"), dict) else {}
    goal = render_goal(task_context, args.arm.upper(), args.budget)
    env = dict(os.environ)
    env["PYTHONPATH"] = str(deepscientist_import_root) + os.pathsep + env.get("PYTHONPATH", "")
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
    codex_home = os.environ.get("CODEX_HOME")
    if codex_home:
        resolved_codex_home = Path(codex_home).expanduser().resolve()
        env["CODEX_HOME"] = str(resolved_codex_home)
        if resolved_codex_home.parent != Path.home():
            env["HOME"] = str(resolved_codex_home.parent)
    resolved_runner_binary = apply_runner_binary_env(env, runner=args.runner, runner_binary=args.runner_binary)
    if args.benchmark_python:
        benchmark_python = args.benchmark_python.expanduser().absolute()
        env["EGAB_BENCHMARK_PYTHON"] = str(benchmark_python)
        env["PATH"] = str(benchmark_python.parent) + os.pathsep + env.get("PATH", "")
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
    runner_config_path = configure_deepscientist_runner(
        ds_home,
        args.runner,
        args.model,
        args.reasoning_effort,
    )
    copy_prepared_inputs_to_quest(Path(str(prepared["input_root"])), quest_root, overwrite=args.overwrite)
    message = (quest_root / "deepscientist_message.md").read_text(encoding="utf-8")

    memory_monitor = _make_memory_monitor(args, quest_root)
    memory_thread = None
    memory_stop = None
    if memory_monitor is not None:
        memory_thread, memory_stop = _start_memory_delivery_thread(memory_monitor)
    commands.append(
        run_command_until_outcome(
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
            outcome_path=quest_root / "outcome_result.json",
            post_outcome_grace_seconds=args.post_outcome_grace_seconds,
        )
    )
    run_record = commands[-1]
    outcome_ready = run_record["returncode"] == 0 or (
        run_record.get("terminated_after_outcome") is True and (quest_root / "outcome_result.json").is_file()
    )
    status = "ok" if outcome_ready else "failed"
    collection: dict[str, Any] = {}

    memory_delivery: dict[str, Any] = {}
    if memory_monitor is not None:
        if memory_stop is not None:
            memory_stop.set()
        if memory_thread is not None:
            memory_thread.join(timeout=5)
        memory_delivery = memory_monitor.manifest()
        consumption = audit_run(run_dir=workspace) if status == "ok" else {}
        if consumption:
            try:
                trace_path = write_delivery_trace(workspace, consumption)
                consumption["delivery_trace"] = str(trace_path)
            except Exception:  # trace is best-effort; never fail the run for it
                consumption["delivery_trace"] = None
        memory_delivery["consumption_audit"] = consumption or {"verdict": "unverified"}
    if status == "ok":
        collection = collect_outcome(
            quest_root=quest_root,
            workspace=workspace,
            arm=args.arm.upper(),
            seed=args.seed,
            model=args.model,
            max_evaluations=args.max_evaluations,
            benchmark_manifest_path=quest_root / "benchmark_manifest.json",
            run_contract_path=quest_root / "egab_run_contract.json",
            allow_under_completion=(args.max_evaluations != 3),
        )
        if collection["status"] != "ok":
            status = "failed"
    return {
        "status": status,
        "quest_id": quest_id,
        "requested_quest_id": requested_quest_id,
        "quest_root": str(quest_root),
        "ds_home": str(ds_home),
        "runner_binary": resolved_runner_binary,
        "runner_config": str(runner_config_path),
        "reasoning_effort": args.reasoning_effort,
        "cuda_runtime_env": cuda_runtime_env,
        "commands": commands,
        "outcome_result": str(quest_root / "outcome_result.json"),
        "collection": collection,
        "memory_delivery": memory_delivery,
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
    parser.add_argument("--ds-repo", type=Path, default=default_deepscientist_repo())
    parser.add_argument("--runner", default="codex")
    parser.add_argument("--runner-binary", type=Path)
    parser.add_argument("--model", default="inherit")
    parser.add_argument("--memory-updater-model", default=None,
                        help="model id for the live memory updater (defaults to --model)")
    parser.add_argument("--updater-timeout-seconds", type=float, default=120.0,
                        help="wall-clock cap for one memory updater call (default 120s)")
    parser.add_argument("--reasoning-effort", choices=["low", "medium", "high", "xhigh"], default="xhigh")
    parser.add_argument("--benchmark-python", type=Path)
    parser.add_argument("--max-evaluations", type=int, default=0)
    parser.add_argument("--post-outcome-grace-seconds", type=float, default=120.0)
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
