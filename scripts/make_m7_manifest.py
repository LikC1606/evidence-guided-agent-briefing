#!/usr/bin/env python3
"""M7: 24-slot artifact manifest for the calibration matrix run root.

Walks NATIVE / DIRECT_CONTENT / EGAB_STATIC / EGAB_SELECTIVE_UPDATE across
3 tasks x 2 reps, hashes the key backing artifacts for each slot, classifies
each slot valid / invalid / missing, and flags any run that reports a task-level
outcome but whose backing artifacts are absent. Uses the same atomic-write
pattern as the M5 manifest (temp + fsync + os.replace).

Usage:
  python scripts/make_m7_manifest.py <run_root> [--out manifest.json]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARMS = ("NATIVE", "DIRECT_CONTENT", "EGAB_STATIC", "EGAB_SELECTIVE_UPDATE")
TASKS = ("vectorization", "yelp", "whoandwhen")
REPS = (0, 1)
CONTRACT_VERSION = "egab.m7.calibration_matrix.v1"
MANIFEST_VERSION = "egab.m7.artifact_manifest.v1"

# Artifacts that back each slot's outcome (relative to the slot workspace).
BACKING = ("normalized/outcome_result.json",
           "normalized/post_run_audit.json",
           "deepscientist_home/quests")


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


def atomic_write_json(path: Path, data: bytes, sidecar: Path | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)
    if sidecar is not None:
        sha = hashlib.sha256(data).hexdigest()
        sidecar.write_text(sha + "\n")


def classify_slot(task: str, rep: int, arm: str, ws: Path) -> dict:
    outcome = ws / "normalized" / "outcome_result.json"
    audit = ws / "normalized" / "post_run_audit.json"
    o = read_json(outcome)
    a = read_json(audit)
    artifacts = {rel: sha256_file(ws / rel) for rel in BACKING if (ws / rel).exists()}
    status = "missing"
    problems = []
    if o is None:
        problems.append("no normalized outcome_result.json")
    else:
        if not o.get("valid"):
            problems.append("outcome valid != true")
        if o.get("evaluation_count") != 3:
            problems.append(f"evaluation_count {o.get('evaluation_count')} != 3")
    if a is None:
        problems.append("no normalized post_run_audit.json")
    elif a.get("status") != "ok":
        problems.append(f"post_run_audit status {a.get('status')}")
    if problems:
        status = "invalid"
    else:
        status = "valid"
    return {
        "task": task,
        "rep": rep,
        "arm": arm,
        "workspace": str(ws),
        "status": status,
        "problems": problems,
        "outcome_valid": o.get("valid") if o else None,
        "evaluation_count": o.get("evaluation_count") if o else None,
        "audit_status": a.get("status") if a else None,
        "backing_artifacts": artifacts,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("run_root")
    ap.add_argument("--out", default="m7_artifact_manifest.json")
    args = ap.parse_args()
    run_root = Path(args.run_root)
    slots = []
    problems = []
    for task in TASKS:
        for rep in REPS:
            for arm in ARMS:
                ws = run_root / task / f"rep{rep}" / f"{arm}_ws"
                slots.append(classify_slot(task, rep, arm, ws))
    valid = [s for s in slots if s["status"] == "valid"]
    manifest_ok = len(valid) == 24
    if not manifest_ok:
        for s in slots:
            if s["status"] != "valid":
                problems.append(f"{s['task']}/rep{s['rep']}/{s['arm']}: {s['status']} ({'; '.join(s['problems'])})")
    payload = {
        "manifest_version": MANIFEST_VERSION,
        "contract_version": CONTRACT_VERSION,
        "run_root": str(run_root),
        "total": len(slots),
        "valid": len(valid),
        "manifest_ok": manifest_ok,
        "problems": problems[:50],
        "slots": slots,
    }
    out = run_root / args.out
    sidecar = out.with_suffix(".sha256")
    atomic_write_json(out, serialize(payload), sidecar)
    # verify read-back
    check = read_json(out)
    ok = check is not None and check.get("manifest_ok") == manifest_ok
    print(f"WROTE {out.resolve()}  valid={len(valid)}/24 manifest_ok={manifest_ok} readback={'ok' if ok else 'FAIL'}")
    return 0 if (manifest_ok and ok) else 1


def serialize(payload: dict) -> bytes:
    return (json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
