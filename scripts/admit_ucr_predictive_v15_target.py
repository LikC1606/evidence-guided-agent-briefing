#!/usr/bin/env python3
"""Apply the frozen V15 benchmark-admission gate after starter public smoke."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import pandas as pd

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_ucr_predictive_v15_target import BUILD_CONTRACT
from scripts.egab_v15 import build_benchmark_admission, validate_benchmark_admission
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


AUDIT_CONTRACT = "egab.ucr_predictive_v15_admission_audit.v1"


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def exact_feature_overlap(train: pd.DataFrame, validation: pd.DataFrame) -> float:
    features = [column for column in train if column.startswith("f")]
    if not features or list(validation.columns) != ["row_id", *features]:
        raise ValueError("train and validation feature schemas differ")
    train_rows = set(train[features].itertuples(index=False, name=None))
    matches = sum(
        row in train_rows
        for row in validation[features].itertuples(index=False, name=None)
    )
    return float(matches / len(validation)) if len(validation) else 1.0


def admit_target(
    *, task_root: Path, smoke_metrics_path: Path, output: Path
) -> tuple[dict[str, Any], dict[str, Any]]:
    root = task_root.expanduser().resolve()
    agent = root / "agent_seed"
    owner = root / "owner_eval"
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    build = _load(root / "BUILD_MANIFEST.json")
    if (
        build.get("contract_version") != BUILD_CONTRACT
        or build.get("status") != "frozen_prior_before_public_or_hidden_evaluation"
        or build.get("target_agent_calls_seen") is not False
        or build.get("hidden_metrics_computed") is not False
    ):
        raise ValueError("V15 target build is not eligible for admission")
    if _sha256(agent / "method.py") != build.get("starter_sha256"):
        raise ValueError("public smoke was not run from the frozen starter")
    smoke_path = smoke_metrics_path.expanduser().resolve()
    smoke = _load(smoke_path)
    if (
        smoke.get("status") != "ok"
        or smoke.get("submission_valid") is not True
        or smoke.get("split") != "public"
        or smoke.get("task_id") != build.get("task_id")
        or smoke.get("evaluator_sha256") != build.get("evaluator_sha256")
    ):
        raise ValueError("starter public smoke does not match the frozen target")
    row_count = int(smoke["row_count"])
    positive_count = int(smoke["positive_count"])
    negative_count = row_count - positive_count
    train = pd.read_csv(agent / "public" / "train.csv")
    validation = pd.read_csv(owner / "validation_inputs.csv")
    overlap = exact_feature_overlap(train, validation)
    scope_schema = _load(root / "scope_schema.json")
    scope_audit = _load(root / "scope_audit.json")
    task_contract = _load(agent / "task_contract.json")
    admission = build_benchmark_admission(
        task_id=str(build["task_id"]),
        benchmark_id=f"anonymous-ucr-sequence-{build['task_id']}",
        source_url="https://www.timeseriesclassification.com/",
        metric_key="roc_auc",
        task_root=agent,
        visible_files=[
            "program.md",
            "task_contract.json",
            "public/train.csv",
            "public_profile.json",
        ],
        outcome_files=[
            "owner_only/validation_labels.csv",
            "owner_only/test_labels.csv",
        ],
        scope_schema=scope_schema,
        observed_source_family_count=int(
            scope_audit["independent_source_family_count"]
        ),
        planned_rounds=int(task_contract["round_budget"]),
        public_validation_defined=True,
        independent_validation_defined=True,
        metric_non_degenerate=positive_count > 0 and negative_count > 0,
        metric_resolution=(
            float(1.0 / (positive_count * negative_count))
            if positive_count > 0 and negative_count > 0
            else 1.0
        ),
        validation_sample_count=row_count,
        train_validation_feature_overlap=overlap,
        estimated_round_seconds=int(task_contract["evaluation_timeout_seconds"]),
        native_headroom=max(0.0, 1.0 - float(smoke["roc_auc"])),
    )
    errors = validate_benchmark_admission(admission, task_root=agent)
    if errors:
        raise ValueError("; ".join(errors))
    audit = {
        "contract_version": AUDIT_CONTRACT,
        "status": admission["status"],
        "task_id": build["task_id"],
        "prior_frozen_before_public_smoke": True,
        "target_agent_calls_seen": False,
        "hidden_metrics_computed": False,
        "smoke_metrics_path": str(smoke_path),
        "smoke_metrics_sha256": _sha256(smoke_path),
        "starter_sha256": build["starter_sha256"],
        "posterior_sha256": build["prior_binding"]["posterior_sha256"],
        "benchmark_admission_sha256": canonical_sha256(admission),
        "next_gate": (
            "generate_five_arms"
            if admission["status"] == "admitted"
            else "preserve_rejection_and_do_not_generate_treatment"
        ),
    }
    atomic_write_json(destination, admission)
    atomic_write_json(destination.with_name("ADMISSION_AUDIT.json"), audit)
    return admission, audit


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-root", type=Path, required=True)
    parser.add_argument("--smoke-metrics", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    admission, audit = admit_target(
        task_root=args.task_root,
        smoke_metrics_path=args.smoke_metrics,
        output=args.output,
    )
    print(
        json.dumps(
            {
                "status": admission["status"],
                "reason_codes": admission["reason_codes"],
                "native_headroom": admission["native_headroom"],
                "next_gate": audit["next_gate"],
            },
            indent=2,
        )
    )
    return 0 if admission["status"] == "admitted" else 2


if __name__ == "__main__":
    raise SystemExit(main())
