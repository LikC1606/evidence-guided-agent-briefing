#!/usr/bin/env python3
"""Post-hoc numerical taxonomy and failure-rescue bounds; no model calls."""
import csv
import hashlib
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

RESULTS = Path(__file__).resolve().parent / "results"
RAW = RESULTS / "hidden_prior_raw"

def close(value, expected):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and math.isclose(value, expected, rel_tol=1e-8, abs_tol=1e-8)

def main():
    manifest = json.loads((RAW / "manifest.json").read_text())
    audited = json.loads((RESULTS / "hidden_prior_inference.json").read_text())
    rows = [json.loads(line) for line in (RAW / "runs.jsonl").read_text().splitlines() if line.strip()]
    assert len(rows) == audited["audit"]["unique_records"] == 144
    summaries, candidates = defaultdict(Counter), []
    for row in rows:
        if row["kind"] != "main": continue
        task = manifest["tasks"][row["task_id"]]
        checks = task["checks"]["hidden"]
        inverse = manifest["tasks"][f"{task['family']}:{1-task['codebook']}"]["checks"]["hidden"]
        outputs = row.get("outcome", {}).get("hidden", [])
        valid = len(outputs) == 8 and all(not x.get("error") and close(x.get("observed"), x.get("observed")) for x in outputs)
        compatible = valid and all(close(x["observed"], a["expected"]) or close(x["observed"], b["expected"]) for x,a,b in zip(outputs, checks, inverse))
        if not valid: category = "invalid_code"
        elif all(close(x["observed"], y["expected"]) for x,y in zip(outputs,checks)): category = "correct_mapping"
        elif all(close(x["observed"], y["expected"]) for x,y in zip(outputs,inverse)): category = "inverse_mapping"
        elif compatible:
            category = "single_estimand" if all(close(outputs[i]["observed"], outputs[i+1]["observed"]) for i in range(0,8,2)) else "mixed_conventions"
        else: category = "other_numeric"
        candidate = dict(cell_id=row["cell_id"], model=row["model"], material=row["material"], family=task["family"], codebook=task["codebook"], category=category, target_convention_compatible=int(compatible), length_terminated=int(row.get("reply",{}).get("finish_reason")=="length"))
        candidates.append(candidate)
        group = summaries[(row["model"], row["material"])]
        group["planned"] += 1; group[category] += 1
        group["target_convention_compatible"] += compatible
        group["length_terminated"] += candidate["length_terminated"]
    categories = ("correct_mapping", "inverse_mapping", "single_estimand", "mixed_conventions", "other_numeric", "invalid_code")
    arms = [{"model":model,"material":arm, **{field:counts[field] for field in ("planned",)+categories+("target_convention_compatible","length_terminated")}} for (model,arm),counts in sorted(summaries.items())]
    for item in arms:
        assert sum(item[c] for c in categories) == item["planned"] == 12
        previous = next(x for x in audited["arms"] if x["kind"]=="main" and x["model"]==item["model"] and x["material"]==item["material"])
        assert item["correct_mapping"] == previous["correct"] and item["inverse_mapping"] == previous["inverse_mapping"]
    bounds = []
    leave_one_family_out = []
    for model in manifest["models"]:
        fact = summaries[(model,"fact")]
        for arm in ("none", "topical"):
            base = summaries[(model,arm)]
            bounds.append(dict(model=model,reference=arm,observed_gain=fact["correct_mapping"]-base["correct_mapping"],gain_if_all_reference_length_failures_succeed=fact["correct_mapping"]-min(12,base["correct_mapping"]+base["length_terminated"]),gain_if_all_reference_invalid_candidates_succeed=fact["correct_mapping"]-min(12,base["correct_mapping"]+base["invalid_code"]),denominator=12))
        for family in sorted({x["family"] for x in candidates}):
            counts = {arm:sum(x["category"]=="correct_mapping" for x in candidates if x["model"]==model and x["material"]==arm and x["family"]!=family) for arm in manifest["materials"]}
            leave_one_family_out.append(dict(model=model,excluded_family=family,fact_minus_none=counts["fact"]-counts["none"],fact_minus_topical=counts["fact"]-counts["topical"],wrong_minus_none=counts["wrong"]-counts["none"],denominator=10))
    inputs = {str(path.name):hashlib.sha256(path.read_bytes()).hexdigest() for path in (RAW/"manifest.json",RAW/"runs.jsonl",RESULTS/"hidden_prior_inference.json")}
    result = dict(analysis="post_hoc_no_model_requests",input_sha256=inputs,arms=arms,candidates=candidates,rescue_bounds=bounds,leave_one_family_out=leave_one_family_out)
    for name, records in (("hidden_prior_robustness_arms.csv",arms),("hidden_prior_robustness_candidates.csv",candidates),("hidden_prior_rescue_bounds.csv",bounds),("hidden_prior_leave_one_family_out.csv",leave_one_family_out)):
        with (RESULTS/name).open("w",newline="") as handle:
            writer=csv.DictWriter(handle,fieldnames=list(records[0]));writer.writeheader();writer.writerows(records)
    (RESULTS/"hidden_prior_robustness.json").write_text(json.dumps(result,indent=2)+"\n")
    lines = ["# Post-hoc information-deficit robustness analysis", "", "No additional model calls. Numerical classifications describe emitted behavior on eight hidden cases, not latent method knowledge or mediation. Inputs are pinned by SHA-256 in the JSON companion.", "", "## Calculation versus requested convention", "", "| Model | Material | Correct mapping | Inverse mapping | Single estimand for both labels | Other numeric | Invalid | Target-convention compatible |", "|---|---|---:|---:|---:|---:|---:|---:|"]
    for item in arms:
        lines.append(f"| {item['model']} | {item['material']} | {item['correct_mapping']}/12 | {item['inverse_mapping']} | {item['single_estimand']} | {item['other_numeric']} | {item['invalid_code']} | {item['target_convention_compatible']}/12 |")
    lines += ["", "A compatible candidate returns one of the two target conventions for every hidden input. A single-estimand candidate additionally returns the same value for A and B on each of the four paired datasets. All paired targets are distinct. No mixed-convention candidates were observed. Numerical compatibility is limited to these checks and does not prove the candidate generalizes.", "", "DeepSeek without material: 9/12 compatible candidates but 1/12 correct mappings; seven ignore the code and compute a single target convention, and one implements the inverse mapping. Thus eight of eleven observed failures retain a valid target-convention calculation on this hidden set. Fact changes requested-convention success by +11/12 and target-convention compatibility by +3/12. These are separate endpoint contrasts, not a causal partition of rescued failures across independent generations.", "", "## Conservative failure-rescue sensitivity", "", "| Model | Reference | Observed fact gain | Gain if all reference length failures pass | Gain if all reference invalid candidates pass |", "|---|---|---:|---:|---:|"]
    for bound in bounds:
        lines.append(f"| {bound['model']} | {bound['reference']} | {bound['observed_gain']}/12 | {bound['gain_if_all_reference_length_failures_succeed']}/12 | {bound['gain_if_all_reference_invalid_candidates_succeed']}/12 |")
    lines += ["", "These are hypothetical bounds obtained by assigning success to existing reference failures and keeping all other recorded outputs fixed. They are not larger-budget experiments, counterfactual predictions, or estimates conditional on producing code. No conditioning on treatment-dependent output availability is used. In particular, a longer generation could change other outputs; that possibility is not bounded here.", "", "## Family sensitivity", "", "| Model | Fact minus none, excluding any one family | Fact minus topical, excluding any one family | Wrong minus none, excluding any one family |", "|---|---:|---:|---:|"]
    for model in manifest["models"]:
        subset=[x for x in leave_one_family_out if x["model"]==model]
        spans=[f"{min(x[field] for x in subset)} to {max(x[field] for x in subset)} / 10" for field in ("fact_minus_none","fact_minus_topical","wrong_minus_none")]
        lines.append(f"| {model} | {' | '.join(spans)} |")
    lines += ["", "Removing any single family preserves the observed fact advantage. The harm count advantage is zero after removing the sole no-material success family, reinforcing that inverse-rule fingerprints support behavior alignment more strongly than an aggregate harm magnitude. Families remain authored and dependent; no significance or population inference follows.", "", "## Unresolved identification", "", "Correct facts bundle protocol mapping and formula definitions. The next targeted 2x2 split must cross mapping absent/present with formula definitions absent/present, using the same two codebooks and inputs. A mapping-only success would show usable convention knowledge without a supplied formula; a formula-only success cannot establish acquisition of an unavailable mapping. This split should be judged prospectively, with output-budget status kept in every denominator."]
    (RESULTS/"hidden_prior_robustness.md").write_text("\n".join(lines)+"\n")
    print(json.dumps({"main_candidates":len(candidates),"arms":arms,"rescue_bounds":bounds,"mixed_convention_candidates":sum(x["category"]=="mixed_conventions" for x in candidates)}))

if __name__=="__main__": main()
