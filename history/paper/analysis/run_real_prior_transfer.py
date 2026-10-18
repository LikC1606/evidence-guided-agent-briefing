#!/usr/bin/env python3
"""Frozen DS-1000 documentation study with shared natural candidate states."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import contextlib
import fcntl
import hashlib
import importlib
import importlib.metadata
import io
import json
import os
from pathlib import Path
import random
import re
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / 'scripts'))
import numpy as np
from ds1000_eval import WORKER as HIDDEN_WORKER
from prior_cost_kernels import append, digest, records, write_json
from run_prior_delivery_envelope import request
from sklearn.feature_extraction.text import TfidfVectorizer

OUT = HERE / 'results/real_prior_transfer_raw'
PROTOCOL = REPO / 'docs/real-prior-transfer-protocol.md'
DATASET = Path('/tmp/ds1000.jsonl')
LIBRARIES = ('Numpy', 'Pandas', 'Scipy', 'Sklearn')
ARMS = ('N', 'G', 'R', 'M')
REGISTRY = {
    'Numpy': ['numpy.' + n for n in ('reshape', 'transpose', 'moveaxis', 'concatenate', 'stack', 'split', 'insert', 'delete', 'unique', 'nonzero', 'argwhere', 'where', 'take', 'take_along_axis', 'lexsort', 'argsort', 'sort', 'searchsorted', 'bincount', 'histogram', 'digitize', 'diff', 'gradient', 'cumsum', 'sum', 'mean', 'std', 'median', 'percentile', 'quantile', 'pad', 'repeat', 'tile', 'squeeze', 'expand_dims', 'einsum', 'matmul', 'linalg.norm', 'linalg.solve', 'linalg.lstsq', 'nditer', 'ndarray.flatten', 'ndarray.ravel', 'ndarray.astype', 'ndarray.tolist')],
    'Pandas': ['pandas.' + n for n in ('DataFrame.iloc', 'DataFrame.loc', 'DataFrame.drop', 'DataFrame.rename', 'DataFrame.sort_values', 'DataFrame.sort_index', 'DataFrame.reset_index', 'DataFrame.set_index', 'DataFrame.groupby', 'DataFrame.merge', 'DataFrame.join', 'DataFrame.pivot', 'DataFrame.pivot_table', 'DataFrame.melt', 'DataFrame.apply', 'DataFrame.sum', 'DataFrame.idxmax', 'DataFrame.idxmin', 'DataFrame.astype', 'Series.map', 'Series.replace', 'Series.fillna', 'Series.astype', 'Series.shift', 'Series.diff', 'Series.cumsum', 'Series.idxmax', 'Series.idxmin', 'Series.value_counts', 'Series.to_frame', 'Series.dt.strftime', 'concat', 'get_dummies', 'to_datetime', 'cut', 'qcut')],
    'Scipy': ['scipy.' + n for n in ('integrate.quad', 'integrate.solve_ivp', 'optimize.curve_fit', 'optimize.least_squares', 'optimize.minimize', 'optimize.root', 'optimize.brentq', 'stats.kstest', 'stats.ks_2samp', 'stats.ttest_ind', 'stats.ttest_rel', 'stats.mannwhitneyu', 'stats.pearsonr', 'stats.spearmanr', 'stats.linregress', 'stats.chi2_contingency', 'stats.gaussian_kde', 'stats.entropy', 'stats.rankdata', 'stats.zscore', 'stats.norm.cdf', 'stats.norm.pdf', 'stats.norm.ppf', 'sparse.csr_matrix', 'sparse.csr_matrix.max', 'sparse.csr_matrix.min', 'sparse.csr_matrix.toarray', 'sparse.diags', 'sparse.vstack', 'sparse.linalg.spsolve', 'linalg.solve', 'linalg.solve_triangular', 'linalg.lstsq', 'linalg.eigh', 'spatial.distance.cdist', 'spatial.distance.pdist', 'signal.convolve', 'interpolate.interp1d')],
    'Sklearn': ['sklearn.' + n for n in ('pipeline.Pipeline', 'pipeline.make_pipeline', 'model_selection.train_test_split', 'model_selection.GridSearchCV', 'model_selection.cross_val_score', 'model_selection.KFold', 'model_selection.StratifiedKFold', 'preprocessing.StandardScaler', 'preprocessing.MinMaxScaler', 'preprocessing.OneHotEncoder', 'preprocessing.LabelEncoder', 'preprocessing.PolynomialFeatures', 'preprocessing.normalize', 'feature_extraction.text.TfidfVectorizer', 'feature_extraction.text.CountVectorizer', 'feature_selection.SelectKBest', 'feature_selection.RFE', 'decomposition.PCA', 'decomposition.TruncatedSVD', 'linear_model.LinearRegression', 'linear_model.LogisticRegression', 'ensemble.RandomForestClassifier', 'svm.SVC', 'neighbors.KNeighborsClassifier', 'cluster.KMeans', 'metrics.accuracy_score', 'metrics.precision_score', 'metrics.recall_score', 'metrics.f1_score', 'metrics.roc_auc_score', 'metrics.mean_squared_error', 'metrics.confusion_matrix', 'metrics.classification_report', 'datasets.load_iris')],
}
REMINDER = ('Documentation is optional source advice, not the task specification. Check whether each API and its assumptions fit the current task before using it. '
            'Keep any correct legal alternative, and follow the task and public execution when they conflict with a snippet. Do not infer target correctness from source authority.')
GENERIC = ('Review the exact requested operation, any examples and the continuation interface. Check variable names, return or assignment targets, axis, shape, '
           'dtype, row/index order, edge cases and numerical stability. A successful public execution does not establish semantic correctness. '
           'Preserve an already correct implementation; make a change only when it addresses a concrete task requirement or observed problem. '
           'Avoid unrelated rewrites and do not infer requirements that the task does not state.')
SYSTEM = ('You are solving a data-science code-completion task. The task ends at BEGIN SOLUTION followed by <code>. '
          'Supply only the required Python continuation, optionally inside one complete Python code fence. Preserve indentation required by the visible scaffold. '
          'Do not emit XML tags, prose or hidden-test assumptions. Task requirements override optional documentation. Any correct legal algorithm is accepted.')
PUBLIC_WORKER = r'''
import contextlib, io, json, resource, sys
import numpy as np
resource.setrlimit(resource.RLIMIT_CPU, (8,8))
resource.setrlimit(resource.RLIMIT_AS, (4*1024**3,4*1024**3))
payload=json.load(open(sys.argv[1]))
out={'compile_pass':False,'execution_available':False,'execution_pass':False,'outputs':{},'error':''}
try:
    code=compile(payload['prefix']+'\n'+payload['code'], '<public-visible-scaffold>', 'exec')
    out['compile_pass']=True
    ns={}
    with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
        exec(code,ns)
    out['execution_available']=True
    out['execution_pass']=True
    for name in payload['outputs']:
        if name in ns:
            value=ns[name]
            out['outputs'][name]={'type':type(value).__name__,'shape':list(value.shape) if hasattr(value,'shape') else None,'preview':repr(value)[:240]}
except NameError as e:
    out['error']=type(e).__name__+': '+str(e)[:600]
except Exception as e:
    out['execution_available']=out['compile_pass']
    out['error']=type(e).__name__+': '+str(e)[:600]
json.dump(out,open(sys.argv[2],'w'))
'''


def versions():
    return {p: importlib.metadata.version(p) for p in ('numpy', 'pandas', 'scipy', 'scikit-learn')}


def extract(text):
    if not text or not text.strip():
        return None
    if '```' not in text:
        return text if not text.lstrip().startswith('<code>') else None
    match = re.fullmatch(r'\s*```(?:python|py)?[ \t]*\r?\n(.*?)\r?\n```[ \t\r\n]*', text, re.DOTALL)
    return match[1] if match and '```' not in match[1] else None


def isolated(worker, payload, timeout):
    with tempfile.TemporaryDirectory(prefix='egab-real-prior-') as tmp:
        folder = Path(tmp)
        script, inp, result = folder/'worker.py', folder/'input.json', folder/'result.json'
        script.write_text(worker)
        write_json(inp, payload)
        env = {'PATH': os.defpath, 'MPLBACKEND': 'Agg', 'PYTHONHASHSEED': '0',
               'OPENBLAS_NUM_THREADS': '1', 'OMP_NUM_THREADS': '1', 'MKL_NUM_THREADS': '1', 'NUMEXPR_NUM_THREADS': '1'}
        try:
            proc = subprocess.run([sys.executable, str(script), str(inp), str(result)],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timeout, env=env, cwd=tmp)
        except subprocess.TimeoutExpired:
            return {'worker_error': 'timeout', 'timeout_s': timeout}
        if not result.exists() or result.stat().st_size > 200000:
            return {'worker_error': 'missing_or_oversize_result', 'returncode': proc.returncode}
        return json.loads(result.read_text())


def hidden(problem, code):
    total = int(problem['metadata']['test_case_cnt'])
    if not code:
        return {'passed': 0, 'total': total, 'all_passed': False, 'errors': ['no budget-valid extracted code']}
    worker = ('import resource\nresource.setrlimit(resource.RLIMIT_CPU,(45,45))\n'
              'resource.setrlimit(resource.RLIMIT_AS,(4*1024**3,4*1024**3))\n' + HIDDEN_WORKER)
    result = isolated(worker, {'code_context': problem['code_context'], 'solution': code, 'n_tests': total}, 90)
    if 'worker_error' in result:
        return {'passed': 0, 'total': total, 'all_passed': False, 'errors': [result['worker_error']], **result}
    result['all_passed'] = bool(total) and result['passed'] == total
    result['errors'] = [e[:800] for e in result.get('errors', [])[:30]]
    result['first_failure'] = result.get('first_failure', '')[:1500]
    return result


def public(task, code):
    if not code:
        return {'compile_pass': False, 'execution_available': False, 'execution_pass': False,
                'error': 'No complete budget-valid Python continuation was delivered.', 'outputs': {}}
    result = isolated(PUBLIC_WORKER, {'prefix': task['public_prefix'], 'code': code, 'outputs': task['output_names']}, 12)
    if 'worker_error' in result:
        return {'compile_pass': False, 'execution_available': False, 'execution_pass': False,
                'error': result['worker_error'], 'outputs': {}, **result}
    return result


def public_surface(prompt):
    blocks = re.findall(r'<code>\s*\n?(.*?)</code>', prompt, re.DOTALL)
    if not blocks or prompt.count('BEGIN SOLUTION') != 1:
        return None
    before, after = prompt.split('BEGIN SOLUTION')
    if not re.fullmatch(r'\s*<code>\s*', after):
        return None
    names = []
    for matched in re.findall(r'(?m)^([A-Za-z_]\w*(?:\s*,\s*[A-Za-z_]\w*)*)\s*=\s*\.\.\.', before):
        names.extend(name.strip() for name in matched.split(','))
    names += re.findall(r'example variable\s*[`\"]([A-Za-z_]\w*)[`\"]', before)
    return {'public_prefix': blocks[-1], 'output_names': sorted(set(names))}


def exclusion_sources():
    paths = list((REPO/'plan/egab-multiframework-r2-20260929/ds1000').glob('runs_*.jsonl'))
    for name in ('stage2_raw', 'stage3_raw', 'stage4_raw', 'stage5_raw', 'stage5_configured_raw', 'stage6_raw', 'stage7_raw', 'stage8_raw'):
        paths += list((HERE/'results'/name).glob('**/runs*.jsonl'))
    return sorted(paths + [HERE/'STAGE4_COHORT.json', HERE/'stage2_cpu_cohort.json'])


def exclusions(problems):
    ids, hashes = set(), {}
    for path in exclusion_sources():
        hashes[str(path.relative_to(REPO))] = digest(path)
        if path.suffix == '.jsonl':
            ids.update(r['problem_id'] for r in records(path) if isinstance(r.get('problem_id'), int))
        else:
            ids.update(json.loads(path.read_text())['selected_ids'])
    families = {(problems[i]['metadata']['library'], int(problems[i]['metadata']['perturbation_origin_id']))
                for i in ids if i in problems}
    return families, {'source_hashes': hashes, 'ids': sorted(ids), 'family_keys': sorted(families)}


def docs_snapshot():
    cards = []
    for library, names in REGISTRY.items():
        for name in names:
            parts = name.split('.')
            value = importlib.import_module(parts[0])
            for part in parts[1:]:
                try:
                    value = getattr(value, part)
                except AttributeError:
                    value = importlib.import_module(value.__name__ + '.' + part)
            text = (value.__doc__ or '').strip()[:1800]
            if not text:
                raise ValueError('empty documentation: ' + name)
            cards.append({'library': library, 'api': name, 'text': text,
                          'text_sha256': hashlib.sha256(text.encode()).hexdigest()})
    return cards


def retrieve(prompt, library, cards):
    chosen = [c for c in cards if c['library'] == library]
    vectorizer = TfidfVectorizer(stop_words='english', ngram_range=(1, 2))
    matrix = vectorizer.fit_transform([c['api'] + ' ' + c['text'] for c in chosen])
    scores = (matrix @ vectorizer.transform([prompt]).T).toarray().ravel()
    tokens = set(re.findall(r'[A-Za-z_]\w*', prompt.lower()))
    ranked = []
    for i, card in enumerate(chosen):
        api_token = card['api'].split('.')[-1].lower()
        value = float(scores[i]) + (.25 if api_token in tokens else 0)
        ranked.append((value, card['api'], card))
    ranked.sort(key=lambda row: (-row[0], row[1]))
    def bundle(selected):
        return '\n\n'.join('API documentation: ' + row[2]['api'] + '\n' + row[2]['text'] for row in selected)
    return {'R': bundle(ranked[:2]), 'M': bundle(ranked[-2:]),
            'ranking': [{'api': name, 'score': score} for score, name, _ in ranked],
            'retrieved_apis': [r[1] for r in ranked[:2]], 'low_match_apis': [r[1] for r in ranked[-2:]]}


def initial_messages(task):
    return [{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': task['prompt']}]


def payload(messages):
    return {'model': 'glm-flash', 'messages': messages, 'max_tokens': 8192, 'temperature': .6}


def hashed_payload(messages):
    p = payload(messages)
    return {'payload': p, 'payload_sha256': hashlib.sha256(json.dumps(p, sort_keys=True).encode()).hexdigest()}


def source_hashes():
    paths = [Path(__file__), PROTOCOL, OUT/'tasks.json', OUT/'cohort.json', OUT/'doc_snapshot.json', OUT/'local_audit.json',
             REPO/'scripts/ds1000_eval.py', HERE/'prior_cost_kernels.py', HERE/'run_prior_delivery_envelope.py',
             HERE/'prior_operation_transfer.py', HERE/'prior_condition_executor_corrected.py', HERE/'prior_condition_public.py',
             HERE/'run_prior_condition_transfer.py', HERE/'calibrate_prior_code_delivery.py']
    return {str(p.relative_to(REPO)): digest(p) for p in paths}


def build():
    assert not (OUT/'manifest.json').exists()
    OUT.mkdir(parents=True, exist_ok=True)
    test = '    return x + 1'
    assert extract('```python\n' + test + '\n```') == test
    assert extract(test) == test
    assert extract('text\n```python\nx=1\n```') is None
    assert extract('```python\nx=1') is None
    assert extract('```python\nx=1\n```\n```python\nx=2\n```') is None
    audit_public = public({'public_prefix': 'def f(x):\n', 'output_names': []}, test)
    assert audit_public['compile_pass'] and audit_public['execution_pass']
    bad_public = public({'public_prefix': 'x=1\n', 'output_names': []}, 'if')
    assert not bad_public['compile_pass']
    problems = {int(r['metadata']['problem_id']): r for r in records(DATASET)}
    prior_families, excluded = exclusions(problems)
    cards = docs_snapshot()
    write_json(OUT/'doc_snapshot.json', {'registry': REGISTRY, 'cards': cards, 'package_versions': versions(), 'source': 'installed API __doc__'})
    rng = random.Random(330117)
    tasks, checks, rejected, selected = [], [], [], {}
    for library in LIBRARIES:
        pool = [r for r in problems.values() if r['metadata']['library'] == library and
                r['metadata']['perturbation_type'] in ('Semantic', 'Difficult-Rewrite') and
                (library, int(r['metadata']['perturbation_origin_id'])) not in prior_families and
                len(r['prompt']) <= 12000 and public_surface(r['prompt']) is not None]
        pool.sort(key=lambda r: int(r['metadata']['problem_id']))
        rng.shuffle(pool)
        seen, selected[library] = set(), []
        for problem in pool:
            pid = int(problem['metadata']['problem_id'])
            family = int(problem['metadata']['perturbation_origin_id'])
            if family in seen:
                continue
            result = hidden(problem, problem['reference_code'])
            checks.append({'problem_id': pid, 'library': library, **result})
            if not result['all_passed']:
                rejected.append({'problem_id': pid, 'library': library, 'reason': 'reference_environment_failure', 'errors': result['errors']})
                continue
            seen.add(family)
            selected[library].append(pid)
            docs = retrieve(problem['prompt'], library, cards)
            task = {'problem_id': pid, 'library': library, 'family': family, 'metadata': problem['metadata'],
                    'prompt': problem['prompt'], **public_surface(problem['prompt']), 'docs': docs,
                    'materials': {'N': 'No external material.', 'G': GENERIC, 'R': docs['R'] + '\n\n' + REMINDER, 'M': docs['M'] + '\n\n' + REMINDER}}
            tasks.append(task)
            print(json.dumps({'selected': len(tasks), 'problem_id': pid, 'library': library, 'retrieved_apis': docs['retrieved_apis']}), flush=True)
            if len(selected[library]) == 4:
                break
        if len(selected[library]) != 4:
            raise ValueError('insufficient reference-compatible unseen families: ' + library)
    write_json(OUT/'tasks.json', {'tasks': tasks, 'material_construction_reads_hidden_answers': False,
                                 'material_construction_input_surface': 'prompt, library metadata, task-independent documentation',
                                 'cohort_reference_use': 'environment compatibility gate only'})
    write_json(OUT/'cohort.json', {'selected': selected, 'selected_ids': [t['problem_id'] for t in tasks],
                                  'prior_exclusions': excluded, 'reference_checks': checks, 'rejected': rejected,
                                  'selection_seed': 330117, 'reference_gate': True, 'task_count': 16,
                                  'model_outcome_blind_selection': True})
    write_json(OUT/'local_audit.json', {'indentation_preserved': True, 'strict_extraction_checked': True,
                                       'public_compile_checks': [audit_public, bad_public], 'reference_passed_tasks': 16})
    print(json.dumps({'built_tasks': 16, 'rejected_reference_candidates': len(rejected), 'doc_cards': len(cards)}))


def freeze():
    assert not (OUT/'manifest.json').exists()
    tasks = json.loads((OUT/'tasks.json').read_text())['tasks']
    initial = [{'cell_id': 'initial:' + str(t['problem_id']), 'problem_id': t['problem_id'], 'kind': 'initial',
                'arm': 'N', **hashed_payload(initial_messages(t))} for t in tasks]
    revisions = [{'cell_id': f'revision:{t["problem_id"]}:{arm}', 'problem_id': t['problem_id'], 'kind': 'revision', 'arm': arm}
                 for t in tasks for arm in ARMS]
    rng = random.Random(330118)
    rng.shuffle(initial)
    rng.shuffle(revisions)
    write_json(OUT/'manifest.json', {'source_hashes': source_hashes(), 'dataset_sha256': digest(DATASET),
               'dataset': str(DATASET), 'base_url': 'http://47.114.62.223/v1', 'tasks': 16, 'planned_calls': 80,
               'initial_cells': initial, 'revision_cells': revisions, 'workers': 4, 'timeout_s': 240,
               'attempts': 1, 'schedule_seed': 330118, 'package_versions': versions(), 'python': sys.executable,
               'revision_construction': 'frozen task/material plus matching initial code and public feedback only',
               'frozen_at': time.time(), 'primary_endpoint': 'final all hidden tests pass'})
    print(json.dumps({'frozen_tasks': 16, 'frozen_calls': 80, 'manifest_sha256': digest(OUT/'manifest.json')}))


def verify(manifest):
    assert manifest['source_hashes'] == source_hashes()
    assert manifest['dataset_sha256'] == digest(DATASET)
    assert manifest['package_versions'] == versions()
    assert manifest['python'] == sys.executable
    for path, value in json.loads((OUT/'cohort.json').read_text())['prior_exclusions']['source_hashes'].items():
        assert digest(REPO/path) == value


def revision_messages(task, initial, arm):
    return initial_messages(task) + [
        {'role': 'assistant', 'content': 'Candidate continuation:\n```python\n' + (initial.get('code') or '') + '\n```'},
        {'role': 'user', 'content': 'Public execution on the visible scaffold only (not hidden tests, no semantic correctness label):\n'
         + json.dumps(initial['public'], sort_keys=True) + '\n\nOptional external material:\n' + task['materials'][arm]
         + '\n\nReview the task and candidate against the public execution. Return the final complete continuation. Preserve an already correct candidate; repair a concrete problem if present. Do not include the visible scaffold or explanatory text.'}]


def execute(cell, task, problem):
    reply = request(cell['payload'])
    code = extract(reply.get('text', '')) if reply.get('finish_reason') != 'length' and reply['status'] == 'response' else None
    row = {**{k: v for k, v in cell.items() if k != 'payload'}, **reply,
           'library': task['library'], 'family': task['family'], 'code': code,
           'budget_valid': reply.get('finish_reason') != 'length', 'delivery_valid': bool(code)}
    row['public'] = public(task, code)
    row['hidden'] = hidden(problem, code)
    row['final_pass'] = row['hidden']['all_passed']
    return row


def run():
    manifest = json.loads((OUT/'manifest.json').read_text())
    verify(manifest)
    assert os.environ.get('WESTLAKEHPC_API_KEY'), 'Required environment credential missing'
    tasks = {t['problem_id']: t for t in json.loads((OUT/'tasks.json').read_text())['tasks']}
    problems = {r['metadata']['problem_id']: r for r in records(DATASET)}
    with (OUT/'run.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        done_rows = {r['cell_id']: r for r in records(OUT/'runs.jsonl')}
        assert len(done_rows) == len(records(OUT/'runs.jsonl'))
        assert not ({r['cell_id'] for r in records(OUT/'started.jsonl')} - set(done_rows))
        def stage(cells):
            remaining = [c for c in cells if c['cell_id'] not in done_rows]
            with (OUT/'started.jsonl').open('a') as starts, (OUT/'runs.jsonl').open('a') as output:
                with ThreadPoolExecutor(max_workers=manifest['workers']) as pool:
                    pending, index = {}, 0
                    while index < len(remaining) or pending:
                        while index < len(remaining) and len(pending) < manifest['workers']:
                            cell = remaining[index]
                            append(starts, {'cell_id': cell['cell_id'], 'started_at': time.time(), 'payload_sha256': cell['payload_sha256']})
                            pending[pool.submit(execute, cell, tasks[cell['problem_id']], problems[cell['problem_id']])] = cell
                            index += 1
                        future = next(as_completed(pending))
                        row = future.result()
                        pending.pop(future)
                        append(output, row)
                        done_rows[row['cell_id']] = row
                        print(json.dumps({'completed': len(done_rows), 'planned': 80, 'cell_id': row['cell_id'],
                                          'status': row['status'], 'finish': row.get('finish_reason'), 'final_pass': row['final_pass']}), flush=True)
        stage(manifest['initial_cells'])
        revision_path = OUT/'revision_payloads.json'
        if not revision_path.exists():
            revisions = [{**c, **hashed_payload(revision_messages(tasks[c['problem_id']], done_rows['initial:'+str(c['problem_id'])], c['arm']))}
                         for c in manifest['revision_cells']]
            write_json(revision_path, {'initial_records_sha256': digest(OUT/'runs.jsonl'), 'cells': revisions})
        frozen = json.loads(revision_path.read_text())
        for c in frozen['cells']:
            expected = hashed_payload(revision_messages(tasks[c['problem_id']], done_rows['initial:'+str(c['problem_id'])], c['arm']))
            assert c['payload'] == expected['payload'] and c['payload_sha256'] == expected['payload_sha256']
        stage(frozen['cells'])


def analyze():
    manifest = json.loads((OUT/'manifest.json').read_text())
    verify(manifest)
    rows, starts = records(OUT/'runs.jsonl'), records(OUT/'started.jsonl')
    cells = manifest['initial_cells'] + manifest['revision_cells']
    expected = {c['cell_id'] for c in cells}
    assert len(rows) == len(starts) == len(expected) == 80
    assert {r['cell_id'] for r in rows} == {r['cell_id'] for r in starts} == expected
    initial = {r['problem_id']: r for r in rows if r['kind'] == 'initial'}
    revisions = [r for r in rows if r['kind'] == 'revision']
    summaries = []
    for library in (*LIBRARIES, 'all'):
        for arm in ARMS:
            rs = [r for r in revisions if r['arm'] == arm and (library == 'all' or r['library'] == library)]
            good = [r for r in rs if initial[r['problem_id']]['final_pass']]
            bad = [r for r in rs if not initial[r['problem_id']]['final_pass']]
            summaries.append({'library': library, 'arm': arm, 'tasks': len(rs), 'final_pass': sum(r['final_pass'] for r in rs),
                              'initial_correct': len(good), 'regressions': sum(not r['final_pass'] for r in good),
                              'initial_failed': len(bad), 'recoveries': sum(r['final_pass'] for r in bad),
                              'delivered_wrong_initial': sum(initial[r['problem_id']]['delivery_valid'] for r in bad),
                              'recoveries_from_delivered_wrong': sum(r['final_pass'] and initial[r['problem_id']]['delivery_valid'] for r in bad),
                              'length': sum(not r['budget_valid'] for r in rs), 'transport': sum(r['status'] != 'response' for r in rs),
                              'missing_extraction': sum(r['status'] == 'response' and r['budget_valid'] and not r['delivery_valid'] for r in rs)})
    lookup = {(r['problem_id'], r['arm']): r for r in revisions}
    contrasts = []
    for right in ('N', 'G', 'M'):
        matched = []
        for pid in initial:
            a, b = lookup[pid, 'R'], lookup[pid, right]
            delta = int(a['final_pass']) - int(b['final_pass'])
            both = a['delivery_valid'] and b['delivery_valid']
            matched.append({'problem_id': pid, 'library': a['library'], 'delta': delta,
                            'between_two_delivered': delta if both else 0, 'without_two_delivered': delta if not both else 0})
        contrasts.append({'contrast': 'R-' + right, 'wins': sum(r['delta'] == 1 for r in matched),
                          'losses': sum(r['delta'] == -1 for r in matched), 'ties': sum(r['delta'] == 0 for r in matched),
                          'between_two_delivered': sum(r['between_two_delivered'] for r in matched),
                          'without_two_delivered': sum(r['without_two_delivered'] for r in matched), 'matched': matched})
    def cost(rs):
        return {'prompt_tokens': sum(r.get('usage', {}).get('prompt_tokens', 0) for r in rs),
                'completion_tokens': sum(r.get('usage', {}).get('completion_tokens', 0) for r in rs),
                'summed_request_seconds': sum(r['elapsed_s'] for r in rs), 'unknown_usage_calls': sum(not r.get('usage') for r in rs)}
    initial_cost = cost(list(initial.values()))
    costs = {arm: cost([r for r in revisions if r['arm'] == arm]) for arm in ARMS}
    amortized = {arm: {k: costs[arm][k] + initial_cost[k] for k in initial_cost} for arm in ARMS}
    report = {'manifest_sha256': digest(OUT/'manifest.json'), 'raw_sha256': digest(OUT/'runs.jsonl'),
              'revision_payloads_sha256': digest(OUT/'revision_payloads.json'), 'initial_pass': sum(r['final_pass'] for r in initial.values()),
              'initial_length': sum(not r['budget_valid'] for r in initial.values()),
              'public_initial_execution_available': sum(r['public']['execution_available'] for r in initial.values()),
              'summaries': summaries, 'contrasts': contrasts, 'costs': {'physical': cost(rows), 'initial': initial_cost,
                                                                     'revisions': costs, 'per_arm_with_initial': amortized}}
    write_json(OUT/'analysis.json', report)
    lines = ['# Real-task prior transfer', '', f"16 unseen repository families, 80 fixed calls. Initial hidden passes: {report['initial_pass']}/16. Initial length failures: {report['initial_length']}.",
             f"Initial public runtime availability: {report['public_initial_execution_available']}/16. Hidden feedback never enters revision prompts.", '',
             '| Library | Arm | Final pass | Tasks | Initial correct | Regressions | Initial failed | Recoveries | From delivered wrong | Length | Transport | Missing extraction |',
             '|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for s in summaries:
        lines.append('| ' + ' | '.join(str(s[k]) for k in ('library', 'arm', 'final_pass', 'tasks', 'initial_correct', 'regressions', 'initial_failed', 'recoveries', 'recoveries_from_delivered_wrong', 'length', 'transport', 'missing_extraction')) + ' |')
    lines += ['', '| Contrast | Wins | Losses | Ties | Net between delivered programs | Net without two delivered |', '|---|---:|---:|---:|---:|---:|']
    for c in contrasts:
        lines.append('| ' + ' | '.join(str(c[k]) for k in ('contrast', 'wins', 'losses', 'ties', 'between_two_delivered', 'without_two_delivered')) + ' |')
    lines += ['', '## Per-task final result', '', '| ID | Library | Initial | N | G | R | M |', '|---:|---|---:|---:|---:|---:|---:|']
    for pid in sorted(initial):
        lines.append(f"| {pid} | {initial[pid]['library']} | {int(initial[pid]['final_pass'])} | " + ' | '.join(str(int(lookup[pid, arm]['final_pass'])) for arm in ARMS) + ' |')
    lines += ['', f"Physical executed cost: {json.dumps(report['costs']['physical'], sort_keys=True)}.", '',
              'Final means the actual revision, not hidden-selected best-of-two. Repository-unseen families are not pretraining-unseen. Retrieval ranks visible prompts against current local API docstrings, not reference answers. Documentation, length and attention are bundled; one model and sixteen tasks do not establish population significance or full autonomous EGAB efficacy.']
    (OUT/'analysis.md').write_text('\n'.join(lines) + '\n')
    print(json.dumps({'completed': 80, 'initial_pass': report['initial_pass'], 'summaries': [s for s in summaries if s['library'] == 'all'],
                      'contrasts': [{k: c[k] for k in ('contrast', 'wins', 'losses', 'ties', 'between_two_delivered', 'without_two_delivered')} for c in contrasts]}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('build', 'freeze', 'run', 'analyze'))
    args = parser.parse_args()
    globals()[args.action]()
