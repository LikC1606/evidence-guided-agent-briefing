#!/usr/bin/env python3
"""Fixed-regressor, composition-disjoint feature-realization development study."""
import copy
from collections import Counter, defaultdict
import fcntl
from fractions import Fraction
from functools import reduce
import gzip
import hashlib
import json
from math import gcd, lcm
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import time

import run_prior_real_science_screen as core

OUT = core.HERE / 'results/prior_feature_realization_raw'
ASSETS = OUT / 'assets'
PARENT = core.HERE / 'results/prior_real_science_deepseek_raw'
PROTOCOL = core.REPO / 'docs/prior-feature-realization-protocol.md'
RF = dict(n_estimators=200, max_features=.5, min_samples_leaf=2, random_state=42, n_jobs=1)
SYSTEM = ('Write Python defining featurize(structures). Return only bare code or one complete Python code fence. '
          'Include imports. The current task takes precedence over optional material. Use only supplied structures; '
          'do not access files, network, external labels or datasets. Do not train a regressor. '
          'Use one CPU thread, with estimator and featurizer n_jobs=1. No printing, plotting or installation.')
API = '''Supported API examples in this installed environment:
from matminer.featurizers.composition import ElementProperty
from matminer.featurizers.structure import DensityFeatures
ep = ElementProperty.from_preset("magpie")
ep.set_n_jobs(1)
composition_row = ep.featurize(s.composition)
composition_labels = ep.feature_labels()  # 132 descriptor columns
df = DensityFeatures()
df.set_n_jobs(1)
structure_row = df.featurize(s)
The from_preset constructor supplies a data source, an explicit property list and statistics.
features="all" is not an expansion to every property: it iterates characters and fails property lookup.
Objects returned by s.get_all_neighbors(radius) are PeriodicNeighbor objects; obtain distance via
neighbor.nn_distance and site information via neighbor.specie. Do not unpack them into two fields.
These are optional representation choices; preserve other useful features. No target labels are provided.'''
CHECKS = '''Check the intended scientific descriptor blocks before returning the final feature matrix.
On a few supplied structures, call the raw descriptor operation and inspect any exception directly.
Check that each block has the intended width and that a supposedly informative block has not become
entirely zero or nonfinite on all those inputs. Individual constant columns can be legitimate.
Do not hide an unsupported API or property name by catching every exception and filling its whole
block with zeros. Resolve the error or use an explicit supported alternative. Confirm the combined
matrix keeps one numeric row per input structure and stable column meanings. These checks do not
establish predictive utility, and no query labels are available.'''
GEOMETRY = '''import numpy as np
def featurize(structures):
    return np.asarray([[s.density, s.volume/len(s), len(s), *s.lattice.abc,
                        *s.lattice.angles, len(s.composition.elements)] for s in structures], dtype=float)
'''
DOMAIN = '''import numpy as np
from matminer.featurizers.composition import ElementProperty
from matminer.featurizers.structure import DensityFeatures
def featurize(structures):
    ep = ElementProperty.from_preset("magpie")
    df = DensityFeatures()
    ep.set_n_jobs(1)
    df.set_n_jobs(1)
    for s in structures[:3]:
        for neighbors in s.get_all_neighbors(4.0):
            for neighbor in neighbors:
                assert np.isfinite(neighbor.nn_distance)
                assert neighbor.specie is not None
    return np.asarray([ep.featurize(s.composition) + df.featurize(s) for s in structures], dtype=float)
'''


def hashes():
    paths = [Path(__file__).resolve(), Path(core.__file__), PROTOCOL,
             core.REPO/'scripts/egab_llm_client.py', PARENT/'initial_manifest.json',
             ASSETS/'matbench_log_kvrh.json.gz', ASSETS/'agent_data.json',
             ASSETS/'evaluator_labels.json', OUT/'preflight.json']
    return {str(p): core.digest(p) for p in paths}


def configure():
    core.OUT, core.ASSETS, core.PROTOCOL = OUT, ASSETS, PROTOCOL
    core.PARAMS = dict(model='deepseek-flash', temperature=.6, max_tokens=8192)
    core.SYSTEM, core.source_hashes, core.evaluate = SYSTEM, hashes, evaluate


def composition_key(structure):
    counts = Counter()
    for site in structure['sites']:
        for species in site['species']:
            counts[species['element']] += Fraction(str(species['occu']))
    denominator = lcm(*(v.denominator for v in counts.values()))
    integers = {k: int(v*denominator) for k, v in counts.items()}
    divisor = reduce(gcd, integers.values())
    return '|'.join(f'{k}:{v//divisor}' for k, v in sorted(integers.items()))


def worker(request_path, result_path, prediction_path, feature_path):
    import resource
    resource.setrlimit(resource.RLIMIT_CPU, (180, 180))
    resource.setrlimit(resource.RLIMIT_AS, (8*1024**3, 8*1024**3))
    os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    import warnings
    warnings.filterwarnings('ignore', category=UserWarning)
    import numpy as np
    from pymatgen.core import Structure
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.impute import SimpleImputer
    from matminer.featurizers.base import BaseFeaturizer
    from matminer.featurizers.composition import ElementProperty
    from matminer.featurizers.structure import DensityFeatures
    BaseFeaturizer.n_jobs = property(lambda self: 1)
    traces = {}
    for cls in (ElementProperty, DensityFeatures):
        original = cls.featurize
        def instrument(instance, *args, _original=original, _name=cls.__name__, **kwargs):
            trace = traces.setdefault(_name, {'calls': 0, 'errors': 0, 'first_errors': [], 'n_jobs': 1})
            trace['calls'] += 1
            try:
                return _original(instance, *args, **kwargs)
            except Exception as exc:
                trace['errors'] += 1
                message = type(exc).__name__ + ': ' + str(exc)[:300]
                if message not in trace['first_errors'] and len(trace['first_errors']) < 3:
                    trace['first_errors'].append(message)
                raise
        cls.featurize = instrument
    began = time.monotonic()
    result = {'execution_valid': False, 'cpu_affinity_count': len(os.sched_getaffinity(0)),
              'featurizer_n_jobs_enforced': 1, 'regressor_parameters': RF}
    try:
        request = json.loads(Path(request_path).read_text())
        data = json.loads(Path(request['data_path']).read_text())
        structures = [Structure.from_dict(s) for s in data['train_structures'] + data['query_structures']]
        namespace = {'__name__': 'candidate'}
        exec(compile(request['code'], '<candidate>', 'exec'), namespace)
        features = np.asarray(namespace['featurize'](structures), dtype=float)
        if features.ndim != 2 or features.shape[0] != len(structures) or not 1 <= features.shape[1] <= 512:
            raise ValueError('Return a numeric (number_of_structures, 1..512) feature matrix.')
        np.save(feature_path, features, allow_pickle=False)
        n = len(data['train_y'])
        training = features[:n]
        result['feature_diagnostics'] = {
            'rows': int(features.shape[0]), 'columns': int(features.shape[1]),
            'training_all_zero_columns': int(np.all(training == 0, axis=0).sum()),
            'training_nonfinite_entries': int((~np.isfinite(training)).sum()),
            'training_constant_finite_columns': int((np.isfinite(training).all(axis=0) &
                                                    (np.ptp(training, axis=0) == 0)).sum())}
        features[~np.isfinite(features)] = np.nan
        imputer = SimpleImputer(strategy='median', keep_empty_features=True)
        x = imputer.fit_transform(features[:n])
        q = imputer.transform(features[n:])
        model = RandomForestRegressor(**RF)
        model.fit(x, np.asarray(data['train_y'], dtype=float))
        predictions = np.asarray(model.predict(q), dtype=float)
        assert predictions.shape == (len(data['query_structures']),) and np.isfinite(predictions).all()
        np.save(prediction_path, predictions, allow_pickle=False)
        result['execution_valid'] = True
        result['actual_regressor_parameters'] = model.get_params(deep=False)
    except Exception as exc:
        result['error'] = type(exc).__name__ + ': ' + str(exc)[:700]
    result.update(feature_call_trace=traces, execution_seconds=time.monotonic()-began)
    core.write_json(result_path, result)


def evaluate(code, name):
    if not code:
        return {'execution_valid': False, 'error': 'No complete budget-valid code.'}
    env = dict(PATH=os.defpath, PYTHONPATH=str(core.DEPS), PYTHONHASHSEED='0',
               OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1', MKL_NUM_THREADS='1',
               NUMEXPR_NUM_THREADS='1', LOKY_MAX_CPU_COUNT='1', MPLBACKEND='Agg')
    with tempfile.TemporaryDirectory(prefix='egab-feature-realization-') as folder:
        folder = Path(folder)
        data = folder/'agent_data.json'
        data.write_bytes((ASSETS/'agent_data.json').read_bytes())
        request, result, prediction, features = [folder/x for x in ['request.json','result.json','prediction.npy','features.npy']]
        core.write_json(request, dict(data_path=str(data), code=code))
        try:
            proc = subprocess.run([sys.executable, str(Path(__file__).resolve()), 'worker',
                                   str(request), str(result), str(prediction), str(features)],
                                  cwd=folder, env=env, timeout=240,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            return {'execution_valid': False, 'error': 'Execution wall timeout.'}
        if not result.exists() or result.stat().st_size > 20000:
            return {'execution_valid': False, 'error': 'Missing worker result.', 'returncode': proc.returncode}
        outcome = json.loads(result.read_text())
        for source, subdir in [(features,'features'),(prediction,'predictions')]:
            if source.exists():
                assert source.stat().st_size <= 10000000
                destination = OUT/subdir/(name+'.npy')
                destination.parent.mkdir(exist_ok=True)
                destination.write_bytes(source.read_bytes())
                outcome[subdir+'_file'] = str(destination.relative_to(OUT))
                outcome[subdir+'_sha256'] = core.digest(destination)
        if outcome['execution_valid']:
            labels = json.loads((ASSETS/'evaluator_labels.json').read_text())
            outcome['public'] = core.metric(OUT/outcome['predictions_file'], labels['public_y'], 0, 256)
        return outcome


def prepare():
    assert not (OUT/'initial_manifest.json').exists()
    ASSETS.mkdir(parents=True, exist_ok=True)
    archive = ASSETS/'matbench_log_kvrh.json.gz'
    archive.write_bytes((PARENT/'assets/matbench_log_kvrh.json.gz').read_bytes())
    assert core.digest(archive) == '44b113ddb7e23aa18731a62c74afa7e5aa654199e0db5f951c8248a00955c9cd'
    with gzip.open(archive, 'rt') as f:
        source = json.load(f)
    assert source['columns'] == ['structure', 'log10(K_VRH)'] and len(source['data']) == 10987
    groups, seen = defaultdict(list), set()
    for index, (structure, y) in enumerate(source['data']):
        structure = copy.deepcopy(structure)
        for key in ('@module','@class','@version','properties'):
            structure.pop(key, None)
        for site in structure['sites']:
            site.pop('properties', None)
        fingerprint = core.hash_payload(structure)
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        groups[composition_key(structure)].append((index, structure, y))
    ordered = sorted(groups, key=lambda key: hashlib.sha256(('feature-realization-20261006:'+key).encode()).digest())
    position, splits, assigned = 0, {}, {}
    for name, n in [('train',1500),('public',256),('final',512)]:
        rows, keys = [], []
        while len(rows) < n:
            key = ordered[position]; position += 1
            rows.extend(groups[key]); keys.append(key)
        splits[name], assigned[name] = rows[:n], keys
    assert not (set(assigned['train']) & set(assigned['public']) or
                set(assigned['train']) & set(assigned['final']) or
                set(assigned['public']) & set(assigned['final']))
    train, public, final = [splits[n] for n in ['train','public','final']]
    core.write_json(ASSETS/'agent_data.json', dict(train_structures=[x[1] for x in train],
                    train_y=[x[2] for x in train], query_structures=[x[1] for x in public+final]))
    core.write_json(ASSETS/'evaluator_labels.json', dict(public_y=[x[2] for x in public],
                    final_y=[x[2] for x in final], source_indices={n:[x[0] for x in v] for n,v in splits.items()},
                    assigned_composition_groups=assigned))
    preflight = dict(source_rows=len(source['data']), unique_structures=len(seen),
                     composition_groups=len(groups), split_sizes={n:len(v) for n,v in splits.items()},
                     assigned_group_counts={n:len(v) for n,v in assigned.items()},
                     composition_overlap=0, model_calls=0,
                     geometry=evaluate(GEOMETRY,'reference_geometry'), domain=evaluate(DOMAIN,'reference_domain'))
    assert preflight['geometry']['execution_valid'] and preflight['domain']['execution_valid'], preflight
    assert preflight['domain']['feature_call_trace']['ElementProperty']['errors'] == 0
    assert preflight['domain']['cpu_affinity_count'] == 1
    core.write_json(OUT/'preflight.json', preflight)
    concept = json.loads((PARENT/'initial_manifest.json').read_text())['materials']['M']
    materials = dict(N='No optional material is supplied.', C=concept,
                     A=concept+'\n\n'+API, V=concept+'\n\n'+CHECKS, AV=concept+'\n\n'+API+'\n\n'+CHECKS)
    context = ('Design features to predict log10(K_VRH/GPa) from crystal structures. '
               'Define featurize(structures), returning a numeric matrix with one row per pymatgen Structure '
               'and 1--512 columns. The harness calls it once on 2268 structures: 1500 training, then 768 query. '
               'Query labels are withheld and are not inputs to your program. Structures contain composition, '
               'lattice and sites; nonstructural properties are removed. Exact reduced compositions are disjoint '
               'across training, public validation (256) and final test (512). Unsupervised use of all supplied '
               'structures is permitted. Packages numpy, scipy, pandas, sklearn, pymatgen and matminer are installed. '
               'A fixed harness uses training-only median imputation and RandomForestRegressor with 200 trees, '
               'max_features=0.5, min_samples_leaf=2, random_state=42 and n_jobs=1; other parameters use defaults. '
               'Do not train or tune a regressor. Your feature map alone varies. Nonfinite entries are imputed; '
               'missing or invalid output fails delivery. You have 180 CPU seconds, one CPU and 8 GiB RAM. '
               'MAE/RMSE in log10 units measure predictive quality; there is no pass threshold.')
    cells = [core.make_cell(f'initial:N:{d}','N',d,[dict(role='system',content=SYSTEM),
                 dict(role='user',content=context+'\n\nOptional material:\n'+materials['N'])]) for d in range(4)]
    parent = json.loads((PARENT/'initial_manifest.json').read_text())
    core.write_json(OUT/'initial_manifest.json', dict(cells=cells, context=context, materials=materials,
                    source_hashes=hashes(), frozen_at=time.time(), planned_calls_max=24,
                    package_versions=parent['package_versions'], python=sys.executable,
                    request_parameters=core.PARAMS, base_url=core.BASE_URL))
    print(json.dumps({'prepared':True, 'calls_max':24, 'preflight_public_mae':{
                      k:preflight[k]['public']['mae'] for k in ['geometry','domain']}}),flush=True)


def run():
    with (OUT/'run.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX|fcntl.LOCK_NB)
        initial = json.loads((OUT/'initial_manifest.json').read_text())
        core.run_cells(initial)
        rows = {r['cell_id']:r for r in core.records(OUT/'runs.jsonl')}
        if not any(rows[c['cell_id']]['execution']['execution_valid'] for c in initial['cells']):
            core.write_json(OUT/'screen_stop.json', dict(reason='No valid initial feature pipeline.',unrun_revision_calls=20))
            analyze(); return
        revision_path = OUT/'revision_manifest.json'
        if not revision_path.exists():
            cells = []
            for draw in range(4):
                parent = rows[f'initial:N:{draw}']
                feedback = {k:parent['execution'][k] for k in ['execution_valid','error','public','feature_diagnostics','feature_call_trace']
                            if k in parent['execution']}
                for arm in ['N','C','A','V','AV']:
                    text = (initial['context']+'\n\nCurrent candidate:\n'+(parent['code'] or '(No complete initial program.)')
                            +'\n\nPublic execution/validation feedback:\n'+json.dumps(feedback)
                            +'\n\nOptional material:\n'+initial['materials'][arm]
                            +'\n\nReturn the full revised feature program. Preserve useful behavior; any legal representation is accepted.')
                    cells.append(core.make_cell(f'revision:{arm}:{draw}',arm,draw,
                                 [dict(role='system',content=SYSTEM),dict(role='user',content=text)]))
            random.Random(611046).shuffle(cells)
            core.write_json(revision_path, dict(cells=cells,source_hashes=hashes(),frozen_at=time.time(),
                            parent_manifest_sha256=core.digest(OUT/'initial_manifest.json'),
                            initial_runs_sha256=core.digest(OUT/'runs.jsonl')))
        core.run_cells(json.loads(revision_path.read_text()))
        analyze()


def analyze():
    rows, starts = core.records(OUT/'runs.jsonl'), core.records(OUT/'started.jsonl')
    manifests = [json.loads((OUT/'initial_manifest.json').read_text())]
    if (OUT/'revision_manifest.json').exists():
        manifests.append(json.loads((OUT/'revision_manifest.json').read_text()))
    for manifest in manifests:
        core.verify(manifest)
    expected = {c['cell_id']:c for m in manifests for c in m['cells']}
    assert len(rows)==len(expected)==len(starts) and len({r['cell_id'] for r in rows})==len(rows)
    assert {s['cell_id'] for s in starts} == set(expected)
    labels = json.loads((ASSETS/'evaluator_labels.json').read_text())
    outputs = []
    for row in rows:
        assert row['payload_sha256']==expected[row['cell_id']]['payload_sha256']
        execution = row['execution']
        item = {k:row.get(k) for k in ['cell_id','arm','draw','status','finish_reason','usage']}
        item.update(execution)
        for subdir in ['features','predictions']:
            if subdir+'_file' in execution:
                assert core.digest(OUT/execution[subdir+'_file']) == execution[subdir+'_sha256']
        if execution['execution_valid']:
            item['final'] = core.metric(OUT/execution['predictions_file'],labels['final_y'],256,768)
        outputs.append(item)
    by_id = {x['cell_id']:x for x in outputs}
    contrasts, factorial = [], []
    if len(manifests)==2:
        for draw in range(4):
            for left,right in [('C','N'),('A','C'),('AV','V'),('V','C'),('AV','A')]:
                a,b = [by_id[f'revision:{arm}:{draw}'] for arm in [left,right]]
                both = a['execution_valid'] and b['execution_valid']
                contrasts.append(dict(draw=draw,contrast=left+'-'+right,both_predictors_valid=both,
                                 delivery_delta=int(a['execution_valid'])-int(b['execution_valid']),
                                 final_mae_delta=a['final']['mae']-b['final']['mae'] if both else None))
            cells = {arm:by_id[f'revision:{arm}:{draw}'] for arm in ['C','A','V','AV']}
            if all(c['execution_valid'] for c in cells.values()):
                c,a,v,av = [cells[arm]['final']['mae'] for arm in ['C','A','V','AV']]
                factorial.append(dict(draw=draw,api_main_delta=((a-c)+(av-v))/2,
                                 check_main_delta=((v-c)+(av-a))/2,interaction_delta=av-a-v+c))
    analysis = dict(outputs=outputs,contrasts=contrasts,complete_state_factorial=factorial,calls=len(rows),
                    valid_predictors=sum(x['execution_valid'] for x in outputs),
                    prompt_tokens=sum(r.get('usage',{}).get('prompt_tokens',0) for r in rows),
                    completion_tokens=sum(r.get('usage',{}).get('completion_tokens',0) for r in rows),
                    interpretation='One composition-disjoint development task and four unseeded initial states; conditional numerical contrasts, no population or mediation claim.')
    core.write_json(OUT/'analysis.json',analysis)
    core.write_json(OUT/'completion_audit.json',dict(started=len(starts),recorded=len(rows),unresolved=[],
                    payload_hashes_match=True,source_hashes_match=True,feature_prediction_hashes_match=True,
                    runs_sha256=core.digest(OUT/'runs.jsonl'),analysis_sha256=core.digest(OUT/'analysis.json')))
    print(json.dumps({'completed':len(rows),'valid':analysis['valid_predictors'],
                      'complete_factorial_states':len(factorial)}),flush=True)


if __name__ == '__main__':
    configure()
    command = sys.argv[1]
    if command == 'worker': worker(*sys.argv[2:])
    elif command == 'prepare': prepare()
    elif command == 'run': run()
    elif command == 'analyze': analyze()
    else: raise ValueError(command)
