#!/usr/bin/env python3
"""Frozen zero-call block masks with three new fixed-regressor fits."""
import json
import os
from pathlib import Path
import sys
import time

import run_prior_real_science_screen as core

PARENT = core.HERE/'results/prior_feature_realization_raw'
OUT = core.HERE/'results/prior_representation_ablation_raw'
PROTOCOL = core.REPO/'docs/prior-representation-ablation-protocol.md'
VARIANTS = ['zero_composition','zero_density','zero_both']


def sources():
    names = ['initial_manifest.json','preflight.json','screen_stop.json','completion_audit.json','analysis.json',
             'assets/agent_data.json','assets/evaluator_labels.json',
             'features/reference_geometry.npy','features/reference_domain.npy',
             'predictions/reference_geometry.npy','predictions/reference_domain.npy']
    return {str(p):core.digest(p) for p in
            [Path(__file__).resolve(),Path(core.__file__),PROTOCOL,
             core.HERE/'run_prior_feature_realization.py']+[PARENT/n for n in names]}


def prepare():
    assert not (OUT/'manifest.json').exists()
    preflight = json.loads((PARENT/'preflight.json').read_text())
    stop = json.loads((PARENT/'screen_stop.json').read_text())
    assert stop['unrun_revision_calls']==20
    from matminer.featurizers.composition import ElementProperty
    from matminer.featurizers.structure import DensityFeatures
    composition_labels = ElementProperty.from_preset('magpie').feature_labels()
    density_labels = DensityFeatures().feature_labels()
    assert len(composition_labels)==132 and len(density_labels)==3
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/'predictions').mkdir(exist_ok=True)
    core.write_json(OUT/'manifest.json',dict(frozen_at=time.time(),source_hashes=sources(),
                    variants=VARIANTS,reference_parameters=preflight['domain']['actual_regressor_parameters'],
                    composition_labels=composition_labels,density_labels=density_labels,
                    model_calls=0,new_fits=3,selection_basis='Prior cases and public preflight; final scores not inspected.'))
    print(json.dumps({'prepared':True,'new_fits':3,'model_calls':0}),flush=True)


def run():
    import numpy as np
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.impute import SimpleImputer
    manifest = json.loads((OUT/'manifest.json').read_text())
    assert manifest['source_hashes']==sources()
    os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    data = json.loads((PARENT/'assets/agent_data.json').read_text())
    original = np.load(PARENT/'features/reference_domain.npy',allow_pickle=False)
    assert original.shape==(2268,135)
    existing = {r['variant']:r for r in core.records(OUT/'fits.jsonl')}
    for variant in manifest['variants']:
        if variant in existing:
            assert core.digest(OUT/existing[variant]['prediction_file'])==existing[variant]['prediction_sha256']
            continue
        started = time.monotonic()
        x = original.copy()
        if variant in ['zero_composition','zero_both']: x[:,:132]=0
        if variant in ['zero_density','zero_both']: x[:,132:]=0
        zero_columns = int(np.all(x[:1500]==0,axis=0).sum())
        x[~np.isfinite(x)]=np.nan
        imputer = SimpleImputer(strategy='median',keep_empty_features=True)
        train = imputer.fit_transform(x[:1500]);query = imputer.transform(x[1500:])
        model = RandomForestRegressor(**manifest['reference_parameters'])
        model.fit(train,np.asarray(data['train_y'],dtype=float))
        prediction = np.asarray(model.predict(query),dtype=float)
        assert prediction.shape==(768,) and np.isfinite(prediction).all()
        path = OUT/'predictions'/f'{variant}.npy'
        np.save(path,prediction,allow_pickle=False)
        record = dict(variant=variant,prediction_file=str(path.relative_to(OUT)),
                      prediction_sha256=core.digest(path),features=135,training_all_zero_columns=zero_columns,
                      actual_parameters=model.get_params(deep=False),cpu_affinity_count=len(os.sched_getaffinity(0)),
                      fit_seconds=time.monotonic()-started)
        core.append(OUT/'fits.jsonl',record)
    analyze()


def analyze():
    import numpy as np
    manifest = json.loads((OUT/'manifest.json').read_text())
    assert manifest['source_hashes']==sources()
    records = core.records(OUT/'fits.jsonl')
    assert len(records)==3 and {r['variant'] for r in records}==set(VARIANTS)
    assert all(r['actual_parameters']==manifest['reference_parameters'] and
               r['cpu_affinity_count']==1 and r['features']==135 for r in records)
    paths = {name:PARENT/'predictions'/f'reference_{name}.npy' for name in ['geometry','domain']}
    for record in records:
        path = OUT/record['prediction_file']
        assert core.digest(path)==record['prediction_sha256']
        paths[record['variant']]=path
    labels = json.loads((PARENT/'assets/evaluator_labels.json').read_text())
    outputs = {name:dict(public=core.metric(path,labels['public_y'],0,256),
                        final=core.metric(path,labels['final_y'],256,768),
                        prediction_file=str(path),prediction_sha256=core.digest(path)) for name,path in paths.items()}
    target = np.asarray(labels['final_y'])
    full_error = np.abs(np.load(paths['domain'],allow_pickle=False)[256:]-target)
    contrasts = []
    for name in ['geometry']+VARIANTS:
        other_error = np.abs(np.load(paths[name],allow_pickle=False)[256:]-target)
        delta = full_error-other_error
        contrasts.append(dict(contrast='domain-'+name,mae_delta=float(delta.mean()),
                         record_wins=int((delta<0).sum()),record_losses=int((delta>0).sum()),
                         record_ties=int((delta==0).sum())))
    result = dict(outputs=outputs,contrasts=contrasts,model_calls=0,new_fits=3,
                  fixed_regressor_parameters_match=True,feature_width_preserved=True,
                  interpretation='Representation utility under block masking, not an agent prior effect; one development split.')
    core.write_json(OUT/'analysis.json',result)
    core.write_json(OUT/'completion_audit.json',dict(source_hashes_match=True,prediction_hashes_match=True,
                    fits=3,model_calls=0,manifest_sha256=core.digest(OUT/'manifest.json'),
                    fits_sha256=core.digest(OUT/'fits.jsonl'),analysis_sha256=core.digest(OUT/'analysis.json')))
    print(json.dumps({k:{'mae':v['final']['mae'],'rmse':v['final']['rmse']} for k,v in outputs.items()}),flush=True)


if __name__=='__main__':
    command=sys.argv[1]
    if command=='prepare': prepare()
    elif command=='run': run()
    elif command=='analyze': analyze()
    else: raise ValueError(command)
