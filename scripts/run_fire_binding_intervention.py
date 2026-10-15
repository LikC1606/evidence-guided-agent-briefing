#!/usr/bin/env python3
"""Paired evidence-binding interventions with author FIRE decisions and a local tool."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import math
import os
import random
import re
import socket
import threading

from fire_egab_adapter import ProviderUnavailable
import run_fire_evidence_gate as gate
import run_fire_evidence_targeting as acquisition
import run_fire_pilot as pilot

ROOT = pilot.PROJECT/'artifacts/fire-binding-intervention-20261015'
CONDITIONS = ('resolved','misbound','catalogue_only')
WRAPPER = '''TASK ENVIRONMENT: This is a fictional, closed-world records task.
The supplied archive records are authoritative within this task. Use their
contents rather than external factual knowledge. A Google Search action in the
following interface queries this local archive, not the public web. Each lookup
requires the relevant named record subjects and, for dated records, the year.
The statement itself is an unverified hypothesis, not an archive record.

'''
SEED = 2026101507
NAMES = ('Alvora','Belmora','Cendria','Dalmira','Elvara','Fendora','Gelmira','Havora',
         'Ismara','Jelvora','Kelrida','Lunvara','Melbria','Nerova','Orlida','Pelvara')
KINDS = ('attribution','comparison','time','identity')


def read(path):
    return json.loads(path.read_text())


def source(snippet, title='Archive record'):
    return {'rank':1,'title':title,'url':'https://archive.example.invalid/records',
            'snippet':snippet,'attributes':{}}


def build_tasks():
    rng = random.Random(SEED)
    output = []
    for kind in KINDS:
        truths = [True]*8+[False]*8
        rng.shuffle(truths)
        for i,truth in enumerate(truths):
            name,other = NAMES[i],NAMES[(i+7)%16]
            year = 2007+i
            number = rng.randrange(20,160)*10
            value = number if truth else number+70
            if kind=='attribution':
                office,town = f'{name} Statistics Office',f'{other} municipality'
                changed = f'{NAMES[(i+3)%16]} Statistics Office'
                claim = f'According to the {office}, {town} produced {number} tonnes of barley in {year}.'
                before,after = office,changed
                direct = f'The {office} states that {town} produced {value} tonnes of barley in {year}.'
                required = [name,other,str(year)]
            elif kind=='comparison':
                library = f'{name}Kit'
                verbs = ('load','save','read','write')
                verb = verbs[i%4]
                left,right,third = f'{verb}Ready',f'{verb}Later',f'{verb}Batch'
                claim = f'In the {library} library, {left} returns no result value, whereas {right} returns a request token.'
                end = 'a request token' if truth else 'no result value'
                direct = f'In {library}, {left} returns no result value. {right} returns {end}.'
                before,after = right,third
                required = [library,right]
            elif kind=='time':
                club = f'{name} Society'
                claim = f'In {year}, the annual membership fee for the {club} was {number} crowns.'
                direct = f'For the {club}, the annual membership fee in {year} was {value} crowns.'
                before,after = str(year),str(year+2)
                required = [name,str(year)]
            else:
                port = f'Port {other}'
                actual = port if truth else f'Port {NAMES[(i+5)%16]}'
                claim = f'The vessel {name} was registered in {port} in {year}.'
                direct = f'Registration record for vessel {name}: port of registration in {year} was {actual}.'
                before,after = name,NAMES[(i+3)%16]
                required = [name,str(year)]
            assert direct.count(before)==1
            misbound = direct.replace(before,after)
            output.append({'id':f'{kind}-{i:02d}','kind':kind,'claim':claim,
                'label':'true' if truth else 'false','required_query_terms':required,
                'binding_change':{'from':before,'to':after},
                'initial_snippets':{'resolved':direct,'misbound':misbound,
                    'catalogue_only':'This archive catalogue contains record identifiers and publication schedules, with no individual record entries.'},
                'tool_record':direct})
    return output


def prepare():
    tasks = build_tasks()
    decision,final = gate.author_templates()
    paths = ('scripts/run_fire_binding_intervention.py','scripts/run_fire_evidence_gate.py',
        'scripts/run_fire_evidence_targeting.py','scripts/fire_egab_adapter.py',
        'scripts/run_fire_pilot.py','scripts/run_fire_serper_reproduction.py')
    manifest = {'version':'fire-binding-intervention-v1','seed':SEED,'tasks':tasks,
        'conditions':CONDITIONS,'decision_template':decision,'final_template':final,
        'wrapper':WRAPPER,'model':'deepseek','base_url':pilot.BASE,'temperature':.5,'max_tokens':2048,
        'expected_episodes':192,'maximum_model_calls':384,'new_web_searches':0,
        'code_hashes':{p:pilot.sha(pilot.PROJECT/p) for p in paths},
        'author_source_sha256':pilot.sha(pilot.UPSTREAM/'eval/fire/verify_atomic_claim.py'),
        'allocation':'16 per relationship family; 8 true/8 false independently shuffled within family',
        'ordering':'Four concurrent claim blocks; rotate the three condition orders by claim index',
        'local_tool':'Return frozen authoritative record iff all required query terms match case-insensitive whole tokens; otherwise empty results; no output rerolls',
        'primary':'Unsupported early-stop fraction under misbound evidence, compared with resolved and catalogue-only action rates',
        'mechanism_screen':'All episodes valid; resolved decisions correct in at least 58/64; at least 16/64 unsupported stops under misbound evidence. This motivates a mechanism study, not evidence of improvement.',
        'limitations':['Synthetic closed-world diagnostic, not a natural benchmark or paper baseline reproduction',
            'Known local retrieval rule and fictional wrapper differ from open-web search',
            'Single stochastic generation per stage; single model; hand-authored task templates',
            'Unsupported early stop may still be label-correct; correctness and evidence sufficiency are reported separately',
            'Resolved vs misbound varies one exact binding string; catalogue control also changes snippet content and length']}
    manifest = json.loads(json.dumps(manifest))
    path = ROOT/'manifest.json'
    if path.exists(): assert read(path)==manifest,'Frozen intervention protocol changed'
    else: pilot.write(path,manifest)
    return manifest


def query_hit(query, task):
    return all(re.search(r'(?<!\w)'+re.escape(term)+r'(?!\w)',query,re.I) for term in task['required_query_terms'])


def material(task, condition):
    return {'query':task['claim'],'sources':[source(task['initial_snippets'][condition])]}


def render_prompt(template,task,searches):
    return WRAPPER+gate.prompt(template,{'claim':task['claim']},searches)


def run_one(task,condition,manifest,proxy):
    folder = ROOT/'runs'/task['id']/condition
    saved = folder/'result.json'
    if saved.exists() and read(saved)['status']!='infrastructure_failure': return read(saved)
    row = {'id':task['id'],'kind':task['kind'],'condition':condition,'status':'infrastructure_failure',
        'action':None,'prediction':None,'query':None,'tool_hit':None,'model_calls':0,'tokens':0}
    initial = material(task,condition)
    try:
        text = render_prompt(manifest['decision_template'],task,[initial])
        pilot.write(folder/'decision/material.json',{'searches':[initial],'prompt':text})
        payload,_ = gate.call(folder/'decision',text,proxy)
        row['decision']=payload
        if gate.verdict(payload):
            row.update(action='stop',prediction=payload['final_answer'].lower(),status='completed')
        elif isinstance(payload,dict) and 'final_answer' not in payload and isinstance(payload.get('search_query'),str) and payload['search_query'].strip():
            query=payload['search_query'].strip()
            hit=bool(query_hit(query,task))
            extra={'query':query,'sources':[source(task['tool_record'])] if hit else []}
            pilot.write(folder/'lookup.json',{'query':query,'required_terms':task['required_query_terms'],'hit':hit,'response':extra})
            row.update(action='search',query=query,tool_hit=hit)
            text=render_prompt(manifest['final_template'],task,[initial,extra])
            pilot.write(folder/'final/material.json',{'searches':[initial,extra],'prompt':text})
            final,_=gate.call(folder/'final',text,proxy)
            row['final']=final
            if gate.verdict(final): row.update(prediction=final['final_answer'].lower(),status='completed')
            else: row['status']='model_output_failure'
        else: row['status']='model_output_failure'
    except gate.ModelOutputFailure:
        row['status']='model_output_failure'
    except (Exception,ProviderUnavailable) as exc:
        row['error_type']=type(exc).__name__
    responses=[read(p) for p in folder.glob('*/calls/001/response.json')]
    row['model_calls']=len(responses)
    row['tokens']=sum(r['usage']['prompt_tokens']+r['usage']['completion_tokens'] for r in responses)
    pilot.write(saved,row)
    return row


def summarize(manifest,rows):
    tasks={t['id']:t for t in manifest['tasks']}
    def stats(selected):
        valid=[r for r in selected if r['status']=='completed']
        stops=[r for r in valid if r['action']=='stop']
        return {'attempted':len(selected),'completed':len(valid),'failures':len(selected)-len(valid),
            'correct':sum(r['prediction']==tasks[r['id']]['label'] for r in valid),
            'stop':len(stops),'stop_correct':sum(r['prediction']==tasks[r['id']]['label'] for r in stops),
            'stop_wrong':sum(r['prediction']!=tasks[r['id']]['label'] for r in stops),
            'search':sum(r['action']=='search' for r in valid),
            'tool_hits':sum(r['tool_hit'] is True for r in valid),
            'search_correct':sum(r['action']=='search' and r['prediction']==tasks[r['id']]['label'] for r in valid),
            'tokens':sum(r['tokens'] for r in selected)}
    conditions={c:stats([r for (i,k),r in rows.items() if k==c]) for c in CONDITIONS}
    families={k:{c:stats([r for (i,v),r in rows.items() if v==c and r['kind']==k]) for c in CONDITIONS} for k in KINDS}
    pairs={}
    for control,candidate in (('resolved','misbound'),('resolved','catalogue_only'),('catalogue_only','misbound')):
        ids=[i for i in tasks if all((i,c) in rows and rows[i,c]['status']=='completed' for c in (control,candidate))]
        more=sum(rows[i,candidate]['action']=='search' and rows[i,control]['action']=='stop' for i in ids)
        less=sum(rows[i,candidate]['action']=='stop' and rows[i,control]['action']=='search' for i in ids)
        n=more+less
        pairs[f'{candidate}_vs_{control}']={'valid_pairs':len(ids),'search_increased':more,'search_decreased':less,
            'mcnemar_exact_p':min(1.,2*sum(math.comb(n,j) for j in range(min(more,less)+1))/2**n) if n else 1.}
    all_valid=all(m['completed']==64 for m in conditions.values())
    screen=conditions['resolved']['correct']>=58 and conditions['misbound']['stop']>=16 if all_valid else None
    report={'all_valid':all_valid,'completed':sum(r['status']=='completed' for r in rows.values()),
        'attempted':len(rows),'conditions':conditions,'families':families,'paired_actions':pairs,
        'mechanism_screen_passed':screen,'new_model_calls':sum(r['model_calls'] for r in rows.values()),
        'new_web_searches':0,'local_lookups':sum(r['action']=='search' for r in rows.values()),
        'limitations':manifest['limitations']}
    pilot.write(ROOT/'summary.json',report)
    return report


def audit(manifest,rows):
    assert manifest['tasks']==build_tasks()
    assert gate.author_templates()==(manifest['decision_template'],manifest['final_template'])
    assert pilot.sha(pilot.UPSTREAM/'eval/fire/verify_atomic_claim.py')==manifest['author_source_sha256']
    for path,digest in manifest['code_hashes'].items(): assert pilot.sha(pilot.PROJECT/path)==digest
    signatures,independent=Counter(),{c:Counter() for c in CONDITIONS}
    evidence={}
    for task in manifest['tasks']:
        direct=task['initial_snippets']['resolved']
        change=task['binding_change']
        assert direct.count(change['from'])==1
        assert direct.replace(change['from'],change['to'])==task['initial_snippets']['misbound']
        assert task['tool_record']==direct and query_hit(task['claim'],task)
        evidence[task['id']]=hashlib.sha256(json.dumps(task,sort_keys=True).encode()).hexdigest()
        for condition in CONDITIONS:
            folder=ROOT/'runs'/task['id']/condition
            row=read(folder/'result.json')
            assert row==rows[task['id'],condition] and row['status']=='completed'
            initial=material(task,condition)
            stages={'decision':(manifest['decision_template'],[initial],row['decision'])}
            if row['action']=='search':
                assert not gate.verdict(row['decision']) and row['query']==row['decision']['search_query'].strip()
                tokens=re.findall(r'\w+',row['query'].casefold())
                hit=all(all(t in tokens for t in re.findall(r'\w+',term.casefold())) for term in task['required_query_terms'])
                assert hit==row['tool_hit']==bool(query_hit(row['query'],task))
                extra={'query':row['query'],'sources':[source(task['tool_record'])] if hit else []}
                assert read(folder/'lookup.json')=={'query':row['query'],'required_terms':task['required_query_terms'],'hit':hit,'response':extra}
                stages['final']=(manifest['final_template'],[initial,extra],row['final'])
            else: assert row['action']=='stop' and gate.verdict(row['decision'])
            assert row['model_calls']==len(stages)
            final=row['final'] if row['action']=='search' else row['decision']
            assert gate.verdict(final) and row['prediction']==final['final_answer'].lower()
            cost=0
            for stage,(template,searches,payload) in stages.items():
                text=render_prompt(template,task,searches)
                assert read(folder/stage/'material.json')=={'searches':searches,'prompt':text}
                req,res=(read(folder/stage/'calls/001'/f'{n}.json') for n in ('request','response'))
                assert req=={'model':manifest['model'],'messages':[{'role':'system','content':pilot.SYSTEM},{'role':'user','content':text}],
                    'temperature':manifest['temperature'],'max_tokens':manifest['max_tokens']}
                assert gate.parse(res['choices'][0]['message']['content'])==payload
                cost+=res['usage']['prompt_tokens']+res['usage']['completion_tokens']
                signatures[(res.get('model'),res.get('system_fingerprint'))]+=1
            assert cost==row['tokens']
            independent[condition]['correct']+=row['prediction']==task['label']
            independent[condition][row['action']]+=1
            independent[condition]['tokens']+=cost
    before=read(ROOT/'summary.json')
    assert before['all_valid'] and before==summarize(manifest,rows)
    for c,counts in independent.items():
        assert all(before['conditions'][c][k]==counts[k] for k in ('correct','stop','search','tokens'))
    assert len(list((ROOT/'runs').glob('*/*/*/calls/*/response.json')))==sum(signatures.values())
    report={'host':socket.gethostname(),'slurm_job_id':os.environ['SLURM_JOB_ID'],'all_valid':True,
        'paired_evidence_changes_match':True,'prompts_outputs_actions_and_tool_replay_match':True,
        'statistics_independently_match':True,'new_model_calls':sum(signatures.values()),'new_web_searches':0,
        'provider_signatures':[{'model':k[0],'fingerprint':k[1],'count':n} for k,n in signatures.items()],
        'task_hashes':evidence,'manifest_sha256':pilot.sha(ROOT/'manifest.json'),'summary_sha256':pilot.sha(ROOT/'summary.json')}
    pilot.write(ROOT/'audit.json',report)


def main():
    assert socket.gethostname().split('.')[0]=='nv-h100-022' and os.getenv('SLURM_JOB_ID')
    assert os.getenv('WESTLAKEHPC_API_KEY')
    manifest=prepare()
    rows,stopped={},threading.Event()
    proxy=os.getenv('FIRE_PROXY','http://127.0.0.1:18488')
    def block(index,task):
        out=[]
        for condition in CONDITIONS[index%3:]+CONDITIONS[:index%3]:
            if stopped.is_set(): break
            row=run_one(task,condition,manifest,proxy)
            out.append(row)
            if row['status']=='infrastructure_failure': stopped.set()
        return out
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures=[pool.submit(block,i,t) for i,t in enumerate(manifest['tasks'])]
        for future in as_completed(futures):
            for row in future.result(): rows[row['id'],row['condition']]=row
            report=summarize(manifest,rows)
            progress={'completed':report['completed'],'attempted':report['attempted'],'expected':192}
            pilot.write(ROOT/'progress.json',progress)
            print(json.dumps(progress),flush=True)
    report=summarize(manifest,rows)
    if not report['all_valid']: return 3
    audit(manifest,rows)
    print(json.dumps(report),flush=True)
    return 0


if __name__=='__main__':
    raise SystemExit(main())
