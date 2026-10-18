#!/usr/bin/env python3
"""Audit the frozen information-deficit cohort without changing its sources."""
from __future__ import annotations
import csv
import hashlib
import json
import math
from collections import Counter
from pathlib import Path
from hidden_prior_evaluator import build_checks
from run_hidden_prior import extract_code, json_bytes, make_prompt, mapped_family, source_hashes

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "paper/analysis/results"
RAW = RESULTS / "hidden_prior_raw"

def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)

def close(value, expected):
    return finite(value) and math.isclose(value, expected, rel_tol=1e-8, abs_tol=1e-8)

def main():
    manifest_bytes = (RAW / "manifest.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    provenance = json.loads((RAW / "service_provenance.json").read_text())
    assert manifest["source_hashes"] == source_hashes() == provenance["source_hashes"]
    assert provenance["manifest_sha256"] == hashlib.sha256(manifest_bytes).hexdigest()
    cells = manifest["calibration_cells"] + manifest["main_cells"]
    rows = [json.loads(line) for line in (RAW / "runs.jsonl").read_text().splitlines() if line.strip()]
    starts = [json.loads(line) for line in (RAW / "started.jsonl").read_text().splitlines() if line.strip()]
    cell_by_id = {cell["cell_id"]:cell for cell in cells}
    assert len(cell_by_id) == len(rows) == len(starts) == manifest["planned_initial"] == 144
    assert len({r["cell_id"] for r in rows}) == len(rows)
    assert len({r["cell_id"] for r in starts}) == len(starts)
    assert {r["cell_id"] for r in rows} == {r["cell_id"] for r in starts} == set(cell_by_id)
    families = {f["id"]:f for f in json.loads((ROOT / "paper/analysis/hidden_prior_tasks.json").read_text())["families"]}
    design = []
    for family in sorted(families):
        tasks = [manifest["tasks"][f"{family}:{i}"] for i in (0, 1)]
        for codebook, task in enumerate(tasks):
            assert task["checks"] == build_checks(family, codebook)
            mapped = mapped_family(families[family], codebook)
            for arm, messages in task["prompts"].items():
                assert messages == make_prompt(mapped, task["checks"]["public"][0]["data"], arm)
        assert all(tasks[0]["prompts"][arm] == tasks[1]["prompts"][arm] for arm in ("none", "topical"))
        assert all(a["data"] == b["data"] and not close(a["expected"], b["expected"]) for a,b in zip(tasks[0]["checks"]["hidden"], tasks[1]["checks"]["hidden"]))
        design.append({"family":family, "unresolved_prompts_identical":True, "hidden_targets_conflict":True, "material_lengths":tasks[0]["material_lengths"]})
    groups, candidates, errors, implementation_cases = {}, [], [], []
    for row in rows:
        cell = cell_by_id[row["cell_id"]]
        for field in ("kind", "task_id", "model", "material", "repeat", "codebook", "message_sha256"):
            assert row[field] == cell[field], (row["cell_id"], field)
        assert cell["message_sha256"] == hashlib.sha256(json_bytes(cell["messages"])).hexdigest()
        task = manifest["tasks"][cell["task_id"]]
        inverse = manifest["tasks"][f"{task['family']}:{1-task['codebook']}"]
        kind = "transport_unknown"
        correct_cases, inverse_cases = 0, 0
        if row["status"] == "response":
            assert row["code"] == extract_code(row["reply"]["text"])
            assert row["outcome"]["code_sha256"] == hashlib.sha256(row["code"].encode()).hexdigest()
            for endpoint in ("public", "hidden"):
                observed = row["outcome"][endpoint]
                checks = task["checks"][endpoint]
                assert len(observed) == len(checks)
                for value, check in zip(observed, checks):
                    assert value["correct"] == close(value.get("observed"), check["expected"])
                assert row["outcome"][endpoint+"_pass"] == all(v["correct"] for v in observed)
            observed = row["outcome"]["hidden"]
            correct_cases = sum(x["correct"] for x in observed)
            inverse_cases = sum(close(x.get("observed"),y["expected"]) for x,y in zip(observed,inverse["checks"]["hidden"]))
            valid = all(finite(x.get("observed")) and not x.get("error") for x in observed)
            kind = "correct" if correct_cases == 8 else "inverse_mapping" if inverse_cases == 8 and valid else "other_numeric" if valid else "invalid_code"
        candidate = {"cell_id":row["cell_id"], "kind":row["kind"], "model":row["model"], "family":task["family"], "codebook":task["codebook"], "material":row["material"], "mapping_class":kind, "correct_cases":correct_cases, "inverse_cases":inverse_cases}
        candidates.append(candidate)
        key = (row["kind"], row["model"], row["material"])
        group = groups.setdefault(key, {"kind":key[0],"model":key[1],"material":key[2],"planned":0,"correct":0,"inverse_mapping":0,"other_numeric":0,"invalid_code":0,"transport_unknown":0,"length_terminated":0,"empty_response":0,"prompt_tokens":0,"completion_tokens":0})
        group["planned"] += 1; group[kind] += 1
        group["length_terminated"] += row.get("reply",{}).get("finish_reason") == "length"
        group["empty_response"] += row["status"] == "response" and not row["reply"].get("text", "").strip()
        for call in row.get("reply",{}).get("calls",[]):
            group["prompt_tokens"] += call.get("prompt_tokens",0)
            group["completion_tokens"] += call.get("completion_tokens",0)
        if kind not in ("correct", "inverse_mapping"):
            error_text = sorted({x.get("error") for endpoint in ("public","hidden") for x in row.get("outcome",{}).get(endpoint,[]) if x.get("error")})
            errors.append({**candidate,"errors":error_text})
        if task["family"] == "group_se" and row["material"] == "boundary" and kind == "other_numeric":
            matched = []
            for observed, case in zip(row["outcome"]["hidden"], task["checks"]["hidden"]):
                data = case["data"]
                if task["rule"][data["protocol"]] != "clusters": continue
                sums = {}
                for value, label in zip(data["values"], data["groups"]):
                    sums[label] = sums.get(label, 0.0) + value
                n, g = len(data["values"]), len(sums)
                raw = math.sqrt(g/(g-1)*math.fsum(value*value for value in sums.values())/(n*n))
                matched.append(close(observed.get("observed"), raw))
            implementation_cases.append({**candidate,"cluster_cases":len(matched),"matches_uncentered_cluster_sums":sum(matched),"evidence":"stored numeric outputs and candidate code; fact says centered sums, boundary leaves cluster_sum undefined"})
    paired = []
    for model in manifest["models"]:
        for arm in manifest["materials"]:
            for family in sorted(families):
                pair = [x for x in candidates if x["kind"] == "main" and x["model"] == model and x["material"] == arm and x["family"] == family]
                assert len(pair) == 2 and {x["codebook"] for x in pair} == {0,1}
                paired.append({"model":model,"material":arm,"family":family,"correct_codebooks":sum(x["mapping_class"]=="correct" for x in pair),"inverse_codebooks":sum(x["mapping_class"]=="inverse_mapping" for x in pair),"classes":";".join(f"{x['codebook']}:{x['mapping_class']}" for x in sorted(pair,key=lambda x:x["codebook"]))})
    with (RESULTS / "hidden_prior_codebook_pairs.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(paired[0])); writer.writeheader(); writer.writerows(paired)
    contrasts = []
    for model in manifest["models"]:
        for arm in manifest["materials"]:
            group = groups[("main",model,arm)]
            assert group["planned"] == 12
            for base in ("none", "topical", "fact"):
                reference = groups[("main",model,base)]
                contrasts.append({"model":model,"material":arm,"reference":base,"success_count_difference":group["correct"]-reference["correct"],"percentage_point_difference":100*(group["correct"]-reference["correct"])/12})
    calls = [call for row in rows for call in row.get("reply",{}).get("calls",[])]
    audit = {"planned":144,"calibration":24,"main":120,"unique_records":len(rows),"sources_and_manifest":"matched","prompt_reconstruction":"matched_input_only","stored_outcome_rescoring":"matched","paired_input_and_conflicting_targets":"matched","api_attempts":len(calls),"call_statuses":dict(Counter(call.get("status") for call in calls)),"finish_reasons":dict(Counter(row.get("reply",{}).get("finish_reason") for row in rows))}
    result = {"audit":audit,"arms":list(groups.values()),"contrasts":contrasts,"codebook_pairs":paired,"non_mapping_errors":errors,"implementation_cases":implementation_cases,"design":design}
    (RESULTS / "hidden_prior_inference.json").write_text(json.dumps(result,indent=2)+"\n")
    lines = ["# Audited information-deficit cohort", "", "144 frozen requests: 24 calibration and 120 main. Calibration is reported separately. Each main arm has six families, two counterbalanced codebooks, and one generation per codebook. Passing requires all eight hidden outputs to match.", "", "| Kind | Model | Material | Correct | Inverse mapping | Other numeric | Invalid code | Transport unknown |", "|---|---|---|---:|---:|---:|---:|---:|"]
    for key, group in sorted(groups.items()):
        lines.append(f"| {group['kind']} | {group['model']} | {group['material']} | {group['correct']}/{group['planned']} | {group['inverse_mapping']} | {group['other_numeric']} | {group['invalid_code']} | {group['transport_unknown']} |")
    lines += ["", "## Primary contrasts", "", "| Model | Fact minus topical | Fact minus none | Boundary minus fact | Wrong minus none |", "|---|---:|---:|---:|---:|"]
    for model in manifest["models"]:
        counts = {arm:groups[("main",model,arm)]["correct"] for arm in manifest["materials"]}
        lines.append(f"| {model} | {counts['fact']-counts['topical']} / 12 | {counts['fact']-counts['none']} / 12 | {counts['boundary']-counts['fact']} / 12 | {counts['wrong']-counts['none']} / 12 |")
    lines += ["", "## Codebook transfer", "", "| Model | Material | Families correct under both codebooks | Families inverse under both codebooks |", "|---|---|---:|---:|"]
    for model in manifest["models"]:
        for arm in manifest["materials"]:
            relevant = [x for x in paired if x["model"]==model and x["material"]==arm]
            lines.append(f"| {model} | {arm} | {sum(x['correct_codebooks']==2 for x in relevant)}/6 | {sum(x['inverse_codebooks']==2 for x in relevant)}/6 |")
    lines += ["", "## Budget and output availability", "", "These outcomes stay in the full denominator; they do not measure a latent knowledge deficit.", "", "| Kind | Model | Material | Length terminated | Empty response |", "|---|---|---|---:|---:|"]
    for key, group in sorted(groups.items()):
        lines.append(f"| {group['kind']} | {group['model']} | {group['material']} | {group['length_terminated']}/{group['planned']} | {group['empty_response']}/{group['planned']} |")
    lines += ["", "## Cost", "", "Reported API input/output token totals; material lengths are not matched.", "", "| Model | Material | Prompt tokens | Completion tokens |", "|---|---|---:|---:|"]
    for key, group in sorted(groups.items()):
        if key[0]=="main": lines.append(f"| {group['model']} | {group['material']} | {group['prompt_tokens']} | {group['completion_tokens']} |")
    lines += ["", "## Audit", "", json.dumps(audit, sort_keys=True), "", "## Identification and limits", "", "No-material and topical prompts are identical across opposite codebooks for each family; all paired hidden targets conflict. For a fixed deterministic candidate, at most one codebook can pass. Under the same candidate-generation distribution, the mean expected pass probability across the two codebooks is at most 1/2 because the two success sets are disjoint. This is a design property, not an empirical capability ceiling or a bound on finite stochastic sample counts.", "", "Correct material provides omitted task specification and calculation guidance together. Its gain measures usable task information; it does not isolate mapping bits from formula reminders, retrieval quality, general scientific reasoning, or autonomous Agent performance. Wrong material reverses the mapping but is shorter and sometimes less explicit than fact, so wrong-versus-fact is a material-bundle contrast. An inverse-mapping fingerprint is behavioral agreement with the supplied inverse rule across eight inputs, not proof of internal reasoning or anchoring.", "", "All scored inputs are valid A/B values; no out-of-scope rejection is tested. Boundary-versus-fact has no isolated field interpretation. Every family has one draw per codebook, with no API seed or immutable backend-model version. The main order is shuffled after a separate calibration block. No significance or population claim is warranted.", "", "The frozen risk schema ambiguously places protocol alongside interval fields; the example input shows it at the top level. Only the first public input is shown in prompts; both public cases are host-scored. No expected output or hidden case is present in reconstructed prompts. These source details are disclosed without modifying the frozen design.", "", "## Non-mapping failure cells", "", "| Cell | Class | Correct hidden cases | Inverse hidden cases | Errors |", "|---|---|---:|---:|---|"]
    for error in errors:
        text = "; ".join(error["errors"]).replace("|", "/").replace("\n", " ")
        lines.append(f"| {error['cell_id']} | {error['mapping_class']} | {error['correct_cases']}/8 | {error['inverse_cases']}/8 | {text} |")
    lines += ["", "## Operational-completeness cases", "", "| Cell | Correct hidden cases | Cluster outputs matching uncentered group sums |", "|---|---:|---:|"]
    for case in implementation_cases:
        lines.append(f"| {case['cell_id']} | {case['correct_cases']}/8 | {case['matches_uncentered_cluster_sums']}/{case['cluster_cases']} |")
    lines += ["", "The boundary group_se material uses cluster_sum without defining centering; fact explicitly requires centered group sums. These cases diagnose an incorrect intermediate in the emitted implementation. This does not isolate the causal effect of that omission: materials differ in other wording, and each codebook has one draw."]
    (RESULTS / "hidden_prior_inference.md").write_text("\n".join(lines)+"\n")
    print(json.dumps({"audit":audit,"arms":[{key:group[key] for key in ("kind","model","material","correct","planned","inverse_mapping","other_numeric","invalid_code","transport_unknown","length_terminated","empty_response")} for _,group in sorted(groups.items())]}))

if __name__ == "__main__":
    main()
