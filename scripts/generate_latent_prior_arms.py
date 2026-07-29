#!/usr/bin/env python3
"""Generate clean causal four-arm bundles for startup-prior experiments."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import shutil
import sys
from pathlib import Path, PurePosixPath
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.freeze_task_prior import verify_task_prior
from scripts.latent_scientific_prior import (
    LATENT_PRIOR_CONTRACT,
    latent_prior_fixture_mode,
    validate_latent_scientific_prior,
)
from scripts.local_evidence_store import validate_local_evidence_store
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


ARM_CONTRACT = "egab.latent_prior_arm.v2"
ARMS = ("NATIVE", "UNWEIGHTED", "CORRECT", "PERMUTED")
PROBABILITY_STATE_FIELDS = (
    "prior_probability",
    "uncertainty",
    "log_evidence",
    "uncapped_prior_probability",
    "quality_gate_cap_reasons",
)


def _load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def _safe(value: str) -> PurePosixPath:
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or str(path) in {"", "."}:
        raise ValueError(f"unsafe latent arm path: {value}")
    return path


def _copy_file(root: Path, output: Path, relative: str) -> str:
    safe = _safe(relative)
    source = root.joinpath(*safe.parts)
    if not source.is_file() or source.is_symlink():
        raise FileNotFoundError(f"missing or unsafe package file: {relative}")
    destination = output.joinpath(*safe.parts)
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)
    return safe.as_posix()


def _verify_latent_package(root: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    report = verify_task_prior(root)
    if report.get("status") != "ok":
        raise ValueError(f"latent-prior package verification failed: {root}")
    store = _load_json(root / "evidence_store.json")
    prior = _load_json(root / "latent_prior.json")
    store_errors = validate_local_evidence_store(store, root=root)
    prior_errors = validate_latent_scientific_prior(
        prior, fixture_mode=latent_prior_fixture_mode(prior)
    )
    if store_errors or prior_errors:
        raise ValueError("; ".join([*store_errors, *prior_errors]))
    return store, prior


def _corpus_files(root: Path, store: dict[str, Any]) -> list[str]:
    files = {"evidence_store.json"}
    for document in store["documents"]:
        relative = str(document["path"])
        files.add(_safe(relative).as_posix())
        parts = PurePosixPath(relative).parts
        if len(parts) >= 2 and parts[0] == "sources":
            source_record = f"sources/{parts[1]}/source.json"
            if (root / source_record).is_file():
                files.add(source_record)
    return sorted(files)


def _file_manifest(root: Path, relative_paths: list[str]) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for relative in sorted(relative_paths):
        content = root.joinpath(*_safe(relative).parts).read_bytes()
        rows.append(
            {
                "path": relative,
                "sha256": hashlib.sha256(content).hexdigest(),
                "bytes": len(content),
            }
        )
    return rows


def _unweighted_prior(prior: dict[str, Any]) -> tuple[dict[str, Any], dict[str, object]]:
    transformed = copy.deepcopy(prior)
    for row in transformed["properties"]:
        row["prior_probability"] = 0.5
        row["uncertainty"] = 1.0
        row["log_evidence"] = 0.0
        row["uncapped_prior_probability"] = 0.5
        row["quality_gate_cap_reasons"] = []
    provenance: dict[str, object] = {
        "contract_version": "egab.prior_probability_transform.v1",
        "mode": "unweighted",
        "semantic_rewrite": False,
        "mapping": [
            {"target_property_id": row["property_id"], "source_property_id": None}
            for row in transformed["properties"]
        ],
        "source_prior_sha256": canonical_sha256(prior),
        "mounted_prior_sha256": canonical_sha256(transformed),
    }
    return transformed, provenance


def _permuted_prior(prior: dict[str, Any]) -> tuple[dict[str, Any], dict[str, object]]:
    transformed = copy.deepcopy(prior)
    source_rows = sorted(prior["properties"], key=lambda value: str(value["property_id"]))
    target_rows = sorted(
        transformed["properties"], key=lambda value: str(value["property_id"])
    )
    if len(source_rows) < 2:
        raise ValueError("permuted prior requires at least two properties")
    rotated = source_rows[1:] + source_rows[:1]
    mapping: list[dict[str, object]] = []
    for target, source in zip(target_rows, rotated, strict=True):
        for field in PROBABILITY_STATE_FIELDS:
            target[field] = source[field]
        mapping.append(
            {
                "target_property_id": target["property_id"],
                "source_property_id": source["property_id"],
            }
        )
    provenance: dict[str, object] = {
        "contract_version": "egab.prior_probability_transform.v1",
        "mode": "permuted",
        "semantic_rewrite": False,
        "mapping": mapping,
        "source_prior_sha256": canonical_sha256(prior),
        "mounted_prior_sha256": canonical_sha256(transformed),
    }
    return transformed, provenance


def _validate_transformed_prior(prior: dict[str, Any], *, arm: str) -> None:
    errors = validate_latent_scientific_prior(
        prior, fixture_mode=latent_prior_fixture_mode(prior)
    )
    if errors:
        raise ValueError(f"{arm} transformed prior is invalid: " + "; ".join(errors))


def generate_latent_prior_arms(
    correct_package: Path,
    comparison_or_output: Path,
    output_root: Path | None = None,
) -> dict[str, dict[str, object]]:
    """Generate V2 arms; the legacy middle positional package is ignored."""
    correct = correct_package.expanduser().resolve()
    output = (
        comparison_or_output if output_root is None else output_root
    ).expanduser().resolve()
    if output.exists():
        raise FileExistsError(f"latent-prior arm output already exists: {output}")
    correct_store, correct_prior = _verify_latent_package(correct)
    if correct_prior.get("contract_version") != LATENT_PRIOR_CONTRACT:
        raise ValueError("new confirmatory arms require a V2 latent prior")
    if correct_prior.get("prior_readiness") == "abstain":
        raise ValueError(
            "latent-prior readiness is abstain; treatment generation is refused"
        )
    target_task_id = str(correct_prior["task_id"])
    if not target_task_id:
        raise ValueError("correct prior task ID must be non-empty")

    corpus_files = _corpus_files(correct, correct_store)
    output.mkdir(parents=True)
    manifests: dict[str, dict[str, object]] = {}
    for arm in ARMS:
        arm_root = output / arm
        arm_root.mkdir()
        mounted: list[str] = []
        prior_source_task_id: str | None = None
        probability_mode = "none"
        if arm != "NATIVE":
            mounted.extend(_copy_file(correct, arm_root, relative) for relative in corpus_files)
        if arm == "CORRECT":
            mounted.append(_copy_file(correct, arm_root, "latent_prior.json"))
            prior_source_task_id = target_task_id
            probability_mode = "correct"
        elif arm == "UNWEIGHTED":
            transformed, provenance = _unweighted_prior(correct_prior)
            _validate_transformed_prior(transformed, arm=arm)
            atomic_write_json(arm_root / "latent_prior.json", transformed)
            atomic_write_json(arm_root / "probability_transform.json", provenance)
            mounted.extend(["latent_prior.json", "probability_transform.json"])
            prior_source_task_id = target_task_id
            probability_mode = "unweighted"
        elif arm == "PERMUTED":
            transformed, provenance = _permuted_prior(correct_prior)
            _validate_transformed_prior(transformed, arm=arm)
            atomic_write_json(arm_root / "latent_prior.json", transformed)
            atomic_write_json(arm_root / "probability_transform.json", provenance)
            mounted.extend(["latent_prior.json", "probability_transform.json"])
            prior_source_task_id = target_task_id
            probability_mode = "permuted"
        mounted = sorted(set(mounted))
        files = _file_manifest(arm_root, mounted)
        manifest: dict[str, object] = {
            "contract_version": ARM_CONTRACT,
            "arm": arm,
            "target_task_id": target_task_id,
            "source_corpus_task_id": target_task_id if arm != "NATIVE" else None,
            "prior_source_task_id": prior_source_task_id,
            "proposal_space": "open",
            "prior_timing": "startup_frozen" if arm != "NATIVE" else "none",
            "online_prior_update": False,
            "retrieval_enabled": arm != "NATIVE",
            "prior_enabled": arm != "NATIVE",
            "probability_mode": probability_mode,
            "model_calls_per_round": 2,
            "agent_public_evaluation_budget": 3,
            "source_corpus_sha256": (
                canonical_sha256(correct_store) if arm != "NATIVE" else None
            ),
            "mounted_files": files,
            "mounted_bundle_sha256": canonical_sha256(files),
        }
        atomic_write_json(arm_root / "arm_manifest.json", manifest)
        manifests[arm] = manifest
    expected_corpus = manifests["CORRECT"]["source_corpus_sha256"]
    if any(
        manifests[arm]["source_corpus_sha256"] != expected_corpus
        for arm in ARMS
        if arm != "NATIVE"
    ):
        raise ValueError("treatment arm source corpora differ")
    return manifests


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--correct-package", required=True, type=Path)
    parser.add_argument("--mismatched-package", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    manifests = generate_latent_prior_arms(args.correct_package, args.output)
    print(json.dumps({"status": "ok", "arms": list(manifests)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
