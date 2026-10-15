#!/usr/bin/env python3
"""Zero-call audit for the two frozen PMLBmini matched-block campaigns.

The existing result audit checks whether public and sealed metrics are read
from their authoritative files.  This companion audit checks the experimental
unit around those metrics: the Cartesian block design, shared split and
budget, endpoint provenance, candidate identity, post-run audits, and overlap
between campaigns.  It never fits a model, opens an endpoint, or calls a
model service.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
from typing import Any


ARMS = ["NO_BRIEF", "FREE_TEXT_BRIEF", "VERIFIED_POLICY_BRIEF"]
CAMPAIGN_NAMES = ["pilot-matrix-v2", "pilot-matrix-v3-belief-loop"]


def read_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def close(a: Any, b: Any) -> bool:
    return isinstance(a, (int, float)) and isinstance(b, (int, float)) and abs(float(a) - float(b)) <= 1e-9


def block_key(dataset: str, fold: int, seed: int) -> str:
    return f"{dataset}/fold{fold}/seed{seed}"


def issue(issues: list[str], message: str) -> None:
    issues.append(message)


def canonical_task_label(task: Any, dataset: str, fold: int) -> bool:
    """Accept historical task-label variants when they name this block."""
    if not isinstance(task, str):
        return False
    normalized = task.lower()
    return dataset.lower() in normalized and str(fold) in normalized


def audit_campaign(campaign_root: Path) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    campaign = campaign_root.name
    pm = read_json(campaign_root / "pilot_matrix.json")
    selection = read_json(campaign_root / "pilot_selection.json")
    status = read_json(campaign_root / "matrix_execution_status.json")
    selected = [x["dataset_id"] for x in selection.get("selected_datasets", [])]
    expected = {
        (dataset, int(fold), int(seed))
        for dataset in selected
        for fold in pm.get("outer_folds", [])
        for seed in pm.get("agent_seeds", [])
    }

    metadata: dict[str, Any] = {
        "campaign_id": campaign,
        "selected_datasets": selected,
        "agent_seeds": pm.get("agent_seeds"),
        "outer_folds": pm.get("outer_folds"),
        "arms": pm.get("arms"),
        "runner_model": pm.get("runner_model"),
        "runner_reasoning_effort": pm.get("runner_reasoning_effort"),
        "deepscientist_skill": pm.get("deepscientist_skill"),
        "max_evaluations": pm.get("max_evaluations"),
        "split_seed": pm.get("split_seed"),
        "source_commit": pm.get("source_commit"),
        "selection_uses_arm_or_endpoint_outcomes": selection.get("selection_uses_arm_or_endpoint_outcomes"),
        "planned_blocks": status.get("planned_blocks"),
        "completed_blocks": status.get("completed_blocks"),
        "failed_blocks": status.get("failed_blocks"),
        "issues": [],
    }
    issues: list[str] = metadata["issues"]
    if pm.get("arms") != ARMS:
        issue(issues, f"pilot_matrix arms differ from registered order: {pm.get('arms')!r}")
    if selection.get("selection_uses_arm_or_endpoint_outcomes") is not False:
        issue(issues, "dataset selection does not explicitly declare outcome independence")
    if status.get("failed_blocks") != 0 or status.get("completed_blocks") != len(expected):
        issue(issues, "matrix_execution_status is not a closed, failure-free Cartesian matrix")
    if len(set(selected)) != len(selected):
        issue(issues, "selected dataset IDs are duplicated")

    rows: list[dict[str, Any]] = []
    blocks: list[dict[str, Any]] = []
    seen: set[tuple[str, int, int]] = set()
    blocks_root = campaign_root / "blocks"
    for summary_path in sorted(blocks_root.glob("*/*/*/matched_endpoint_summary.json")):
        block = summary_path.parent
        dataset_dir, fold_dir, seed_dir = block.parts[-3:]
        dataset = dataset_dir
        try:
            fold = int(fold_dir.removeprefix("fold"))
            seed = int(seed_dir.removeprefix("seed"))
        except ValueError:
            issue(issues, f"unparseable block path: {block}")
            continue
        key = (dataset, fold, seed)
        if key in seen:
            issue(issues, f"duplicate block key: {block_key(dataset, fold, seed)}")
        seen.add(key)
        summary = read_json(summary_path)
        block_issues: list[str] = []
        expected_task = f"pmlbmini/{dataset}/outer_fold_{fold}"
        if key not in expected:
            issue(block_issues, "block is outside the registered dataset/fold/seed Cartesian product")
        for field, expected_value in [("dataset_id", dataset), ("outer_fold", fold)]:
            if summary.get(field) != expected_value:
                issue(block_issues, f"summary.{field}={summary.get(field)!r} disagrees with path")
        if summary.get("contract_version") != "egab.pmlbmini_matched_endpoint_summary.v1":
            issue(block_issues, "unexpected matched summary contract")
        summary_arms = {record.get("arm"): record for record in summary.get("arms", [])}
        if set(summary_arms) != set(ARMS) or len(summary.get("arms", [])) != len(ARMS):
            issue(block_issues, f"summary arms are not exactly {ARMS!r}")
        material_path = block / "materialization_result.json"
        if material_path.is_file():
            material = read_json(material_path)
            for field, expected_value in [("dataset_id", dataset), ("outer_fold", fold), ("split_hash", summary.get("split_hash"))]:
                if material.get(field) != expected_value:
                    issue(block_issues, f"materialization.{field} disagrees with block")
            if material.get("status") != "ok":
                issue(block_issues, "materialization status is not ok")
        else:
            issue(block_issues, "missing materialization_result.json")

        manifest_path = block / "sealed_endpoint" / "endpoint_manifest.json"
        manifest = None
        if manifest_path.is_file():
            manifest = read_json(manifest_path)
            for field, expected_value in [("dataset_id", dataset), ("outer_fold", fold), ("split_hash", summary.get("split_hash"))]:
                if manifest.get(field) != expected_value:
                    issue(block_issues, f"endpoint_manifest.{field} disagrees with block")
            if manifest.get("single_open_per_arm") is not True:
                issue(block_issues, "endpoint manifest does not declare single_open_per_arm=true")
            outer_csv = block / "sealed_endpoint" / "outer_test.csv"
            if not outer_csv.is_file():
                issue(block_issues, "sealed outer_test.csv is missing")
            elif manifest.get("outer_test_csv_sha256") != sha256_file(outer_csv):
                issue(block_issues, "sealed outer_test.csv hash does not match endpoint manifest")
        else:
            issue(block_issues, "missing endpoint_manifest.json")

        split_hashes: set[str] = set()
        arm_failed = False
        for arm in ARMS:
            arm_rec = summary_arms.get(arm, {})
            ep_path = block / "endpoint_results" / f"{arm}.json"
            out_path = block / "runs" / arm / "normalized" / "outcome_result.json"
            post_path = block / "runs" / arm / "normalized" / "post_run_audit.json"
            arm_issues: list[str] = list(block_issues)
            task_label = None
            task_label_canonical = False
            ep = read_json(ep_path) if ep_path.is_file() else None
            out = read_json(out_path) if out_path.is_file() else None
            post = read_json(post_path) if post_path.is_file() else None
            if ep is None:
                issue(arm_issues, "missing endpoint result")
            else:
                for field, expected_value in [("arm", arm), ("dataset_id", dataset), ("outer_fold", fold), ("split_hash", summary.get("split_hash"))]:
                    if ep.get(field) != expected_value:
                        issue(arm_issues, f"endpoint.{field} disagrees with block")
                split_hashes.add(str(ep.get("split_hash")))
                if not isinstance(ep.get("outer_test_roc_auc"), (int, float)):
                    issue(arm_issues, "endpoint outer_test_roc_auc is not numeric")
                if ep.get("candidate_hash") != arm_rec.get("candidate_hash"):
                    issue(arm_issues, "endpoint candidate_hash disagrees with matched summary")
                if arm_rec.get("endpoint_result_sha256") != sha256_file(ep_path):
                    issue(arm_issues, "endpoint file hash disagrees with matched summary")
            if out is None:
                issue(arm_issues, "missing normalized outcome")
            else:
                for field, expected_value in [("arm", arm), ("seed", seed)]:
                    if out.get(field) != expected_value:
                        issue(arm_issues, f"outcome.{field}={out.get(field)!r} disagrees with expected {expected_value!r}")
                task_label = out.get("task")
                task_label_canonical = task_label == expected_task or canonical_task_label(task_label, dataset, fold)
                if out.get("evaluation_count") != pm.get("max_evaluations"):
                    issue(arm_issues, "outcome evaluation_count differs from registered budget")
                if out.get("valid") is not True:
                    issue(arm_issues, "normalized outcome is not valid")
                if not isinstance(out.get("best_score"), (int, float)):
                    issue(arm_issues, "outcome best_score is not numeric")
                if ep is not None and out.get("best_candidate") != ep.get("candidate"):
                    issue(arm_issues, "outcome best_candidate differs from endpoint candidate")
            if post is None:
                issue(arm_issues, "missing post_run_audit")
            else:
                if post.get("status") != "ok":
                    issue(arm_issues, f"post_run_audit status is {post.get('status')!r}")
                budget = post.get("budget_audit", {})
                if budget.get("status") != "ok" or budget.get("evaluation_count") != pm.get("max_evaluations") or budget.get("max_evaluations") != pm.get("max_evaluations"):
                    issue(arm_issues, "post-run budget audit does not match registered budget")
                model_audit = post.get("model_audit", {})
                if model_audit.get("status") != "ok" or model_audit.get("model") != pm.get("runner_model"):
                    issue(arm_issues, "post-run model audit does not match campaign model")
                immutable = post.get("immutable_file_audit", {})
                if immutable.get("status") != "ok":
                    issue(arm_issues, "immutable-file audit is not ok")
            rows.append({
                "campaign_id": campaign,
                "block": block_key(dataset, fold, seed),
                "dataset_id": dataset,
                "outer_fold": fold,
                "agent_seed": seed,
                "arm": arm,
                "public_best_roc_auc": out.get("best_score") if out else None,
                "outer_test_roc_auc": ep.get("outer_test_roc_auc") if ep else None,
                "candidate_hash": ep.get("candidate_hash") if ep else None,
                "split_hash": ep.get("split_hash") if ep else summary.get("split_hash"),
                "task_label": task_label if out else None,
                "task_label_canonical": task_label_canonical if out else False,
                "model_name": (post.get("model_audit", {}).get("model") if post else None),
                "model_matches_campaign": bool(post and post.get("model_audit", {}).get("model") == pm.get("runner_model")),
                "audit_status": "verified" if not arm_issues else "failed",
                "issues": arm_issues,
            })
            if arm_issues:
                arm_failed = True
        if len(split_hashes) > 1:
            issue(block_issues, "arms disagree on split_hash")
        if arm_failed:
            issue(block_issues, "one or more arm-level checks failed")
        blocks.append({
            "campaign_id": campaign,
            "block": block_key(dataset, fold, seed),
            "dataset_id": dataset,
            "outer_fold": fold,
            "agent_seed": seed,
            "split_hash": summary.get("split_hash"),
            "audit_status": "verified" if not block_issues else "failed",
            "issues": block_issues,
        })
    missing = sorted(expected - seen)
    extra = sorted(seen - expected)
    if missing:
        issue(issues, f"missing registered blocks: {[block_key(*x) for x in missing]}")
    if extra:
        issue(issues, f"unexpected blocks: {[block_key(*x) for x in extra]}")
    metadata["observed_blocks"] = len(seen)
    metadata["expected_blocks"] = len(expected)
    metadata["missing_blocks"] = [block_key(*x) for x in missing]
    metadata["unexpected_blocks"] = [block_key(*x) for x in extra]
    metadata["verified_blocks"] = sum(row["audit_status"] == "verified" for row in blocks)
    metadata["verified_arms"] = sum(row["audit_status"] == "verified" for row in rows)
    metadata["numeric_endpoint_arms"] = sum(isinstance(row["outer_test_roc_auc"], (int, float)) for row in rows)
    metadata["model_match_arms"] = sum(row["model_matches_campaign"] for row in rows)
    metadata["model_mismatch_arms"] = len(rows) - metadata["model_match_arms"]
    metadata["exact_task_label_arms"] = sum(row["task_label"] == f"pmlbmini/{row['dataset_id']}/outer_fold_{row['outer_fold']}" for row in rows)
    metadata["audit_status"] = "ok" if not issues and len(blocks) == len(expected) else "failed"
    return metadata, blocks, rows


def write_report(out: Path, metadata: list[dict[str, Any]], blocks: list[dict[str, Any]], rows: list[dict[str, Any]], overlap: dict[str, Any]) -> None:
    out.mkdir(parents=True, exist_ok=True)
    payload = {"contract": "egab.pmlbmini_matched_block_audit.v1", "campaigns": metadata, "overlap": overlap}
    (out / "matched_block_audit.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with (out / "matched_blocks.csv").open("w", encoding="utf-8", newline="") as handle:
        fields = ["campaign_id", "block", "dataset_id", "outer_fold", "agent_seed", "split_hash", "audit_status"]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows({key: row.get(key) for key in fields} for row in blocks)
    with (out / "matched_arms.csv").open("w", encoding="utf-8", newline="") as handle:
        fields = ["campaign_id", "block", "dataset_id", "outer_fold", "agent_seed", "arm", "public_best_roc_auc", "outer_test_roc_auc", "candidate_hash", "split_hash", "task_label", "task_label_canonical", "model_name", "model_matches_campaign", "audit_status"]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows({key: row.get(key) for key in fields} for row in rows)
    lines = ["# PMLBmini matched-block audit", "", "This report is read-only and uses saved artifacts only.", ""]
    lines += ["| campaign | expected blocks | observed | verified blocks | endpoint arms | model matches | model mismatches | status |", "|---|---:|---:|---:|---:|---:|---:|---|"]
    for item in metadata:
        lines.append(f"| {item['campaign_id']} | {item['expected_blocks']} | {item['observed_blocks']} | {item['verified_blocks']} | {item['numeric_endpoint_arms']} | {item['model_match_arms']} | {item['model_mismatch_arms']} | {item['audit_status']} |")
    lines += ["", "## Cross-campaign overlap", "", f"- matched block keys: {overlap['matched_block_keys']}", f"- split hashes identical across campaigns: {overlap['split_hash_matches']}", f"- split hash conflicts: {overlap['split_hash_conflicts']}", "- Endpoint values from the two campaigns are retained as separate protocol runs; they are not pooled as independent datasets.", ""]
    lines += ["| arm | same endpoint and candidate | endpoint differs or candidate differs |", "|---|---:|---:|"]
    for arm, counts in overlap["arm_comparison"].items():
        lines.append(f"| {arm} | {counts['same_endpoint_and_candidate']} | {counts['different']} |")
    lines += ["", "## Endpoint summary (all numeric sealed endpoints)", "", "| campaign | dataset | blocks | NO_BRIEF | FREE_TEXT_BRIEF | VERIFIED_POLICY_BRIEF | verified-minus-NO | verified-minus-FREE |", "|---|---|---:|---:|---:|---:|---:|---:|"]
    for campaign in sorted({row["campaign_id"] for row in rows}):
        datasets = sorted({row["dataset_id"] for row in rows if row["campaign_id"] == campaign})
        for dataset in datasets + ["ALL"]:
            subset = [row for row in rows if row["campaign_id"] == campaign and (dataset == "ALL" or row["dataset_id"] == dataset) and isinstance(row["outer_test_roc_auc"], (int, float))]
            means = {arm: sum(row["outer_test_roc_auc"] for row in subset if row["arm"] == arm) / sum(row["arm"] == arm for row in subset) for arm in ARMS}
            n = sum(row["arm"] == "NO_BRIEF" for row in subset)
            lines.append(f"| {campaign} | {dataset} | {n} | {means['NO_BRIEF']:.6f} | {means['FREE_TEXT_BRIEF']:.6f} | {means['VERIFIED_POLICY_BRIEF']:.6f} | {means['VERIFIED_POLICY_BRIEF']-means['NO_BRIEF']:+.6f} | {means['VERIFIED_POLICY_BRIEF']-means['FREE_TEXT_BRIEF']:+.6f} |")
    failures = [row for row in blocks if row["audit_status"] != "verified"]
    failures += [row for row in rows if row["audit_status"] != "verified"]
    lines += ["", "## Failures", ""]
    if not failures:
        lines.append("None.")
    else:
        for row in failures:
            lines.append(f"- `{row.get('campaign_id')} {row.get('block')} {row.get('arm', '')}`: {'; '.join(row['issues'])}")
    (out / "matched_block_audit.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, default=Path("."))
    parser.add_argument("--output", type=Path, default=Path("paper/analysis/results/top_tier_existing_pmlb_audit"))
    args = parser.parse_args()
    repo = args.repo_root.expanduser().resolve()
    root = repo / "artifacts" / "five-paper-reuse" / "pmlbmini"
    metadata: list[dict[str, Any]] = []
    all_blocks: list[dict[str, Any]] = []
    all_rows: list[dict[str, Any]] = []
    by_campaign_block: dict[str, dict[str, dict[str, Any]]] = {}
    by_campaign_arm: dict[str, dict[tuple[str, str], dict[str, Any]]] = {}
    for name in CAMPAIGN_NAMES:
        meta, blocks, rows = audit_campaign(root / name)
        metadata.append(meta)
        all_blocks.extend(blocks)
        all_rows.extend(rows)
        by_campaign_block[name] = {row["block"]: row for row in blocks}
        by_campaign_arm[name] = {(row["block"], row["arm"]): row for row in rows}
    keys = set(by_campaign_block[CAMPAIGN_NAMES[0]]) & set(by_campaign_block[CAMPAIGN_NAMES[1]])
    overlap = {
        "matched_block_keys": len(keys),
        "split_hash_matches": 0,
        "split_hash_conflicts": 0,
        "arm_comparison": {},
    }
    for key in sorted(keys):
        left = by_campaign_block[CAMPAIGN_NAMES[0]][key].get("split_hash")
        right = by_campaign_block[CAMPAIGN_NAMES[1]][key].get("split_hash")
        if left == right:
            overlap["split_hash_matches"] += 1
        else:
            overlap["split_hash_conflicts"] += 1
    for arm in ARMS:
        same = different = 0
        for key in sorted(keys):
            left = by_campaign_arm[CAMPAIGN_NAMES[0]].get((key, arm), {})
            right = by_campaign_arm[CAMPAIGN_NAMES[1]].get((key, arm), {})
            if close(left.get("outer_test_roc_auc"), right.get("outer_test_roc_auc")) and left.get("candidate_hash") == right.get("candidate_hash"):
                same += 1
            else:
                different += 1
        overlap["arm_comparison"][arm] = {"same_endpoint_and_candidate": same, "different": different}
    write_report(args.output.expanduser().resolve(), metadata, all_blocks, all_rows, overlap)
    status = "ok" if all(item["audit_status"] == "ok" for item in metadata) and overlap["split_hash_conflicts"] == 0 else "failed"
    print(json.dumps({"audit_status": status, "campaigns": len(metadata), "blocks": len(all_blocks), "arms": len(all_rows), "overlap": overlap}, ensure_ascii=False))
    return 0 if status == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
