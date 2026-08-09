#!/usr/bin/env python3
"""Freeze a confirmatory prior experiment before any treatment run starts."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Any

try:
    from scripts.prior_protocol import (
        read_json,
        sha256_file,
        sha256_payload,
        validate_bundle,
        validate_free_text_manifest,
        validate_manifest,
        validate_native_manifest,
        validate_source_snapshots,
        write_json,
    )
except ModuleNotFoundError:
    from prior_protocol import (
        read_json,
        sha256_file,
        sha256_payload,
        validate_bundle,
        validate_free_text_manifest,
        validate_manifest,
        validate_native_manifest,
        validate_source_snapshots,
        write_json,
    )


SPEC_VERSION = "egab.prior_confirmatory_spec.v1"
FREEZE_VERSION = "egab.prior_confirmatory_freeze.v1"
ARMS = ["NATIVE", "FREE_TEXT", "STRUCTURED_PRIOR"]
PRIMARY_ESTIMAND = "STRUCTURED_PRIOR - FREE_TEXT on pre-registered DRIY@h"
ARTIFACT_FIELDS = [
    "task_contract",
    "prior_bundle",
    "structured_prior",
    "structured_manifest",
    "free_text_prior",
    "free_text_manifest",
    "native_manifest",
]
EXECUTION_PATH_FIELDS = ["prompt", "tool_config", "launcher"]
ANALYSIS_PATH_FIELDS = [
    "task_catalog",
    "task_selection_rules",
    "task_cohort",
    "power_plan",
    "pilot_gate",
    "annotation_rubric",
    "exclusion_rules",
]
REVIEW_RANK = {"unreviewed": 0, "proxy_reviewed": 1, "human_reviewed": 2, "abstained": -1}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Bind all confirmatory inputs to one clean Git commit and emit a deterministic arm schedule."
    )
    parser.add_argument("spec", type=Path, help="Study specification using egab.prior_confirmatory_spec.v1.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument(
        "--report-only",
        action="store_true",
        help="Return zero for a valid BLOCKED readiness report.",
    )
    return parser.parse_args(argv)


def nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))


def sha256_hash(value: Any) -> bool:
    if not isinstance(value, str) or not value.startswith("sha256:") or len(value) != 71:
        return False
    return all(character in "0123456789abcdef" for character in value[7:])


def require_keys(value: Any, required: set[str], label: str, errors: list[str]) -> bool:
    if not isinstance(value, dict):
        errors.append(f"{label} must be an object")
        return False
    missing = sorted(required - set(value))
    unexpected = sorted(set(value) - required)
    if missing:
        errors.append(f"{label} is missing fields: {', '.join(missing)}")
    if unexpected:
        errors.append(f"{label} has unexpected fields: {', '.join(unexpected)}")
    return not missing and not unexpected


def require_path_fields(value: dict[str, Any], fields: list[str], label: str, errors: list[str]) -> None:
    for field in fields:
        if not nonempty(value.get(field)):
            errors.append(f"{label}.{field} must be a non-empty repository-relative path")


def validate_spec(spec: Any) -> list[str]:
    errors: list[str] = []
    top_fields = {
        "contract_version",
        "study_id",
        "stage",
        "repository",
        "protocol",
        "arms",
        "primary_estimand",
        "randomization_seed",
        "seeds",
        "execution",
        "analysis",
        "tasks",
    }
    if not require_keys(spec, top_fields, "spec", errors):
        return errors
    if spec.get("contract_version") != SPEC_VERSION:
        errors.append(f"spec.contract_version must be {SPEC_VERSION}")
    if not nonempty(spec.get("study_id")):
        errors.append("spec.study_id must be non-empty")
    if spec.get("stage") != "confirmatory":
        errors.append("spec.stage must be confirmatory")
    if spec.get("arms") != ARMS:
        errors.append(f"spec.arms must equal {ARMS}")
    if spec.get("primary_estimand") != PRIMARY_ESTIMAND:
        errors.append(f"spec.primary_estimand must be {PRIMARY_ESTIMAND!r}")
    if not nonempty(spec.get("protocol")):
        errors.append("spec.protocol must be a non-empty repository-relative path")
    if not nonempty(spec.get("randomization_seed")) or len(spec["randomization_seed"]) < 8:
        errors.append("spec.randomization_seed must contain at least eight characters")

    repository = spec.get("repository")
    if require_keys(repository, {"root"}, "spec.repository", errors):
        if not nonempty(repository.get("root")):
            errors.append("spec.repository.root must be non-empty")
        elif Path(repository["root"]).is_absolute():
            errors.append("spec.repository.root must be relative to the study specification")

    seeds = spec.get("seeds")
    if not isinstance(seeds, list) or not seeds:
        errors.append("spec.seeds must be a non-empty list")
    elif any(not nonempty(seed) for seed in seeds):
        errors.append("spec.seeds must contain non-empty strings")
    elif len(seeds) != len(set(seeds)):
        errors.append("spec.seeds must be unique")

    execution_fields = {
        "agent_id",
        "agent_version",
        "model_id",
        "backend_id",
        "reasoning_setting",
        "prompt",
        "tool_config",
        "launcher",
        "retry_policy",
        "resource_budget",
    }
    execution = spec.get("execution")
    if require_keys(execution, execution_fields, "spec.execution", errors):
        for field in [
            "agent_id",
            "agent_version",
            "model_id",
            "backend_id",
            "reasoning_setting",
            "retry_policy",
        ]:
            if not nonempty(execution.get(field)):
                errors.append(f"spec.execution.{field} must be non-empty")
        require_path_fields(execution, EXECUTION_PATH_FIELDS, "spec.execution", errors)
        resource = execution.get("resource_budget")
        resource_fields = {"wall_clock_seconds", "token_budget", "api_cost_limit", "gpu_hours_limit"}
        if require_keys(resource, resource_fields, "spec.execution.resource_budget", errors):
            if not number(resource.get("wall_clock_seconds")) or resource["wall_clock_seconds"] <= 0:
                errors.append("spec.execution.resource_budget.wall_clock_seconds must be positive")
            token_budget = resource.get("token_budget")
            if not isinstance(token_budget, int) or isinstance(token_budget, bool) or token_budget < 1:
                errors.append("spec.execution.resource_budget.token_budget must be a positive integer")
            for field in ["api_cost_limit", "gpu_hours_limit"]:
                if not number(resource.get(field)) or resource[field] < 0:
                    errors.append(f"spec.execution.resource_budget.{field} must be non-negative")

    analysis_fields = {
        "task_catalog",
        "task_cohort",
        "power_plan",
        "pilot_gate",
        "task_selection_rules",
        "annotation_rubric",
        "exclusion_rules",
        "primary_horizon_fraction",
        "alpha",
        "minimum_families",
        "max_visible_word_delta",
        "minimum_review_status",
    }
    analysis = spec.get("analysis")
    if require_keys(analysis, analysis_fields, "spec.analysis", errors):
        require_path_fields(analysis, ANALYSIS_PATH_FIELDS, "spec.analysis", errors)
        horizon = analysis.get("primary_horizon_fraction")
        if not number(horizon) or not 0 < horizon <= 1:
            errors.append("spec.analysis.primary_horizon_fraction must be in (0, 1]")
        alpha = analysis.get("alpha")
        if not number(alpha) or not 0 < alpha < 1:
            errors.append("spec.analysis.alpha must be in (0, 1)")
        minimum_families = analysis.get("minimum_families")
        if not isinstance(minimum_families, int) or isinstance(minimum_families, bool) or minimum_families < 2:
            errors.append("spec.analysis.minimum_families must be an integer of at least 2")
        word_delta = analysis.get("max_visible_word_delta")
        if not number(word_delta) or not 0 <= word_delta <= 1:
            errors.append("spec.analysis.max_visible_word_delta must be in [0, 1]")
        if analysis.get("minimum_review_status") not in {"proxy_reviewed", "human_reviewed"}:
            errors.append("spec.analysis.minimum_review_status is invalid")

    tasks = spec.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        errors.append("spec.tasks must be a non-empty list")
        return errors
    task_ids: list[str] = []
    artifact_owners: dict[str, str] = {}
    task_fields = {
        "task_id",
        "task_family",
        "cohort_catalog_key",
        "cohort_identity_hash",
        "eligibility_rationale",
        "outcome_blind",
        "workspace_root",
        "budget",
        "artifacts",
        "endpoint",
    }
    for index, task in enumerate(tasks):
        label = f"spec.tasks[{index}]"
        if not require_keys(task, task_fields, label, errors):
            continue
        for field in ["task_id", "task_family", "eligibility_rationale"]:
            if not nonempty(task.get(field)):
                errors.append(f"{label}.{field} must be non-empty")
        for field in ["cohort_catalog_key", "cohort_identity_hash"]:
            if not sha256_hash(task.get(field)):
                errors.append(f"{label}.{field} must be a sha256 hash")
        if nonempty(task.get("task_id")):
            task_ids.append(task["task_id"])
        if task.get("outcome_blind") is not True:
            errors.append(f"{label}.outcome_blind must be true")
        if not nonempty(task.get("workspace_root")):
            errors.append(f"{label}.workspace_root must be a non-empty repository-relative path")
        budget = task.get("budget")
        if require_keys(budget, {"value", "unit"}, f"{label}.budget", errors):
            if not number(budget.get("value")) or budget["value"] <= 0:
                errors.append(f"{label}.budget.value must be positive")
            if not nonempty(budget.get("unit")):
                errors.append(f"{label}.budget.unit must be non-empty")
        artifacts = task.get("artifacts")
        if require_keys(artifacts, set(ARTIFACT_FIELDS), f"{label}.artifacts", errors):
            require_path_fields(artifacts, ARTIFACT_FIELDS, f"{label}.artifacts", errors)
            for field in ARTIFACT_FIELDS:
                raw = artifacts.get(field)
                if not nonempty(raw):
                    continue
                owner = artifact_owners.get(raw)
                if owner is not None:
                    errors.append(f"{label}.artifacts.{field} reuses task artifact {raw!r} from {owner}")
                else:
                    artifact_owners[raw] = task.get("task_id") or label
        endpoint = task.get("endpoint")
        endpoint_fields = {
            "name",
            "unit",
            "direction",
            "practical_effect",
            "harm_threshold",
            "evaluator",
            "parser",
        }
        if require_keys(endpoint, endpoint_fields, f"{label}.endpoint", errors):
            for field in ["name", "unit"]:
                if not nonempty(endpoint.get(field)):
                    errors.append(f"{label}.endpoint.{field} must be non-empty")
            if endpoint.get("direction") not in {"min", "max"}:
                errors.append(f"{label}.endpoint.direction must be min or max")
            for field in ["practical_effect", "harm_threshold"]:
                if not number(endpoint.get(field)) or endpoint[field] < 0:
                    errors.append(f"{label}.endpoint.{field} must be non-negative")
            for field in ["evaluator", "parser"]:
                implementation = endpoint.get(field)
                impl_label = f"{label}.endpoint.{field}"
                if require_keys(implementation, {"id", "path"}, impl_label, errors):
                    if not nonempty(implementation.get("id")):
                        errors.append(f"{impl_label}.id must be non-empty")
                    if not nonempty(implementation.get("path")):
                        errors.append(f"{impl_label}.path must be non-empty")
    if len(task_ids) != len(set(task_ids)):
        errors.append("spec.tasks task_id values must be unique")
    return errors


def git_command(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(root), *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )


def resolve_repository_path(root: Path, raw: str) -> tuple[Path | None, str | None]:
    relative = Path(raw)
    if relative.is_absolute():
        return None, "path must be repository-relative"
    resolved = (root / relative).resolve()
    try:
        resolved.relative_to(root)
    except ValueError:
        return None, "path escapes the declared repository root"
    return resolved, None


def frozen_file(root: Path, raw: str) -> tuple[dict[str, Any], Path | None, list[str]]:
    record: dict[str, Any] = {"path": Path(raw).as_posix(), "sha256": None}
    unresolved = root / Path(raw)
    if unresolved.is_symlink():
        return record, unresolved, ["frozen input must not be a symlink"]
    path, error = resolve_repository_path(root, raw)
    errors: list[str] = []
    if error:
        errors.append(error)
        return record, None, errors
    if path is None or not path.is_file():
        errors.append("file does not exist")
        return record, path, errors
    record["sha256"] = sha256_file(path)
    return record, path, errors


def snapshot_workspace(
    root: Path,
    raw: str,
) -> tuple[dict[str, Any], list[Path], list[str]]:
    record: dict[str, Any] = {
        "root": Path(raw).as_posix(),
        "file_count": 0,
        "sha256": None,
    }
    unresolved = root / Path(raw)
    if unresolved.is_symlink():
        return record, [], ["workspace root must not be a symlink"]
    workspace, error = resolve_repository_path(root, raw)
    if error:
        return record, [], [error]
    if workspace is None or not workspace.is_dir():
        return record, [], ["workspace root does not exist or is not a directory"]
    entries: list[dict[str, str]] = []
    paths: list[Path] = []
    errors: list[str] = []
    for candidate in sorted(workspace.rglob("*")):
        if candidate.is_symlink():
            errors.append(f"workspace contains symlink: {candidate.relative_to(workspace).as_posix()}")
            continue
        if not candidate.is_file():
            continue
        resolved = candidate.resolve()
        try:
            relative = resolved.relative_to(workspace).as_posix()
            resolved.relative_to(root)
        except ValueError:
            errors.append(f"workspace file escapes the frozen roots: {candidate}")
            continue
        paths.append(resolved)
        entries.append({"path": relative, "sha256": sha256_file(resolved)})
    record["file_count"] = len(entries)
    if not entries:
        errors.append("workspace root contains no regular files")
    else:
        record["sha256"] = sha256_payload(entries)
    return record, paths, errors


def add_check(
    checks: list[dict[str, str]],
    blockers: list[str],
    name: str,
    passed: bool,
    detail: str,
) -> None:
    checks.append({"name": name, "status": "pass" if passed else "fail", "detail": detail})
    if not passed:
        blockers.append(f"{name}: {detail}")


def close_enough(left: Any, right: Any) -> bool:
    return number(left) and number(right) and math.isclose(float(left), float(right), rel_tol=0, abs_tol=1e-12)


def schedule_blocks(tasks: list[dict[str, Any]], seeds: list[str], randomization_seed: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for task in tasks:
        for seed in seeds:
            identity = f"{task['task_id']}\0{seed}"
            arm_order = sorted(
                ARMS,
                key=lambda arm: hashlib.sha256(
                    f"{randomization_seed}\0{identity}\0{arm}".encode("utf-8")
                ).hexdigest(),
            )
            block_digest = hashlib.sha256(f"{randomization_seed}\0{identity}".encode("utf-8")).hexdigest()
            rows.append(
                {
                    "block_id": f"block-{block_digest[:16]}",
                    "task_id": task["task_id"],
                    "task_family": task["task_family"],
                    "seed": seed,
                    "arm_order": arm_order,
                    "_order": block_digest,
                }
            )
    rows.sort(key=lambda row: row.pop("_order"))
    return rows


def render_markdown(payload: dict[str, Any]) -> str:
    lines = [
        "# Confirmatory Freeze Report",
        "",
        f"Study: {payload['study_id']}",
        f"Status: {payload['status'].upper()}",
        f"Repository commit: {payload['repository']['commit'] or 'unavailable'}",
        f"Tasks: {payload['counts']['task_count']}",
        f"Matched pairs: {payload['counts']['matched_pair_count']}",
        f"Runs: {payload['counts']['run_count']}",
        "",
    ]
    if payload["blockers"]:
        lines.append("## Blockers")
        lines.append("")
        lines.extend(f"- {blocker}" for blocker in payload["blockers"])
        lines.append("")
    lines.extend(
        [
            "The schedule and hashes are verifier-side. Do not expose sibling-arm",
            "artifacts, freeze metadata, or randomization details to the downstream agent.",
            "",
        ]
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    spec_path = args.spec.expanduser().resolve()
    output = args.output.expanduser().resolve()
    if not spec_path.is_file():
        print(json.dumps({"status": "failed", "errors": [f"spec does not exist: {spec_path}"]}, sort_keys=True))
        return 1
    existing = [path for path in [output, output.with_suffix(".md")] if path.exists()]
    if existing and not args.overwrite:
        print(
            json.dumps(
                {"status": "failed", "errors": ["output exists; pass --overwrite: " + ", ".join(map(str, existing))]},
                sort_keys=True,
            )
        )
        return 1
    try:
        spec = read_json(spec_path)
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "failed", "errors": [str(exc)]}, sort_keys=True))
        return 1
    spec_errors = validate_spec(spec)
    if spec_errors:
        print(json.dumps({"status": "failed", "errors": spec_errors}, sort_keys=True))
        return 1

    repo_raw = spec["repository"]["root"]
    repo_candidate = Path(repo_raw)
    repo_root = (
        (spec_path.parent / repo_candidate).resolve()
        if not repo_candidate.is_absolute()
        else repo_candidate.resolve()
    )
    checks: list[dict[str, str]] = []
    blockers: list[str] = []
    warnings: list[str] = []
    head_commit: str | None = None
    tracked_clean = False
    spec_tracked = False
    tracked_files: set[str] = set()
    spec_rel: str
    try:
        spec_rel = spec_path.relative_to(repo_root).as_posix()
    except ValueError:
        spec_rel = str(spec_path)

    git_root = git_command(repo_root, "rev-parse", "--show-toplevel")
    repository_valid = git_root.returncode == 0 and Path(git_root.stdout.strip()).resolve() == repo_root
    add_check(
        checks,
        blockers,
        "repository_root",
        repository_valid,
        "declared root is the Git top level" if repository_valid else "declared root is not a Git top level",
    )
    if repository_valid:
        head = git_command(repo_root, "rev-parse", "HEAD")
        if head.returncode == 0 and len(head.stdout.strip()) == 40:
            head_commit = head.stdout.strip()
        dirty = git_command(repo_root, "status", "--porcelain", "--untracked-files=no")
        tracked_clean = dirty.returncode == 0 and not dirty.stdout.strip()
        listing = git_command(repo_root, "ls-files", "-z")
        if listing.returncode == 0:
            tracked_files = {item for item in listing.stdout.split("\0") if item}
        spec_tracked = spec_rel in tracked_files
    add_check(
        checks,
        blockers,
        "repository_commit",
        head_commit is not None,
        f"HEAD is {head_commit}" if head_commit else "HEAD commit is unavailable",
    )
    add_check(
        checks,
        blockers,
        "tracked_worktree",
        tracked_clean,
        "tracked files are clean" if tracked_clean else "tracked files differ from HEAD",
    )
    add_check(
        checks,
        blockers,
        "tracked_spec",
        spec_tracked,
        f"{spec_rel} is tracked" if spec_tracked else "study specification is not tracked by HEAD",
    )

    all_existing_paths: list[Path] = [spec_path]
    protocol_record, protocol_path, protocol_errors = frozen_file(repo_root, spec["protocol"])
    if protocol_path and protocol_path.is_file():
        all_existing_paths.append(protocol_path)
    add_check(
        checks,
        blockers,
        "protocol_file",
        not protocol_errors,
        "confirmatory protocol is frozen" if not protocol_errors else "; ".join(protocol_errors),
    )

    execution_output = {
        field: spec["execution"][field]
        for field in ["agent_id", "agent_version", "model_id", "backend_id", "reasoning_setting", "retry_policy"]
    }
    execution_output["resource_budget"] = spec["execution"]["resource_budget"]
    for field in EXECUTION_PATH_FIELDS:
        record, path, errors = frozen_file(repo_root, spec["execution"][field])
        execution_output[field] = record
        if path and path.is_file():
            all_existing_paths.append(path)
        add_check(
            checks,
            blockers,
            f"execution_{field}",
            not errors,
            f"{field} is frozen" if not errors else "; ".join(errors),
        )

    analysis_output: dict[str, Any] = {
        field: spec["analysis"][field]
        for field in [
            "primary_horizon_fraction",
            "alpha",
            "minimum_families",
            "max_visible_word_delta",
            "minimum_review_status",
        ]
    }
    analysis_paths: dict[str, Path | None] = {}
    for field in ANALYSIS_PATH_FIELDS:
        record, path, errors = frozen_file(repo_root, spec["analysis"][field])
        analysis_output[field] = record
        analysis_paths[field] = path
        if path and path.is_file():
            all_existing_paths.append(path)
        add_check(
            checks,
            blockers,
            f"analysis_{field}",
            not errors,
            f"{field} is frozen" if not errors else "; ".join(errors),
        )

    task_outputs: list[dict[str, Any]] = []
    for task in spec["tasks"]:
        task_id = task["task_id"]
        workspace_record, workspace_paths, workspace_errors = snapshot_workspace(
            repo_root, task["workspace_root"]
        )
        all_existing_paths.extend(workspace_paths)
        artifact_records: dict[str, dict[str, Any]] = {}
        artifact_paths: dict[str, Path | None] = {}
        task_errors: list[str] = [f"workspace: {error}" for error in workspace_errors]
        for field in ARTIFACT_FIELDS:
            record, path, errors = frozen_file(repo_root, task["artifacts"][field])
            artifact_records[field] = record
            artifact_paths[field] = path
            task_errors.extend(f"{field}: {error}" for error in errors)
            if path and path.is_file():
                all_existing_paths.append(path)

        evaluator_record, evaluator_path, evaluator_errors = frozen_file(
            repo_root, task["endpoint"]["evaluator"]["path"]
        )
        parser_record, parser_path, parser_errors = frozen_file(repo_root, task["endpoint"]["parser"]["path"])
        task_errors.extend(f"evaluator: {error}" for error in evaluator_errors)
        task_errors.extend(f"parser: {error}" for error in parser_errors)
        for path in [evaluator_path, parser_path]:
            if path and path.is_file():
                all_existing_paths.append(path)

        required_paths = [artifact_paths[field] for field in ARTIFACT_FIELDS]
        if all(path is not None and path.is_file() for path in required_paths):
            try:
                bundle = read_json(artifact_paths["prior_bundle"])
                task_contract = artifact_paths["task_contract"]
                structured_text = artifact_paths["structured_prior"].read_text(encoding="utf-8")
                free_text = artifact_paths["free_text_prior"].read_text(encoding="utf-8")
                structured_manifest = read_json(artifact_paths["structured_manifest"])
                free_text_manifest = read_json(artifact_paths["free_text_manifest"])
                native_manifest = read_json(artifact_paths["native_manifest"])
                bundle_validation = validate_bundle(bundle)
                snapshot_validation = validate_source_snapshots(bundle, artifact_paths["prior_bundle"].parent)
                structured_validation = validate_manifest(
                    structured_manifest, bundle, structured_text, task_contract
                )
                prose_validation = validate_free_text_manifest(
                    free_text_manifest,
                    bundle,
                    free_text,
                    task_contract,
                    structured_text,
                    float(spec["analysis"]["max_visible_word_delta"]),
                )
                native_validation = validate_native_manifest(native_manifest, bundle, task_contract)
                for label, result in [
                    ("bundle", bundle_validation),
                    ("source snapshots", snapshot_validation),
                    ("structured manifest", structured_validation),
                    ("free-text manifest", prose_validation),
                    ("native manifest", native_validation),
                ]:
                    task_errors.extend(f"{label}: {error}" for error in result.get("errors", []))
                if bundle.get("task_id") != task_id:
                    task_errors.append("prior bundle task_id does not match the study task_id")
                runtime = bundle.get("runtime") if isinstance(bundle, dict) else None
                if not isinstance(runtime, dict):
                    task_errors.append("prior bundle runtime is unavailable")
                else:
                    if not close_enough(runtime.get("budget"), task["budget"]["value"]):
                        task_errors.append("task budget value does not match the prior bundle")
                    if runtime.get("budget_unit") != task["budget"]["unit"]:
                        task_errors.append("task budget unit does not match the prior bundle")
                review = bundle.get("review") if isinstance(bundle, dict) else None
                review_status = review.get("status") if isinstance(review, dict) else None
                required_review = spec["analysis"]["minimum_review_status"]
                if REVIEW_RANK.get(review_status, -1) < REVIEW_RANK[required_review]:
                    task_errors.append(
                        f"review status {review_status!r} is below required {required_review!r}"
                    )
                if isinstance(bundle, dict) and bundle.get("abstention", {}).get("active") is True:
                    task_errors.append("abstaining bundles cannot enter a confirmatory treatment batch")
                if isinstance(bundle, dict):
                    bundle_root = artifact_paths["prior_bundle"].parent.resolve()
                    for source in bundle.get("sources", []):
                        if not isinstance(source, dict) or not nonempty(source.get("snapshot_path")):
                            continue
                        snapshot = (bundle_root / source["snapshot_path"]).resolve()
                        if snapshot.is_file():
                            all_existing_paths.append(snapshot)
                            artifact_records[f"source_snapshot:{source.get('source_id', 'unknown')}"] = {
                                "path": snapshot.relative_to(repo_root).as_posix(),
                                "sha256": sha256_file(snapshot),
                            }
            except (OSError, UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError) as exc:
                task_errors.append(str(exc))

        endpoint_output = {
            field: task["endpoint"][field]
            for field in ["name", "unit", "direction", "practical_effect", "harm_threshold"]
        }
        endpoint_output["evaluator"] = {
            "id": task["endpoint"]["evaluator"]["id"],
            **evaluator_record,
        }
        endpoint_output["parser"] = {
            "id": task["endpoint"]["parser"]["id"],
            **parser_record,
        }
        task_outputs.append(
            {
                "task_id": task_id,
                "task_family": task["task_family"],
                "cohort_catalog_key": task["cohort_catalog_key"],
                "cohort_identity_hash": task["cohort_identity_hash"],
                "eligibility_rationale": task["eligibility_rationale"],
                "outcome_blind": task["outcome_blind"],
                "workspace_snapshot": workspace_record,
                "budget": task["budget"],
                "artifact_hashes": artifact_records,
                "endpoint": endpoint_output,
            }
        )
        add_check(
            checks,
            blockers,
            f"task_artifacts:{task_id}",
            not task_errors,
            "all task artifacts and three arm profiles are frozen"
            if not task_errors
            else "; ".join(task_errors),
        )

    unique_existing_paths = sorted(set(all_existing_paths))
    untracked: list[str] = []
    for path in unique_existing_paths:
        try:
            relative = path.resolve().relative_to(repo_root).as_posix()
        except ValueError:
            untracked.append(str(path))
            continue
        if relative not in tracked_files:
            untracked.append(relative)
    add_check(
        checks,
        blockers,
        "tracked_frozen_inputs",
        not untracked,
        "all frozen inputs are tracked by HEAD"
        if not untracked
        else "untracked frozen inputs: " + ", ".join(untracked),
    )

    cohort_payload: Any = None
    cohort_path = analysis_paths.get("task_cohort")
    selection_path = analysis_paths.get("task_selection_rules")
    catalog_path = analysis_paths.get("task_catalog")
    try:
        if cohort_path and cohort_path.is_file():
            cohort_payload = read_json(cohort_path)
    except (OSError, json.JSONDecodeError) as exc:
        warnings.append(str(exc))
    selected_rows = cohort_payload.get("selected", []) if isinstance(cohort_payload, dict) else []
    selected_identities = {
        (
            row.get("task_id"),
            row.get("task_family"),
            row.get("catalog_key"),
            row.get("identity_hash"),
        )
        for row in selected_rows
        if isinstance(row, dict)
    }
    study_identities = {
        (
            task["task_id"],
            task["task_family"],
            task["cohort_catalog_key"],
            task["cohort_identity_hash"],
        )
        for task in spec["tasks"]
    }
    cohort_hash_valid = False
    if isinstance(cohort_payload, dict) and nonempty(cohort_payload.get("cohort_hash")):
        unhashed = {key: value for key, value in cohort_payload.items() if key != "cohort_hash"}
        cohort_hash_valid = cohort_payload["cohort_hash"] == sha256_payload(unhashed)
    cohort_counts = cohort_payload.get("counts", {}) if isinstance(cohort_payload, dict) else {}
    cohort_valid = (
        isinstance(cohort_payload, dict)
        and cohort_payload.get("contract_version") == "egab.prior_task_cohort.v1"
        and cohort_payload.get("status") == "ready"
        and cohort_payload.get("launch_eligible") is True
        and cohort_hash_valid
        and selection_path is not None
        and selection_path.is_file()
        and cohort_payload.get("source_spec_hash") == sha256_file(selection_path)
        and catalog_path is not None
        and catalog_path.is_file()
        and cohort_payload.get("source_catalog_hash") == sha256_file(catalog_path)
        and isinstance(selected_rows, list)
        and len(selected_rows) == len(selected_identities)
        and selected_identities == study_identities
        and cohort_counts.get("selected_task_count") == len(spec["tasks"])
    )
    add_check(
        checks,
        blockers,
        "task_cohort_contract",
        cohort_valid,
        "ready outcome-blind cohort hashes and exact selected candidates match the study"
        if cohort_valid
        else "task cohort is missing, blocked, stale, hash-invalid, or does not match study tasks",
    )

    power_payload: Any = None
    gate_payload: Any = None
    power_path = analysis_paths.get("power_plan")
    gate_path = analysis_paths.get("pilot_gate")
    try:
        if power_path and power_path.is_file():
            power_payload = read_json(power_path)
        if gate_path and gate_path.is_file():
            gate_payload = read_json(gate_path)
    except (OSError, json.JSONDecodeError) as exc:
        warnings.append(str(exc))

    power_valid = (
        isinstance(power_payload, dict)
        and power_payload.get("contract_version") == "egab.prior_power_plan.v1"
        and power_payload.get("status") == "ok"
        and isinstance(power_payload.get("recommendation"), dict)
        and isinstance(power_payload.get("design"), dict)
    )
    add_check(
        checks,
        blockers,
        "power_plan_contract",
        power_valid,
        "power plan contract is valid" if power_valid else "power plan is missing or invalid",
    )
    pilot_gates = gate_payload.get("gates", []) if isinstance(gate_payload, dict) else []
    pilot_gate_status = {
        row.get("name"): row.get("status")
        for row in pilot_gates
        if isinstance(row, dict) and nonempty(row.get("name"))
    }
    pilot_valid = (
        isinstance(gate_payload, dict)
        and gate_payload.get("contract_version") == "egab.prior_go_no_go.v1"
        and gate_payload.get("status") == "ok"
        and gate_payload.get("stage") == "pilot"
        and gate_payload.get("recommendation") == "GO"
        and all(
            pilot_gate_status.get(name) == "pass"
            for name in ["contract_gate", "development_gate", "pilot_gate"]
        )
    )
    add_check(
        checks,
        blockers,
        "pilot_gate_contract",
        pilot_valid,
        "pilot gate authorizes confirmation" if pilot_valid else "pilot gate is missing, invalid, or not GO",
    )

    task_count = len(spec["tasks"])
    family_count = len({task["task_family"] for task in spec["tasks"]})
    seed_count = len(spec["seeds"])
    pair_count = task_count * seed_count
    run_count = pair_count * len(ARMS)
    recommended_pairs = None
    minimum_tasks = None
    if power_valid:
        recommended_pairs = power_payload["recommendation"].get("recommended_pairs")
        minimum_tasks = power_payload["recommendation"].get("minimum_tasks")
        warnings.extend(str(item) for item in power_payload.get("warnings", []) if nonempty(item))
    sample_ready = (
        isinstance(recommended_pairs, int)
        and not isinstance(recommended_pairs, bool)
        and pair_count >= recommended_pairs
        and isinstance(minimum_tasks, int)
        and not isinstance(minimum_tasks, bool)
        and task_count >= minimum_tasks
    )
    sample_detail = (
        f"{pair_count} matched pairs across {task_count} tasks; require at least "
        f"{recommended_pairs} pairs and {minimum_tasks} tasks"
    )
    add_check(checks, blockers, "power_target", sample_ready, sample_detail)
    minimum_families = int(spec["analysis"]["minimum_families"])
    family_ready = family_count >= minimum_families
    add_check(
        checks,
        blockers,
        "task_family_coverage",
        family_ready,
        f"{family_count} task families; require at least {minimum_families}",
    )

    thresholds_match = False
    if power_valid and pilot_valid:
        power_design = power_payload["design"]
        gate_parameters = gate_payload.get("parameters", {})
        thresholds_match = all(
            [
                close_enough(power_design.get("practical_effect"), gate_parameters.get("practical_effect")),
                close_enough(power_design.get("harm_threshold"), gate_parameters.get("harm_threshold")),
                close_enough(power_design.get("alpha_two_sided"), spec["analysis"]["alpha"]),
                close_enough(gate_parameters.get("alpha"), spec["analysis"]["alpha"]),
                gate_parameters.get("minimum_families") == spec["analysis"]["minimum_families"],
            ]
        )
    add_check(
        checks,
        blockers,
        "analysis_thresholds",
        thresholds_match,
        "power, pilot gate, and confirmatory alpha/thresholds match"
        if thresholds_match
        else "power, pilot gate, and confirmatory alpha/thresholds do not match",
    )
    if spec["analysis"]["minimum_review_status"] == "proxy_reviewed":
        warnings.append("Confirmatory bundles permit proxy review; report this limitation and retain review traces.")

    schedule = schedule_blocks(spec["tasks"], spec["seeds"], spec["randomization_seed"])
    analysis_output["power_recommendation"] = {
        "recommended_pairs": recommended_pairs,
        "minimum_tasks": minimum_tasks,
    }
    analysis_output["process_practical_effect"] = (
        power_payload.get("design", {}).get("practical_effect") if power_valid else None
    )
    analysis_output["process_harm_threshold"] = (
        power_payload.get("design", {}).get("harm_threshold") if power_valid else None
    )
    analysis_output["randomization_seed_hash"] = sha256_payload(spec["randomization_seed"])

    status = "ready" if not blockers else "blocked"
    payload: dict[str, Any] = {
        "contract_version": FREEZE_VERSION,
        "status": status,
        "launch_authorized": status == "ready",
        "study_id": spec["study_id"],
        "stage": "confirmatory",
        "source_spec": spec_rel,
        "source_spec_hash": sha256_file(spec_path),
        "repository": {
            "root": repo_raw,
            "commit": head_commit,
            "tracked_clean": tracked_clean,
            "spec_tracked": spec_tracked,
        },
        "protocol": protocol_record,
        "arms": ARMS,
        "primary_estimand": PRIMARY_ESTIMAND,
        "counts": {
            "task_count": task_count,
            "task_family_count": family_count,
            "seed_count": seed_count,
            "matched_pair_count": pair_count,
            "run_count": run_count,
        },
        "execution": execution_output,
        "analysis": analysis_output,
        "tasks": task_outputs,
        "schedule": schedule,
        "checks": checks,
        "blockers": blockers,
        "warnings": sorted(set(warnings)),
    }
    payload["freeze_hash"] = sha256_payload(payload)
    write_json(output, payload)
    output.with_suffix(".md").write_text(render_markdown(payload), encoding="utf-8")
    print(
        json.dumps(
            {
                "status": status,
                "launch_authorized": payload["launch_authorized"],
                "study_id": payload["study_id"],
                "blocker_count": len(blockers),
                "freeze_hash": payload["freeze_hash"],
                "output": str(output),
            },
            sort_keys=True,
        )
    )
    if status == "blocked" and not args.report_only:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
