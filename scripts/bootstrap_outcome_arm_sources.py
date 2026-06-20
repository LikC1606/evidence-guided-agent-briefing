#!/usr/bin/env python3
"""Build EGAB source bundles for outcome-bound benchmark tasks."""

from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


CONTRACT_VERSION = "egab.outcome_arm_sources.v1"
ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN_TASK_ROOT_ARTIFACTS = {
    "agent_brief.md",
    "balanced_agent_brief.md",
    "evidence_registry.json",
    "free_text_brief.md",
    "memo_for_review.md",
    "policy_ir.json",
    "reviewed_memo_v2.md",
}
TEXT_SUFFIXES = {".md", ".txt", ".json", ".yaml", ".yml", ".py", ".cpp", ".cc", ".c", ".h", ".hpp", ".cu", ".sh"}
DEFAULT_LOCAL_FILES = ["README.md", "AGENTS.md", "json/metric_contract.json"]


def read_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return payload


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or "task"


def compact_text(text: str, limit: int) -> str:
    cleaned = re.sub(r"\s+", " ", text).strip()
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 3].rstrip() + "..."


def load_task_context(task_root: Path) -> dict[str, Any]:
    path = task_root / "task_context.json"
    if not path.is_file():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    return payload if isinstance(payload, dict) else {}


def normalize_task_context(context: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(context)
    if not normalized.get("budget") and normalized.get("budget_rounds"):
        normalized["budget"] = f"{normalized['budget_rounds']} DeepScientist rounds"
    if not normalized.get("task_regime") and normalized.get("execution_mode"):
        normalized["task_regime"] = str(normalized["execution_mode"])
    if not normalized.get("metric_direction") and normalized.get("success_rule"):
        success = str(normalized["success_rule"]).lower()
        if any(term in success for term in ["minimize", "lower", "decrease"]):
            normalized["metric_direction"] = "min"
        elif any(term in success for term in ["maximize", "higher", "increase"]):
            normalized["metric_direction"] = "max"
    return normalized


def normalize_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def safe_read_text(path: Path, limit: int) -> str:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return compact_text(text, limit)


def candidate_local_files(task_root: Path, context: dict[str, Any], max_files: int) -> list[Path]:
    candidates: list[Path] = []
    for relative in DEFAULT_LOCAL_FILES + normalize_list(context.get("local_asset_files")) + normalize_list(context.get("allowed_edits")):
        path = task_root / relative
        if path.is_file() and path.suffix.lower() in TEXT_SUFFIXES:
            candidates.append(path)
        elif path.is_dir():
            for nested in sorted(path.rglob("*")):
                if nested.is_file() and nested.suffix.lower() in TEXT_SUFFIXES:
                    candidates.append(nested)
                    if len(candidates) >= max_files:
                        break
        if len(candidates) >= max_files:
            break
    unique: list[Path] = []
    seen: set[Path] = set()
    for path in candidates:
        resolved = path.resolve()
        if resolved not in seen:
            unique.append(path)
            seen.add(resolved)
        if len(unique) >= max_files:
            break
    return unique


def display_relative(task_root: Path, path: Path) -> str:
    try:
        return str(path.resolve().relative_to(task_root.resolve()))
    except ValueError:
        return str(path)


def evidence_id(task_slug: str, suffix: str) -> str:
    base = re.sub(r"[^A-Z0-9_]+", "_", task_slug.upper()).strip("_") or "TASK"
    return f"E_{base}_{suffix}"


def context_summary(context: dict[str, Any]) -> str:
    fields = {
        "objective": context.get("task_objective") or context.get("task"),
        "benchmark": context.get("benchmark"),
        "metric": context.get("metric"),
        "metric_direction": context.get("metric_direction"),
        "budget": context.get("budget"),
        "task_regime": context.get("task_regime"),
        "allowed_edits": normalize_list(context.get("allowed_edits")),
        "forbidden_edits": normalize_list(context.get("forbidden_edits")),
        "resource_limits": context.get("resource_limits"),
        "success_rule": context.get("success_rule"),
    }
    return json.dumps(fields, ensure_ascii=False, sort_keys=True)


def build_evidence_registry(task_root: Path, context: dict[str, Any], max_files: int, max_snippet_chars: int) -> list[dict[str, Any]]:
    task_slug = str(context.get("task_slug") or task_root.name)
    task_name = str(context.get("task") or context.get("task_objective") or task_root.name)
    metric = str(context.get("metric") or "declared benchmark metric")
    success_rule = str(context.get("success_rule") or "preserve equal-budget comparability")
    allowed = normalize_list(context.get("allowed_edits"))
    forbidden = normalize_list(context.get("forbidden_edits"))
    resource_limits = str(context.get("resource_limits") or "")
    registry: list[dict[str, Any]] = [
        {
            "evidence_id": evidence_id(task_slug, "CONTRACT"),
            "source": "local_artifact",
            "evidence_type": "support",
            "evidence_subtype": "benchmark_documentation",
            "title": f"{task_name} benchmark contract",
            "abstract": context_summary(context),
            "core_finding": f"The task objective, metric, budget, allowed surfaces, and forbidden surfaces are declared in task_context.json for {task_name}.",
            "route_implication": (
                f"Use task-context constraints to choose one minimal route tied to {metric}; preserve forbidden surfaces "
                f"and evaluate through the original benchmark contract."
            ),
            "failure_implication": "Invalid, crashing, over-budget, or evaluator-changing candidates must be treated as failed attempts and should trigger a route pivot.",
            "claim_implication": "Local task context supports route fit and constraints only; it is not endpoint evidence.",
            "decision_relevance": f"Locks the intervention to {metric} under {success_rule}.",
        },
        {
            "evidence_id": evidence_id(task_slug, "ROUTE_SURFACE"),
            "source": "local_artifact",
            "evidence_type": "implementation",
            "evidence_subtype": "project_documentation",
            "title": f"{task_name} allowed implementation surface",
            "abstract": "Allowed edit surfaces: " + (", ".join(allowed) if allowed else "not declared"),
            "core_finding": "The benchmark exposes concrete local files or components that can be modified without changing evaluator comparability.",
            "route_implication": (
                "Start from the allowed implementation surface and test one concrete mechanism; do not combine unrelated "
                "changes in the first candidate."
            ),
            "failure_implication": "If the allowed surface cannot support the first route without touching forbidden files, pivot rather than expanding scope.",
            "claim_implication": "Implementation feasibility is not proof of metric improvement.",
            "decision_relevance": "Provides the action surface for the downstream research agent.",
        },
        {
            "evidence_id": evidence_id(task_slug, "METRIC"),
            "source": "local_artifact",
            "evidence_type": "support",
            "evidence_subtype": "project_documentation",
            "title": f"{task_name} metric and success rule",
            "abstract": f"Metric: {metric}. Success rule: {success_rule}.",
            "core_finding": "The benchmark metric direction and success rule define how candidate changes must be judged.",
            "route_implication": "Prefer candidates whose mechanism can plausibly move the declared metric under the fixed budget.",
            "failure_implication": "Do not optimize proxy logs, speed, perplexity, or accuracy unless they are the declared endpoint for this task.",
            "claim_implication": "Endpoint claims require completed matched runs; pre-run briefs only define priors.",
            "decision_relevance": "Prevents route choices from drifting away from the metric contract.",
        },
        {
            "evidence_id": evidence_id(task_slug, "RISK"),
            "source": "local_artifact",
            "evidence_type": "limitation",
            "evidence_subtype": "project_documentation",
            "title": f"{task_name} resource and leakage risks",
            "abstract": "Resource limits: " + (resource_limits or "not declared") + ". Forbidden edits: " + (", ".join(forbidden) if forbidden else "not declared"),
            "core_finding": "Resource limits, forbidden edits, and evaluator constraints bound what a valid candidate may do.",
            "route_implication": "Use a small reversible first patch and keep an explicit fallback route for dependency, memory, runtime, or validity failures.",
            "failure_implication": "OOM, missing dependencies, changed metric parsing, altered splits, or hidden evaluator changes invalidate the candidate.",
            "claim_implication": "Risk controls support run validity only, not endpoint superiority.",
            "decision_relevance": "Defines when the downstream agent should stop, repair, or pivot.",
        },
    ]
    for index, path in enumerate(candidate_local_files(task_root, context, max_files), start=1):
        relative = display_relative(task_root, path)
        snippet = safe_read_text(path, max_snippet_chars)
        if not snippet:
            continue
        registry.append(
            {
                "evidence_id": evidence_id(task_slug, f"LOCAL_{index:02d}"),
                "source": "local_artifact",
                "evidence_type": "implementation",
                "evidence_subtype": "project_documentation",
                "title": f"Local task file: {relative}",
                "url": relative,
                "abstract_excerpt": snippet,
                "core_finding": f"`{relative}` is part of the task-local implementation or benchmark contract.",
                "route_implication": (
                    f"Use `{relative}` only when it is within the allowed edit surface; translate its local implementation "
                    "details into one minimal, reversible route."
                ),
                "failure_implication": "Local file evidence can reveal feasibility and constraints, but any patch must still pass the benchmark evaluator.",
                "claim_implication": "Local source inspection is pre-run context, not endpoint evidence.",
                "decision_relevance": f"Grounds candidate generation in the actual benchmark file `{relative}`.",
            }
        )
    return registry


def run_step(name: str, command: list[str]) -> dict[str, Any]:
    result = subprocess.run(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    return {
        "name": name,
        "command": command,
        "returncode": result.returncode,
        "status": "ok" if result.returncode == 0 else "failed",
        "stdout": result.stdout[-4000:],
        "stderr": result.stderr[-4000:],
    }


def task_root_errors(task_root: Path) -> list[str]:
    errors: list[str] = []
    if not task_root.is_dir():
        return [f"task_root is missing or not a directory: {task_root}"]
    for name in sorted(FORBIDDEN_TASK_ROOT_ARTIFACTS):
        if (task_root / name).exists():
            errors.append(f"task_root contains forbidden EGAB artifact: {name}")
    return errors


def unique_task_roots(matrix: dict[str, Any]) -> list[Path]:
    roots: list[Path] = []
    seen: set[Path] = set()
    for run in matrix.get("runs", []):
        if not isinstance(run, dict):
            continue
        task_root_raw = str(run.get("task_root") or "").strip()
        if not task_root_raw:
            continue
        task_root = Path(task_root_raw).expanduser().resolve()
        if task_root not in seen:
            roots.append(task_root)
            seen.add(task_root)
    return roots


def build_source_bundle(
    *,
    task_root: Path,
    source_root: Path,
    overwrite: bool,
    max_files: int,
    max_snippet_chars: int,
) -> dict[str, Any]:
    errors = task_root_errors(task_root)
    if errors:
        return {"status": "failed", "task_root": str(task_root), "artifact_source_root": str(source_root), "errors": errors, "steps": []}
    if source_root.exists():
        if not overwrite:
            return {
                "status": "failed",
                "task_root": str(task_root),
                "artifact_source_root": str(source_root),
                "errors": [f"artifact source root already exists; use --overwrite: {source_root}"],
                "steps": [],
            }
        shutil.rmtree(source_root)
    source_root.mkdir(parents=True)
    context = normalize_task_context(load_task_context(task_root))
    write_json(source_root / "task_context.json", context)
    registry = build_evidence_registry(task_root, context, max_files=max_files, max_snippet_chars=max_snippet_chars)
    write_json(source_root / "evidence_registry.json", registry)
    task = str(context.get("task_objective") or context.get("task") or task_root.name)
    steps = [
        run_step(
            "policy_bundle",
            [
                sys.executable,
                str(ROOT / "scripts" / "score_and_balance_evidence.py"),
                str(source_root),
                "--task",
                task,
                "--write-agent-brief",
            ],
        ),
        run_step(
            "arm_artifacts",
            [
                sys.executable,
                str(ROOT / "scripts" / "generate_arm_artifacts.py"),
                str(source_root),
                "--overwrite",
            ],
        ),
        run_step("verify_policy_ir", [sys.executable, str(ROOT / "scripts" / "verify_policy_ir_artifacts.py"), str(source_root)]),
        run_step("brief_quality", [sys.executable, str(ROOT / "scripts" / "evaluate_agent_brief_quality.py"), str(source_root)]),
    ]
    step_errors = [
        f"{step['name']} failed: {step['stderr'] or step['stdout']}"
        for step in steps
        if step["status"] != "ok"
    ]
    return {
        "status": "ok" if not step_errors else "failed",
        "task_root": str(task_root),
        "artifact_source_root": str(source_root),
        "evidence_count": len(registry),
        "errors": step_errors,
        "steps": steps,
    }


def write_source_map(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = ["task_root", "artifact_source_root", "status", "evidence_count"]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in fields})


def write_markdown(path: Path, report: dict[str, Any]) -> None:
    lines = [
        "# Outcome Arm Sources",
        "",
        f"- Status: `{report['status']}`",
        f"- Task count: `{report['task_count']}`",
        f"- Ready source count: `{report['ready_source_count']}`",
        "",
        "| task root | status | evidence count | source root |",
        "| --- | --- | ---: | --- |",
    ]
    for row in report["sources"]:
        lines.append(f"| {row['task_root']} | {row['status']} | {row.get('evidence_count', 0)} | {row['artifact_source_root']} |")
    errors = [error for row in report["sources"] for error in row.get("errors", [])]
    if errors:
        lines.extend(["", "## Errors", ""])
        lines.extend(f"- {error}" for error in errors[:80])
        if len(errors) > 80:
            lines.append(f"- ... {len(errors) - 80} more errors omitted")
    lines.extend(["", report["claim_boundary"], ""])
    path.write_text("\n".join(lines), encoding="utf-8")


def bootstrap_sources(
    *,
    matrix_json: Path,
    output_dir: Path,
    overwrite: bool,
    max_files: int,
    max_snippet_chars: int,
) -> dict[str, Any]:
    matrix_path = matrix_json.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    matrix = read_json(matrix_path)
    rows: list[dict[str, Any]] = []
    for task_root in unique_task_roots(matrix):
        source_root = output_dir / "sources" / slugify(task_root.name)
        rows.append(
            build_source_bundle(
                task_root=task_root,
                source_root=source_root,
                overwrite=overwrite,
                max_files=max_files,
                max_snippet_chars=max_snippet_chars,
            )
        )
    status = "ok" if rows and all(row["status"] == "ok" for row in rows) else "failed"
    source_map = output_dir / "artifact_sources.csv"
    report_json = output_dir / "outcome_arm_sources.json"
    report_md = output_dir / "outcome_arm_sources.md"
    write_source_map(source_map, rows)
    report = {
        "contract_version": CONTRACT_VERSION,
        "status": status,
        "matrix_json": str(matrix_path),
        "task_count": len(rows),
        "ready_source_count": sum(1 for row in rows if row["status"] == "ok"),
        "artifact_source_map": str(source_map),
        "sources": rows,
        "claim_boundary": (
            "This bootstrap creates pre-run EGAB source bundles from task context and local benchmark artifacts. "
            "It is not endpoint evidence and must not be used to claim positive effect."
        ),
    }
    write_json(report_json, report)
    write_markdown(report_md, report)
    return {
        "status": status,
        "artifact_source_map": str(source_map),
        "source_report": str(report_json),
        "source_report_md": str(report_md),
        "task_count": len(rows),
        "ready_source_count": report["ready_source_count"],
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matrix-json", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--max-local-files", type=int, default=12)
    parser.add_argument("--max-snippet-chars", type=int, default=1600)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    result = bootstrap_sources(
        matrix_json=args.matrix_json,
        output_dir=args.output_dir.expanduser().resolve(),
        overwrite=args.overwrite,
        max_files=args.max_local_files,
        max_snippet_chars=args.max_snippet_chars,
    )
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
