#!/usr/bin/env python3
"""Shared natural feature seeds, fixed regressor, pre-frozen material repairs."""
import ast
import copy
import fcntl
import json
from pathlib import Path
import random
import sys
import time

import run_prior_feature_realization as features
import run_prior_real_science_screen as core

PARENT = core.HERE/'results/prior_feature_realization_raw'
NATURAL = core.HERE/'results/prior_real_science_deepseek_raw/programs'
OUT = core.HERE/'results/prior_feature_repair_raw'
ASSETS = OUT/'assets'
PROTOCOL = core.REPO/'docs/prior-feature-repair-protocol.md'
SOURCES = {'fallback':'revision_B_1.py','working':'revision_M_1.py'}
ARMS = ['N','C','A','V','AV']


def hashes():
    paths = [Path(__file__).resolve(),Path(features.__file__),Path(core.__file__),PROTOCOL,
             core.REPO/'scripts/egab_llm_client.py',PARENT/'initial_manifest.json',
             PARENT/'completion_audit.json',ASSETS/'agent_data.json',ASSETS/'evaluator_labels.json',
             OUT/'preflight.json']
    paths += [NATURAL/name for name in SOURCES.values()]
    paths += [OUT/'seeds'/f'{state}.py' for state in SOURCES]
    return {str(p):core.digest(p) for p in paths}


def configure():
    features.OUT,features.ASSETS = OUT,ASSETS
    core.OUT,core.ASSETS,core.PROTOCOL = OUT,ASSETS,PROTOCOL
    core.PARAMS = dict(model='glm-flash',temperature=.6,max_tokens=8192,thinking={'type':'disabled'})
    core.SYSTEM,core.source_hashes,core.evaluate = features.SYSTEM,hashes,features.evaluate


def adapted_seed(path):
    module = ast.parse(path.read_text())
    original = next(n for n in module.body if isinstance(n,ast.FunctionDef) and n.name=='fit_predict')
    body = []
    for node in original.body:
        if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='rf' for t in node.targets):
            break
        referenced = {n.id for n in ast.walk(node) if isinstance(n,ast.Name)}
        if referenced & {'query_structures','query_comps','query_comp_feats','query_struct_feats','X_query'}:
            continue
        body.append(copy.deepcopy(node))
    assert any(isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='X_train'
                                               for t in n.targets) for n in body)
    function = copy.deepcopy(original)
    function.name = 'featurize'
    function.args = ast.arguments(posonlyargs=[],args=[ast.arg(arg='structures')],
                                  kwonlyargs=[],kw_defaults=[],defaults=[])
    function.body = body+[ast.Return(value=ast.Name(id='X_train',ctx=ast.Load()))]
    mapping = {'train_structures':'structures','train_comps':'comps','train_comp_feats':'comp_feats',
               'train_struct_feats':'structure_features','X_train':'matrix'}
    class Rename(ast.NodeTransformer):
        def visit_Name(self,node):
            if node.id in mapping: node.id = mapping[node.id]
            return node
    function = Rename().visit(function)
    imports = [copy.deepcopy(n) for n in module.body if isinstance(n,(ast.Import,ast.ImportFrom))
               and not (isinstance(n,ast.ImportFrom) and n.module=='sklearn.ensemble')]
    tree = ast.fix_missing_locations(ast.Module(body=imports+[function],type_ignores=[]))
    code = ast.unparse(tree)+'\n'
    assert 'query_structures' not in code and 'train_y' not in code and 'RandomForestRegressor' not in code
    return code


def prepare():
    assert not (OUT/'manifest.json').exists()
    ASSETS.mkdir(parents=True,exist_ok=True)
    (OUT/'seeds').mkdir(exist_ok=True)
    parent = json.loads((PARENT/'initial_manifest.json').read_text())
    for name in ['agent_data.json','evaluator_labels.json']:
        path = PARENT/'assets'/name
        assert core.digest(path)==parent['source_hashes'][str(path)]
        (ASSETS/name).write_bytes(path.read_bytes())
    preflight = {}
    for state,name in SOURCES.items():
        code = adapted_seed(NATURAL/name)
        (OUT/'seeds'/f'{state}.py').write_text(code)
        preflight[state] = features.evaluate(code,'seed_'+state)
        assert preflight[state]['execution_valid'],preflight[state]
        assert preflight[state]['cpu_affinity_count']==1
    trace = preflight['fallback']['feature_call_trace']['ElementProperty']
    assert trace['calls']==2268 and trace['errors']==2268 and preflight['fallback']['feature_diagnostics']['columns']==48
    trace = preflight['working']['feature_call_trace']['ElementProperty']
    assert trace['calls']==2268 and trace['errors']==0 and preflight['working']['feature_diagnostics']['columns']==164
    core.write_json(OUT/'preflight.json',preflight)
    materials,context = parent['materials'],parent['context']
    cells = []
    for state in SOURCES:
        code = (OUT/'seeds'/f'{state}.py').read_text()
        feedback = {k:preflight[state][k] for k in ['execution_valid','public','feature_diagnostics','feature_call_trace']}
        for draw in range(2):
            for arm in ARMS:
                content = (context+'\n\nCurrent candidate:\n'+code
                           +'\n\nPublic execution/validation feedback:\n'+json.dumps(feedback)
                           +'\n\nOptional material:\n'+materials[arm]
                           +'\n\nReturn the full revised feature program. Preserve useful behavior; any legal representation is accepted.')
                cell = core.make_cell(f'revision:{state}:{arm}:{draw}',arm,draw,
                                      [dict(role='system',content=features.SYSTEM),dict(role='user',content=content)])
                cell['state'] = state
                cells.append(cell)
    gate = [c for c in cells if c['state']=='fallback' and c['draw']==0]
    rest = [c for c in cells if c not in gate]
    rng = random.Random(611047)
    rng.shuffle(gate);rng.shuffle(rest)
    core.write_json(OUT/'manifest.json',dict(cells=gate+rest,gate_ids=[c['cell_id'] for c in gate],
                    source_hashes=hashes(),frozen_at=time.time(),materials=materials,context=context,
                    request_parameters=core.PARAMS,base_url=core.BASE_URL,planned_calls_max=20,
                    package_versions=parent['package_versions'],python=sys.executable,
                    seed_adaptation='AST extraction, training-variable rename, query/regressor removal; feature logic preserved.'))
    print(json.dumps({'prepared':True,'calls_max':20,'seeds':{
                      k:dict(public=v['public'],features=v['feature_diagnostics']['columns'],
                             feature_errors=v['feature_call_trace']['ElementProperty']['errors'])
                      for k,v in preflight.items()}}),flush=True)


def run():
    with (OUT/'run.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        manifest = json.loads((OUT/'manifest.json').read_text())
        gate = {**manifest,'cells':[c for c in manifest['cells'] if c['cell_id'] in manifest['gate_ids']]}
        core.run_cells(gate)
        rows = {r['cell_id']:r for r in core.records(OUT/'runs.jsonl')}
        if not any(rows[name]['execution']['execution_valid'] for name in manifest['gate_ids']):
            core.write_json(OUT/'screen_stop.json',dict(reason='No valid revision in the five-arm delivery block.',
                            unrun_calls=15,gate_ids=manifest['gate_ids']))
            analyze();return
        core.run_cells(manifest)
        analyze()


def analyze():
    manifest = json.loads((OUT/'manifest.json').read_text())
    core.verify(manifest)
    rows,starts = core.records(OUT/'runs.jsonl'),core.records(OUT/'started.jsonl')
    expected = {c['cell_id']:c for c in manifest['cells']}
    ids = {r['cell_id'] for r in rows}
    assert len(ids)==len(rows)==len(starts) and ids=={s['cell_id'] for s in starts}
    assert manifest['frozen_at']<min(s['started_at'] for s in starts)
    if len(rows)!=20:
        assert len(rows)==5 and ids==set(manifest['gate_ids']) and (OUT/'screen_stop.json').exists()
    assert all(r['payload_sha256']==expected[r['cell_id']]['payload_sha256'] for r in rows+starts)
    labels = json.loads((ASSETS/'evaluator_labels.json').read_text())
    outputs = []
    for row in rows:
        execution = row['execution']
        item = {k:row.get(k) for k in ['cell_id','state','arm','draw','status','finish_reason','usage']}
        item.update(execution)
        for key in ['features','predictions']:
            if key+'_file' in execution:
                assert core.digest(OUT/execution[key+'_file'])==execution[key+'_sha256']
        if execution['execution_valid']:
            item['final'] = core.metric(OUT/execution['predictions_file'],labels['final_y'],256,768)
        outputs.append(item)
    preflight = json.loads((OUT/'preflight.json').read_text())
    seeds = {}
    for state,record in preflight.items():
        assert core.digest(OUT/record['predictions_file'])==record['predictions_sha256']
        seeds[state] = {**record,'final':core.metric(OUT/record['predictions_file'],labels['final_y'],256,768)}
    by_id = {x['cell_id']:x for x in outputs}
    contrasts = []
    for state in SOURCES:
        for draw in range(2):
            for a,b in [('C','N'),('A','C'),('AV','V'),('V','C'),('AV','A')]:
                keys = [f'revision:{state}:{arm}:{draw}' for arm in [a,b]]
                if not all(k in by_id for k in keys): continue
                left,right = [by_id[k] for k in keys]
                both = left['execution_valid'] and right['execution_valid']
                contrasts.append(dict(state=state,draw=draw,contrast=a+'-'+b,both_predictors_valid=both,
                                 delivery_delta=int(left['execution_valid'])-int(right['execution_valid']),
                                 final_mae_delta=left['final']['mae']-right['final']['mae'] if both else None))
    source_states = {}
    for state in SOURCES:
        cells = [c for c in manifest['cells'] if c['state']==state]
        messages = [c['payload']['messages'][1]['content'].split('\n\nOptional material:\n')[0] for c in cells]
        assert len(set(messages))==1
        source_states[state] = dict(shared_candidate_public_feedback=True,cells=len(cells))
    result = dict(outputs=outputs,seeds=seeds,contrasts=contrasts,calls=len(rows),
                  valid_predictors=sum(x['execution_valid'] for x in outputs),unrun=20-len(rows),
                  prompt_tokens=sum(r.get('usage',{}).get('prompt_tokens',0) for r in rows),
                  completion_tokens=sum(r.get('usage',{}).get('completion_tokens',0) for r in rows),
                  interpretation='Two selected observed feature states, two unseeded draws, one development property split; no prevalence, pure-text-content or EGAB efficacy claim.')
    core.write_json(OUT/'analysis.json',result)
    core.write_json(OUT/'completion_audit.json',dict(started=len(starts),recorded=len(rows),unresolved=[],
                    source_hashes_match=True,payload_hashes_match=True,feature_prediction_hashes_match=True,
                    frozen_before_first_start=True,shared_state_checks=source_states,
                    manifest_sha256=core.digest(OUT/'manifest.json'),runs_sha256=core.digest(OUT/'runs.jsonl'),
                    analysis_sha256=core.digest(OUT/'analysis.json')))
    print(json.dumps({'completed':len(rows),'valid':result['valid_predictors'],'unrun':result['unrun']}),flush=True)


if __name__=='__main__':
    configure()
    command = sys.argv[1]
    if command=='prepare': prepare()
    elif command=='run': run()
    elif command=='analyze': analyze()
    else: raise ValueError(command)
