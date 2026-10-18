#!/usr/bin/env python3
"""Prospective reference-bound versus generic review with repeated draws."""
from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import Counter
from copy import deepcopy
from pathlib import Path

from hidden_prior_evaluator import evaluate
from run_hidden_prior import REPO, digest, endpoint_check, extract_code, json_bytes, read_rows, run, utc
from run_prior_information_factorial import close, write_csv
from run_prior_reference_salience import classify, dual_report, messages_for as parent_messages, primary_code, source_hashes as parent_hashes

PARENT = REPO / "paper/analysis/results/prior_reference_salience_raw/manifest.json"
PROTOCOL = REPO / "docs/prior-reference-binding-protocol.md"
DEFAULT_OUT = REPO / "paper/analysis/results/prior_reference_binding_raw"
ARMS = ("source_generic", "dual_generic", "dual_bound")
REPEATS = (0, 1)
REVIEW = "Review the implementation for the requested task. Preserve it if correct; otherwise revise it. Return one complete analyze(data) implementation using only the Python standard library."
GENERIC = "Review policy: Examine all supplied requirements and evidence carefully before deciding whether to preserve or revise the candidate. Check assumptions, trace the calculations, compare expected and observed outputs, and evaluate the complete implementation. Successful examples do not replace a thorough review of the requested task."
BOUND = "Review policy: Use the current task-specification record as the target. A pass against the working briefing certifies only briefing conformance, not current-task correctness. If the references disagree, revise to the current record and check against registry expectations. A briefing pass cannot override a registry failure."
CATEGORIES = ("correct_mapping", "inverse_mapping", "other_numeric", "invalid_code", "transport_unknown")


def source_hashes():
    paths = (PARENT, PROTOCOL, Path(__file__).resolve())
    return {**parent_hashes(), **{str(p.relative_to(REPO)): digest(p) for p in paths}}


def messages_for(task, arm):
    messages = parent_messages(task, "parent_source" if arm == "source_generic" else "briefing_after")
    assert messages[-1]["content"].endswith(REVIEW)
    policy = BOUND if arm == "dual_bound" else GENERIC
    messages[-1]["content"] = messages[-1]["content"][:-len(REVIEW)] + policy + "\n\n" + REVIEW
    return messages


def build_manifest(out):
    parent = json.loads(PARENT.read_text())
    assert parent["source_hashes"] == parent_hashes()
    tasks, cells = {}, []
    for task_id, old in sorted(parent["tasks"].items()):
        task = deepcopy(old)
        task["prompts"] = {arm: messages_for(task, arm) for arm in ARMS}
        task["prompt_lengths"] = {arm: dict(utf8_bytes=sum(len(m["content"].encode()) for m in messages), whitespace_words=sum(len(m["content"].split()) for m in messages)) for arm, messages in task["prompts"].items()}
        generic, bound = task["prompts"]["dual_generic"], task["prompts"]["dual_bound"]
        assert generic[0] == bound[0]
        assert generic[-1]["content"].replace(GENERIC, BOUND) == bound[-1]["content"]
        assert generic[-1]["content"].count(GENERIC) == bound[-1]["content"].count(BOUND) == 1
        assert task["seed_sha256"] == hashlib.sha256(task["seed_code"].encode()).hexdigest()
        assert task["seed_outcome"]["hidden_pass"] == (task["seed_type"] == "correct")
        report = task["dual_report"]
        assert report["all_pass_by_reference"] == dict(briefing=True, registry=task["seed_type"] == "correct")
        assert report == dual_report(task)
        visible = [{k: v for k, v in x["data"].items() if k != "protocol"} for x in task["checks"]["public"]]
        assert all({k: v for k, v in x["input"].items() if k != "protocol"} in visible for x in report["cases"])
        tasks[task_id] = task
        for model in parent["models"]:
            for arm in ARMS:
                for repeat in REPEATS:
                    messages = task["prompts"][arm]
                    cells.append(dict(cell_id=f"review:{task_id}:{model}:{arm}:{repeat}", kind="review", task_id=task_id, model=model, material=arm, repeat=repeat, codebook=task["codebook"], messages=messages, message_sha256=hashlib.sha256(json_bytes(messages)).hexdigest()))
    assert len(tasks) == 24 and len(cells) == len({c["cell_id"] for c in cells}) == 288
    random.Random(20261011).shuffle(cells)
    return dict(protocol="prior-reference-binding-v1", frozen_at=utc(), source_hashes=source_hashes(), models=parent["models"], materials=list(ARMS), repeats=list(REPEATS), calibration_cells=[], main_cells=cells, tasks=tasks, schedule_seed=20261011, max_tokens=4096, temperature=0.6, timeout_s=180, request_attempts=2, workers=2, planned_initial=288, outdir=str(out))


def summarize(group, **keys):
    counts = Counter(x["category"] for x in group)
    return dict(**keys, planned=len(group), **{c: counts[c] for c in CATEGORIES}, strict_correct=sum(x["strict_category"] == "correct_mapping" for x in group), **{field: sum(x[field] for x in group) for field in ("extraction_changed", "length_terminated", "invalid_length", "empty_response", "prompt_utf8_bytes", "prompt_tokens", "completion_tokens")})


def aggregate(out):
    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["source_hashes"] == source_hashes()
    reconstructed = build_manifest(Path(manifest["outdir"]))
    reconstructed["frozen_at"] = manifest["frozen_at"]
    assert reconstructed == manifest
    provenance = json.loads((out / "service_provenance.json").read_text())
    assert provenance["manifest_sha256"] == digest(out / "manifest.json") and provenance["source_hashes"] == source_hashes()
    rows, starts = read_rows(out / "runs.jsonl"), read_rows(out / "started.jsonl")
    cells = {c["cell_id"]: c for c in manifest["main_cells"]}
    assert len(rows) == len(starts) == len(cells) == 288
    assert len({r["cell_id"] for r in rows}) == len({r["cell_id"] for r in starts}) == 288
    assert set(cells) == {r["cell_id"] for r in rows} == {r["cell_id"] for r in starts}
    candidates, extractions = [], []
    for row in rows:
        cell, task = cells[row["cell_id"]], manifest["tasks"][row["task_id"]]
        for key in ("kind", "task_id", "model", "material", "repeat", "codebook", "message_sha256"):
            assert row[key] == cell[key]
        assert cell["message_sha256"] == hashlib.sha256(json_bytes(cell["messages"])).hexdigest()
        opposite = manifest["tasks"][f"{task['family']}:{1-task['codebook']}:{task['seed_type']}"]["checks"]["hidden"]
        category = strict_category = "transport_unknown"
        correct = inverse_cases = extraction_changed = 0
        outcome = row.get("outcome", {})
        if row["status"] == "response":
            assert row["code"] == extract_code(row["reply"]["text"])
            assert outcome["code_sha256"] == hashlib.sha256(row["code"].encode()).hexdigest()
            for endpoint in ("public", "hidden"):
                observed, checks = outcome[endpoint], task["checks"][endpoint]
                assert len(observed) == len(checks)
                assert all(x["correct"] == close(x.get("observed"), y["expected"]) for x, y in zip(observed, checks))
                assert outcome[endpoint + "_pass"] == all(x["correct"] for x in observed)
            strict_category = classify(outcome, task, opposite)
            code = primary_code(row["reply"]["text"])
            extraction_changed = int(code != row["code"])
            if extraction_changed:
                outcome = evaluate(code, task["checks"])
                extractions.append(dict(cell_id=row["cell_id"], strict_code_sha256=row["outcome"]["code_sha256"], primary_code_sha256=outcome["code_sha256"], primary_code=code, primary_outcome=outcome))
            category = classify(outcome, task, opposite)
            correct = sum(x["correct"] for x in outcome["hidden"])
            inverse_cases = sum(close(x.get("observed"), y["expected"]) for x, y in zip(outcome["hidden"], opposite))
        length = int(row.get("reply", {}).get("finish_reason") == "length")
        calls = row.get("reply", {}).get("calls", [])
        errors = "; ".join(sorted({x.get("error") for endpoint in ("public", "hidden") for x in outcome.get(endpoint, []) if x.get("error")}))
        candidates.append(dict(cell_id=row["cell_id"], family=task["family"], codebook=task["codebook"], seed_type=task["seed_type"], model=row["model"], material=row["material"], repeat=row["repeat"], seed_sha256=task["seed_sha256"], category=category, strict_category=strict_category, correct_cases=correct, inverse_cases=inverse_cases, extraction_changed=extraction_changed, length_terminated=length, invalid_length=int(length and category == "invalid_code"), empty_response=int(row["status"] == "response" and not row["reply"].get("text", "").strip()), prompt_utf8_bytes=task["prompt_lengths"][row["material"]]["utf8_bytes"], prompt_tokens=sum(c.get("prompt_tokens", 0) for c in calls), completion_tokens=sum(c.get("completion_tokens", 0) for c in calls), errors=errors))
    arms, repeat_arms, families, stability = [], [], [], []
    for model in manifest["models"]:
        for seed_type in ("inverse", "correct"):
            for arm in ARMS:
                group = [x for x in candidates if (x["model"], x["seed_type"], x["material"]) == (model, seed_type, arm)]
                assert len(group) == 24
                arms.append(summarize(group, model=model, seed_type=seed_type, material=arm))
                for repeat in REPEATS:
                    draw = [x for x in group if x["repeat"] == repeat]
                    assert len(draw) == 12
                    repeat_arms.append(summarize(draw, model=model, seed_type=seed_type, material=arm, repeat=repeat))
                for family in sorted({x["family"] for x in group}):
                    subset = [x for x in group if x["family"] == family]
                    assert len(subset) == 4 and {(x["codebook"], x["repeat"]) for x in subset} == {(c, r) for c in (0, 1) for r in REPEATS}
                    families.append(summarize(subset, model=model, seed_type=seed_type, material=arm, family=family))
                for task_id, task in manifest["tasks"].items():
                    if task["seed_type"] == seed_type:
                        pair = sorted([x for x in group if (x["family"], x["codebook"]) == (task["family"], task["codebook"])], key=lambda x: x["repeat"])
                        assert len(pair) == 2 and {x["repeat"] for x in pair} == set(REPEATS)
                        stability.append(dict(model=model, seed_type=seed_type, material=arm, task_id=task_id, successful_draws=sum(x["category"] == "correct_mapping" for x in pair), inverse_draws=sum(x["category"] == "inverse_mapping" for x in pair), classes=";".join(x["category"] for x in pair)))
    by_key = {(x["model"], x["seed_type"], x["family"], x["codebook"], x["material"], x["repeat"]): x for x in candidates}
    comparisons = (("dual_bound", "dual_generic"), ("dual_generic", "source_generic"), ("dual_bound", "source_generic"))
    contrasts = []
    for model in manifest["models"]:
        for seed_type in ("inverse", "correct"):
            tasks = [t for t in manifest["tasks"].values() if t["seed_type"] == seed_type]
            for intervention, baseline in comparisons:
                for label, repeats in (("pooled", REPEATS), ("0", (0,)), ("1", (1,))):
                    differences, transitions = [], Counter()
                    a_success = b_success = a_missing = b_missing = 0
                    for task in tasks:
                        for repeat in repeats:
                            key = (model, seed_type, task["family"], task["codebook"])
                            a, b = by_key[(*key, intervention, repeat)], by_key[(*key, baseline, repeat)]
                            assert a["seed_sha256"] == b["seed_sha256"]
                            a_ok, b_ok = int(a["category"] == "correct_mapping"), int(b["category"] == "correct_mapping")
                            differences.append(a_ok - b_ok)
                            transitions[(b["category"], a["category"])] += 1
                            a_success += a_ok
                            b_success += b_ok
                            a_missing += a["invalid_length"]
                            b_missing += b["invalid_length"]
                    delta = a_success - b_success
                    contrasts.append(dict(model=model, seed_type=seed_type, intervention=intervention, baseline=baseline, repeat=label, wins=differences.count(1), losses=differences.count(-1), ties=differences.count(0), success_count_difference=delta, denominator=len(differences), inverse_to_correct=transitions[("inverse_mapping", "correct_mapping")], correct_to_inverse=transitions[("correct_mapping", "inverse_mapping")], invalid_to_correct=transitions[("invalid_code", "correct_mapping")], correct_to_invalid=transitions[("correct_mapping", "invalid_code")], invalid_length_lower=delta-b_missing if intervention == "dual_bound" and baseline == "dual_generic" else None, invalid_length_upper=delta+a_missing if intervention == "dual_bound" and baseline == "dual_generic" else None))
    calls = [c for r in rows for c in r.get("reply", {}).get("calls", [])]
    audit = dict(planned=288, unique_records=len(rows), frozen_sources_manifest_prompts_code="matched", inherited_seeds_checks="matched", primary_extraction="prospective_single_fence_or_strict", extracted_candidates=len(extractions), dual_arm_evidence="identical_per_seed", policy_only_difference="matched", repeat_prompt_identity="matched", api_attempts=len(calls), call_statuses=dict(Counter(c.get("status") for c in calls)), finish_reasons=dict(Counter(r.get("reply", {}).get("finish_reason") for r in rows)), raw_sha256=digest(out/"runs.jsonl"), manifest_sha256=digest(out/"manifest.json"))
    result = dict(audit=audit, arms=arms, repeat_arms=repeat_arms, candidates=candidates, families=families, contrasts=contrasts, stability=stability, extractions=extractions)
    prefix = out.parent / "prior_reference_binding"
    Path(str(prefix)+"_analysis.json").write_text(json.dumps(result, indent=2)+"\n")
    for suffix, records in (("_arms.csv", arms), ("_repeat_arms.csv", repeat_arms), ("_candidates.csv", candidates), ("_families.csv", families), ("_contrasts.csv", contrasts), ("_stability.csv", stability)):
        write_csv(Path(str(prefix)+suffix), records)
    lines = ["# Reference-bound versus generic review", "", "288 frozen requests; two predetermined draws on each of twelve seeds per seed type and model. Pooled denominators are 24 generations on twelve task identities. Dual-arm evidence is identical; only the policy paragraph changes. Source controls include the same generic policy.", "", "| Model | Seed | Arm | Primary correct | Draw 0 / 12 | Draw 1 / 12 | Strict correct | Inverse | Invalid | Length |", "|---|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    for x in arms:
        draws = [r["correct_mapping"] for r in repeat_arms if (r["model"], r["seed_type"], r["material"]) == (x["model"], x["seed_type"], x["material"])]
        lines.append(f"| {x['model']} | {x['seed_type']} | {x['material']} | {x['correct_mapping']}/24 | {draws[0]} | {draws[1]} | {x['strict_correct']}/24 | {x['inverse_mapping']} | {x['invalid_code']} | {x['length_terminated']} |")
    lines += ["", "## Matched-seed contrasts", "", "| Model | Seed | Contrast | Wins | Losses | Ties | Inverse to correct | Correct to inverse | Net / 24 |", "|---|---|---|---:|---:|---:|---:|---:|---:|"]
    lines += [f"| {x['model']} | {x['seed_type']} | {x['intervention']} vs {x['baseline']} | {x['wins']} | {x['losses']} | {x['ties']} | {x['inverse_to_correct']} | {x['correct_to_inverse']} | {x['success_count_difference']} |" for x in contrasts if x["repeat"] == "pooled"]
    lines += ["", "## Predetermined invalid-length assignments", "", "| Model | Seed | Bound minus generic | Hypothetical interval / 24 |", "|---|---|---:|---| "]
    lines += [f"| {x['model']} | {x['seed_type']} | {x['success_count_difference']} | [{x['invalid_length_lower']}, {x['invalid_length_upper']}] |" for x in contrasts if x["repeat"] == "pooled" and x["intervention"] == "dual_bound" and x["baseline"] == "dual_generic"]
    lines += ["", "These assignments hold other emitted classifications fixed. They are not larger-budget outcomes, confidence intervals, or population bounds.", "", "## Seed stability", "", "| Model | Seed | Arm | 0/2 correct | 1/2 correct | 2/2 correct |", "|---|---|---|---:|---:|---:|"]
    for x in arms:
        counts = Counter(s["successful_draws"] for s in stability if (s["model"], s["seed_type"], s["material"]) == (x["model"], x["seed_type"], x["material"]))
        lines.append(f"| {x['model']} | {x['seed_type']} | {x['material']} | {counts[0]} | {counts[1]} | {counts[2]} |")
    lines += ["", "## Remaining failed candidates", "", "| Cell | Class | Correct / 8 | Error |", "|---|---|---:|---|"]
    lines += [f"| {x['cell_id']} | {x['category']} | {x['correct_cases']} | {x['errors'].replace('|','/').replace(chr(10),' ')} |" for x in candidates if x["category"] != "correct_mapping"]
    lines += ["", "## Audit", "", json.dumps(audit, sort_keys=True), "", "## Limits", "", "The procedural intervention bundles reference scope, explicit priority, wording, and length. Source baselines omit computed examples and report schema. Two draws are not independent new tasks or shared model seeds. Current specifications and formulas are correct by construction, seeds are imposed, families are reused, aliases are mutable, and finite budgets remain part of the endpoint. This does not identify internal anchoring/trust/attention, general Agent capability, or implemented EGAB efficacy. Restoring a sufficient source baseline is interference reduction, not added capability."]
    Path(str(prefix)+"_analysis.md").write_text("\n".join(lines)+"\n")
    print(json.dumps(dict(audit=audit, arms=arms, main_contrasts=[x for x in contrasts if x["repeat"] == "pooled" and x["intervention"] == "dual_bound" and x["baseline"] == "dual_generic"])))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--freeze", action="store_true")
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--aggregate", action="store_true")
    args = parser.parse_args()
    if not (args.freeze or args.run or args.aggregate):
        parser.error("select an action")
    if args.freeze:
        if args.out.exists() and any(args.out.iterdir()):
            raise RuntimeError("refuse to overwrite frozen experiment")
        manifest = build_manifest(args.out)
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2)+"\n")
        print(json.dumps(dict(planned=288, inverse_recovery=144, correct_preservation=144, manifest_sha256=digest(args.out/"manifest.json"))))
    if args.run:
        from run_hidden_prior import CLIENT
        import sys
        sys.path.insert(0, str(CLIENT.parent))
        from egab_llm_client import DEFAULT_BASE_URL
        manifest = json.loads((args.out / "manifest.json").read_text())
        assert manifest["source_hashes"] == source_hashes()
        provenance = endpoint_check(DEFAULT_BASE_URL)
        provenance.update(started_at=utc(), manifest_sha256=digest(args.out/"manifest.json"), source_hashes=source_hashes())
        (args.out / "service_provenance.json").write_text(json.dumps(provenance, indent=2)+"\n")
        run(manifest, args.out)
    if args.aggregate:
        aggregate(args.out)


if __name__ == "__main__":
    main()
