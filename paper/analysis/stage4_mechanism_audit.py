#!/usr/bin/env python3
"""Audit observable Stage-4 failures using frozen records and cached XML replays.

No model calls or code execution. Original outcomes remain primary.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import re

MODELS = ("deepseek", "glm-flash")
ARMS = ("base", "prior", "mismatched_prior", "feedback", "egab", "mismatched_feedback")
FEEDBACK = {"feedback", "egab", "mismatched_feedback"}
PAIRS = (
    ("matched_vs_base", "prior", "base"),
    ("mismatched_vs_base", "mismatched_prior", "base"),
    ("matched_vs_mismatched", "prior", "mismatched_prior"),
    ("feedback_matched_vs_feedback", "egab", "feedback"),
    ("feedback_mismatched_vs_feedback", "mismatched_feedback", "feedback"),
    ("feedback_matched_vs_mismatched", "egab", "mismatched_feedback"),
)
CATEGORIES = (
    "success", "empty_length", "empty_other", "wrapper_replay_pass",
    "wrapper_replay_fail", "wrapper_unchecked", "syntax_other",
    "nonempty_failure_without_syntax_error",
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, default=Path("paper/analysis/results/stage4_raw"))
    ap.add_argument("--out", type=Path, default=Path("paper/analysis/results"))
    args = ap.parse_args()
    manifest_path = args.root / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest_sha = sha(manifest_path)
    expected = {(c["model"], c["arm"], c["problem_id"]) for c in manifest["cells"]}
    records = {}
    raw_paths = sorted(args.root.glob("*/runs_*.jsonl"))
    for path in raw_paths:
        for row in map(json.loads, path.read_text().splitlines()):
            key = (row["model"], row["arm"], row["problem_id"])
            if key in records or row["manifest_sha256"] != manifest_sha:
                raise ValueError(f"duplicate or inconsistent raw cell: {key}")
            attempts = row["attempts"]
            if ([a["round"] for a in attempts] != list(range(1, len(attempts) + 1))
                    or not 1 <= len(attempts) <= manifest["max_rounds"]
                    or any("error" in a for a in attempts)):
                raise ValueError(f"audit requires complete observed trajectories: {key}")
            if any(c["max_tokens"] != manifest["max_tokens"]
                   for a in attempts for c in a["calls"]):
                raise ValueError(f"request budget changed: {key}")
            if (bool(row["pass_at_1"]) != bool(attempts[0]["all_passed"])
                    or bool(row["pass_at_budget"]) != any(a["all_passed"] for a in attempts)):
                raise ValueError(f"stored outcome inconsistent: {key}")
            records[key] = row
    if set(records) != expected:
        raise ValueError("audit requires the complete frozen matrix")

    cache_path = args.out / "stage4_format_sensitivity_raw.jsonl"
    cached = {}
    for row in map(json.loads, cache_path.read_text().splitlines()):
        key = (row["model"], row["arm"], row["problem_id"], row["round"])
        original = records[key[:3]]["attempts"][key[3] - 1]
        match = re.fullmatch(r"\s*<code>\s*\n(.*?)\n\s*</code>\s*", original["code"], re.DOTALL)
        if (key in cached or row["manifest_sha256"] != manifest_sha or not match
                or hashlib.sha256(original["code"].encode()).hexdigest() != row["original_code_sha256"]
                or match[1].strip() != row["stripped_code"]):
            raise ValueError(f"inconsistent replay: {key}")
        cached[key] = row
    candidates = {(*key, a["round"]) for key, row in records.items() for a in row["attempts"]
                  if re.fullmatch(r"\s*<code>\s*\n(.*?)\n\s*</code>\s*", a["code"], re.DOTALL)
                  and any("SyntaxError:" in e for e in a["errors"])}
    if set(cached) != candidates:
        raise ValueError("cached replay does not cover all eligible wrappers exactly")

    def replay(key: tuple, budget: int) -> int:
        return int(any(a["all_passed"] or cached.get((*key, a["round"]), {}).get("all_passed", False)
                       for a in records[key]["attempts"] if a["round"] <= budget))

    def category(key: tuple, attempt: dict) -> str:
        if attempt["all_passed"]:
            return "success"
        code = attempt["code"].strip()
        if not code:
            return "empty_length" if attempt["finish_reason"] == "length" else "empty_other"
        checked = cached.get((*key, attempt["round"]))
        if checked is not None:
            return "wrapper_replay_pass" if checked["all_passed"] else "wrapper_replay_fail"
        if any("SyntaxError:" in e for e in attempt["errors"]):
            return "wrapper_unchecked" if code.startswith("<code>") else "syntax_other"
        return "nonempty_failure_without_syntax_error"

    summaries, transitions, repeats = [], [], []
    ids = sorted({q for _, _, q in expected})
    for model in MODELS:
        for arm in ARMS:
            cells = [(key, records[key]) for key in records if key[:2] == (model, arm)]
            counts = Counter(category(key, a) for key, r in cells for a in r["attempts"])
            first_counts = Counter(category(key, r["attempts"][0]) for key, r in cells)
            primary_success = sum(r["pass_at_budget"] for _, r in cells)
            rescued = sum(not r["pass_at_budget"] and replay(key, 3) for key, r in cells)
            all_empty = sum(not r["pass_at_budget"] and all(category(key, a) == "empty_length"
                            for a in r["attempts"]) for key, r in cells)
            calls = [c for _, r in cells for a in r["attempts"] for c in a["calls"]]
            total_completion = sum(c.get("completion_tokens", 0) for c in calls)
            length_completion = sum(c.get("completion_tokens", 0) for c in calls
                                    if c.get("finish_reason") == "length")
            summary = dict(model=model, arm=arm, tasks=len(cells),
                           primary_budget_success=primary_success, replay_rescued_budget_tasks=rescued,
                           failed_tasks_all_rounds_empty_length=all_empty,
                           remaining_failed_tasks=len(cells) - primary_success - rescued - all_empty,
                           rounds=sum(counts.values()), failed_rounds=sum(counts.values()) - counts["success"],
                           known_completion_tokens=total_completion,
                           length_completion_tokens=length_completion,
                           length_completion_fraction=round(length_completion / total_completion, 6)
                           if total_completion else None)
            summary.update({f"rounds_{name}": counts[name] for name in CATEGORIES})
            summary.update({f"first_{name}": first_counts[name] for name in CATEGORIES})
            summaries.append(summary)
            arm_pairs = []
            for key, row in cells:
                for previous, current in zip(row["attempts"], row["attempts"][1:]):
                    if previous["all_passed"]:
                        raise ValueError("unexpected post-success generation")
                    nonempty = bool(previous["code"].strip() and current["code"].strip())
                    pair = dict(model=model, arm=arm, problem_id=key[2],
                                previous_round=previous["round"], feedback_exposed=arm in FEEDBACK,
                                previous_category=category(key, previous), current_category=category(key, current),
                                nonempty_pair=nonempty, exact_raw_repeat=nonempty and
                                previous["code"].strip() == current["code"].strip())
                    arm_pairs.append(pair)
            transitions.extend(arm_pairs)
            repeat_pairs = [p for p in arm_pairs if p["exact_raw_repeat"]]
            repeats.append(dict(model=model, arm=arm, feedback_exposed=arm in FEEDBACK,
                                post_failure_pairs=len(arm_pairs), nonempty_pairs=sum(p["nonempty_pair"] for p in arm_pairs),
                                pairs_containing_empty=sum(not p["nonempty_pair"] for p in arm_pairs),
                                exact_repeats=len(repeat_pairs),
                                exact_repeats_after_wrapper=sum(p["previous_category"].startswith("wrapper_") for p in repeat_pairs),
                                exact_repeats_after_other_syntax=sum(p["previous_category"] == "syntax_other" for p in repeat_pairs),
                                exact_repeats_after_non_syntax_failure=sum(p["previous_category"] ==
                                    "nonempty_failure_without_syntax_error" for p in repeat_pairs)))

    # Reconcile this task-level replay against the existing sensitivity artifact.
    sensitivity_path = args.out / "stage4_format_sensitivity.csv"
    for r in csv.DictReader(sensitivity_path.open()):
        for budget, field in ((1, "replay_first_success"), (3, "replay_budget_success")):
            if sum(replay((r["model"], r["arm"], q), budget) for q in ids) != int(r[field]):
                raise ValueError("replay disagrees with published sensitivity table")
    contrasts = []
    for model in MODELS:
        for name, left, right in PAIRS:
            for budget in (1, 3):
                original, adjusted = [], []
                for q in ids:
                    def observed(arm):
                        return int(any(a["all_passed"] for a in records[(model, arm, q)]["attempts"]
                                       if a["round"] <= budget))
                    original.append(observed(left) - observed(right))
                    adjusted.append(replay((model, left, q), budget) - replay((model, right, q), budget))
                delta, replay_delta = sum(original), sum(adjusted)
                contrasts.append(dict(model=model, contrast=name, budget=budget, tasks=len(ids),
                                      original_net_tasks=delta, replay_net_tasks=replay_delta,
                                      parser_shift_tasks=replay_delta - delta,
                                      original_difference=round(delta / len(ids), 6),
                                      replay_difference=round(replay_delta / len(ids), 6),
                                      original_positive=sum(x > 0 for x in original),
                                      original_negative=sum(x < 0 for x in original),
                                      replay_positive=sum(x > 0 for x in adjusted),
                                      replay_negative=sum(x < 0 for x in adjusted),
                                      task_contrasts_changed=sum(x != y for x, y in zip(original, adjusted)),
                                      strict_sign_reversal=delta * replay_delta < 0))

    args.out.mkdir(parents=True, exist_ok=True)
    outputs = []
    for name, rows in (("failure_summary", summaries), ("repeat_transitions", transitions),
                       ("repeat_summary", repeats), ("parser_contrasts", contrasts)):
        path = args.out / f"stage4_audit_{name}.csv"
        write_csv(path, rows)
        outputs.append(path)
    lines = ["# Stage-4 observable-mechanism audit", "",
             "Post-hoc analysis of the complete frozen matrix and cached XML-wrapper re-evaluations. No model calls or new evaluation occurred. Original outcomes remain primary; parser replay keeps generated candidates fixed and is not a counterfactual feedback trajectory.", "",
             "## Task-level failure partition", "",
             "Categories sum to 48 tasks per arm. All-empty-length means every recorded round has no code and ends with length; remaining failures contain at least one nonempty candidate here. These are observable failure descriptions, not inferred reasoning or route labels.", "",
             "| model | arm | primary success | replay-rescued failures | all rounds empty length | remaining failures |",
             "|---|---|---:|---:|---:|---:|"]
    for r in summaries:
        lines.append(f"| {r['model']} | {r['arm']} | {r['primary_budget_success']} | "
                     f"{r['replay_rescued_budget_tasks']} | {r['failed_tasks_all_rounds_empty_length']} | {r['remaining_failed_tasks']} |")
    lines += ["", "## Failure-round and resource accounting", "",
              "Rounds on one task are dependent observations. Wrapper replay-pass is direct evidence that the same enclosed candidate passes after tag removal. Replay-fail does not establish semantic failure; execution or other syntax errors may remain. Nonempty failure without SyntaxError includes runtime errors and failing tests.", ""]
    for model in MODELS:
        subset = [r for r in summaries if r["model"] == model]
        total = sum(r["rounds"] for r in subset)
        failed = sum(r["failed_rounds"] for r in subset)
        passed_replay = sum(r["rounds_wrapper_replay_pass"] for r in subset)
        empty = sum(r["rounds_empty_length"] for r in subset)
        completion = sum(r["known_completion_tokens"] for r in subset)
        length = sum(r["length_completion_tokens"] for r in subset)
        lines.append(f"- {model}: {total} evaluated rounds; {failed} failed. Of failed rounds, "
                     f"{passed_replay} ({passed_replay / failed:.1%}) have a cached passing XML replay and "
                     f"{empty} ({empty / failed:.1%}) are empty length outputs. Length requests account for "
                     f"{length:,}/{completion:,} ({length / completion:.1%}) known completion tokens.")
    lines += ["", "## Dependence of contrasts on code extraction", "",
              "Values are net task differences divided by 48. A sign reversal is descriptive sensitivity to the scoring interface, not proof of a beneficial or harmful prior. No multiplicity-adjusted inference or new treatment effect is claimed.", "",
              "| model | contrast | round | original net tasks | replay net tasks | changed task contrasts | sign reversal |",
              "|---|---|---:|---:|---:|---:|---|"]
    for r in contrasts:
        lines.append(f"| {r['model']} | {r['contrast']} | {r['budget']} | {r['original_net_tasks']} | "
                     f"{r['replay_net_tasks']} | {r['task_contrasts_changed']} | {r['strict_sign_reversal']} |")
    lines += ["", "## Repetition with the failure source retained", "",
              "Only the feedback, egab and mismatched_feedback arms expose evaluator feedback before the next candidate. Other arms sample independently. Exact repetition means stripped raw text is equal; two empty outputs are excluded. Repeated code and repeated format errors do not establish prior adoption, route identity, or causal anchoring.", "",
              "| model | arm | exposed feedback | nonempty pairs / all pairs | exact repeats | after wrapper / other syntax / non-syntax failure |",
              "|---|---|---|---:|---:|---:|"]
    for r in repeats:
        lines.append(f"| {r['model']} | {r['arm']} | {r['feedback_exposed']} | "
                     f"{r['nonempty_pairs']}/{r['post_failure_pairs']} | {r['exact_repeats']} | "
                     f"{r['exact_repeats_after_wrapper']} / {r['exact_repeats_after_other_syntax']} / "
                     f"{r['exact_repeats_after_non_syntax_failure']} |")
    lines += ["", "## What this supports", "",
              "The strongest present result is measurement separation: material bundles, output compliance, fixed reasoning allowance, and stochastic generation jointly determine the observed endpoint. A library-matched body does not guarantee useful task-specific advice. Stage 4 uses a common advisory outer frame; source body and length still differ. Actionability, falsifiability and defeasibility remain proposed dimensions, not validated mechanisms. Recovering their causal roles requires content-controlled interventions and observed route/advice-use annotations.", "",
              "Failure labels, individual repeat transitions and parser contrasts are released in stage4_audit_*.csv. stage4_audit_manifest.json binds this analysis to its immutable inputs and outputs."]
    report_path = args.out / "stage4_mechanism_audit.md"
    report_path.write_text("\n".join(lines) + "\n")
    outputs.append(report_path)
    inputs = [Path(__file__), manifest_path, *raw_paths, cache_path, sensitivity_path]
    (args.out / "stage4_audit_manifest.json").write_text(json.dumps(dict(
        schema="egab.stage4.observational_audit.v1", post_hoc=True, new_model_calls=0,
        recorded_cells=len(records), checked_wrapper_rounds=len(cached),
        execution_manifest_sha256=manifest_sha,
        input_sha256={str(p): sha(p) for p in inputs},
        output_sha256={str(p): sha(p) for p in outputs}), indent=2) + "\n")
    print(f"audited {len(records)} cells, {len(cached)} cached wrappers, {len(transitions)} transitions")
    for model in MODELS:
        changed = [r for r in contrasts if r["model"] == model and r["strict_sign_reversal"]]
        print(f"{model}: {len(changed)} strict contrast sign reversals; report={report_path}")


if __name__ == "__main__":
    main()
