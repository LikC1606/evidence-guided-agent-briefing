#!/usr/bin/env python3
"""Factor cached evidence, frozen prior and rendering in FIRE final decisions."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import dataclasses
import json
import math
import os
import socket

from fire_egab_adapter import EvidenceModel, ProviderUnavailable
import run_fire_pilot as pilot
import run_fire_passage_cards as passage
import run_fire_source_cards as source

ROOT = pilot.PROJECT/'artifacts/fire-fixed-evidence-diagnosis-20261015'
BATCHES = ('fire-passage-cards-20261015', 'fire-passage-replication-20261015')
ARMS = ('native', 'page_only', 'prose', 'egab')
SEED = 2026101513


def read(path):
    return json.loads(path.read_text())


def prepare():
    tasks, snapshots = [], {}
    for batch in BATCHES:
        folder = pilot.PROJECT/'artifacts'/batch
        manifest = read(folder/'manifest.json')
        assert read(folder/'audit.json')['records_valid']
        snapshots[batch] = {'manifest':pilot.sha(folder/'manifest.json'),
                            'audit':pilot.sha(folder/'audit.json')}
        for task in manifest['tasks']:
            episode = folder/'runs'/'egab'/task['id']
            responses = sorted(episode.glob('calls/*/response.json'))
            last = responses[-1]
            context = read(episode/'contexts'/f'{last.parent.name}.json')
            path = episode/'public_searches.json'
            searches = read(path)[:context['searches_observed']] if path.exists() else []
            records = [r for s in searches for r in s['records']]
            assert records==context['records']
            for r in records:
                text = folder/'page-cache'/r['cache_key']/'visible.txt'
                assert pilot.sha(text)==r['text_sha256']
                assert text.read_text()[r['start']:r['end']]==r['quote']
            tasks.append({**task, 'batch':batch, 'prior':manifest['prior'],
                          'knowledge':'\n'.join(s['knowledge'] for s in searches),
                          'searches':[{'query':s['query'], 'result':s['knowledge']} for s in searches],
                          'records':records, 'source_context':str((episode/'contexts'/f'{last.parent.name}.json').relative_to(pilot.PROJECT)),
                          'source_context_sha256':pilot.sha(episode/'contexts'/f'{last.parent.name}.json')})
    assert len(tasks)==160 and len({t['id'] for t in tasks})==160
    files = ('scripts/run_fire_fixed_evidence_diagnosis.py',
             'scripts/run_fire_passage_cards.py', 'scripts/run_fire_source_cards.py',
             'scripts/fire_egab_adapter.py', 'scripts/run_fire_pilot.py')
    baseline = read(pilot.PROJECT/'artifacts/fire-serper-reproduction-20261014/manifest.json')
    manifest = {'version':'fire-fixed-evidence-diagnosis-v1', 'seed':SEED,
        'tasks':tasks, 'arms':list(ARMS), 'expected_episodes':640,
        'input_snapshots':snapshots, 'model':'deepseek', 'base_url':pilot.BASE,
        'code_hashes':{p:pilot.sha(pilot.PROJECT/p) for p in files},
        'author_source_hashes':baseline['source_hashes'],
        'parameters':{'temperature':.5, 'max_tokens':2048},
        'evidence_policy':'Same final observed EGAB search prefix and cached page records for every condition; all 160 rows included without outcome filtering',
        'contrasts':{'page_only-native':'Adds webpage passages and shared advisory note',
                     'prose-page_only':'Adds frozen identity prior; prose page fields unchanged',
                     'egab-prose':'Same prior and page field values, structured vs prose rendering',
                     'egab-native':'Entire conditional supplement bundle'},
        'network':'Model API only; zero new Serper queries and zero webpage requests',
        'limitations':['Post-hoc mechanism diagnosis on already observed development rows',
            'One forced-final call per condition, not a full FIRE loop or improvement claim',
            'Fixed inputs come from the EGAB trajectory, not an independent evidence oracle',
            'No-page rows intentionally have identical prompts in all conditions and estimate sampling variation',
            'Native uses shared snippets; page_only also adds the advisory note, so this contrast is not pure page content',
            'Results reported by original batch; combining cannot rescue the failed full-loop replication',
            'No semantic adjudication, no label changes; source-related claim dependence remains',
            'One stochastic draw per condition; same inputs do not eliminate model randomness']}
    path = ROOT/'manifest.json'
    if path.exists():
        assert read(path)==manifest, 'Frozen diagnostic protocol changed'
    else:
        pilot.write(path, manifest)
    return manifest


def extra(arm, task):
    if arm=='native' or not task['records']:
        return ''
    rendered = passage.supplement('egab' if arm=='egab' else 'prose', task['prior'], task['records'])
    if arm=='page_only':
        prior_line = 'METHOD PRIOR: '+' '.join(f'{k}: {v}.' for k,v in task['prior'].items())+'\n'
        assert rendered.count(prior_line)==1
        rendered = rendered.replace(prior_line, '', 1)
    return rendered


class FixedModel(EvidenceModel):
    def __init__(self, folder, arm, task, proxy, parse):
        super().__init__(folder, 'fire', '', [], [], proxy, parse)
        self.variant, self.task = arm, task

    def render_prompt(self, prompt):
        supplement = extra(self.variant, self.task)
        pilot.write(self.folder/'context.json', {'original_prompt':prompt,
                    'supplement':supplement, 'arm':self.variant})
        return prompt+'\n\n'+supplement if supplement else prompt


def run_one(task, arm, core, proxy):
    folder = ROOT/'runs'/arm/task['id']
    if (folder/'result.json').exists():
        return read(folder/'result.json')
    model = FixedModel(folder, arm, task, proxy, core.utils.extract_json_from_output)
    row = {k:task[k] for k in ('id', 'claim', 'label', 'batch')}
    row.update(arm=arm, status='infrastructure_failure', prediction=None, correct=False,
               search_requests=0, has_pages=bool(task['records']))
    try:
        searches = [core.GoogleSearchResult(**s) for s in task['searches']]
        answer, _ = core.must_get_final_answer(task['claim'], searches, model)
        if answer is not None and answer.answer in ('True', 'False'):
            row.update(status='completed', prediction=answer.answer.lower(),
                       correct=answer.answer.lower()==task['label'], final_answer=dataclasses.asdict(answer))
        else:
            row['status'] = 'model_output_failure'
    except (Exception, ProviderUnavailable) as exc:
        row['error_type'] = type(exc).__name__
    finally:
        model.client.close()
    responses = [read(p) for p in folder.glob('calls/*/response.json')]
    row.update(model_calls=len(responses),
        input_tokens=sum(r['usage']['prompt_tokens'] for r in responses),
        output_tokens=sum(r['usage']['completion_tokens'] for r in responses))
    pilot.write(folder/'result.json', row)
    return row


def compare(rows, treatment, control, seed):
    import random
    ids = sorted(rows[treatment].keys() & rows[control].keys())
    helped = sum(rows[treatment][i]['correct'] and not rows[control][i]['correct'] for i in ids)
    harmed = sum(rows[control][i]['correct'] and not rows[treatment][i]['correct'] for i in ids)
    n = helped+harmed
    difference = source.metrics([rows[treatment][i] for i in ids])['macro_f1']-source.metrics([rows[control][i] for i in ids])['macro_f1']
    report = {'pairs':len(ids), 'helped':helped, 'harmed':harmed,
        'accuracy_difference':(helped-harmed)/len(ids) if ids else None,
        'macro_f1_difference':difference,
        'mcnemar_exact_p':min(1.,2*sum(math.comb(n,j) for j in range(min(helped,harmed)+1))/2**n) if n else 1.}
    if ids and all(rows[a][i]['status']=='completed' for a in (treatment,control) for i in ids):
        rng, draws = random.Random(seed), []
        for _ in range(2000):
            sample = rng.choices(ids, k=len(ids))
            draws.append(source.metrics([rows[treatment][i] for i in sample])['macro_f1']-source.metrics([rows[control][i] for i in sample])['macro_f1'])
        draws.sort()
        report['macro_f1_bootstrap_95_percentile'] = [draws[50], draws[1949]]
    return report


def summarize(manifest, results, final=False):
    grouped = {}
    for batch in BATCHES:
        rows = {a:{i:r for i,r in results[a].items() if r['batch']==batch} for a in ARMS}
        report = {'arms':{a:source.metrics(list(rows[a].values())) for a in ARMS}}
        if final:
            report['contrasts'] = {f'{t}-{c}':compare(rows,t,c,SEED) for t,c in
                (('page_only','native'), ('prose','page_only'), ('egab','prose'), ('egab','native'))}
            report['page_strata'] = {}
            for has_pages in (True,False):
                subset = {a:{i:r for i,r in rows[a].items() if r['has_pages']==has_pages} for a in ARMS}
                report['page_strata'][str(has_pages)] = {
                    'claims':len(subset['native']),
                    'correct':{a:sum(r['correct'] for r in subset[a].values()) for a in ARMS},
                    'egab_prose_prediction_disagreements':sum(subset['egab'][i]['prediction']!=subset['prose'][i]['prediction'] for i in subset['egab'])}
        grouped[batch] = report
    report = {'attempted':sum(len(r) for r in results.values()),
              'completed':sum(r['status']=='completed' for rows in results.values() for r in rows.values()),
              'expected':640, 'batches':grouped,
              'new_model_calls':sum(r['model_calls'] for rows in results.values() for r in rows.values()),
              'new_search_calls':0, 'new_page_requests':0,
              'limitations':manifest['limitations']}
    report['all_valid'] = report['attempted']==640 and report['completed']==640
    pilot.write(ROOT/'summary.json', report)
    return report


def audit(manifest, results, core):
    assert all(pilot.sha(pilot.PROJECT/p)==h for p,h in manifest['code_hashes'].items())
    assert all(pilot.sha(pilot.UPSTREAM/p)==h for p,h in manifest['author_source_hashes'].items())
    assert prepare()==manifest
    signatures = Counter()
    for task in manifest['tasks']:
        expected = core._MUST_HAVE_FINAL_ANSWER_FORMAT.replace('[STATEMENT]',task['claim']).replace('[KNOWLEDGE]',task['knowledge']).strip(' \n')
        for arm in ARMS:
            folder = ROOT/'runs'/arm/task['id']
            row = results[arm][task['id']]
            assert row==read(folder/'result.json') and row['status']=='completed'
            context = read(folder/'context.json')
            supplement = extra(arm, task)
            assert context=={'original_prompt':expected, 'supplement':supplement, 'arm':arm}
            requests = list(folder.glob('calls/*/request.json'))
            assert len(requests)==1 and row['model_calls']==1
            req = read(requests[0]); res = read(requests[0].with_name('response.json'))
            prompt = expected+'\n\n'+supplement if supplement else expected
            assert req=={'model':'deepseek', 'messages':[{'role':'system','content':pilot.SYSTEM}, {'role':'user','content':prompt}], 'temperature':.5, 'max_tokens':2048}
            text = res['choices'][0]['message']['content']
            assert core.utils.extract_json_from_output(text)['final_answer'].lower()==row['prediction']
            assert text==row['final_answer']['response'] and row['correct']==(row['prediction']==task['label'])
            assert row['input_tokens']==res['usage']['prompt_tokens'] and row['output_tokens']==res['usage']['completion_tokens']
            signatures[(res.get('model'),res.get('system_fingerprint'))] += 1
    before = read(ROOT/'summary.json')
    assert before==summarize(manifest, results, final=True)
    pilot.write(ROOT/'audit.json', {'records_valid':True, 'host':socket.gethostname(),
        'job_id':os.environ['SLURM_JOB_ID'], 'model_calls':sum(signatures.values()),
        'new_search_calls':0, 'new_page_requests':0,
        'fixed_evidence_and_author_final_prompt_replayed':True,
        'page_quotes_and_text_hashes_checked':True, 'same_fields_in_prose_and_cards':True,
        'semantic_truth_verified':False,
        'provider_signatures':[{'model':k[0], 'fingerprint':k[1], 'count':v} for k,v in signatures.items()],
        'manifest_sha256':pilot.sha(ROOT/'manifest.json'), 'summary_sha256':pilot.sha(ROOT/'summary.json')})


def main():
    assert socket.gethostname().split('.')[0]=='nv-h100-022' and os.environ.get('SLURM_JOB_ID')
    assert os.getenv('WESTLAKEHPC_API_KEY')
    manifest = prepare()
    core = pilot.load_core()
    results, stopped = {a:{} for a in ARMS}, __import__('threading').Event()
    def block(index, task):
        rows = []
        for arm in ARMS[index%4:]+ARMS[:index%4]:
            if stopped.is_set():break
            row = run_one(task,arm,core,os.environ['FIRE_PROXY'])
            rows.append(row)
            if row['status']=='infrastructure_failure':stopped.set()
        return rows
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(block,i,t) for i,t in enumerate(manifest['tasks'])]
        for future in as_completed(futures):
            for row in future.result():results[row['arm']][row['id']] = row
            report = summarize(manifest,results)
            print(json.dumps({'completed':report['completed'],'expected':640}),flush=True)
    report = summarize(manifest,results,final=True)
    if report['all_valid']:audit(manifest,results,core)
    return 0 if report['all_valid'] else 3


if __name__=='__main__':
    raise SystemExit(main())
