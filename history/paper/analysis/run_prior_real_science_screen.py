#!/usr/bin/env python3
"""Small frozen, shared-state prior screen on real structure/property data."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import copy
import fcntl
import gzip
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import random
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
DEPS = REPO.parent / '.cache/egab-prior-science-deps'
sys.path.insert(0, str(DEPS))
OUT = HERE / 'results/prior_real_science_screen_raw'
ASSETS = OUT / 'assets'
PROTOCOL = REPO / 'docs/prior-real-science-screen-protocol.md'
ANNOTATION = REPO.parent / '.cache/huggingface/hub/datasets--osunlp--ScienceAgentBench/snapshots/9c6e96c9e74572e979b0930ee735041cef528cb7/data/verified-00000-of-00001.parquet'
BASE_URL = 'http://47.114.62.223/v1'
PARAMS = {'model': 'glm-flash', 'temperature': .6, 'max_tokens': 8192}
SYSTEM = ('Write a Python program defining fit_predict(train_structures, train_y, query_structures). '
          'Return only bare code or one complete Python code fence. Include needed imports. '
          'The current task takes precedence over optional material. Use only supplied inputs; '
          'do not access files, the network, external datasets or labels of query structures. '
          'Use one CPU thread: set all estimator and featurizer n_jobs to 1. '
          'No printing, plotting or installation is needed.')

GEOMETRIC = '''
import numpy as np
from sklearn.ensemble import RandomForestRegressor
def fit_predict(train_structures, train_y, query_structures):
    def features(structures):
        return np.array([[s.density, s.volume/len(s), len(s),
                          *s.lattice.abc, *s.lattice.angles,
                          len(s.composition.elements)] for s in structures])
    model = RandomForestRegressor(n_estimators=128, random_state=19, n_jobs=1)
    model.fit(features(train_structures), train_y)
    return model.predict(features(query_structures))
'''
DOMAIN = '''
import numpy as np
from matminer.featurizers.composition import ElementProperty, Stoichiometry
from sklearn.impute import SimpleImputer
from sklearn.ensemble import RandomForestRegressor
def fit_predict(train_structures, train_y, query_structures):
    ep = ElementProperty.from_preset('magpie')
    st = Stoichiometry()
    def features(structures):
        rows = []
        for s in structures:
            rows.append(ep.featurize(s.composition) + st.featurize(s.composition)
                        + [s.density, s.volume/len(s), len(s.composition.elements)])
        x = np.array(rows, dtype=float)
        x[~np.isfinite(x)] = np.nan
        return x
    imputer = SimpleImputer(strategy='median', keep_empty_features=True)
    x = imputer.fit_transform(features(train_structures))
    q = imputer.transform(features(query_structures))
    model = RandomForestRegressor(n_estimators=128, random_state=19, n_jobs=1)
    model.fit(x, train_y)
    return model.predict(q)
'''


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def hash_payload(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + '\n')


def records(path):
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def append(path, row):
    with path.open('a') as f:
        f.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + '\n')
        f.flush()
        os.fsync(f.fileno())


def extract(text):
    if not text or not text.strip():
        return None
    if '```' not in text:
        return text
    match = re.fullmatch(r'\s*```(?:python|py)?[ \t]*\r?\n(.*?)\r?\n```[ \t\r\n]*', text, re.DOTALL)
    return match[1] if match and '```' not in match[1] else None


def worker(input_path, result_path, prediction_path):
    import resource
    resource.setrlimit(resource.RLIMIT_CPU, (180, 180))
    resource.setrlimit(resource.RLIMIT_AS, (8*1024**3, 8*1024**3))
    import numpy as np
    from pymatgen.core import Structure
    from sklearn.ensemble import RandomForestRegressor
    request = json.loads(Path(input_path).read_text())
    fit_calls = []
    original_fit = RandomForestRegressor.fit
    def tracked_fit(model, x, y, *args, **kwargs):
        shape = x.shape if hasattr(x, 'shape') else np.asarray(x).shape
        fit_calls.append({'rows': len(y), 'features': int(shape[1]) if len(shape)>1 else None,
                          'n_estimators': model.n_estimators})
        return original_fit(model, x, y, *args, **kwargs)
    RandomForestRegressor.fit = tracked_fit
    began = time.monotonic()
    try:
        data = json.loads(Path(request['data_path']).read_text())
        train = [Structure.from_dict(s) for s in data['train_structures']]
        query = [Structure.from_dict(s) for s in data['query_structures']]
        ns = {'__name__': 'candidate'}
        exec(compile(request['code'], '<candidate>', 'exec'), ns)
        predictions = np.asarray(ns['fit_predict'](train, np.array(data['train_y']), query), dtype=float)
        valid = predictions.shape == (len(query),) and bool(np.isfinite(predictions).all())
        if not valid:
            raise ValueError('Return exactly one finite prediction per query structure.')
        if not fit_calls:
            raise ValueError('The required RandomForestRegressor was not fitted.')
        np.save(prediction_path, predictions, allow_pickle=False)
        result = {'execution_valid': True, 'random_forest_used': True, 'fit_calls': fit_calls}
    except Exception as exc:
        result = {'execution_valid': False, 'error': type(exc).__name__ + ': ' + str(exc)[:700],
                  'fit_calls': fit_calls}
    result['execution_seconds'] = time.monotonic() - began
    write_json(result_path, result)


def evaluate(code, name):
    destination = OUT / 'predictions' / (name + '.npy')
    destination.parent.mkdir(exist_ok=True)
    if not code:
        return {'execution_valid': False, 'error': 'No complete budget-valid code.'}
    env = {'PATH': os.defpath, 'PYTHONPATH': str(DEPS), 'PYTHONHASHSEED': '0',
           'OPENBLAS_NUM_THREADS': '1', 'OMP_NUM_THREADS': '1', 'MKL_NUM_THREADS': '1',
           'NUMEXPR_NUM_THREADS': '1', 'LOKY_MAX_CPU_COUNT': '1', 'MPLBACKEND': 'Agg'}
    with tempfile.TemporaryDirectory(prefix='egab-real-science-') as folder:
        folder = Path(folder)
        data_path = folder / 'agent_data.json'
        data_path.write_bytes((ASSETS / 'agent_data.json').read_bytes())
        inp, res, pred = folder/'request.json', folder/'result.json', folder/'prediction.npy'
        write_json(inp, {'data_path': str(data_path), 'code': code})
        try:
            proc = subprocess.run([sys.executable, str(Path(__file__).resolve()), 'worker', str(inp), str(res), str(pred)],
                                  cwd=folder, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=240)
        except subprocess.TimeoutExpired:
            return {'execution_valid': False, 'error': 'Execution wall timeout.'}
        if not res.exists() or res.stat().st_size > 10000:
            return {'execution_valid': False, 'error': 'Missing worker result.', 'returncode': proc.returncode}
        result = json.loads(res.read_text())
        if result['execution_valid']:
            assert pred.exists() and pred.stat().st_size < 100000
            destination.write_bytes(pred.read_bytes())
            result['prediction_file'] = str(destination.relative_to(OUT))
            result['prediction_sha256'] = digest(destination)
            labels = json.loads((ASSETS / 'evaluator_labels.json').read_text())
            result['public'] = metric(destination, labels['public_y'], 0, 256)
        return result


def metric(path, target, start, stop):
    import numpy as np
    p = np.load(path, allow_pickle=False)[start:stop]
    y = np.array(target)
    assert p.shape == y.shape and np.isfinite(p).all()
    return {'mae': float(np.mean(np.abs(p-y))), 'rmse': float(np.sqrt(np.mean((p-y)**2)))}


def source_hashes():
    paths = [Path(__file__), PROTOCOL, ANNOTATION, ASSETS/'matbench_log_kvrh.json.gz',
             ASSETS/'agent_data.json', ASSETS/'evaluator_labels.json', OUT/'preflight.json',
             REPO/'scripts/egab_llm_client.py']
    return {str(p): digest(p) for p in paths}


def verify(manifest):
    assert manifest['source_hashes'] == source_hashes()
    for c in manifest['cells']:
        assert c['payload_sha256'] == hash_payload(c['payload'])


def make_cell(cell_id, arm, draw, messages):
    payload = {**PARAMS, 'messages': messages}
    return {'cell_id': cell_id, 'arm': arm, 'draw': draw, 'payload': payload,
            'payload_sha256': hash_payload(payload)}


def prepare():
    assert not (OUT / 'initial_manifest.json').exists()
    OUT.mkdir(parents=True, exist_ok=True)
    archive = ASSETS/'matbench_log_kvrh.json.gz'
    assert digest(archive) == '44b113ddb7e23aa18731a62c74afa7e5aa654199e0db5f951c8248a00955c9cd'
    with gzip.open(archive, 'rt') as f:
        source = json.load(f)
    assert source['columns'] == ['structure', 'log10(K_VRH)'] and len(source['data']) == 10987
    unique, seen = [], set()
    for i, (structure, target) in enumerate(source['data']):
        s = copy.deepcopy(structure)
        for key in ('@module', '@class', '@version', 'properties'):
            s.pop(key, None)
        for site in s['sites']:
            site.pop('properties', None)
        key = hash_payload(s)
        if key not in seen:
            unique.append((i, s, target)); seen.add(key)
    unique.sort(key=lambda x: hashlib.sha256(f'real-science-screen-20261006:{x[0]}'.encode()).digest())
    train, public, final = unique[:1500], unique[1500:1756], unique[1756:2268]
    assert len(final) == 512
    write_json(ASSETS/'agent_data.json', {'train_structures': [r[1] for r in train],
        'train_y': [r[2] for r in train], 'query_structures': [r[1] for r in public+final]})
    write_json(ASSETS/'evaluator_labels.json', {'public_y': [r[2] for r in public], 'final_y': [r[2] for r in final],
        'source_indices': {'train': [r[0] for r in train], 'public': [r[0] for r in public], 'final': [r[0] for r in final]}})
    preflight = {'source_rows': 10987, 'unique_structures': len(unique), 'duplicates_removed': 10987-len(unique),
        'train': 1500, 'public': 256, 'final': 512, 'geometric': evaluate(GEOMETRIC, 'reference_geometric'),
        'domain': evaluate(DOMAIN, 'reference_domain'), 'model_calls': 0}
    write_json(OUT/'preflight.json', preflight)
    assert preflight['geometric']['execution_valid'] and preflight['domain']['execution_valid'], preflight
    import pyarrow.parquet as pq
    row = next(r for r in pq.read_table(ANNOTATION, columns=['instance_id','domain_knowledge']).to_pylist() if r['instance_id']==3)
    background, features = row['domain_knowledge'].split('*On features*:', 1)
    materials = {'N': 'No optional material is supplied.', 'B': background.strip(),
                 'M': background.strip() + '\n*On features*:' + features}
    context = ('Predict log10 bulk modulus K_VRH in GPa from crystal structures. '
               'Use RandomForestRegressor as the learned regressor. Choose any legal composition or structural '
               'representation and hyperparameters. fit_predict receives 1500 pymatgen Structure objects, '
               'a finite numeric train_y vector in log10 units, and 768 query Structure objects. '
               'Return a one-dimensional array of 768 finite predictions in query order. '
               'A public validation subset is scored by MAE and RMSE in log10 units; the final subset is withheld. '
               'Structures include composition, lattice and sites; nonstructural site properties are removed. '
               'All required packages numpy, scipy, pandas, sklearn, pymatgen and matminer are installed. '
               'Use only train_y as labels. You have 180 CPU seconds, one CPU thread and 8 GiB RAM for '
               'all featurization and fitting. Avoid code relying on network downloads. '
               'The prediction problem has a fixed index-based within-dataset split; it is not a composition-disjoint test. '
               'Example TRAINING structure:\n' + json.dumps(train[0][1], ensure_ascii=False))
    cells = [make_cell(f'initial:N:{d}', 'N', d,
             [{'role':'system','content':SYSTEM}, {'role':'user','content':context+'\n\nOptional material:\n'+materials['N']}]) for d in (0,1)]
    manifest = {'planned_calls_max':8, 'cells':cells, 'materials':materials, 'context':context,
        'base_url':BASE_URL, 'source_hashes':source_hashes(), 'python':sys.executable,
        'package_versions':{n:importlib.metadata.version(n) for n in ('numpy','pandas','scipy','scikit-learn','pymatgen','matminer')},
        'frozen_at':time.time(), 'basis':'Matbench-derived single-property development task, not official folds'}
    write_json(OUT/'initial_manifest.json', manifest)
    print(json.dumps({'prepared':True, 'preflight':preflight}, ensure_ascii=False))


def request(payload):
    sys.path.insert(0, str(REPO/'scripts'))
    from egab_llm_client import _api_key, _slot
    began = time.monotonic()
    try:
        with _slot():
            req = urllib.request.Request(BASE_URL+'/chat/completions', data=json.dumps(payload).encode(),
                headers={'Authorization':'Bearer '+_api_key(), 'Content-Type':'application/json'})
            with urllib.request.urlopen(req, timeout=240) as res:
                raw = res.read(2000001)
            if len(raw)>2000000:
                return {'status':'oversize_unknown','elapsed_s':time.monotonic()-began}
            body = json.loads(raw)
        choice = (body.get('choices') or [{}])[0]
        return {'status':'response', 'body':body, 'text':(choice.get('message') or {}).get('content') or '',
                'finish_reason':choice.get('finish_reason'), 'usage':body.get('usage') or {}, 'elapsed_s':time.monotonic()-began}
    except urllib.error.HTTPError as exc:
        return {'status':'http_error', 'http_status':exc.code, 'error':exc.read(1000).decode(errors='replace'),
                'elapsed_s':time.monotonic()-began}
    except Exception as exc:
        return {'status':'transport_unknown', 'error_type':type(exc).__name__, 'elapsed_s':time.monotonic()-began}


def execute(cell):
    reply = request(cell['payload'])
    code = extract(reply.get('text','')) if reply.get('finish_reason')!='length' else None
    row = {k:v for k,v in cell.items() if k!='payload'}
    row.update(reply); row['code'] = code
    if code:
        (OUT/'programs').mkdir(exist_ok=True)
        (OUT/'programs'/(cell['cell_id'].replace(':','_')+'.py')).write_text(code)
    row['execution'] = evaluate(code, cell['cell_id'].replace(':','_'))
    return row


def run_cells(manifest):
    verify(manifest)
    previous = records(OUT/'runs.jsonl'); starts = records(OUT/'started.jsonl')
    done = {r['cell_id'] for r in previous}
    assert len(done)==len(previous) and {s['cell_id'] for s in starts}==done
    remaining = [c for c in manifest['cells'] if c['cell_id'] not in done]
    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = {}
        for cell in remaining:
            append(OUT/'started.jsonl', {'cell_id':cell['cell_id'], 'payload_sha256':cell['payload_sha256'], 'started_at':time.time()})
            pending[pool.submit(execute,cell)] = cell['cell_id']
        for future in as_completed(pending):
            row = future.result()
            append(OUT/'runs.jsonl', row)
            print(json.dumps({'cell_id':row['cell_id'],'status':row['status'],'finish_reason':row.get('finish_reason'),
                  'execution':row['execution']}, ensure_ascii=False), flush=True)


def run():
    with (OUT/'run.lock').open('a') as f:
        fcntl.flock(f, fcntl.LOCK_EX|fcntl.LOCK_NB)
        initial = json.loads((OUT/'initial_manifest.json').read_text())
        run_cells(initial)
        rows = {r['cell_id']:r for r in records(OUT/'runs.jsonl')}
        if not any(rows[c['cell_id']]['execution']['execution_valid'] for c in initial['cells']):
            write_json(OUT/'screen_stop.json', {'reason':'Neither initial candidate delivers a valid predictor.', 'unrun_revision_calls':6})
            analyze()
            return
        revision_path = OUT/'revision_manifest.json'
        if not revision_path.exists():
            cells = []
            for d in (0,1):
                parent = rows[f'initial:N:{d}']
                feedback = {k:parent['execution'][k] for k in ('execution_valid','error','public') if k in parent['execution']}
                for arm in ('N','B','M'):
                    content = (initial['context']+'\n\nCurrent candidate:\n'+(parent['code'] or '(No complete initial program.)')
                        +'\n\nPublic execution/validation feedback:\n'+json.dumps(feedback)
                        +'\n\nOptional material:\n'+initial['materials'][arm]
                        +'\n\nReview and return the full revised program. Preserve useful behavior; any legal feature representation is accepted.')
                    cells.append(make_cell(f'revision:{arm}:{d}', arm, d,
                        [{'role':'system','content':SYSTEM},{'role':'user','content':content}]))
            random.Random(611043).shuffle(cells)
            write_json(revision_path, {'cells':cells,'source_hashes':source_hashes(),'initial_runs_sha256':digest(OUT/'runs.jsonl'),
                                     'frozen_at':time.time(), 'parent_manifest_sha256':digest(OUT/'initial_manifest.json')})
        run_cells(json.loads(revision_path.read_text()))
        analyze()


def analyze():
    rows = records(OUT/'runs.jsonl'); starts = records(OUT/'started.jsonl')
    assert len(rows)==len(starts)==len({r['cell_id'] for r in rows})
    initial = json.loads((OUT/'initial_manifest.json').read_text()); verify(initial)
    revision_path = OUT/'revision_manifest.json'
    manifests = [initial]
    if revision_path.exists():
        revision = json.loads(revision_path.read_text()); verify(revision); manifests.append(revision)
        assert len(rows)==8
        assert revision['initial_runs_sha256']==hashlib.sha256((''.join(json.dumps(r,ensure_ascii=False,allow_nan=False)+'\n' for r in rows if r['cell_id'].startswith('initial:'))).encode()).hexdigest()
    else:
        assert len(rows)==2 and (OUT/'screen_stop.json').exists()
    cells = {c['cell_id']:c for m in manifests for c in m['cells']}
    assert set(cells)=={r['cell_id'] for r in rows}=={s['cell_id'] for s in starts}
    for r in rows+starts:
        assert r['payload_sha256']==cells[r['cell_id']]['payload_sha256']
    labels = json.loads((ASSETS/'evaluator_labels.json').read_text())
    outputs = []
    for r in rows:
        ex = r['execution']
        out = {'cell_id':r['cell_id'],'arm':r['arm'],'draw':r['draw'],'execution_valid':ex['execution_valid'],
               'status':r['status'],'finish_reason':r.get('finish_reason'),'usage':r.get('usage',{}),
               'execution_seconds':ex.get('execution_seconds')}
        if ex['execution_valid']:
            path = OUT/ex['prediction_file']; assert digest(path)==ex['prediction_sha256']
            out.update({'public':ex['public'],'final':metric(path,labels['final_y'],256,768), 'fit_calls':ex['fit_calls']})
        else:
            out['error'] = ex.get('error')
        outputs.append(out)
    by_id = {r['cell_id']:r for r in outputs}
    contrasts = []
    if revision_path.exists():
        for d in (0,1):
            for arm in ('B','M'):
                a,n = by_id[f'revision:{arm}:{d}'],by_id[f'revision:N:{d}']
                both = a['execution_valid'] and n['execution_valid']
                contrasts.append({'draw':d,'contrast':arm+'-N','both_predictors_valid':both,
                    'delivery_delta':int(a['execution_valid'])-int(n['execution_valid']),
                    'final_mae_delta':a['final']['mae']-n['final']['mae'] if both else None})
    analysis = {'outputs':outputs,'contrasts':contrasts,'calls':len(rows),
        'valid_predictors':sum(o['execution_valid'] for o in outputs),
        'prompt_tokens':sum(r.get('usage',{}).get('prompt_tokens',0) for r in rows),
        'completion_tokens':sum(r.get('usage',{}).get('completion_tokens',0) for r in rows),
        'summed_request_seconds':sum(r['elapsed_s'] for r in rows),
        'interpretation':'One Matbench-derived property task, two unseeded shared initial states; no generalization claim.'}
    write_json(OUT/'analysis.json',analysis)
    write_json(OUT/'completion_audit.json', {'started':len(starts),'recorded':len(rows),
        'unresolved':[],'payload_hashes_match':True,'source_hashes_match':True,
        'initial_manifest_sha256':digest(OUT/'initial_manifest.json'),'runs_sha256':digest(OUT/'runs.jsonl'),
        'analysis_sha256':digest(OUT/'analysis.json'),'final_labels_not_in_worker_inputs':True})
    print(json.dumps(analysis,ensure_ascii=False),flush=True)


if __name__=='__main__':
    command = sys.argv[1]
    if command=='worker':
        worker(*sys.argv[2:5])
    elif command=='prepare':
        prepare()
    elif command=='run':
        run()
    elif command=='analyze':
        analyze()
    else:
        raise ValueError(command)
