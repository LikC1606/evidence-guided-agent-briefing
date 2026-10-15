#!/usr/bin/env python3
"""Post-hoc parser sensitivity: evaluate complete XML wrappers without new generation."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from ds1000_eval import evaluate_solution
from aggregate_stage4 import outcome, bootstrap, CONTRASTS


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, default=Path("paper/analysis/results/stage4_raw"))
    ap.add_argument("--dataset", type=Path, default=Path("/tmp/ds1000.jsonl"))
    ap.add_argument("--out", type=Path, default=Path("paper/analysis/results"))
    ap.add_argument("--eval-python", required=True)
    args = ap.parse_args()
    manifest_path = args.root / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest_hash = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    if hashlib.sha256(args.dataset.read_bytes()).hexdigest() != manifest["sha256"][str(args.dataset)]:
        raise ValueError("dataset changed")
    if args.eval_python != manifest["eval_python"]:
        raise ValueError("evaluator Python changed")
    problems = {r["metadata"]["problem_id"]: r for r in map(json.loads, args.dataset.read_text().splitlines())}
    records = {(r["model"], r["arm"], r["problem_id"]): r for p in args.root.glob("*/runs_*.jsonl")
               for r in map(json.loads, p.read_text().splitlines())}
    args.out.mkdir(parents=True, exist_ok=True)
    cache = args.out / "stage4_format_sensitivity_raw.jsonl"
    done = {}
    if cache.exists():
        for row in map(json.loads, cache.read_text().splitlines()):
            key = (row["model"], row["arm"], row["problem_id"], row["round"])
            if key in done or row["manifest_sha256"] != manifest_hash:
                raise ValueError("duplicate or inconsistent sensitivity record")
            done[key] = row
    candidates = {}
    for (model, arm, q), r in records.items():
        if r["manifest_sha256"] != manifest_hash:
            raise ValueError("inconsistent original record")
        for attempt in r["attempts"]:
            code = attempt.get("code", "")
            match = re.fullmatch(r"\s*<code>\s*\n(.*?)\n\s*</code>\s*", code, re.DOTALL)
            if match and any("SyntaxError:" in e for e in attempt.get("errors", [])):
                key = (model, arm, q, attempt["round"])
                sha = hashlib.sha256(code.encode()).hexdigest()
                if key in done and done[key]["original_code_sha256"] != sha:
                    raise ValueError("cached code changed")
                candidates[key] = (match[1].strip(), sha)
    def work(item):
        key, (code, sha) = item
        model, arm, q, round_index = key
        result = evaluate_solution(code, problems[q], python=args.eval_python, timeout=90)
        return dict(model=model, arm=arm, problem_id=q, round=round_index,
                    original_code_sha256=sha, manifest_sha256=manifest_hash,
                    stripped_code=code, **result)
    todo = [(key, value) for key, value in candidates.items() if key not in done]
    with cache.open("a") as handle, ThreadPoolExecutor(max_workers=2) as pool:
        for row in pool.map(work, todo):
            key = (row["model"], row["arm"], row["problem_id"], row["round"])
            handle.write(json.dumps(row) + "\n")
            handle.flush()
            done[key] = row
    summary = []
    for model in ("deepseek", "glm-flash"):
        for arm in ("base", "prior", "mismatched_prior", "feedback", "egab", "mismatched_feedback"):
            cells = [r for (m, a, _), r in records.items() if (m, a) == (model, arm)]
            checks = [r for (m, a, _, _), r in done.items() if (m, a) == (model, arm)]
            salvaged_first = sum(not r["pass_at_1"] and done.get((model, arm, r["problem_id"], 1), {}).get("all_passed", False) for r in cells)
            salvaged_budget = sum(not r["pass_at_budget"] and any(
                done.get((model, arm, r["problem_id"], a["round"]), {}).get("all_passed", False)
                for a in r["attempts"]) for r in cells)
            summary.append(dict(model=model, arm=arm, recorded_tasks=len(cells), wrapper_rounds=len(checks),
                                stripped_rounds_pass=sum(r["all_passed"] for r in checks),
                                observed_first_success=sum(r["pass_at_1"] for r in cells),
                                parser_salvaged_first=salvaged_first,
                                replay_first_success=sum(r["pass_at_1"] for r in cells) + salvaged_first,
                                observed_budget_success=sum(r["pass_at_budget"] for r in cells),
                                parser_salvaged_budget=salvaged_budget,
                                replay_budget_success=sum(r["pass_at_budget"] for r in cells) + salvaged_budget))
    with (args.out / "stage4_format_sensitivity.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(summary[0]))
        writer.writeheader()
        writer.writerows(summary)
    lines = ["# Post-hoc XML-wrapper parser sensitivity", "",
             "Only complete `<code>...</code>` wrappers associated with a syntax failure are stripped. The enclosed generated code is re-evaluated unchanged; no model calls, task replacements, prompt edits or repairs occur. Original scores remain primary.", "",
             "| model | arm | tasks | checked wrapper rounds / now passing | first original / replay | budget original / replay |",
             "|---|---|---:|---:|---:|---:|"]
    for r in summary:
        lines.append(f"| {r['model']} | {r['arm']} | {r['recorded_tasks']} | {r['wrapper_rounds']} / "
                     f"{r['stripped_rounds_pass']} | {r['observed_first_success']} / {r['replay_first_success']} | "
                     f"{r['observed_budget_success']} / {r['replay_budget_success']} |")
    lines += ["", "Replay is a fixed-candidate scoring sensitivity. Later candidates in feedback arms were generated after the original syntax feedback, so this is not a counterfactual trajectory under a different parser. It may expose endpoint dependence on interface compliance, but cannot identify how a reconfigured Agent would act. Counts remain task-level; wrapper rounds are dependent.", ""]
    ids = sorted({c["problem_id"] for c in manifest["cells"]})
    def replay(model, arm, q, budget):
        if any(done.get((model, arm, q, k), {}).get("all_passed") for k in range(1, budget + 1)):
            return 1
        return outcome(records.get((model, arm, q)), budget)
    contrasts = []
    for model in ("deepseek", "glm-flash"):
        for name, coefficients in CONTRASTS.items():
            if "interaction" in name:
                continue
            for budget in (1, 3):
                differences = []
                for q in ids:
                    values = {arm: replay(model, arm, q, budget) for arm in coefficients}
                    if all(x is not None for x in values.values()):
                        meta = problems[q]["metadata"]
                        differences.append((meta["library"], meta["perturbation_origin_id"],
                                            sum(c * values[a] for a, c in coefficients.items())))
                low, high, clusters = bootstrap(differences)
                ds = [x[2] for x in differences]
                contrasts.append(dict(model=model, contrast=name, budget=budget, paired_observed=len(ds),
                                      family_clusters=clusters, positive=sum(d > 0 for d in ds),
                                      negative=sum(d < 0 for d in ds), ties=sum(d == 0 for d in ds),
                                      replay_delta=round(sum(ds) / len(ds), 4) if ds else None,
                                      bootstrap_low=low, bootstrap_high=high))
    with (args.out / "stage4_format_sensitivity_contrasts.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(contrasts[0]))
        writer.writeheader()
        writer.writerows(contrasts)
    lines += ["| model | contrast | round | observed pairs | replay difference | 95% family bootstrap |",
              "|---|---|---:|---:|---:|---:|"]
    for r in contrasts:
        lines.append(f"| {r['model']} | {r['contrast']} | {r['budget']} | {r['paired_observed']} | "
                     f"{r['replay_delta']} | [{r['bootstrap_low']}, {r['bootstrap_high']}] |")
    (args.out / "stage4_format_sensitivity.md").write_text("\n".join(lines))
    print(f"evaluated {len(todo)} new wrappers; {len(done)} total cached checks; {len(records)} recorded cells")


if __name__ == "__main__":
    main()
