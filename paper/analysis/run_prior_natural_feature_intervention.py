#!/usr/bin/env python3
"""One observed constructor correction, width control and row-alignment control."""
import ast
import copy
import json
import os
from pathlib import Path
import sys
import time

import run_prior_real_science_screen as core

PARENT = core.HERE/'results/prior_feature_repair_raw'
OUT = core.HERE/'results/prior_natural_feature_intervention_raw'
PROTOCOL = core.REPO/'docs/prior-natural-feature-intervention-protocol.md'
VARIANTS = ['repair','zero_composition','shuffled_composition']


def source_hashes():
    paths = [Path(__file__).resolve(),Path(core.__file__),PROTOCOL,
             PARENT/'seeds/fallback.py',PARENT/'preflight.json',PARENT/'screen_stop.json',
             PARENT/'analysis.json',PARENT/'completion_audit.json',
             PARENT/'assets/agent_data.json',PARENT/'assets/evaluator_labels.json',
             PARENT/'features/seed_fallback.npy',PARENT/'predictions/seed_fallback.npy',
             OUT/'programs/constructor_repair.py']
    return {str(p):core.digest(p) for p in paths}


def prepare():
    assert not (OUT/'manifest.json').exists()
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/'programs').mkdir(exist_ok=True)
    original = ast.parse((PARENT/'seeds/fallback.py').read_text())
    corrected = copy.deepcopy(original)
    function = next(n for n in corrected.body if isinstance(n,ast.FunctionDef) and n.name=='featurize')
    assignment = next(n for n in function.body if isinstance(n,ast.Assign) and
                      any(isinstance(t,ast.Name) and t.id=='ep' for t in n.targets))
    assert isinstance(assignment.value,ast.Call) and isinstance(assignment.value.func,ast.Name)
    assert assignment.value.func.id=='ElementProperty'
    before = ast.dump(assignment.value,include_attributes=False)
    assignment.value = ast.parse('ElementProperty.from_preset("magpie")',mode='eval').body
    core.write_json(OUT/'constructor_change.json',dict(before=before,after=ast.dump(assignment.value)))
    path = OUT/'programs/constructor_repair.py'
    path.write_text(ast.unparse(ast.fix_missing_locations(corrected))+'\n')
    # The declared constructor replacement is the complete AST difference.
    check = copy.deepcopy(original)
    fn = next(n for n in check.body if isinstance(n,ast.FunctionDef) and n.name=='featurize')
    ep = next(n for n in fn.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='ep' for t in n.targets))
    ep.value = ast.parse('ElementProperty.from_preset("magpie")',mode='eval').body
    assert ast.dump(check,include_attributes=False)==ast.dump(corrected,include_attributes=False)
    preflight = json.loads((PARENT/'preflight.json').read_text())
    assert json.loads((PARENT/'screen_stop.json').read_text())['unrun_calls']==15
    core.write_json(OUT/'manifest.json',dict(source_hashes=source_hashes(),frozen_at=time.time(),
                    variants=VARIANTS,new_fits=3,model_calls=0,permutation_seed=611048,
                    regressor_parameters=preflight['fallback']['actual_regressor_parameters'],
                    constructor_only_ast_change=True,selection='Observed error and earlier development scores.'))
    print(json.dumps(dict(prepared=True,new_fits=3,model_calls=0)),flush=True)


def run():
    import warnings
    warnings.filterwarnings('ignore',category=UserWarning)
    import numpy as np
    from pymatgen.core import Structure
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.impute import SimpleImputer
    from matminer.featurizers.base import BaseFeaturizer
    manifest = json.loads((OUT/'manifest.json').read_text())
    assert manifest['source_hashes']==source_hashes()
    assert not (OUT/'fits.jsonl').exists(), 'Do not silently repeat completed fits.'
    os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    BaseFeaturizer.n_jobs = property(lambda self:1)
    data = json.loads((PARENT/'assets/agent_data.json').read_text())
    structures = [Structure.from_dict(s) for s in data['train_structures']+data['query_structures']]
    ns = {'__name__':'candidate'}
    exec(compile((OUT/'programs/constructor_repair.py').read_text(),'<constructor-repair>','exec'),ns)
    repaired = np.asarray(ns['featurize'](structures),dtype=float)
    original = np.load(PARENT/'features/seed_fallback.npy',allow_pickle=False)
    assert original.shape==(2268,48) and repaired.shape==(2268,165)
    assert np.isfinite(repaired).all() and np.array_equal(repaired[:,132:],original[:,15:])
    assert not np.count_nonzero(original[:,:15]) and np.count_nonzero(repaired[:,:132])>0
    rng = np.random.default_rng(manifest['permutation_seed'])
    permutations = np.concatenate([rng.permutation(stop-start)+start for start,stop in [(0,1500),(1500,1756),(1756,2268)]])
    assert len(np.unique(permutations))==2268
    core.write_json(OUT/'permutation.json',dict(seed=manifest['permutation_seed'],row_indices=permutations.tolist()))
    (OUT/'features').mkdir(exist_ok=True);(OUT/'predictions').mkdir(exist_ok=True)
    for variant in VARIANTS:
        began = time.monotonic()
        matrix = repaired.copy()
        if variant=='zero_composition': matrix[:,:132]=0
        elif variant=='shuffled_composition': matrix[:,:132]=repaired[permutations,:132]
        assert np.array_equal(matrix[:,132:],original[:,15:])
        fpath = OUT/'features'/f'{variant}.npy'
        np.save(fpath,matrix,allow_pickle=False)
        imputer = SimpleImputer(strategy='median',keep_empty_features=True)
        train = imputer.fit_transform(matrix[:1500]);query = imputer.transform(matrix[1500:])
        model = RandomForestRegressor(**manifest['regressor_parameters'])
        model.fit(train,np.asarray(data['train_y'],dtype=float))
        prediction = np.asarray(model.predict(query),dtype=float)
        assert prediction.shape==(768,) and np.isfinite(prediction).all()
        ppath = OUT/'predictions'/f'{variant}.npy'
        np.save(ppath,prediction,allow_pickle=False)
        core.append(OUT/'fits.jsonl',dict(variant=variant,features=165,cpu_affinity_count=len(os.sched_getaffinity(0)),
                    actual_parameters=model.get_params(deep=False),
                    feature_file=str(fpath.relative_to(OUT)),feature_sha256=core.digest(fpath),
                    prediction_file=str(ppath.relative_to(OUT)),prediction_sha256=core.digest(ppath),
                    training_zero_columns=int(np.all(matrix[:1500]==0,axis=0).sum()),
                    fit_seconds=time.monotonic()-began))
    core.write_json(OUT/'feature_audit.json',dict(constructor_only_ast_change=True,structural_block_exactly_preserved=True,
                    original_composition_all_zero=True,repaired_composition_nonzero=True,
                    composition_width=132,structural_width=33,variants_width=165,
                    permutations_within_each_split=True,permutation_sha256=core.digest(OUT/'permutation.json')))
    analyze()


def analyze():
    import numpy as np
    manifest = json.loads((OUT/'manifest.json').read_text())
    assert manifest['source_hashes']==source_hashes()
    records = core.records(OUT/'fits.jsonl')
    assert len(records)==3 and {r['variant'] for r in records}==set(VARIANTS)
    assert all(r['features']==165 and r['cpu_affinity_count']==1 and
               r['actual_parameters']==manifest['regressor_parameters'] for r in records)
    labels = json.loads((PARENT/'assets/evaluator_labels.json').read_text())
    outputs = {}
    paths = {'original':PARENT/'predictions/seed_fallback.npy'}
    for record in records:
        for prefix in ['feature','prediction']:
            assert core.digest(OUT/record[prefix+'_file'])==record[prefix+'_sha256']
        paths[record['variant']] = OUT/record['prediction_file']
    for name,path in paths.items():
        outputs[name] = dict(public=core.metric(path,labels['public_y'],0,256),
                            final=core.metric(path,labels['final_y'],256,768),
                            prediction_file=str(path),prediction_sha256=core.digest(path))
    target = np.asarray(labels['final_y'])
    repaired_error = np.abs(np.load(paths['repair'],allow_pickle=False)[256:]-target)
    contrasts = []
    for name in ['original','zero_composition','shuffled_composition']:
        other_error = np.abs(np.load(paths[name],allow_pickle=False)[256:]-target)
        delta = repaired_error-other_error
        contrasts.append(dict(contrast='repair-'+name,mae_delta=float(delta.mean()),
                         record_wins=int((delta<0).sum()),record_losses=int((delta>0).sum()),record_ties=int((delta==0).sum())))
    result = dict(outputs=outputs,contrasts=contrasts,new_fits=3,model_calls=0,
                  interpretation='Constructor intervention on selected natural feature code with authored width/alignment controls; not agent text transfer.')
    core.write_json(OUT/'analysis.json',result)
    core.write_json(OUT/'completion_audit.json',dict(source_hashes_match=True,feature_prediction_hashes_match=True,
                    fixed_regressor_parameters_match=True,constructor_only_ast_change=True,structural_block_exactly_preserved=True,
                    new_fits=3,model_calls=0,manifest_sha256=core.digest(OUT/'manifest.json'),
                    fits_sha256=core.digest(OUT/'fits.jsonl'),analysis_sha256=core.digest(OUT/'analysis.json')))
    print(json.dumps({k:v['final'] for k,v in outputs.items()}),flush=True)


if __name__=='__main__':
    command=sys.argv[1]
    if command=='prepare':prepare()
    elif command=='run':run()
    elif command=='analyze':analyze()
    else:raise ValueError(command)
