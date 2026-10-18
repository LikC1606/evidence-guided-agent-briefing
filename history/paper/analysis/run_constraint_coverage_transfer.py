#!/usr/bin/env python3
"""Frozen DS-1000 study separating API knowledge from visible constraints."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import importlib
import importlib.metadata
import json
import os
from pathlib import Path
import random
import re
import sys
import time

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
import run_real_prior_transfer as rt

OUT = HERE / 'results/constraint_coverage_transfer_raw'
PROTOCOL = REPO / 'docs/constraint-coverage-transfer-protocol.md'
DATASET = Path('/tmp/ds1000.jsonl')
LIBRARIES = ('Numpy', 'Pandas', 'Scipy')
ARMS = ('N', 'A', 'C', 'B')
DRAWS = (0, 1)
SELECTION_SEED = 440201
SCHEDULE_SEED = 440202

REGISTRY = {
    'Numpy': ['numpy.' + n for n in (
        'reshape', 'transpose', 'moveaxis', 'insert', 'delete', 'unique',
        'nonzero', 'argwhere', 'where', 'isin', 'iscomplex', 'isreal',
        'searchsorted', 'sort', 'argsort', 'all', 'any', 'pad', 'repeat',
        'tile', 'mean', 'polyfit', 'asarray', 'array',
        'lib.stride_tricks.sliding_window_view', 'ndarray.flatten')],
    'Pandas': ['pandas.' + n for n in (
        'DataFrame.iloc', 'DataFrame.loc', 'DataFrame.reindex',
        'DataFrame.groupby', 'DataFrame.agg', 'DataFrame.apply',
        'DataFrame.sort_index', 'DataFrame.to_numpy', 'DataFrame.pivot',
        'DataFrame.dropna', 'Series.to_numpy', 'Series.isna', 'Series.map',
        'Series.astype', 'Series.value_counts', 'concat', 'to_datetime')],
    'Scipy': ['scipy.' + n for n in (
        'sparse.vstack', 'sparse.hstack', 'sparse.csr_matrix.multiply',
        'sparse.linalg.norm', 'sparse.diags', 'stats.anderson_ksamp',
        'stats.kstest', 'stats.rankdata', 'stats.zscore', 'stats.norm.cdf',
        'optimize.linear_sum_assignment', 'optimize.curve_fit',
        'spatial.distance.cdist', 'spatial.distance.pdist',
        'signal.argrelextrema', 'signal.convolve', 'integrate.solve_ivp')],
}

SYSTEM = ('You are solving a data-science code-completion task. The task ends at BEGIN SOLUTION followed by <code>. '
          'Return only the required Python continuation, optionally in one complete Python code fence. '
          'Preserve indentation. Do not emit prose, XML, hidden-test assumptions or the visible scaffold. '
          'The task and public execution define the contract; optional material is advisory.')
REMINDER = ('External material is advisory. Check every API and quoted constraint against the current task and public execution. '
            'Do not invent requirements or expected hidden values. Preserve a correct legal implementation and repair only a concrete problem.')
KEYWORDS = re.compile(r'\b(want|need|should|desired|output|result|return|shape|order|equal|remove|insert|only|must|convert|array|list|column|row|index|value)\b', re.I)


def versions():
    return {p: importlib.metadata.version(p) for p in ('numpy', 'pandas', 'scipy', 'scikit-learn')}


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + '\n')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def resolve(name):
    parts = name.split('.')
    value = importlib.import_module(parts[0])
    for part in parts[1:]:
        try:
            value = getattr(value, part)
        except AttributeError:
            value = importlib.import_module(value.__name__ + '.' + part)
    return value


def doc_snapshot():
    cards = []
    for library, names in REGISTRY.items():
        for name in names:
            value = resolve(name)
            text = (getattr(value, '__doc__', '') or '').strip()
            # Keep API return semantics even when parameter descriptions are long.
            returns = re.search(r'(?m)^\s*Returns\s*\n\s*-+\s*\n', text)
            if returns and len(text) > 2000:
                tail = text[returns.start():]
                tail = re.split(r'\n\s*(?:See Also|Notes|References|Examples)\s*\n\s*-+', tail)[0]
                text = text[:1400] + '\n[parameter section shortened]\n' + tail[:600]
            else:
                text = text[:2000]
            if not text:
                raise ValueError('empty API documentation: ' + name)
            cards.append({'library': library, 'api': name, 'text': text,
                          'text_sha256': hashlib.sha256(text.encode()).hexdigest()})
    return cards


def retrieve(prompt, library, cards):
    chosen = [c for c in cards if c['library'] == library]
    from sklearn.feature_extraction.text import TfidfVectorizer
    vectorizer = TfidfVectorizer(stop_words='english', ngram_range=(1, 2))
    matrix = vectorizer.fit_transform([c['api'] + ' ' + c['text'] for c in chosen])
    scores = (matrix @ vectorizer.transform([prompt]).T).toarray().ravel()
    tokens = set(re.findall(r'[A-Za-z_]\w*', prompt.lower()))
    ranked = []
    for i, card in enumerate(chosen):
        final = card['api'].split('.')[-1].lower()
        ranked.append((float(scores[i]) + (.25 if final in tokens else 0), card['api'], card))
    ranked.sort(key=lambda row: (-row[0], row[1]))
    selected = ranked[:2]
    bundle = '\n\n'.join('API documentation: ' + row[2]['api'] + '\n' + row[2]['text'] for row in selected)
    return {'A': bundle + '\n\n' + REMINDER,
            'ranking': [{'api': name, 'score': score} for score, name, _ in ranked],
            'retrieved_apis': [row[1] for row in selected]}


def contract_card(task):
    before = task['prompt'].split('BEGIN SOLUTION', 1)[0]
    blocks = re.findall(r'<code>\s*\n?(.*?)</code>', before, re.DOTALL)
    paragraphs = re.split(r'\n\s*\n', before)
    selected = []
    for paragraph in paragraphs:
        clean = paragraph.strip()
        if clean and KEYWORDS.search(clean) and not clean.startswith('A:'):
            selected.append(clean)
    scaffold = blocks[-1].strip() if blocks else ''
    text = 'Quoted visible-task constraints (not a solution):\n' + '\n\n'.join(selected)
    if scaffold:
        text += '\n\nVisible scaffold:\n<code>\n' + scaffold + '\n</code>'
    if len(text) > 1700:
        text = text[:1350] + '\n...[middle omitted mechanically]...\n' + text[-300:]
    return text + '\n\n' + REMINDER


def payload(messages):
    return {'model': 'glm-flash', 'messages': messages, 'max_tokens': 8192, 'temperature': .6}


def hashed(messages):
    p = payload(messages)
    return {'payload': p, 'payload_sha256': hashlib.sha256(json.dumps(p, sort_keys=True, ensure_ascii=False).encode()).hexdigest()}


def build():
    assert not (OUT / 'manifest.json').exists()
    OUT.mkdir(parents=True, exist_ok=True)
    continuation = '    return x + 1'
    assert rt.extract('```python\n' + continuation + '\n```') == continuation
    assert rt.extract('<code>\nx = 1\n</code>') is None
    assert rt.extract('Explanation\n```python\nx=1\n```') is None
    problems = {int(r['metadata']['problem_id']): r for r in rt.records(DATASET)}
    prior, excluded = rt.exclusions(problems)
    old_tasks = json.loads((HERE / 'results/real_prior_transfer_raw/tasks.json').read_text())['tasks']
    prior |= {(t['library'], int(t['family'])) for t in old_tasks}
    cards = doc_snapshot()
    write_json(OUT / 'doc_snapshot.json', {'registry': REGISTRY, 'cards': cards, 'package_versions': versions(),
                                           'source': 'installed API __doc__, bounded summary/parameters plus Returns'})
    rng = random.Random(SELECTION_SEED)
    tasks, rejected, selected = [], [], {}
    for library in LIBRARIES:
        pool = [r for r in problems.values() if r['metadata']['library'] == library and
                r['metadata']['perturbation_type'] in ('Semantic', 'Difficult-Rewrite') and
                (library, int(r['metadata']['perturbation_origin_id'])) not in prior and
                len(r['prompt']) <= 12000 and rt.public_surface(r['prompt']) is not None]
        pool.sort(key=lambda r: int(r['metadata']['problem_id']))
        rng.shuffle(pool)
        seen, selected[library] = set(), []
        for problem in pool:
            pid = int(problem['metadata']['problem_id'])
            family = int(problem['metadata']['perturbation_origin_id'])
            if family in seen:
                continue
            ref = rt.hidden(problem, problem['reference_code'])
            if not ref['all_passed']:
                rejected.append({'problem_id': pid, 'library': library, 'reason': 'reference_environment_failure', 'errors': ref['errors']})
                continue
            seen.add(family)
            docs = retrieve(problem['prompt'], library, cards)
            surface = rt.public_surface(problem['prompt'])
            task = {'problem_id': pid, 'library': library, 'family': family, 'metadata': problem['metadata'],
                    'prompt': problem['prompt'], **surface, 'docs': docs}
            task['constraint_card'] = contract_card(task)
            task['materials'] = {'N': 'No external material.', 'A': docs['A'], 'C': task['constraint_card'],
                                 'B': docs['A'] + '\n\n' + task['constraint_card']}
            selected[library].append(pid)
            tasks.append(task)
            print(json.dumps({'selected': len(tasks), 'problem_id': pid, 'library': library,
                              'retrieved_apis': docs['retrieved_apis'],
                              'constraint_chars': len(task['constraint_card'])}), flush=True)
            if len(selected[library]) == 4:
                break
        if len(selected[library]) != 4:
            raise ValueError('insufficient fresh reference-compatible families: ' + library)
    write_json(OUT / 'tasks.json', {'tasks': tasks, 'material_reads_hidden_answers': False,
                                   'material_inputs': 'visible prompt, library metadata, task-independent API docstrings',
                                   'reference_use': 'environment compatibility gate only'})
    write_json(OUT / 'cohort.json', {'selected': selected, 'selected_ids': [t['problem_id'] for t in tasks],
                                     'prior_exclusions': excluded, 'added_previous_real_task_families': sorted(prior),
                                     'rejected': rejected, 'selection_seed': SELECTION_SEED,
                                     'reference_gate': True, 'task_count': len(tasks), 'model_outcome_blind': True})
    write_json(OUT / 'local_audit.json', {'strict_extraction_checked': True, 'reference_passed_tasks': len(tasks),
                                         'constraint_card_visible_prompt_only': True,
                                         'card_lengths': {a: [len(t['materials'][a]) for t in tasks] for a in ARMS}})
    print(json.dumps({'built_tasks': len(tasks), 'rejected_reference_candidates': len(rejected), 'doc_cards': len(cards)}))


def source_hashes():
    return {str(p.relative_to(REPO)): sha(p) for p in (Path(__file__), PROTOCOL,
        OUT / 'tasks.json', OUT / 'cohort.json', OUT / 'doc_snapshot.json', OUT / 'local_audit.json',
        REPO / 'scripts/ds1000_eval.py', HERE / 'run_real_prior_transfer.py', HERE / 'run_prior_delivery_envelope.py')}


def freeze():
    assert not (OUT / 'manifest.json').exists()
    tasks = json.loads((OUT / 'tasks.json').read_text())['tasks']
    initial = [{'cell_id': f'initial:{t["problem_id"]}:{draw}', 'problem_id': t['problem_id'], 'draw': draw, 'kind': 'initial', 'arm': 'N',
                **hashed([{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': t['prompt']}])} for t in tasks for draw in DRAWS]
    revisions = [{'cell_id': f'revision:{t["problem_id"]}:{draw}:{arm}', 'problem_id': t['problem_id'], 'draw': draw, 'kind': 'revision', 'arm': arm}
                 for t in tasks for draw in DRAWS for arm in ARMS]
    random.Random(SCHEDULE_SEED).shuffle(initial)
    random.Random(SCHEDULE_SEED + 1).shuffle(revisions)
    write_json(OUT / 'manifest.json', {'source_hashes': source_hashes(), 'dataset_sha256': sha(DATASET),
        'dataset': str(DATASET), 'base_url': 'http://47.114.62.223/v1', 'tasks': len(tasks), 'draws': list(DRAWS), 'planned_calls': len(initial) + len(revisions),
        'initial_cells': initial, 'revision_cells': revisions, 'workers': 4, 'timeout_s': 240, 'attempts': 1,
        'schedule_seed': SCHEDULE_SEED, 'package_versions': versions(), 'python': sys.executable,
        'revision_materials': 'frozen visible prompt, matching initial candidate and public feedback',
        'primary_endpoint': 'final all hidden tests pass', 'frozen_at': time.time()})
    print(json.dumps({'frozen_tasks': len(tasks), 'frozen_calls': len(initial) + len(revisions), 'manifest_sha256': sha(OUT / 'manifest.json')}))


def verify(manifest):
    assert manifest['source_hashes'] == source_hashes()
    assert manifest['dataset_sha256'] == sha(DATASET)
    assert manifest['package_versions'] == versions()
    assert manifest['python'] == sys.executable


def revision_messages(task, initial, arm):
    return [{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': task['prompt']},
            {'role': 'assistant', 'content': 'Candidate continuation:\n```python\n' + (initial.get('code') or '') + '\n```'},
            {'role': 'user', 'content': 'Public execution on the visible scaffold only (no hidden tests or semantic pass label):\n'
             + json.dumps(initial['public'], sort_keys=True) + '\n\nOptional prior material:\n' + task['materials'][arm]
             + '\n\nReturn the final complete continuation only. Preserve a correct candidate; repair a concrete task or public-execution issue.'}]


def execute(cell, task, problem):
    reply = rt.request(cell['payload'])
    code = rt.extract(reply.get('text', '')) if reply.get('status') == 'response' and reply.get('finish_reason') != 'length' else None
    row = {**{k: v for k, v in cell.items() if k != 'payload'}, **reply, 'library': task['library'], 'family': task['family'],
           'code': code, 'budget_valid': reply.get('finish_reason') != 'length', 'delivery_valid': bool(code)}
    row['public'] = rt.public(task, code)
    row['hidden'] = rt.hidden(problem, code)
    row['final_pass'] = row['hidden']['all_passed']
    return row


def run():
    manifest = json.loads((OUT / 'manifest.json').read_text())
    verify(manifest)
    assert os.environ.get('WESTLAKEHPC_API_KEY'), 'Required environment credential missing'
    tasks = {t['problem_id']: t for t in json.loads((OUT / 'tasks.json').read_text())['tasks']}
    problems = {int(r['metadata']['problem_id']): r for r in rt.records(DATASET)}
    lock_path = OUT / 'run.lock'
    with lock_path.open('a') as lock:
        import fcntl
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        done = {r['cell_id']: r for r in rt.records(OUT / 'runs.jsonl')}
        assert len(done) == len(rt.records(OUT / 'runs.jsonl'))
        assert not ({r['cell_id'] for r in rt.records(OUT / 'started.jsonl')} - set(done))
        def stage(cells):
            remaining = [c for c in cells if c['cell_id'] not in done]
            with (OUT / 'started.jsonl').open('a') as starts, (OUT / 'runs.jsonl').open('a') as output:
                with ThreadPoolExecutor(max_workers=manifest['workers']) as pool:
                    pending, index = {}, 0
                    while index < len(remaining) or pending:
                        while index < len(remaining) and len(pending) < manifest['workers']:
                            cell = remaining[index]
                            rt.append(starts, {'cell_id': cell['cell_id'], 'started_at': time.time(), 'payload_sha256': cell['payload_sha256']})
                            pending[pool.submit(execute, cell, tasks[cell['problem_id']], problems[cell['problem_id']])] = cell
                            index += 1
                        future = next(as_completed(pending))
                        row = future.result(); pending.pop(future)
                        rt.append(output, row); done[row['cell_id']] = row
                        print(json.dumps({'completed': len(done), 'planned': manifest['planned_calls'], 'cell_id': row['cell_id'],
                                          'status': row['status'], 'finish': row.get('finish_reason'), 'final_pass': row['final_pass']}), flush=True)
        stage(manifest['initial_cells'])
        rev_path = OUT / 'revision_payloads.json'
        if not rev_path.exists():
            cells = [{**c, **hashed(revision_messages(tasks[c['problem_id']], done[f'initial:{c["problem_id"]}:{c["draw"]}'], c['arm']))}
                     for c in manifest['revision_cells']]
            write_json(rev_path, {'initial_records_sha256': sha(OUT / 'runs.jsonl'), 'cells': cells})
        frozen = json.loads(rev_path.read_text())
        for c in frozen['cells']:
            expected = hashed(revision_messages(tasks[c['problem_id']], done[f'initial:{c["problem_id"]}:{c["draw"]}'], c['arm']))
            assert c['payload'] == expected['payload'] and c['payload_sha256'] == expected['payload_sha256']
        stage(frozen['cells'])


def analyze():
    manifest = json.loads((OUT / 'manifest.json').read_text()); verify(manifest)
    rows, starts = rt.records(OUT / 'runs.jsonl'), rt.records(OUT / 'started.jsonl')
    expected = {c['cell_id'] for c in manifest['initial_cells'] + manifest['revision_cells']}
    assert len(rows) == len(starts) == len(expected) == manifest['planned_calls']
    assert {r['cell_id'] for r in rows} == expected == {r['cell_id'] for r in starts}
    initial = {(r['problem_id'], r['draw']): r for r in rows if r['kind'] == 'initial'}
    revisions = [r for r in rows if r['kind'] == 'revision']
    summaries, lookup = [], {(r['problem_id'], r['draw'], r['arm']): r for r in revisions}
    for arm in ARMS:
        rs = [r for r in revisions if r['arm'] == arm]
        good = [r for r in rs if initial[r['problem_id'], r['draw']]['final_pass']]
        bad = [r for r in rs if not initial[r['problem_id'], r['draw']]['final_pass']]
        summaries.append({'arm': arm, 'tasks': len(rs), 'final_pass': sum(r['final_pass'] for r in rs),
                          'initial_correct': len(good), 'regressions': sum(not r['final_pass'] for r in good),
                          'initial_failed': len(bad), 'recoveries': sum(r['final_pass'] for r in bad),
                          'recoveries_from_delivered_wrong': sum(r['final_pass'] and initial[r['problem_id'], r['draw']]['delivery_valid'] for r in bad),
                          'length': sum(not r['budget_valid'] for r in rs), 'transport': sum(r['status'] != 'response' for r in rs),
                          'missing_extraction': sum(r['status'] == 'response' and r['budget_valid'] and not r['delivery_valid'] for r in rs)})
    contrasts = []
    for left_arm, right in (('C', 'N'), ('A', 'N'), ('B', 'C'), ('B', 'A'), ('B', 'N')):
        matched = []
        for pid, draw in initial:
            left, other = lookup[pid, draw, left_arm], lookup[pid, draw, right]
            delta = int(left['final_pass']) - int(other['final_pass'])
            both = left['delivery_valid'] and other['delivery_valid']
            matched.append({'problem_id': pid, 'draw': draw, 'delta': delta, 'between_two_delivered': delta if both else 0, 'without_two_delivered': delta if not both else 0})
        contrasts.append({'contrast': left_arm + '-' + right, 'wins': sum(x['delta'] == 1 for x in matched), 'losses': sum(x['delta'] == -1 for x in matched),
                          'ties': sum(x['delta'] == 0 for x in matched), 'between_two_delivered': sum(x['between_two_delivered'] for x in matched),
                          'without_two_delivered': sum(x['without_two_delivered'] for x in matched), 'matched': matched})
    def cost(rs):
        return {'prompt_tokens': sum(r.get('usage', {}).get('prompt_tokens', 0) for r in rs), 'completion_tokens': sum(r.get('usage', {}).get('completion_tokens', 0) for r in rs),
                'summed_request_seconds': sum(r['elapsed_s'] for r in rs), 'unknown_usage_calls': sum(not r.get('usage') for r in rs)}
    report = {'manifest_sha256': sha(OUT / 'manifest.json'), 'raw_sha256': sha(OUT / 'runs.jsonl'), 'revision_payloads_sha256': sha(OUT / 'revision_payloads.json'),
              'initial_pass': sum(r['final_pass'] for r in initial.values()), 'initial_public_execution_available': sum(r['public']['execution_available'] for r in initial.values()),
              'summaries': summaries, 'contrasts': contrasts, 'costs': {'physical': cost(rows), 'initial': cost(list(initial.values())),
              'revisions': {a: cost([r for r in revisions if r['arm'] == a]) for a in ARMS}}}
    report['by_draw'] = {str(d): {a: sum(r['final_pass'] for r in revisions if r['draw'] == d and r['arm'] == a) for a in ARMS} for d in DRAWS}
    report['initial_states'] = {'correct': report['initial_pass'],
        'extracted_incorrect': sum(r['delivery_valid'] and not r['final_pass'] for r in initial.values()),
        'length': sum(r.get('finish_reason') == 'length' for r in initial.values()),
        'missing_extraction': sum(r['status'] == 'response' and r.get('finish_reason') != 'length' and not r['delivery_valid'] for r in initial.values())}
    write_json(OUT / 'analysis.json', report)
    lines = ['# Constraint-coverage prior transfer', '', f"12 tasks, two draws, 120 fixed calls. Initial hidden passes: {report['initial_pass']}/24.",
             f"Initial public runtime availability: {sum(r['public']['execution_available'] for r in initial.values())}/24.", '',
             '| Arm | Final pass | Initial correct | Regressions | Initial failed | Recoveries | From delivered wrong | Length | Transport | Missing extraction |',
             '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for s in summaries:
        lines.append('| ' + ' | '.join(str(s[k]) for k in ('arm','final_pass','initial_correct','regressions','initial_failed','recoveries','recoveries_from_delivered_wrong','length','transport','missing_extraction')) + ' |')
    lines += ['', '| Contrast | Wins | Losses | Ties | Net between delivered | Net without two delivered |', '|---|---:|---:|---:|---:|---:|']
    for c in contrasts:
        lines.append('| ' + ' | '.join(str(c[k]) for k in ('contrast','wins','losses','ties','between_two_delivered','without_two_delivered')) + ' |')
    lines += ['', '| ID | Draw | Library | Initial | N | A | C | B |', '|---:|---:|---|---:|---:|---:|---:|---:|']
    for pid, draw in sorted(initial):
        lines.append('| ' + ' | '.join([str(pid), str(draw), initial[pid,draw]['library'], str(int(initial[pid,draw]['final_pass']))] + [str(int(lookup[pid,draw,a]['final_pass'])) for a in ARMS]) + ' |')
    lines += ['', 'Final is the actual revision, not hidden-selected best-of-two. API and contract cards are bundled with prompt length and attention. One model and twelve tasks do not establish a universal prior law.']
    (OUT / 'analysis.md').write_text('\n'.join(lines) + '\n')
    print(json.dumps({'completed': manifest['planned_calls'], 'initial_pass': report['initial_pass'], 'summaries': summaries, 'contrasts': [{k:c[k] for k in ('contrast','wins','losses','ties','between_two_delivered','without_two_delivered')} for c in contrasts]}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('action', choices=('build','freeze','run','analyze'))
    globals()[parser.parse_args().action]()
