#!/usr/bin/env python3
"""M5: end-to-end artifact manifest for a Stage (A/B) run root.

For every expected slot (task x rep x arm) it hashes the key artifacts that
back the reported outcome, records the run contract's model / budget / version
evidence, classifies each slot as valid / invalid / missing, and detects
NFS-transient loss (a report claiming 'valid' whose hashed artifact is absent).

The manifest is written atomically (temp file + fsync + os.replace) and
read back to verify integrity. On any failure the existing manifest is left
untouched and the process returns non-zero (the stage report is never
overwritten by a manifest that failed to validate).

Usage:
  python scripts/make_stage_artifact_manifest.py <run_root> [--stage stage-b]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARMS = ("NATIVE", "DIRECT_CONTENT", "EGAB_STATIC", "EGAB_GENERIC_UPDATE", "EGAB_DYNAMIC")
TASKS = ("vectorization", "yelp", "whoandwhen")
REPS = (0, 1)
CONTRACT_VERSION = "egab.m5.stage_artifact_manifest.v1"

# Per-arm brief file names inside each slot's workspace (mounted_artifacts).
ARM_BRIEF_FILE = {
    "NATIVE": None,
    "DIRECT_CONTENT": "direct_brief.md",
    "EGAB_STATIC": "agent_brief.md",
    "EGAB_GENERIC_UPDATE": "agent_brief.md",
    "EGAB_DYNAMIC": "agent_brief.md",
}
# Frozen input briefs used to seed Stage-B (task -> file in <run_root>/input).
INPUT_BRIEF_FILE = {
    "vectorization": "agent_brief_vectorization.md",
    "yelp": "agent_brief_yelp.md",
    "whoandwhen": "agent_brief_whoandwhen.md",
}


def sha256_file(path: Path) -> str | None:
    try:
        h = hashlib.sha256()
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None


def read_json(path: Path) -> dict | None:
    try:
        with path.open("r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError):
        return None


def serialize(payload: dict) -> bytes:
    return (json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def atomic_write_json(path: Path, data: bytes, manifest_sha_path: Path | None = None) -> None:
    """Write bytes atomically (temp + fsync + os.replace) and persist a sha256 sidecar."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)
    if manifest_sha_path is not None:
        digest = hashlib.sha256(data).hexdigest()
        with manifest_sha_path.open("w", encoding="utf-8") as fh:
            fh.write(digest + "  " + path.name + "\n")
            fh.flush()
            os.fsync(fh.fileno())


def readback_ok(path: Path, expected_digest: str) -> bool:
    try:
        data = path.read_bytes()
        return hashlib.sha256(data).hexdigest() == expected_digest
    except OSError:
        return False


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("run_root", nargs="?", default=None, help="Stage run root (e.g. artifacts/stage-b)")
    ap.add_argument("--stage", default="stage-b", help="stage label used in manifest naming")
    args = ap.parse_args()

    run_root = Path(args.run_root) if args.run_root else ROOT / "artifacts" / args.stage
    run_root = run_root.resolve()

    problems: list[str] = []
    slots: dict[str, dict] = {}
    for task in TASKS:
        for rep in REPS:
            for arm in ARMS:
                ws = run_root / task / f"rep{rep}" / f"{arm}_ws"
                slot_key = f"{task}/rep{rep}/{arm}"
                outcome_path = ws / "normalized" / "outcome_result.json"
                hist_path = ws / "normalized" / "evaluation_history.jsonl"
                audit_path = ws / "normalized" / "post_run_audit.json"

                outcome = read_json(outcome_path)
                valid = bool(outcome and outcome.get("valid"))

                entry: dict = {
                    "task": task,
                    "rep": rep,
                    "arm": arm,
                    "workspace": str(ws),
                    "status": "valid" if valid else ("invalid" if outcome is not None else "missing"),
                }
                if outcome is not None:
                    entry["best_score"] = outcome.get("best_score")
                    entry["baseline_score"] = outcome.get("baseline_score")
                    entry["evaluation_count"] = outcome.get("evaluation_count")
                    entry["runner_contract"] = outcome.get("runner_contract")
                    entry["mounted_artifacts"] = outcome.get("mounted_artifacts") or []
                    entry["source_valid"] = bool(outcome.get("source_valid"))
                else:
                    problems.append(f"{slot_key}: no normalized outcome_result.json (status missing)")

                # Hash the artifacts that back the reported outcome.
                entry["artifact_hashes"] = {
                    "outcome_result.json": sha256_file(outcome_path),
                    "evaluation_history.jsonl": sha256_file(hist_path),
                    "post_run_audit.json": sha256_file(audit_path),
                }
                # Brief hash: the mounted brief file inside the slot workspace (if any).
                brief_name = ARM_BRIEF_FILE.get(arm)
                brief_path = (ws / brief_name) if brief_name else None
                entry["brief_artifact"] = {
                    "file": brief_name,
                    "sha256": sha256_file(brief_path) if brief_path else None,
                }
                if valid and brief_name and brief_path and not brief_path.is_file():
                    problems.append(f"{slot_key}: report valid but mounted brief artifact missing (NFS loss)")

                # Budget / consumption evidence from the post-run audit.
                audit = read_json(audit_path)
                if audit:
                    entry["budget_audit"] = audit.get("budget_audit")
                    entry["model_audit"] = audit.get("model_audit")
                    entry["immutable_file_audit_status"] = (audit.get("immutable_file_audit") or {}).get("status")
                    entry["audit_status"] = audit.get("status")
                    if audit.get("status") != "ok":
                        problems.append(f"{slot_key}: post_run_audit status != ok ({audit.get('status')})")

                slots[slot_key] = entry

    # Frozen input brief hashes (the seed content for the structured arms).
    input_briefs = {}
    for task, fname in INPUT_BRIEF_FILE.items():
        path = run_root / "input" / fname
        input_briefs[task] = {"file": fname, "sha256": sha256_file(path)}
        if not path.is_file():
            problems.append(f"input/{fname}: frozen input brief missing")

    present = sum(1 for e in slots.values() if e["status"] != "missing")
    manifest = {
        "contract_version": CONTRACT_VERSION,
        "stage": args.stage,
        "run_root": str(run_root),
        "model": "glm-flash",
        "expected_slots": len(slots),
        "coverage": {
            "valid": sum(1 for e in slots.values() if e["status"] == "valid"),
            "invalid": sum(1 for e in slots.values() if e["status"] == "invalid"),
            "missing": sum(1 for e in slots.values() if e["status"] == "missing"),
        },
        "slots": slots,
        "input_briefs": input_briefs,
        "errors": problems,
        "manifest_ok": not problems,
    }

    print(json.dumps({"coverage": manifest["coverage"], "errors": problems,
                      "manifest_ok": manifest["manifest_ok"]}, ensure_ascii=False, indent=2))
    if not manifest["manifest_ok"]:
        # On validation failure, do NOT write or overwrite an existing manifest:
        # a stage report must never be silently replaced by a manifest that failed.
        print("MANIFEST INVALID: existing manifest (if any) left untouched; no overwrite.", file=sys.stderr)
        return 1

    # Atomic write + read-back validation; never overwrite an existing manifest on failure.
    stage_tag = args.stage.replace("-", "_")
    manifest_path = run_root / f"{stage_tag}_manifest.json"
    sha_path = run_root / f"{stage_tag}_manifest.json.sha256"
    data = serialize(manifest)
    digest = hashlib.sha256(data).hexdigest()
    try:
        atomic_write_json(manifest_path, data, sha_path)
    except Exception as exc:  # noqa: BLE001
        print(f"MANIFEST WRITE FAILED: {exc}; existing manifest left untouched", file=sys.stderr)
        return 2
    if not readback_ok(manifest_path, digest):
        print(f"MANIFEST READBACK MISMATCH at {manifest_path}; do not trust report", file=sys.stderr)
        return 3

    print(f"WROTE {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
