#!/usr/bin/env python3
"""Independent zero-call reconstruction of the EEG shared-state experiment."""

import hashlib
import json
from pathlib import Path
import struct
import time
import zlib

import numpy as np
from threadpoolctl import threadpool_limits


REPO=Path(__file__).resolve().parents[2]
OUT=REPO/'paper/analysis/results/prior_eeg_agent_calibration_raw'
CACHE=REPO.parent/'.cache/egab-prior-eeg-source'
REGIMES=(4,12,80)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def payload_hash(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True).encode()).hexdigest()


def rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def close(a,b):
    if a is None or b is None:
        assert a is None and b is None
    else:
        np.testing.assert_allclose(a,b,rtol=1e-10,atol=1e-11)


def score(p,y,scale,template):
    mse=np.mean((p-y)**2,axis=(1,2))
    correlation=lambda a,b:None if a.std()<1e-12 else float(np.corrcoef(a.ravel(),b.ravel())[0,1])
    return dict(normalized_rmse=float(np.sqrt(mse.mean())/scale),rmse=float(np.sqrt(mse.mean())),
        mae=float(np.mean(np.abs(p-y))),per_stimulus_mse=mse.tolist(),pearson=correlation(p,y),
        residual_pearson=correlation(p-template,y-template))


def main():
    initial=json.loads((OUT/'initial_manifest.json').read_text())
    preflight=json.loads((OUT/'preflight.json').read_text())
    references=json.loads((OUT/'reference_manifest.json').read_text())
    analysis=json.loads((OUT/'analysis.json').read_text())
    completion=json.loads((OUT/'completion_audit.json').read_text())
    assert preflight['passed'] and preflight['final_targets_absent']
    for p,h in initial['source_hashes'].items():assert sha(REPO/p)==h
    for p,h in {**initial['asset_hashes'],**initial['source_evidence']}.items():assert sha(OUT/p)==h
    assert references['source_hashes']==initial['source_hashes']
    assert completion['analysis_sha256']==sha(OUT/'analysis.json')
    assert completion['runs_sha256']==sha(OUT/'runs.jsonl')
    assert completion['initial_manifest_sha256']==sha(OUT/'initial_manifest.json')
    assert completion['references_sha256']==sha(OUT/'reference_manifest.json')
    starts,runs=rows(OUT/'started.jsonl'),rows(OUT/'runs.jsonl')
    ids={r['cell_id'] for r in runs}
    assert len(runs)==len(starts)==len(ids) and ids=={r['cell_id'] for r in starts}
    assert references['frozen_at']<min(s['started_at'] for s in starts)
    manifests=[initial]
    if (OUT/'revision_manifest.json').exists():
        revision=json.loads((OUT/'revision_manifest.json').read_text());manifests.append(revision)
        assert len(runs)==20 and revision['source_hashes']==initial['source_hashes']
        initial_rows=[r for r in runs if r['cell_id'].startswith('initial:')]
        raw=''.join(json.dumps(r,allow_nan=False)+'\n' for r in initial_rows)
        assert hashlib.sha256(raw.encode()).hexdigest()==revision['initial_runs_sha256']
        assert revision['parent_manifest_sha256']==sha(OUT/'initial_manifest.json')
    else:
        assert len(runs)==4 and (OUT/'service_stop.json').exists()
    cells={c['cell_id']:c for m in manifests for c in m['cells']}
    assert set(cells)==ids
    for r in starts+runs:
        c=cells[r['cell_id']]
        assert r['payload_sha256']==c['payload_sha256']==payload_hash(c['payload'])
        assert c['payload']['model']=='deepseek-flash' and c['payload']['max_tokens']==8192
    native={}
    for key,prov in initial['prefix_provenance'].items():
        blob=(CACHE/prov['path']).read_bytes();assert hashlib.sha256(blob).hexdigest()==prov['sha256']
        assert sha(CACHE/prov['tail_path'])==prov['tail_sha256']
        h=struct.unpack_from('<4s5H3I2H',blob);assert h[0]==b'PK\x03\x04' and h[3]==8
        raw=zlib.decompressobj(-15).decompress(blob[30+h[-2]+h[-1]:])
        preamble=prov['numeric_preamble'];offset=preamble['raw_offset']
        assert hashlib.sha256(raw[:offset]).hexdigest()==preamble['prefix_header_sha256']
        n=512 if key.endswith('training') else 72
        shape=(n,)+tuple(preamble['native_shape'][1:])
        native[key]=np.frombuffer(raw,dtype='<f8',offset=offset,count=int(np.prod(shape))).reshape(shape).copy()
    expected_fields={'train_source','train_target','validation_source','validation_target',
                     'calibration_source','calibration_target','query_4','query_12','query_80'}
    data_by_direction={}
    for src,dst in [('05','06'),('06','05')]:
        direction=src+'_to_'+dst
        data=np.load(OUT/'assets'/(direction+'_agent.npz'),allow_pickle=False);data_by_direction[direction]=data
        assert set(data.files)==expected_fields
        for sub,role in [(src,'source'),(dst,'target')]:
            np.testing.assert_array_equal(data['train_'+role],native[sub+'_training'][:384])
            np.testing.assert_array_equal(data['validation_'+role],native[sub+'_training'][384:512])
            np.testing.assert_array_equal(data['calibration_'+role],native[sub+'_test'][:24])
        order=np.argsort(np.random.default_rng(611094).random((24,80)),axis=1)
        for r in REGIMES:
            expected=native[src+'_test'][48:72][np.arange(24)[:,None],order[:,:r]]
            np.testing.assert_array_equal(data['query_'+str(r)],expected)
        truth=np.load(OUT/'assets'/(direction+'_final_targets.npy'),allow_pickle=False)
        np.testing.assert_array_equal(truth,native[dst+'_test'][48:72].mean(1))
    assert not set(initial['calibration_indices'])&set(initial['final_indices'])
    byid={r['cell_id']:r for r in runs}
    if len(manifests)==2:
        for direction in ['05_to_06','06_to_05']:
            for draw in [0,1]:
                parent=byid[f'initial:{direction}:{draw}']
                public={k:v for k,v in parent['execution'].items() if k in ['execution_valid','error','public','public_aggregate']}
                bases=[]
                for arm in ['N','S','C','K']:
                    c=cells[f'revision:{direction}:{draw}:{arm}']
                    assert c['parent_cell_id']==parent['cell_id']
                    assert c['parent_program_sha256']==hashlib.sha256((parent['code'] or '').encode()).hexdigest()
                    assert c['public_feedback_sha256']==payload_hash(public)
                    messages=c['payload']['messages'];assert messages[0]['content']==initial['system']
                    expected=(initial['context']+'\nCurrent candidate:\n'+(parent['code'] or '(No complete initial program.)')
                        +'\nPublic feedback:\n'+json.dumps(public)+'\nOptional material:\n'+initial['materials'][arm]
                        +'\nReturn the full revised program. Actual revisions are evaluated, including regressions.')
                    assert messages[1]['content']==expected
                    start=next(s for s in starts if s['cell_id']==c['cell_id'])
                    assert manifests[1]['frozen_at']<start['started_at']
    results={r['cell_id']:r for r in analysis['outputs']}
    metrics_by_id={}
    verified=0
    for row in runs:
        ex=row['execution'];r=results[row['cell_id']]
        assert r['status']==row['status'] and r['execution_valid']==ex['execution_valid']
        if not ex['execution_valid']:continue
        path=OUT/ex['prediction_file'];assert sha(path)==ex['prediction_sha256']
        program=OUT/'programs'/(row['cell_id'].replace(':','_')+'.py')
        assert program.read_text()==row['code']
        saved=np.load(path,allow_pickle=False);assert set(saved.files)=={p+'_'+str(r) for p in ['public','final'] for r in REGIMES}
        data=data_by_direction[row['direction']]
        truth=np.load(OUT/'assets'/(row['direction']+'_final_targets.npy'),allow_pickle=False)
        scale=float(data['train_target'].mean(1).std());template=data['train_target'].mean((0,1))
        final={}
        for regime in REGIMES:
            for phase,y in [('public',data['calibration_target'].mean(1)),('final',truth)]:
                p=saved[phase+'_'+str(regime)];assert p.shape==(24,17,100) and np.isfinite(p).all()
                m=score(p,y,scale,template)
                recorded=ex['public'][str(regime)] if phase=='public' else r['regimes'][str(regime)]
                for k,v in recorded.items():close(v,m[k])
                if phase=='final':final[str(regime)]=m
                verified+=1
        close(r['aggregate_normalized_rmse'],float(np.mean([m['normalized_rmse'] for m in final.values()])))
        close(ex['public_aggregate'],float(np.mean([m['normalized_rmse'] for m in ex['public'].values()])))
        metrics_by_id[row['cell_id']]=final
    for path,h in references['prediction_files'].items():
        assert sha(OUT/path)==h
        direction='05_to_06' if '05_to_06' in path else '06_to_05'
        data=data_by_direction[direction];scale=float(data['train_target'].mean(1).std())
        truth=np.load(OUT/'assets'/(direction+'_final_targets.npy'),allow_pickle=False)
        pred=np.load(OUT/path,allow_pickle=False);recorded=analysis['references'][path]
        for r in REGIMES:
            m=score(pred['final_'+str(r)],truth,scale,data['train_target'].mean((0,1)))
            for k,v in recorded['regimes'][str(r)].items():close(v,m[k])
            verified+=1
        close(recorded['aggregate_normalized_rmse'],float(np.mean([m['normalized_rmse'] for m in recorded['regimes'].values()])))
    for direction,choices in references['choices'].items():
        scores=references['candidate_scores'][direction];order=list(scores)
        raw=min(order,key=lambda n:(scores[n]['validation_normalized_mse'],order.index(n)))
        for r in REGIMES:
            matched=min(order,key=lambda n:(scores[n]['calibration'][str(r)],order.index(n)))
            assert choices[str(r)]==dict(template='template',unconditional_source='centered_full__10000',
                source_condition='centered_full__10000' if r>=11 else 'template',raw_validation=raw,matched_calibration=matched)
    bootstrap=[]
    for contrast in analysis['contrasts']:
        a,b=contrast['contrast'].split('-');direction=contrast['direction'];draw=contrast['draw']
        aid,bid=[f'revision:{direction}:{draw}:{arm}' for arm in [a,b]]
        valid=results[aid]['execution_valid'] and results[bid]['execution_valid']
        assert valid==contrast['complete']
        assert contrast['delivery_delta']==int(results[aid]['execution_valid'])-int(results[bid]['execution_valid'])
        if not valid:
            assert contrast['aggregate_delta'] is None;continue
        close(contrast['aggregate_delta'],results[aid]['aggregate_normalized_rmse']-results[bid]['aggregate_normalized_rmse'])
        for r in REGIMES:
            close(contrast['regime_deltas'][str(r)],metrics_by_id[aid][str(r)]['normalized_rmse']-metrics_by_id[bid][str(r)]['normalized_rmse'])
        if contrast['contrast'] not in ['K-N','K-C']:continue
        scale=float(data_by_direction[direction]['train_target'].mean(1).std())
        idx=np.random.default_rng(611097).integers(0,24,(2000,24))
        differences=[]
        for r in REGIMES:
            aa=np.array(metrics_by_id[aid][str(r)]['per_stimulus_mse']);bb=np.array(metrics_by_id[bid][str(r)]['per_stimulus_mse'])
            diff=(np.sqrt(aa[idx].mean(1))-np.sqrt(bb[idx].mean(1)))/scale;differences.append(diff)
        avg=np.mean(differences,axis=0)
        bootstrap.append(dict(direction=direction,draw=draw,contrast=contrast['contrast'],
            aggregate_delta=contrast['aggregate_delta'],conditional_95_interval=np.quantile(avg,[.025,.975]).tolist(),
            interpretation='Within-stimulus resampling of one shared state; not independent-agent/task inference.'))
    prompt=sum(r.get('usage',{}).get('prompt_tokens',0) for r in runs)
    completion_tokens=sum(r.get('usage',{}).get('completion_tokens',0) for r in runs)
    assert analysis['prompt_tokens']==prompt and analysis['completion_tokens']==completion_tokens
    assert analysis['calls']==len(runs) and analysis['valid_programs']==len(metrics_by_id)
    result=dict(passed=True,requests=len(runs),unresolved_intents=[],prefixes_verified=4,
        shared_revision_blocks=4 if len(manifests)==2 else 0,valid_programs=len(metrics_by_id),
        scored_prediction_sets=verified,worker_input_final_targets_absent=True,refits=0,llm_calls=0,
        audit_script_sha256=sha(Path(__file__)),result_hashes={p:sha(OUT/p) for p in
        ['initial_manifest.json','reference_manifest.json','analysis.json','runs.jsonl','completion_audit.json']},
        limits='Static worker gate is not OS isolation; no independent reexecution of generated models or refitting of reference maps.')
    (OUT/'independent_audit.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    (OUT/'conditional_bootstrap.json').write_text(json.dumps(dict(seed=611097,resamples=2000,contrasts=bootstrap),indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ['result_hashes','audit_script_sha256']}))


if __name__=='__main__':
    with threadpool_limits(limits=1):main()
