#!/usr/bin/env python3
"""Analyze the frozen Stage-7 feedback-framing diagnostic."""
from __future__ import annotations

import argparse
import ast
import csv
import hashlib
import json
from math import comb
from pathlib import Path
import re

from run_stage7 import ARMS, MODELS, ROOT, key, legacy, read_records, sha

CONTRASTS = {
    "matched_framing": ("matched_defeasible", "matched_authoritative"),
    "mismatched_framing": ("mismatched_defeasible", "mismatched_authoritative"),
}


def rounds(row):
    return row.get("rounds", [])


def success(row, round_no, normalized=False):
    rs = rounds(row)
    if "transport_error" in row:
        return None
    return int(any(r["normalized" if normalized else "original"]["all_passed"]
                   for r in rs[:round_no]))


def attempt_metric(row, name):
    rs = rounds(row)
    if "transport_error" in row and not rs:
        return None
    if name == "length":
        return sum(r["reply"].get("finish_reason") == "length" for r in rs)
    if name == "empty":
        return sum(not r["reply"].get("text", "").strip() for r in rs)
    if name == "xml":
        return sum(r.get("xml_wrapper", False) for r in rs)
    if name == "requests":
        return sum(len(r["reply"].get("calls", [])) for r in rs)
    if name == "prompt_tokens":
        return sum(r["reply"].get("prompt_tokens", 0) for r in rs)
    if name == "completion_tokens":
        return sum(r["reply"].get("completion_tokens", 0) for r in rs)
    raise ValueError(name)


def ast_key(code):
    try:
        tree = ast.parse(code)
        return ast.dump(tree, annotate_fields=True, include_attributes=False) if tree.body else None
    except (SyntaxError, TypeError):
        return None


def error_signature(attempt):
    errors = attempt["original"].get("errors", [])
    return re.sub(r"^test\s+\d+:\s*", "", errors[0]) if errors else None


def recovery_metrics(row):
    names = ("first_failure", "recovered", "normalized_first_failure",
             "normalized_recovered", "recovered_already_normalized_r1")
    if "transport_error" in row or not rounds(row):
        return dict.fromkeys(names)
    first, final = success(row, 1), success(row, 3)
    norm_first, norm_final = success(row, 1, True), success(row, 3, True)
    recovered = int(first == 0 and final == 1)
    return dict(first_failure=int(first == 0), recovered=recovered,
                normalized_first_failure=int(norm_first == 0),
                normalized_recovered=int(norm_first == 0 and norm_final == 1),
                recovered_already_normalized_r1=int(recovered and norm_first == 1))


def trace_metrics(row):
    rs = rounds(row)
    repeated = 0
    ast_repeated = 0
    empty_repeated = 0
    error_persisted = 0
    initial_error_persisted = 0
    nonempty_pairs = 0
    comparable = 0
    initial_error = error_signature(rs[0]) if rs else None
    for prev, nxt in zip(rs, rs[1:]):
        if prev["original"]["all_passed"]:
            continue
        comparable += 1
        left_code, right_code = prev.get("code", "").strip(), nxt.get("code", "").strip()
        nonempty_pairs += int(bool(left_code and right_code))
        if left_code == right_code:
            if left_code:
                repeated += 1
            else:
                empty_repeated += 1
        left, right = ast_key(left_code), ast_key(right_code)
        if left_code and left is not None and left == right:
            ast_repeated += 1
        left_error, right_error = error_signature(prev), error_signature(nxt)
        error_persisted += int(left_error is not None and left_error == right_error)
        initial_error_persisted += int(initial_error is not None and initial_error == right_error)
    return dict(comparable=comparable, repeated=repeated, ast_repeated=ast_repeated,
                empty_repeated=empty_repeated, nonempty_pairs=nonempty_pairs,
                error_persisted=error_persisted, initial_error_persisted=initial_error_persisted)


def common_failure_pair(left, right, normalized=False):
    if success(left, 1, normalized) != 0 or success(right, 1, normalized) != 0:
        return None
    return success(left, 3, normalized), success(right, 3, normalized)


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


def recovery_audit(rows, ids):
    summaries, pairs, feedback_pairs, transitions = [], [], [], []
    for row in rows.values():
        for prev, nxt in zip(rounds(row), rounds(row)[1:]):
            if prev["original"]["all_passed"]:
                continue
            old_code, new_code = prev["code"].strip(), nxt["code"].strip()
            old_error, new_error = error_signature(prev), error_signature(nxt)
            transitions.append(dict(model=row["model"], arm=row["arm"],
                                    problem_id=row["problem_id"], from_round=prev["round"],
                                    to_round=nxt["round"], both_nonempty=int(bool(old_code and new_code)),
                                    nonempty_repeat=int(bool(old_code) and old_code == new_code),
                                    empty_repeat=int(not old_code and not new_code),
                                    both_length=int(prev["reply"].get("finish_reason") == "length"
                                                    and nxt["reply"].get("finish_reason") == "length"),
                                    previous_error=old_error, next_error=new_error,
                                    same_error=int(old_error is not None and old_error == new_error),
                                    recovered=int(nxt["original"]["all_passed"]),
                                    feedback_sha256=prev["feedback_sha256"]))
    for model in MODELS:
        for arm in ARMS:
            group = [rows[(model, arm, q)] for q in ids]
            metrics = [recovery_metrics(row) for row in group]
            observed = sum(m["first_failure"] is not None for m in metrics)
            for scoring, prefix in (("original", ""), ("normalized", "normalized_")):
                failed = sum(m[f"{prefix}first_failure"] or 0 for m in metrics)
                recovered = sum(m[f"{prefix}recovered"] or 0 for m in metrics)
                summaries.append(dict(model=model, arm=arm, scoring=scoring,
                                      observed=observed, unknown=len(group) - observed,
                                      first_failures=failed, recovered=recovered,
                                      conditional_recovery=recovered / failed if failed else None,
                                      unconditional_recovery=recovered / observed if observed else None,
                                      recovered_already_normalized_r1=(
                                          sum(m["recovered_already_normalized_r1"] or 0 for m in metrics)
                                          if scoring == "original" else None)))
        for contrast, (left, right) in CONTRASTS.items():
            for scoring in ("original", "normalized"):
                selected = [(q, common_failure_pair(rows[(model, left, q)], rows[(model, right, q)],
                                                     scoring == "normalized")) for q in ids]
                selected = [(q, outcomes) for q, outcomes in selected if outcomes is not None]
                observed = [(a, b) for _, (a, b) in selected if a is not None and b is not None]
                wins = sum(a > b for a, b in observed)
                losses = sum(a < b for a, b in observed)
                pairs.append(dict(model=model, contrast=contrast, scoring=scoring,
                                  both_first_failed=len(selected), observed_pairs=len(observed),
                                  unknown_pairs=len(selected) - len(observed),
                                  task_ids=";".join(str(q) for q, _ in selected),
                                  left_recovered=sum(a for a, _ in observed),
                                  right_recovered=sum(b for _, b in observed),
                                  wins=wins, losses=losses, ties=len(observed) - wins - losses,
                                  descriptive_delta=(sum(a - b for a, b in observed) / len(observed)
                                                     if observed else None)))
            for q in ids:
                lrow, rrow = rows[(model, left, q)], rows[(model, right, q)]
                if common_failure_pair(lrow, rrow) is None:
                    continue
                la, ra = rounds(lrow)[0], rounds(rrow)[0]
                lf, rf = legacy.feedback_message(la["original"]), legacy.feedback_message(ra["original"])
                # Compare observed feedback separately from the preceding candidate.
                scrub = lambda s: re.sub(r"/tmp/ds1000eval-[^/\s\"]+", "<evaluator_tmp>", s)
                feedback_pairs.append(dict(model=model, contrast=contrast, problem_id=q,
                                           left_feedback_sha256=la["feedback_sha256"],
                                           right_feedback_sha256=ra["feedback_sha256"],
                                           same_feedback=int(la["feedback_sha256"] == ra["feedback_sha256"]),
                                           same_candidate=int(la["code"] == ra["code"]),
                                           same_feedback_after_tmp_scrub=int(scrub(lf) == scrub(rf))))
    return summaries, pairs, feedback_pairs, transitions


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, default=Path("paper/analysis/results/stage7_raw"))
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
    for row in rows.values():
        for attempt in rounds(row):
            if attempt["original"]["all_passed"]:
                expected_feedback = None
            else:
                expected_feedback = hashlib.sha256(
                    legacy.feedback_message(attempt["original"]).encode()).hexdigest()
            if attempt["feedback_sha256"] != expected_feedback:
                raise ValueError(f"recorded feedback inconsistent: {key(row)}, round {attempt['round']}")
    ids = [q for values in manifest["selected"].values() for q in values]
    summaries, task_rows, contrasts = [], [], []
    for r in rows.values():
        tm = trace_metrics(r)
        task_rows.append(dict(model=r["model"], arm=r["arm"], problem_id=r["problem_id"],
                              library=r["library"], family=r["family"], rounds=len(rounds(r)),
                              transport_unknown=int("transport_error" in r),
                              **{f"success_r{n}": success(r, n) for n in (1, 2, 3)},
                              **{f"normalized_r{n}": success(r, n, True) for n in (1, 2, 3)},
                              **tm, **recovery_metrics(r), length=attempt_metric(r, "length") or 0,
                              empty=attempt_metric(r, "empty") or 0))
    for model in MODELS:
        for arm in ARMS:
            group = [rows[(model, arm, q)] for q in ids]
            calls = [c for r in group for attempt in rounds(r) for c in attempt["reply"].get("calls", [])]
            trace = [trace_metrics(r) for r in group]
            summaries.append(dict(model=model, arm=arm, tasks=len(group),
                                  observed=sum("transport_error" not in r for r in group),
                                  unknown=sum("transport_error" in r for r in group),
                                  **{f"success_r{n}": sum(success(r, n) or 0 for r in group) for n in (1, 2, 3)},
                                  **{f"normalized_r{n}": sum(success(r, n, True) or 0 for r in group) for n in (1, 2, 3)},
                                  rounds=sum(len(rounds(r)) for r in group),
                                  length=sum(attempt_metric(r, "length") or 0 for r in group),
                                  empty=sum(attempt_metric(r, "empty") or 0 for r in group),
                                  comparable=sum(t["comparable"] for t in trace),
                                  repeated=sum(t["repeated"] for t in trace),
                                  ast_repeated=sum(t["ast_repeated"] for t in trace),
                                  empty_repeated=sum(t["empty_repeated"] for t in trace),
                                  nonempty_pairs=sum(t["nonempty_pairs"] for t in trace),
                                  error_persisted=sum(t["error_persisted"] for t in trace),
                                  initial_error_persisted=sum(t["initial_error_persisted"] for t in trace),
                                  requests=len(calls),
                                  unknown_usage_requests=sum(not c.get("usage_available") for c in calls),
                                  prompt_tokens=sum(c.get("prompt_tokens", 0) for c in calls),
                                  completion_tokens=sum(c.get("completion_tokens", 0) for c in calls)))
        for name, (left, right) in CONTRASTS.items():
            for metric in ("success_r1", "success_r2", "success_r3",
                           "normalized_r1", "normalized_r2", "normalized_r3",
                           "comparable", "repeated", "ast_repeated", "empty_repeated",
                           "error_persisted", "initial_error_persisted"):
                if metric.startswith("success_r"):
                    n = int(metric[-1])
                    pairs = [(success(rows[(model, left, q)], n), success(rows[(model, right, q)], n)) for q in ids]
                elif metric.startswith("normalized_r"):
                    n = int(metric[-1])
                    pairs = [(success(rows[(model, left, q)], n, True), success(rows[(model, right, q)], n, True)) for q in ids]
                else:
                    pairs = [(trace_metrics(rows[(model, left, q)])[metric], trace_metrics(rows[(model, right, q)])[metric]) for q in ids]
                contrasts.append(dict(model=model, contrast=name, left=left, right=right,
                                      metric=metric, **paired(pairs)))

    args.out.mkdir(parents=True, exist_ok=True)
    recoveries, recovery_pairs, feedback_pairs, transitions = recovery_audit(rows, ids)
    outputs = []
    for name, data in (("arm_summary", summaries), ("contrasts", contrasts), ("task_matrix", task_rows),
                       ("recovery_summary", recoveries), ("recovery_pairs", recovery_pairs),
                       ("feedback_pairs", feedback_pairs), ("recovery_transitions", transitions)):
        path = args.out / f"stage7_{name}.csv"
        write_csv(path, data)
        outputs.append(path)
    lines = ["# Stage-7 feedback-compatible framing diagnostic", "",
             f"Execution records: {len(rows)}/{len(expected)}; observed cells: "
             f"{sum('transport_error' not in r for r in rows.values())}; transport unknown: "
             f"{sum('transport_error' in r for r in rows.values())}; {len(ids)} reused tasks. "
             "Four framing arms, two models, at most three generations and two feedback-exposed retries, "
             "fixed 4096-token ceiling. "
             "This is an endpoint and recovery diagnostic, not a direct test of route choice or anchoring.", "",
             "Within each matched/mismatched pair, only the normative status paragraph changes. "
             "After failure, the same feedback generator supplies candidate-dependent failure details and a "
             "traceback alongside the previous candidate. This does not hold feedback text or candidate context "
             "identical across arms. Repetition and error persistence are response-pattern proxies; they do "
             "not identify a prior-backed route or a causal pivot.", "",
             "| Model | Arm | Tasks | Observed | Unknown | Success r1/r2/r3 | Normalized r1/r2/r3 | Rounds | Length / empty | Nonempty exact / AST repetitions | Empty repeats | Adjacent / initial error persistence | Known prompt / completion tokens |",
             "|---|---|---:|---:|---:|---|---|---:|---:|---:|---:|---:|---:|"]
    for r in summaries:
        lines.append(f"| {r['model']} | {r['arm']} | {r['tasks']} | {r['observed']} | {r['unknown']} | "
                     f"{r['success_r1']}/{r['success_r2']}/{r['success_r3']} | "
                     f"{r['normalized_r1']}/{r['normalized_r2']}/{r['normalized_r3']} | {r['rounds']} | "
                     f"{r['length']} / {r['empty']} | {r['repeated']} / {r['ast_repeated']} | "
                     f"{r['empty_repeated']} | {r['error_persisted']} / {r['initial_error_persisted']} | "
                     f"{r['prompt_tokens']}/{r['completion_tokens']} |")
    lines += ["", "| Model | Contrast (left minus right) | Metric | Observed pairs | Wins / losses / ties | Difference | Exact paired p |",
              "|---|---|---|---:|---:|---:|---:|"]
    for r in contrasts:
        delta = f"{r['paired_delta']:+.3f}" if r['paired_delta'] is not None else "NA"
        p = f"{r['exact_p']:.4f}" if r['exact_p'] is not None else "NA"
        lines.append(f"| {r['model']} | {r['contrast']} | {r['metric']} | {r['observed_pairs']} | "
                     f"{r['wins']}/{r['losses']}/{r['ties']} | {delta} | {p} |")
    lines += ["", "Primary contrasts are defeasible minus authoritative within matched and mismatched material. "
              "Exact paired tests are two-sided, exploratory and unadjusted. Nonempty repetition metrics use adjacent "
              "post-failure rounds and exclude equal empty candidates; empty repeats are reported separately. These "
              "are not route annotations. Error persistence compares the full first error string after stripping "
              "only the test-number prefix; adjacent and round-1 persistence are reported separately. One "
              "trajectory per cell, at most three generations, and eight reused tasks limit precision; no pooling "
              "with earlier stages. See stage7_recovery_audit.md for conditional recovery and scoring sensitivity.", ""]
    report = args.out / "stage7_analysis.md"
    report.write_text("\n".join(lines))
    outputs.append(report)
    audit_lines = ["# Stage-7 recovery decomposition", "",
                   "Post-hoc audit of the same 64 frozen cells. No additional model calls or candidate execution. "
                   "Original evaluator outcomes remain primary; normalized outcomes score the recorded candidates "
                   "with XML wrappers removed and do not reconstruct a different feedback trajectory.", "",
                   "## Corrections to the initial analysis", "",
                   "Nonempty repetition excludes empty candidates and AST comparisons exclude empty modules. "
                   "The initial error-persistence calculation compared the test-number prefix (usually `test 1`), "
                   "rather than the actual error. It now compares the complete first error after removing that "
                   "prefix. Round-1 error recurrence is distinct from adjacent error persistence. "
                   "The frozen execution protocol remains unchanged; these are analysis corrections.", "",
                   "## Recovery among each arm's first-round failures", "",
                   "Conditional recovery uses the first-round failure count as denominator; unconditional recovery "
                   "uses all observed tasks. These denominators depend on the treatment and cannot identify a causal "
                   "recovery advantage. An original recovery whose first candidate already passes normalization "
                   "must not be described as a newly solved task after feedback.", "",
                   "| Model | Arm | Scoring | First failures | Recovered | Conditional | Unconditional | Original recoveries already passing normalization at r1 |",
                   "|---|---|---|---:|---:|---:|---:|---:|"]
    for r in recoveries:
        conditional = f"{r['conditional_recovery']:.3f}" if r['conditional_recovery'] is not None else "NA"
        unconditional = f"{r['unconditional_recovery']:.3f}" if r['unconditional_recovery'] is not None else "NA"
        packaging = r["recovered_already_normalized_r1"]
        audit_lines.append(f"| {r['model']} | {r['arm']} | {r['scoring']} | {r['first_failures']} | "
                           f"{r['recovered']} | {conditional} | {unconditional} | "
                           f"{packaging if packaging is not None else 'NA'} |")
    audit_lines += ["", "## Tasks failing at round 1 under both framings", "",
                    "The left arm is defeasible; the right is authoritative. Shared-failure subsets also depend "
                    "on observed treatment outcomes and are descriptive sensitivity checks, not an independent "
                    "cohort or a controlled causal estimate. No tests or pooled estimate are reported for these "
                    "small subsets. Both original and normalized subsets use their corresponding scoring rule.", "",
                    "| Model | Material | Scoring | Task IDs | Pairs | Left / right recovered | Wins / losses / ties |",
                    "|---|---|---|---|---:|---:|---:|"]
    for r in recovery_pairs:
        audit_lines.append(f"| {r['model']} | {r['contrast']} | {r['scoring']} | {r['task_ids']} | "
                           f"{r['observed_pairs']} | {r['left_recovered']} / {r['right_recovered']} | "
                           f"{r['wins']} / {r['losses']} / {r['ties']} |")
    audit_lines += ["", "## First-retry feedback identity", "",
                    "Every recorded feedback hash was checked against the frozen generator. Feedback text and "
                    "the preceding candidate are compared separately for tasks failing under both framings at "
                    "round 1. Temporary evaluator directories can differ even when the errors match; the final "
                    "column removes only those directories. This normalization is an audit and was not supplied "
                    "to the model.", "",
                    "| Model | Material | Task | Same candidate | Same feedback bytes | Same feedback after temp-path removal |",
                    "|---|---|---:|---:|---:|---:|"]
    for r in feedback_pairs:
        audit_lines.append(f"| {r['model']} | {r['contrast']} | {r['problem_id']} | "
                           f"{r['same_candidate']} | {r['same_feedback']} | "
                           f"{r['same_feedback_after_tmp_scrub']} |")
    audit_lines += ["", "Round-to-round error strings, empty repeats, and recovery observations are retained in "
                    "stage7_recovery_transitions.csv. Corrections and decomposition change how the traces can be "
                    "interpreted; they do not establish prior adoption, anchoring, or route pivots.", ""]
    audit_report = args.out / "stage7_recovery_audit.md"
    audit_report.write_text("\n".join(audit_lines))
    outputs.append(audit_report)
    provenance = dict(recorded_cells=len(rows), observed_cells=sum("transport_error" not in r for r in rows.values()),
                      task_count=len(ids), execution_manifest_sha256=manifest_hash,
                      analysis_semantics="nonempty-repetition/full-first-error/recovery-decomposition-v2",
                      sha256={str(p): sha(p) for p in [Path(__file__), manifest_path,
                                                       args.root / "runs.jsonl", *outputs,
                                                       *([sidecar] if sidecar.exists() else [])]})
    (args.out / "stage7_analysis_manifest.json").write_text(json.dumps(provenance, indent=2) + "\n")
    print(f"Wrote Stage-7 report: {len(rows)} cells, {len(ids)} tasks")
    for r in summaries:
        print(f"{r['model']} {r['arm']}: success={r['success_r1']}/{r['success_r2']}/{r['success_r3']} "
              f"repeated={r['repeated']} ast_repeated={r['ast_repeated']} unknown={r['unknown']}")


if __name__ == "__main__":
    main()
