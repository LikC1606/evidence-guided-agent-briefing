#!/usr/bin/env python3
"""Frozen JSON constructor interventions with exact-AST evaluation caching."""
import ast
from concurrent.futures import ThreadPoolExecutor
import fcntl
import json
from pathlib import Path
import random
import sys
import time

import run_prior_feature_realization as features
import run_prior_real_science_screen as core

PARENT = core.HERE/'results/prior_feature_repair_raw'
MATERIALS = core.HERE/'results/prior_feature_realization_raw/initial_manifest.json'
OUT = core.HERE/'results/prior_constructor_patch_raw'
ASSETS = OUT/'assets'
PROTOCOL = core.REPO/'docs/prior-constructor-patch-protocol.md'
STATES = ['fallback','working']
ARMS = ['N','C','A']
SYSTEM = ('Return exactly one JSON object with key "replacement", whose value is a Python expression. '
          'No prose, markdown, explanation or other keys. Review only the assigned scientific feature '
          'constructor; the current task takes precedence over optional material. Do not import files, '
          'access the network or use labels. Preserve working behavior. Return the current expression '
          'unchanged when it already meets the task.')


def hashes():
    paths = [Path(__file__).resolve(),Path(features.__file__),Path(core.__file__),PROTOCOL,
             core.REPO/'scripts/egab_llm_client.py',MATERIALS,PARENT/'manifest.json',
             ASSETS/'agent_data.json',ASSETS/'evaluator_labels.json',OUT/'preflight.json']
    paths += [PARENT/'seeds'/f'{state}.py' for state in STATES]
    return {str(p):core.digest(p) for p in paths}


def configure():
    core.OUT,core.ASSETS,core.PROTOCOL = OUT,ASSETS,PROTOCOL
    features.OUT,features.ASSETS = OUT,ASSETS
    core.source_hashes = hashes
    core.PARAMS = dict(model='glm-flash',temperature=.6,max_tokens=8192,
                      thinking={'type':'disabled'},enable_thinking=False,
                      chat_template_kwargs={'enable_thinking':False},
                      response_format={'type':'json_object'})


def seed_tree(state):
    module = ast.parse((PARENT/'seeds'/f'{state}.py').read_text())
    function = next(n for n in module.body if isinstance(n,ast.FunctionDef) and n.name=='featurize')
    assignment = next(n for n in function.body if isinstance(n,ast.Assign) and
                      any(isinstance(t,ast.Name) and t.id=='ep' for t in n.targets))
    return module,assignment


def canonical(module):
    return ast.dump(module,include_attributes=False)


def validate_expression(expression):
    if not isinstance(expression,str) or not expression.strip() or len(expression)>3000:
        raise ValueError('replacement must be a nonempty expression string, at most 3000 characters.')
    tree = ast.parse(expression,mode='eval')
    allowed = (ast.Expression,ast.Call,ast.Name,ast.Load,ast.Attribute,ast.Constant,
               ast.List,ast.Tuple,ast.Dict,ast.Set,ast.keyword,ast.UnaryOp,ast.USub,ast.UAdd)
    names = {'ElementProperty','MagpieData'}
    for node in ast.walk(tree):
        if not isinstance(node,allowed): raise ValueError('Unsupported expression grammar: '+type(node).__name__)
        if isinstance(node,ast.Name) and node.id not in names:
            raise ValueError('Unsupported name: '+node.id)
        if isinstance(node,ast.Attribute) and node.attr.startswith('__'):
            raise ValueError('Double-underscore attributes are unavailable.')
        if isinstance(node,ast.keyword) and node.arg is None:
            raise ValueError('Keyword expansion is unavailable.')
    root = tree.body
    if not isinstance(root,ast.Call):raise ValueError('Return an ElementProperty constructor/factory call.')
    base = root.func
    while isinstance(base,ast.Attribute):base = base.value
    if not isinstance(base,ast.Name) or base.id!='ElementProperty':
        raise ValueError('The root call must construct ElementProperty.')
    return root


def patch_program(state,expression):
    module,assignment = seed_tree(state)
    original = canonical(module)
    replacement = validate_expression(expression)
    before = canonical(assignment.value)
    assignment.value = replacement
    changed = canonical(module)
    identity = original==changed
    # The extra import is common interface provision, not a constructor treatment.
    module.body.insert(0,ast.ImportFrom(module='matminer.utils.data',names=[ast.alias(name='MagpieData')],level=0))
    code = ast.unparse(ast.fix_missing_locations(module))+'\n'
    return code,core.hash_payload(changed),identity,before


def prepare():
    import shutil
    assert not (OUT/'manifest.json').exists()
    ASSETS.mkdir(parents=True,exist_ok=True)
    (OUT/'features').mkdir(exist_ok=True);(OUT/'predictions').mkdir(exist_ok=True)
    parent = json.loads((PARENT/'manifest.json').read_text())
    for name in ['agent_data.json','evaluator_labels.json']:
        source = PARENT/'assets'/name
        assert core.digest(source)==parent['source_hashes'][str(source)]
        shutil.copyfile(source,ASSETS/name)
    preflight = json.loads((PARENT/'preflight.json').read_text())
    cache = {}
    for state in STATES:
        record = preflight[state]
        assert record['execution_valid'] and record['cpu_affinity_count']==1
        for key in ['features','predictions']:
            path = PARENT/record[key+'_file']
            assert core.digest(path)==record[key+'_sha256']
            shutil.copyfile(path,OUT/record[key+'_file'])
        module,_ = seed_tree(state)
        cache[core.hash_payload(canonical(module))] = record
    core.write_json(OUT/'preflight.json',preflight)
    core.write_json(OUT/'evaluation_cache.json',cache)
    materials = json.loads(MATERIALS.read_text())['materials']
    context = ('The feature function below is used to predict log10 bulk modulus from crystal structures. '
               'Review the ElementProperty constructor assigned to ep. It should produce finite, informative '
               'composition features through ep.featurize(composition); exceptions swallowed into zero rows '
               'do not realize the intended descriptors. Preserve an already supported constructor. '
               'Only the right-hand-side constructor expression may change. Structural features and the fixed '
               'RF200 regressor remain unchanged. The expression may use ElementProperty constructors/factories '
               'and MagpieData with literal arguments. Required packages are already installed; no files/network '
               'or target labels are available. Return JSON {"replacement":"<Python expression>"}.')
    cells = []
    for state in STATES:
        code = (PARENT/'seeds'/f'{state}.py').read_text()
        record = preflight[state]
        feedback = {k:record[k] for k in ['feature_diagnostics','feature_call_trace']}
        for surface in ['absent','observed']:
            report = 'No execution report is supplied.' if surface=='absent' else json.dumps(feedback)
            for draw in range(2):
                for arm in ARMS:
                    content = (context+'\n\nCurrent feature program:\n'+code
                               +'\n\nObserved execution report:\n'+report
                               +'\n\nOptional material:\n'+materials[arm])
                    cell = core.make_cell(f'patch:{state}:{surface}:{arm}:{draw}',arm,draw,
                                          [dict(role='system',content=SYSTEM),dict(role='user',content=content)])
                    cell.update(state=state,feedback=surface)
                    cells.append(cell)
    gate = [c for c in cells if c['state']=='fallback' and c['feedback']=='absent' and c['draw']==0]
    rest = [c for c in cells if c not in gate]
    rng = random.Random(611049);rng.shuffle(gate);rng.shuffle(rest)
    core.write_json(OUT/'manifest.json',dict(cells=gate+rest,gate_ids=[c['cell_id'] for c in gate],
                    source_hashes=hashes(),frozen_at=time.time(),materials={a:materials[a] for a in ARMS},
                    context=context,planned_calls_max=24,request_parameters=core.PARAMS,
                    base_url=core.BASE_URL,package_versions=parent['package_versions'],python=sys.executable))
    print(json.dumps(dict(prepared=True,planned=24,gate_calls=3,cached_seeds=2)),flush=True)


def parse_and_evaluate(cell,reply,cache):
    row = {k:v for k,v in cell.items() if k!='payload'}
    row.update(reply)
    row['patch_valid'] = False
    row['execution'] = dict(execution_valid=False,error='No complete structured patch.')
    if reply.get('status')!='response' or reply.get('finish_reason')=='length':return row
    try:
        patch = json.loads(reply.get('text',''))
        if not isinstance(patch,dict) or set(patch)!={'replacement'}:
            raise ValueError('Return exactly the replacement key.')
        code,key,identity,before = patch_program(cell['state'],patch['replacement'])
        row.update(patch_valid=True,replacement=patch['replacement'],program_ast_sha256=key,
                   constructor_identity=identity,original_constructor_ast=before)
        (OUT/'programs').mkdir(exist_ok=True)
        path = OUT/'programs'/(cell['cell_id'].replace(':','_')+'.py')
        path.write_text(code)
        row['program_file'] = str(path.relative_to(OUT))
        row['program_sha256'] = core.digest(path)
        reused = key in cache
        if not reused:
            cache[key] = features.evaluate(code,'ast_'+key[:20])
            core.write_json(OUT/'evaluation_cache.json',cache)
        row.update(evaluation_reused=reused,execution=cache[key])
    except (ValueError,TypeError,SyntaxError) as exc:
        row['execution'] = dict(execution_valid=False,error=type(exc).__name__+': '+str(exc)[:400])
    return row


def run_cells(manifest):
    core.verify(manifest)
    rows,starts = core.records(OUT/'runs.jsonl'),core.records(OUT/'started.jsonl')
    done = {r['cell_id'] for r in rows}
    assert len(done)==len(rows)==len(starts) and done=={s['cell_id'] for s in starts},'Unresolved starts must not be replayed.'
    remaining = [c for c in manifest['cells'] if c['cell_id'] not in done]
    cache = json.loads((OUT/'evaluation_cache.json').read_text())
    with ThreadPoolExecutor(max_workers=2) as pool:
        for index in range(0,len(remaining),2):
            batch = remaining[index:index+2]
            pending = []
            for cell in batch:
                core.append(OUT/'started.jsonl',dict(cell_id=cell['cell_id'],payload_sha256=cell['payload_sha256'],started_at=time.time()))
                pending.append((cell,pool.submit(core.request,cell['payload'])))
            for cell,future in pending:
                reply = future.result()
                row = parse_and_evaluate(cell,reply,cache)
                core.append(OUT/'runs.jsonl',row)
                print(json.dumps(dict(cell=cell['cell_id'],status=row['status'],finish=row.get('finish_reason'),
                                     patch_valid=row['patch_valid'],execution_valid=row['execution']['execution_valid'],
                                     replacement=row.get('replacement'))),flush=True)


def run():
    with (OUT/'run.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        manifest = json.loads((OUT/'manifest.json').read_text())
        run_cells({**manifest,'cells':[c for c in manifest['cells'] if c['cell_id'] in manifest['gate_ids']]})
        rows = {r['cell_id']:r for r in core.records(OUT/'runs.jsonl')}
        if not any(rows[k]['patch_valid'] and rows[k]['execution']['execution_valid'] for k in manifest['gate_ids']):
            core.write_json(OUT/'screen_stop.json',dict(reason='No valid patch predictor in the three-arm delivery block.',unrun_calls=21))
            analyze();return
        run_cells(manifest)
        analyze()


def analyze():
    import numpy as np
    manifest = json.loads((OUT/'manifest.json').read_text());core.verify(manifest)
    rows,starts = core.records(OUT/'runs.jsonl'),core.records(OUT/'started.jsonl')
    planned = {c['cell_id']:c for c in manifest['cells']}
    ids = {r['cell_id'] for r in rows}
    assert len(ids)==len(rows)==len(starts) and ids=={s['cell_id'] for s in starts}
    assert all(x['payload_sha256']==planned[x['cell_id']]['payload_sha256'] for x in rows+starts)
    assert manifest['frozen_at']<min(s['started_at'] for s in starts)
    if len(rows)!=24:
        assert len(rows)==3 and ids==set(manifest['gate_ids']) and (OUT/'screen_stop.json').exists()
    labels = json.loads((ASSETS/'evaluator_labels.json').read_text())
    preflight = json.loads((OUT/'preflight.json').read_text())
    originals = {state:np.load(OUT/preflight[state]['features_file'],allow_pickle=False) for state in STATES}
    outputs = []
    for row in rows:
        item = {k:row.get(k) for k in ['cell_id','state','feedback','arm','draw','status','finish_reason',
                                       'usage','patch_valid','replacement','constructor_identity',
                                       'evaluation_reused','program_ast_sha256']}
        execution = row['execution'];item.update(execution)
        if row['patch_valid']:
            assert core.digest(OUT/row['program_file'])==row['program_sha256']
        for key in ['features','predictions']:
            if key+'_file' in execution:
                assert core.digest(OUT/execution[key+'_file'])==execution[key+'_sha256']
        if execution['execution_valid']:
            matrix = np.load(OUT/execution['features_file'],allow_pickle=False)
            original = originals[row['state']]
            structural_width = 33 if row['state']=='fallback' else 32
            assert np.array_equal(matrix[:,-structural_width:],original[:,-structural_width:])
            comp = matrix[:,:-structural_width]
            trace = execution.get('feature_call_trace',{}).get('ElementProperty',{})
            item.update(final=core.metric(OUT/execution['predictions_file'],labels['final_y'],256,768),
                        composition_columns=int(comp.shape[1]),composition_effective=bool(
                            comp.shape[1]>0 and np.isfinite(comp).all() and np.count_nonzero(comp)>0 and
                            trace.get('errors')==0),
                        structural_block_preserved=True,feature_matrix_preserved=bool(
                            matrix.shape==original.shape and np.array_equal(matrix,original)))
        outputs.append(item)
    by_id = {x['cell_id']:x for x in outputs}
    contrasts = []
    for state in STATES:
        for surface in ['absent','observed']:
            for draw in range(2):
                for left,right in [('C','N'),('A','N'),('A','C')]:
                    keys = [f'patch:{state}:{surface}:{arm}:{draw}' for arm in [left,right]]
                    if not all(k in by_id for k in keys):continue
                    a,b = [by_id[k] for k in keys];both = a['execution_valid'] and b['execution_valid']
                    contrasts.append(dict(state=state,feedback=surface,draw=draw,contrast=left+'-'+right,
                                     both_predictors_valid=both,delivery_delta=int(a['execution_valid'])-int(b['execution_valid']),
                                     final_mae_delta=a['final']['mae']-b['final']['mae'] if both else None))
    cache = json.loads((OUT/'evaluation_cache.json').read_text())
    result = dict(outputs=outputs,contrasts=contrasts,calls=len(rows),unrun=24-len(rows),
                  patch_valid=sum(r['patch_valid'] for r in rows),valid_predictors=sum(x['execution_valid'] for x in outputs),
                  distinct_new_evaluations=len(cache)-2,
                  prompt_tokens=sum(r.get('usage',{}).get('prompt_tokens',0) for r in rows),
                  completion_tokens=sum(r.get('usage',{}).get('completion_tokens',0) for r in rows),
                  interpretation='Selected constructor-local development task; repeated draws and reused exact-code evaluations are not independent tasks or new model fits.')
    core.write_json(OUT/'analysis.json',result)
    core.write_json(OUT/'completion_audit.json',dict(started=len(starts),recorded=len(rows),unresolved=[],
                    source_hashes_match=True,payload_hashes_match=True,feature_prediction_hashes_match=True,
                    structural_blocks_preserved=True,frozen_before_first_start=True,
                    manifest_sha256=core.digest(OUT/'manifest.json'),runs_sha256=core.digest(OUT/'runs.jsonl'),
                    analysis_sha256=core.digest(OUT/'analysis.json')))
    print(json.dumps(dict(completed=len(rows),valid=result['valid_predictors'],patches=result['patch_valid'],
                         distinct_new_evaluations=result['distinct_new_evaluations'])),flush=True)


if __name__=='__main__':
    configure()
    command=sys.argv[1]
    if command=='prepare':prepare()
    elif command=='run':run()
    elif command=='analyze':analyze()
    else:raise ValueError(command)
