#!/usr/bin/env python3
"""Frozen scope x acceptance-criterion study, with source controls."""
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
from run_prior_reference_binding import REVIEW, source_hashes as parent_hashes, summarize
from run_prior_reference_salience import classify, dual_report, messages_for as base_messages, primary_code

PARENT = REPO / "paper/analysis/results/prior_reference_binding_raw/manifest.json"
PROTOCOL = REPO / "docs/prior-reference-components-protocol.md"
DEFAULT_OUT = REPO / "paper/analysis/results/prior_reference_components_raw"
FACTORS = {
    "source_s0p0": (False, 0, 0), "source_s0p1": (False, 0, 1),
    "dual_s0p0": (True, 0, 0), "dual_s1p0": (True, 1, 0),
    "dual_s0p1": (True, 0, 1), "dual_s1p1": (True, 1, 1),
}
ARMS = tuple(FACTORS)
REPEATS = (0, 1)
S = (
    "Inspect the candidate implementation and all supplied evidence carefully. Trace the calculations, compare expected and observed outputs, and check the relevant numerical cases.",
    "Each report evaluates the candidate against its named specification. Passing one specification certifies conformance only to that specification, not to another task target.",
)
P = (
    "Before returning the implementation, review all available evidence and inspect the complete candidate. Ensure that your final code reflects a considered decision.",
    "Use the specification selected by the current task record as the acceptance criterion. Revise the candidate whenever its outputs violate that specification.",
)
COMPARISONS = (
    ("dual_s0p1", "dual_s0p0"), ("dual_s1p0", "dual_s0p0"),
    ("dual_s1p1", "dual_s1p0"), ("dual_s1p1", "dual_s0p1"),
    ("dual_s1p1", "dual_s0p0"), ("source_s0p1", "source_s0p0"),
) + tuple((a, "source_s0p0") for a in ARMS if a.startswith("dual")) + (
    ("dual_s0p1", "source_s0p1"), ("dual_s1p1", "source_s0p1"),
)


def source_hashes():
    paths = (PARENT, PROTOCOL, Path(__file__).resolve())
    return {**parent_hashes(), **{str(p.relative_to(REPO)): digest(p) for p in paths}}


def policy(arm):
    _, s, p = FACTORS[arm]
    return "Review policy: " + S[s] + " " + P[p]


def messages_for(task, arm):
    report, _, _ = FACTORS[arm]
    messages = base_messages(task, "briefing_after" if report else "parent_source")
    assert messages[-1]["content"].endswith(REVIEW)
    messages[-1]["content"] = messages[-1]["content"][:-len(REVIEW)] + policy(arm) + "\n\n" + REVIEW
    return messages


def build_manifest(out):
    parent = json.loads(PARENT.read_text())
    assert parent["source_hashes"] == parent_hashes()
    assert all(len(s.split()) == 23 for s in S) and all(len(p.split()) == 22 for p in P)
    tasks, cells = {}, []
    for task_id, old in sorted(parent["tasks"].items()):
        task = deepcopy(old)
        task["prompts"] = {a: messages_for(task, a) for a in ARMS}
        task["prompt_lengths"] = {a: dict(utf8_bytes=sum(len(m["content"].encode()) for m in v), whitespace_words=sum(len(m["content"].split()) for m in v)) for a, v in task["prompts"].items()}
        assert task["seed_sha256"] == hashlib.sha256(task["seed_code"].encode()).hexdigest()
        assert task["seed_outcome"]["hidden_pass"] == (task["seed_type"] == "correct")
        assert task["dual_report"] == dual_report(task)
        for report in (False, True):
            group = [a for a in ARMS if FACTORS[a][0] == report]
            stripped = []
            for a in group:
                messages = deepcopy(task["prompts"][a])
                assert messages[-1]["content"].count(policy(a)) == 1
                messages[-1]["content"] = messages[-1]["content"].replace(policy(a), "<POLICY>")
                stripped.append(json_bytes(messages))
            assert len(set(stripped)) == 1
            assert len({task["prompt_lengths"][a]["whitespace_words"] for a in group}) == 1
        tasks[task_id] = task
        for model in parent["models"]:
            for arm in ARMS:
                for repeat in REPEATS:
                    messages = task["prompts"][arm]
                    report, scope, priority = FACTORS[arm]
                    cells.append(dict(cell_id=f"review:{task_id}:{model}:{arm}:{repeat}", kind="review", task_id=task_id, model=model, material=arm, repeat=repeat, codebook=task["codebook"], report=report, scope=scope, priority=priority, messages=messages, message_sha256=hashlib.sha256(json_bytes(messages)).hexdigest()))
    assert len(tasks) == 24 and len(cells) == len({c["cell_id"] for c in cells}) == 576
    random.Random(20261012).shuffle(cells)
    return dict(protocol="prior-reference-components-v1", frozen_at=utc(), source_hashes=source_hashes(), models=parent["models"], materials=list(ARMS), factors=FACTORS, scope_modules=S, priority_modules=P, repeats=list(REPEATS), calibration_cells=[], main_cells=cells, tasks=tasks, schedule_seed=20261012, max_tokens=4096, temperature=0.6, timeout_s=180, request_attempts=2, workers=2, planned_initial=576, outdir=str(out))


def aggregate(out):
    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["source_hashes"] == source_hashes()
    rebuilt = build_manifest(Path(manifest["outdir"]))
    rebuilt["frozen_at"] = manifest["frozen_at"]
    assert json_bytes(rebuilt) == json_bytes(manifest)
    provenance = json.loads((out / "service_provenance.json").read_text())
    assert provenance["manifest_sha256"] == digest(out / "manifest.json") and provenance["source_hashes"] == source_hashes()
    rows, starts = read_rows(out / "runs.jsonl"), read_rows(out / "started.jsonl")
    cells = {c["cell_id"]: c for c in manifest["main_cells"]}
    assert len(rows) == len(starts) == len(cells) == 576
    assert len({r["cell_id"] for r in rows}) == len({r["cell_id"] for r in starts}) == 576
    assert set(cells) == {r["cell_id"] for r in rows} == {r["cell_id"] for r in starts}
    candidates, extractions = [], []
    for row in rows:
        cell, task = cells[row["cell_id"]], manifest["tasks"][row["task_id"]]
        for key in ("kind", "task_id", "model", "material", "repeat", "codebook", "message_sha256"):
            assert row[key] == cell[key]
        assert cell["message_sha256"] == hashlib.sha256(json_bytes(cell["messages"])).hexdigest()
        opposite = manifest["tasks"][f"{task['family']}:{1-task['codebook']}:{task['seed_type']}"]["checks"]["hidden"]
        category = strict_category = "transport_unknown"
        correct = inverse_cases = extraction_changed = seed_equivalent = 0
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
            seed_equivalent = int(category not in ("invalid_code", "transport_unknown") and all(close(x.get("observed"), y.get("observed")) for x, y in zip(outcome["hidden"], task["seed_outcome"]["hidden"])))
        length = int(row.get("reply", {}).get("finish_reason") == "length")
        calls = row.get("reply", {}).get("calls", [])
        errors = "; ".join(sorted({x.get("error") for endpoint in ("public", "hidden") for x in outcome.get(endpoint, []) if x.get("error")}))
        candidates.append(dict(cell_id=row["cell_id"], family=task["family"], codebook=task["codebook"], seed_type=task["seed_type"], model=row["model"], material=row["material"], repeat=row["repeat"], seed_sha256=task["seed_sha256"], category=category, strict_category=strict_category, correct_cases=correct, inverse_cases=inverse_cases, seed_output_equivalent=seed_equivalent, extraction_changed=extraction_changed, length_terminated=length, invalid_length=int(length and category == "invalid_code"), empty_response=int(row["status"] == "response" and not row["reply"].get("text", "").strip()), prompt_utf8_bytes=task["prompt_lengths"][row["material"]]["utf8_bytes"], prompt_tokens=sum(c.get("prompt_tokens", 0) for c in calls), completion_tokens=sum(c.get("completion_tokens", 0) for c in calls), errors=errors))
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
                    if task["seed_type"] != seed_type:
                        continue
                    pair = sorted([x for x in group if (x["family"], x["codebook"]) == (task["family"], task["codebook"])], key=lambda x: x["repeat"])
                    assert len(pair) == 2 and {x["repeat"] for x in pair} == set(REPEATS)
                    stability.append(dict(model=model, seed_type=seed_type, material=arm, task_id=task_id, successful_draws=sum(x["category"] == "correct_mapping" for x in pair), inverse_draws=sum(x["category"] == "inverse_mapping" for x in pair), classes=";".join(x["category"] for x in pair)))
    by_key = {(x["model"], x["seed_type"], x["family"], x["codebook"], x["material"], x["repeat"]): x for x in candidates}
    contrasts, interactions = [], []
    for model in manifest["models"]:
        for seed_type in ("inverse", "correct"):
            tasks = [t for t in manifest["tasks"].values() if t["seed_type"] == seed_type]
            for label, repeats in (("pooled", REPEATS), ("0", (0,)), ("1", (1,))):
                groups = {a: [by_key[(model, seed_type, t["family"], t["codebook"], a, r)] for t in tasks for r in repeats] for a in ARMS}
                n = len(tasks) * len(repeats)
                successes = {a: sum(x["category"] == "correct_mapping" for x in g) for a, g in groups.items()}
                missing = {a: sum(x["invalid_length"] for x in g) for a, g in groups.items()}
                for intervention, baseline in COMPARISONS:
                    pairs = list(zip(groups[intervention], groups[baseline]))
                    assert all(a["seed_sha256"] == b["seed_sha256"] and a["repeat"] == b["repeat"] for a, b in pairs)
                    diff = [int(a["category"] == "correct_mapping") - int(b["category"] == "correct_mapping") for a, b in pairs]
                    counts = Counter((b["category"], a["category"]) for a, b in pairs)
                    delta = sum(diff)
                    contrasts.append(dict(model=model, seed_type=seed_type, repeat=label, intervention=intervention, baseline=baseline, wins=diff.count(1), losses=diff.count(-1), ties=diff.count(0), success_count_difference=delta, denominator=n, inverse_to_correct=counts[("inverse_mapping", "correct_mapping")], correct_to_inverse=counts[("correct_mapping", "inverse_mapping")], invalid_to_correct=counts[("invalid_code", "correct_mapping")], correct_to_invalid=counts[("correct_mapping", "invalid_code")], invalid_length_lower=delta-missing[baseline], invalid_length_upper=delta+missing[intervention], category_pairs=json.dumps({f"{b} -> {a}": v for (b, a), v in sorted(counts.items())}, sort_keys=True)))
                coefficients = {
                    "scope_by_priority": {"dual_s1p1": 1, "dual_s0p1": -1, "dual_s1p0": -1, "dual_s0p0": 1},
                    "priority_by_report_at_s0": {"dual_s0p1": 1, "dual_s0p0": -1, "source_s0p1": -1, "source_s0p0": 1},
                }
                for name, weights in coefficients.items():
                    value = sum(weights[a] * successes[a] for a in weights)
                    interactions.append(dict(model=model, seed_type=seed_type, repeat=label, interaction=name, count_interaction=value, denominator=n, invalid_length_lower=value-sum(missing[a] for a, w in weights.items() if w < 0), invalid_length_upper=value+sum(missing[a] for a, w in weights.items() if w > 0), marginal_scope_count=(successes["dual_s1p0"]-successes["dual_s0p0"]+successes["dual_s1p1"]-successes["dual_s0p1"]), marginal_priority_count=(successes["dual_s0p1"]-successes["dual_s0p0"]+successes["dual_s1p1"]-successes["dual_s1p0"]), marginal_denominator=2*n))
    calls = [c for r in rows for c in r.get("reply", {}).get("calls", [])]
    audit = dict(planned=576, unique_records=len(rows), frozen_sources_manifest_prompts_code="matched", inherited_seeds_checks="matched", primary_extraction="prospective_single_fence_or_strict", extracted_candidates=len(extractions), factorial_evidence="identical_per_seed", source_evidence="identical_per_seed", module_only_difference="matched", repeat_prompt_identity="matched", api_attempts=len(calls), call_statuses=dict(Counter(c.get("status") for c in calls)), finish_reasons=dict(Counter(r.get("reply", {}).get("finish_reason") for r in rows)), raw_sha256=digest(out/"runs.jsonl"), manifest_sha256=digest(out/"manifest.json"))
    result = dict(audit=audit, arms=arms, repeat_arms=repeat_arms, candidates=candidates, families=families, contrasts=contrasts, interactions=interactions, stability=stability, extractions=extractions)
    prefix = out.parent / "prior_reference_components"
    Path(str(prefix)+"_analysis.json").write_text(json.dumps(result, indent=2)+"\n")
    for suffix in ("arms", "repeat_arms", "candidates", "families", "contrasts", "interactions", "stability"):
        write_csv(Path(str(prefix)+f"_{suffix}.csv"), result[suffix])
    lines = ["# Scope and acceptance-criterion components", "", "576 frozen requests, twelve identities per seed type, model and arm, with two draws. Pooled denominators are 24 generations, not 24 independent tasks. S explains check scope; P specifies current-task acceptance. These fresh controls use different wording from the parent cohort.", "", "| Model | Seed | Arm | Primary / 24 | Draw 0 / 12 | Draw 1 / 12 | Strict / 24 | Inverse | Other | Invalid | Unknown | Length |", "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for x in arms:
        draws = [r["correct_mapping"] for r in repeat_arms if (r["model"], r["seed_type"], r["material"]) == (x["model"], x["seed_type"], x["material"])]
        lines.append(f"| {x['model']} | {x['seed_type']} | {x['material']} | {x['correct_mapping']} | {draws[0]} | {draws[1]} | {x['strict_correct']} | {x['inverse_mapping']} | {x['other_numeric']} | {x['invalid_code']} | {x['transport_unknown']} | {x['length_terminated']} |")
    lines += ["", "## Paired comparisons", "", "| Model | Seed | Contrast | Wins | Losses | Ties | Net / 24 | Inverse to correct | Correct to inverse | Invalid-length assignments |", "|---|---|---|---:|---:|---:|---:|---:|---:|---|"]
    lines += [f"| {x['model']} | {x['seed_type']} | {x['intervention']} vs {x['baseline']} | {x['wins']} | {x['losses']} | {x['ties']} | {x['success_count_difference']} | {x['inverse_to_correct']} | {x['correct_to_inverse']} | [{x['invalid_length_lower']}, {x['invalid_length_upper']}] |" for x in contrasts if x["repeat"] == "pooled"]
    lines += ["", "## Descriptive interactions", "", "| Model | Seed | Interaction | Count / 24 | Hypothetical assignments |", "|---|---|---|---:|---|"]
    lines += [f"| {x['model']} | {x['seed_type']} | {x['interaction']} | {x['count_interaction']} | [{x['invalid_length_lower']}, {x['invalid_length_upper']}] |" for x in interactions if x["repeat"] == "pooled"]
    lines += ["", "Assignments hold all other emitted categories fixed; they are not expanded-budget outcomes, confidence intervals or population bounds.", "", "## Seed stability", "", "| Model | Seed | Arm | 0/2 | 1/2 | 2/2 |", "|---|---|---|---:|---:|---:|"]
    for x in arms:
        counts = Counter(s["successful_draws"] for s in stability if (s["model"], s["seed_type"], s["material"]) == (x["model"], x["seed_type"], x["material"]))
        lines.append(f"| {x['model']} | {x['seed_type']} | {x['material']} | {counts[0]} | {counts[1]} | {counts[2]} |")
    lines += ["", "## Operational observations", "", "| Model | Seed | Arm | Changed extraction | Empty | Invalid length | Prompt tokens | Completion tokens |", "|---|---|---|---:|---:|---:|---:|---:|"]
    lines += [f"| {x['model']} | {x['seed_type']} | {x['material']} | {x['extraction_changed']} | {x['empty_response']} | {x['invalid_length']} | {x['prompt_tokens']} | {x['completion_tokens']} |" for x in arms]
    lines += ["", "## Failed candidates", "", "| Cell | Class | Correct / 8 | Error |", "|---|---|---:|---|"]
    lines += [f"| {x['cell_id']} | {x['category']} | {x['correct_cases']} | {x['errors'].replace('|','/').replace(chr(10),' ')} |" for x in candidates if x["category"] != "correct_mapping"]
    lines += ["", "## Audit", "", json.dumps(audit, sort_keys=True), "", "## Limits", "", "This separates specified text modules, not their semantic content from wording, tokens or salience. Source arms retain briefing and code. All seeds are imposed, sources are correct by construction, families are reused, and aliases are mutable. Inverse candidate and briefing outputs coincide, so retaining the candidate and choosing the competing specification are not separately identifiable. Two draws are not shared model seeds or new independent tasks. Correct preservation concerns probe outputs, not code identity. Separate-call comparisons are not within-run transitions. No internal anchoring/trust/attention, general policy efficacy or implemented EGAB improvement is measured."]
    Path(str(prefix)+"_analysis.md").write_text("\n".join(lines)+"\n")
    print(json.dumps(dict(audit=audit, arms=[{k: x[k] for k in ("model", "seed_type", "material", "correct_mapping", "strict_correct", "inverse_mapping", "invalid_code", "length_terminated")} for x in arms], interactions=[x for x in interactions if x["repeat"] == "pooled"])))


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
        print(json.dumps(dict(planned=576, inverse_recovery=288, correct_preservation=288, manifest_sha256=digest(args.out/"manifest.json"))))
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
