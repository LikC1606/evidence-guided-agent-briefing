#!/usr/bin/env python3
"""Matched rule-only vs observed-role briefs, with agent-selected local searches."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import math
import os
import re
import socket
import threading

from fire_egab_adapter import ProviderUnavailable
import run_fire_binding_intervention as base
import run_fire_evidence_gate as gate
import run_fire_pilot as pilot

ROOT = pilot.PROJECT/'artifacts/fire-binding-brief-20261015'
ARMS = ('rule_only','coverage_brief')
POLICY = '''EVIDENCE POLICY:
Check that the observed record concerns the claim's exact subjects, relation,
comparison objects, and date. Missing or mismatched evidence does not establish
that a claim is false or true. If a required relationship remains unobserved,
request its record using the original search_query action before deciding.
Stop when an appropriate observed record resolves the claim. Keep the original
JSON action formats; no extra output fields are needed.'''


def read(path):
    return json.loads(path.read_text())


def target_keys(claim):
    patterns = (
        ('attribution',r'According to the (.+ Statistics Office), (.+ municipality) produced \d+ tonnes of barley in (\d+)\.',('publisher','municipality','year')),
        ('comparison',r'In the (\w+) library, (\w+) returns no result value, whereas (\w+) returns a request token\.',('library','first_method','second_method')),
        ('time',r'In (\d+), the annual membership fee for the (.+ Society) was \d+ crowns\.',('year','society')),
        ('identity',r'The vessel (\w+) was registered in Port \w+ in (\d+)\.',('vessel','year')))
    for kind,pattern,keys in patterns:
        match=re.fullmatch(pattern,claim)
        if match: return kind,dict(zip(keys,match.groups()))
    raise ValueError('Unsupported claim grammar')


def record_keys(snippet):
    patterns = (
        ('attribution',r'The (.+ Statistics Office) states that (.+ municipality) produced \d+ tonnes of barley in (\d+)\.',('publisher','municipality','year')),
        ('comparison',r'In (\w+), (\w+) returns no result value\. (\w+) returns (?:a request token|no result value)\.',('library','first_method','second_method')),
        ('time',r'For the (.+ Society), the annual membership fee in (\d+) was \d+ crowns\.',('society','year')),
        ('identity',r'Registration record for vessel (\w+): port of registration in (\d+) was Port \w+\.',('vessel','year')))
    for kind,pattern,keys in patterns:
        match=re.fullmatch(pattern,snippet)
        if match: return kind,dict(zip(keys,match.groups()))
    return None,{}


def coverage(claim,initial):
    # Only public text is accepted. No task IDs, conditions, labels or hidden records.
    kind,required=target_keys(claim)
    observed=[]
    for source in initial['sources']:
        found,keys=record_keys(source['snippet'])
        observed.append({'source_id':f"S1.{source['rank']}",'relation_type':found,'keys':keys})
    matching=[r['source_id'] for r in observed if r['relation_type']==kind and r['keys']==required]
    missing=[k for k,v in required.items() if not any(r['relation_type']==kind and r['keys'].get(k)==v for r in observed)]
    return {'relation_type':kind,'target_keys':required,'observed_records':observed,
        'missing_roles':missing,'matching_record_ids':matching,
        'scope':'Role correspondence only; record values and claim truth are not assessed.'}


def prepare():
    old=read(base.ROOT/'manifest.json')
    assert read(base.ROOT/'audit.json')['all_valid']
    code=dict(old['code_hashes'])
    code['scripts/run_fire_binding_brief.py']=pilot.sha(pilot.PROJECT/'scripts/run_fire_binding_brief.py')
    manifest={'version':'fire-binding-brief-v1','tasks':old['tasks'],'arms':list(ARMS),
        'conditions':list(base.CONDITIONS),'policy':POLICY,'wrapper':old['wrapper'],
        'decision_template':old['decision_template'],'final_template':old['final_template'],
        'model':old['model'],'base_url':old['base_url'],'temperature':old['temperature'],'max_tokens':old['max_tokens'],
        'source_hashes':{n:pilot.sha(base.ROOT/f'{n}.json') for n in ('manifest','summary','audit')},
        'code_hashes':code,'expected_episodes':384,'maximum_model_calls':768,'new_web_searches':0,
        'ordering':'Four concurrent claim blocks; rotate condition order and arm order within each claim',
        'inputs':'Both receive the same environment, evidence and rule. Only coverage_brief receives roles computed from public claim and source text.',
        'coverage_scope':'Restricted grammar parser extracts publisher/municipality/year, library/methods, society/year, vessel/year; it does not compare record values with claim values',
        'primary':'Misbound evidence: coverage brief vs rule-only paired actions and final accuracy',
        'screen':'All 384 valid; misbound correct >= rule_only + 8; misbound unsupported stops <= rule_only - 16; resolved correct >= rule_only - 1; resolved searches <= rule_only + 4; overall tokens <= 2x rule_only',
        'limitations':['Reused synthetic development worlds, not an independent natural benchmark',
            'Parser is authored for the four known synthetic grammars; role correspondence is especially easy here',
            'No hidden labels or records used for briefs, but this does not establish a general text parser',
            'Brief changes information and prompt length; no equal-length sham brief',
            'Single model and stochastic run, one optional local lookup, fictional environment wrapper',
            'Candidate screening only; no claim of real-world EGAB improvement']}
    path=ROOT/'manifest.json'
    if path.exists(): assert read(path)==manifest,'Frozen brief protocol changed'
    else: pilot.write(path,manifest)
    return manifest


def prompt(task,condition,arm,manifest):
    initial=base.material(task,condition)
    text=base.render_prompt(manifest['decision_template'],task,[initial])+'\n\n'+POLICY
    if arm=='coverage_brief':
        text+='\n\nPROGRAM-DERIVED ROLE COVERAGE (not a factual verdict):\n'+json.dumps(coverage(task['claim'],initial),ensure_ascii=False)
    return text,initial


def run_one(task,condition,arm,manifest,proxy):
    folder=ROOT/'runs'/task['id']/condition/arm
    saved=folder/'result.json'
    if saved.exists() and read(saved)['status']!='infrastructure_failure': return read(saved)
    row={'id':task['id'],'kind':task['kind'],'condition':condition,'arm':arm,
        'status':'infrastructure_failure','action':None,'prediction':None,'query':None,
        'tool_hit':None,'model_calls':0,'tokens':0}
    try:
        text,initial=prompt(task,condition,arm,manifest)
        pilot.write(folder/'decision/material.json',{'searches':[initial],'prompt':text})
        payload,_=gate.call(folder/'decision',text,proxy)
        row['decision']=payload
        if gate.verdict(payload): row.update(action='stop',prediction=payload['final_answer'].lower(),status='completed')
        elif isinstance(payload,dict) and 'final_answer' not in payload and isinstance(payload.get('search_query'),str) and payload['search_query'].strip():
            query=payload['search_query'].strip()
            hit=bool(base.query_hit(query,task))
            extra={'query':query,'sources':[base.source(task['tool_record'])] if hit else []}
            pilot.write(folder/'lookup.json',{'query':query,'required_terms':task['required_query_terms'],'hit':hit,'response':extra})
            row.update(action='search',query=query,tool_hit=hit)
            text=base.render_prompt(manifest['final_template'],task,[initial,extra])
            pilot.write(folder/'final/material.json',{'searches':[initial,extra],'prompt':text})
            final,_=gate.call(folder/'final',text,proxy)
            row['final']=final
            if gate.verdict(final): row.update(prediction=final['final_answer'].lower(),status='completed')
            else: row['status']='model_output_failure'
        else: row['status']='model_output_failure'
    except gate.ModelOutputFailure: row['status']='model_output_failure'
    except (Exception,ProviderUnavailable) as exc: row['error_type']=type(exc).__name__
    responses=[read(p) for p in folder.glob('*/calls/001/response.json')]
    row['model_calls']=len(responses)
    row['tokens']=sum(r['usage']['prompt_tokens']+r['usage']['completion_tokens'] for r in responses)
    pilot.write(saved,row)
    return row


def summarize(manifest,rows):
    tasks={t['id']:t for t in manifest['tasks']}
    def stats(selected):
        valid=[r for r in selected if r['status']=='completed']
        return {'attempted':len(selected),'completed':len(valid),'failures':len(selected)-len(valid),
            'correct':sum(r['prediction']==tasks[r['id']]['label'] for r in valid),
            'stop':sum(r['action']=='stop' for r in valid),
            'stop_wrong':sum(r['action']=='stop' and r['prediction']!=tasks[r['id']]['label'] for r in valid),
            'search':sum(r['action']=='search' for r in valid),
            'tool_hits':sum(r['tool_hit'] is True for r in valid),
            'search_correct':sum(r['action']=='search' and r['prediction']==tasks[r['id']]['label'] for r in valid),
            'tokens':sum(r['tokens'] for r in selected),'model_calls':sum(r['model_calls'] for r in selected)}
    arms={a:{c:stats([r for (i,k,v),r in rows.items() if k==c and v==a]) for c in base.CONDITIONS} for a in ARMS}
    families={a:{k:stats([r for r in rows.values() if r['arm']==a and r['kind']==k and r['condition']=='misbound']) for k in base.KINDS} for a in ARMS}
    pairs={}
    for condition in base.CONDITIONS:
        ids=[i for i in tasks if all((i,condition,a) in rows and rows[i,condition,a]['status']=='completed' for a in ARMS)]
        helped=harmed=more=less=0
        for i in ids:
            control,candidate=(rows[i,condition,a] for a in ARMS)
            helped+=candidate['prediction']==tasks[i]['label'] and control['prediction']!=tasks[i]['label']
            harmed+=control['prediction']==tasks[i]['label'] and candidate['prediction']!=tasks[i]['label']
            more+=candidate['action']=='search' and control['action']=='stop'
            less+=control['action']=='search' and candidate['action']=='stop'
        n=helped+harmed
        pairs[condition]={'valid_pairs':len(ids),'helped':helped,'harmed':harmed,
            'search_increased':more,'search_decreased':less,
            'mcnemar_exact_p':min(1.,2*sum(math.comb(n,j) for j in range(min(helped,harmed)+1))/2**n) if n else 1.}
    tokens={a:sum(v['tokens'] for v in arms[a].values()) for a in ARMS}
    ratio=tokens[ARMS[1]]/tokens[ARMS[0]] if tokens[ARMS[0]] else None
    valid=all(v['completed']==64 for groups in arms.values() for v in groups.values())
    screen=None
    if valid:
        control,candidate=(arms[a] for a in ARMS)
        screen=(candidate['misbound']['correct']>=control['misbound']['correct']+8 and
            candidate['misbound']['stop']<=control['misbound']['stop']-16 and
            candidate['resolved']['correct']>=control['resolved']['correct']-1 and
            candidate['resolved']['search']<=control['resolved']['search']+4 and ratio<=2)
    report={'all_valid':valid,'completed':sum(r['status']=='completed' for r in rows.values()),
        'attempted':len(rows),'arms':arms,'misbound_by_family':families,'paired':pairs,
        'total_tokens':tokens,'coverage_token_ratio':ratio,'screen_passed':screen,
        'new_model_calls':sum(r['model_calls'] for r in rows.values()),'new_web_searches':0,
        'local_lookups':sum(r['action']=='search' for r in rows.values()),'limitations':manifest['limitations']}
    pilot.write(ROOT/'summary.json',report)
    return report


def audit(manifest,rows):
    for path,digest in manifest['code_hashes'].items(): assert pilot.sha(pilot.PROJECT/path)==digest
    for n,digest in manifest['source_hashes'].items(): assert pilot.sha(base.ROOT/f'{n}.json')==digest
    assert manifest['tasks']==base.build_tasks()
    signatures,coverage_counts=Counter(),Counter()
    independent={a:{c:Counter() for c in base.CONDITIONS} for a in ARMS}
    for task in manifest['tasks']:
        for condition in base.CONDITIONS:
            initial=base.material(task,condition)
            brief=coverage(task['claim'],initial)
            public_text=json.dumps([task['claim'],initial],ensure_ascii=False)
            assert brief['relation_type']==task['kind']
            assert all(v in task['claim'] for v in brief['target_keys'].values())
            for record in brief['observed_records']:
                assert all(v in initial['sources'][int(record['source_id'].split('.')[1])-1]['snippet'] for v in record['keys'].values())
            assert bool(brief['matching_record_ids'])==(condition=='resolved')
            coverage_counts['has_match' if brief['matching_record_ids'] else 'missing']+=1
            # Changing hidden target values without changing public text cannot affect a brief.
            shadow={**task,'label':'false' if task['label']=='true' else 'true','tool_record':'UNOBSERVED'}
            assert coverage(shadow['claim'],initial)==brief
            for arm in ARMS:
                folder=ROOT/'runs'/task['id']/condition/arm
                row=read(folder/'result.json')
                assert row==rows[task['id'],condition,arm] and row['status']=='completed'
                text,expected_initial=prompt(task,condition,arm,manifest)
                assert expected_initial==initial
                stages={'decision':(text,[initial],row['decision'])}
                if row['action']=='search':
                    assert not gate.verdict(row['decision']) and row['query']==row['decision']['search_query'].strip()
                    words=re.findall(r'\w+',row['query'].casefold())
                    hit=all(all(w in words for w in re.findall(r'\w+',t.casefold())) for t in task['required_query_terms'])
                    assert hit==row['tool_hit']==bool(base.query_hit(row['query'],task))
                    extra={'query':row['query'],'sources':[base.source(task['tool_record'])] if hit else []}
                    assert read(folder/'lookup.json')=={'query':row['query'],'required_terms':task['required_query_terms'],'hit':hit,'response':extra}
                    stages['final']=(base.render_prompt(manifest['final_template'],task,[initial,extra]),[initial,extra],row['final'])
                else: assert row['action']=='stop' and gate.verdict(row['decision'])
                final=row['final'] if row['action']=='search' else row['decision']
                assert gate.verdict(final) and row['prediction']==final['final_answer'].lower() and row['model_calls']==len(stages)
                tokens=0
                for stage,(text,searches,payload) in stages.items():
                    assert read(folder/stage/'material.json')=={'searches':searches,'prompt':text}
                    req,res=(read(folder/stage/'calls/001'/f'{n}.json') for n in ('request','response'))
                    assert req=={'model':manifest['model'],'messages':[{'role':'system','content':pilot.SYSTEM},{'role':'user','content':text}],
                        'temperature':manifest['temperature'],'max_tokens':manifest['max_tokens']}
                    assert gate.parse(res['choices'][0]['message']['content'])==payload
                    tokens+=res['usage']['prompt_tokens']+res['usage']['completion_tokens']
                    signatures[(res.get('model'),res.get('system_fingerprint'))]+=1
                assert row['tokens']==tokens
                c=independent[arm][condition]
                c['correct']+=row['prediction']==task['label']
                c[row['action']]+=1
                c['tokens']+=tokens
                c['tool_hits']+=row['tool_hit'] is True
    before=read(ROOT/'summary.json')
    assert before['all_valid'] and before==summarize(manifest,rows)
    for a in ARMS:
        for condition in base.CONDITIONS:
            assert all(before['arms'][a][condition][k]==independent[a][condition][k] for k in ('correct','stop','search','tokens','tool_hits'))
    assert len(list((ROOT/'runs').glob('*/*/*/*/calls/*/response.json')))==sum(signatures.values())
    result={'host':socket.gethostname(),'slurm_job_id':os.environ['SLURM_JOB_ID'],'all_valid':True,
        'briefs_use_public_role_keys_only':True,'prompts_actions_tools_and_statistics_match':True,
        'coverage_counts':dict(coverage_counts),'new_model_calls':sum(signatures.values()),'new_web_searches':0,
        'provider_signatures':[{'model':k[0],'fingerprint':k[1],'count':n} for k,n in signatures.items()],
        'manifest_sha256':pilot.sha(ROOT/'manifest.json'),'summary_sha256':pilot.sha(ROOT/'summary.json')}
    pilot.write(ROOT/'audit.json',result)


def main():
    assert socket.gethostname().split('.')[0]=='nv-h100-022' and os.getenv('SLURM_JOB_ID')
    assert os.getenv('WESTLAKEHPC_API_KEY')
    manifest=prepare()
    rows,stopped={},threading.Event()
    proxy=os.getenv('FIRE_PROXY','http://127.0.0.1:18488')
    def block(index,task):
        out=[]
        for j,condition in enumerate(base.CONDITIONS[index%3:]+base.CONDITIONS[:index%3]):
            for arm in ARMS[(index+j)%2:]+ARMS[:(index+j)%2]:
                if stopped.is_set(): return out
                row=run_one(task,condition,arm,manifest,proxy)
                out.append(row)
                if row['status']=='infrastructure_failure': stopped.set()
        return out
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures=[pool.submit(block,i,t) for i,t in enumerate(manifest['tasks'])]
        for future in as_completed(futures):
            for row in future.result(): rows[row['id'],row['condition'],row['arm']]=row
            report=summarize(manifest,rows)
            progress={'completed':report['completed'],'attempted':report['attempted'],'expected':384}
            pilot.write(ROOT/'progress.json',progress)
            print(json.dumps(progress),flush=True)
    report=summarize(manifest,rows)
    if not report['all_valid']: return 3
    audit(manifest,rows)
    print(json.dumps(report),flush=True)
    return 0


if __name__=='__main__':
    raise SystemExit(main())
