#!/usr/bin/env python3
"""Frozen shared-state free-program EEG prior/calibration development experiment."""

import argparse
import ast
from concurrent.futures import ThreadPoolExecutor, as_completed
import fcntl
import hashlib
import json
import os
from pathlib import Path
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import zlib

import numpy as np
from threadpoolctl import threadpool_limits

import run_prior_eeg_admission as eeg
import run_prior_real_science_screen as llm


OUT = eeg.REPO / 'paper/analysis/results/prior_eeg_agent_calibration_raw'
PROTOCOL = eeg.REPO / 'docs/prior-eeg-agent-calibration-protocol.md'
TRANSFER = eeg.REPO / 'paper/analysis/results/prior_eeg_condition_transfer_raw'
SUBJECTS = {
    '05': dict(file_id='62f6b7085775130b6bf252d5', size=1072655693,
               sha256='d353e154e840ff9c07b2de19db2105626df4bc556313365cff392dd56d8df40e'),
    '06': dict(file_id='62f6bfd521d7ec0d50c70d92', size=1072667739,
               sha256='2aa40414e495b44e57ab98c345b19085c769d14b4ba3704ba6fdf99dfc40060f'),
}
REGIMES = (4, 12, 80)
ARMS = ('N', 'S', 'C', 'K')
PARAMS = dict(model='deepseek-flash', temperature=.6, max_tokens=8192)
SYSTEM = ('Return only a complete Python program, bare code or one Python code fence. '
          'Define fit_predict(train_source, train_target, validation_source, validation_target, '
          'calibration_source, calibration_target, query_source). Include imports. '
          'The task overrides optional material. Use only supplied arrays. '
          'No filesystem, network, subprocess, external datasets, installation, eval or exec. '
          'Use one CPU thread and train-only fitted normalization. '
          'Return finite target-unit EEG predictions; no printing or plotting.')
CONTEXT = '''Predict a target subject's EEG from a different source subject's EEG.
All arrays have stimulus, repetition, channel, time axes. Train and validation
have 4 repeats, 17 channels and 100 timepoints. Train has 384 paired stimuli;
validation has 128 paired stimuli. Public calibration has 24 paired stimuli,
80 repeats per subject. query_source has 24 stimuli and r repeats, where
r is 4, 12 or 80. The function is independently invoked in each regime.
The desired target is the mean of its 80 query repetitions. Query target
signals are unavailable. Return shape (24,17,100), in original target units.
Use affine linear prediction, a training mean template, or data-derived selection
or shrinkage among affine predictors. You may choose any legal implementation
and hyperparameters. Fit learned prediction coefficients on train only.
Both labeled validation and calibration arrays are available for model selection
and diagnostics. This permission and all dimensions apply equally to every arm.
Train-only preprocessing statistics must be reused on other partitions.
Score is the arithmetic mean of RMSE / target-training-standard-deviation across
r=4,12,80. Lower is better. Public feedback supplies each calibration RMSE.
NumPy, SciPy, scikit-learn and threadpoolctl are installed. Use one CPU thread.
Budget is 180 CPU seconds, 240 wall seconds and 8 GiB for all regimes together.
Avoid hardcoded stimulus labels, external data, files, networking and plotting.
The distributed EEG is already preprocessed and upstream whitening uses both
training and test partitions; this task makes no raw-data inductive claim.
'''
SUCCESS = ('Source observations on Sub01/Sub03: train-template-centered full ridge '
           'with alpha 10000 reduced RMSE relative to a target training mean template '
           'by 2.12% and 2.21% on 80-repeat source means. It centers each subject by '
           'its channel/time training template, learns an affine ridge map, and '
           'adds the target training template back. These are source observations, '
           'not target scores or a guaranteed optimal method.')
CONDITION = (SUCCESS + '\nThe same fixed map was worse than the template at four '
             'source repetitions. On those source stimuli with the target fixed at '
             '80 repeats, its crossing occurred at 10.77 and 10.05 source repetitions. '
             'The resulting source-only rule uses the template below 11 repetitions '
             'and centered ridge alpha10000 at or above 11. Repetitions and averaging '
             'precision are method-applicability conditions; this source threshold '
             'is an empirical observation, not a universal identity.')
MATERIALS = dict(N='No optional source material.', S=SUCCESS, C=CONDITION,
    K=CONDITION + '\nA separate Sub02/Sub04 transfer had crossings 16.53 and '
      '14.11; the source 11-repeat threshold made worse predictions near that '
      'boundary. Preserve the relationship but do not assume its numerical '
      'calibration transfers. At the current query repetition count, use the '
      'available labeled high-repeat calibration set to compare each predictor '
      'with the input-independent training template. Subsample calibration source '
      'repetitions to match query precision, while holding its target at the '
      '80-repeat mean. Account for comparison noise, preserve negative results '
      'and fit prediction coefficients only on training stimuli. No current '
      'subject results are supplied by this material.')


def hashes():
    return {str(p.relative_to(eeg.REPO)): eeg.sha(p) for p in
            [Path(__file__), PROTOCOL, Path(eeg.__file__), Path(llm.__file__), eeg.REPO / 'scripts/egab_llm_client.py']}


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def append(path, row):
    with path.open('a') as f:
        f.write(json.dumps(row, allow_nan=False) + '\n')
        f.flush()
        os.fsync(f.fileno())


def decode(subject, part, native):
    tail_path = eeg.CACHE / f'sub{subject}-zip-tail.bin'
    tail = tail_path.read_bytes()
    assert len(tail) == 65536
    end = struct.unpack_from('<4s4H2IH', tail, tail.rfind(b'PK\x05\x06'))
    assert end[3] == end[4] == 3 and end[5] + end[6] == SUBJECTS[subject]['size'] - 22 - end[7]
    pos = end[6] - SUBJECTS[subject]['size'] + len(tail)
    entries = {}
    for _ in range(3):
        h = struct.unpack_from('<4s6H3I5H2I', tail, pos)
        assert h[0] == b'PK\x01\x02'
        name = tail[pos+46:pos+46+h[10]].decode('ascii')
        entries[name] = dict(offset=h[-1], method=h[4], usize=h[9])
        pos += 46 + h[10] + h[11] + h[12]
    path = eeg.CACHE / f'sub{subject}-{part}-prefix.zip-part'
    blob = path.read_bytes()
    assert len(blob) == (32 if part == 'training' else 96) * 1024 * 1024
    h = struct.unpack_from('<4s5H3I2H', blob)
    assert h[0] == b'PK\x03\x04' and h[2] & 1 == 0 and h[3] == 8
    member = blob[30:30+h[-2]].decode('ascii')
    assert member == f'sub-{subject}/preprocessed_eeg_{part}.npy'
    assert entries[member]['usize'] == h[8]
    raw = zlib.decompressobj(-15).decompress(blob[30+h[-2]+h[-1]:])
    offset = native['raw_offset']
    assert hashlib.sha256(raw[:offset]).hexdigest() == native['prefix_header_sha256']
    count = 512 if part == 'training' else 72
    assert (len(raw)-offset)//native['row_bytes'] >= count
    shape = (count,) + tuple(native['native_shape'][1:])
    arr = np.frombuffer(raw, dtype='<f8', offset=offset, count=int(np.prod(shape))).reshape(shape).copy()
    assert np.isfinite(arr).all()
    return arr, dict(path=path.name, sha256=eeg.sha(path), bytes=len(blob), range_start=entries[member]['offset'],
        member=member, tail_path=tail_path.name, tail_sha256=eeg.sha(tail_path), numeric_preamble=native,
        complete_rows=(len(raw)-offset)//native['row_bytes'], full_archive_integrity_verified=False)


def subsets(array):
    order = np.argsort(np.random.default_rng(611094).random((len(array), 80)), axis=1)
    return {str(r): array[np.arange(len(array))[:, None], order[:, :r]].copy() for r in REGIMES}


def cell(cell_id, direction, draw, arm, content):
    payload = dict(**PARAMS, messages=[dict(role='system', content=SYSTEM), dict(role='user', content=content)])
    return dict(cell_id=cell_id, direction=direction, draw=draw, arm=arm,
                payload=payload, payload_sha256=llm.hash_payload(payload))


def prepare():
    assert not OUT.exists(), 'Do not overwrite frozen cohort.'
    admission = json.loads((eeg.OUT / 'manifest.json').read_text())
    for folder in [eeg.OUT, TRANSFER]:
        audit = json.loads((folder / 'endpoint_audit.json').read_text())
        assert audit['passed']
        for name, h in audit['result_hashes'].items():
            assert eeg.sha(folder / name) == h
    arrays, provenance = {}, {}
    for subject in SUBJECTS:
        for part in ['training', 'test']:
            arrays[subject + '_' + part], provenance[subject + '_' + part] = decode(
                subject, part, admission['prefix_provenance']['01_' + part])
    OUT.mkdir(parents=True)
    for folder in ['assets', 'programs', 'predictions']:
        (OUT / folder).mkdir()
    asset_hashes = {}
    for src, dst in [('05', '06'), ('06', '05')]:
        direction = src + '_to_' + dst
        agent = dict(train_source=arrays[src+'_training'][:384], train_target=arrays[dst+'_training'][:384],
            validation_source=arrays[src+'_training'][384:512], validation_target=arrays[dst+'_training'][384:512],
            calibration_source=arrays[src+'_test'][:24], calibration_target=arrays[dst+'_test'][:24])
        for r, q in subsets(arrays[src+'_test'][48:72]).items():
            agent['query_'+r] = q
        path = OUT / 'assets' / (direction + '_agent.npz')
        np.savez_compressed(path, **agent)
        asset_hashes[str(path.relative_to(OUT))] = eeg.sha(path)
        target = OUT / 'assets' / (direction + '_final_targets.npy')
        np.save(target, arrays[dst+'_test'][48:72].mean(1), allow_pickle=False)
        asset_hashes[str(target.relative_to(OUT))] = eeg.sha(target)
    cells = [cell(f'initial:{direction}:{draw}', direction, draw, 'N', CONTEXT + '\nWrite the full program.')
             for direction in ['05_to_06', '06_to_05'] for draw in [0, 1]]
    random.Random(611095).shuffle(cells)
    source_evidence = {}
    for folder, prefix in [(eeg.OUT, 'admission'), (TRANSFER, 'transfer')]:
        for name in ['analysis.json', 'endpoint_audit.json']:
            dest = OUT / 'assets' / (prefix + '_' + name)
            shutil.copyfile(folder / name, dest)
            source_evidence[str(dest.relative_to(OUT))] = eeg.sha(dest)
    eeg.write_json(OUT / 'initial_manifest.json', dict(frozen_at=time.time(), source_hashes=hashes(),
        asset_hashes=asset_hashes, source_evidence=source_evidence, prefix_provenance=provenance,
        archives=SUBJECTS, train_indices=list(range(384)), validation_indices=list(range(384,512)),
        calibration_indices=list(range(24)), final_indices=list(range(48,72)), regimes=REGIMES,
        materials=MATERIALS, context=CONTEXT, system=SYSTEM, cells=cells, planned_calls=20,
        endpoint='Mean of regime normalized RMSEs', request_base_url=llm.BASE_URL, parameters=PARAMS))
    print(json.dumps(dict(prepared=True, subjects=list(SUBJECTS), planned_calls=20)), flush=True)


def metric(pred, truth, scale, template=None):
    d = pred-truth
    result = dict(normalized_rmse=float(np.sqrt(np.mean(d*d))/scale), rmse=float(np.sqrt(np.mean(d*d))),
                  mae=float(np.mean(np.abs(d))), per_stimulus_mse=np.mean(d*d, axis=(1,2)).tolist())
    if template is not None:
        result['pearson'] = eeg.correlation(pred, truth)
        result['residual_pearson'] = eeg.correlation(pred-template, truth-template)
    return result


def static_check(code):
    tree = ast.parse(code)
    imports = {'numpy', 'scipy', 'sklearn', 'threadpoolctl', 'math', 'warnings'}
    forbidden = {'open', 'eval', 'exec', 'compile', '__import__', 'getattr', 'setattr', 'globals', 'locals',
                 'load', 'save', 'savez', 'savez_compressed', 'tofile', 'fromfile', 'read_text', 'write_text',
                 'read_bytes', 'write_bytes', 'loadtxt', 'savetxt', 'genfromtxt', 'memmap'}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            assert all(n.name.split('.')[0] in imports for n in node.names), 'Unsupported import.'
        if isinstance(node, ast.ImportFrom):
            assert node.level == 0 and (node.module or '').split('.')[0] in imports, 'Unsupported import.'
            assert not any(n.name in forbidden for n in node.names), 'Unsupported import action.'
        if isinstance(node, ast.Name):
            assert node.id not in forbidden, 'Unsupported action: ' + node.id
        if isinstance(node, ast.Attribute):
            assert node.attr not in forbidden and not node.attr.startswith('__'), 'Unsupported attribute action.'
    assert any(isinstance(n, ast.FunctionDef) and n.name == 'fit_predict' for n in tree.body), 'Missing fit_predict.'


def worker(request_path, result_path, prediction_path):
    import resource
    resource.setrlimit(resource.RLIMIT_CPU, (180,180))
    resource.setrlimit(resource.RLIMIT_AS, (8*1024**3,8*1024**3))
    request = json.loads(Path(request_path).read_text())
    started = time.monotonic()
    try:
        static_check(request['code'])
        data = np.load(request['data_path'], allow_pickle=False)
        args = [data[k] for k in ['train_source','train_target','validation_source','validation_target',
                                  'calibration_source','calibration_target']]
        ns = {'__name__':'candidate'}
        predictions, feedback = {}, {}
        scale = float(data['train_target'].mean(1).std())
        template = data['train_target'].mean((0,1))
        with threadpool_limits(limits=1):
            exec(compile(request['code'], '<candidate>', 'exec'), ns)
            for r, q in subsets(data['calibration_source']).items():
                p = np.asarray(ns['fit_predict'](*[a.copy() for a in args], q.copy()), dtype=float)
                assert p.shape == (24,17,100) and np.isfinite(p).all(), 'Invalid public prediction shape/values.'
                predictions['public_'+r] = p
                feedback[r] = metric(p, data['calibration_target'].mean(1), scale, template)
            for r in REGIMES:
                q = data['query_'+str(r)]
                p = np.asarray(ns['fit_predict'](*[a.copy() for a in args], q.copy()), dtype=float)
                assert p.shape == (24,17,100) and np.isfinite(p).all(), 'Invalid final prediction shape/values.'
                predictions['final_'+str(r)] = p
        np.savez_compressed(prediction_path, **predictions)
        result = dict(execution_valid=True, public={r:{k:v for k,v in m.items() if k!='per_stimulus_mse'} for r,m in feedback.items()},
                      public_aggregate=float(np.mean([m['normalized_rmse'] for m in feedback.values()])),
                      prediction_file=Path(prediction_path).name)
    except Exception as exc:
        result = dict(execution_valid=False, error=type(exc).__name__ + ': ' + str(exc)[:700])
    result['execution_seconds'] = time.monotonic()-started
    eeg.write_json(Path(result_path),result)


def evaluate(code, direction, name):
    if code is None:
        return dict(execution_valid=False, error='No complete budget-valid program.')
    try:
        static_check(code)
    except Exception as exc:
        return dict(execution_valid=False, error='Static gate: '+type(exc).__name__+': '+str(exc)[:500])
    env = dict(PATH=os.defpath, PYTHONHASHSEED='0', OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1',
               MKL_NUM_THREADS='1', NUMEXPR_NUM_THREADS='1', LOKY_MAX_CPU_COUNT='1')
    with tempfile.TemporaryDirectory(prefix='egab-eeg-agent-') as folder:
        folder = Path(folder)
        # The only task-data file given to the worker excludes final targets.
        agent = folder/'agent.npz'
        shutil.copyfile(OUT/'assets'/(direction+'_agent.npz'), agent)
        request, result, prediction = folder/'request.json', folder/'result.json', folder/'predictions.npz'
        eeg.write_json(request,dict(code=code,data_path=str(agent)))
        try:
            proc = subprocess.run([sys.executable,str(Path(__file__).resolve()),'worker',str(request),str(result),str(prediction)],
                cwd=folder,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=240)
        except subprocess.TimeoutExpired:
            return dict(execution_valid=False,error='Execution wall timeout.')
        if not result.exists() or result.stat().st_size>20000:
            return dict(execution_valid=False,error='Missing worker result.',returncode=proc.returncode)
        outcome=json.loads(result.read_text())
        if outcome['execution_valid']:
            dest=OUT/'predictions'/(name+'.npz')
            shutil.copyfile(prediction,dest)
            outcome.update(prediction_file=str(dest.relative_to(OUT)),prediction_sha256=eeg.sha(dest))
        return outcome


def verify(manifest):
    assert manifest['source_hashes'] == hashes()
    initial=json.loads((OUT/'initial_manifest.json').read_text())
    for name,h in {**initial['asset_hashes'],**initial['source_evidence']}.items():
        assert eeg.sha(OUT/name)==h
    for c in manifest['cells']:
        assert llm.hash_payload(c['payload'])==c['payload_sha256']


def execute(c):
    # Intents are written by the submitting thread before every actual request.
    response=llm.request(c['payload'])
    code=llm.extract(response.get('text','')) if response.get('finish_reason')!='length' else None
    row={k:v for k,v in c.items() if k!='payload'}
    row.update(response)
    row['code']=code
    name=c['cell_id'].replace(':','_')
    if code:
        (OUT/'programs'/(name+'.py')).write_text(code)
    row['execution']=evaluate(code,c['direction'],name)
    return row


def run_cells(manifest):
    verify(manifest)
    done=read_jsonl(OUT/'runs.jsonl')
    starts=read_jsonl(OUT/'started.jsonl')
    done_ids={r['cell_id'] for r in done}
    assert len(done_ids)==len(done) and {r['cell_id'] for r in starts}==done_ids, 'Unresolved intents; do not replay.'
    remaining=[c for c in manifest['cells'] if c['cell_id'] not in done_ids]
    with ThreadPoolExecutor(max_workers=2) as pool:
        pending={}
        for c in remaining:
            append(OUT/'started.jsonl',dict(cell_id=c['cell_id'],payload_sha256=c['payload_sha256'],started_at=time.time()))
            pending[pool.submit(execute,c)]=c
        for future in as_completed(pending):
            row=future.result()
            append(OUT/'runs.jsonl',row)
            print(json.dumps(dict(cell_id=row['cell_id'],status=row['status'],finish_reason=row.get('finish_reason'),
                                 execution_valid=row['execution']['execution_valid'],error=row['execution'].get('error'),
                                 public_aggregate=row['execution'].get('public_aggregate'))),flush=True)


def run():
    with (OUT/'run.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        assert (OUT/'reference_manifest.json').exists(), 'References must precede model calls.'
        initial=json.loads((OUT/'initial_manifest.json').read_text())
        run_cells(initial)
        rows={r['cell_id']:r for r in read_jsonl(OUT/'runs.jsonl')}
        if all(rows[c['cell_id']]['status']!='response' for c in initial['cells']):
            eeg.write_json(OUT/'service_stop.json',dict(reason='All four initial requests fail at service level.',unrun_calls=16))
            analyze()
            return
        path=OUT/'revision_manifest.json'
        if not path.exists():
            cells=[]
            for parent_cell in initial['cells']:
                parent=rows[parent_cell['cell_id']]
                feedback={k:v for k,v in parent['execution'].items() if k in ['execution_valid','error','public','public_aggregate']}
                for arm in ARMS:
                    content=(CONTEXT+'\nCurrent candidate:\n'+(parent['code'] or '(No complete initial program.)')
                        +'\nPublic feedback:\n'+json.dumps(feedback)+'\nOptional material:\n'+MATERIALS[arm]
                        +'\nReturn the full revised program. Actual revisions are evaluated, including regressions.')
                    c=cell(f'revision:{parent["direction"]}:{parent["draw"]}:{arm}',parent['direction'],parent['draw'],arm,content)
                    c.update(parent_cell_id=parent['cell_id'],parent_program_sha256=hashlib.sha256((parent['code'] or '').encode()).hexdigest(),
                             public_feedback_sha256=llm.hash_payload(feedback))
                    cells.append(c)
            random.Random(611096).shuffle(cells)
            eeg.write_json(path,dict(frozen_at=time.time(),source_hashes=hashes(),cells=cells,
                initial_runs_sha256=eeg.sha(OUT/'runs.jsonl'),parent_manifest_sha256=eeg.sha(OUT/'initial_manifest.json')))
        run_cells(json.loads(path.read_text()))
        analyze()


def references():
    assert not (OUT/'reference_manifest.json').exists()
    initial=json.loads((OUT/'initial_manifest.json').read_text());verify(initial)
    choices, files, validation={}, {}, {}
    for direction in ['05_to_06','06_to_05']:
        data=np.load(OUT/'assets'/(direction+'_agent.npz'),allow_pickle=False)
        xx,yy=data['train_source'].mean(1).reshape(384,1700),data['train_target'].mean(1).reshape(384,1700)
        mx,sx,my,sy=xx.mean(),xx.std(),yy.mean(),yy.std()
        x,y=(xx-mx)/sx,(yy-my)/sy
        template=yy.mean(0)
        cal=subsets(data['calibration_source'])
        candidates={}
        scores={}
        for kind,alpha in [('template',None)]+[(k,a) for k in ['channel','full','centered_full'] for a in eeg.ALPHAS]:
            name='template' if alpha is None else kind+'__'+str(int(alpha))
            predict=(lambda z:np.broadcast_to(template,(len(z),1700)).copy()) if kind=='template' else None
            if kind!='template':
                fn=eeg.fit_mapper(kind,x,y,alpha)
                predict=lambda z,fn=fn:fn((z-mx)/sx)*sy+my
            vp=predict(data['validation_source'].mean(1).reshape(128,1700))
            scores[name]=dict(validation_normalized_mse=float(np.mean((vp-data['validation_target'].mean(1).reshape(128,1700))**2)/sy**2),calibration={})
            pred={}
            for r in REGIMES:
                cp=predict(cal[str(r)].mean(1).reshape(24,1700)).reshape(24,17,100)
                pred['public_'+str(r)]=cp
                pred['final_'+str(r)]=predict(data['query_'+str(r)].mean(1).reshape(24,1700)).reshape(24,17,100)
                scores[name]['calibration'][str(r)]=float(np.mean((cp-data['calibration_target'].mean(1))**2)/sy**2)
            candidates[name]=pred
        order=list(scores);raw=min(order,key=lambda n:(scores[n]['validation_normalized_mse'],order.index(n)))
        choice={}
        for r in REGIMES:
            matched=min(order,key=lambda n:(scores[n]['calibration'][str(r)],order.index(n)))
            choice[str(r)]=dict(template='template',unconditional_source='centered_full__10000',
                source_condition='centered_full__10000' if r>=11 else 'template',raw_validation=raw,matched_calibration=matched)
        for policy in choice['4']:
            predictions={q+'_'+str(r):candidates[choice[str(r)][policy]][q+'_'+str(r)] for r in REGIMES for q in ['public','final']}
            dest=OUT/'predictions'/('reference_'+direction+'_'+policy+'.npz')
            np.savez_compressed(dest,**predictions);files[str(dest.relative_to(OUT))]=eeg.sha(dest)
        choices[direction]=choice;validation[direction]=scores
    eeg.write_json(OUT/'reference_manifest.json',dict(frozen_at=time.time(),source_hashes=hashes(),choices=choices,
        candidate_scores=validation,prediction_files=files,fits=18,final_scores_not_used=True))
    print(json.dumps(dict(references_frozen=True,fits=18,choices=choices)),flush=True)


def score_file(path,direction):
    saved=np.load(path,allow_pickle=False)
    data=np.load(OUT/'assets'/(direction+'_agent.npz'),allow_pickle=False)
    truth=np.load(OUT/'assets'/(direction+'_final_targets.npy'),allow_pickle=False)
    scale=float(data['train_target'].mean(1).std())
    template=data['train_target'].mean((0,1))
    final={str(r):metric(saved['final_'+str(r)],truth,scale,template) for r in REGIMES}
    return dict(regimes=final,aggregate_normalized_rmse=float(np.mean([m['normalized_rmse'] for m in final.values()])))


def analyze():
    initial=json.loads((OUT/'initial_manifest.json').read_text());verify(initial)
    rows=read_jsonl(OUT/'runs.jsonl');starts=read_jsonl(OUT/'started.jsonl')
    assert len(rows)==len(starts)==len({r['cell_id'] for r in rows})
    manifests=[initial]
    if (OUT/'revision_manifest.json').exists():
        manifests.append(json.loads((OUT/'revision_manifest.json').read_text()));assert len(rows)==20
    else:
        assert (OUT/'service_stop.json').exists() and len(rows)==4
    cells={c['cell_id']:c for m in manifests for c in m['cells']}
    assert set(cells)=={r['cell_id'] for r in rows}=={s['cell_id'] for s in starts}
    outputs=[]
    for row in rows:
        assert row['payload_sha256']==cells[row['cell_id']]['payload_sha256']
        result=dict(cell_id=row['cell_id'],direction=row['direction'],draw=row['draw'],arm=row['arm'],
                    status=row['status'],execution_valid=row['execution']['execution_valid'],usage=row.get('usage',{}))
        if result['execution_valid']:
            path=OUT/row['execution']['prediction_file'];assert eeg.sha(path)==row['execution']['prediction_sha256']
            result.update(score_file(path,row['direction']))
            result['public_aggregate']=row['execution']['public_aggregate']
        else:
            result['error']=row['execution'].get('error')
        outputs.append(result)
    refs=json.loads((OUT/'reference_manifest.json').read_text())
    baselines={}
    for path,h in refs['prediction_files'].items():
        assert eeg.sha(OUT/path)==h
        direction='05_to_06' if '05_to_06' in path else '06_to_05'
        baselines[path]=score_file(OUT/path,direction)
    byid={r['cell_id']:r for r in outputs}
    contrasts=[]
    if len(manifests)==2:
        for direction in ['05_to_06','06_to_05']:
            for draw in [0,1]:
                for a,b in [('K','N'),('K','C'),('S','N'),('C','N')]:
                    ra,rb=[byid[f'revision:{direction}:{draw}:{arm}'] for arm in [a,b]]
                    complete=ra['execution_valid'] and rb['execution_valid']
                    contrasts.append(dict(direction=direction,draw=draw,contrast=a+'-'+b,complete=complete,
                        delivery_delta=int(ra['execution_valid'])-int(rb['execution_valid']),
                        aggregate_delta=ra['aggregate_normalized_rmse']-rb['aggregate_normalized_rmse'] if complete else None,
                        regime_deltas={str(r):ra['regimes'][str(r)]['normalized_rmse']-rb['regimes'][str(r)]['normalized_rmse'] for r in REGIMES} if complete else None))
    result=dict(outputs=outputs,contrasts=contrasts,references=baselines,calls=len(rows),
        valid_programs=sum(r['execution_valid'] for r in outputs),
        prompt_tokens=sum(r.get('usage',{}).get('prompt_tokens',0) for r in rows),
        completion_tokens=sum(r.get('usage',{}).get('completion_tokens',0) for r in rows),
        interpretation='One new EEG subject pair, two draws per direction; actual code revisions, not general prior efficacy.')
    eeg.write_json(OUT/'analysis.json',result)
    eeg.write_json(OUT/'completion_audit.json',dict(started=len(starts),recorded=len(rows),unresolved=[],
        payload_hashes_match=True,source_hashes_match=True,worker_input_contains_final_targets=False,
        analysis_sha256=eeg.sha(OUT/'analysis.json'),runs_sha256=eeg.sha(OUT/'runs.jsonl'),
        initial_manifest_sha256=eeg.sha(OUT/'initial_manifest.json'),references_sha256=eeg.sha(OUT/'reference_manifest.json')))
    print(json.dumps(dict(calls=len(rows),valid_programs=result['valid_programs'],contrasts=contrasts)),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('command',choices=['prepare','references','run','analyze','worker'])
    p.add_argument('worker_args',nargs='*')
    args=p.parse_args()
    with threadpool_limits(limits=1):
        if args.command=='worker':worker(*args.worker_args)
        else:globals()[args.command]()
