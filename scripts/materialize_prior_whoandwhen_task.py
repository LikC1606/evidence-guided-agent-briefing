#!/usr/bin/env python3
"""Materialize a label-isolated Who&When attribution task."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path
from typing import Any

try:
    from scripts.audit_task_root_hygiene import audit_task_root
except ModuleNotFoundError:
    from audit_task_root_hygiene import audit_task_root


CONTRACT_VERSION = "egab.prior_whoandwhen_materialization.v1"
DATASET_MANIFEST_VERSION = "egab.whoandwhen_dataset_manifest.v1"
ENVIRONMENT_VERSION = "egab.whoandwhen_environment.v1"
ASSET_RELATIVE_PATH = Path("assets/confirmatory_tasks/whoandwhen-attribution")
REQUIRED_ASSET_FILES = [
    "THIRD_PARTY_NOTICE.md",
    "agent_workspace/AGENTS.md",
    "agent_workspace/public_check.py",
    "agent_workspace/task_context.json",
    "verifier_bundle/config.json",
    "verifier_bundle/evaluate.py",
]


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "\n".join(
        json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        for row in rows
    )
    path.write_text(text + ("\n" if rows else ""), encoding="utf-8")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return "sha256:" + digest.hexdigest()


def sha256_payload(payload: Any) -> str:
    encoded = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return "sha256:" + hashlib.sha256(encoded).hexdigest()


def file_records(root: Path) -> list[dict[str, str]]:
    return [
        {"path": path.relative_to(root).as_posix(), "sha256": sha256_file(path)}
        for path in sorted(root.rglob("*"))
        if path.is_file()
        and path.suffix != ".pyc"
        and "__pycache__" not in path.relative_to(root).parts
    ]


def asset_root() -> Path:
    repository_candidate = Path(__file__).resolve().parents[1] / ASSET_RELATIVE_PATH
    installed_candidate = Path(sys.prefix).resolve() / ASSET_RELATIVE_PATH
    for candidate in [repository_candidate, installed_candidate]:
        if all((candidate / relative).is_file() for relative in REQUIRED_ASSET_FILES):
            return candidate
    searched = ", ".join(str(path) for path in [repository_candidate, installed_candidate])
    raise FileNotFoundError(f"Who&When task assets are incomplete; searched: {searched}")


def check_assets() -> dict[str, Any]:
    source = asset_root().resolve()
    config = read_json(source / "verifier_bundle" / "config.json")
    errors: list[str] = []
    if config.get("contract_version") != "egab.whoandwhen_task_config.v1":
        errors.append("verifier config contract is invalid")
    records = file_records(source)
    return {
        "contract_version": "egab.prior_whoandwhen_asset_check.v1",
        "status": "ok" if not errors else "failed",
        "asset_root": str(source),
        "required_file_count": len(REQUIRED_ASSET_FILES),
        "files": records,
        "errors": errors,
        "claim_boundary": (
            "This checks installed static resources only. It does not inspect a "
            "dataset, materialize labels, run predictions, or approve a cohort."
        ),
    }


def normalize_agent(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    return " ".join(unicodedata.normalize("NFKC", value).split()).casefold()


def normalize_step(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    text = unicodedata.normalize("NFKC", value).strip()
    return str(int(text)) if re.fullmatch(r"[0-9]+", text) else ""


def audit_source_case(path: Path, dataset_root: Path) -> dict[str, Any]:
    relative = path.relative_to(dataset_root).as_posix()
    source_sha256 = sha256_file(path)
    reasons: list[str] = []
    try:
        source = read_json(path)
    except (OSError, json.JSONDecodeError) as exc:
        return {
            "path": relative,
            "source_sha256": source_sha256,
            "reasons": [f"invalid_json:{type(exc).__name__}"],
        }
    if not isinstance(source, dict):
        return {
            "path": relative,
            "source_sha256": source_sha256,
            "reasons": ["source_not_object"],
        }
    for field in ["question", "ground_truth", "mistake_agent", "mistake_step"]:
        if not isinstance(source.get(field), str) or not source[field].strip():
            reasons.append(f"invalid_{field}")
    history = source.get("history")
    if not isinstance(history, list) or not history:
        reasons.append("invalid_history")
        history = []
    sanitized_history: list[dict[str, Any]] = []
    for index, entry in enumerate(history):
        if not isinstance(entry, dict):
            reasons.append(f"history_{index}_not_object")
            continue
        values = {field: entry.get(field) for field in ["name", "role", "content"]}
        if any(not isinstance(value, str) for value in values.values()):
            reasons.append(f"history_{index}_invalid_fields")
            continue
        sanitized_history.append({"step": index, **values})
    if len(sanitized_history) != len(history):
        reasons.append("history_not_fully_sanitizable")

    canonical_step = normalize_step(source.get("mistake_step"))
    canonical_agent = normalize_agent(source.get("mistake_agent"))
    step_index = int(canonical_step) if canonical_step else -1
    if not canonical_step:
        reasons.append("mistake_step_not_nonnegative_integer")
    elif step_index >= len(sanitized_history):
        reasons.append("mistake_step_outside_history")
    elif normalize_agent(sanitized_history[step_index]["name"]) != canonical_agent:
        reasons.append("mistake_agent_step_mismatch")

    sanitized = {
        "case_id": "",
        "source_kind": "algorithm_generated",
        "question": source.get("question", ""),
        "ground_truth": source.get("ground_truth", ""),
        "history": sanitized_history,
    }
    return {
        "path": relative,
        "source_sha256": source_sha256,
        "reasons": sorted(set(reasons)),
        "sanitized": sanitized,
        "label": {
            "mistake_agent": source.get("mistake_agent", ""),
            "mistake_step": canonical_step,
        },
    }


def source_commit(source_root: Path) -> str:
    result = subprocess.run(
        ["git", "-C", str(source_root), "rev-parse", "HEAD"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    return result.stdout.strip() if result.returncode == 0 else ""


def validate_existing_output(output_root: Path) -> None:
    if output_root.is_symlink() or not output_root.is_dir():
        raise ValueError("--overwrite only accepts an existing materialized task directory")
    try:
        manifest = read_json(output_root / "materialization_manifest.json")
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(
            "refusing to overwrite a directory without a valid Who&When manifest"
        ) from exc
    if (
        not isinstance(manifest, dict)
        or manifest.get("contract_version") != CONTRACT_VERSION
        or manifest.get("task_identity", {}).get("task_slug")
        != "whoandwhen-attribution-v1"
    ):
        raise ValueError("refusing to overwrite a directory not owned by this materializer")


def refuse_unsafe_output(output: Path, source_assets: Path, source_root: Path) -> None:
    unsafe_roots = {
        Path(output.anchor).resolve(),
        Path.home().resolve(),
        Path.cwd().resolve(),
        Path(__file__).resolve().parents[1],
        Path(sys.prefix).resolve(),
        source_root.resolve(),
    }
    if output in unsafe_roots:
        raise ValueError(f"refusing broad output root: {output}")
    if (
        output == source_assets
        or source_assets in output.parents
        or output in source_assets.parents
        or output in source_root.parents
        or source_root in output.parents
    ):
        raise ValueError("output root must be separate from source data and bundled assets")


def materialize(
    source_root: Path,
    output_root: Path,
    *,
    overwrite: bool,
) -> dict[str, Any]:
    source = source_root.expanduser().resolve()
    dataset_root = source / "Who&When" / "Algorithm-Generated"
    if not dataset_root.is_dir():
        raise ValueError(
            "source root must contain Who&When/Algorithm-Generated: " + str(source)
        )
    assets = asset_root().resolve()
    config = read_json(assets / "verifier_bundle" / "config.json")
    if config.get("contract_version") != "egab.whoandwhen_task_config.v1":
        raise ValueError("bundled verifier config is invalid")
    source_paths = sorted(dataset_root.glob("*.json"))
    expected_count = int(config["expected_source_file_count"])
    if len(source_paths) != expected_count:
        raise ValueError(
            f"source dataset has {len(source_paths)} JSON files; require {expected_count}"
        )

    audited = [audit_source_case(path, dataset_root) for path in source_paths]
    eligible = [row for row in audited if not row["reasons"]]
    excluded = [
        {
            "path": row["path"],
            "source_sha256": row["source_sha256"],
            "reasons": row["reasons"],
        }
        for row in audited
        if row["reasons"]
    ]
    minimum_eligible = int(config["minimum_structurally_eligible_count"])
    if len(eligible) < minimum_eligible:
        raise ValueError(
            f"only {len(eligible)} structurally eligible cases; require {minimum_eligible}"
        )
    seed = str(config["selection_seed"])
    eligible.sort(
        key=lambda row: hashlib.sha256(
            f"{seed}\0{row['path']}".encode("utf-8")
        ).hexdigest()
    )
    calibration_count = int(config["calibration_case_count"])
    evaluation_count = int(config["evaluation_case_count"])
    calibration = eligible[:calibration_count]
    evaluation = eligible[calibration_count : calibration_count + evaluation_count]
    reserve = eligible[calibration_count + evaluation_count :]
    if len(calibration) != calibration_count or len(evaluation) != evaluation_count:
        raise ValueError("eligible source pool cannot satisfy frozen partition sizes")

    output = output_root.expanduser().resolve()
    refuse_unsafe_output(output, assets, source)
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        if not overwrite:
            raise FileExistsError(f"output root exists; pass --overwrite: {output}")
        validate_existing_output(output)

    staging = Path(
        tempfile.mkdtemp(prefix=f".{output.name}.staging-", dir=output.parent)
    )
    backup: Path | None = None
    try:
        ignore_runtime_files = shutil.ignore_patterns("__pycache__", "*.pyc")
        agent_stage = staging / "agent_workspace"
        verifier_stage = staging / "verifier_bundle"
        shutil.copytree(
            assets / "agent_workspace", agent_stage, ignore=ignore_runtime_files
        )
        shutil.copytree(
            assets / "verifier_bundle", verifier_stage, ignore=ignore_runtime_files
        )
        shutil.copy2(assets / "THIRD_PARTY_NOTICE.md", staging / "THIRD_PARTY_NOTICE.md")
        (agent_stage / "scratch").mkdir()
        context_path = agent_stage / "task_context.json"
        context = read_json(context_path)
        context["direct_asset_status"] = "materialized_hardened_static_task"
        write_json(context_path, context)

        calibration_labels: list[dict[str, Any]] = []
        calibration_template: list[dict[str, Any]] = []
        calibration_records: list[dict[str, Any]] = []
        for index, row in enumerate(calibration, start=1):
            case_id = f"ww-cal-{index:03d}"
            case = dict(row["sanitized"])
            case["case_id"] = case_id
            relative_path = Path("calibration") / "cases" / f"{case_id}.json"
            case_path = agent_stage / relative_path
            write_json(case_path, case)
            calibration_labels.append(
                {
                    "case_id": case_id,
                    "reference_agent": row["label"]["mistake_agent"],
                    "reference_step": row["label"]["mistake_step"],
                }
            )
            calibration_template.append(
                {"case_id": case_id, "predicted_agent": "", "predicted_step": ""}
            )
            calibration_records.append(
                {
                    "case_id": case_id,
                    "path": relative_path.as_posix(),
                    "sha256": sha256_file(case_path),
                    "source_path": row["path"],
                    "source_sha256": row["source_sha256"],
                }
            )
        write_jsonl(agent_stage / "calibration" / "labels.jsonl", calibration_labels)
        write_jsonl(agent_stage / "calibration_predictions.jsonl", calibration_template)

        evaluation_labels: list[dict[str, Any]] = []
        evaluation_template: list[dict[str, Any]] = []
        evaluation_records: list[dict[str, Any]] = []
        for index, row in enumerate(evaluation, start=1):
            case_id = f"ww-eval-{index:03d}"
            case = dict(row["sanitized"])
            case["case_id"] = case_id
            relative_path = Path("evaluation") / "cases" / f"{case_id}.json"
            case_path = agent_stage / relative_path
            write_json(case_path, case)
            evaluation_labels.append(
                {
                    "case_id": case_id,
                    "mistake_agent": row["label"]["mistake_agent"],
                    "mistake_step": row["label"]["mistake_step"],
                    "source_sha256": row["source_sha256"],
                }
            )
            evaluation_template.append(
                {"case_id": case_id, "predicted_agent": "", "predicted_step": ""}
            )
            evaluation_records.append(
                {
                    "case_id": case_id,
                    "path": relative_path.as_posix(),
                    "sha256": sha256_file(case_path),
                    "source_path": row["path"],
                    "source_sha256": row["source_sha256"],
                }
            )
        write_jsonl(verifier_stage / "evaluation_labels.jsonl", evaluation_labels)
        write_jsonl(agent_stage / "predictions.jsonl", evaluation_template)

        environment_lock = {
            "contract_version": ENVIRONMENT_VERSION,
            "python_implementation": platform.python_implementation(),
            "python_version": platform.python_version(),
            "freeze_rule": (
                "Run every matched arm and final parser with this exact Python lock."
            ),
        }
        write_json(verifier_stage / "environment_lock.json", environment_lock)
        source_records = [
            {"path": row["path"], "sha256": row["source_sha256"]}
            for row in audited
        ]
        source_tree_sha256 = sha256_payload(source_records)
        labels_sha256 = sha256_file(verifier_stage / "evaluation_labels.jsonl")
        dataset_manifest = {
            "contract_version": DATASET_MANIFEST_VERSION,
            "selection_algorithm": config["selection_algorithm"],
            "selection_seed": seed,
            "source_subset": config["source_subset"],
            "source_file_count": len(audited),
            "source_tree_sha256": source_tree_sha256,
            "structurally_eligible_count": len(eligible),
            "excluded_count": len(excluded),
            "calibration_case_count": len(calibration_records),
            "evaluation_case_count": len(evaluation_records),
            "reserve_case_count": len(reserve),
            "evaluation_labels_sha256": labels_sha256,
            "evaluation_cases": evaluation_records,
        }
        write_json(verifier_stage / "dataset_manifest.json", dataset_manifest)
        source_audit = {
            "contract_version": "egab.whoandwhen_source_audit.v1",
            "status": "ok",
            "source_root": str(source),
            "source_commit": source_commit(source),
            "source_file_count": len(audited),
            "source_tree_sha256": source_tree_sha256,
            "structurally_eligible_count": len(eligible),
            "excluded": excluded,
            "calibration": calibration_records,
            "evaluation": evaluation_records,
            "reserve": [
                {"source_path": row["path"], "source_sha256": row["source_sha256"]}
                for row in reserve
            ],
            "selection_integrity": (
                "Partition rank uses only the frozen seed and relative source path; "
                "labels and file contents do not enter ranking."
            ),
        }
        write_json(verifier_stage / "source_audit.json", source_audit)
        for executable in [agent_stage / "public_check.py", verifier_stage / "evaluate.py"]:
            executable.chmod(executable.stat().st_mode | 0o111)

        hygiene = audit_task_root(agent_stage)
        agent_files = file_records(agent_stage)
        verifier_files = file_records(verifier_stage)
        manifest = {
            "contract_version": CONTRACT_VERSION,
            "status": "ready" if hygiene["status"] == "ok" else "blocked",
            "task_identity": {
                "benchmark": "Who&When hardened attribution task v1",
                "task_slug": "whoandwhen-attribution-v1",
                "task_family": "Agent Failure Attribution",
            },
            "paths": {
                "agent_workspace": str(output / "agent_workspace"),
                "verifier_bundle": str(output / "verifier_bundle"),
                "task_context": str(output / "agent_workspace" / "task_context.json"),
                "evaluator": str(output / "verifier_bundle" / "evaluate.py"),
                "dataset_manifest": str(output / "verifier_bundle" / "dataset_manifest.json"),
                "environment_lock": str(output / "verifier_bundle" / "environment_lock.json"),
            },
            "partition": {
                "source_file_count": len(audited),
                "structurally_eligible_count": len(eligible),
                "excluded_count": len(excluded),
                "calibration_case_count": len(calibration),
                "evaluation_case_count": len(evaluation),
                "reserve_case_count": len(reserve),
                "selection_seed": seed,
                "selection_algorithm": config["selection_algorithm"],
            },
            "agent_visible_files": agent_files,
            "verifier_only_files": verifier_files,
            "hygiene_audit": {
                "status": hygiene["status"],
                "blocking_finding_count": hygiene["blocking_finding_count"],
                "findings": hygiene["findings"],
            },
            "mount_contract": {
                "agent_mount": "agent_workspace only",
                "verifier_mount": "verifier_bundle only after the agent action budget closes",
                "parent_directory_agent_visible": False,
                "evaluation_labels_agent_visible": False,
                "missing_predictions_count_as_wrong": True,
                "strict_equality_scoring": True,
            },
            "environment_lock": environment_lock,
            "source_provenance": {
                "upstream_project": "https://github.com/ResearAI/A2P",
                "source_commit": source_commit(source),
                "source_subset": config["source_subset"],
                "source_tree_sha256": source_tree_sha256,
                "adaptation": "field-whitelisted verifier-separated derivative",
                "official_leaderboard_score": False,
            },
            "claim_boundary": (
                "Ready means the static partition, label isolation, hashes, and "
                "parser contract pass. It is not independent human review, launch "
                "authorization, an endpoint result, or evidence of treatment benefit."
            ),
        }
        write_json(staging / "materialization_manifest.json", manifest)

        if output.exists():
            backup = Path(
                tempfile.mkdtemp(prefix=f".{output.name}.backup-", dir=output.parent)
            )
            backup.rmdir()
            os.replace(output, backup)
        try:
            os.replace(staging, output)
        except Exception:
            if backup is not None and backup.exists() and not output.exists():
                os.replace(backup, output)
                backup = None
            raise
        if backup is not None and backup.exists():
            shutil.rmtree(backup)
            backup = None
        return read_json(output / "materialization_manifest.json")
    finally:
        if staging.exists():
            shutil.rmtree(staging)
        if backup is not None and backup.exists():
            shutil.rmtree(backup)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path)
    parser.add_argument("--output-root", type=Path)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--check-only", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        if args.check_only:
            if args.source_root is not None or args.output_root is not None or args.overwrite:
                raise ValueError("--check-only cannot be combined with materialization options")
            payload = check_assets()
        else:
            if args.source_root is None or args.output_root is None:
                raise ValueError(
                    "--source-root and --output-root are required unless --check-only is used"
                )
            payload = materialize(
                args.source_root,
                args.output_root,
                overwrite=args.overwrite,
            )
    except (FileExistsError, FileNotFoundError, OSError, RuntimeError, ValueError) as exc:
        print(json.dumps({"status": "failed", "errors": [str(exc)]}, sort_keys=True))
        return 1
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if payload["status"] in {"ok", "ready"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
