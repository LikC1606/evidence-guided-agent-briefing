#!/usr/bin/env python3
"""Offline audit of the completed author FIRE loop, without new API calls."""
import ast
from collections import Counter
import importlib.util
import json
import os
import re
import socket

import run_fire_evidence_gate as gate
import run_fire_pilot as pilot

SOURCE = pilot.PROJECT/'artifacts/fire-serper-reproduction-20261014'
ROOT = pilot.PROJECT/'artifacts/fire-paper-baseline-audit-20261015'


def read(path):
    return json.loads(path.read_text())


def main():
    assert socket.gethostname().split('.')[0]=='nv-h100-022' and os.environ.get('SLURM_JOB_ID')
    manifest,summary = (read(SOURCE/f'{n}.json') for n in ('manifest','summary'))
    assert manifest['expected']==len(manifest['tasks'])==559
    for name,digest in manifest['source_hashes'].items(): assert pilot.sha(pilot.UPSTREAM/name)==digest
    for name,info in manifest['datasets'].items():
        assert pilot.sha(pilot.UPSTREAM/'datasets'/name/'data.jsonl')==info['sha256']
    utility = pilot.UPSTREAM/'common/utils.py'
    nodes = [n for n in ast.parse(utility.read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='extract_json_from_output']
    namespace = {'json':json,'re':re}
    exec(compile(ast.Module(body=nodes,type_ignores=[]),str(utility),'exec'),namespace)
    parse = namespace['extract_json_from_output']
    path = pilot.UPSTREAM/'eval/fire/query_serper.py'
    spec = importlib.util.spec_from_file_location('fire_offline_serper_audit',path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    parser = module.SerperAPI('offline-parser-only',k=3)
    decision,final = gate.author_templates()
    counters = {n:Counter() for n in ('overall',*manifest['datasets'])}
    signatures,transport_errors = Counter(),[]
    for task in manifest['tasks']:
        folder = SOURCE/'runs'/task['id']
        row = read(folder/'result.json')
        assert all(row[k]==v for k,v in task.items())
        assert row['status']=='completed' and row['prediction'] in ('true','false')
        assert row['correct']==(row['prediction']==task['label'])
        searches = row['searches']['google_searches']
        assert len(searches)==row['search_requests']<=5
        calls = sorted(folder.glob('calls/*/request.json'))
        assert len(calls)==row['model_calls']
        prefix,tokens_in,tokens_out,contents = 0,0,0,[]
        for p in calls:
            req = read(p)
            knowledge = '\n'.join(s['result'] for s in searches[:prefix])
            expected_decision = decision.replace('[STATEMENT]',task['claim']).replace('[KNOWLEDGE]',knowledge or 'N/A').strip(' \n')
            expected_final = final.replace('[STATEMENT]',task['claim']).replace('[KNOWLEDGE]',knowledge).strip(' \n')
            text = req['messages'][1]['content']
            assert text in (expected_decision,expected_final),(task['id'],p.parent.name,'author prompt differs')
            assert req=={'model':manifest['model'],'messages':[{'role':'system','content':pilot.SYSTEM},{'role':'user','content':text}], 'temperature':manifest['parameters']['temperature'],'max_tokens':manifest['parameters']['max_tokens']}
            if not p.with_name('response.json').exists():
                error = read(p.with_name('error.json'))
                transport_errors.append({'id':task['id'],'call':p.parent.name,'error_type':error['type']})
                continue
            res = read(p.with_name('response.json'))
            content = res['choices'][0]['message']['content']
            contents.append(content)
            payload = parse(content)
            if isinstance(payload,dict) and 'final_answer' not in payload and 'search_query' in payload and prefix<len(searches) and payload['search_query']==searches[prefix]['query']:
                prefix += 1
            tokens_in += res['usage']['prompt_tokens']
            tokens_out += res['usage']['completion_tokens']
            signatures[(res.get('model'),res.get('system_fingerprint'))]+=1
        assert prefix==len(searches)
        assert contents[-1]==row['final_answer']['response']
        assert parse(contents[-1])['final_answer'].lower()==row['prediction']==row['final_answer']['answer'].lower()
        assert tokens_in==row['input_tokens'] and tokens_out==row['output_tokens']
        for index,s in enumerate(searches,1):
            http = folder/'http'/f'{index:03d}'
            req = read(http/'request.json')
            assert req['url']=='https://google.serper.dev/search'
            assert req['headers']['X-API-KEY']=='<redacted>'
            assert req['params']=={'q':s['query'],'gl':'us','hl':'en','num':3,'k':3}
            candidates = [http/'response.json',*sorted(http.glob('attempts/*/response.json'))]
            responses = [read(p) for p in candidates if p.exists()]
            raw = json.loads(next(x['body'] for x in responses if 200<=x['status_code']<300))
            assert parser._parse_results(raw)==s['result']
        key = ('tp' if row['prediction']=='true' else 'fn') if task['label']=='true' else ('fp' if row['prediction']=='true' else 'tn')
        for group in ('overall',task['dataset']):
            c = counters[group]
            c[key]+=1
            c['completed']+=1
            c['search_requests']+=len(searches)
            c['model_calls']+=len(calls)
            c['input_tokens']+=tokens_in
            c['output_tokens']+=tokens_out
    metrics = {}
    for name,c in counters.items():
        tp,tn,fp,fn = (c[k] for k in ('tp','tn','fp','fn'))
        ratio = lambda a,b:a/b if b else 0.
        values = {'accuracy_completed':ratio(tp+tn,c['completed']),
            'true_precision':ratio(tp,tp+fp),'true_recall':ratio(tp,tp+fn),'true_f1':ratio(2*tp,2*tp+fp+fn),
            'false_precision':ratio(tn,tn+fn),'false_recall':ratio(tn,tn+fp),'false_f1':ratio(2*tn,2*tn+fp+fn)}
        previous = summary['overall'] if name=='overall' else summary['datasets'][name]
        assert previous['confusion']=={k:c[k] for k in ('tp','tn','fp','fn')}
        assert all(previous[k]==v for k,v in values.items())
        assert all(previous[k]==c[k] for k in ('completed','search_requests','input_tokens','output_tokens'))
        metrics[name] = {**dict(c),**values,'macro_f1':(values['true_f1']+values['false_f1'])/2}
    report = {'host':socket.gethostname(),'slurm_job_id':os.environ['SLURM_JOB_ID'],
        'records_valid':True,'completed':559,'new_model_calls':0,'new_search_requests':0,
        'checks':['Author code and dataset hashes','Original decision and final prompts at each observed search prefix',
            'Model settings and source-local query actions','Original Serper parser replay including answer boxes and knowledge graphs',
            'Final responses, original labels, independent confusion matrices and all saved token totals'],
        'metrics':metrics,
        'provider_signatures':[{'model':k[0],'fingerprint':k[1],'count':v} for k,v in signatures.items()],
        'recorded_transport_failures':transport_errors,
        'manifest_sha256':pilot.sha(SOURCE/'manifest.json'),'summary_sha256':pilot.sha(SOURCE/'summary.json'),
        'audit_code_sha256':pilot.sha(pilot.PROJECT/'scripts/audit_fire_paper_baseline.py'),
        'paper_score_comparable':False,
        'limitations':['Backbone replaced with user-authorized DeepSeek; live search index differs from publication',
            'Offline trace audit does not rerun the author similarity encoder or certify historical infrastructure state',
            'Original test results have already been observed; these are not untouched held-out results',
            'This audits the FIRE method, not all comparison frameworks or all paper ablations']}
    pilot.write(ROOT/'audit.json',report)
    print(json.dumps({'records_valid':True,'completed':559,'new_model_calls':0,'new_search_requests':0,'metrics':metrics}),flush=True)


if __name__=='__main__':
    main()
