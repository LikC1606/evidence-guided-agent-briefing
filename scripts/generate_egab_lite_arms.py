#!/usr/bin/env python3
"""Generate the two matched evidence arms used by EGAB-Lite."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.generate_latent_prior_arms import (
    _copy_file,
    _corpus_files,
    _file_manifest,
    _verify_latent_package,
)
from scripts.startup_belief import (
    EGAB_LITE_MIN_PROBABILITY_DISTANCE,
    build_egab_lite_startup_belief,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


ARM_CONTRACT = "egab.egab_lite_arm.v1"
ARMS = ("EVIDENCE_ONLY", "EGAB_LITE")


def generate_egab_lite_arms(
    package_root: Path,
    output_root: Path,
) -> dict[str, dict[str, object]]:
    """Copy one corpus into two arms and mount the frozen prior only in treatment."""
    package = package_root.expanduser().resolve()
    output = output_root.expanduser().resolve()
    if output.exists():
        raise FileExistsError(f"EGAB-Lite arm output already exists: {output}")
    store, prior = _verify_latent_package(package)
    task_id = str(prior["task_id"])
    treatment_card = build_egab_lite_startup_belief(
        task_id=task_id,
        arm="EGAB_LITE",
        latent_prior=prior,
    )

    corpus_files = _corpus_files(package, store)
    corpus_hash = canonical_sha256(store)
    output.mkdir(parents=True)
    manifests: dict[str, dict[str, object]] = {}
    for arm in ARMS:
        arm_root = output / arm
        arm_root.mkdir()
        mounted = [
            _copy_file(package, arm_root, relative) for relative in corpus_files
        ]
        if arm == "EGAB_LITE":
            mounted.append(_copy_file(package, arm_root, "latent_prior.json"))
        mounted = sorted(set(mounted))
        files = _file_manifest(arm_root, mounted)
        manifest: dict[str, object] = {
            "contract_version": ARM_CONTRACT,
            "arm": arm,
            "target_task_id": task_id,
            "source_corpus_task_id": task_id,
            "proposal_space": "open",
            "prior_timing": "startup_frozen" if arm == "EGAB_LITE" else "none",
            "online_prior_update": False,
            "retrieval_enabled": True,
            "prior_enabled": arm == "EGAB_LITE",
            "minimum_probability_distance": (
                EGAB_LITE_MIN_PROBABILITY_DISTANCE if arm == "EGAB_LITE" else None
            ),
            "exposed_property_count": (
                treatment_card["property_count"] if arm == "EGAB_LITE" else 0
            ),
            "exposed_property_ids": (
                [row["property_id"] for row in treatment_card["properties"]]
                if arm == "EGAB_LITE"
                else []
            ),
            "conditioning_mode": (
                "full_frozen_probability_card"
                if arm == "EGAB_LITE"
                else "evidence_only"
            ),
            "model_calls_per_round": 2,
            "agent_public_evaluation_budget": 3,
            "source_corpus_sha256": corpus_hash,
            "mounted_files": files,
            "mounted_bundle_sha256": canonical_sha256(files),
        }
        atomic_write_json(arm_root / "arm_manifest.json", manifest)
        manifests[arm] = manifest
    return manifests


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    manifests = generate_egab_lite_arms(args.package, args.output)
    print(json.dumps({"status": "ok", "arms": list(manifests)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
