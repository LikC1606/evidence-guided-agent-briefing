#!/usr/bin/env python3
"""Analyze the frozen Stage-6 framing diagnostic without cross-stage pooling."""
from __future__ import annotations

import argparse
import csv
import json
from math import comb
from pathlib import Path

from run_stage6 import ARMS, MODELS, ROOT, key, read_records, sha

CONTRASTS = {
    "matched_framing": ("matched_defeasible", "matched_authoritative"),
    "mismatched_framing": ("mismatched_defeasible", "mismatched_authoritative"),
    "matched_defeasible_vs_base": ("matched_defeasible", "base"),
    "matched_authoritative_vs_base": ("matched_authoritative", "base"),
    "mismatched_defeasible_vs_base": ("mismatched_defeasible", "base"),
    "mismatched_authoritative_vs_base": ("mismatched_authoritative", "base"),
    "matched_vs_mismatched_defeasible": ("matched_defeasible", "mismatched_defeasible"),
    "matched_vs_mismatched_authoritative": ("matched_authoritative", "mismatched_authoritative"),
}


def value(row, metric):
    if "transport_error" in row:
        return None
    if metric in ("original", "normalized"):
        return int(row[metric]["all_passed"])
    if metric == "xml":
        return int(row["xml_wrapper"])
    if metric == "length":
        return int(row["reply"]["finish_reason"] == "length")
    if metric == "empty":
        return int(not row["reply"]["text"].strip())
    if metric == "syntax":
        return int(any("SyntaxError:" in e for e in row["original"]["errors"]))
    raise ValueError(metric)


def paired(values):
    observed = [a - b for a, b in values if a is not None and b is not None]
    wins = sum(d > 0 for d in observed)
    losses = sum(d < 0 for d in observed)
    n = wins + losses
    exact = min(1.0, 2 * sum(comb(n, k) for k in range(min(wins, losses) + 1)) / 2**n)
    lower = sum((a if a is not None else 0) - (b if b is not None else 1) for a, b in values)
    upper = sum((a if a is not None else 1) - (b if b is not None else 0) for a, b in values)
    return dict(pairs=len(values), observed_pairs=len(observed), wins=wins, losses=losses,
                ties=len(observed) - wins - losses,
                paired_delta=sum(observed) / len(observed) if observed else None,
                lower_bound=lower / len(values), upper_bound=upper / len(values),
                exact_p=exact if observed else None)


def write_csv(path, rows):
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, default=Path("paper/analysis/results/stage6_raw"))
    ap.add_argument("--out", type=Path, default=Path("paper/analysis/results"))
    args = ap.parse_args()
    manifest_path = args.root / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest_hash = sha(manifest_path)
    expected = {key(c) for c in manifest["cells"]}
    rows = read_records(args.root / "runs.jsonl", manifest_hash, expected)
    if set(rows) != expected:
        raise ValueError(f"incomplete diagnostic: {len(rows)}/{len(expected)}; no final report")
    for p, digest in manifest["sha256"].items():
        actual = sha(Path(p) if Path(p).is_absolute() else ROOT / p)
        if actual != digest:
            raise ValueError(f"frozen source changed: {p}")
    sidecar = args.root / "service_provenance.json"
    if sidecar.exists():
        for p, digest in json.loads(sidecar.read_text())["sha256"].items():
            actual = sha(Path(p) if Path(p).is_absolute() else ROOT / p)
            if actual != digest:
                raise ValueError(f"service provenance changed: {p}")
    for r in rows.values():
        prompt = manifest["prompts"][f"{r['problem_id']}/{r['arm']}"]
        if r["prompt_sha256"] != prompt["sha256"]:
            raise ValueError("prompt provenance mismatch")

    metrics = ("original", "normalized", "xml", "syntax", "length", "empty")
    ids = [q for values in manifest["selected"].values() for q in values]
    summaries, task_rows, contrasts = [], [], []
    for r in rows.values():
        task_rows.append(dict(model=r["model"], arm=r["arm"], problem_id=r["problem_id"],
                              library=r["library"], family=r["family"],
                              **{metric: value(r, metric) for metric in metrics}))
    for model in MODELS:
        for arm in ARMS:
            group = [rows[(model, arm, q)] for q in ids]
            calls = [c for r in group for c in r.get("reply", r).get("calls", [])]
            unknown = sum("transport_error" in r for r in group)
            summaries.append(dict(model=model, arm=arm, tasks=len(group), observed=len(group) - unknown,
                                  unknown=unknown,
                                  **{metric: sum(value(r, metric) or 0 for r in group) for metric in metrics},
                                  success_lower=sum(value(r, "original") or 0 for r in group) / len(group),
                                  success_upper=(sum(value(r, "original") or 0 for r in group) + unknown) / len(group),
                                  requests=len(calls),
                                  unknown_usage_requests=sum(not c.get("usage_available") for c in calls),
                                  prompt_tokens=sum(c.get("prompt_tokens", 0) for c in calls),
                                  completion_tokens=sum(c.get("completion_tokens", 0) for c in calls)))
        for name, (left, right) in CONTRASTS.items():
            for metric in ("xml", "original", "normalized", "syntax", "length", "empty"):
                pairs = [(value(rows[(model, left, q)], metric), value(rows[(model, right, q)], metric))
                         for q in ids]
                contrasts.append(dict(model=model, contrast=name, left=left, right=right, metric=metric,
                                      **paired(pairs)))

    args.out.mkdir(parents=True, exist_ok=True)
    outputs = []
    for name, data in (("arm_summary", summaries), ("contrasts", contrasts), ("task_matrix", task_rows)):
        path = args.out / f"stage6_{name}.csv"
        write_csv(path, data)
        outputs.append(path)

    lines = ["# Stage-6 defeasibility-framing diagnostic", "",
             f"Execution records: {len(rows)}/{len(expected)}; observed generations: "
             f"{sum('original' in r for r in rows.values())}; transport unknown: "
             f"{sum('transport_error' in r for r in rows.values())}; {len(ids)} reused tasks. "
             "One generation per cell, two models, fixed 4096-token ceiling, no feedback. "
             "Exact prompts and the protocol were frozen locally before generation. "
             "This is a framing diagnostic, not a test of route choice, anchoring, or harmful obedience.", "",
             "The matched and mismatched material bodies are held constant within each defeasible/authoritative pair; "
             "only the status paragraph changes. All material is placed before the solution boundary. "
             "Therefore the contrast identifies an endpoint difference under a framing intervention, while any change "
             "in reasoning, verification, or route selection remains unobserved.", "",
             "| Model | Arm | Original success / observed | Unknown | XML | Normalized success | Syntax | Length / empty | Known prompt / completion tokens |",
             "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    for r in summaries:
        lines.append(f"| {r['model']} | {r['arm']} | {r['original']}/{r['observed']} | {r['unknown']} | "
                     f"{r['xml']} | {r['normalized']} | {r['syntax']} | {r['length']}/{r['empty']} | "
                     f"{r['prompt_tokens']}/{r['completion_tokens']} |")
    lines += ["", "Normalized scores remove only complete outer XML wrappers from the same candidate. "
              "Empty length outputs remain observed failures. Unknown means transport failure, not an incorrect answer. "
              "Known tokens include returned requests; they are not billed costs. "
              f"Requests without observed usage: {sum(r['unknown_usage_requests'] for r in summaries)}.", "",
              "| Model | Contrast (left minus right) | Metric | Observed pairs | Wins / losses / ties | Difference | Full-cohort missingness bounds | Exact paired p |",
              "|---|---|---|---:|---:|---:|---:|---:|"]
    for r in contrasts:
        delta = f"{r['paired_delta']:+.3f}" if r['paired_delta'] is not None else "NA"
        p = f"{r['exact_p']:.4f}" if r['exact_p'] is not None else "NA"
        lines.append(f"| {r['model']} | {r['contrast']} | {r['metric']} | {r['observed_pairs']} | "
                     f"{r['wins']}/{r['losses']}/{r['ties']} | {delta} | "
                     f"[{r['lower_bound']:+.3f}, {r['upper_bound']:+.3f}] | {p} |")
    lines += ["", "Primary contrasts are the matched and mismatched defeasible-versus-authoritative pairs. "
              "Exact paired tests are two-sided, exploratory and unadjusted. Missingness bounds are not confidence intervals. "
              "A nonsignificant contrast is not evidence of equivalence. One sample per cell and eight reused tasks limit "
              "precision and generalization; no pooling with earlier stages.", ""]
    report = args.out / "stage6_analysis.md"
    report.write_text("\n".join(lines))
    outputs.append(report)
    provenance = dict(recorded_cells=len(rows), observed_generations=sum("original" in r for r in rows.values()),
                      task_count=len(ids), execution_manifest_sha256=manifest_hash,
                      sha256={str(p): sha(p) for p in [Path(__file__), manifest_path,
                                                       args.root / "runs.jsonl", *outputs,
                                                       *([sidecar] if sidecar.exists() else [])]})
    (args.out / "stage6_analysis_manifest.json").write_text(json.dumps(provenance, indent=2) + "\n")
    print(f"Wrote Stage-6 report: {len(rows)} cells, {len(ids)} tasks")
    for r in summaries:
        print(f"{r['model']} {r['arm']}: original={r['original']}/{r['observed']} "
              f"normalized={r['normalized']} xml={r['xml']} length={r['length']} unknown={r['unknown']}")


if __name__ == "__main__":
    main()
