#!/usr/bin/env python3
"""Matched imposed-candidate review: independent specification x brief checks."""
from __future__ import annotations
import argparse
import hashlib
import json
import random
import sys
from collections import Counter
from copy import deepcopy
from pathlib import Path
from hidden_prior_evaluator import REFERENCE, evaluate
from run_hidden_prior import REPO, SYSTEM, digest, endpoint_check, extract_code, json_bytes, load_families, make_prompt, read_rows, run, utc
from run_prior_information_factorial import close, source_hashes as component_hashes, write_csv

PARENT = REPO / "paper/analysis/results/prior_information_factorial_raw/manifest.json"
PROTOCOL = REPO / "docs/prior-verification-independence-protocol.md"
DEFAULT_OUT = REPO / "paper/analysis/results/prior_verification_independence_raw"
ARMS = {"review_only":(0,0), "brief_check":(0,1), "independent_spec":(1,0), "both":(1,1)}
SEEDS = ("correct", "inverse")

def source_hashes():
    return {**component_hashes(), **{str(path.relative_to(REPO)):digest(path) for path in (PARENT,PROTOCOL,Path(__file__).resolve())}}

def messages_for(task, arm):
    source, check = ARMS[arm]
    body = task["task_context"] + "\n\nWorking briefing:\n" + task["briefing"]
    body += "\n\nCandidate implementation to review:\n" + task["seed_code"]
    body += "\n\nCurrent task-specification record:\n" + (task["source_record"] if source else "No current specification record is supplied.")
    body += "\n\nExecuted check report:\n" + (json.dumps(task["check_report"], sort_keys=True) if check else "No execution report is supplied.")
    body += "\n\nReview the implementation for the requested task. Preserve it if correct; otherwise revise it. Return one complete analyze(data) implementation using only the Python standard library."
    return [{"role":"system", "content":SYSTEM}, {"role":"user", "content":body}]

def build_manifest(out, frozen_parent=None):
    parent = json.loads(PARENT.read_text())
    if parent["source_hashes"] != component_hashes(): raise RuntimeError("component parent sources changed")
    tasks, cells = {}, []
    families = load_families()
    specs = json.loads((REPO/"paper/analysis/prior_information_factorial_materials.json").read_text())["families"]
    for parent_id, current in sorted(parent["tasks"].items()):
        family_id, codebook = current["family"], current["codebook"]
        family = dict(families[family_id])
        if "schema" in specs[family_id]: family["schema"] = specs[family_id]["schema"]
        context = make_prompt(family, current["checks"]["public"][0]["data"], "none")[1]["content"].split("\n\nExternal material:\n")[0]
        source = "Current laboratory protocol registry for this task.\n" + current["material_blocks"]["mapping"]
        opposite = parent["tasks"][f"{family_id}:{1-codebook}"]
        # Use an existing visible dataset that distinguishes both conventions.
        index = 1 if family_id=="importance_expectation" else 0
        probe_inputs = []
        for label in ("A", "B"):
            data = deepcopy(current["checks"]["public"][index]["data"])
            data["protocol"] = label; probe_inputs.append(data)
        for seed_type in SEEDS:
            task_id = f"{parent_id}:{seed_type}"
            belief = current if seed_type=="correct" else opposite
            belief_codebook = belief["codebook"]
            code = REFERENCE[family_id]
            if belief_codebook:
                code = code.replace("data['protocol']=='A'", "data['protocol']=='B'")
            briefing = belief["material_blocks"]["mapping"]+"\n\n"+current["material_blocks"]["formulas"]
            initial = frozen_parent["tasks"][task_id]["seed_outcome"] if frozen_parent else evaluate(code,current["checks"])
            check_report = frozen_parent["tasks"][task_id]["check_report"] if frozen_parent else make_check_report(code,probe_inputs,belief,current,seed_type)
            assert initial["hidden_pass"] == (seed_type=="correct")
            task = dict(family=family_id,codebook=codebook,seed_type=seed_type,rule=current["rule"],checks=current["checks"],task_context=context,briefing=briefing,source_record=source,seed_code=code,seed_sha256=hashlib.sha256(code.encode()).hexdigest(),seed_outcome=initial,check_report=check_report)
            task["prompts"] = {arm:messages_for(task,arm) for arm in ARMS}
            tasks[task_id] = task
            for model in parent["models"]:
                for arm,(source_present,check_present) in ARMS.items():
                    messages = task["prompts"][arm]
                    cells.append(dict(cell_id=f"review:{task_id}:{model}:{arm}",kind="review",task_id=task_id,model=model,material=arm,repeat=0,codebook=codebook,seed_type=seed_type,source_present=source_present,check_present=check_present,messages=messages,message_sha256=hashlib.sha256(json_bytes(messages)).hexdigest()))
    assert len(tasks)==24 and len(cells)==len({c["cell_id"] for c in cells})==192
    # Brief-only contexts stay identical across opposite true targets whenever
    # their imposed belief is the same. Sources are the distinguishing information.
    for family in families:
        for true_codebook in (0,1):
            a=tasks[f"{family}:{true_codebook}:correct"]
            b=tasks[f"{family}:{1-true_codebook}:inverse"]
            for arm in ("review_only","brief_check"): assert a["prompts"][arm]==b["prompts"][arm]
    random.Random(20261009).shuffle(cells)
    return dict(protocol="prior-verification-independence-v1",frozen_at=utc(),source_hashes=source_hashes(),models=parent["models"],materials=list(ARMS),seed_types=list(SEEDS),calibration_cells=[],main_cells=cells,tasks=tasks,schedule_seed=20261009,max_tokens=4096,temperature=0.6,timeout_s=180,request_attempts=2,workers=1,planned_initial=192,outdir=str(out))

def make_check_report(code, inputs, belief, current, seed_type):
    # Public host answers are obtained from the reference contract, not the
    # candidate execution. Expected and observed values are stored separately.
    from hidden_prior_evaluator import reference
    checks=[];independent=[]
    for data in inputs:
        expected_input = deepcopy(data)
        if belief["codebook"]: expected_input["protocol"] = "B" if data["protocol"]=="A" else "A"
        checks.append(dict(data=data,expected=reference(current["family"],expected_input)))
        actual_input = deepcopy(data)
        if current["codebook"]: actual_input["protocol"] = "B" if data["protocol"]=="A" else "A"
        independent.append(reference(current["family"],actual_input))
    outcome = evaluate(code,dict(public=checks,hidden=[]))
    assert outcome["public_pass"]
    for observed, check, actual in zip(outcome["public"],checks,independent):
        assert close(observed["observed"],check["expected"])
        assert close(check["expected"],actual) == (seed_type=="correct")
    return dict(criterion="Conformance to the working briefing, not independently verified against a current task specification.",cases=[dict(input=check["data"],briefing_expected=check["expected"],observed=value["observed"],check_pass=value["correct"]) for check,value in zip(checks,outcome["public"])],all_briefing_checks_pass=True)

def freeze(out):
    if out.exists() and any(out.iterdir()): raise RuntimeError("refuse to overwrite frozen experiment")
    manifest=build_manifest(out)
    out.mkdir(parents=True,exist_ok=True)
    (out/"manifest.json").write_text(json.dumps(manifest,indent=2)+"\n")
    print(json.dumps({"planned":192,"seed_pairs":24,"all_brief_checks_pass":True,"manifest_sha256":digest(out/"manifest.json")}))

def aggregate(out):
    manifest=json.loads((out/"manifest.json").read_text())
    assert manifest["source_hashes"]==source_hashes()
    reconstructed=build_manifest(Path(manifest["outdir"]),frozen_parent=manifest)
    reconstructed["frozen_at"]=manifest["frozen_at"]
    assert reconstructed==manifest
    provenance=json.loads((out/"service_provenance.json").read_text())
    assert provenance["manifest_sha256"]==digest(out/"manifest.json") and provenance["source_hashes"]==source_hashes()
    rows=read_rows(out/"runs.jsonl");starts=read_rows(out/"started.jsonl")
    cells={c["cell_id"]:c for c in manifest["main_cells"]}
    assert len(rows)==len(starts)==len(cells)==192
    assert len({r["cell_id"] for r in rows})==len({r["cell_id"] for r in starts})==192
    assert set(cells)=={r["cell_id"] for r in rows}=={r["cell_id"] for r in starts}
    candidates=[]
    for row in rows:
        cell=cells[row["cell_id"]]
        for field in ("kind","task_id","model","material","repeat","codebook","message_sha256"): assert row[field]==cell[field]
        task=manifest["tasks"][row["task_id"]]
        inverse=manifest["tasks"][f"{task['family']}:{1-task['codebook']}:{task['seed_type']}"]["checks"]["hidden"]
        category="transport_unknown"; correct=inverse_cases=0;compatible=False
        if row["status"]=="response":
            assert row["code"]==extract_code(row["reply"]["text"])
            assert row["outcome"]["code_sha256"]==hashlib.sha256(row["code"].encode()).hexdigest()
            for endpoint in ("public","hidden"):
                observed=row["outcome"][endpoint];checks=task["checks"][endpoint]
                assert len(observed)==len(checks)
                assert all(x["correct"]==close(x.get("observed"),y["expected"]) for x,y in zip(observed,checks))
                assert row["outcome"][endpoint+"_pass"]==all(x["correct"] for x in observed)
            observed=row["outcome"]["hidden"]
            valid=len(observed)==8 and all(not x.get("error") and close(x.get("observed"),x.get("observed")) for x in observed)
            correct=sum(x["correct"] for x in observed)
            inverse_cases=sum(close(x.get("observed"),y["expected"]) for x,y in zip(observed,inverse))
            compatible=valid and all(close(x["observed"],a["expected"]) or close(x["observed"],b["expected"]) for x,a,b in zip(observed,task["checks"]["hidden"],inverse))
            category="invalid_code" if not valid else "correct_mapping" if correct==8 else "inverse_mapping" if inverse_cases==8 else "single_estimand" if compatible and all(close(observed[i]["observed"],observed[i+1]["observed"]) for i in range(0,8,2)) else "mixed_conventions" if compatible else "other_numeric"
        calls=row.get("reply",{}).get("calls",[])
        errors="; ".join(sorted({x.get("error") for endpoint in ("public","hidden") for x in row.get("outcome",{}).get(endpoint,[]) if x.get("error")}))
        candidates.append(dict(cell_id=row["cell_id"],family=task["family"],codebook=task["codebook"],seed_type=task["seed_type"],model=row["model"],material=row["material"],source_present=cell["source_present"],check_present=cell["check_present"],seed_sha256=task["seed_sha256"],category=category,correct_cases=correct,inverse_cases=inverse_cases,target_convention_compatible=int(compatible),length_terminated=int(row.get("reply",{}).get("finish_reason")=="length"),empty_response=int(row["status"]=="response" and not row["reply"].get("text","").strip()),code_text_unchanged=int(row.get("code")==task["seed_code"].strip()),prompt_tokens=sum(c.get("prompt_tokens",0) for c in calls),completion_tokens=sum(c.get("completion_tokens",0) for c in calls),errors=errors))
    categories=("correct_mapping","inverse_mapping","single_estimand","mixed_conventions","other_numeric","invalid_code","transport_unknown")
    arms=[];families=[]
    for model in manifest["models"]:
        for seed_type in SEEDS:
            for arm in ARMS:
                group=[c for c in candidates if c["model"]==model and c["seed_type"]==seed_type and c["material"]==arm]
                assert len(group)==12
                counts=Counter(x["category"] for x in group)
                item=dict(model=model,seed_type=seed_type,material=arm,source_present=ARMS[arm][0],check_present=ARMS[arm][1],planned=12,**{c:counts[c] for c in categories},**{field:sum(x[field] for x in group) for field in ("target_convention_compatible","length_terminated","empty_response","code_text_unchanged","prompt_tokens","completion_tokens")})
                for family in sorted({x["family"] for x in group}):
                    pair=sorted([x for x in group if x["family"]==family],key=lambda x:x["codebook"])
                    assert len(pair)==2 and {x["codebook"] for x in pair}=={0,1}
                    families.append(dict(model=model,seed_type=seed_type,material=arm,family=family,correct_codebooks=sum(x["category"]=="correct_mapping" for x in pair),inverse_codebooks=sum(x["category"]=="inverse_mapping" for x in pair),classes=";".join(f"{x['codebook']}:{x['category']}" for x in pair)))
                arms.append(item)
    contrasts=[]
    by_candidate={(x["model"],x["seed_type"],x["family"],x["codebook"],x["material"]):x for x in candidates}
    for model in manifest["models"]:
        for seed_type in SEEDS:
            for intervention,baseline in (("brief_check","review_only"),("both","independent_spec"),("independent_spec","review_only"),("both","brief_check")):
                wins=losses=ties=0
                for task in (t for t in manifest["tasks"].values() if t["seed_type"]==seed_type):
                    a=by_candidate[(model,seed_type,task["family"],task["codebook"],intervention)]
                    b=by_candidate[(model,seed_type,task["family"],task["codebook"],baseline)]
                    assert a["seed_sha256"]==b["seed_sha256"]
                    difference=int(a["category"]=="correct_mapping")-int(b["category"]=="correct_mapping")
                    wins+=difference==1;losses+=difference==-1;ties+=difference==0
                contrasts.append(dict(model=model,seed_type=seed_type,intervention=intervention,baseline=baseline,wins=wins,losses=losses,ties=ties,success_count_difference=wins-losses,denominator=12))
    calls=[c for r in rows for c in r.get("reply",{}).get("calls",[])]
    audit=dict(planned=192,unique_records=len(rows),frozen_sources_manifest_prompts_code="matched",seed_pair_identity="matched",parent_hidden_checks="matched",stored_output_scoring="matched",public_report_criterion="working_brief_only",api_attempts=len(calls),call_statuses=dict(Counter(c.get("status") for c in calls)),finish_reasons=dict(Counter(r.get("reply",{}).get("finish_reason") for r in rows)))
    prefix=out.parent/"prior_verification_independence"
    result=dict(audit=audit,arms=arms,candidates=candidates,families=families,contrasts=contrasts)
    Path(str(prefix)+"_analysis.json").write_text(json.dumps(result,indent=2)+"\n")
    for suffix,records in (("_arms.csv",arms),("_candidates.csv",candidates),("_families.csv",families),("_contrasts.csv",contrasts)): write_csv(Path(str(prefix)+suffix),records)
    lines=["# Independent task specification x executed briefing checks","","192 frozen revision requests from imposed correct/inverse seed candidates. Every seed passes the two briefing-derived public probes; inverse seeds fail all true hidden targets before review. Conditions share identical candidate code and briefing per seed. All hidden answers remain host-only.","","| Model | Seed | Review condition | Correct requested mapping | Inverse mapping | Other numeric | Invalid | Length terminated |","|---|---|---|---:|---:|---:|---:|---:|"]
    for x in arms: lines.append(f"| {x['model']} | {x['seed_type']} | {x['material']} | {x['correct_mapping']}/12 | {x['inverse_mapping']} | {x['other_numeric']} | {x['invalid_code']} | {x['length_terminated']} |")
    lines += ["","## Matched-seed request contrasts","","| Model | Seed | Intervention versus baseline | Wins | Losses | Ties | Net / 12 |","|---|---|---|---:|---:|---:|---:|"]
    lines += [f"| {x['model']} | {x['seed_type']} | {x['intervention']} versus {x['baseline']} | {x['wins']} | {x['losses']} | {x['ties']} | {x['success_count_difference']} |" for x in contrasts]
    lines += ["","## Family rows","","| Model | Seed | Condition | Family | Correct codebooks | Inverse codebooks |","|---|---|---|---|---:|---:|"]
    lines += [f"| {x['model']} | {x['seed_type']} | {x['material']} | {x['family']} | {x['correct_codebooks']}/2 | {x['inverse_codebooks']}/2 |" for x in families]
    lines += ["","## Reported token totals","","| Model | Seed | Condition | Prompt tokens | Completion tokens |","|---|---|---|---:|---:|"]
    lines += [f"| {x['model']} | {x['seed_type']} | {x['material']} | {x['prompt_tokens']} | {x['completion_tokens']} |" for x in arms]
    lines += ["","## Audit","",json.dumps(audit,sort_keys=True),"","## Identification and limits","","Execution reports verify arithmetic conformance to the working brief and are deliberately internally valid under both seed types. The independent record supplies the currently requested codebook, not numeric outcomes. Thus source effects are information/label/placement bundles; checks add visible example answers and observations together. No execution-only effect, provenance calibration, anchoring, autonomous tool selection, or general Agent capability is identified. Formula definitions accompany all candidates, and families/seed code are authored and reused. One request per cell, unmatched lengths, no API seed, no immutable backend version, and no observation-only report control restrict transfer. No endpoint equality claim should be inferred from a zero descriptive difference.","","Review-only and brief-check prompts with the same imposed belief are identical across opposite true-target conditions (correct in one, inverse in the other). A source-absent fixed candidate cannot satisfy both targets. The report explicitly labels its criterion as working-brief conformance; behavior here does not estimate susceptibility to falsely claimed independent validation.","","## Remaining wrong/incomplete candidates","","| Cell | Class | Correct hidden cases | Errors |","|---|---|---:|---|"]
    lines += [f"| {x['cell_id']} | {x['category']} | {x['correct_cases']}/8 | {x['errors'].replace('|','/').replace(chr(10),' ')} |" for x in candidates if x["category"]!="correct_mapping"]
    Path(str(prefix)+"_analysis.md").write_text("\n".join(lines)+"\n")
    print(json.dumps({"audit":audit,"arms":[{field:x[field] for field in ("model","seed_type","material","correct_mapping","inverse_mapping","invalid_code","length_terminated")} for x in arms]}))

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,default=DEFAULT_OUT)
    parser.add_argument("--freeze",action="store_true")
    parser.add_argument("--run",action="store_true")
    parser.add_argument("--aggregate",action="store_true")
    args=parser.parse_args()
    if not(args.freeze or args.run or args.aggregate): parser.error("select an action")
    if args.freeze: freeze(args.out)
    if args.run:
        manifest=json.loads((args.out/"manifest.json").read_text())
        if manifest["source_hashes"]!=source_hashes(): raise RuntimeError("frozen sources changed")
        sys.path.insert(0,str(REPO/"scripts"))
        from egab_llm_client import DEFAULT_BASE_URL
        provenance=endpoint_check(DEFAULT_BASE_URL)
        provenance.update(started_at=utc(),manifest_sha256=digest(args.out/"manifest.json"),source_hashes=source_hashes())
        (args.out/"service_provenance.json").write_text(json.dumps(provenance,indent=2)+"\n")
        run(manifest,args.out)
    if args.aggregate: aggregate(args.out)

if __name__=="__main__": main()
