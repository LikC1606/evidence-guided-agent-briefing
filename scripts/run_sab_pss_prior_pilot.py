#!/usr/bin/env python3
"""Small source-grounded PSS diagnosis with equal one-revision budgets.

This controlled harness reuses SAB prompt/code extraction and the isolated runtime,
but deliberately gives every arm exactly two model calls. It is not native
self-debug reproduction. The semantic checker sees public method rules and task
data only; official assets are mounted separately after generation.
"""
import argparse
import csv
import importlib.util
import json
import math
import os
from pathlib import Path
import random
import shutil
import time

import run_sab_verified_pilot as sab

OUT = sab.ROOT / "execution/semantic-prior-pilot"
IMAGE = "localhost/egab-sab-pss:20261013"
ARMS = ["original", "method_prose", "method_checked"]


def row():
    return next(r for r in sab.read(sab.ROOT / "primary/sab-verified-all.json") if r["instance_id"] == 45)


def initialize():
    sab.IMAGE = IMAGE
    result = sab.subprocess.run([str(sab.DOCKER), "image", "inspect", IMAGE, "--format", "{{.Id}}"],
                                capture_output=True, check=True)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "runtime-image-id.txt").write_bytes(result.stdout)


def qualify():
    task = row()
    job = OUT / "reference"
    sab.setup(job)
    saved = job / "result.json"
    if saved.exists():
        print(json.dumps(sab.read(saved)), flush=True)
        return
    source = sab.BENCHMARK / "gold_programs" / task["gold_program_name"]
    shutil.copyfile(source, job / "reference.py")
    result = sab.execute(task, job, ["python", "reference.py"])
    (job / "stdout.txt").write_bytes(result.stdout)
    (job / "stderr.txt").write_bytes(result.stderr)
    record = {"reference_exit": result.returncode, "reference_sha256": sab.checksum(source)}
    if result.returncode == 0:
        record.update(sab.grade(task, job))
        record["source_rule_check"] = check(task, job)
    else:
        record["reference_error"] = result.stderr.decode(errors="replace")[-2000:]
    sab.write(saved, record)
    print(json.dumps(record), flush=True)


CHECK = r'''
import json, math
import pandas as pd
data = pd.read_pickle('benchmark/datasets/biopsykit_questionnaire_data/questionnaire_data.pkl')
items = [f'PSS_{i:02d}' for i in range(1, 11)]
issues = []
if any(c not in data.columns for c in items):
    issues.append('R1: expected ten numbered PSS items are absent')
else:
    scores = data[items].apply(pd.to_numeric, errors='coerce')
    if not ((scores >= 0) & (scores <= 4)).to_numpy().all():
        issues.append('R2: missing or out-of-range item values')
    recoded = scores.copy()
    for i in [4,5,7,8]:
        recoded[f'PSS_{i:02d}'] = 4 - scores[f'PSS_{i:02d}']
    expected = pd.DataFrame({
        'helpless': recoded[[f'PSS_{i:02d}' for i in [1,2,3,6,9,10]]].sum(axis=1),
        'selfeff': recoded[[f'PSS_{i:02d}' for i in [4,5,7,8]]].sum(axis=1),
        'total': recoded.sum(axis=1)})
    try:
        pred = pd.read_csv('pred_results/questionnaire_pred.csv', header=None, dtype=str)
        if pred.shape != (len(data),4):
            issues.append('R1/R6: output shape or subject coverage differs from input')
        elif pred[0].duplicated().any() or set(pred[0]) != set(data.index.astype(str)):
            issues.append('R1/R6: subjects missing, duplicated or changed')
        else:
            pred.index = pred[0]
            values = pred.loc[data.index.astype(str), [1,2,3]].apply(pd.to_numeric, errors='coerce').to_numpy()
            for i, rule in enumerate(['R4 helplessness','R3/R4 recoded self-efficacy','R5 total']):
                if not all(math.isfinite(float(x)) and abs(float(x)-float(y)) < 1e-9
                           for x,y in zip(values[:,i],expected.to_numpy()[:,i])):
                    issues.append(rule + ': output does not satisfy the documented item-scoring equation')
    except Exception as e:
        issues.append('R6: output cannot be parsed as the requested headerless numeric table: '+str(e)[:150])
print('PSS_CHECK='+json.dumps({'passed':not issues,'violations':issues,'input_subjects':len(data)}))
'''


def check(task, job):
    process = sab.execute(task, job, ["python", "-c", CHECK])
    lines = [x.removeprefix("PSS_CHECK=") for x in process.stdout.decode(errors="replace").splitlines()
             if x.startswith("PSS_CHECK=")]
    if process.returncode != 0 or not lines:
        raise RuntimeError("check infrastructure failed: " + process.stderr.decode(errors="replace")[-800:])
    return json.loads(lines[-1])


def run_code(task, job, program, stage):
    process = sab.execute(task, job, ["python", program])
    target = job / "execution" / stage
    target.mkdir(parents=True, exist_ok=True)
    (target / "stdout.txt").write_bytes(process.stdout)
    (target / "stderr.txt").write_bytes(process.stderr)
    result = {"exit_code": process.returncode,
              "execution_success": process.returncode == 0 and (job / task["output_fname"]).exists()}
    sab.write(target / "result.json", result)
    return result, process.stderr.decode(errors="replace")[-4000:]


def full_gold_audit(task, job):
    # Evaluation-side only: no results from this function enter model feedback.
    pred_path = job / task["output_fname"]
    gold_path = sab.BENCHMARK / "eval_programs/gold_results/biopsykit_questionnaire_gold.csv"
    with pred_path.open() as f:
        pred = list(csv.reader(f))
    with gold_path.open() as f:
        gold = list(csv.reader(f))
    shape = len(pred) == len(gold) and all(len(r) == 4 for r in pred)
    pred_by_id = {r[0]: r[1:] for r in pred if len(r) == 4}
    matches = 0
    for r in gold:
        try:
            a = [float(x) for x in pred_by_id[r[0]]]
            b = [float(x) for x in r[1:]]
            matches += int(len(a) == 3 and all(math.isfinite(x) and abs(x-y) < 1e-9 for x,y in zip(a,b)))
        except (ValueError, KeyError):
            pass
    return {"gold_rows": len(gold), "pred_rows": len(pred), "matched_rows": matches,
            "passed": bool(shape and len(pred_by_id) == len(gold) and matches == len(gold)),
            "note": "Post-generation numeric audit including first row; does not replace official score."}


def infer(repeats, schema_hint=False, api_only=False):
    assert sab.read(OUT / "reference/result.json")["official_success"]
    assert sab.read(OUT / "reference/result.json")["source_rule_check"]["passed"]
    evidence = (OUT / "method-evidence.txt").read_text()
    task = row()
    jobs = [(rep,arm) for rep in range(repeats) for arm in ARMS]
    random.Random(20261013).shuffle(jobs)
    protocol = {"instance_id":45,"model":"deepseek","base_url":sab.BASE,"image":IMAGE,
                "repeats":repeats,"job_order":jobs,"arms":ARMS,"calls_per_job":2,
                "temperature":0.2,"top_p":0.95,"completion_cap":2000,
                "source_sha256":sab.checksum(OUT / "sources/pss-definition.txt"),
                "evidence_sha256":sab.checksum(OUT / "method-evidence.txt"),
                "controller":"SAB system prompt and code extraction, initial generation plus exactly one revision for every arm. Successful execution gives neutral self-review in original/prose, source-rule feedback in checked. This is a controlled follow-up, not native self-debug.",
                "information_equivalence":"method_prose and method_checked share byte-identical R1-R6 scientific evidence. Checked feedback reports violated rules, no expected participant scores. Checker has no gold/scorer access.",
                "qualification":"Official reference and full public-rule checker must pass before calls. Official unchanged score plus separate all-row numeric gold audit after generation.",
                "limitations":["One easy closed scoring task cannot establish general efficacy or novelty", "Hand-authored scoring equations are close to a solver, not a learned general-purpose evidence compiler", "Two-call baseline differs from historical native pilot", "No optimization or failure-selected resampling"]}
    if schema_hint:
        protocol['shared_schema_hint'] = True
    if api_only:
        protocol['api_only_ablation'] = True
        protocol['evidence_sha256'] = sab.checksum(OUT/'api-evidence.txt')
        protocol['information_equivalence'] = ('Interface-only diagnostic: original expert text plus public callable/input/output API facts. '
            'No reversal formula or subscale item sets; same schema hint and two-call budget as schema-controlled arms.')
    saved_protocol = OUT / "protocol.json"
    if saved_protocol.exists():
        assert sab.read(saved_protocol) == protocol, "refuse to mutate frozen protocol"
    else:
        sab.write(saved_protocol, protocol)
        (OUT / "checker-source.txt").write_text(CHECK)
    for rep,arm in jobs:
        job = OUT / "jobs" / str(rep) / arm
        sab.setup(job)
        if (job / "result.json").exists():
            continue
        module = sab.upstream_module(task, job)
        agent = module.ScienceAgent.__new__(module.ScienceAgent)
        agent.llm_engine = sab.ServiceEngine(job)
        agent.context_cutoff, agent.use_self_debug, agent.use_knowledge = 28000, True, True
        visible = {k:task[k] for k in ["task_inst","domain_knowledge","dataset_folder_tree","dataset_preview","output_fname"]}
        visible["dataset_path"] = "benchmark/datasets/"+sab.folder(task)
        if arm == "api_only":
            visible["domain_knowledge"] += "\n\n"+(OUT/'api-evidence.txt').read_text()
        elif arm != "original":
            visible["domain_knowledge"] += "\n\n"+evidence
        if schema_hint:
            visible["dataset_preview"] += ("\nDataset schema clarification, identical in every condition: "
                "the pickled object is a pandas DataFrame. Subject identifiers are stored in the "
                "DataFrame index named 'subject', not a regular 'subject' column. "
                "The ten PSS responses are regular columns PSS_01 through PSS_10.")
        prompt = agent.get_sys_msg(visible)
        engine = agent.llm_engine
        program = "pred_programs/pss.py"
        result = {"instance_id":45,"repeat":rep,"arm":arm}
        started = time.monotonic()
        before = Path.cwd()
        try:
            os.chdir(job)
            messages = [{"role":"user","content":prompt}]
            response, _, _ = engine.respond(messages,0.2,0.95)
            agent.write_program(response,program)
            shutil.copyfile(program, "initial-program.py")
            initial, error = run_code(task,job,program,"initial")
            result["initial_execution_success"] = initial["execution_success"]
            if initial["execution_success"]:
                initial_check = check(task,job)
                result["initial_rule_check"] = initial_check
                shutil.copyfile(task["output_fname"], "initial-output.csv")
                feedback = "The program ran successfully and saved the requested output. Review the complete program for compliance with the task and any provided method definitions. Return a complete Python program."
                if arm == "method_checked":
                    feedback += "\nAutomatic check of the provided R1-R6 rules: "+json.dumps(initial_check)
            else:
                result["initial_rule_check"] = {"passed":False,"violations":["execution failed"]}
                feedback = "The program failed execution. Fix the complete program.\n"+error
            response, _, _ = engine.respond(messages+[{"role":"assistant","content":response},
                                                       {"role":"user","content":feedback}],0.2,0.95)
            agent.write_program(response,program)
            # Avoid a stale output counting as a successful final program.
            (job / task["output_fname"]).unlink(missing_ok=True)
            final, error = run_code(task,job,program,"final")
            result["execution_success"] = final["execution_success"]
            if final["execution_success"]:
                result["final_rule_check"] = check(task,job)
            else:
                result["final_rule_check"] = {"passed":False,"violations":["execution failed"]}
                result["execution_error"] = error[-1000:]
        finally:
            os.chdir(before)
        if result["execution_success"]:
            result.update(sab.grade(task,job))
            result["full_gold_audit"] = full_gold_audit(task,job)
        else:
            result["official_success"] = False
        calls = [sab.read(p) for p in sorted((job / "calls").glob('*/response.json'))]
        result.update({"calls":len(calls),"tokens":sum(c['usage']['prompt_tokens']+c['usage']['completion_tokens'] for c in calls),
                       "finish_reasons":[c['choices'][0].get('finish_reason') for c in calls],
                       "elapsed_seconds":time.monotonic()-started})
        sab.write(job / "result.json", result)
        print(json.dumps(result),flush=True)
    summarize()


def summarize():
    rows = [sab.read(p) for p in sorted(OUT.glob('jobs/*/*/result.json'))]
    arms = {}
    for arm in ARMS:
        selected = [r for r in rows if r['arm']==arm]
        arms[arm] = {"trajectories":len(selected),"initial_source_rule_passes":sum(r['initial_rule_check']['passed'] for r in selected),
                     "final_source_rule_passes":sum(r['final_rule_check']['passed'] for r in selected),
                     "official_success":sum(r['official_success'] for r in selected),
                     "all_row_gold_success":sum(r.get('full_gold_audit',{}).get('passed',False) for r in selected),
                     "calls":sum(r['calls'] for r in selected),"tokens":sum(r['tokens'] for r in selected)}
    sab.write(OUT/'summary.json',{"arms":arms,"rows":rows})
    print(json.dumps(arms),flush=True)


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=['qualify','infer','summarize'])
    parser.add_argument('--repeats',type=int,default=1)
    parser.add_argument('--schema-hint',action='store_true')
    parser.add_argument('--api-only',action='store_true')
    args=parser.parse_args()
    if args.api_only:
        assert args.schema_hint, 'interface ablation requires the shared schema control'
        ARMS = ['api_only']
    if args.schema_hint:
        original_out = OUT
        OUT = OUT / ('api-ablation' if args.api_only else 'schema-controlled')
        OUT.mkdir(parents=True,exist_ok=True)
        # Reuse qualified reference and the same scientific evidence; preserve
        # the earlier exploratory trajectories and their frozen protocol.
        for name in ['method-evidence.txt']+(['api-evidence.txt'] if args.api_only else []):
            source = original_out / name
            target = OUT / name
            if not target.exists():
                shutil.copyfile(source,target)
        for name in ['reference','sources']:
            target = OUT / name
            if not target.exists():
                target.symlink_to(original_out / name,target_is_directory=True)
    if args.mode!='summarize':
        initialize()
    if args.mode=='qualify':
        qualify()
    elif args.mode=='infer':
        infer(args.repeats,args.schema_hint,args.api_only)
    else:
        summarize()
