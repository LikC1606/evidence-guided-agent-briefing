#!/usr/bin/env python3
"""Read-only historical PMLBmini result audit.

Walks existing PMLBmini campaign output roots and cross-validates, for every
matched arm, the public (inner-dev) best ROC-AUC and the sealed outer-test
ROC-AUC from their authoritative sources. It never re-scores old endpoints and
never writes a public score into an outer-test column. Missing/unverifiable
sources are reported as gaps, not filled with zeros or substituted values.

Outputs (under --output):
  run_index.jsonl             one row per audited arm/run
  verified_results.csv        rows that pass cross-field validation
  metric_discrepancies.md     markdown report of conflicts/gaps
  audit_summary.json          campaign-level aggregate + audit_status
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Iterable

CONTRACT = "egab.pmlbmini_result_audit.v1"
DEFAULT_ARMS = ["NO_BRIEF", "FREE_TEXT_BRIEF", "VERIFIED_POLICY_BRIEF"]


def read_json(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"cannot read JSON {path}: {error}") from error
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def find_campaign_roots(repo_root: Path) -> list[Path]:
    pmlb = repo_root / "artifacts" / "five-paper-reuse" / "pmlbmini"
    if not pmlb.is_dir():
        return []
    return sorted(
        path
        for path in pmlb.iterdir()
        if path.is_dir() and path.name.startswith("pilot-matrix-")
    )


def campaign_blocks(campaign_root: Path) -> list[Path]:
    blocks_root = campaign_root / "blocks"
    if not blocks_root.is_dir():
        return []
    found: list[Path] = []
    for ds in sorted(blocks_root.iterdir()):
        if not ds.is_dir():
            continue
        for fold in sorted(ds.iterdir()):
            if not fold.is_dir():
                continue
            for seed in sorted(fold.iterdir()):
                summary = seed / "matched_endpoint_summary.json"
                if summary.is_file():
                    found.append(seed)
    return found


def matched_summary(status: dict[str, Any]) -> Any:
    return status.get("status") in ("ok", "partial", "in_progress")


def arm_outcome_path(block: Path, arm: str) -> Path:
    return block / "runs" / arm / "normalized" / "outcome_result.json"


def arm_post_audit_path(block: Path, arm: str) -> Path:
    return block / "runs" / arm / "normalized" / "post_run_audit.json"


def endpoint_path(block: Path, arm: str) -> Path:
    return block / "endpoint_results" / f"{arm}.json"


def audit_run(campaign: str, block: Path, summary: dict[str, Any], arm_rec: dict[str, Any], arm: str) -> dict[str, Any]:
    row: dict[str, Any] = {
        "campaign_id": campaign,
        "protocol_version": summary.get("contract_version"),
        "code_commit": summary.get("code_commit"),
        "dataset_id": summary.get("dataset_id"),
        "outer_fold": summary.get("outer_fold"),
        "split_seed": summary.get("split_seed"),
        "split_hash": summary.get("split_hash"),
        "arm": arm,
        "public_best_roc_auc": arm_rec.get("public_best_roc_auc"),
        "outer_test_roc_auc": None,
        "outer_test_from_summary": arm_rec.get("outer_test_roc_auc"),
        "public_source_file": None,
        "public_source_field": None,
        "endpoint_source_file": None,
        "endpoint_source_field": None,
        "completion_status": None,
        "audit_status": None,
        "first_attempt_status": None,
        "retry_count": None,
        "errors": [],
    }
    issues: list[str] = []

    # --- endpoint authority: endpoint_results/<ARM>.json ---------------------
    ep_path = endpoint_path(block, arm)
    if ep_path.is_file():
        try:
            ep = read_json(ep_path)
        except ValueError as error:
            issues.append(f"endpoint unreadable: {error}")
        else:
            outer = ep.get("outer_test_roc_auc")
            if isinstance(outer, (int, float)):
                row["outer_test_roc_auc"] = float(outer)
                row["endpoint_source_file"] = str(ep_path)
                row["endpoint_source_field"] = "outer_test_roc_auc"
                summary_outer = arm_rec.get("outer_test_roc_auc")
                if isinstance(summary_outer, (int, float)) and abs(float(summary_outer) - float(outer)) > 1e-9:
                    issues.append(
                        f"matched_summary.outer_test={summary_outer} != endpoint.outer_test={outer}"
                    )
            else:
                issues.append("endpoint file lacks numeric outer_test_roc_auc")
                row["audit_status"] = "missing_endpoint"
    else:
        row["endpoint_source_file"] = None
        row["audit_status"] = "missing_endpoint"
        issues.append("no endpoint_result file (endpoint missing)")

    # --- public authority: normalized outcome_result.json -------------------
    outcome_path = arm_outcome_path(block, arm)
    if outcome_path.is_file():
        try:
            outcome = read_json(outcome_path)
        except ValueError as error:
            issues.append(f"outcome unreadable: {error}")
        else:
            best = outcome.get("best_score")
            if isinstance(best, (int, float)):
                row["public_source_file"] = str(outcome_path)
                row["public_source_field"] = "best_score"
                summary_public = arm_rec.get("public_best_roc_auc")
                if isinstance(summary_public, (int, float)) and abs(float(summary_public) - float(best)) > 1e-9:
                    issues.append(
                        f"matched_summary.public={summary_public} != outcome.best_score={best}"
                    )
            row["evaluation_count"] = outcome.get("evaluation_count")
            row["best_candidate"] = outcome.get("best_candidate")
            row["outcome_valid"] = outcome.get("valid")
    else:
        issues.append("no normalized outcome_result.json (public source missing)")
        row["audit_status"] = "unavailable_source"

    # --- post-run audit / completion -----------------------------------------
    post = arm_post_audit_path(block, arm)
    row["post_run_audit_status"] = None
    if post.is_file():
        try:
            row["post_run_audit_status"] = read_json(post).get("status")
        except ValueError:
            pass

    if row["audit_status"] is None:
        # only "verified" when both public + endpoint present and no conflicts
        if not issues:
            row["audit_status"] = "verified"
        elif issues and row["public_source_file"] and row["endpoint_source_file"]:
            # both present but a cross-field conflict
            row["audit_status"] = "conflict"
        else:
            row["audit_status"] = "partial"

    row["errors"] = issues
    return row


def audit_campaign(campaign_path: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    campaign = campaign_path.name
    rows: list[dict[str, Any]] = []
    meta = {
        "campaign_id": campaign,
        "blocks": 0,
        "arms": 0,
        "verified": 0,
        "conflict": 0,
        "missing_endpoint": 0,
        "unavailable_source": 0,
        "partial": 0,
    }
    arm_order_file = campaign_path / "pilot_matrix.json"
    arms = DEFAULT_ARMS
    if arm_order_file.is_file():
        try:
            arms = read_json(arm_order_file).get("arms") or DEFAULT_ARMS
        except ValueError:
            pass
    for block in campaign_blocks(campaign_path):
        try:
            summary = read_json(block / "matched_endpoint_summary.json")
        except ValueError:
            continue
        meta["blocks"] += 1
        for arm_rec in summary.get("arms", []):
            arm = arm_rec.get("arm")
            if arm not in arms:
                continue
            row = audit_run(campaign, block, summary, arm_rec, arm)
            meta["arms"] += 1
            status = row["audit_status"]
            if status in ("verified", "partial") and not row["errors"] and row["outer_test_roc_auc"] is not None:
                meta["verified"] += 1
            elif status == "conflict":
                meta["conflict"] += 1
            elif status == "missing_endpoint":
                meta["missing_endpoint"] += 1
            elif status == "unavailable_source":
                meta["unavailable_source"] += 1
            else:
                meta["partial"] += 1
            rows.append(row)
    return rows, meta


def write_lines(path: Path, lines: Iterable[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path("."))
    parser.add_argument("--output", type=Path, default=Path("artifacts/egab-memory-v1/audit"))
    parser.add_argument("--no-rescore", action="store_true", help="read-only: never re-score old endpoints")
    args = parser.parse_args(argv)

    if not args.no_rescore:
        print("refusing to run without --no-rescore (audit is read-only)", file=sys.stderr)
        return 2

    repo_root = args.repo_root.expanduser().resolve()
    campaigns = find_campaign_roots(repo_root)
    all_rows: list[dict[str, Any]] = []
    campaign_meta: list[dict[str, Any]] = []
    for campaign in campaigns:
        rows, meta = audit_campaign(campaign)
        all_rows.extend(rows)
        campaign_meta.append(meta)

    out = args.output.expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)

    with (out / "run_index.jsonl").open("w", encoding="utf-8") as handle:
        for row in all_rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")

    verified = [r for r in all_rows if r["audit_status"] == "verified"]
    fields = [
        "campaign_id", "protocol_version", "dataset_id", "outer_fold",
        "split_seed", "arm", "public_best_roc_auc", "outer_test_roc_auc",
        "public_source_file", "public_source_field",
        "endpoint_source_file", "endpoint_source_field", "audit_status",
    ]
    with (out / "verified_results.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in verified:
            writer.writerow(row)

    lines = ["# PMLBmini Historical Result Audit", ""]
    lines.append(f"- contract: `{CONTRACT}`")
    lines.append(f"- checkout: {repo_root}/.git (see run_index.jsonl per-row)")
    lines.append("")
    lines.append("## Per-campaign summary")
    lines.append("")
    lines.append("| campaign | blocks | arms | verified | conflict | missing_endpoint | unavailable_source | partial |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for meta in campaign_meta:
        lines.append(
            f"| {meta['campaign_id']} | {meta['blocks']} | {meta['arms']} | "
            f"{meta['verified']} | {meta['conflict']} | {meta['missing_endpoint']} | "
            f"{meta['unavailable_source']} | {meta['partial']} |"
        )
    total = {k: 0 for k in ["blocks", "arms", "verified", "conflict", "missing_endpoint", "unavailable_source", "partial"]}
    for meta in campaign_meta:
        for key in total:
            total[key] += meta[key]
    lines.append(
        f"| **TOTAL** | {total['blocks']} | {total['arms']} | {total['verified']} | "
        f"{total['conflict']} | {total['missing_endpoint']} | {total['unavailable_source']} | {total['partial']} |"
    )
    lines.append("")
    lines.append("## Discrepancies and gaps")
    lines.append("")
    problems = [r for r in all_rows if r["errors"]]
    if not problems:
        lines.append("No cross-field conflicts or gaps detected in the audited campaigns.")
    else:
        for row in problems:
            loc = f"{row['campaign_id']} {row['dataset_id']}/fold{row['outer_fold']}/{row['arm']}"
            lines.append(f"- `{loc}`: {'; '.join(row['errors'])}")
    write_lines(out / "metric_discrepancies.md", lines)

    summary = {
        "contract": CONTRACT,
        "audit_status": "ok",
        "campaigns": campaign_meta,
        "totals": total,
        "output_dir": str(out),
        "note": "final metric must come from endpoint_source (outer_test_roc_auc); public_best_roc_auc is for process curves only",
    }
    (out / "audit_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(json.dumps({"audit_status": "ok", "campaigns": len(campaigns), "arms": total["arms"], "verified": total["verified"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
