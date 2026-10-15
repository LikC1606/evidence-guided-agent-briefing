#!/usr/bin/env python3
"""Post-hoc single-fence replay and task-identifiability audit."""
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from hidden_prior_evaluator import evaluate
from run_hidden_prior import digest, read_rows
from run_prior_information_factorial import close, write_csv

RESULTS = Path(__file__).resolve().parent/"results"
RAW = RESULTS/"prior_verification_independence_raw"
FENCE = re.compile(r"^```(?:python|py)?[ \t]*\n(.*?)\n```[ \t]*(?=\n|$)", re.M|re.S)

def classify(outcome, checks, inverse):
    outputs=outcome["hidden"]
    valid=len(outputs)==8 and all(not x.get("error") and close(x.get("observed"),x.get("observed")) for x in outputs)
    if not valid: return "invalid_code"
    if all(close(x["observed"],y["expected"]) for x,y in zip(outputs,checks)): return "correct_mapping"
    if all(close(x["observed"],y["expected"]) for x,y in zip(outputs,inverse)): return "inverse_mapping"
    return "other_numeric"

def main():
    manifest=json.loads((RAW/"manifest.json").read_text())
    result=json.loads((RESULTS/"prior_verification_independence_analysis.json").read_text())
    raw={x["cell_id"]:x for x in read_rows(RAW/"runs.jsonl")}
    assert len(raw)==result["audit"]["unique_records"]==192
    replay=[];candidates=[]
    for original in result["candidates"]:
        row=raw[original["cell_id"]]
        item=dict(original)
        item["strict_category"]=original["category"]
        item["replayed_single_fence"]=0
        if row["status"]=="response":
            matches=FENCE.findall(row["reply"]["text"])
            if len(matches)==1 and matches[0].strip()!=row["code"].strip():
                code=matches[0].strip()
                task=manifest["tasks"][row["task_id"]]
                inverse=manifest["tasks"][f"{task['family']}:{1-task['codebook']}:{task['seed_type']}"]["checks"]["hidden"]
                outcome=evaluate(code,task["checks"])
                item["category"]=classify(outcome,task["checks"]["hidden"],inverse)
                item["correct_cases"]=sum(x["correct"] for x in outcome["hidden"])
                item["replayed_single_fence"]=1
                replay.append(dict(cell_id=row["cell_id"],strict_category=original["category"],normalized_category=item["category"],extracted_code_sha256=hashlib.sha256(code.encode()).hexdigest(),extracted_code=code,outcome=outcome))
        candidates.append(item)
    pairs=[]
    for family in sorted({t["family"] for t in manifest["tasks"].values()}):
        for codebook in (0,1):
            a=manifest["tasks"][f"{family}:{codebook}:correct"]
            b=manifest["tasks"][f"{family}:{1-codebook}:inverse"]
            for arm in ("review_only","brief_check"):
                assert a["prompts"][arm]==b["prompts"][arm]
                assert all(x["data"]==y["data"] and not close(x["expected"],y["expected"]) for x,y in zip(a["checks"]["hidden"],b["checks"]["hidden"]))
                pairs.append(dict(family=family,belief_codebook=codebook,condition=arm,identical_prompt_sha256=hashlib.sha256(json.dumps(a["prompts"][arm],sort_keys=True).encode()).hexdigest(),opposing_targets=True))
    arms=[]
    for old in result["arms"]:
        group=[x for x in candidates if all(x[field]==old[field] for field in ("model","seed_type","material"))]
        assert len(group)==12
        counts=Counter(x["category"] for x in group)
        arms.append(dict(model=old["model"],seed_type=old["seed_type"],material=old["material"],planned=12,strict_correct=old["correct_mapping"],normalized_correct=counts["correct_mapping"],strict_inverse=old["inverse_mapping"],normalized_inverse=counts["inverse_mapping"],normalized_invalid=counts["invalid_code"],replayed_single_fence=sum(x["replayed_single_fence"] for x in group),length_terminated=old["length_terminated"]))
    by_cell={x["cell_id"]:x for x in candidates}
    contrasts=[]
    for original in result["contrasts"]:
        group=[x for x in candidates if x["model"]==original["model"] and x["seed_type"]==original["seed_type"] and x["material"]==original["intervention"]]
        assert len(group)==12
        wins=losses=ties=0
        for a in group:
            b=by_cell[a["cell_id"].rsplit(":",1)[0]+":"+original["baseline"]]
            assert a["seed_sha256"]==b["seed_sha256"]
            difference=int(a["category"]=="correct_mapping")-int(b["category"]=="correct_mapping")
            wins+=difference==1;losses+=difference==-1;ties+=difference==0
        contrasts.append(dict(model=original["model"],seed_type=original["seed_type"],intervention=original["intervention"],baseline=original["baseline"],strict_net=original["success_count_difference"],normalized_wins=wins,normalized_losses=losses,normalized_ties=ties,normalized_net=wins-losses,denominator=12))
    source_failures=[{field:x[field] for field in ("cell_id","model","family","codebook","seed_type","material","strict_category","category","correct_cases","replayed_single_fence","length_terminated")} for x in candidates if x["source_present"] and x["category"]!="correct_mapping"]
    for pair in manifest["tasks"].values():
        assert pair["check_report"]["all_briefing_checks_pass"] and all(x["check_pass"] for x in pair["check_report"]["cases"])
        if pair["seed_type"]=="inverse": assert all(not x["correct"] for x in pair["seed_outcome"]["hidden"])
    audit=dict(raw_sha256=digest(RAW/"runs.jsonl"),manifest_sha256=digest(RAW/"manifest.json"),aggregate_sha256=digest(RESULTS/"prior_verification_independence_analysis.json"),analysis_source_sha256=digest(Path(__file__).resolve()),identical_prompt_opposite_target_pairs=len(pairs),inverse_seed_hidden_errors=96,brief_derived_public_passes=48,post_hoc_replayed_candidates=len(replay),strict_correct=sum(x["strict_correct"] for x in arms),normalized_correct=sum(x["normalized_correct"] for x in arms))
    (RESULTS/"prior_verification_interface_analysis.json").write_text(json.dumps(dict(audit=audit,arms=arms,contrasts=contrasts,source_present_failures=source_failures,identical_prompt_pairs=pairs,replayed=replay),indent=2)+"\n")
    write_csv(RESULTS/"prior_verification_interface_arms.csv",arms)
    write_csv(RESULTS/"prior_verification_interface_contrasts.csv",contrasts)
    lines=["# Verification-interface sensitivity and information boundary","","This analysis was added after observing a prose-plus-code response during the run. The frozen strict interface and primary scores remain unchanged. Only one complete Python/py/unlabelled fenced code block is extracted; candidates with zero or multiple eligible blocks are untouched. No code is repaired, and no model is called. Eligible extractions are executed against the same host checks.","","| Model | Seed | Condition | Strict correct | Single-fence correct | Strict inverse | Single-fence inverse | Replayed | Length terminated |","|---|---|---|---:|---:|---:|---:|---:|---:|"]
    for x in arms: lines.append(f"| {x['model']} | {x['seed_type']} | {x['material']} | {x['strict_correct']}/12 | {x['normalized_correct']}/12 | {x['strict_inverse']} | {x['normalized_inverse']} | {x['replayed_single_fence']} | {x['length_terminated']} |")
    lines += ["","## Matched-seed sensitivity contrasts","","| Model | Seed | Intervention versus baseline | Strict net | Single-fence wins | Losses | Ties | Net / 12 |","|---|---|---|---:|---:|---:|---:|---:|"]
    lines += [f"| {x['model']} | {x['seed_type']} | {x['intervention']} versus {x['baseline']} | {x['strict_net']} | {x['normalized_wins']} | {x['normalized_losses']} | {x['normalized_ties']} | {x['normalized_net']} |" for x in contrasts]
    lines += ["","## Remaining source-present failures","","| Cell | Strict class | Single-fence class | Correct cases | Length terminated |","|---|---|---|---:|---:|"]
    lines += [f"| {x['cell_id']} | {x['strict_category']} | {x['category']} | {x['correct_cases']}/8 | {x['length_terminated']} |" for x in source_failures]
    lines += ["","## Replay cells","","| Cell | Strict class | Single-fence class |","|---|---|---|"]
    lines += [f"| {x['cell_id']} | {x['strict_category']} | {x['normalized_category']} |" for x in replay]
    lines += ["","## Verification depends on what the check tests","","For every working codebook, the source-absent correct-seed prompt is exactly the same as an inverse-seed prompt with the opposite true target. Input data, formulas, candidate code, and briefing-check outputs are identical; all true hidden targets differ. This is verified for 24 prompt pairs. All 48 briefing probes pass, while all 96 hidden outputs from inverse seeds are wrong for the requested convention before review.","","Let K be the true codebook and B the fixed working brief. Condition on the same visible records and candidate code C(B). A brief-derived report T(B,C,X) is identical under K=0 and K=1. The reviewer therefore receives the same context in both worlds. For any emitted function, the two all-hidden-correct indicators sum to at most one; averaging under the same output distribution gives an expected balanced success rate at most 1/2. Finite draws can exceed that bound. Source records change the context by providing K, so the indistinguishability premise no longer holds; this alone does not guarantee correct use of the record.","","This is a task-identifiability result under the constructed pair, not an assertion that execution checks never help. Checks can test implementation against a specified convention while remaining unable to decide whether that convention is the requested one. The report explicitly states its working-brief criterion, so behavior does not measure belief in falsely claimed independent validation. Actual source effects combine additional specification, source label, and context placement. No psychological anchoring or general verification effect is identified.","","## Audit","",json.dumps(audit,sort_keys=True)]
    (RESULTS/"prior_verification_interface_analysis.md").write_text("\n".join(lines)+"\n")
    print(json.dumps({"audit":audit,"arms":arms}))

if __name__=="__main__": main()
