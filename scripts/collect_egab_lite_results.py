#!/usr/bin/env python3
"""Collect frozen EGAB-Lite cell rounds into analysis-ready rows."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Iterable

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.egab_lite import LITE_ARMS
from scripts.task_prior_contracts import atomic_write_json


COLLECTION_CONTRACT = "egab.egab_lite_result_collection.v1"


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _cell_roots(campaign_roots: Iterable[Path]) -> list[Path]:
    cells: list[Path] = []
    for campaign_root in campaign_roots:
        root = campaign_root.expanduser().resolve()
        if (root / "cell_manifest.json").is_file():
            cells.append(root)
            continue
        if not root.is_dir():
            raise FileNotFoundError(root)
        cells.extend(
            path
            for path in sorted(root.glob("cell-*"))
            if (path / "cell_manifest.json").is_file()
        )
    unique = sorted(set(cells))
    if not unique:
        raise ValueError("no frozen fixed-prior cells were found")
    return unique


def collect_egab_lite_results(
    campaign_roots: Iterable[Path],
    *,
    metric_key: str | None = None,
    require_complete: bool = True,
    require_counted: bool = True,
) -> dict[str, object]:
    if metric_key is not None and not metric_key.strip():
        raise ValueError("metric_key must be non-empty when supplied")
    if type(require_complete) is not bool:
        raise ValueError("require_complete must be boolean")
    if type(require_counted) is not bool:
        raise ValueError("require_counted must be boolean")
    rows: list[dict[str, object]] = []
    cells: list[dict[str, object]] = []
    excluded_cells: list[dict[str, object]] = []
    seen: set[tuple[str, str, str, str, int]] = set()
    observed_metric_keys: set[str] = set()
    discovered_cell_roots = _cell_roots(campaign_roots)
    for cell_root in discovered_cell_roots:
        manifest_path = cell_root / "cell_manifest.json"
        status_path = cell_root / "cell_status.json"
        manifest = _load(manifest_path)
        status = _load(status_path)
        cell = manifest.get("cell")
        if not isinstance(cell, dict):
            raise ValueError(f"cell manifest has no cell identity: {manifest_path}")
        cell_id = str(cell.get("cell_id") or "")
        if not cell_id or status.get("cell_id") != cell_id:
            raise ValueError(f"cell status identity mismatch: {cell_root}")
        arm = str(cell.get("arm") or "")
        if arm not in LITE_ARMS:
            raise ValueError(f"non-EGAB-Lite arm in result collection: {arm}")
        if status.get("status") != "complete":
            if require_complete:
                raise ValueError(f"incomplete EGAB-Lite cell: {cell_root}")
            excluded_cells.append(
                {
                    "cell_root": str(cell_root),
                    "cell_id": cell_id,
                    "status": status.get("status"),
                    "reason": "cell_not_complete",
                }
            )
            continue
        counted = cell.get("counted")
        if type(counted) is not bool:
            raise ValueError(f"cell counted flag is invalid: {manifest_path}")
        phase = cell.get("phase")
        if phase not in {"smoke", "development", "confirmatory"}:
            raise ValueError(f"cell phase is invalid: {manifest_path}")
        if counted and phase != "confirmatory":
            raise ValueError(
                f"counted EGAB-Lite cell is not confirmatory: {cell_root}"
            )
        if require_counted and not counted:
            raise ValueError(f"uncounted EGAB-Lite cell: {cell_root}")
        task_id = str(cell.get("task_id") or "")
        framework = str(cell.get("framework") or "")
        replicate_id = str(cell.get("seed"))
        if not task_id or not framework or replicate_id in {"", "None"}:
            raise ValueError(f"incomplete cell identity: {manifest_path}")
        round_paths = sorted((cell_root / "rounds").glob("round_*/round_manifest.json"))
        if not round_paths:
            raise ValueError(f"complete cell has no frozen rounds: {cell_root}")
        declared_rounds = cell.get("rounds")
        if type(declared_rounds) is not int or declared_rounds != len(round_paths):
            raise ValueError(f"frozen round count mismatch: {cell_root}")
        if status.get("completed_rounds") != list(range(1, declared_rounds + 1)):
            raise ValueError(f"cell completed-round identity mismatch: {cell_root}")
        observed_rounds: list[int] = []
        for round_path in round_paths:
            round_manifest = _load(round_path)
            round_index = round_manifest.get("round")
            if type(round_index) is not int or round_index < 1:
                raise ValueError(f"invalid frozen round index: {round_path}")
            observed_rounds.append(round_index)
            if any(
                round_manifest.get(field) != expected
                for field, expected in (
                    ("task_id", task_id),
                    ("framework", framework),
                    ("arm", arm),
                    ("seed", cell.get("seed")),
                    ("replicate_id", cell.get("seed")),
                )
            ):
                raise ValueError(f"round identity mismatch: {round_path}")
            observed_key = str(round_manifest.get("metric_key") or "")
            if not observed_key:
                raise ValueError(f"round metric key is missing: {round_path}")
            if metric_key is not None and observed_key != metric_key:
                raise ValueError(
                    f"round metric key mismatch: {observed_key} != {metric_key}"
                )
            observed_metric_keys.add(observed_key)
            agent_report_path = round_path.parent / "agent_report.json"
            agent_report = _load(agent_report_path)
            evaluation_path = round_path.parent / "evaluation.json"
            evaluation = _load(evaluation_path)
            if agent_report.get("status") != "ok":
                raise ValueError(f"frozen agent report is not ok: {agent_report_path}")
            if evaluation.get("status") != "ok":
                raise ValueError(f"frozen evaluation is not ok: {evaluation_path}")
            evaluator_sha256 = str(cell.get("evaluator_sha256") or "")
            if (
                round_manifest.get("evaluator_sha256") != evaluator_sha256
                or evaluation.get("evaluator_sha256") != evaluator_sha256
            ):
                raise ValueError(f"frozen evaluator identity mismatch: {round_path}")
            evaluation_value = evaluation.get("metric_value")
            if evaluation_value is None and isinstance(evaluation.get("metrics"), dict):
                evaluation_value = evaluation["metrics"].get(observed_key)
            if evaluation_value != round_manifest.get("metric_value"):
                raise ValueError(f"frozen metric value mismatch: {round_path}")
            invocations = agent_report.get("model_invocations")
            repair_attempted = agent_report.get("metric_blind_repair_attempted")
            if type(invocations) is not int or invocations < 0:
                raise ValueError(f"invalid model invocation count: {agent_report_path}")
            if type(repair_attempted) is not bool:
                raise ValueError(f"invalid repair flag: {agent_report_path}")
            identity = (task_id, framework, replicate_id, arm, round_index)
            if identity in seen:
                raise ValueError(f"duplicate EGAB-Lite result row: {identity}")
            seen.add(identity)
            rows.append(
                {
                    "task_id": task_id,
                    "framework": framework,
                    "replicate_id": replicate_id,
                    "arm": arm,
                    "round": round_index,
                    observed_key: round_manifest.get("metric_value"),
                    "model_invocations": invocations,
                    "metric_blind_repair_attempted": repair_attempted,
                    "counted": counted,
                    "phase": phase,
                }
            )
        if observed_rounds != list(range(1, declared_rounds + 1)):
            raise ValueError(f"frozen rounds are not contiguous: {cell_root}")
        cells.append(
            {
                "cell_root": str(cell_root),
                "cell_manifest_sha256": _sha256(manifest_path),
                "cell_status_sha256": _sha256(status_path),
                "round_count": len(round_paths),
            }
        )
    if len(observed_metric_keys) != 1:
        raise ValueError(
            "EGAB-Lite result collection requires one metric key across cells"
        )
    rows.sort(
        key=lambda row: (
            str(row["task_id"]),
            str(row["framework"]),
            str(row["replicate_id"]),
            str(row["arm"]),
            int(row["round"]),
        )
    )
    return {
        "contract_version": COLLECTION_CONTRACT,
        "metric_key": next(iter(observed_metric_keys)),
        "discovered_cell_count": len(discovered_cell_roots),
        "cell_count": len(cells),
        "excluded_cell_count": len(excluded_cells),
        "row_count": len(rows),
        "require_complete": require_complete,
        "require_counted": require_counted,
        "cells": cells,
        "excluded_cells": excluded_cells,
        "rows": rows,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign-root", action="append", required=True, type=Path)
    parser.add_argument("--metric-key")
    parser.add_argument("--diagnostic-allow-incomplete", action="store_true")
    parser.add_argument("--diagnostic-include-uncounted", action="store_true")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    output = args.output.expanduser().resolve()
    if output.exists():
        raise FileExistsError(output)
    result = collect_egab_lite_results(
        args.campaign_root,
        metric_key=args.metric_key,
        require_complete=not args.diagnostic_allow_incomplete,
        require_counted=not args.diagnostic_include_uncounted,
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(output, result)
    print(json.dumps(result, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
