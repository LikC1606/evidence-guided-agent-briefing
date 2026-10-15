#!/usr/bin/env python3
"""Analyze the complete frozen Stage-5 diagnostic, without cross-stage pooling."""
from __future__ import annotations

import argparse
import csv
import json
from math import comb
from pathlib import Path

from run_stage5 import ARMS, MODELS, ROOT, key, read_records, sha

CONTRASTS = {
    "matched_placement": ("matched_before", "matched_after"),
    "mismatched_placement": ("mismatched_before", "mismatched_after"),
    "matched_before_vs_base": ("matched_before", "base"),
    "mismatched_before_vs_base": ("mismatched_before", "base"),
    "matched_vs_mismatched_before": ("matched_before", "mismatched_before"),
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
    observed = [a-b for a, b in values if a is not None and b is not None]
    wins, losses = sum(d > 0 for d in observed), sum(d < 0 for d in observed)
    n = wins + losses
    exact = min(1., 2 * sum(comb(n, k) for k in range(min(wins, losses)+1)) / 2**n)
    lower = sum((a if a is not None else 0) - (b if b is not None else 1) for a,b in values)
    upper = sum((a if a is not None else 1) - (b if b is not None else 0) for a,b in values)
    return dict(pairs=len(values), observed_pairs=len(observed), wins=wins, losses=losses,
                ties=len(observed)-wins-losses,
                paired_delta=sum(observed)/len(observed) if observed else None,
                lower_bound=lower/len(values), upper_bound=upper/len(values),
                exact_p=exact if observed else None)


def write_csv(path, rows):
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, default=Path("paper/analysis/results/stage5_raw"))
    ap.add_argument("--out", type=Path, default=Path("paper/analysis/results"))
    args = ap.parse_args()
    mp = args.root / "manifest.json"
    m = json.loads(mp.read_text())
    mh = sha(mp)
    expected = {key(c) for c in m["cells"]}
    rows = read_records(args.root / "runs.jsonl", mh, expected)
    if set(rows) != expected:
        raise ValueError(f"incomplete diagnostic: {len(rows)}/{len(expected)}; no final report")
    for p, digest in m["sha256"].items():
        if sha(Path(p) if Path(p).is_absolute() else ROOT/p) != digest:
            raise ValueError(f"frozen source changed: {p}")
    sidecar = args.root / "service_provenance.json"
    if sidecar.exists():
        service = json.loads(sidecar.read_text())
        for p, digest in service["sha256"].items():
            if sha(Path(p) if Path(p).is_absolute() else ROOT/p) != digest:
                raise ValueError(f"service provenance changed: {p}")
    for r in rows.values():
        if r["prompt_sha256"] != m["prompts"][f"{r['problem_id']}/{r['arm']}"]["sha256"]:
            raise ValueError("prompt provenance mismatch")
    metrics = ("original", "normalized", "xml", "syntax", "length", "empty")
    summaries, task_rows, contrasts = [], [], []
    ids = [q for values in m["selected"].values() for q in values]
    for r in rows.values():
        task_rows.append(dict(model=r["model"], arm=r["arm"], problem_id=r["problem_id"],
                              library=r["library"], family=r["family"],
                              **{metric: value(r, metric) for metric in metrics}))
    for model in MODELS:
        for arm in ARMS:
            group = [rows[(model,arm,q)] for q in ids]
            calls = [c for r in group for c in r.get("reply", r).get("calls", [])]
            unknown = sum("transport_error" in r for r in group)
            summaries.append(dict(model=model, arm=arm, tasks=len(group), observed=len(group)-unknown,
                unknown=unknown, **{metric: sum(value(r,metric) or 0 for r in group) for metric in metrics},
                success_lower=sum(value(r,"original") or 0 for r in group)/len(group),
                success_upper=(sum(value(r,"original") or 0 for r in group)+unknown)/len(group),
                requests=len(calls), unknown_usage_requests=sum(not c.get("usage_available") for c in calls),
                prompt_tokens=sum(c.get("prompt_tokens",0) for c in calls),
                completion_tokens=sum(c.get("completion_tokens",0) for c in calls)))
        for name, (a,b) in CONTRASTS.items():
            for metric in ("xml", "original", "normalized", "length"):
                pairs = [(value(rows[(model,a,q)],metric),value(rows[(model,b,q)],metric)) for q in ids]
                contrasts.append(dict(model=model, contrast=name, left=a, right=b, metric=metric,
                                      **paired(pairs)))
    args.out.mkdir(parents=True, exist_ok=True)
    outputs = []
    for name, data in (("arm_summary", summaries), ("contrasts", contrasts), ("task_matrix", task_rows)):
        path = args.out/f"stage5_{name}.csv"
        write_csv(path, data)
        outputs.append(path)
    families = {(r["library"],r["family"]) for r in rows.values()}
    observed_total = sum('original' in r for r in rows.values())
    lines = ["# Stage-5 prospective placement diagnostic", "",
        f"Execution records: {len(rows)}/{len(expected)}; observed generations: {observed_total}; "
        f"transport unknown: {len(rows)-observed_total}; {len(ids)} reused tasks; {len(families)} perturbation families. "
        "One generation per cell, two models, fixed 4096-token ceiling, no feedback. "
        "Exact prompts and the protocol were frozen locally before generation. "
        "Tasks were sampled without consulting Stage-4 outcomes, but the intervention was motivated by those outcomes.", "",
        "Before/after pairs move the identical advisory block across the final solution boundary. "
        "The local delimiter context and recency change together. Matched/wrong-library bodies differ in content and length. "
        "No effects of changing the budget, semantic relevance alone, or trajectory recovery are identified.", "",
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
    lines += ["", "Primary contrasts are the two placement contrasts for XML occurrence and original correctness. "
              "Positive correctness differences favor before placement; negative XML differences mean fewer wrappers. "
              "All other contrasts are secondary. Exact paired tests are two-sided, exploratory and unadjusted. "
              "Missingness bounds are not confidence intervals. A nonsignificant contrast is not evidence of equivalence. "
              "One sample per cell and eight reused tasks limit both precision and generalization; no pooling with earlier stages.", ""]
    report = args.out/"stage5_analysis.md"
    report.write_text("\n".join(lines))
    outputs.append(report)
    provenance = dict(recorded_cells=len(rows), observed_generations=observed_total,
                      task_count=len(ids), family_count=len(families),
                      execution_manifest_sha256=mh,
                      sha256={str(p):sha(p) for p in [Path(__file__),mp,args.root/"runs.jsonl",*outputs,
                              *([sidecar] if sidecar.exists() else [])]})
    (args.out/"stage5_analysis_manifest.json").write_text(json.dumps(provenance,indent=2)+"\n")
    print(f"Wrote Stage-5 report: {len(rows)} cells, {len(ids)} tasks, {len(families)} families")
    for r in summaries:
        print(f"{r['model']} {r['arm']}: original={r['original']}/{r['observed']} "
              f"normalized={r['normalized']} xml={r['xml']} length={r['length']} unknown={r['unknown']}")


if __name__ == "__main__":
    main()
