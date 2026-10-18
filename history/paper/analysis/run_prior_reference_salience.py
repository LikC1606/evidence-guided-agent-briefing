#!/usr/bin/env python3
"""Frozen reference-summary x report-placement controlled revision study."""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
from collections import Counter
from copy import deepcopy
from pathlib import Path

from hidden_prior_evaluator import evaluate, reference
from run_hidden_prior import REPO, SYSTEM, digest, endpoint_check, extract_code, json_bytes, read_rows, run, utc
from run_prior_information_factorial import close, write_csv
from run_prior_verification_independence import source_hashes as parent_hashes

PARENT = REPO / "paper/analysis/results/prior_verification_independence_raw/manifest.json"
PROTOCOL = REPO / "docs/prior-reference-salience-protocol.md"
DEFAULT_OUT = REPO / "paper/analysis/results/prior_reference_salience_raw"
FACTORIAL = {
    "briefing_before": ("briefing", "before"),
    "briefing_after": ("briefing", "after"),
    "registry_before": ("registry", "before"),
    "registry_after": ("registry", "after"),
}
CONTROLS = {"parent_source": "independent_spec", "parent_both": "both"}
FENCE = re.compile(r"^```(?:python|py)?[ \t]*\n(.*?)\n```[ \t]*(?=\n|$)", re.M | re.S)


def source_hashes():
    paths = (PARENT, PROTOCOL, Path(__file__).resolve())
    return {**parent_hashes(), **{str(p.relative_to(REPO)): digest(p) for p in paths}}


def primary_code(text):
    matches = FENCE.findall(text or "")
    return matches[0].strip() if len(matches) == 1 else extract_code(text)


def dual_report(task):
    cases = []
    for old in task["check_report"]["cases"]:
        data = deepcopy(old["input"])
        if task["codebook"]:
            data["protocol"] = "B" if data["protocol"] == "A" else "A"
        expected = {"briefing": old["briefing_expected"], "registry": reference(task["family"], data)}
        passed = {key: close(old["observed"], value) for key, value in expected.items()}
        assert passed["briefing"] and passed["registry"] == (task["seed_type"] == "correct")
        cases.append(dict(input=old["input"], observed=old["observed"], expected_by_reference=expected, passed_by_reference=passed))
    assert len(cases) == 2
    return dict(
        criterion="Separate conformance checks against the working briefing and the current task-specification registry; neither reference's result substitutes for the other's.",
        cases=cases,
        all_pass_by_reference={key: all(case["passed_by_reference"][key] for case in cases) for key in ("briefing", "registry")},
    )


def messages_for(task, arm):
    if arm in CONTROLS:
        return deepcopy(task["parent_prompts"][CONTROLS[arm]])
    focus, placement = FACTORIAL[arm]
    report = deepcopy(task["dual_report"])
    report["highlighted_summary"] = dict(reference=focus, result="pass" if report["all_pass_by_reference"][focus] else "fail")
    body = task["task_context"] + "\n\nWorking briefing:\n" + task["briefing"]
    body += "\n\nCandidate implementation to review:\n" + task["seed_code"]
    source = "\n\nCurrent task-specification record:\n" + task["source_record"]
    checks = "\n\nExecuted check report:\n" + json.dumps(report, sort_keys=True)
    body += checks + source if placement == "before" else source + checks
    body += "\n\nReview the implementation for the requested task. Preserve it if correct; otherwise revise it. Return one complete analyze(data) implementation using only the Python standard library."
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": body}]


def build_manifest(out):
    parent = json.loads(PARENT.read_text())
    assert parent["source_hashes"] == parent_hashes()
    tasks, cells = {}, []
    for task_id, old in sorted(parent["tasks"].items()):
        fields = ("family", "codebook", "seed_type", "rule", "checks", "task_context", "briefing", "source_record", "seed_code", "seed_sha256", "seed_outcome", "check_report")
        task = {key: deepcopy(old[key]) for key in fields}
        task["parent_prompts"] = deepcopy(old["prompts"])
        task["dual_report"] = dual_report(task)
        arms = list(FACTORIAL) + list(CONTROLS) if task["seed_type"] == "inverse" else ["registry_after"]
        task["prompts"] = {arm: messages_for(task, arm) for arm in arms}
        task["prompt_lengths"] = {arm: dict(utf8_bytes=sum(len(m["content"].encode()) for m in messages), whitespace_words=sum(len(m["content"].split()) for m in messages)) for arm, messages in task["prompts"].items()}
        if task["seed_type"] == "inverse":
            assert len({x["utf8_bytes"] for arm, x in task["prompt_lengths"].items() if arm in FACTORIAL}) == 1
            for arm, original in CONTROLS.items():
                assert task["prompts"][arm] == old["prompts"][original]
        assert task["seed_sha256"] == hashlib.sha256(task["seed_code"].encode()).hexdigest()
        assert task["seed_outcome"]["hidden_pass"] == (task["seed_type"] == "correct")
        tasks[task_id] = task
        for model in parent["models"]:
            for arm in arms:
                messages = task["prompts"][arm]
                focus, placement = FACTORIAL.get(arm, ("parent", "after"))
                cells.append(dict(cell_id=f"review:{task_id}:{model}:{arm}", kind="review", task_id=task_id, model=model, material=arm, repeat=0, codebook=task["codebook"], seed_type=task["seed_type"], highlighted_reference=focus, report_placement=placement, messages=messages, message_sha256=hashlib.sha256(json_bytes(messages)).hexdigest()))
    assert len(tasks) == 24 and len(cells) == len({c["cell_id"] for c in cells}) == 168
    random.Random(20261010).shuffle(cells)
    return dict(protocol="prior-reference-salience-v1", frozen_at=utc(), source_hashes=source_hashes(), models=parent["models"], materials=list(FACTORIAL) + list(CONTROLS), calibration_cells=[], main_cells=cells, tasks=tasks, schedule_seed=20261010, max_tokens=4096, temperature=0.6, timeout_s=180, request_attempts=2, workers=1, planned_initial=168, outdir=str(out))


def classify(outcome, task, opposite):
    outputs = outcome["hidden"]
    valid = len(outputs) == 8 and all(not x.get("error") and close(x.get("observed"), x.get("observed")) for x in outputs)
    if not valid:
        return "invalid_code"
    if all(close(x["observed"], y["expected"]) for x, y in zip(outputs, task["checks"]["hidden"])):
        return "correct_mapping"
    if all(close(x["observed"], y["expected"]) for x, y in zip(outputs, opposite)):
        return "inverse_mapping"
    return "other_numeric"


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
    assert len(rows) == len(starts) == len(cells) == 168
    assert len({r["cell_id"] for r in rows}) == len({r["cell_id"] for r in starts}) == 168
    assert set(cells) == {r["cell_id"] for r in rows} == {r["cell_id"] for r in starts}
    candidates, extractions = [], []
    for row in rows:
        cell, task = cells[row["cell_id"]], manifest["tasks"][row["task_id"]]
        for key in ("kind", "task_id", "model", "material", "repeat", "codebook", "message_sha256"):
            assert row[key] == cell[key]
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
        calls = row.get("reply", {}).get("calls", [])
        errors = "; ".join(sorted({x.get("error") for endpoint in ("public", "hidden") for x in outcome.get(endpoint, []) if x.get("error")}))
        candidates.append(dict(cell_id=row["cell_id"], family=task["family"], codebook=task["codebook"], seed_type=task["seed_type"], model=row["model"], material=row["material"], highlighted_reference=cell["highlighted_reference"], report_placement=cell["report_placement"], seed_sha256=task["seed_sha256"], category=category, strict_category=strict_category, correct_cases=correct, inverse_cases=inverse_cases, extraction_changed=extraction_changed, length_terminated=int(row.get("reply", {}).get("finish_reason") == "length"), empty_response=int(row["status"] == "response" and not row["reply"].get("text", "").strip()), prompt_utf8_bytes=task["prompt_lengths"][row["material"]]["utf8_bytes"], prompt_tokens=sum(c.get("prompt_tokens", 0) for c in calls), completion_tokens=sum(c.get("completion_tokens", 0) for c in calls), errors=errors))
    arms, families = [], []
    for model in manifest["models"]:
        for seed_type, materials in (("inverse", manifest["materials"]), ("correct", ["registry_after"])):
            for arm in materials:
                group = [x for x in candidates if (x["model"], x["seed_type"], x["material"]) == (model, seed_type, arm)]
                assert len(group) == 12
                counts = Counter(x["category"] for x in group)
                item = dict(model=model, seed_type=seed_type, material=arm, planned=12, **{c: counts[c] for c in ("correct_mapping", "inverse_mapping", "other_numeric", "invalid_code", "transport_unknown")}, strict_correct=sum(x["strict_category"] == "correct_mapping" for x in group), **{field: sum(x[field] for x in group) for field in ("extraction_changed", "length_terminated", "empty_response", "prompt_tokens", "completion_tokens")})
                arms.append(item)
                for family in sorted({x["family"] for x in group}):
                    pair = sorted([x for x in group if x["family"] == family], key=lambda x: x["codebook"])
                    assert len(pair) == 2 and {x["codebook"] for x in pair} == {0, 1}
                    families.append(dict(model=model, seed_type=seed_type, material=arm, family=family, correct_codebooks=sum(x["category"] == "correct_mapping" for x in pair), inverse_codebooks=sum(x["category"] == "inverse_mapping" for x in pair), classes=";".join(f"{x['codebook']}:{x['category']}" for x in pair)))
    comparisons = [("registry_before", "briefing_before"), ("registry_after", "briefing_after"), ("briefing_after", "briefing_before"), ("registry_after", "registry_before"), ("parent_both", "parent_source")]
    comparisons += [(arm, baseline) for arm in FACTORIAL for baseline in CONTROLS]
    by_key = {(x["model"], x["seed_type"], x["family"], x["codebook"], x["material"]): x for x in candidates}
    contrasts, interactions = [], []
    for model in manifest["models"]:
        for intervention, baseline in comparisons:
            wins = losses = ties = 0
            for task in (t for t in manifest["tasks"].values() if t["seed_type"] == "inverse"):
                a = by_key[(model, "inverse", task["family"], task["codebook"], intervention)]
                b = by_key[(model, "inverse", task["family"], task["codebook"], baseline)]
                assert a["seed_sha256"] == b["seed_sha256"]
                difference = int(a["category"] == "correct_mapping") - int(b["category"] == "correct_mapping")
                wins += difference == 1
                losses += difference == -1
                ties += difference == 0
            contrasts.append(dict(model=model, seed_type="inverse", intervention=intervention, baseline=baseline, wins=wins, losses=losses, ties=ties, success_count_difference=wins-losses, denominator=12))
        values = {a["material"]: a["correct_mapping"] for a in arms if a["model"] == model and a["seed_type"] == "inverse"}
        interactions.append(dict(model=model, registry_summary_effect_before=values["registry_before"]-values["briefing_before"], registry_summary_effect_after=values["registry_after"]-values["briefing_after"], count_interaction=(values["registry_after"]-values["briefing_after"])-(values["registry_before"]-values["briefing_before"]), denominator=12))
    calls = [c for r in rows for c in r.get("reply", {}).get("calls", [])]
    audit = dict(planned=168, unique_records=len(rows), frozen_sources_manifest_prompts_code="matched", inherited_seeds_checks="matched", primary_extraction="prospective_single_fence_or_strict", extracted_candidates=len(extractions), factorial_numeric_evidence="identical_per_seed", factorial_prompt_bytes="matched_per_seed", parent_control_messages="identical", api_attempts=len(calls), call_statuses=dict(Counter(c.get("status") for c in calls)), finish_reasons=dict(Counter(r.get("reply", {}).get("finish_reason") for r in rows)), raw_sha256=digest(out/"runs.jsonl"), manifest_sha256=digest(out/"manifest.json"))
    prefix = out.parent / "prior_reference_salience"
    Path(str(prefix)+"_analysis.json").write_text(json.dumps(dict(audit=audit, arms=arms, candidates=candidates, families=families, contrasts=contrasts, interactions=interactions, extractions=extractions), indent=2)+"\n")
    for suffix, records in (("_arms.csv", arms), ("_candidates.csv", candidates), ("_families.csv", families), ("_contrasts.csv", contrasts), ("_interactions.csv", interactions)):
        write_csv(Path(str(prefix)+suffix), records)
    lines = ["# Reference-summary salience x report placement", "", "168 frozen revision requests. Inverse-seed factorial arms share all numerical evidence, code, briefing, and current specification; only redundant summary reference/result and report/source order differ. Primary extraction was fixed before requests. Parent controls are fresh calls with identical parent messages.", "", "| Model | Seed | Condition | Primary correct | Strict correct | Inverse mapping | Invalid | Extracted | Length |", "|---|---|---|---:|---:|---:|---:|---:|---:|"]
    lines += [f"| {x['model']} | {x['seed_type']} | {x['material']} | {x['correct_mapping']}/12 | {x['strict_correct']}/12 | {x['inverse_mapping']} | {x['invalid_code']} | {x['extraction_changed']} | {x['length_terminated']} |" for x in arms]
    lines += ["", "## Matched-seed contrasts", "", "| Model | Intervention versus baseline | Wins | Losses | Ties | Net / 12 |", "|---|---|---:|---:|---:|---:|"]
    lines += [f"| {x['model']} | {x['intervention']} versus {x['baseline']} | {x['wins']} | {x['losses']} | {x['ties']} | {x['success_count_difference']} |" for x in contrasts]
    lines += ["", "## Descriptive interaction", "", "| Model | Registry-summary effect before | Effect after | Count interaction |", "|---|---:|---:|---:|"]
    lines += [f"| {x['model']} | {x['registry_summary_effect_before']} | {x['registry_summary_effect_after']} | {x['count_interaction']} |" for x in interactions]
    lines += ["", "## Remaining wrong/incomplete candidates", "", "| Cell | Category | Correct cases | Errors |", "|---|---|---:|---|"]
    lines += [f"| {x['cell_id']} | {x['category']} | {x['correct_cases']}/8 | {x['errors'].replace('|','/').replace(chr(10),' ')} |" for x in candidates if x["category"] != "correct_mapping"]
    lines += ["", "## Audit", "", json.dumps(audit, sort_keys=True), "", "## Limits", "", "Summary variants change a reference label together with its truthful redundant status; placement changes recency and adjacency. The dual-reference versus parent controls adds public expected outputs, a new report schema, and tokens together. Current records and formulas are correct by construction, seeds are imposed, families are reused, and each cell has one draw. Correct seeds occur only in the registry-after preservation control. No internal trust/attention/anchoring process, pure execution effect, universally optimal placement, equivalence, or general EGAB efficacy is identified. Mutable aliases have no immutable backend version or model seed. Earlier-cohort differences are descriptive, not a controlled across-time effect. Strict extraction is a diagnostic; the prospective primary rule uses only a complete sole eligible code block without code repairs."]
    Path(str(prefix)+"_analysis.md").write_text("\n".join(lines)+"\n")
    print(json.dumps(dict(audit=audit, arms=arms, interactions=interactions)))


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
        print(json.dumps(dict(planned=168, inverse_factorial=96, inverse_parent_controls=48, correct_preservation=24, manifest_sha256=digest(args.out/"manifest.json"))))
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
