#!/usr/bin/env python3
"""Original SAB self-debug, original vs public interface priors, two tasks.

The original methods/control loop are unchanged. Frozen container execution is
the same documented runtime adaptation as earlier pilots. Per-call scoring is
strictly retrospective and is never provided as feedback to the agent.
"""
import argparse
import csv
import json
import math
import os
from pathlib import Path
import random
import shutil
import time

import run_sab_pss_prior_pilot as pss
import run_sab_verified_pilot as sab

OUT = sab.ROOT / 'execution/interface-native-pilot'
IMAGE = 'localhost/egab-sab-pss:20261013'
IDS = [45, 35]
REPEATS = 2


def numeric_audit(row, job):
    if row['instance_id'] == 45:
        return pss.full_gold_audit(row, job)
    # Retrospective finite/shape audit of the unchanged RRV tolerance. Preserve
    # official pass/fail separately; do not skip NaN or allow row cancellation.
    with (job / row['output_fname']).open() as f:
        pred = list(csv.DictReader(f))
    with (sab.BENCHMARK/'eval_programs/gold_results/rrv_analysis_gold.csv').open() as f:
        gold = list(csv.DictReader(f))
    keys = list(gold[0])
    matches = 0
    nonfinite = []
    missing = []
    for k in keys:
        if not pred or any(k not in r for r in pred):
            missing.append(k)
            continue
        try:
            pairs = [(float(a[k]),float(b[k])) for a,b in zip(pred,gold)]
        except (TypeError, ValueError):
            nonfinite.append(k)
            continue
        if not all(math.isfinite(a) and math.isfinite(b) for a,b in pairs):
            nonfinite.append(k)
            continue
        matches += int(len(pred)==len(gold) and all(abs(round(a,3)-round(b,3))<=1 for a,b in pairs))
    return {'pred_rows':len(pred),'gold_rows':len(gold),'gold_columns':len(keys),
            'finite_matches':matches,'missing_columns':missing,'nonfinite_columns':nonfinite,
            'passed': bool(len(pred)==len(gold) and matches>=len(keys)*.6),
            'note':'Post-generation diagnostic, unchanged RRV tolerance but finite comparisons and all-row coverage; not model feedback.'}


def evaluate(row, stage):
    if not (stage/row['output_fname']).exists():
        return {'official_success':False,'numeric_audit':{'passed':False,'reason':'output absent'}}
    try:
        result = sab.grade(row, stage)
        result['numeric_audit'] = numeric_audit(row, stage)
        return result
    except (ValueError, KeyError, IndexError, OSError) as exc:
        return {'official_success':False,'numeric_audit':{'passed':False,'error':str(exc)[:500]}}


class RecordedEngine(sab.ServiceEngine):
    def respond(self, messages, temperature, top_p):
        # Refuse to replay an old paid response under a changed prompt.
        call = self.job/'calls'/f'{self.index+1:02d}'
        if (call/'response.json').exists():
            request = sab.read(call/'request.json')
            expected = {'model':'deepseek','messages':messages,'temperature':temperature,
                        'top_p':top_p,'max_tokens':2000}
            assert request == expected, 'cached prompt mismatch'
        return super().respond(messages,temperature,top_p)


def infer(condition_evidence=None, qualification_path=None, protocol_extra=None,
          freeze_only=False, evaluate_attempt=None, task_overrides=None,
          job_filter=None, summarize_when_done=True):
    rows = sab.read(sab.ROOT/'primary/sab-verified-all.json')
    qualification = sab.read(qualification_path or OUT/'qualification.json')
    qualified = {r['instance_id'] for r in qualification['results'] if r.get('official_success')}
    assert set(IDS)<=qualified
    sab.IMAGE = IMAGE
    ready = sab.subprocess.run([str(sab.DOCKER),'image','inspect',IMAGE,'--format','{{.Id}}'],
                              capture_output=True,check=True)
    image_id = ready.stdout.decode().strip()
    arms = list(condition_evidence) if condition_evidence is not None else ['original','interface']
    jobs = [(i,rep,arm) for i in IDS for rep in range(REPEATS) for arm in arms]
    random.Random(20261014).shuffle(jobs)
    evidence = condition_evidence if condition_evidence is not None else {
                45:(sab.ROOT/'execution/semantic-prior-pilot/api-evidence.txt').read_text(),
                35:(OUT/'evidence-35.txt').read_text()}
    protocol = {'task_ids':IDS,'repeats':REPEATS,'job_order':jobs,'arms':arms,
                'model':'deepseek','base_url':sab.BASE,'runtime':IMAGE,'image_id':image_id,
                'agent_sha256':sab.checksum(sab.UPSTREAM/'agent.py'),
                'evidence':evidence,'temperature':.2,'top_p':.95,'completion_tokens':2000,
                'control':'Unmodified upstream get_sys_msg, write_program, step, solve_task; at most ten repair iterations; unchanged-program early stop; executable output stops native loop.',
                'environment':'Frozen isolated Python 3.10 CPU container; dynamic install bypassed identically in both arms. Not a model-only reproduction.',
                'schema_controls':{'45':"DataFrame index named subject stores subject IDs; PSS_01 through PSS_10 are regular columns."},
                'evaluation':'Official unmodified scorer plus retrospective finite/full-row numeric audit per executed attempt. Gold and scorer only mounted after whole trajectory ends; no outcome-based reruns.',
                'primary_estimand':'Difference in time/calls/tokens to first correct output under native stopping, not eventual capability with unlimited repair.',
                'exclusions':{'85':'Reference executes but every skew value differs from verified gold; no target calls.',
                              '37':'Fallback public download failed TLS; no target calls, no dependence on this task for current test.'},
                'limits':['Two tasks and two draws per task/arm are mechanism probes, not benchmark-wide efficacy.',
                          'PSS has already been explored; RRV is a new transfer probe.',
                          'Evidence manually selected from public library definitions; selection cost not measured.',
                          'Exact task parameters or gold values may not be copied into interface evidence.']}
    if protocol_extra:
        protocol.update(protocol_extra)
    frozen = OUT/'protocol.json'
    if frozen.exists():
        assert sab.read(frozen)==json.loads(json.dumps(protocol)), 'frozen protocol differs'
    else:
        sab.write(frozen,protocol)
    if freeze_only:
        print(json.dumps({'protocol_frozen':str(frozen),'jobs':len(jobs)}),flush=True)
        return
    for iid,rep,arm in jobs:
        if job_filter is not None and not job_filter(iid, rep, arm):
            continue
        row = next(r for r in rows if r['instance_id']==iid)
        job = OUT/'jobs'/str(iid)/str(rep)/arm
        sab.setup(job)
        if (job/'result.json').exists():
            continue
        module = sab.upstream_module(row,job)
        agent = module.ScienceAgent.__new__(module.ScienceAgent)
        agent.llm_engine = RecordedEngine(job)
        agent.llm_cost = {'input_cost_per_token':0,'output_cost_per_token':0}
        agent.context_cutoff,agent.use_self_debug,agent.use_knowledge = 28000,True,True
        agent.sys_msg,agent.history = '',[]
        agent.install = lambda out_fname:(False,'')
        task = {k:row[k] for k in ['task_inst','domain_knowledge','dataset_folder_tree','dataset_preview','output_fname']}
        task['dataset_path'] = 'benchmark/datasets/'+sab.folder(row)
        if task_overrides:
            task.update(task_overrides.get(iid, {}))
        if iid==45:
            task['dataset_preview'] += ("\nDataset schema clarification, identical in every condition: the pickled object is a pandas DataFrame. "
                "Subject identifiers are stored in the DataFrame index named 'subject', not a regular 'subject' column. "
                "The ten PSS responses are regular columns PSS_01 through PSS_10.")
        packet = (evidence[arm].get(iid, '') if condition_evidence is not None
                  else evidence[iid] if arm=='interface' else '')
        if packet:
            task['domain_knowledge'] += '\n\n'+packet
        program = 'pred_programs/program.py'
        original_run = module.subprocess.run

        def run_and_snapshot(args, **kwargs):
            process = original_run(args,**kwargs)
            stage = job/'attempts'/f'{agent.llm_engine.index:02d}'
            sab.setup(stage)
            shutil.copyfile(job/program,stage/'program.py')
            if (job/row['output_fname']).exists():
                shutil.copyfile(job/row['output_fname'],stage/row['output_fname'])
            sab.write(stage/'execution.json',{'exit_code':process.returncode,
                      'output_exists':(stage/row['output_fname']).exists()})
            return process

        module.subprocess.run = run_and_snapshot
        before = Path.cwd()
        started = time.monotonic()
        record = {'instance_id':iid,'repeat':rep,'arm':arm}
        try:
            os.chdir(job)
            trajectory = agent.solve_task(task,program)
            trajectory.pop('cost',None)
            sab.write(job/'trajectory.json',trajectory)
        except Exception as exc:
            record['agent_error'] = str(exc)[:1200]
        finally:
            os.chdir(before)
        # Everything below runs only after all feedback-generating calls ended.
        attempt_rows = []
        for path in sorted((job/'attempts').glob('*/execution.json')):
            stage = path.parent
            executed = sab.read(path)
            result = {'call':int(stage.name),**executed}
            if executed['exit_code']==0 and executed['output_exists']:
                result.update((evaluate_attempt or evaluate)(row,stage))
            else:
                result.update({'official_success':False,'numeric_audit':{'passed':False}})
            sab.write(stage/'evaluation.json',result)
            attempt_rows.append(result)
        raw_calls = [sab.read(p) for p in sorted((job/'calls').glob('*/response.json'))]
        correct = [a['call'] for a in attempt_rows if a['official_success'] and a['numeric_audit']['passed']]
        last = attempt_rows[-1] if attempt_rows else {}
        total_tokens = lambda xs:sum(c['usage']['prompt_tokens']+c['usage']['completion_tokens'] for c in xs)
        record.update({'calls':len(raw_calls),'executed_calls':[a['call'] for a in attempt_rows],
                       'execution_success':last.get('exit_code')==0 and last.get('output_exists',False),
                       'official_success':last.get('official_success',False),
                       'numeric_audit':last.get('numeric_audit',{'passed':False}),
                       'correct_within_1_call':any(c<=1 for c in correct),
                       'correct_within_2_calls':any(c<=2 for c in correct),
                       'first_correct_call':min(correct) if correct else None,
                       'tokens_to_first_correct':total_tokens(raw_calls[:min(correct)]) if correct else None,
                       'tokens':total_tokens(raw_calls),
                       'finish_reasons':[c['choices'][0].get('finish_reason') for c in raw_calls],
                       'elapsed_seconds':time.monotonic()-started})
        sab.write(job/'result.json',record)
        print(json.dumps(record),flush=True)
    if summarize_when_done:
        summarize()


def summarize():
    rows = [sab.read(p) for p in sorted(OUT.glob('jobs/*/*/*/result.json'))]
    groups = {}
    for iid in IDS:
        groups[str(iid)] = {}
        arms = sab.read(OUT/'protocol.json')['arms']
        for arm in arms:
            selected = [r for r in rows if r['instance_id']==iid and r['arm']==arm]
            groups[str(iid)][arm] = {'trajectories':len(selected),
                'correct_within_1_call':sum(r['correct_within_1_call'] for r in selected),
                'correct_within_2_calls':sum(r['correct_within_2_calls'] for r in selected),
                'final_correct':sum(r['official_success'] and r['numeric_audit']['passed'] for r in selected),
                'calls':[r['calls'] for r in selected],'tokens':sum(r['tokens'] for r in selected)}
    sab.write(OUT/'summary.json',{'groups':groups,'rows':rows})
    print(json.dumps(groups),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=['infer','summarize'])
    args=parser.parse_args()
    if args.mode=='infer':
        infer()
    else:
        summarize()
