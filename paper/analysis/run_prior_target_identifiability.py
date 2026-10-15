#!/usr/bin/env python3
"""Frozen single-convention versus inverse-candidate destination study."""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import random
from collections import Counter
from copy import deepcopy
from pathlib import Path

from hidden_prior_evaluator import evaluate
from run_hidden_prior import REPO, digest, endpoint_check, extract_code, json_bytes, read_rows, run, utc
from run_prior_information_factorial import close, write_csv
from run_prior_reference_components import messages_for, policy, source_hashes as parent_hashes
from run_prior_reference_salience import classify, primary_code

PARENT = REPO / "paper/analysis/results/prior_reference_components_raw/manifest.json"
PROTOCOL = REPO / "docs/prior-target-identifiability-protocol.md"
DEFAULT_OUT = REPO / "paper/analysis/results/prior_target_identifiability_raw"
ARMS = ("source_s0p0", "dual_s0p0", "dual_s0p1")
SEEDS = ("inverse", "single")
REPEATS = (0, 1)
CATEGORIES = ("correct_mapping", "inverse_mapping", "single_seed", "other_numeric", "invalid_code", "transport_unknown")
COMPARISONS = (("dual_s0p0", "source_s0p0"), ("dual_s0p1", "dual_s0p0"), ("dual_s0p1", "source_s0p0"))


def source_hashes():
    return {**parent_hashes(), **{str(p.relative_to(REPO)): digest(p) for p in (PARENT, PROTOCOL, Path(__file__).resolve())}}


class SingleConvention(ast.NodeTransformer):
    def __init__(self):
        self.changed = 0

    def visit_Compare(self, node):
        if isinstance(node.left, ast.Subscript) and isinstance(node.left.value, ast.Name) and node.left.value.id == "data" and isinstance(node.left.slice, ast.Constant) and node.left.slice.value == "protocol":
            assert len(node.ops) == len(node.comparators) == 1 and isinstance(node.ops[0], ast.Eq) and isinstance(node.comparators[0], ast.Constant) and node.comparators[0].value == "A"
            self.changed += 1
            return ast.copy_location(ast.Constant(value=True), node)
        return self.generic_visit(node)


def make_report(task, inherited):
    report = deepcopy(inherited)
    cases = report["cases"]
    checks = dict(public=[dict(data=x["input"], expected=x["expected_by_reference"]["registry"]) for x in cases], hidden=[])
    observed = evaluate(task["seed_code"], checks)["public"]
    for x, result in zip(cases, observed):
        assert not result["error"]
        x["observed"] = result["observed"]
        x["passed_by_reference"] = {k: close(x["observed"], y) for k, y in x["expected_by_reference"].items()}
    report["all_pass_by_reference"] = {k: all(x["passed_by_reference"][k] for x in cases) for k in ("briefing", "registry")}
    return report


def build_manifest(out):
    parent = json.loads(PARENT.read_text())
    assert parent["source_hashes"] == parent_hashes()
    tasks, cells = {}, []
    for old_id, old in sorted(parent["tasks"].items()):
        if old["seed_type"] != "inverse":
            continue
        for state in SEEDS:
            task = deepcopy(old)
            task["seed_type"] = state
            if state == "single":
                transform = SingleConvention()
                tree = transform.visit(ast.parse(parent["tasks"][f"{old['family']}:0:correct"]["seed_code"]))
                assert transform.changed >= 1
                task["seed_code"] = ast.unparse(ast.fix_missing_locations(tree)) + "\n"
                task["parent_prompts"]["independent_spec"][-1]["content"] = task["parent_prompts"]["independent_spec"][-1]["content"].replace(old["seed_code"], task["seed_code"])
            task["seed_sha256"] = hashlib.sha256(task["seed_code"].encode()).hexdigest()
            task["seed_outcome"] = evaluate(task["seed_code"], task["checks"])
            opposite = parent["tasks"][f"{old['family']}:{1-old['codebook']}:inverse"]["checks"]["hidden"]
            seed_class = classify(task["seed_outcome"], task, opposite)
            assert seed_class == ("inverse_mapping" if state == "inverse" else "other_numeric")
            hidden = task["seed_outcome"]["hidden"]
            assert all(not x["error"] for x in hidden)
            if state == "single":
                assert sum(x["correct"] for x in hidden) == 4
                assert sum(close(x["observed"], y["expected"]) for x, y in zip(hidden, opposite)) == 4
                assert all(close(hidden[i]["observed"], hidden[i+1]["observed"]) for i in (0, 2, 4, 6))
            task["dual_report"] = make_report(task, old["dual_report"])
            if state == "inverse":
                assert task["dual_report"] == old["dual_report"]
            task["prompts"] = {a: messages_for(task, a) for a in ARMS}
            task["prompt_lengths"] = {a: dict(utf8_bytes=sum(len(m["content"].encode()) for m in v), whitespace_words=sum(len(m["content"].split()) for m in v)) for a, v in task["prompts"].items()}
            generic, bound = task["prompts"]["dual_s0p0"], task["prompts"]["dual_s0p1"]
            assert generic[0] == bound[0] and generic[-1]["content"].replace(policy("dual_s0p0"), policy("dual_s0p1")) == bound[-1]["content"]
            if state == "inverse":
                assert all(task["prompts"][a] == old["prompts"][a] for a in ARMS)
            task_id = f"{task['family']}:{task['codebook']}:{state}"
            tasks[task_id] = task
            for model in parent["models"]:
                for arm in ARMS:
                    for repeat in REPEATS:
                        messages = task["prompts"][arm]
                        cells.append(dict(cell_id=f"review:{task_id}:{model}:{arm}:{repeat}", kind="review", task_id=task_id, model=model, material=arm, repeat=repeat, codebook=task["codebook"], messages=messages, message_sha256=hashlib.sha256(json_bytes(messages)).hexdigest()))
    assert len(tasks) == 24 and len(cells) == len({c["cell_id"] for c in cells}) == 288
    random.Random(20261013).shuffle(cells)
    return dict(protocol="prior-target-identifiability-v1", frozen_at=utc(), source_hashes=source_hashes(), models=parent["models"], materials=list(ARMS), seed_states=list(SEEDS), repeats=list(REPEATS), calibration_cells=[], main_cells=cells, tasks=tasks, schedule_seed=20261013, max_tokens=4096, temperature=.6, timeout_s=180, request_attempts=2, workers=2, planned_initial=288, outdir=str(out))


def destination(outcome, task, opposite):
    category = classify(outcome, task, opposite)
    if category == "other_numeric" and task["seed_type"] == "single" and all(close(x["observed"], y["observed"]) for x, y in zip(outcome["hidden"], task["seed_outcome"]["hidden"])):
        return "single_seed"
    return category


def summarize(group, **keys):
    counts = Counter(x["category"] for x in group)
    return dict(**keys, planned=len(group), **{k: counts[k] for k in CATEGORIES}, strict_correct=sum(x["strict_category"] == "correct_mapping" for x in group), **{k: sum(x[k] for x in group) for k in ("seed_output_equal", "extraction_changed", "length_terminated", "invalid_length", "empty_response", "prompt_tokens", "completion_tokens")})


def aggregate(out):
    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["source_hashes"] == source_hashes()
    rebuilt = build_manifest(Path(manifest["outdir"]))
    rebuilt["frozen_at"] = manifest["frozen_at"]
    assert rebuilt == manifest
    prov = json.loads((out / "service_provenance.json").read_text())
    assert prov["manifest_sha256"] == digest(out / "manifest.json") and prov["source_hashes"] == source_hashes()
    rows, starts = read_rows(out / "runs.jsonl"), read_rows(out / "started.jsonl")
    cells = {c["cell_id"]: c for c in manifest["main_cells"]}
    assert len(rows) == len(starts) == len(cells) == 288
    assert len({r["cell_id"] for r in rows}) == len({r["cell_id"] for r in starts}) == 288
    assert set(cells) == {r["cell_id"] for r in rows} == {r["cell_id"] for r in starts}
    candidates, extractions = [], []
    for row in rows:
        cell, task = cells[row["cell_id"]], manifest["tasks"][row["task_id"]]
        assert all(row[k] == cell[k] for k in ("kind", "task_id", "model", "material", "repeat", "codebook", "message_sha256"))
        assert cell["message_sha256"] == hashlib.sha256(json_bytes(cell["messages"])).hexdigest()
        opposite = manifest["tasks"][f"{task['family']}:{1-task['codebook']}:{task['seed_type']}"]["checks"]["hidden"]
        category = strict_category = "transport_unknown"
        changed = seed_equal = 0
        outcome = row.get("outcome", {})
        if row["status"] == "response":
            assert row["code"] == extract_code(row["reply"]["text"])
            assert outcome["code_sha256"] == hashlib.sha256(row["code"].encode()).hexdigest()
            for ep in ("public", "hidden"):
                obs, checks = outcome[ep], task["checks"][ep]
                assert len(obs) == len(checks) and all(x["correct"] == close(x.get("observed"), y["expected"]) for x, y in zip(obs, checks))
                assert outcome[ep+"_pass"] == all(x["correct"] for x in obs)
            strict_category = destination(outcome, task, opposite)
            code = primary_code(row["reply"]["text"])
            changed = int(code != row["code"])
            if changed:
                outcome = evaluate(code, task["checks"])
                extractions.append(dict(cell_id=row["cell_id"], strict_code_sha256=row["outcome"]["code_sha256"], primary_code_sha256=outcome["code_sha256"], primary_code=code, primary_outcome=outcome))
            category = destination(outcome, task, opposite)
            seed_equal = int(category not in ("invalid_code", "transport_unknown") and all(close(x["observed"], y["observed"]) for x, y in zip(outcome["hidden"], task["seed_outcome"]["hidden"])))
        length = int(row.get("reply", {}).get("finish_reason") == "length")
        calls = row.get("reply", {}).get("calls", [])
        errors = "; ".join(sorted({x.get("error") for ep in ("public", "hidden") for x in outcome.get(ep, []) if x.get("error")}))
        candidates.append(dict(cell_id=row["cell_id"], family=task["family"], codebook=task["codebook"], seed_type=task["seed_type"], model=row["model"], material=row["material"], repeat=row["repeat"], category=category, strict_category=strict_category, seed_output_equal=seed_equal, extraction_changed=changed, length_terminated=length, invalid_length=int(length and category == "invalid_code"), empty_response=int(row["status"] == "response" and not row["reply"].get("text", "").strip()), prompt_tokens=sum(c.get("prompt_tokens", 0) for c in calls), completion_tokens=sum(c.get("completion_tokens", 0) for c in calls), errors=errors))
    arms, repeats, families, stability = [], [], [], []
    for model in manifest["models"]:
        for seed in SEEDS:
            for arm in ARMS:
                group = [x for x in candidates if (x["model"], x["seed_type"], x["material"]) == (model, seed, arm)]
                assert len(group) == 24
                arms.append(summarize(group, model=model, seed_type=seed, material=arm))
                for repeat in REPEATS:
                    draw = [x for x in group if x["repeat"] == repeat]
                    assert len(draw) == 12
                    repeats.append(summarize(draw, model=model, seed_type=seed, material=arm, repeat=repeat))
                for family in sorted({x["family"] for x in group}):
                    subset = [x for x in group if x["family"] == family]
                    assert len(subset) == 4
                    families.append(summarize(subset, model=model, seed_type=seed, material=arm, family=family))
                    for codebook in (0, 1):
                        pair = sorted([x for x in subset if x["codebook"] == codebook], key=lambda x: x["repeat"])
                        assert len(pair) == 2
                        stability.append(dict(model=model, seed_type=seed, material=arm, family=family, codebook=codebook, successful_draws=sum(x["category"] == "correct_mapping" for x in pair), briefing_draws=sum(x["category"] == "inverse_mapping" for x in pair), seed_equal_draws=sum(x["seed_output_equal"] for x in pair), classes=";".join(x["category"] for x in pair)))
    by = {(x["model"], x["seed_type"], x["family"], x["codebook"], x["material"], x["repeat"]): x for x in candidates}
    contrasts, interactions = [], []
    family_ids = sorted({x["family"] for x in candidates})
    for model in manifest["models"]:
        for label, draws in (("pooled", REPEATS), ("0", (0,)), ("1", (1,))):
            for a, b in COMPARISONS:
                deltas, missing = {}, {}
                for seed in SEEDS:
                    pairs = [(by[(model, seed, f, c, a, d)], by[(model, seed, f, c, b, d)]) for f in family_ids for c in (0, 1) for d in draws]
                    diffs = [int(x["category"] == "correct_mapping") - int(y["category"] == "correct_mapping") for x, y in pairs]
                    counts = Counter((y["category"], x["category"]) for x, y in pairs)
                    delta = sum(diffs)
                    am = sum(x["invalid_length"] for x, _ in pairs)
                    bm = sum(y["invalid_length"] for _, y in pairs)
                    deltas[seed], missing[seed] = delta, (am, bm)
                    contrasts.append(dict(model=model, seed_type=seed, repeat=label, intervention=a, baseline=b, wins=diffs.count(1), losses=diffs.count(-1), ties=diffs.count(0), success_count_difference=delta, denominator=len(diffs), invalid_length_lower=delta-bm, invalid_length_upper=delta+am, briefing_to_current=counts[("inverse_mapping", "correct_mapping")], current_to_briefing=counts[("correct_mapping", "inverse_mapping")], category_pairs=json.dumps({f"{old} -> {new}": n for (old, new), n in sorted(counts.items())}, sort_keys=True)))
                value = deltas["single"] - deltas["inverse"]
                interactions.append(dict(model=model, repeat=label, intervention=a, baseline=b, single_minus_inverse_contrast=value, denominator=len(family_ids)*2*len(draws), invalid_length_lower=value-missing["single"][1]-missing["inverse"][0], invalid_length_upper=value+missing["single"][0]+missing["inverse"][1]))
    calls = [c for row in rows for c in row.get("reply", {}).get("calls", [])]
    audit = dict(planned=288, unique_records=len(rows), frozen_sources_manifest_prompts_code="matched", single_seed_checked="valid_4_current_4_briefing_neither_full_mapping", inverse_prompts="identical_to_parent", report_observations="reexecuted_from_actual_candidate", acceptance_evidence="identical_per_seed", api_attempts=len(calls), call_statuses=dict(Counter(c.get("status") for c in calls)), finish_reasons=dict(Counter(row.get("reply", {}).get("finish_reason") for row in rows)), extracted_candidates=len(extractions), raw_sha256=digest(out/"runs.jsonl"), manifest_sha256=digest(out/"manifest.json"))
    result = dict(audit=audit, arms=arms, repeat_arms=repeats, candidates=candidates, families=families, stability=stability, contrasts=contrasts, interactions=interactions, extractions=extractions)
    prefix = out.parent / "prior_target_identifiability"
    Path(str(prefix)+"_analysis.json").write_text(json.dumps(result, indent=2)+"\n")
    for suffix in ("arms", "repeat_arms", "candidates", "families", "stability", "contrasts", "interactions"):
        write_csv(Path(str(prefix)+f"_{suffix}.csv"), result[suffix])
    lines = ["# Observable output destinations", "", "288 frozen calls; twelve identities per candidate state, model and arm, with two draws. Single-convention seeds were checked to match neither full target mapping. Reports were recomputed from actual seed execution. Inverse prompts exactly replicate the selected parent arms.", "", "| Model | Seed | Arm | Current / 24 | Briefing / 24 | Single seed / 24 | Other | Invalid | Unknown | Strict current | Draw 0 current | Draw 1 current |", "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for x in arms:
        ds = [y for y in repeats if (y["model"], y["seed_type"], y["material"]) == (x["model"], x["seed_type"], x["material"])]
        lines.append(f"| {x['model']} | {x['seed_type']} | {x['material']} | {x['correct_mapping']} | {x['inverse_mapping']} | {x['single_seed']} | {x['other_numeric']} | {x['invalid_code']} | {x['transport_unknown']} | {x['strict_correct']} | {ds[0]['correct_mapping']} | {ds[1]['correct_mapping']} |")
    lines += ["", "## Paired comparisons", "", "| Model | Seed | Contrast | Wins | Losses | Ties | Net / 24 | Invalid-length assignments | Category pairs |", "|---|---|---|---:|---:|---:|---:|---|---|"]
    lines += [f"| {x['model']} | {x['seed_type']} | {x['intervention']} vs {x['baseline']} | {x['wins']} | {x['losses']} | {x['ties']} | {x['success_count_difference']} | [{x['invalid_length_lower']},{x['invalid_length_upper']}] | {x['category_pairs']} |" for x in contrasts if x["repeat"] == "pooled"]
    lines += ["", "## Candidate-state contrast differences", "", "| Model | Contrast | Single minus inverse / 24 | Hypothetical assignments |", "|---|---|---:|---|"]
    lines += [f"| {x['model']} | {x['intervention']} vs {x['baseline']} | {x['single_minus_inverse_contrast']} | [{x['invalid_length_lower']},{x['invalid_length_upper']}] |" for x in interactions if x["repeat"] == "pooled"]
    lines += ["", "Hypothetical assignments hold all other categories fixed; they are not expanded-budget results, confidence intervals or population effects.", "", "## Operational observations", "", "| Model | Seed | Arm | Extraction changes | Length | Invalid length | Empty | Prompt tokens | Completion tokens |", "|---|---|---|---:|---:|---:|---:|---:|---:|"]
    lines += [f"| {x['model']} | {x['seed_type']} | {x['material']} | {x['extraction_changed']} | {x['length_terminated']} | {x['invalid_length']} | {x['empty_response']} | {x['prompt_tokens']} | {x['completion_tokens']} |" for x in arms]
    lines += ["", "## Audit", "", json.dumps(audit, sort_keys=True), "", "## Limits", "", "For single seeds, full briefing output differs observably from initial numerical behavior. This does not identify internal target selection or which supplied text caused the output. Candidate-state contrasts bundle code, correction burden, observations and check status. Inverse candidate and briefing still coincide. Finite probe equivalence is not all-input equivalence. Imposed errors, reused authored families, correct sources, two draws, budgets and mutable aliases limit transfer. No implemented EGAB gain is measured."]
    Path(str(prefix)+"_analysis.md").write_text("\n".join(lines)+"\n")
    print(json.dumps(dict(audit=audit, arms=arms, main_contrasts=[x for x in contrasts if x["repeat"] == "pooled"])))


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
        (args.out/"manifest.json").write_text(json.dumps(manifest, indent=2)+"\n")
        print(json.dumps(dict(planned=288, inverse_calls=144, single_calls=144, manifest_sha256=digest(args.out/"manifest.json"))))
    if args.run:
        from run_hidden_prior import CLIENT
        import sys
        sys.path.insert(0, str(CLIENT.parent))
        from egab_llm_client import DEFAULT_BASE_URL
        manifest = json.loads((args.out/"manifest.json").read_text())
        assert manifest["source_hashes"] == source_hashes()
        prov = endpoint_check(DEFAULT_BASE_URL)
        prov.update(started_at=utc(), manifest_sha256=digest(args.out/"manifest.json"), source_hashes=source_hashes())
        (args.out/"service_provenance.json").write_text(json.dumps(prov, indent=2)+"\n")
        run(manifest, args.out)
    if args.aggregate:
        aggregate(args.out)


if __name__ == "__main__":
    main()
