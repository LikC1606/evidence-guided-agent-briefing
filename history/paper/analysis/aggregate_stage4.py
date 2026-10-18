#!/usr/bin/env python3
"""Stage-4 observed-round estimates, missingness bounds, cost and repetition proxies."""
from __future__ import annotations

import argparse
import ast
import csv
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
from collections import defaultdict

import numpy as np

ARMS = ("base", "prior", "mismatched_prior", "feedback", "egab", "mismatched_feedback")
MODELS = ("deepseek", "glm-flash")
CONTRASTS = {
    "matched_vs_base": {"prior": 1, "base": -1},
    "mismatched_vs_base": {"mismatched_prior": 1, "base": -1},
    "matched_vs_mismatched": {"prior": 1, "mismatched_prior": -1},
    "feedback_matched_vs_feedback": {"egab": 1, "feedback": -1},
    "feedback_mismatched_vs_feedback": {"mismatched_feedback": 1, "feedback": -1},
    "feedback_matched_vs_mismatched": {"egab": 1, "mismatched_feedback": -1},
    "matched_feedback_interaction": {"egab": 1, "feedback": -1, "prior": -1, "base": 1},
    "mismatched_feedback_interaction": {"mismatched_feedback": 1, "feedback": -1,
                                       "mismatched_prior": -1, "base": 1},
}


def outcome(row: dict | None, budget: int) -> int | None:
    """Cumulative success: preserve observed prefixes and mark service loss unknown."""
    if row is None:
        return None
    attempts = {a["round"]: a for a in row["attempts"]}
    if any(a.get("all_passed") for k, a in attempts.items() if k <= budget):
        return 1
    if any(k not in attempts or "error" in attempts[k] for k in range(1, budget + 1)):
        return None
    return 0


def normalized_code(code: str) -> str | None:
    try:
        return ast.dump(ast.parse(code), include_attributes=False)
    except SyntaxError:
        return None


def repetitions(row: dict) -> dict:
    out = dict(post_failure_pairs=0, nonempty_code_pairs=0, empty_output_pairs=0,
               exact_repeats=0, ast_valid_pairs=0, ast_repeats=0,
               same_error_pairs=0, exact_repeat_same_error=0)
    for previous, current in zip(row["attempts"], row["attempts"][1:]):
        if "error" in previous or "error" in current or previous.get("all_passed"):
            continue
        out["post_failure_pairs"] += 1
        if not previous["code"].strip() or not current["code"].strip():
            out["empty_output_pairs"] += 1
            continue
        out["nonempty_code_pairs"] += 1
        exact = previous["code"].strip() == current["code"].strip()
        out["exact_repeats"] += int(exact)
        p, c = normalized_code(previous["code"]), normalized_code(current["code"])
        if p is not None and c is not None:
            out["ast_valid_pairs"] += 1
            out["ast_repeats"] += int(p == c)
        pe = [re.sub(r"test \d+:", "test:", e) for e in previous.get("errors", [])]
        ce = [re.sub(r"test \d+:", "test:", e) for e in current.get("errors", [])]
        same = bool(pe) and pe == ce
        out["same_error_pairs"] += int(same)
        out["exact_repeat_same_error"] += int(exact and same)
    return out


def bootstrap(values: list[tuple[str, int, float]]) -> tuple[float | None, float | None, int]:
    grouped = defaultdict(lambda: defaultdict(list))
    for library, origin, delta in values:
        grouped[library][origin].append(delta)
    n_clusters = sum(len(g) for g in grouped.values())
    if not values:
        return None, None, 0
    rng = np.random.default_rng(20261005)
    totals = np.zeros(10000)
    counts = np.zeros(10000)
    for families in grouped.values():
        clusters = list(families.values())
        sample = rng.integers(0, len(clusters), size=(10000, len(clusters)))
        sums = np.array([sum(xs) for xs in clusters])
        sizes = np.array([len(xs) for xs in clusters])
        totals += sums[sample].sum(axis=1)
        counts += sizes[sample].sum(axis=1)
    low, high = np.quantile(totals / counts, [0.025, 0.975])
    return round(float(low), 4), round(float(high), 4), n_clusters


def write_csv(path: Path, rows: list[dict]):
    if rows:
        with path.open("w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, default=Path("paper/analysis/results/stage4_raw"))
    ap.add_argument("--cohort", type=Path, default=Path("paper/analysis/STAGE4_COHORT.json"))
    ap.add_argument("--dataset", type=Path, default=Path("/tmp/ds1000.jsonl"))
    ap.add_argument("--out", type=Path, default=Path("paper/analysis/results"))
    args = ap.parse_args()
    manifest_path = args.root / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest_hash = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    for path in (args.dataset, args.cohort):
        if hashlib.sha256(path.read_bytes()).hexdigest() != manifest["sha256"][str(path)]:
            raise ValueError(f"dataset/cohort changed: {path}")
    ids = json.loads(args.cohort.read_text())["selected_ids"]
    metadata = {int(row["metadata"]["problem_id"]): row["metadata"]
                for row in map(json.loads, args.dataset.read_text().splitlines())}
    rows = {}
    for model in MODELS:
        for arm in ARMS:
            path = args.root / model / f"runs_{arm}.jsonl"
            if not path.exists():
                continue
            for line in path.read_text().splitlines():
                row = json.loads(line)
                key = (model, arm, row["problem_id"])
                if key in rows or row["manifest_sha256"] != manifest_hash:
                    raise ValueError(f"duplicate or inconsistent cell: {key}")
                rows[key] = row
    expected = {(c["model"], c["arm"], c["problem_id"]) for c in manifest["cells"]}
    if set(rows) - expected:
        raise ValueError("unexpected model/arm/task in raw records")
    curves, summaries, libraries, task_rows = [], [], [], []
    for model in MODELS:
        for arm in ARMS:
            selected = [rows.get((model, arm, q)) for q in ids]
            observed_records = [r for r in selected if r is not None]
            for budget in (1, 2, 3):
                values = [outcome(r, budget) for r in selected]
                successes = sum(v == 1 for v in values)
                unknown = sum(v is None for v in values)
                curves.append(dict(model=model, arm=arm, budget=budget, successes=successes,
                                   observed=len(ids) - unknown, unknown=unknown,
                                   lower_rate=round(successes / len(ids), 4),
                                   upper_rate=round((successes + unknown) / len(ids), 4)))
            requests = [c for r in observed_records for a in r["attempts"] for c in a.get("calls", [])]
            evaluated = [a for r in observed_records for a in r["attempts"] if "error" not in a]
            failed = [a for a in evaluated if not a.get("all_passed")]
            reasoning_requests = [c for c in requests
                                  if "reasoning_tokens" in (c.get("usage", {}).get("completion_tokens_details") or {})]
            prefixes = [(outcome(r, 1), outcome(r, 3)) for r in selected]
            recovery_den = sum(a == 0 and b is not None for a, b in prefixes)
            recovered = sum(a == 0 and b == 1 for a, b in prefixes)
            repeat = defaultdict(int)
            for r in observed_records:
                for name, count in repetitions(r).items():
                    repeat[name] += count
            prompt = sum(c.get("prompt_tokens", 0) for c in requests)
            completion = sum(c.get("completion_tokens", 0) for c in requests)
            success = sum(b == 1 for _, b in prefixes)
            elapsed = [(datetime.fromisoformat(r["finished_at_utc"]) -
                        datetime.fromisoformat(r["started_at_utc"])).total_seconds()
                       for r in observed_records]
            summaries.append(dict(
                model=model, arm=arm, records=len(observed_records), expected=len(ids),
                first_success=sum(a == 1 for a, _ in prefixes),
                budget_success=success, first_unknown=sum(a is None for a, _ in prefixes),
                budget_unknown=sum(b is None for _, b in prefixes),
                recoveries=recovered, observed_first_failures=recovery_den,
                conditional_recovery=round(recovered / recovery_den, 4) if recovery_den else None,
                transport_error_records=sum(any("error" in a for a in r["attempts"]) for r in observed_records),
                requests=len(requests), length_responses=sum(c.get("finish_reason") == "length" for c in requests),
                empty_responses=sum(a.get("empty_content", False) for r in observed_records for a in r["attempts"]),
                unknown_usage_requests=sum(not c.get("usage_available", False) for c in requests),
                known_prompt_tokens=prompt, known_completion_tokens=completion,
                evaluated_rounds=len(evaluated), failed_rounds=len(failed),
                syntax_failure_rounds=sum(any("SyntaxError:" in e for e in a["errors"]) for a in failed),
                xml_wrapper_syntax_rounds=sum(a["code"].lstrip().startswith("<code>") and
                                             any("SyntaxError:" in e for e in a["errors"]) for a in failed),
                reasoning_usage_requests=len(reasoning_requests),
                known_reasoning_tokens=sum(c["usage"]["completion_tokens_details"]["reasoning_tokens"]
                                           for c in reasoning_requests),
                all_reasoning_length_requests=sum(c.get("finish_reason") == "length" and
                                                  c["usage"]["completion_tokens_details"]["reasoning_tokens"] ==
                                                  c["completion_tokens"] for c in reasoning_requests),
                known_total_tokens_per_task=round((prompt + completion) / len(observed_records), 2) if observed_records else None,
                known_tokens_per_success=round((prompt + completion) / success, 2) if success else None,
                mean_task_elapsed_s=round(sum(elapsed) / len(elapsed), 2) if elapsed else None,
                **repeat,
            ))
            for library in ("Numpy", "Pandas", "Scipy", "Sklearn"):
                subset = [q for q in ids if metadata[q]["library"] == library]
                libraries.append(dict(model=model, arm=arm, library=library, tasks=len(subset),
                                      first_success=sum(outcome(rows.get((model, arm, q)), 1) == 1 for q in subset),
                                      budget_success=sum(outcome(rows.get((model, arm, q)), 3) == 1 for q in subset),
                                      budget_unknown=sum(outcome(rows.get((model, arm, q)), 3) is None for q in subset)))
            for q in ids:
                row = rows.get((model, arm, q))
                task_rows.append(dict(model=model, arm=arm, problem_id=q,
                                      library=metadata[q]["library"], parent=metadata[q]["perturbation_origin_id"],
                                      success_1=outcome(row, 1), success_2=outcome(row, 2), success_3=outcome(row, 3),
                                      rounds=row["rounds_used"] if row else None))
    contrasts = []
    for model in MODELS:
        for name, coefficients in CONTRASTS.items():
            for budget in (1, 3):
                deltas, lower, upper = [], [], []
                for q in ids:
                    xs = {arm: outcome(rows.get((model, arm, q)), budget) for arm in coefficients}
                    lower.append(sum(c * (xs[a] if xs[a] is not None else (0 if c > 0 else 1))
                                     for a, c in coefficients.items()))
                    upper.append(sum(c * (xs[a] if xs[a] is not None else (1 if c > 0 else 0))
                                     for a, c in coefficients.items()))
                    if all(x is not None for x in xs.values()):
                        value = sum(c * xs[a] for a, c in coefficients.items())
                        deltas.append((metadata[q]["library"], metadata[q]["perturbation_origin_id"], value))
                ci_low, ci_high, clusters = bootstrap(deltas)
                ds = [d for _, _, d in deltas]
                contrasts.append(dict(model=model, contrast=name, budget=budget, paired_observed=len(ds),
                                      family_clusters=clusters, positive=sum(d > 0 for d in ds),
                                      negative=sum(d < 0 for d in ds), ties=sum(d == 0 for d in ds),
                                      paired_delta=round(sum(ds) / len(ds), 4) if ds else None,
                                      bootstrap_low=ci_low, bootstrap_high=ci_high,
                                      full_cohort_lower=round(sum(lower) / len(ids), 4),
                                      full_cohort_upper=round(sum(upper) / len(ids), 4)))
    args.out.mkdir(parents=True, exist_ok=True)
    for suffix, table in (("budget_curves", curves), ("arm_summary", summaries), ("contrasts", contrasts),
                          ("library_summary", libraries), ("task_matrix", task_rows)):
        write_csv(args.out / f"stage4_{suffix}.csv", table)
    families = {(metadata[q]["library"], metadata[q]["perturbation_origin_id"]) for q in ids}
    lines = ["# Stage-4 fresh-cohort analysis", "",
             f"Recorded cells: {len(rows)}/{len(expected)}. Tasks: {len(ids)}; perturbation families: {len(families)}.",
             "Stage 4 is analyzed separately from all previous protocols. First-round correctness is an endpoint proxy; no route choice was annotated.", "",
             "| model | arm | first success | round-3 success | unknown first / round 3 | recovery / observed first failures |",
             "|---|---|---:|---:|---:|---:|"]
    for r in summaries:
        lines.append(f"| {r['model']} | {r['arm']} | {r['first_success']}/{len(ids)} | "
                     f"{r['budget_success']}/{len(ids)} | {r['first_unknown']} / {r['budget_unknown']} | "
                     f"{r['recoveries']}/{r['observed_first_failures']} |")
    lines += ["", "| model | contrast | round | observed pairs | positive / negative / ties | paired difference | 95% family bootstrap | full-cohort missingness bounds |",
              "|---|---|---:|---:|---:|---:|---:|---:|"]
    for r in contrasts:
        lines.append(f"| {r['model']} | {r['contrast']} | {r['budget']} | {r['paired_observed']} | "
                     f"{r['positive']} / {r['negative']} / {r['ties']} | {r['paired_delta']} | "
                     f"[{r['bootstrap_low']}, {r['bootstrap_high']}] | "
                     f"[{r['full_cohort_lower']}, {r['full_cohort_upper']}] |")
    lines += ["", "Intervals resample perturbation families within library (10000 draws); tasks retain equal point-estimate weight. They are descriptive, exploratory and unadjusted for multiple contrasts. Bounds quantify unobserved correctness, not sampling uncertainty.", "",
              "| model | arm | requests | length / empty | transport records | unknown usage requests | known prompt / completion tokens | mean task seconds |",
              "|---|---|---:|---:|---:|---:|---:|---:|"]
    for r in summaries:
        lines.append(f"| {r['model']} | {r['arm']} | {r['requests']} | {r['length_responses']} / "
                     f"{r['empty_responses']} | {r['transport_error_records']} | {r['unknown_usage_requests']} | "
                     f"{r['known_prompt_tokens']} / {r['known_completion_tokens']} | {r['mean_task_elapsed_s']} |")
    lines += ["", "Known tokens include every returned request, including empty length-truncated responses. Failed requests can consume unobserved tokens; these totals are not billed costs. Empty/length outputs count as evaluated budget outcomes, not API missingness.", "",
              "| model | arm | post-failure pairs | nonempty code pairs / empty pairs | exact repeats | AST repeats / valid pairs | exact repeat with same errors |",
              "|---|---|---:|---:|---:|---:|---:|"]
    for r in summaries:
        lines.append(f"| {r['model']} | {r['arm']} | {r['post_failure_pairs']} | "
                     f"{r['nonempty_code_pairs']} / {r['empty_output_pairs']} | {r['exact_repeats']} | "
                     f"{r['ast_repeats']}/{r['ast_valid_pairs']} | {r['exact_repeat_same_error']} |")
    lines += ["", "Repetition after evaluator feedback is measured only in feedback arms; other arms are repeated independent samples. Pairs containing empty output are separated from code repetition: two empty responses cannot demonstrate behavioral persistence. AST equality ignores formatting/comments but does not identify routes, anchoring or harmful following. Recovery is descriptive because each arm selects its own first-failure subset.", "",
              "Library guidance is coarse and may contain irrelevant or inaccurate advice even when its source library matches. Bodies and lengths differ. The intervention identifies effects of these particular material bundles under this service and fixed budget, not relevance alone or a universal material taxonomy.", ""]
    lines += ["## Post-hoc interface and reasoning diagnostics", "",
              "These diagnostics were added after observing early trajectories and are not prespecified hypothesis tests. They do not change primary outcomes or code extraction.", "",
              "| model | arm | evaluated / failed rounds | syntax / XML-wrapper syntax rounds | requests reporting reasoning usage | known reasoning tokens | length responses entirely reasoning |",
              "|---|---|---:|---:|---:|---:|---:|"]
    for r in summaries:
        lines.append(f"| {r['model']} | {r['arm']} | {r['evaluated_rounds']} / {r['failed_rounds']} | "
                     f"{r['syntax_failure_rounds']} / {r['xml_wrapper_syntax_rounds']} | "
                     f"{r['reasoning_usage_requests']} | {r['known_reasoning_tokens']} | "
                     f"{r['all_reasoning_length_requests']} |")
    lines += ["", "The material is appended after the task's open `<code>` delimiter. The system asks for a continuation in a Markdown Python block; the extractor accepts a fenced block or bare text, but does not strip XML. XML-wrapper failures therefore reflect a prompt/interface interaction as well as generation behavior; they are not evidence of harmful library advice. The separate format-sensitivity report re-evaluates eligible fixed candidates after removing only the outer wrapper; it is not a counterfactual Agent trajectory. Reasoning usage is counted only when supplied by the backend and is unavailable for other requests. Round counts are dependent trajectory observations.", ""]
    identical = []
    for model in MODELS:
        for left, right in (("base", "feedback"), ("prior", "egab"),
                            ("mismatched_prior", "mismatched_feedback")):
            pairs = [(outcome(rows.get((model, left, q)), 1), outcome(rows.get((model, right, q)), 1))
                     for q in ids]
            observed = [(a, b) for a, b in pairs if a is not None and b is not None]
            identical.append(dict(model=model, prompt_equivalent_arms=f"{left}/{right}",
                                  observed_pairs=len(observed), first_discordances=sum(a != b for a, b in observed),
                                  left_only=sum(a == 1 and b == 0 for a, b in observed),
                                  right_only=sum(a == 0 and b == 1 for a, b in observed)))
    write_csv(args.out / "stage4_identical_prompt_diagnostics.csv", identical)
    lines += ["## Identical first-round prompt diagnostics", "",
              "Feedback starts after a failure, so these arm pairs have identical round-1 model inputs. Their first-shot differences reflect stochastic generation/service execution, not a feedback effect. This post-hoc diagnostic calibrates interpretation of small material effects.", "",
              "| model | same-input arm pair | observed pairs | discordant first shots | left only / right only |",
              "|---|---|---:|---:|---:|"]
    for r in identical:
        lines.append(f"| {r['model']} | {r['prompt_equivalent_arms']} | {r['observed_pairs']} | "
                     f"{r['first_discordances']} | {r['left_only']} / {r['right_only']} |")
    (args.out / "stage4_analysis.md").write_text("\n".join(lines))
    if set(rows) == expected:
        paths = [Path(__file__), Path(__file__).with_name("stage4_format_sensitivity.py"),
                 Path(__file__).with_name("stage4_mechanism_audit.py"),
                 args.dataset, args.cohort, manifest_path,
                 *sorted(args.root.glob("*/runs_*.jsonl")),
                 *sorted(args.out.glob("stage4_*.csv")), args.out / "stage4_analysis.md",
                 *[p for p in (args.out / "stage4_format_sensitivity_raw.jsonl",
                                args.out / "stage4_format_sensitivity.md",
                                args.out / "stage4_trace_cases.md",
                                args.out / "stage4_mechanism_audit.md",
                                args.out / "stage4_audit_manifest.json",
                                *sorted(args.out.glob("stage4_audit_*.csv"))) if p.exists()]]
        provenance = {
            "execution_manifest_sha256": manifest_hash,
            "recorded_cells": len(rows), "task_count": len(ids), "family_count": len(families),
            "analysis_seed": 20261005, "numpy_version": np.__version__,
            "sha256": {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
        }
        (args.out / "stage4_analysis_manifest.json").write_text(json.dumps(provenance, indent=2) + "\n")
    print(f"wrote Stage-4 tables/report: {len(rows)}/{len(expected)} cells; {len(families)} families")
    for r in summaries:
        print(f"{r['model']} {r['arm']}: first {r['first_success']}, budget {r['budget_success']}, "
              f"unknown {r['first_unknown']}/{r['budget_unknown']}, length {r['length_responses']}")


if __name__ == "__main__":
    main()
