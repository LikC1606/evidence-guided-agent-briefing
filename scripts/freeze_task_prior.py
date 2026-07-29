#!/usr/bin/env python3
"""Validate and freeze a task-local evidence package with a content manifest."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.audit_task_belief_claims import audit_task_belief_claims
from scripts.audit_task_prior_evidence import audit_evidence_candidates
from scripts.compile_soft_prior import render_prior_markdown
from scripts.latent_scientific_prior import validate_latent_scientific_prior
from scripts.local_evidence_store import validate_local_evidence_store
from scripts.task_belief_contracts import (
    validate_belief_state,
    validate_claims_payload,
)
from scripts.task_prior_contracts import (
    BAYESIAN_PRIOR_CONTRACT,
    BAYESIAN_PRIOR_V2_CONTRACT,
    MANIFEST_CONTRACT,
    SOFT_PRIOR_CONTRACT,
    atomic_write_json,
    evidence_snapshot_sha256,
    validate_bayesian_prior,
    validate_bayesian_prior_v2,
    validate_evidence_snapshot,
    validate_prior_compiler_task_contract,
    validate_query_plan,
    validate_soft_prior,
    validate_task_contract,
)


def _load_json(path: Path, expected_type: type = dict) -> object:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, expected_type):
        raise ValueError(f"unexpected JSON type in {path}")
    return payload


def _package_files(root: Path) -> list[Path]:
    return sorted(
        (
            path
            for path in root.rglob("*")
            if path.is_file()
            and path.name != "manifest.json"
            and "arm_artifacts" not in path.relative_to(root).parts
            and ".pipeline" not in path.relative_to(root).parts
        ),
        key=lambda path: path.relative_to(root).as_posix(),
    )


def _validate_retrieval_log(path: Path) -> None:
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        payload = json.loads(line)
        if not isinstance(payload, dict):
            raise ValueError(f"retrieval log row {line_number} must be an object")


def _validate_package_contract(root: Path) -> tuple[dict[str, object], dict[str, object]]:
    contract = _load_json(root / "task_contract.json")
    assert isinstance(contract, dict)
    prior_context = contract.get("prior_context")
    controller_only = (
        isinstance(prior_context, dict)
        and prior_context.get("visibility") == "controller_prior_compilation_only"
    )
    contract_errors = (
        validate_prior_compiler_task_contract(contract)
        if controller_only
        else validate_task_contract(contract)
    )
    if contract_errors:
        raise ValueError("; ".join(contract_errors))
    queries = _load_json(root / "search" / "queries.json")
    assert isinstance(queries, dict)
    query_errors = validate_query_plan(queries)
    if query_errors:
        raise ValueError("; ".join(query_errors))
    _load_json(root / "search" / "candidates.json", list)
    _validate_retrieval_log(root / "search" / "retrieval_log.jsonl")

    evidence = _load_json(root / "evidence.json")
    assert isinstance(evidence, dict)
    evidence_errors = validate_evidence_snapshot(evidence)
    if evidence_errors:
        raise ValueError("; ".join(evidence_errors))
    evidence_rows = evidence["evidence"]
    assert isinstance(evidence_rows, list)
    audit_report, reconstructed = audit_evidence_candidates(root, evidence_rows)
    if audit_report["status"] != "ok":
        raise ValueError(
            "evidence audit failed: " + ", ".join(str(code) for code in audit_report["violation_codes"])
        )
    if evidence_snapshot_sha256(reconstructed) != evidence_snapshot_sha256(evidence):
        raise ValueError("evidence snapshot differs from reconstructed local evidence")

    claims_path = root / "claims.json"
    if claims_path.is_file():
        claims = _load_json(claims_path)
        assert isinstance(claims, dict)
        claim_errors = validate_claims_payload(claims)
        if claim_errors:
            raise ValueError("; ".join(claim_errors))
        if claims.get("evidence_snapshot_sha256") != evidence_snapshot_sha256(evidence):
            raise ValueError("claims evidence snapshot hash mismatch")
        state = _load_json(root / "belief_states" / "round_000.json")
        assert isinstance(state, dict)
        state_errors = validate_belief_state(state, claims)
        if state_errors:
            raise ValueError("; ".join(state_errors))
        persisted_audit = _load_json(root / "claim_audit.json")
        assert isinstance(persisted_audit, dict)
        reconstructed_audit = audit_task_belief_claims(claims, evidence, root)
        if persisted_audit != reconstructed_audit:
            raise ValueError("claim audit differs from reconstructed local evidence")
        if persisted_audit.get("status") != "ok":
            raise ValueError("claim audit must pass before freeze")
        return evidence, claims

    latent_prior_path = root / "latent_prior.json"
    if latent_prior_path.is_file():
        latent_prior = _load_json(latent_prior_path)
        evidence_store = _load_json(root / "evidence_store.json")
        assert isinstance(latent_prior, dict) and isinstance(evidence_store, dict)
        prior_errors = validate_latent_scientific_prior(latent_prior)
        store_errors = validate_local_evidence_store(evidence_store, root=root)
        if prior_errors or store_errors:
            raise ValueError("; ".join([*prior_errors, *store_errors]))
        snapshot_hash = evidence_snapshot_sha256(evidence)
        if latent_prior.get("evidence_snapshot_sha256") != snapshot_hash:
            raise ValueError("latent prior evidence snapshot hash mismatch")
        if evidence_store.get("evidence_snapshot_sha256") != snapshot_hash:
            raise ValueError("evidence store snapshot hash mismatch")
        return evidence, latent_prior

    prior = _load_json(root / "prior.json")
    assert isinstance(prior, dict)
    accepted = {
        str(row["evidence_id"])
        for row in evidence_rows
        if isinstance(row, dict) and "evidence_id" in row
    }
    if prior.get("contract_version") == SOFT_PRIOR_CONTRACT:
        prior_errors = validate_soft_prior(prior, accepted)
    elif prior.get("contract_version") == BAYESIAN_PRIOR_CONTRACT:
        prior_errors = validate_bayesian_prior(prior, accepted)
    elif prior.get("contract_version") == BAYESIAN_PRIOR_V2_CONTRACT:
        prior_errors = validate_bayesian_prior_v2(prior, accepted)
    else:
        prior_errors = ["unsupported prior contract"]
    if prior_errors:
        raise ValueError("; ".join(prior_errors))
    if prior.get("evidence_snapshot_sha256") != evidence_snapshot_sha256(evidence):
        raise ValueError("prior evidence snapshot hash mismatch")
    expected_markdown = render_prior_markdown(prior, evidence)
    if (root / "prior.md").read_text(encoding="utf-8") != expected_markdown:
        raise ValueError("prior.md does not match deterministic prior.json rendering")
    return evidence, prior


def freeze_task_prior(root: Path, *, overwrite: bool = False) -> dict[str, object]:
    manifest_path = root / "manifest.json"
    if manifest_path.exists() and not overwrite:
        raise FileExistsError(f"manifest already exists: {manifest_path}")
    evidence, _ = _validate_package_contract(root)
    files = []
    for path in _package_files(root):
        content = path.read_bytes()
        files.append(
            {
                "path": path.relative_to(root).as_posix(),
                "sha256": hashlib.sha256(content).hexdigest(),
                "bytes": len(content),
            }
        )
    manifest: dict[str, object] = {
        "contract_version": MANIFEST_CONTRACT,
        "evidence_snapshot_sha256": evidence_snapshot_sha256(evidence),
        "files": files,
    }
    if (root / "claims.json").is_file():
        manifest.update(
            {
                "claims_sha256": hashlib.sha256((root / "claims.json").read_bytes()).hexdigest(),
                "claim_audit_sha256": hashlib.sha256(
                    (root / "claim_audit.json").read_bytes()
                ).hexdigest(),
                "initial_belief_state_sha256": hashlib.sha256(
                    (root / "belief_states" / "round_000.json").read_bytes()
                ).hexdigest(),
            }
        )
    elif (root / "latent_prior.json").is_file():
        manifest.update(
            {
                "latent_prior_sha256": hashlib.sha256(
                    (root / "latent_prior.json").read_bytes()
                ).hexdigest(),
                "evidence_store_sha256": hashlib.sha256(
                    (root / "evidence_store.json").read_bytes()
                ).hexdigest(),
            }
        )
    atomic_write_json(manifest_path, manifest)
    return manifest


def verify_task_prior(root: Path) -> dict[str, object]:
    violations: list[dict[str, object]] = []
    manifest_path = root / "manifest.json"
    try:
        manifest = _load_json(manifest_path)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return {
            "status": "failed",
            "violation_codes": ["invalid_manifest"],
            "violations": [{"code": "invalid_manifest", "detail": str(exc)}],
        }
    assert isinstance(manifest, dict)
    rows = manifest.get("files")
    if manifest.get("contract_version") != MANIFEST_CONTRACT or not isinstance(rows, list):
        return {
            "status": "failed",
            "violation_codes": ["invalid_manifest"],
            "violations": [{"code": "invalid_manifest"}],
        }
    declared = {
        str(row.get("path")): row for row in rows if isinstance(row, dict) and row.get("path")
    }
    actual = {path.relative_to(root).as_posix(): path for path in _package_files(root)}
    if set(declared) != set(actual):
        violations.append(
            {
                "code": "manifest_file_set_mismatch",
                "missing": sorted(set(declared) - set(actual)),
                "unexpected": sorted(set(actual) - set(declared)),
            }
        )
    for relative in sorted(set(declared) & set(actual)):
        path = actual[relative]
        content = path.read_bytes()
        row = declared[relative]
        if row.get("sha256") != hashlib.sha256(content).hexdigest() or row.get("bytes") != len(
            content
        ):
            violations.append({"code": "manifest_hash_mismatch", "path": relative})
    codes = list(dict.fromkeys(str(row["code"]) for row in violations))
    return {
        "status": "failed" if violations else "ok",
        "violation_codes": codes,
        "violations": violations,
        "evidence_snapshot_sha256": manifest.get("evidence_snapshot_sha256", ""),
        "file_count": len(actual),
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task_prior", type=Path)
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    root = args.task_prior.expanduser().resolve()
    manifest = freeze_task_prior(root, overwrite=args.overwrite)
    print(
        json.dumps(
            {
                "status": "ok",
                "task_prior": str(root),
                "manifest": str(root / "manifest.json"),
                "evidence_snapshot_sha256": manifest["evidence_snapshot_sha256"],
                "file_count": len(manifest["files"]),
            },
            ensure_ascii=False,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
