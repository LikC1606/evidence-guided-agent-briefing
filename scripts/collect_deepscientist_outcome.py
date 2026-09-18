#!/usr/bin/env python3
"""Normalize and audit one completed DeepScientist outcome quest."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any


MANIFEST_VERSION = "egab.deepscientist_benchmark_manifest.v1"
AUDIT_VERSION = "egab.deepscientist_post_run_audit.v1"
NORMALIZED_VERSION = "egab.deepscientist_outcome_normalized.v1"


def read_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    return payload if isinstance(payload, dict) else {}


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def normalized_relative_path(raw: object) -> str:
    value = str(raw or "").strip().replace("\\", "/")
    while value.startswith("./"):
        value = value[2:]
    return value.strip("/")


def artifact_trace_text(trace: object) -> str:
    if trace is None:
        return ""
    if isinstance(trace, str):
        return trace
    try:
        return json.dumps(trace, ensure_ascii=False, sort_keys=True)
    except (TypeError, ValueError):
        return str(trace)


def is_allowed_edit(relative_path: str, allowed_edits: list[str]) -> bool:
    for allowed in allowed_edits:
        if relative_path == allowed or relative_path.startswith(allowed + "/"):
            return True
    return False


def build_benchmark_manifest(benchmark_root: Path, task_context: dict[str, Any]) -> dict[str, Any]:
    benchmark_root = benchmark_root.expanduser().resolve()
    raw_allowed = task_context.get("allowed_edits")
    allowed_edits = (
        sorted({normalized_relative_path(item) for item in raw_allowed if normalized_relative_path(item)})
        if isinstance(raw_allowed, list)
        else []
    )
    files: list[dict[str, Any]] = []
    for path in sorted(benchmark_root.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(benchmark_root).as_posix()
        # The per-arm background material plus delivered live memory live under
        # benchmark/egab_input/ and are intentionally excluded from the evaluator
        # content contract so agent-side memory delivery does not trip the
        # immutable-file audit. This subdir is arm/memory wiring, not evaluator code.
        if relative == "egab_input" or relative.startswith("egab_input/"):
            continue
        files.append(
            {
                "path": relative,
                "sha256": sha256_file(path),
                "size_bytes": path.stat().st_size,
                "mutable": is_allowed_edit(relative, allowed_edits),
            }
        )
    content_contract = {
        "allowed_edits": allowed_edits,
        "files": files,
    }
    return {
        "contract_version": MANIFEST_VERSION,
        "benchmark_root": str(benchmark_root),
        "allowed_edits": allowed_edits,
        "file_count": len(files),
        "files": files,
        "benchmark_content_hash": hashlib.sha256(
            json.dumps(content_contract, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest(),
    }


def load_jsonl(path: Path) -> tuple[list[dict[str, Any]], list[str]]:
    rows: list[dict[str, Any]] = []
    errors: list[str] = []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        return [], [f"cannot read evaluation history {path}: {exc}"]
    for line_number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError as exc:
            errors.append(f"{path}:{line_number}: invalid JSON: {exc.msg}")
            continue
        if not isinstance(payload, dict):
            errors.append(f"{path}:{line_number}: evaluation row must be an object")
            continue
        rows.append(payload)
    return rows, errors


def find_evaluation_histories(quest_root: Path) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    for path in sorted(quest_root.rglob("evaluation_history.jsonl")):
        if not path.is_file():
            continue
        rows, errors = load_jsonl(path)
        candidates.append(
            {
                "path": path,
                "rows": rows,
                "errors": errors,
                "row_count": len(rows),
                "mtime_ns": path.stat().st_mtime_ns,
            }
        )
    return candidates


def select_evaluation_history(quest_root: Path) -> tuple[Path | None, list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    candidates = find_evaluation_histories(quest_root)
    if not candidates:
        return None, [], [], ["no evaluation_history.jsonl found under quest root"]
    selected = max(candidates, key=lambda row: (int(row["row_count"]), int(row["mtime_ns"]), str(row["path"])))
    audit_candidates = [
        {
            "path": str(row["path"].relative_to(quest_root)),
            "row_count": row["row_count"],
            "parse_errors": row["errors"],
        }
        for row in candidates
    ]
    errors = list(selected["errors"])
    return selected["path"], list(selected["rows"]), audit_candidates, errors


def execution_benchmark_root(history_path: Path | None, quest_root: Path) -> Path:
    if history_path is not None:
        for parent in [history_path.parent, *history_path.parents]:
            if parent.name == "benchmark":
                return parent
            if parent == quest_root:
                break
    return quest_root / "benchmark"


def metric_direction(value: object) -> str:
    normalized = str(value or "").strip().lower()
    if normalized in {"lower", "lower_is_better", "min", "minimize"}:
        return "lower_is_better"
    if normalized in {"higher", "higher_is_better", "max", "maximize"}:
        return "higher_is_better"
    return normalized


def finite_number(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def evaluation_score(row: dict[str, Any], metric: str) -> float | None:
    for value in [row.get(metric), row.get("score")]:
        number = finite_number(value)
        if number is not None:
            return number
    metrics = row.get("metrics")
    if isinstance(metrics, dict):
        number = finite_number(metrics.get(metric))
        if number is not None:
            return number
    return None


def evaluation_candidate(row: dict[str, Any]) -> dict[str, Any] | None:
    for key in ["candidate", "config"]:
        value = row.get(key)
        if isinstance(value, dict):
            return value
    return None


def changed_field_count(baseline: dict[str, Any] | None, candidate: dict[str, Any] | None) -> int | None:
    if baseline is None or candidate is None:
        return None
    keys = set(baseline) | set(candidate)
    return sum(1 for key in keys if baseline.get(key) != candidate.get(key))


def normalize_evaluations(rows: list[dict[str, Any]], *, metric: str, seed: int) -> tuple[list[dict[str, Any]], list[str]]:
    normalized: list[dict[str, Any]] = []
    errors: list[str] = []
    baseline_candidate = evaluation_candidate(rows[0]) if rows else None
    for position, row in enumerate(rows):
        score = evaluation_score(row, metric)
        if score is None:
            errors.append(f"evaluation row {position} lacks finite metric {metric}")
        row_seed = row.get("seed")
        if row_seed is None:
            errors.append(f"evaluation row {position} lacks seed")
        elif str(row_seed) != str(seed):
            errors.append(f"evaluation row {position} seed {row_seed} does not match run seed {seed}")
        candidate = evaluation_candidate(row)
        normalized.append(
            {
                "evaluation_index": row.get("evaluation_index", position),
                "kind": str(row.get("kind") or ("baseline" if position == 0 else "candidate")),
                "seed": row_seed,
                "score": score,
                "candidate_id": row.get("candidate_id"),
                "candidate": candidate,
                "changed_field_count_from_baseline": changed_field_count(baseline_candidate, candidate),
                "raw": row,
            }
        )
    return normalized, errors


def best_evaluation(evaluations: list[dict[str, Any]], direction: str) -> dict[str, Any] | None:
    valid = [row for row in evaluations if finite_number(row.get("score")) is not None]
    if not valid:
        return None
    reverse = direction == "higher_is_better"
    return sorted(valid, key=lambda row: float(row["score"]), reverse=reverse)[0]


def immutable_file_audit(manifest: dict[str, Any], execution_root: Path) -> dict[str, Any]:
    errors: list[str] = []
    checked: list[dict[str, Any]] = []
    files = manifest.get("files")
    if not isinstance(files, list):
        return {"status": "failed", "execution_benchmark_root": str(execution_root), "checked_files": [], "errors": ["benchmark manifest lacks files"]}
    resolved_root = execution_root.resolve()
    for row in files:
        if not isinstance(row, dict) or row.get("mutable") is True:
            continue
        relative = normalized_relative_path(row.get("path"))
        path = (execution_root / relative).resolve()
        try:
            path.relative_to(resolved_root)
        except ValueError:
            errors.append(f"manifest path escapes benchmark root: {relative}")
            continue
        actual_hash = sha256_file(path) if path.is_file() else ""
        expected_hash = str(row.get("sha256") or "")
        passed = actual_hash == expected_hash and bool(expected_hash)
        checked.append(
            {
                "path": relative,
                "expected_sha256": expected_hash,
                "actual_sha256": actual_hash,
                "status": "ok" if passed else "failed",
            }
        )
        if not passed:
            errors.append(f"immutable benchmark file changed or missing: {relative}")
    return {
        "status": "ok" if not errors else "failed",
        "execution_benchmark_root": str(execution_root),
        "checked_files": checked,
        "errors": errors,
    }


def budget_audit(
    evaluation_count: int,
    max_evaluations: int,
    *,
    allow_under_completion: bool = False,
) -> dict[str, Any]:
    if max_evaluations <= 0:
        return {
            "status": "not_checked",
            "evaluation_count": evaluation_count,
            "max_evaluations": max_evaluations,
            "errors": ["max_evaluations was not declared"],
        }
    if allow_under_completion:
        # New protocol: max_evaluator_records is an upper bound, not a target.
        # A valid run needs at least a baseline (>=1) and at most the cap.
        if evaluation_count < 1:
            errors = ["evaluation count 0 with allow_under_completion has no baseline"]
        elif evaluation_count <= max_evaluations:
            errors = []
        else:
            errors = [
                f"evaluation count {evaluation_count} exceeds max_evaluations {max_evaluations}"
            ]
    else:
        errors = [] if evaluation_count == max_evaluations else [
            f"evaluation count {evaluation_count} does not equal declared max_evaluations {max_evaluations}"
        ]
    return {
        "status": "ok" if not errors else "failed",
        "evaluation_count": evaluation_count,
        "max_evaluations": max_evaluations,
        "remaining": max_evaluations - evaluation_count,
        "errors": errors,
    }


def collect_outcome(
    *,
    quest_root: Path,
    workspace: Path,
    arm: str,
    seed: int,
    model: str,
    max_evaluations: int,
    benchmark_manifest_path: Path,
    run_contract_path: Path,
    allow_under_completion: bool = False,
) -> dict[str, Any]:
    quest_root = quest_root.expanduser().resolve()
    workspace = workspace.expanduser().resolve()
    outcome_path = quest_root / "outcome_result.json"
    outcome = read_json(outcome_path)
    run_contract = read_json(run_contract_path)
    manifest = read_json(benchmark_manifest_path)
    errors: list[str] = []
    warnings: list[str] = []
    required = [
        "run_id",
        "arm",
        "seed",
        "task",
        "metric",
        "metric_direction",
        "baseline_score",
        "best_score",
        "valid",
        "failure_type",
        "command_log_paths",
        "changed_files",
        "artifact_use_trace",
        "concise_notes",
    ]
    if not outcome:
        errors.append(f"missing or invalid outcome result: {outcome_path}")
    for key in required:
        if key not in outcome:
            errors.append(f"outcome_result.json missing required field: {key}")
    if str(outcome.get("arm") or "") != arm:
        errors.append(f"outcome arm {outcome.get('arm')} does not match expected arm {arm}")
    if str(outcome.get("seed") or "") != str(seed):
        errors.append(f"outcome seed {outcome.get('seed')} does not match expected seed {seed}")
    metric = str(outcome.get("metric") or run_contract.get("task_context", {}).get("metric") or "")
    direction = metric_direction(outcome.get("metric_direction") or run_contract.get("task_context", {}).get("metric_direction"))
    if direction not in {"lower_is_better", "higher_is_better"}:
        errors.append(f"unsupported metric direction: {direction or 'missing'}")
    if outcome.get("valid") is not True and outcome.get("valid") is not False:
        errors.append("outcome valid must be boolean")
    if outcome.get("valid") is True and finite_number(outcome.get("best_score")) is None:
        errors.append("valid outcome lacks finite best_score")

    history_path, rows, history_candidates, history_errors = select_evaluation_history(quest_root)
    errors.extend(history_errors)
    if not rows and isinstance(outcome.get("evaluations"), list):
        rows = [row for row in outcome["evaluations"] if isinstance(row, dict)]
        warnings.append("evaluation history missing; normalized outcome_result.json evaluations instead")
    evaluations, evaluation_errors = normalize_evaluations(rows, metric=metric, seed=seed)
    errors.extend(evaluation_errors)
    selected = best_evaluation(evaluations, direction)
    baseline = next((row for row in evaluations if row["kind"] == "baseline"), evaluations[0] if evaluations else None)
    recomputed_best_score = selected.get("score") if selected else None
    reported_best_score = finite_number(outcome.get("best_score"))
    if reported_best_score is not None and recomputed_best_score is not None and not math.isclose(reported_best_score, float(recomputed_best_score), rel_tol=1e-9, abs_tol=1e-12):
        errors.append(
            f"reported best_score {reported_best_score} does not match evaluation history {recomputed_best_score}"
        )
    reported_baseline = finite_number(outcome.get("baseline_score"))
    recomputed_baseline = finite_number(baseline.get("score")) if baseline else None
    if reported_baseline is not None and recomputed_baseline is not None and not math.isclose(reported_baseline, recomputed_baseline, rel_tol=1e-9, abs_tol=1e-12):
        errors.append(
            f"reported baseline_score {reported_baseline} does not match evaluation history {recomputed_baseline}"
        )

    execution_root = execution_benchmark_root(history_path, quest_root)
    immutable_audit = immutable_file_audit(manifest, execution_root)
    errors.extend(immutable_audit["errors"])
    evaluated_budget = budget_audit(len(evaluations), max_evaluations, allow_under_completion=allow_under_completion)
    errors.extend(evaluated_budget["errors"])
    normalized_model = str(model or "").strip()
    model_audit = {
        "status": "ok",
        "model": normalized_model,
        "errors": [],
    }
    if not normalized_model or normalized_model.lower() == "inherit":
        model_audit["status"] = "failed"
        model_audit["errors"] = ["live outcome model must be an explicit non-inherit model id"]
        errors.extend(model_audit["errors"])

    mounted = run_contract.get("mounted_artifacts")
    mounted = list(mounted) if isinstance(mounted, list) else []
    reported_artifact_use = outcome.get("artifact_use_trace")
    artifact_use = {
        "mounted_artifacts": mounted,
        "agent_reported_trace": reported_artifact_use,
        "status": "reported" if reported_artifact_use is not None else "not_reported",
    }
    if mounted and not reported_artifact_use:
        errors.append("mounted EGAB artifacts lack a non-empty artifact_use_trace")
    trace_text = artifact_trace_text(reported_artifact_use)
    for artifact in mounted:
        if artifact not in trace_text:
            errors.append(f"mounted EGAB artifact missing from artifact_use_trace: {artifact}")

    normalized = {
        "contract_version": NORMALIZED_VERSION,
        "run_id": outcome.get("run_id"),
        "arm": arm,
        "seed": seed,
        "task": outcome.get("task"),
        "metric": metric,
        "metric_direction": direction,
        "baseline_score": recomputed_baseline,
        "best_score": recomputed_best_score,
        "best_candidate": selected.get("candidate") if selected else None,
        "valid": outcome.get("valid") is True and not errors,
        "source_valid": outcome.get("valid"),
        "failure_type": outcome.get("failure_type"),
        "evaluation_count": len(evaluations),
        "evaluations": evaluations,
        "artifact_use": artifact_use,
        "mounted_artifacts": mounted,
        "changed_files": outcome.get("changed_files"),
        "command_log_paths": outcome.get("command_log_paths"),
        "concise_notes": outcome.get("concise_notes"),
        "runner_contract": {
            "runner": run_contract.get("runner"),
            "model": normalized_model,
            "max_evaluations": max_evaluations,
        },
        "source_paths": {
            "quest_root": str(quest_root),
            "outcome_result": str(outcome_path),
            "evaluation_history": str(history_path) if history_path else "",
            "execution_benchmark_root": str(execution_root),
        },
    }
    output_dir = workspace / "normalized"
    normalized_path = output_dir / "outcome_result.json"
    normalized_history_path = output_dir / "evaluation_history.jsonl"
    audit_path = output_dir / "post_run_audit.json"
    write_json(normalized_path, normalized)
    normalized_history_path.parent.mkdir(parents=True, exist_ok=True)
    normalized_history_path.write_text(
        "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in evaluations),
        encoding="utf-8",
    )
    audit = {
        "contract_version": AUDIT_VERSION,
        "status": "ok" if not errors else "failed",
        "errors": errors,
        "warnings": warnings,
        "quest_root": str(quest_root),
        "selected_evaluation_history": str(history_path) if history_path else "",
        "evaluation_history_candidates": history_candidates,
        "immutable_file_audit": immutable_audit,
        "budget_audit": evaluated_budget,
        "model_audit": model_audit,
        "artifact_use_audit": artifact_use,
        "normalized_outcome": str(normalized_path),
        "normalized_evaluation_history": str(normalized_history_path),
    }
    write_json(audit_path, audit)
    return {
        "status": audit["status"],
        "errors": errors,
        "warnings": warnings,
        "normalized_outcome": str(normalized_path),
        "normalized_evaluation_history": str(normalized_history_path),
        "post_run_audit": str(audit_path),
        "selected_evaluation_history": str(history_path) if history_path else "",
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quest-root", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--arm", required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--max-evaluations", type=int, required=True)
    parser.add_argument("--benchmark-manifest", type=Path, required=True)
    parser.add_argument("--run-contract", type=Path, required=True)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    result = collect_outcome(
        quest_root=args.quest_root,
        workspace=args.workspace,
        arm=args.arm,
        seed=args.seed,
        model=args.model,
        max_evaluations=args.max_evaluations,
        benchmark_manifest_path=args.benchmark_manifest,
        run_contract_path=args.run_contract,
    )
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
