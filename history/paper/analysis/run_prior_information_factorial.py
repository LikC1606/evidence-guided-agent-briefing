#!/usr/bin/env python3
"""Prospective mapping x formula split using frozen parent inputs."""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import math
import random
import sys
from collections import Counter
from pathlib import Path
from run_hidden_prior import REPO, digest, endpoint_check, extract_code, json_bytes, load_families, make_prompt, read_rows, run, source_hashes as parent_hashes, utc

MATERIALS = Path(__file__).with_name("prior_information_factorial_materials.json")
PROTOCOL = REPO / "docs/prior-information-factorial-protocol.md"
PARENT = REPO / "paper/analysis/results/hidden_prior_raw/manifest.json"
DEFAULT_OUT = REPO / "paper/analysis/results/prior_information_factorial_raw"
ARMS = {"none":(0,0),"mapping_only":(1,0),"formulas_only":(0,1),"both":(1,1)}

def source_hashes():
    return {**parent_hashes(), **{str(p.relative_to(REPO)):digest(p) for p in (MATERIALS,PROTOCOL,PARENT,Path(__file__).resolve())}}

def build_manifest(out):
    parent = json.loads(PARENT.read_text())
    if parent["source_hashes"] != parent_hashes(): raise RuntimeError("parent sources changed")
    authored = json.loads(MATERIALS.read_text())["families"]
    families = load_families()
    assert set(authored) == set(families)
    tasks, cells = {}, []
    for family_id in sorted(families):
        specs = authored[family_id]
        formulas = "Formula definitions:\n" + "\n".join(specs[key]["formula"] for key in sorted(families[family_id]["rule"].values()))
        family = dict(families[family_id])
        if "schema" in specs: family["schema"] = specs["schema"]
        for codebook in (0,1):
            task_id = f"{family_id}:{codebook}"
            old = parent["tasks"][task_id]
            mapping = "Protocol mapping:\n" + "\n".join(f"Protocol {label} means {specs[old['rule'][label]]['description']}." for label in ("A","B"))
            material = {"none":"No external material is supplied.","mapping_only":mapping,"formulas_only":formulas,"both":mapping+"\n\n"+formulas}
            prompts = {arm:make_prompt({**family,arm:text},old["checks"]["public"][0]["data"],arm) for arm,text in material.items()}
            tasks[task_id] = dict(family=family_id,codebook=codebook,rule=old["rule"],checks=old["checks"],prompts=prompts,material_blocks=dict(mapping=mapping,formulas=formulas),material_lengths={arm:{"characters":len(text),"whitespace_words":len(text.split())} for arm,text in material.items()})
            for model in ("deepseek","glm-flash"):
                for arm,(mapping_present,formulas_present) in ARMS.items():
                    messages = prompts[arm]
                    cells.append(dict(cell_id=f"main:{task_id}:{model}:{arm}",kind="main",task_id=task_id,model=model,material=arm,repeat=0,codebook=codebook,mapping_present=mapping_present,formulas_present=formulas_present,messages=messages,message_sha256=hashlib.sha256(json_bytes(messages)).hexdigest()))
        left,right = tasks[f"{family_id}:0"],tasks[f"{family_id}:1"]
        assert all(left["prompts"][arm] == right["prompts"][arm] for arm in ("none","formulas_only"))
        assert left["material_blocks"]["formulas"] == right["material_blocks"]["formulas"]
        assert left["material_blocks"]["mapping"] != right["material_blocks"]["mapping"]
    assert len(cells) == len({c["cell_id"] for c in cells}) == 96
    random.Random(20261008).shuffle(cells)
    return dict(protocol="prior-information-factorial-v1",frozen_at=utc(),source_hashes=source_hashes(),parent_manifest_sha256=digest(PARENT),models=["deepseek","glm-flash"],materials=list(ARMS),calibration_cells=[],main_cells=cells,tasks=tasks,schedule_seed=20261008,max_tokens=4096,temperature=0.6,timeout_s=180,request_attempts=2,workers=1,planned_initial=96,outdir=str(out))

def freeze(out):
    if out.exists() and any(out.iterdir()): raise RuntimeError("refuse to overwrite an existing study")
    manifest = build_manifest(out)
    out.mkdir(parents=True,exist_ok=True)
    (out/"manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps({"planned":96,"manifest_sha256":digest(out/"manifest.json"),"component_blocks":"nested and counterbalanced"}))

def close(value,expected):
    return isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value) and math.isclose(value,expected,rel_tol=1e-8,abs_tol=1e-8)

def write_csv(path,records):
    with path.open("w",newline="") as handle:
        writer=csv.DictWriter(handle,fieldnames=list(records[0]));writer.writeheader();writer.writerows(records)

def aggregate(out):
    manifest=json.loads((out/"manifest.json").read_text())
    if manifest["source_hashes"] != source_hashes(): raise RuntimeError("frozen sources changed")
    assert manifest == build_for_audit(manifest)
    rows=read_rows(out/"runs.jsonl");starts=read_rows(out/"started.jsonl")
    cells={c["cell_id"]:c for c in manifest["main_cells"]}
    assert len(rows)==len(starts)==len(cells)==96
    assert len({r["cell_id"] for r in rows})==len({r["cell_id"] for r in starts})==96
    assert set(cells)=={r["cell_id"] for r in rows}=={r["cell_id"] for r in starts}
    provenance=json.loads((out/"service_provenance.json").read_text())
    assert provenance["manifest_sha256"]==digest(out/"manifest.json")
    assert provenance["source_hashes"]==source_hashes()
    candidates=[]
    for row in rows:
        cell=cells[row["cell_id"]]
        for field in ("kind","task_id","model","material","repeat","codebook","message_sha256"):
            assert row[field]==cell[field],(row["cell_id"],field)
        task=manifest["tasks"][row["task_id"]]
        inverse=manifest["tasks"][f"{task['family']}:{1-task['codebook']}"]["checks"]["hidden"]
        outputs=row.get("outcome",{}).get("hidden",[])
        category="transport_unknown";correct=0;inverse_cases=0;compatible=False
        if row["status"]=="response":
            assert row["code"]==extract_code(row["reply"]["text"])
            assert row["outcome"]["code_sha256"]==hashlib.sha256(row["code"].encode()).hexdigest()
            for endpoint in ("public","hidden"):
                observations=row["outcome"][endpoint];checks=task["checks"][endpoint]
                assert len(observations)==len(checks)
                assert all(x["correct"]==close(x.get("observed"),y["expected"]) for x,y in zip(observations,checks))
                assert row["outcome"][endpoint+"_pass"]==all(x["correct"] for x in observations)
            valid=len(outputs)==8 and all(not x.get("error") and close(x.get("observed"),x.get("observed")) for x in outputs)
            correct=sum(x["correct"] for x in outputs)
            inverse_cases=sum(close(x.get("observed"),y["expected"]) for x,y in zip(outputs,inverse))
            compatible=valid and all(close(x["observed"],a["expected"]) or close(x["observed"],b["expected"]) for x,a,b in zip(outputs,task["checks"]["hidden"],inverse))
            category="invalid_code" if not valid else "correct_mapping" if correct==8 else "inverse_mapping" if inverse_cases==8 else "single_estimand" if compatible and all(close(outputs[i]["observed"],outputs[i+1]["observed"]) for i in range(0,8,2)) else "mixed_conventions" if compatible else "other_numeric"
        calls=row.get("reply",{}).get("calls",[])
        error_text="; ".join(sorted({x.get("error") for endpoint in ("public","hidden") for x in row.get("outcome",{}).get(endpoint,[]) if x.get("error")}))
        candidates.append(dict(cell_id=row["cell_id"],family=task["family"],codebook=task["codebook"],model=row["model"],material=row["material"],mapping_present=cell["mapping_present"],formulas_present=cell["formulas_present"],category=category,correct_cases=correct,inverse_cases=inverse_cases,target_convention_compatible=int(compatible),length_terminated=int(row.get("reply",{}).get("finish_reason")=="length"),empty_response=int(row["status"]=="response" and not row["reply"].get("text","").strip()),prompt_tokens=sum(c.get("prompt_tokens",0) for c in calls),completion_tokens=sum(c.get("completion_tokens",0) for c in calls),errors=error_text))
    categories=("correct_mapping","inverse_mapping","single_estimand","mixed_conventions","other_numeric","invalid_code","transport_unknown")
    families=[];arms=[]
    for model in manifest["models"]:
        for arm in ARMS:
            group=[x for x in candidates if x["model"]==model and x["material"]==arm]
            assert len(group)==12
            counts=Counter(x["category"] for x in group)
            item=dict(model=model,material=arm,mapping_present=ARMS[arm][0],formulas_present=ARMS[arm][1],planned=12,**{key:counts[key] for key in categories},**{field:sum(x[field] for x in group) for field in ("target_convention_compatible","length_terminated","empty_response","prompt_tokens","completion_tokens")})
            paired=0
            for family in sorted({x["family"] for x in group}):
                pair=sorted([x for x in group if x["family"]==family],key=lambda x:x["codebook"])
                assert len(pair)==2 and {x["codebook"] for x in pair}=={0,1}
                correct=sum(x["category"]=="correct_mapping" for x in pair);paired+=correct==2
                families.append(dict(model=model,material=arm,family=family,correct_codebooks=correct,compatible_codebooks=sum(x["target_convention_compatible"] for x in pair),classes=";".join(f"{x['codebook']}:{x['category']}" for x in pair)))
            item["families_both_correct"]=paired;arms.append(item)
    contrasts=[]
    for model in manifest["models"]:
        totals={x["material"]:x["correct_mapping"] for x in arms if x["model"]==model}
        contrasts.append(dict(model=model,mapping_without_formulas=totals["mapping_only"]-totals["none"],mapping_with_formulas=totals["both"]-totals["formulas_only"],formulas_without_mapping=totals["formulas_only"]-totals["none"],formulas_with_mapping=totals["both"]-totals["mapping_only"],factorial_interaction=totals["both"]-totals["formulas_only"]-totals["mapping_only"]+totals["none"],denominator=12))
    calls=[call for row in rows for call in row.get("reply",{}).get("calls",[])]
    audit=dict(planned=96,unique_records=len(rows),source_manifest_cell_prompt_code_hashes="matched",parent_checks="matched",stored_output_scoring="matched",api_attempts=len(calls),call_statuses=dict(Counter(c.get("status") for c in calls)),finish_reasons=dict(Counter(r.get("reply",{}).get("finish_reason") for r in rows)))
    prefix=out.parent/"prior_information_factorial"
    result=dict(audit=audit,arms=arms,contrasts=contrasts,families=families,candidates=candidates)
    Path(str(prefix)+"_analysis.json").write_text(json.dumps(result,indent=2)+"\n")
    for suffix,records in (("_arms.csv",arms),("_families.csv",families),("_candidates.csv",candidates),("_contrasts.csv",contrasts)):
        write_csv(Path(str(prefix)+suffix),records)
    lines=["# Mapping x formula information experiment","","96 frozen requests on six reused families and two counterbalanced codebooks, one draw per cell. All hidden checks come from the pinned parent manifest. Passing requires eight correct finite outputs.","","| Model | Material | Correct mapping | Compatible calculation | Inverse | Single estimand | Other numeric | Invalid | Transport unknown | Length terminated | Families both correct |","|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for x in arms:
        lines.append(f"| {x['model']} | {x['material']} | {x['correct_mapping']}/12 | {x['target_convention_compatible']}/12 | {x['inverse_mapping']} | {x['single_estimand']} | {x['other_numeric']} | {x['invalid_code']} | {x['transport_unknown']} | {x['length_terminated']} | {x['families_both_correct']}/6 |")
    lines += ["","## Descriptive factorial contrasts","","Every contrast is a difference in success counts out of 12. These are independent generations, not matched candidate repair effects.","","| Model | Mapping without formulas | Mapping with formulas | Formulas without mapping | Formulas with mapping | Interaction |","|---|---:|---:|---:|---:|---:|"]
    for x in contrasts:
        lines.append(f"| {x['model']} | {x['mapping_without_formulas']} | {x['mapping_with_formulas']} | {x['formulas_without_mapping']} | {x['formulas_with_mapping']} | {x['factorial_interaction']} |")
    lines += ["","## Family rows","","| Model | Material | Family | Correct codebooks | Compatible codebooks | Classes |","|---|---|---|---:|---:|---|"]
    lines += [f"| {x['model']} | {x['material']} | {x['family']} | {x['correct_codebooks']}/2 | {x['compatible_codebooks']}/2 | {x['classes']} |" for x in families]
    lines += ["","## Token totals","","| Model | Material | Input tokens | Output tokens |","|---|---|---:|---:|"]
    lines += [f"| {x['model']} | {x['material']} | {x['prompt_tokens']} | {x['completion_tokens']} |" for x in arms]
    lines += ["","## Audit","",json.dumps(audit,sort_keys=True),"","## Limits","","Mapping-only convention names can cue known formulas. Both contains the identical mapping/formula blocks used separately; lengths are not matched. No-material and formula-only prompts are identical across opposite targets, so a fixed candidate cannot satisfy both mappings; stochastic paired successes may occur. This is reused authored specification, not retrieval quality or general scientific ability. No API seed, immutable backend version, or out-of-scope test is provided. Factorial contrasts are descriptive and include output-budget effects. The common risk schema was clarified before this study was frozen.","","## Failed candidates","","| Cell | Class | Correct cases | Errors |","|---|---|---:|---|"]
    lines += [f"| {x['cell_id']} | {x['category']} | {x['correct_cases']}/8 | {x['errors'].replace('|','/').replace(chr(10),' ')} |" for x in candidates if x["category"]!="correct_mapping"]
    Path(str(prefix)+"_analysis.md").write_text("\n".join(lines)+"\n")
    print(json.dumps({"audit":audit,"arms":[{key:x[key] for key in ("model","material","correct_mapping","target_convention_compatible","length_terminated","families_both_correct")} for x in arms],"contrasts":contrasts}))

def build_for_audit(manifest):
    rebuilt=build_manifest(Path(manifest["outdir"]))
    rebuilt["frozen_at"]=manifest["frozen_at"]
    return rebuilt

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,default=DEFAULT_OUT)
    parser.add_argument("--freeze",action="store_true")
    parser.add_argument("--run",action="store_true")
    parser.add_argument("--aggregate",action="store_true")
    args=parser.parse_args()
    if not (args.freeze or args.run or args.aggregate): parser.error("select --freeze, --run, or --aggregate")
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
