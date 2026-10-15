#!/usr/bin/env python3
"""Original FIRE loop with a source-indexed, document-only EGAB candidate."""
import contextvars
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import dataclasses
import json
import math
import os
import random
import socket
import threading
import types

from fire_egab_adapter import EvidenceModel, ProviderUnavailable
import run_fire_pilot as pilot
import run_fire_serper_reproduction as serper

ROOT = pilot.PROJECT/'artifacts/fire-source-cards-20261015'
PRIOR = pilot.PROJECT/'artifacts/fire-egab-development-20261014'
ARMS = ('fire','prose','egab')
SEED = 2026101508
TRANSPORT = contextvars.ContextVar('fire_source_card_transport')
NOTE = ('Source context is advisory. Titles, domains, dates and matching words do not '
        'establish truth. Use the original KNOWLEDGE and applicable passages, including '
        'counterevidence. Missing support is not refutation. All original final_answer '
        'and search_query actions remain legal; no additional output fields are needed.')


def read(path):
    return json.loads(path.read_text())


class ScopedRequests:
    def post(self,*args,**kwargs):
        return TRANSPORT.get().post(*args,**kwargs)


def prepare():
    baseline = read(pilot.PROJECT/'artifacts/fire-serper-reproduction-20261014/manifest.json')
    excluded,previous = set(),{}
    for name in ('fire-egab-development-20261014','fire-egab-development-v2-20261014','fire-evidence-targeting-20261015'):
        p = pilot.PROJECT/'artifacts'/name/'manifest.json'
        previous[name] = pilot.sha(p)
        excluded.update(t['row_index'] for t in read(p)['tasks'])
    assert len(excluded)==240
    data = pilot.UPSTREAM/'datasets/factcheckbench/data.jsonl'
    rows = [json.loads(line) for line in data.read_text().splitlines() if line.strip()]
    assert len(rows)==631
    selected = sorted(random.Random(SEED).sample([i for i in range(631) if i not in excluded],80))
    tasks = [{'id':f'factcheckbench-{i:04d}','row_index':i,'dataset':'factcheckbench',
              'claim':rows[i]['claim'],'label':str(rows[i]['label']).lower()} for i in selected]
    bundle = read(PRIOR/'prior_cards.json')
    card = next(c for c in bundle['cards'] if c['card_id']=='identity')
    source = next(s for s in bundle['sources'] if s['source_id']=='fever')
    snapshot = PRIOR/source['snapshot_path']
    assert 'sha256:'+pilot.sha(snapshot)==source['snapshot_hash']
    assert all(s in snapshot.read_text() for s in card['provenance']['source_spans'])
    # One frozen prior; task evidence is indexed later, without semantic status proposals.
    bundle = {**bundle,'task_id':'fire-source-cards-development','prior_version':'source-index-v1',
              'cards':[card],'sources':[source]}
    compact = {'role':card['role'],'claim':card['claim'],'rival':card['rival'],
        'test':card['test']['design'],'applies_when':card['applicability'][0],
        'falsified_by':card['falsification'][0],'leave_unresolved_when':card['abstain_if'][0],
        'source':'FEVER, N18-1074; transfer to this agent is unverified'}
    files = ('scripts/run_fire_source_cards.py','scripts/fire_egab_adapter.py',
             'scripts/run_fire_pilot.py','scripts/run_fire_serper_reproduction.py')
    m = {'version':'fire-source-cards-v1','seed':SEED,'tasks':tasks,'arms':list(ARMS),
        'expected_episodes':240,'excluded_indices':sorted(excluded),'previous_manifest_hashes':previous,
        'dataset_sha256':pilot.sha(data),'prior':compact,'prior_bundle':bundle,
        'prior_input_sha256':pilot.sha(PRIOR/'prior_cards.json'),'prior_snapshot_sha256':pilot.sha(snapshot),
        'parameters':baseline['parameters'],'model':'deepseek','base_url':pilot.BASE,
        'author_source_hashes':baseline['source_hashes'],
        'code_hashes':{p:pilot.sha(pilot.PROJECT/p) for p in files},
        'intervention':'After the first actual retrieval only: same frozen identity prior and raw source metadata in prose vs structured cards; no model state or action rewriting',
        'source_fields':'All top-three organic records plus answer box and knowledge graph when present; title <=160, URL <=300, date <=80, exact raw passage prefix <=240 characters',
        'loop':'Unmodified author verify_atomic_claim and action/final functions; original Serper parser and similarity stopping; two CPU device substitutions only',
        'ordering':'Two concurrent claim blocks; rotate all three arm orders by index',
        'searches':'Original live Serper per arm; no fixed initial search, extra calls, rerolls or forced actions',
        'screen':'All 240 complete; EGAB-FIRE MacroF1 >=.03 and accuracy >=-.01; EGAB-prose MacroF1 >0; EGAB total tokens <=2.5x FIRE',
        'limitations':['Development sample excluding the three named earlier batches; no claim of an untouched publication test',
            'One stochastic run on one service; contemporaneous searches may differ between arms',
            'Adds source context to native FIRE; prose control receives the same information and prior',
            'This is a source-indexed document-only EGAB candidate, not the earlier self-reported belief-state method',
            'Source context and exact quotes establish provenance, not truth or semantic applicability',
            'Prior is inherited from a source-grounded but unreviewed bundle; transfer remains unverified',
            'No semantic state updater or external judge; no causal isolation of all card components',
            'Original labels retained; no exclusion of ambiguous claims or failed outputs']}
    p = ROOT/'manifest.json'
    if p.exists(): assert read(p)==m,'Frozen source-card protocol changed'
    else:
        pilot.write(ROOT/'prior_cards.json',bundle)
        pilot.write(p,m)
    return m


def source_records(raw,search_id,query):
    records = []
    def append(kind,rank,item,passage):
        def text(value,limit):
            return value[:limit] if isinstance(value,str) else ''
        records.append({'id':f'{search_id}.{kind}{rank}','search_id':search_id,'query':query,
            'kind':kind,'rank':rank,'title':text(item.get('title'),160),
            'url':text(item.get('link') or item.get('url') or item.get('website'),300),
            'date':text(item.get('date'),80),'quote':text(passage,240)})
    box = raw.get('answerBox')
    if isinstance(box,dict):
        append('A',1,box,next((box[k] for k in ('snippet','answer','snippetHighlighted') if isinstance(box.get(k),str)),''))
    graph = raw.get('knowledgeGraph')
    if isinstance(graph,dict): append('K',1,graph,graph.get('description',''))
    for rank,item in enumerate(raw.get('organic',[])[:3],1):
        append('O',rank,item,item.get('snippet',''))
    return records


def supplement(arm,prior,records):
    if arm=='egab':
        return NOTE+'\nMETHOD PRIOR CARD:\n'+json.dumps(prior,ensure_ascii=False)+'\nOBSERVED SOURCE CARDS:\n'+json.dumps(records,ensure_ascii=False)
    sentences = [NOTE,'METHOD PRIOR: '+ ' '.join(f'{k}: {v}.' for k,v in prior.items()),'OBSERVED SOURCE CONTEXT:']
    for r in records:
        sentences.append(f"Record {r['id']} belongs to search {r['search_id']} for query {json.dumps(r['query'],ensure_ascii=False)}. "
            f"It has kind {r['kind']} and rank {r['rank']}. Its title is {json.dumps(r['title'],ensure_ascii=False)}, "
            f"URL is {json.dumps(r['url'],ensure_ascii=False)}, and date is {json.dumps(r['date'],ensure_ascii=False)}. "
            f"Its recorded passage is {json.dumps(r['quote'],ensure_ascii=False)}.")
    return '\n'.join(sentences)


class SourceModel(EvidenceModel):
    def __init__(self,folder,variant,prior,history,proxy,parse):
        super().__init__(folder,'fire','',[],history,proxy,parse)
        self.variant,self.prior = variant,prior

    def render_prompt(self,prompt):
        records = [r for s in self.history for r in s['records']]
        active = self.variant!='fire' and bool(self.history)
        text = prompt+'\n\n'+supplement(self.variant,self.prior,records) if active else prompt
        pilot.write(self.folder/'contexts'/f'{self.index+1:03d}.json',
            {'original_prompt':prompt,'variant':self.variant,'active':active,
             'searches_observed':len(self.history),'records':records if active else []})
        return text


def raw_response(folder,index):
    http = folder/'http'/f'{index:03d}'
    paths = [http/'response.json',*sorted(http.glob('attempts/*/response.json'))]
    for p in paths:
        if p.exists():
            r = read(p)
            if 200<=r['status_code']<300:return json.loads(r['body'])
    raise RuntimeError('No successful recorded search')


def run_one(task,arm,core,manifest,proxy):
    folder = ROOT/'runs'/arm/task['id']
    saved = folder/'result.json'
    if saved.exists() and read(saved)['status']!='infrastructure_failure':return read(saved)
    history = []
    model = SourceModel(folder,arm,manifest['prior'],history,proxy,core.utils.extract_json_from_output)
    transport = serper.RecordedTransport(folder,proxy)
    token = TRANSPORT.set(transport)
    local = types.ModuleType('source_cards_'+arm+'_'+task['id'])
    local.__dict__.update(core.__dict__)
    def observed_search(query,**kwargs):
        knowledge = core.call_search(query,**kwargs)
        search_id = f'S{len(history)+1}'
        history.append({'search_id':search_id,'query':query,'knowledge':knowledge,
            'records':source_records(raw_response(folder,transport.index),search_id,query)})
        pilot.write(folder/'public_searches.json',history)
        return knowledge
    local.call_search = observed_search
    for name in ('final_answer_or_next_search','must_get_final_answer','verify_atomic_claim'):
        f = getattr(core,name)
        cloned = types.FunctionType(f.__code__,local.__dict__,f.__name__,f.__defaults__,f.__closure__)
        cloned.__kwdefaults__ = f.__kwdefaults__
        setattr(local,name,cloned)
    row = {**task,'arm':arm,'status':'infrastructure_failure','prediction':None,'correct':None}
    try:
        answer,searches,_ = local.verify_atomic_claim(task['claim'],model)
        row['searches']=searches
        if answer is not None and str(answer.answer).lower() in ('true','false'):
            row.update(status='completed',prediction=str(answer.answer).lower(),
                correct=str(answer.answer).lower()==task['label'],final_answer=dataclasses.asdict(answer))
        else: row['status']='model_output_failure'
    except (Exception,ProviderUnavailable,serper.SearchUnavailable) as exc:row['error_type']=type(exc).__name__
    finally:
        TRANSPORT.reset(token)
        model.client.close()
        transport.session.close()
    responses = [read(p) for p in folder.glob('calls/*/response.json')]
    row.update(model_calls=len(responses),search_requests=transport.index,
        input_tokens=sum(r['usage']['prompt_tokens'] for r in responses),
        output_tokens=sum(r['usage']['completion_tokens'] for r in responses))
    pilot.write(saved,row)
    return row


def metrics(rows):
    valid = [r for r in rows if r['status']=='completed']
    c = Counter()
    for r in valid:
        c[('tp' if r['prediction']=='true' else 'fn') if r['label']=='true' else ('fp' if r['prediction']=='true' else 'tn')]+=1
    ratio = lambda a,b:a/b if b else 0.
    tp,tn,fp,fn = (c[k] for k in ('tp','tn','fp','fn'))
    p,n = ratio(2*tp,2*tp+fp+fn),ratio(2*tn,2*tn+fp+fn)
    return {'attempted':len(rows),'completed':len(valid),'failures':len(rows)-len(valid),
        'correct':tp+tn,'accuracy':ratio(tp+tn,len(valid)),'macro_f1':(p+n)/2,
        'true_precision':ratio(tp,tp+fp),'true_recall':ratio(tp,tp+fn),'true_f1':p,
        'false_precision':ratio(tn,tn+fn),'false_recall':ratio(tn,tn+fp),'false_f1':n,
        'confusion':{k:c[k] for k in ('tp','tn','fp','fn')},
        'search_requests':sum(r['search_requests'] for r in rows),
        'zero_search':sum(r['search_requests']==0 for r in valid),
        'model_calls':sum(r['model_calls'] for r in rows),
        'tokens':sum(r['input_tokens']+r['output_tokens'] for r in rows)}


def summarize(manifest,results):
    stats = {a:metrics(list(results[a].values())) for a in ARMS}
    paired = {}
    for control in ('fire','prose'):
        ids = [i for i in results['egab'].keys() & results[control].keys() if all(results[a][i]['status']=='completed' for a in ('egab',control))]
        helped = sum(results['egab'][i]['correct'] and not results[control][i]['correct'] for i in ids)
        harmed = sum(results[control][i]['correct'] and not results['egab'][i]['correct'] for i in ids)
        n = helped+harmed
        paired[control] = {'pairs':len(ids),'helped':helped,'harmed':harmed,
            'accuracy_difference':(helped-harmed)/len(ids) if ids else None,
            'macro_f1_difference':metrics([results['egab'][i] for i in ids])['macro_f1']-metrics([results[control][i] for i in ids])['macro_f1'],
            'mcnemar_exact_p':min(1.,2*sum(math.comb(n,j) for j in range(min(helped,harmed)+1))/2**n) if n else 1.}
    complete = all(s['completed']==80 for s in stats.values())
    ratio = stats['egab']['tokens']/stats['fire']['tokens'] if stats['fire']['tokens'] else None
    screen = paired['fire']['macro_f1_difference']>=.03 and paired['fire']['accuracy_difference']>=-.01 and paired['prose']['macro_f1_difference']>0 and ratio<=2.5 if complete else None
    if complete:
        for control in ('fire','prose'):
            rng = random.Random(SEED)
            ids = [t['id'] for t in manifest['tasks']]
            differences = []
            for _ in range(2000):
                draw = rng.choices(ids,k=80)
                differences.append(metrics([results['egab'][i] for i in draw])['macro_f1']-metrics([results[control][i] for i in draw])['macro_f1'])
            differences.sort()
            paired[control]['macro_f1_bootstrap_95_percentile']=[differences[50],differences[1949]]
    report = {'all_valid':complete,'completed':sum(s['completed'] for s in stats.values()),
        'attempted':sum(s['attempted'] for s in stats.values()),'arms':stats,'paired':paired,
        'egab_token_ratio':ratio,'screen_passed':screen,'limitations':manifest['limitations']}
    pilot.write(ROOT/'summary.json',report)
    return report


def audit(manifest,results,core):
    for p,d in manifest['code_hashes'].items():assert pilot.sha(pilot.PROJECT/p)==d
    for p,d in manifest['author_source_hashes'].items():assert pilot.sha(pilot.UPSTREAM/p)==d
    assert pilot.sha(PRIOR/'prior_cards.json')==manifest['prior_input_sha256']
    snapshot = PRIOR/manifest['prior_bundle']['sources'][0]['snapshot_path']
    assert pilot.sha(snapshot)==manifest['prior_snapshot_sha256']
    assert read(ROOT/'prior_cards.json')==manifest['prior_bundle']
    signatures = Counter()
    for task in manifest['tasks']:
        for arm in ARMS:
            folder = ROOT/'runs'/arm/task['id']
            row = results[arm][task['id']]
            assert row==read(folder/'result.json') and row['status']=='completed'
            assert all(row[k]==v for k,v in task.items())
            searches = row['searches']['google_searches']
            history = []
            assert len(searches)==row['search_requests']<=5
            for j,s in enumerate(searches,1):
                req = read(folder/'http'/f'{j:03d}'/'request.json')
                assert req['headers']['X-API-KEY']=='<redacted>' and req['params']=={'q':s['query'],'gl':'us','hl':'en','num':3,'k':3}
                raw = raw_response(folder,j)
                assert core.query_serper.SerperAPI('offline',k=3)._parse_results(raw)==s['result']
                history.append({'search_id':f'S{j}','query':s['query'],'knowledge':s['result'],
                    'records':source_records(raw,f'S{j}',s['query'])})
            if history:assert read(folder/'public_searches.json')==history
            prefix,usage,count,last = 0,0,0,None
            for p in sorted(folder.glob('calls/*/response.json')):
                req,res = read(p.with_name('request.json')),read(p)
                context = read(folder/'contexts'/f'{p.parent.name}.json')
                knowledge = '\n'.join(s['result'] for s in searches[:prefix])
                expected = [t.replace('[STATEMENT]',task['claim']).replace('[KNOWLEDGE]',knowledge or ('N/A' if i==0 else '')).strip(' \n') for i,t in enumerate((core._FINAL_ANSWER_OR_NEXT_SEARCH_FORMAT,core._MUST_HAVE_FINAL_ANSWER_FORMAT))]
                assert context['original_prompt'] in expected and context['variant']==arm and context['searches_observed']==prefix
                active = arm!='fire' and prefix>0
                records = [r for h in history[:prefix] for r in h['records']] if active else []
                assert context['active']==active and context['records']==records
                text = context['original_prompt']+'\n\n'+supplement(arm,manifest['prior'],records) if active else context['original_prompt']
                assert req=={'model':manifest['model'],'messages':[{'role':'system','content':pilot.SYSTEM},{'role':'user','content':text}], 'temperature':.5,'max_tokens':2048}
                payload = core.utils.extract_json_from_output(res['choices'][0]['message']['content'])
                if isinstance(payload,dict) and 'final_answer' not in payload and 'search_query' in payload and prefix<len(searches) and payload['search_query']==searches[prefix]['query']:prefix+=1
                last = res['choices'][0]['message']['content']
                signatures[(res.get('model'),res.get('system_fingerprint'))]+=1
                usage+=res['usage']['prompt_tokens']+res['usage']['completion_tokens']
                count+=1
            assert prefix==len(searches) and count==row['model_calls'] and usage==row['input_tokens']+row['output_tokens']
            assert last==row['final_answer']['response'] and row['correct']==(row['prediction']==task['label'])
            assert core.utils.extract_json_from_output(last)['final_answer'].lower()==row['prediction']
    before = read(ROOT/'summary.json')
    assert before==summarize(manifest,results)
    assert sum(signatures.values())==sum(s['model_calls'] for s in before['arms'].values())
    pilot.write(ROOT/'audit.json',{'host':socket.gethostname(),'slurm_job_id':os.environ['SLURM_JOB_ID'],
        'records_valid':True,'author_prompts_loop_search_parser_and_native_actions_preserved':True,
        'same_information_renderers_replayed':True,'metadata_only_from_own_tool_responses':True,
        'new_model_calls':sum(signatures.values()),
        'provider_signatures':[{'model':k[0],'fingerprint':k[1],'count':v} for k,v in signatures.items()],
        'manifest_sha256':pilot.sha(ROOT/'manifest.json'),'summary_sha256':pilot.sha(ROOT/'summary.json')})


def main():
    assert socket.gethostname().split('.')[0]=='nv-h100-022' and os.environ.get('SLURM_JOB_ID')
    assert os.getenv('WESTLAKEHPC_API_KEY') and os.getenv('SERPER_API_KEY')
    m = prepare()
    core = pilot.load_core()
    for k,v in m['parameters'].items():
        if k not in ('temperature','max_tokens'):assert getattr(core.fire_config,k)==v
    core.query_serper.requests = ScopedRequests()
    results,stopped = {a:{} for a in ARMS},threading.Event()
    proxy = os.getenv('FIRE_PROXY','http://127.0.0.1:18488')
    def block(index,task):
        out = []
        for arm in ARMS[index%3:]+ARMS[:index%3]:
            if stopped.is_set():break
            row = run_one(task,arm,core,m,proxy)
            out.append(row)
            if row['status']=='infrastructure_failure':stopped.set()
        return out
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(block,i,t) for i,t in enumerate(m['tasks'])]
        for f in as_completed(futures):
            for r in f.result():results[r['arm']][r['id']]=r
            report = summarize(m,results)
            print(json.dumps({k:report[k] for k in ('completed','attempted')}),flush=True)
    report = summarize(m,results)
    if report['all_valid']:audit(m,results,core)
    print(json.dumps(report),flush=True)
    return 0 if report['all_valid'] else 3


if __name__=='__main__':
    raise SystemExit(main())
