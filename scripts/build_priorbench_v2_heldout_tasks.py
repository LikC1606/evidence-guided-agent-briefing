#!/usr/bin/env python3
"""Build six frozen owner-held packages for PriorBench v2 held-out evaluation."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_priorbench_v1_tasks import (
    SUITE_CONTRACT,
    _sha256,
    _write_task,
    build_ucr_frames,
)
from scripts.freeze_priorbench_v2_heldout_selection import CONTRACT as SELECTION_CONTRACT
from scripts.task_prior_contracts import atomic_write_json


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _boolean_target(features: np.ndarray, generator_family: str) -> np.ndarray:
    if generator_family == "interaction_xor2":
        return np.bitwise_xor(features[:, 0], features[:, 1])
    if generator_family == "interaction_parity3":
        return np.bitwise_xor.reduce(features[:, :3], axis=1)
    if generator_family == "interaction_multiplexer":
        return np.where(features[:, 0] == 0, features[:, 1], features[:, 2])
    if generator_family == "additive_threshold":
        score = 3 * features[:, 0] + 2 * features[:, 1] + features[:, 2:6].sum(axis=1)
        return (score >= 4).astype(int)
    raise ValueError(f"unsupported Boolean generator: {generator_family}")


def build_boolean_frames(
    selected: dict[str, Any],
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    task_id = str(selected["task_id"])
    feature_count = int(selected["feature_count"])
    noise_rate = float(selected["label_noise_rate"])
    if feature_count < 6 or not 0.0 <= noise_rate < 0.5:
        raise ValueError("invalid Boolean generator configuration")
    obfuscator = np.random.default_rng(int(selected["obfuscation_seed"]))
    permutation = obfuscator.permutation(feature_count)
    flips = obfuscator.integers(0, 2, size=feature_count, dtype=np.int64)
    prefixes = {"train": "tr", "public": "pu", "hidden": "hi"}

    def generate(split: str) -> pd.DataFrame:
        rows = int(selected["split_rows"][split])
        generator = np.random.default_rng(int(selected["split_seeds"][split]))
        latent = generator.integers(0, 2, size=(rows, feature_count), dtype=np.int64)
        target = _boolean_target(latent, str(selected["generator_family"])).astype(int)
        noise = generator.random(rows) < noise_rate
        target = np.bitwise_xor(target, noise.astype(int))
        observed = np.bitwise_xor(latent[:, permutation], flips)
        frame = pd.DataFrame(
            observed,
            columns=[f"f{index:03d}" for index in range(feature_count)],
        )
        frame.insert(
            0,
            "row_id",
            [f"{prefixes[split]}{index:06d}" for index in range(rows)],
        )
        frame["target"] = target
        if set(frame["target"]) != {0, 1}:
            raise ValueError(f"Boolean split lacks both classes: {task_id}/{split}")
        return frame

    identity = {
        "generator_family": selected["generator_family"],
        "latent_state": selected["latent_state"],
        "latent_state_agent_visible": False,
        "feature_permutation": permutation.tolist(),
        "feature_flips": flips.tolist(),
        "label_noise_rate": noise_rate,
    }
    return generate("train"), generate("public"), generate("hidden"), identity


def build_heldout_tasks(
    *,
    selection_path: Path,
    ucr_cache: Path,
    ucr_reference_root: Path,
    rule_reference_root: Path,
    launcher: Path,
    output: Path,
) -> dict[str, Any]:
    selection_file = selection_path.expanduser().resolve()
    selection = _load(selection_file)
    if selection.get("contract_version") != SELECTION_CONTRACT:
        raise ValueError("invalid held-out selection contract")
    if selection.get("status") != "frozen_before_any_heldout_target_agent_call":
        raise ValueError("held-out selection is not frozen")
    if selection.get("target_agent_calls_seen") is not False:
        raise ValueError("held-out selection follows a target agent call")
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    destination.mkdir(parents=True)
    manifests: list[dict[str, Any]] = []
    calibration = selection["prior_calibration"]

    for selected in selection["families"]["ucr"]["selected_tasks"]:
        dataset = str(selected["dataset"])
        cache = ucr_cache.expanduser().resolve() / dataset
        train_path = cache / f"{dataset}_TRAIN.ts"
        test_path = cache / f"{dataset}_TEST.ts"
        if _file_sha256(train_path) != selected["train_sha256"]:
            raise ValueError(f"UCR TRAIN hash mismatch: {dataset}")
        if _file_sha256(test_path) != selected["test_sha256"]:
            raise ValueError(f"UCR TEST hash mismatch: {dataset}")
        train, public, hidden, identity = build_ucr_frames(
            train_content=train_path.read_bytes(),
            test_content=test_path.read_bytes(),
            selected=selected,
        )
        manifests.append(
            _write_task(
                root=destination,
                launcher=launcher.expanduser().resolve(),
                selected=selected,
                family="ucr_sequence",
                train=train,
                public_frame=public,
                hidden=hidden,
                identity=identity,
                reference_root=ucr_reference_root.expanduser().resolve(),
                expected_probability=float(calibration["ucr"]["probability_true"]),
                source_manifest={
                    "dataset": dataset,
                    "zenodo_record_id": selected["zenodo_record_id"],
                    "train_sha256": selected["train_sha256"],
                    "test_sha256": selected["test_sha256"],
                    "heldout_from_development": True,
                },
            )
        )

    for selected in selection["families"]["boolean"]["selected_tasks"]:
        train, public, hidden, identity = build_boolean_frames(selected)
        manifests.append(
            _write_task(
                root=destination,
                launcher=launcher.expanduser().resolve(),
                selected=selected,
                family="boolean_rule",
                train=train,
                public_frame=public,
                hidden=hidden,
                identity=identity,
                reference_root=rule_reference_root.expanduser().resolve(),
                expected_probability=float(calibration["pmlb"]["probability_true"]),
                source_manifest={
                    "generator": "frozen_boolean_prior_predictive_v1",
                    "generator_family": selected["generator_family"],
                    "selection_key": selected["selection_key"],
                    "split_seeds": selected["split_seeds"],
                    "target_outcomes_used": False,
                },
            )
        )

    task_ids = [str(row["task_id"]) for row in manifests]
    if len(manifests) != 6 or set(task_ids) != set(selection["task_ids"]):
        raise ValueError("held-out owner package task set changed")
    suite = {
        "contract_version": SUITE_CONTRACT,
        "status": "owner_packages_frozen_before_crn_manifest",
        "selection_manifest": str(selection_file),
        "selection_manifest_sha256": _sha256(selection_file),
        "task_count": len(manifests),
        "task_ids": task_ids,
        "target_agent_calls_seen": False,
        "target_metrics_computed": False,
        "agent_mount_allowed": False,
        "heldout_from_development": True,
        "tasks": manifests,
        "next_gate": "generate_full_distribution_arms_before_campaign_freeze",
    }
    atomic_write_json(destination / "OWNER_PACKAGE_SUITE.json", suite)
    return suite


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selection", type=Path, required=True)
    parser.add_argument("--ucr-cache", type=Path, required=True)
    parser.add_argument("--ucr-reference-root", type=Path, required=True)
    parser.add_argument("--rule-reference-root", type=Path, required=True)
    parser.add_argument("--launcher", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = build_heldout_tasks(
        selection_path=args.selection,
        ucr_cache=args.ucr_cache,
        ucr_reference_root=args.ucr_reference_root,
        rule_reference_root=args.rule_reference_root,
        launcher=args.launcher,
        output=args.output,
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
