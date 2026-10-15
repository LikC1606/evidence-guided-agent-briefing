#!/usr/bin/env python3
"""Audit agreement between Stage-8 visible probes and hidden scoring."""
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

from run_stage8 import IDS, ROOT, SPECS, key, public_probe, read_records, sha


def write_csv(path: Path, rows: list[dict]) -> None:
    fields = list(rows[0]) if rows else []
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("paper/analysis/results/stage8_raw"))
    parser.add_argument("--out", type=Path, default=Path("paper/analysis/results"))
    args = parser.parse_args()

    manifest_path = args.root / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest_sha = sha(manifest_path)
    expected = {key(cell) for cell in manifest["cells"]}
    rows = read_records(args.root / "runs.jsonl", manifest_sha, expected)
    if set(rows) != expected:
        raise ValueError(f"incomplete Stage-8 records: {len(rows)}/{len(expected)}")

    audited = []
    for row in rows.values():
        problem_id = int(row["problem_id"])
        probe = public_probe(row["code"], SPECS[problem_id])
        public_pass = int(probe["returncode"] == 0)
        hidden_pass = int(row["original"]["all_passed"])
        audited.append({
            "model": row["model"],
            "arm": row["arm"],
            "problem_id": problem_id,
            "public_pass": public_pass,
            "hidden_pass": hidden_pass,
            "agreement": int(public_pass == hidden_pass),
            "operation_retained": row.get("operation_retained"),
            "empty": int(not row.get("reply", {}).get("text", "").strip()),
            "length": int(row.get("reply", {}).get("finish_reason") == "length"),
            "public_error": probe["error"],
            "public_program_sha256": probe["program_sha256"],
        })

    args.out.mkdir(parents=True, exist_ok=True)
    matrix_path = args.out / "stage8_public_probe_matrix.csv"
    write_csv(matrix_path, audited)

    total = len(audited)
    public_success = sum(row["public_pass"] for row in audited)
    hidden_success = sum(row["hidden_pass"] for row in audited)
    discordant = sum(not row["agreement"] for row in audited)
    grouped = defaultdict(lambda: {"cells": 0, "public_success": 0, "hidden_success": 0})
    for row in audited:
        group = grouped[(row["model"], row["arm"])]
        group["cells"] += 1
        group["public_success"] += row["public_pass"]
        group["hidden_success"] += row["hidden_pass"]

    lines = [
        "# Stage-8 public-probe concordance audit",
        "",
        f"The frozen visible probes were rerun on all {total} completed Stage-8 candidates. "
        f"Public probes passed {public_success}/{total}; hidden scoring passed "
        f"{hidden_success}/{total}; discordant cells were {discordant}/{total}.",
        "",
        "| Model | Arm | Cells | Public pass | Hidden pass | Discordant |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for (model, arm), group in sorted(grouped.items()):
        discordant_group = sum(
            row["model"] == model and row["arm"] == arm and not row["agreement"]
            for row in audited
        )
        lines.append(
            f"| {model} | {arm} | {group['cells']} | {group['public_success']} | "
            f"{group['hidden_success']} | {discordant_group} |"
        )
    lines += [
        "",
        "This is a scoring-alignment audit, not an independent validation set. The probes "
        "were frozen from visible task inputs, contracts, and installed library behavior "
        "for four retrospectively selected cases. Concordance therefore supports using "
        "the probe as a local diagnostic in this protocol, but it does not establish "
        "general hidden-test validity or a causal effect of public feedback. It also "
        "does not turn operation-marker changes into evidence of prior adoption, "
        "anchoring, or route pivoting.",
        "",
    ]
    report_path = args.out / "stage8_public_probe_audit.md"
    report_path.write_text("\n".join(lines))
    provenance = {
        "recorded_cells": total,
        "stage8_manifest_sha256": manifest_sha,
        "sha256": {
            str(Path(__file__)): sha(Path(__file__)),
            str(manifest_path): manifest_sha,
            str(args.root / "runs.jsonl"): sha(args.root / "runs.jsonl"),
            str(matrix_path): sha(matrix_path),
            str(report_path): sha(report_path),
        },
    }
    (args.out / "stage8_public_probe_audit_manifest.json").write_text(
        json.dumps(provenance, indent=2) + "\n"
    )
    print(f"Stage-8 public-probe audit: {public_success}/{total} public, "
          f"{hidden_success}/{total} hidden, {discordant} discordant")


if __name__ == "__main__":
    main()
