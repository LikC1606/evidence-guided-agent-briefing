#!/usr/bin/env python3
"""Aggregate DRIY and related process metrics from validated belief ledgers."""

from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

try:
    from scripts.audit_prior_workspace import audit_workspace, validate_workspace_audit
    from scripts.prior_protocol import (
        FREE_TEXT_VERSION,
        MANIFEST_VERSION,
        NATIVE_MANIFEST_VERSION,
        ledger_metrics,
        read_json,
        validate_bundle,
        validate_free_text_manifest,
        validate_ledger,
        validate_ledger_annotation,
        validate_manifest,
        validate_manifest_binding,
        validate_native_manifest,
        validate_source_snapshots,
        write_json,
    )
except ModuleNotFoundError:
    from audit_prior_workspace import audit_workspace, validate_workspace_audit
    from prior_protocol import (
        FREE_TEXT_VERSION,
        MANIFEST_VERSION,
        NATIVE_MANIFEST_VERSION,
        ledger_metrics,
        read_json,
        validate_bundle,
        validate_free_text_manifest,
        validate_ledger,
        validate_ledger_annotation,
        validate_manifest,
        validate_manifest_binding,
        validate_native_manifest,
        validate_source_snapshots,
        write_json,
    )


NUMERIC_METRICS = [
    "driy",
    "weighted_resolution_rate",
    "coverage_rate",
    "matched_contrast_rate",
    "redundant_measurement_rate",
    "post_contradiction_repeat_count",
    "pivot_latency_mean",
    "challenge_count",
    "held_out_count",
    "rival_interaction_card_count",
    "expected_discrimination_mean",
    "actual_discrimination_mean",
]


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Aggregate first-half and full-budget information-efficiency metrics."
    )
    parser.add_argument("run_index", type=Path, help="JSON/JSONL rows with bundle, ledger, and manifest paths.")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--horizon-fraction", type=float, default=0.5)
    parser.add_argument("--primary-arm", default="STRUCTURED_PRIOR")
    parser.add_argument("--comparison-arm", default="FREE_TEXT")
    parser.add_argument(
        "--require-matched",
        action="store_true",
        help="Fail when either primary comparison arm lacks a task/seed counterpart.",
    )
    parser.add_argument(
        "--require-frozen-artifacts",
        action="store_true",
        help="Require task, visible-document, and primary annotation-provenance checks.",
    )
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args(argv)


def load_run_rows(path: Path) -> list[dict[str, Any]]:
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        payload = json.loads(text)
        rows = payload.get("runs") if isinstance(payload, dict) else payload
        if not isinstance(rows, list):
            raise ValueError("run index JSON must be a list or an object with a runs list")
    else:
        rows = [json.loads(line) for line in text.splitlines() if line.strip()]
    if not all(isinstance(row, dict) for row in rows):
        raise ValueError("every run-index row must be an object")
    return rows


def resolve_index_path(index_path: Path, value: Any, field: str) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"run-index field {field} must be a non-empty path")
    path = Path(value)
    return (index_path.parent / path).resolve() if not path.is_absolute() else path.resolve()


def metric_mean(rows: list[dict[str, Any]], field: str) -> float | None:
    values = [float(row[field]) for row in rows if isinstance(row.get(field), (int, float)) and not isinstance(row.get(field), bool)]
    return round(statistics.mean(values), 6) if values else None


def aggregate_arms(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        groups[(str(row["horizon"]), str(row["arm"]))].append(row)
    output: list[dict[str, Any]] = []
    for (horizon, arm), group in sorted(groups.items()):
        summary: dict[str, Any] = {"horizon": horizon, "arm": arm, "run_count": len(group)}
        for field in NUMERIC_METRICS:
            summary[f"{field}_mean"] = metric_mean(group, field)
        finalization = [row["finalization_compliant"] for row in group if isinstance(row.get("finalization_compliant"), bool)]
        summary["finalization_compliance_rate"] = round(sum(finalization) / len(finalization), 6) if finalization else None
        output.append(summary)
    return output


def paired_driy(
    rows: list[dict[str, Any]],
    primary_arm: str,
    comparison_arm: str,
) -> dict[str, Any]:
    primary_rows = [row for row in rows if row["horizon"] == "primary" and row["arm"] == primary_arm]
    comparison_rows = [row for row in rows if row["horizon"] == "primary" and row["arm"] == comparison_arm]
    primary = {(str(row["task_id"]), str(row["seed"])): row for row in primary_rows}
    comparison = {(str(row["task_id"]), str(row["seed"])): row for row in comparison_rows}
    if len(primary) != len(primary_rows) or len(comparison) != len(comparison_rows):
        raise ValueError("duplicate task_id/seed rows within a primary comparison arm")
    pairs: list[dict[str, Any]] = []
    shared_keys = sorted(set(primary) & set(comparison))
    primary_only = sorted(set(primary) - set(comparison))
    comparison_only = sorted(set(comparison) - set(primary))
    for key in shared_keys:
        left = primary[key].get("driy")
        right = comparison[key].get("driy")
        if left is None or right is None:
            continue
        delta = float(left) - float(right)
        pairs.append({"task_id": key[0], "seed": key[1], "delta": round(delta, 6)})
    deltas = [row["delta"] for row in pairs]
    wins = sum(delta > 1e-12 for delta in deltas)
    losses = sum(delta < -1e-12 for delta in deltas)
    ties = len(deltas) - wins - losses
    non_ties = wins + losses
    sign_p = None
    if non_ties:
        tail = sum(math.comb(non_ties, k) for k in range(0, min(wins, losses) + 1)) / (2**non_ties)
        sign_p = round(min(1.0, 2 * tail), 6)
    return {
        "estimand": f"{primary_arm} - {comparison_arm}",
        "metric": "DRIY at the declared primary horizon",
        "pair_count": len(pairs),
        "mean_delta": round(statistics.mean(deltas), 6) if deltas else None,
        "median_delta": round(statistics.median(deltas), 6) if deltas else None,
        "wins": wins,
        "ties": ties,
        "losses": losses,
        "exploratory_sign_test_p": sign_p,
        "unmatched_primary_count": len(primary_only),
        "unmatched_comparison_count": len(comparison_only),
        "unmatched_primary": [{"task_id": task_id, "seed": seed} for task_id, seed in primary_only],
        "unmatched_comparison": [{"task_id": task_id, "seed": seed} for task_id, seed in comparison_only],
        "pairs": pairs,
    }


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = sorted({field for row in rows for field in row})
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def render_markdown(payload: dict[str, Any]) -> str:
    comparison = payload["primary_comparison"]
    lines = [
        "# Information Efficiency Summary",
        "",
        f"Primary horizon: {payload['horizon_fraction']:.3g} of each task's declared budget.",
        "",
        "## Primary Comparison",
        "",
        f"- Estimand: `{comparison['estimand']}`.",
        f"- Matched pairs: {comparison['pair_count']}.",
        f"- Mean DRIY delta: {comparison['mean_delta']}.",
        f"- Win/tie/loss: {comparison['wins']}/{comparison['ties']}/{comparison['losses']}.",
        f"- Exploratory exact sign-test p-value: {comparison['exploratory_sign_test_p']}.",
        "",
        "The sign test is descriptive unless it was pre-registered. Use the frozen",
        "confirmatory analysis for paper-facing inference.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if not 0 < args.horizon_fraction <= 1:
        print("--horizon-fraction must be in (0, 1]", file=sys.stderr)
        return 2
    index_path = args.run_index.expanduser().resolve()
    output_dir = args.output_dir.expanduser().resolve()
    outputs = [
        output_dir / "information_efficiency_runs.json",
        output_dir / "information_efficiency_runs.csv",
        output_dir / "information_efficiency_by_arm.json",
        output_dir / "information_efficiency_summary.md",
    ]
    existing = [str(path) for path in outputs if path.exists()]
    if existing and not args.overwrite:
        print(json.dumps({"status": "failed", "errors": ["outputs exist; pass --overwrite", *existing]}))
        return 1
    try:
        run_rows = load_run_rows(index_path)
        metrics_rows: list[dict[str, Any]] = []
        seen_runs: set[tuple[str, str, str]] = set()
        workspace_audit_count = 0
        for index, run in enumerate(run_rows):
            bundle_path = resolve_index_path(index_path, run.get("bundle"), "bundle")
            ledger_path = resolve_index_path(index_path, run.get("ledger"), "ledger")
            bundle = read_json(bundle_path)
            ledger = read_json(ledger_path)
            bundle_validation = validate_bundle(bundle)
            if bundle_validation["status"] != "ok":
                raise ValueError(f"run {index} has an invalid bundle: {'; '.join(bundle_validation['errors'])}")
            snapshot_validation = validate_source_snapshots(bundle, bundle_path.parent)
            if snapshot_validation["status"] != "ok":
                raise ValueError(f"run {index} has invalid snapshots: {'; '.join(snapshot_validation['errors'])}")
            manifest_path = resolve_index_path(index_path, run.get("manifest"), "manifest")
            manifest = read_json(manifest_path)
            manifest_errors = list(validate_manifest_binding(manifest, bundle)["errors"])
            task_contract_value = run.get("task_contract")
            visible_prior_value = run.get("visible_prior")
            structured_reference_value = run.get("structured_reference")
            workspace_value = run.get("workspace")
            workspace_audit_value = run.get("workspace_audit")
            version = manifest.get("contract_version")
            if bool(workspace_value) != bool(workspace_audit_value):
                raise ValueError(f"run {index} must supply workspace and workspace_audit together")
            if args.require_frozen_artifacts and not workspace_value:
                raise ValueError(f"run {index} requires workspace and workspace_audit")
            if visible_prior_value and not task_contract_value:
                raise ValueError(f"run {index} visible_prior requires task_contract")
            if version == NATIVE_MANIFEST_VERSION:
                if visible_prior_value:
                    raise ValueError(f"run {index} NATIVE manifest may not have visible_prior")
                if structured_reference_value:
                    raise ValueError(f"run {index} NATIVE manifest may not have structured_reference")
                if task_contract_value:
                    task_contract_path = resolve_index_path(index_path, task_contract_value, "task_contract")
                    full_manifest = validate_native_manifest(manifest, bundle, task_contract_path)
                    manifest_errors.extend(full_manifest["errors"])
                elif args.require_frozen_artifacts:
                    raise ValueError(f"run {index} NATIVE profile requires task_contract")
            elif version in {MANIFEST_VERSION, FREE_TEXT_VERSION}:
                if bool(task_contract_value) != bool(visible_prior_value):
                    raise ValueError(f"run {index} must supply task_contract and visible_prior together")
                if args.require_frozen_artifacts and not task_contract_value:
                    raise ValueError(f"run {index} requires task_contract and visible_prior")
            if task_contract_value and visible_prior_value:
                task_contract_path = resolve_index_path(index_path, task_contract_value, "task_contract")
                visible_prior_path = resolve_index_path(index_path, visible_prior_value, "visible_prior")
                rendered = visible_prior_path.read_text(encoding="utf-8")
                if version == MANIFEST_VERSION:
                    full_manifest = validate_manifest(manifest, bundle, rendered, task_contract_path)
                elif version == FREE_TEXT_VERSION:
                    structured_rendered = (
                        resolve_index_path(index_path, structured_reference_value, "structured_reference").read_text(encoding="utf-8")
                        if structured_reference_value
                        else None
                    )
                    if args.require_frozen_artifacts and structured_rendered is None:
                        raise ValueError(f"run {index} FREE_TEXT profile requires structured_reference")
                    full_manifest = validate_free_text_manifest(
                        manifest,
                        bundle,
                        rendered,
                        task_contract_path,
                        structured_rendered,
                        0.25 if structured_rendered is not None else None,
                    )
                else:
                    full_manifest = {"errors": []}
                manifest_errors.extend(full_manifest["errors"])
            if manifest_errors:
                raise ValueError(f"run {index} has an invalid manifest: {'; '.join(sorted(set(manifest_errors)))}")
            ledger_validation = validate_ledger(ledger, bundle, manifest)
            if ledger_validation["status"] != "ok":
                raise ValueError(f"run {index} has an invalid ledger: {'; '.join(ledger_validation['errors'])}")
            if args.require_frozen_artifacts:
                annotation_validation = validate_ledger_annotation(
                    ledger.get("annotation"),
                    require_primary=True,
                )
                if annotation_validation["status"] != "ok":
                    raise ValueError(
                        f"run {index} has invalid primary annotation provenance: "
                        + "; ".join(annotation_validation["errors"])
                    )
            identity = (str(ledger["task_id"]), str(ledger.get("arm", "")), str(ledger.get("seed", "")))
            if not all(value.strip() for value in identity):
                raise ValueError(f"run {index} has an incomplete task_id/arm/seed identity")
            if version == NATIVE_MANIFEST_VERSION and identity[1] != "NATIVE":
                raise ValueError(f"run {index} native manifest requires arm NATIVE")
            if version == FREE_TEXT_VERSION and identity[1] != "FREE_TEXT":
                raise ValueError(f"run {index} free-text manifest requires arm FREE_TEXT")
            if version == MANIFEST_VERSION and identity[1] in {"NATIVE", "FREE_TEXT"}:
                raise ValueError(f"run {index} {identity[1]} may not use the structured manifest")
            workspace_audit_summary: dict[str, Any] | None = None
            if workspace_value:
                if not task_contract_value:
                    raise ValueError(f"run {index} workspace audit requires task_contract")
                workspace_path = resolve_index_path(index_path, workspace_value, "workspace")
                workspace_audit_path = resolve_index_path(
                    index_path,
                    workspace_audit_value,
                    "workspace_audit",
                )
                workspace_report = read_json(workspace_audit_path)
                current_workspace_audit = audit_workspace(
                    workspace_path,
                    bundle=bundle,
                    bundle_root=bundle_path.parent,
                    manifest=manifest,
                    task_contract=resolve_index_path(index_path, task_contract_value, "task_contract"),
                    arm=identity[1],
                )
                workspace_errors = validate_workspace_audit(
                    workspace_report,
                    current_workspace_audit,
                )
                if workspace_errors:
                    raise ValueError(
                        f"run {index} has an invalid workspace audit: "
                        + "; ".join(workspace_errors)
                    )
                workspace_audit_count += 1
                workspace_audit_summary = {
                    "workspace_audit_status": "ok",
                    "workspace_visibility_contract_hash": workspace_report["visibility_contract_hash"],
                    "workspace_path_inventory_hash": workspace_report["path_inventory_hash"],
                }
            if identity in seen_runs:
                raise ValueError(f"duplicate run identity: {identity}")
            seen_runs.add(identity)
            budget = float(bundle["runtime"]["budget"])
            primary = ledger_metrics(ledger, bundle, max_cost=budget * args.horizon_fraction)
            primary["horizon"] = "primary"
            full = ledger_metrics(ledger, bundle)
            full["horizon"] = "full"
            if workspace_audit_summary:
                primary.update(workspace_audit_summary)
                full.update(workspace_audit_summary)
            metrics_rows.extend([primary, full])
        arm_rows = aggregate_arms(metrics_rows)
        comparison = paired_driy(metrics_rows, args.primary_arm, args.comparison_arm)
        if args.require_matched and (
            comparison["unmatched_primary_count"] or comparison["unmatched_comparison_count"]
        ):
            raise ValueError("primary comparison contains unmatched task/seed blocks")
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        print(json.dumps({"status": "failed", "errors": [str(exc)]}, ensure_ascii=False, sort_keys=True))
        return 1
    payload = {
        "contract_version": "egab.information_efficiency.v1",
        "status": "ok",
        "contract_gate_pass": (
            args.require_frozen_artifacts and workspace_audit_count == len(run_rows)
        ),
        "workspace_gate_pass": workspace_audit_count == len(run_rows),
        "checks": {
            "frozen_artifact_contracts": args.require_frozen_artifacts,
            "workspace_visibility_contracts": workspace_audit_count == len(run_rows),
        },
        "horizon_fraction": args.horizon_fraction,
        "run_count": len(run_rows),
        "metric_row_count": len(metrics_rows),
        "workspace_audit_count": workspace_audit_count,
        "by_arm": arm_rows,
        "primary_comparison": comparison,
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    write_json(outputs[0], {"contract_version": payload["contract_version"], "runs": metrics_rows})
    write_csv(outputs[1], metrics_rows)
    write_json(outputs[2], payload)
    outputs[3].write_text(render_markdown(payload), encoding="utf-8")
    print(json.dumps({**payload, "outputs": [str(path) for path in outputs]}, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
