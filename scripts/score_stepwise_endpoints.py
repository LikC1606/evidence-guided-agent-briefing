#!/usr/bin/env python3
"""Freeze stepwise-live run incumbents and score them on the sealed outer test (§7.1).

For each completed stepwise diagnostic run, pick the best *public* candidate
(kind == "candidate", max public roc_auc) as the frozen incumbent, then fit it on
the sealed outer-train and report outer_test_roc_auc on the sealed outer-test. The
score is written idempotently under endpoints/ and never fed back to a proposer or
updater. Public scores remain untouched.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path as _Path
sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

import json
from pathlib import Path
from typing import Any


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def best_candidate(workspace: Path) -> dict[str, Any]:
    ev_path = workspace / "benchmark" / "evaluation_history.jsonl"
    rows = [json.loads(line) for line in ev_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    cands = [r for r in rows if r.get("kind") == "candidate"]
    if not cands:
        raise ValueError(f"{workspace.name}: no candidate rows to freeze")
    return max(cands, key=lambda r: r["roc_auc"])


def score(incumbent: dict[str, Any], task_root: Path, endpoint_root: Path) -> dict[str, Any]:
    from sklearn.metrics import roc_auc_score
    import pandas as pd
    from scripts.pmlbmini_deepscientist_adapter import build_estimator, object_hash
    split_manifest = read_json(task_root / "split_manifest.json")
    endpoint_manifest = read_json(endpoint_root / "endpoint_manifest.json")
    if split_manifest["split_hash"] != endpoint_manifest["split_hash"]:
        raise ValueError("search and endpoint split hashes do not match")
    contract = read_json(task_root / "evaluation_contract.json")
    train = pd.read_csv(task_root / "public_outer_train.csv")
    test = pd.read_csv(endpoint_root / "outer_test.csv")
    y_train = train.pop("target").astype(int)
    y_test = test.pop("target").astype(int)
    train_ids = train.pop("row_id").tolist()
    test_ids = test.pop("row_id").tolist()
    if set(train_ids) & set(test_ids):
        raise ValueError("outer-train and outer-test row IDs overlap")
    cfg = incumbent["candidate"]
    est = build_estimator(cfg, seed=int(contract["seed"]))
    est.fit(train, y_train)
    tp = est.predict_proba(test)[:, 1]
    return {
        "contract_version": "egab.pmlbmini_endpoint_result.v1",
        "arm": incumbent.get("arm"),
        "task": incumbent.get("task"),
        "repeat": incumbent.get("repeat"),
        "run_id": incumbent.get("run_id"),
        "dataset_id": endpoint_manifest["dataset_id"],
        "outer_fold": endpoint_manifest["outer_fold"],
        "split_hash": endpoint_manifest["split_hash"],
        "seed": contract["seed"],
        "public_best_roc_auc": incumbent["roc_auc"],
        "candidate": cfg,
        "candidate_hash": object_hash(cfg),
        "metric": "roc_auc",
        "metric_direction": "higher_is_better",
        "outer_test_roc_auc": float(roc_auc_score(y_test, tp)),
        "test_labels_hash": object_hash(y_test.tolist()),
        "test_predictions_hash": object_hash([float(v) for v in tp]),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--runs", required=True, help="JSON file mapping run-id -> {task,repeat,arm,workspace}")
    ap.add_argument("--rows-root", required=True, help="blocks root with <task>/fold0/seed230824/...")
    ap.add_argument("--output-dir", required=True, help="endpoints output dir")
    ap.add_argument("--force", action="store_true", help="re-score even if output exists (idempotence override)")
    ap.add_argument("--only", default="", help="comma list of run-ids to score (filter)")
    args = ap.parse_args()

    runs = read_json(Path(args.runs))
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    only = set(x for x in args.only.split(",") if x)
    results = []
    for run_id, meta in sorted(runs.items()):
        if only and run_id not in only:
            continue
        arm = meta["arm"]
        task = meta["task"]
        ws = Path(meta["workspace"])
        endpoint_root = Path(args.rows_root) / task / "fold0" / "seed230824" / "sealed_endpoint"
        task_root = Path(args.rows_root) / task / "fold0" / "seed230824" / "search_task"
        out = out_dir / f"{task}__rep{meta['repeat']}__{arm}.json"
        if out.exists() and not args.force:
            res = read_json(out)
            results.append(res)
            print(f"skip (exists): {out.name} outer_test_roc_auc={res.get('outer_test_roc_auc')}")
            continue
        incumbent = best_candidate(ws)
        incumbent["arm"] = arm
        incumbent["task"] = task
        incumbent["repeat"] = meta["repeat"]
        incumbent["run_id"] = run_id
        res = score(incumbent, task_root, endpoint_root)
        write_json(out, res)
        results.append(res)
        print(f"scored: {out.name} public_best={res['public_best_roc_auc']:.4f} outer_test_roc_auc={res['outer_test_roc_auc']:.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
