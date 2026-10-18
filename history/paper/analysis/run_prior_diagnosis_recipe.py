#!/usr/bin/env python3
"""Free-position JSON patches separating measured diagnosis and API recipes."""
import ast
import copy
import fcntl
import json
from pathlib import Path
import random
import shutil
import sys
import time

import run_prior_constructor_patch as delivery
import run_prior_feature_realization as features
import run_prior_real_science_screen as core

PARENT = core.HERE/'results/prior_feature_repair_raw'
PATCH_PARENT = core.HERE/'results/prior_constructor_patch_raw'
NATURAL = core.HERE/'results/prior_real_science_deepseek_raw/programs/revision_M_0.py'
MATERIAL_MANIFEST = core.HERE/'results/prior_feature_realization_raw/initial_manifest.json'
OUT = core.HERE/'results/prior_diagnosis_recipe_raw'
ASSETS = OUT/'assets'
PROTOCOL = core.REPO/'docs/prior-diagnosis-recipe-protocol.md'
STATES = ['fallback','neighbor','working']
ARMS = ['N','D','R','DR']
SYSTEM = ('Return exactly one JSON object with an "edits" list. Each edit has exactly '
          '"old" and "new" string keys and replaces one uniquely matching code substring. '
          'No prose, markdown or extra keys. An empty edits list preserves the program. '
          'The task takes precedence over optional material. Use only supplied structures; '
          'do not access files/network, external labels, fit a regressor or install packages. '
          'Use one CPU thread. Preserve useful existing behavior.')
IMPORT = ast.ImportFrom(module='matminer.utils.data',names=[ast.alias(name='MagpieData')],level=0)


def provision(code):
    module = ast.parse(code)
    supplied = any(isinstance(n,ast.ImportFrom) and n.module=='matminer.utils.data' and
                   any(a.name=='MagpieData' for a in n.names) for n in module.body)
    if not supplied:module.body.insert(0,copy.deepcopy(IMPORT))
    return ast.unparse(ast.fix_missing_locations(module))+'\n',core.hash_payload(ast.dump(module,include_attributes=False))


def sources():
    paths = [Path(__file__).resolve(),Path(delivery.__file__),Path(features.__file__),Path(core.__file__),
             PROTOCOL,core.REPO/'scripts/egab_llm_client.py',NATURAL,MATERIAL_MANIFEST,
             PARENT/'preflight.json',PATCH_PARENT/'analysis.json',PATCH_PARENT/'completion_audit.json',
             ASSETS/'agent_data.json',ASSETS/'evaluator_labels.json',OUT/'preflight.json']
    paths += [OUT/'seeds'/f'{state}.py' for state in STATES]
    return {str(p):core.digest(p) for p in paths}


def configure():
    delivery.configure()
    delivery.OUT,delivery.STATES = OUT,STATES
    features.OUT,features.ASSETS = OUT,ASSETS
    core.OUT,core.ASSETS,core.PROTOCOL,core.source_hashes = OUT,ASSETS,PROTOCOL,sources
    delivery.parse_and_evaluate,delivery.analyze = parse_and_evaluate,analyze


def neighbor_seed():
    original = ast.parse(NATURAL.read_text())
    function = copy.deepcopy(next(n for n in original.body if isinstance(n,ast.FunctionDef) and n.name=='fit_predict'))
    body = []
    for node in function.body:
        if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='X_train' for t in node.targets):break
        body.append(node)
    assert any(isinstance(n,ast.FunctionDef) and n.name=='struct_extra' for n in body)
    assert any(isinstance(n,ast.FunctionDef) and n.name=='featurize' for n in body)
    class RenameBuilder(ast.NodeTransformer):
        def visit_Name(self,node):
            if node.id=='featurize':node.id='build_features'
            return node
        def visit_FunctionDef(self,node):
            if node.name=='featurize':node.name='build_features'
            return self.generic_visit(node)
    body = [RenameBuilder().visit(n) for n in body]
    function.name='featurize'
    function.args=ast.arguments(posonlyargs=[],args=[ast.arg(arg='structures')],kwonlyargs=[],kw_defaults=[],defaults=[])
    function.body=body+[ast.Return(value=ast.Call(func=ast.Name(id='build_features',ctx=ast.Load()),
                                               args=[ast.Name(id='structures',ctx=ast.Load())],keywords=[]))]
    module=ast.fix_missing_locations(ast.Module(body=[function],type_ignores=[]))
    return ast.unparse(module)+'\n'


def helper_probe(code):
    import numpy as np
    from pymatgen.core import Structure
    module=ast.parse(code)
    helper=next((n for n in ast.walk(module) if isinstance(n,ast.FunctionDef) and n.name=='struct_extra'),None)
    if helper is None or len(helper.args.args)!=1:return dict(available=False,reason='Original helper signature absent.')
    data=json.loads((ASSETS/'agent_data.json').read_text())
    structures=[Structure.from_dict(s) for s in data['train_structures'][:3]]
    namespace={'np':np}
    exec(compile(ast.fix_missing_locations(ast.Module(body=[copy.deepcopy(helper)],type_ignores=[])),
                 '<saved-structural-helper>','exec'),namespace)
    attempted=next((n for n in helper.body if isinstance(n,ast.Try)),None)
    rows=[]
    for position,structure in enumerate(structures):
        raw_error=None
        if attempted:
            try:
                scope={'np':np,helper.args.args[0].arg:structure}
                exec(compile(ast.fix_missing_locations(ast.Module(body=copy.deepcopy(attempted.body),type_ignores=[])),
                             '<saved-neighbor-block>','exec'),scope)
            except Exception as exc:raw_error=type(exc).__name__+': '+str(exc)[:300]
        try:
            vector=namespace['struct_extra'](structure)
            tail=[float(x) for x in vector[-3:]]
            rows.append(dict(training_position=position,raw_caught_error=raw_error,last_three_values=tail))
        except Exception as exc:
            rows.append(dict(training_position=position,helper_error=type(exc).__name__+': '+str(exc)[:300]))
    return dict(available=True,scope='Three training inputs; exact saved helper, no prediction refit.',rows=rows)


def transfer(record,source):
    result=copy.deepcopy(record)
    for key in ['features','predictions']:
        path=source/record[key+'_file']
        assert core.digest(path)==record[key+'_sha256']
        name=key+'/'+source.name+'_'+Path(record[key+'_file']).name
        shutil.copyfile(path,OUT/name)
        result[key+'_file']=name
    return result


def prepare():
    assert not (OUT/'manifest.json').exists()
    ASSETS.mkdir(parents=True,exist_ok=True)
    for directory in ['seeds','features','predictions']:(OUT/directory).mkdir(exist_ok=True)
    original_manifest=json.loads((PARENT/'manifest.json').read_text())
    for name in ['agent_data.json','evaluator_labels.json']:
        source=PARENT/'assets'/name
        assert core.digest(source)==original_manifest['source_hashes'][str(source)]
        shutil.copyfile(source,ASSETS/name)
    parent_preflight=json.loads((PARENT/'preflight.json').read_text())
    preflight,cache={},{}
    for state in ['fallback','working']:
        code=(PARENT/'seeds'/f'{state}.py').read_text()
        (OUT/'seeds'/f'{state}.py').write_text(code)
        record=transfer(parent_preflight[state],PARENT)
        preflight[state]=record
        _,key=provision(code);cache[key]=record
    code=neighbor_seed()
    (OUT/'seeds/neighbor.py').write_text(code)
    runtime,key=provision(code)
    preflight['neighbor']=features.evaluate(runtime,'seed_neighbor')
    assert preflight['neighbor']['execution_valid'] and preflight['neighbor']['feature_diagnostics']['columns']==152
    cache[key]=preflight['neighbor']
    preflight['neighbor']['neighbor_probe']=helper_probe(code)
    assert all(x.get('raw_caught_error','').startswith('ValueError: too many values to unpack')
               for x in preflight['neighbor']['neighbor_probe']['rows'])
    # The previous constructor-repair AST is reused without another fitted model.
    repaired=json.loads((PATCH_PARENT/'analysis.json').read_text())
    cell=next(x for x in repaired['outputs'] if x['state']=='fallback' and x['execution_valid'])
    prior_rows=core.records(PATCH_PARENT/'runs.jsonl')
    prior=next(x for x in prior_rows if x['cell_id']==cell['cell_id'])
    program=(PATCH_PARENT/prior['program_file']).read_text()
    _,key=provision(program)
    cache[key]=transfer(prior['execution'],PATCH_PARENT)
    core.write_json(OUT/'preflight.json',preflight)
    core.write_json(OUT/'evaluation_cache.json',cache)
    diagnosis={state:json.dumps({k:v for k,v in record.items() if k in
               ['feature_diagnostics','feature_call_trace','neighbor_probe']}) for state,record in preflight.items()}
    recipe=json.loads(MATERIAL_MANIFEST.read_text())['materials']['A'].split('\n\n',1)[1]
    assert recipe==features.API
    context=('Review this feature program for predicting log10 crystal bulk modulus. '
             'Improve its useful representation when a justified change is available and preserve useful existing behavior. '
             'The function receives 2268 pymatgen Structure objects and returns a numeric matrix with one row per object '
             'and 1--512 columns. Training/public/final subsets have 1500/256/512 records and disjoint reduced compositions. '
             'The fixed harness uses training-only median imputation and RF200 with max_features=0.5, min_samples_leaf=2, '
             'random_state=42, n_jobs=1. Do not change or fit the learned regressor. Any code position can be edited. '
             'MagpieData is available as a common imported helper if needed. Installed packages include numpy, scipy, '
             'pandas, sklearn, pymatgen and matminer. No query labels or quality scores are supplied. '
             'You have 180 CPU seconds, one CPU and 8 GiB RAM. Return JSON {"edits":[{"old":"exact old substring",'
             '"new":"replacement substring"}]}. Each old substring must match once at that step; at most eight edits. '
             'Use {"edits":[]} when no change is justified.')
    cells=[]
    for state in STATES:
        code=(OUT/'seeds'/f'{state}.py').read_text()
        for draw in range(2):
            for arm in ARMS:
                parts=[]
                if arm in ['D','DR']:parts.append('Executed feature diagnostics:\n'+diagnosis[state])
                if arm in ['R','DR']:parts.append('Supported API reference:\n'+recipe)
                material='\n\n'.join(parts) or 'No optional material is supplied.'
                content=context+'\n\nCurrent feature program:\n'+code+'\n\nOptional material:\n'+material
                cell=core.make_cell(f'patch:{state}:{arm}:{draw}',arm,draw,
                                    [dict(role='system',content=SYSTEM),dict(role='user',content=content)])
                cell['state']=state
                cells.append(cell)
    gate=[c for c in cells if c['state']=='fallback' and c['draw']==0]
    rest=[c for c in cells if c not in gate]
    rng=random.Random(611050);rng.shuffle(gate);rng.shuffle(rest)
    core.write_json(OUT/'manifest.json',dict(cells=gate+rest,gate_ids=[c['cell_id'] for c in gate],
                    source_hashes=sources(),frozen_at=time.time(),context=context,diagnosis=diagnosis,recipe=recipe,
                    request_parameters=core.PARAMS,base_url=core.BASE_URL,planned_calls_max=24,
                    initial_cache_entries=len(cache),package_versions=original_manifest['package_versions'],python=sys.executable))
    print(json.dumps(dict(prepared=True,planned=24,cached_programs=len(cache),
                         neighbor_public=preflight['neighbor']['public'],new_seed_fits=1)),flush=True)


def apply_edits(state,edits):
    if not isinstance(edits,list) or len(edits)>8:raise ValueError('edits must be a list of at most eight objects.')
    original=(OUT/'seeds'/f'{state}.py').read_text()
    code=original
    for edit in edits:
        if not isinstance(edit,dict) or set(edit)!={'old','new'}:raise ValueError('An edit must have exactly old/new.')
        old,new=edit['old'],edit['new']
        if not isinstance(old,str) or not old or not isinstance(new,str) or max(len(old),len(new))>20000:
            raise ValueError('Edit strings must be bounded strings with nonempty old.')
        if code.count(old)!=1:raise ValueError('Old substring must match exactly once.')
        code=code.replace(old,new,1)
    if len(code)>50000:raise ValueError('Patched program exceeds 50000 characters.')
    module=ast.parse(code);compile(module,'<patch>','exec')
    if not any(isinstance(n,ast.FunctionDef) and n.name=='featurize' for n in module.body):
        raise ValueError('Keep the top-level featurize function.')
    runtime,key=provision(code)
    _,original_key=provision(original)
    return runtime,key,key==original_key


def parse_and_evaluate(cell,reply,cache):
    row={k:v for k,v in cell.items() if k!='payload'};row.update(reply)
    row.update(patch_valid=False,execution=dict(execution_valid=False,error='No complete structured patch.'))
    if reply.get('status')!='response' or reply.get('finish_reason')=='length':return row
    try:
        patch=json.loads(reply.get('text',''))
        if not isinstance(patch,dict) or set(patch)!={'edits'}:raise ValueError('Return exactly an edits list.')
        code,key,identity=apply_edits(cell['state'],patch['edits'])
        row.update(patch_valid=True,edits=patch['edits'],program_ast_sha256=key,code_identity=identity)
        (OUT/'programs').mkdir(exist_ok=True)
        path=OUT/'programs'/(cell['cell_id'].replace(':','_')+'.py');path.write_text(code)
        row.update(program_file=str(path.relative_to(OUT)),program_sha256=core.digest(path))
        reused=key in cache
        if not reused:
            cache[key]=features.evaluate(code,'ast_'+key[:20])
            core.write_json(OUT/'evaluation_cache.json',cache)
        row.update(evaluation_reused=reused,execution=cache[key])
    except (ValueError,TypeError,SyntaxError) as exc:
        row['execution']=dict(execution_valid=False,error=type(exc).__name__+': '+str(exc)[:400])
    return row


def run():
    with (OUT/'run.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        manifest=json.loads((OUT/'manifest.json').read_text())
        delivery.run_cells({**manifest,'cells':[c for c in manifest['cells'] if c['cell_id'] in manifest['gate_ids']]})
        rows={r['cell_id']:r for r in core.records(OUT/'runs.jsonl')}
        if not any(rows[k]['patch_valid'] and rows[k]['execution']['execution_valid'] for k in manifest['gate_ids']):
            core.write_json(OUT/'screen_stop.json',dict(reason='No valid patch predictor in the four-arm delivery block.',unrun_calls=20))
            analyze();return
        delivery.run_cells(manifest)
        analyze()


def analyze():
    import numpy as np
    manifest=json.loads((OUT/'manifest.json').read_text());core.verify(manifest)
    rows,starts=core.records(OUT/'runs.jsonl'),core.records(OUT/'started.jsonl')
    expected={c['cell_id']:c for c in manifest['cells']};ids={r['cell_id'] for r in rows}
    assert len(ids)==len(rows)==len(starts) and ids=={s['cell_id'] for s in starts}
    assert all(r['payload_sha256']==expected[r['cell_id']]['payload_sha256'] for r in rows+starts)
    assert manifest['frozen_at']<min(s['started_at'] for s in starts)
    if len(rows)!=24:assert len(rows)==4 and ids==set(manifest['gate_ids']) and (OUT/'screen_stop.json').exists()
    labels=json.loads((ASSETS/'evaluator_labels.json').read_text());preflight=json.loads((OUT/'preflight.json').read_text())
    originals={k:np.load(OUT/v['features_file'],allow_pickle=False) for k,v in preflight.items()}
    outputs=[]
    for row in rows:
        item={k:row.get(k) for k in ['cell_id','state','arm','draw','status','finish_reason','usage','patch_valid',
                                    'edits','code_identity','evaluation_reused','program_ast_sha256']}
        ex=row['execution'];item.update(ex)
        if row['patch_valid']:
            assert core.digest(OUT/row['program_file'])==row['program_sha256']
            if row['state']=='neighbor':item['neighbor_probe']=helper_probe((OUT/row['program_file']).read_text())
        for key in ['features','predictions']:
            if key+'_file' in ex:assert core.digest(OUT/ex[key+'_file'])==ex[key+'_sha256']
        if ex['execution_valid']:
            matrix=np.load(OUT/ex['features_file'],allow_pickle=False);original=originals[row['state']]
            item.update(final=core.metric(OUT/ex['predictions_file'],labels['final_y'],256,768),
                        feature_matrix_preserved=bool(matrix.shape==original.shape and np.array_equal(matrix,original)))
        outputs.append(item)
    by_id={x['cell_id']:x for x in outputs};contrasts=[];factorial=[]
    for state in STATES:
        for draw in range(2):
            for left,right in [('D','N'),('R','N'),('DR','D'),('DR','R')]:
                keys=[f'patch:{state}:{a}:{draw}' for a in [left,right]]
                if not all(k in by_id for k in keys):continue
                a,b=[by_id[k] for k in keys];both=a['execution_valid'] and b['execution_valid']
                contrasts.append(dict(state=state,draw=draw,contrast=left+'-'+right,both_predictors_valid=both,
                                 delivery_delta=int(a['execution_valid'])-int(b['execution_valid']),
                                 final_mae_delta=a['final']['mae']-b['final']['mae'] if both else None))
            cells={arm:by_id.get(f'patch:{state}:{arm}:{draw}') for arm in ARMS}
            if all(c and c['execution_valid'] for c in cells.values()):
                n,d,r,dr=[cells[a]['final']['mae'] for a in ARMS]
                factorial.append(dict(state=state,draw=draw,diagnosis_main_delta=((d-n)+(dr-r))/2,
                                 recipe_main_delta=((r-n)+(dr-d))/2,interaction_delta=dr-d-r+n))
    seeds={k:dict(public=v['public'],final=core.metric(OUT/v['predictions_file'],labels['final_y'],256,768))
           for k,v in preflight.items()}
    cache=json.loads((OUT/'evaluation_cache.json').read_text())
    result=dict(outputs=outputs,seeds=seeds,contrasts=contrasts,complete_state_factorial=factorial,
                calls=len(rows),unrun=24-len(rows),patch_valid=sum(x['patch_valid'] for x in outputs),
                valid_predictors=sum(x['execution_valid'] for x in outputs),
                distinct_new_evaluations=len(cache)-manifest['initial_cache_entries'],
                prompt_tokens=sum(r.get('usage',{}).get('prompt_tokens',0) for r in rows),
                completion_tokens=sum(r.get('usage',{}).get('completion_tokens',0) for r in rows),
                interpretation='Three selected natural program states on one development property split, free edit locations; diagnosis/recipe bundles and repeated draws do not establish a general mechanism.')
    core.write_json(OUT/'analysis.json',result)
    core.write_json(OUT/'completion_audit.json',dict(started=len(starts),recorded=len(rows),unresolved=[],
                    source_hashes_match=True,payload_hashes_match=True,feature_prediction_hashes_match=True,
                    frozen_before_first_start=True,manifest_sha256=core.digest(OUT/'manifest.json'),
                    runs_sha256=core.digest(OUT/'runs.jsonl'),analysis_sha256=core.digest(OUT/'analysis.json')))
    print(json.dumps(dict(completed=len(rows),valid=result['valid_predictors'],new_evaluations=result['distinct_new_evaluations'])),flush=True)


if __name__=='__main__':
    configure();command=sys.argv[1]
    if command=='prepare':prepare()
    elif command=='run':run()
    elif command=='analyze':analyze()
    else:raise ValueError(command)
