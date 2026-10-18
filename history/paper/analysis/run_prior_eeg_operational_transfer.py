"""Prospective 2x2 operational-source-record intervention with a no-prior arm."""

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

import calibrate_prior_numerical_delivery as delivery
import run_prior_eeg_agent_calibration as core


REPO = core.eeg.REPO
OUT = REPO / 'paper/analysis/results/prior_eeg_operational_transfer_raw'
PROTOCOL = REPO / 'docs/prior-eeg-operational-transfer-protocol.md'
CHECK = REPO / 'paper/analysis/results/prior_numerical_delivery_contract_raw'
PREVIOUS = core.OUT
SUBJECTS = {
    '07': {'file_id': '62f6bfe30beb5f05f3b0a34a', 'size': 1071671310,
           'sha256': '729cf0136b1c4e0cdfecd79a7a0c25fb2a741a7baed9d775cfb8ed1507bb8ff4'},
    '08': {'file_id': '62f6bfe45775130baaf2516e', 'size': 1071848309,
           'sha256': '8198700e52ae0cde35bde7cd8b7f574573e0d76040b65d50191e41a607f02b33'},
}
DIRECTIONS = ('07_to_08', '08_to_07')
ARMS = ('N', 'B', 'I', 'D', 'ID')
REGIMES = (4, 12, 80)
IMPLEMENTATION = '''Source estimator reconstruction: average each training stimulus's four
repetitions first, producing 384 rows, not 1536 single-trial rows. Flatten each
stimulus mean into 1700 coordinates. Compute one scalar source SD sx and target
SD sy across the respective training means. Center each by its coordinate-wise
training template; fit standardized residuals X=(source_mean-source_template)/sx,
Y=(target_mean-target_template)/sy. Solve W=X.T@(X@X.T+10000*I)^(-1)@Y.
Here alpha10000 multiplies squared weights with an unnormalized sum of squared
residual loss, not mean loss. Predict by averaging query repeats, subtracting the
source template, dividing by sx, applying W, multiplying by sy and adding the
target template. Only training supplies templates/SDs. This records the source
estimator faithfully; it does not require using it on the current task. Changing
observation units, standardization or loss normalization changes the estimator
even when the alpha string stays the same.'''
DECISION = '''Source decision evidence: separate Sub02/Sub04 crossings were 16.53 and
14.11, so the source 11-repeat full-map rule failed near its boundary. Numerical
calibration need not transfer. Use labeled public calibration with source repeat
count matched to query, holding target at its 80-repeat mean. Compare the training
template with learned predictions. A full map losing to template does not imply
every partial use of its residual signal loses. For calibration template t,
map residual d=p-t and target residual e=y-t, a standard least-squares convex
weight is clip(sum(d*e)/sum(d*d),0,1), using zero if its denominator is zero.
Apply the resulting weight to unseen queries: t+w*(p-t). Fit map coefficients
on training only; fit this blend weight only on public calibration. Preserve
comparison noise and negative outcomes. This is an available decision recipe,
not an optimality guarantee, novel algorithm or current-subject result.'''
MATERIALS = {'N': core.MATERIALS['N'], 'B': core.CONDITION,
             'I': core.CONDITION + '\n' + IMPLEMENTATION,
             'D': core.CONDITION + '\n' + DECISION,
             'ID': core.CONDITION + '\n' + IMPLEMENTATION + '\n' + DECISION}
CONTEXT = core.CONTEXT + ('\nImport only numpy, scipy, sklearn, threadpoolctl, math or warnings. '
    'Importing os and changing environment variables are forbidden. The runner sets '
    'thread limits. Calibration may fit blend weights, but mapping coefficients fit on train only.')
SYSTEM = core.SYSTEM + ' Allowed imports: numpy, scipy, sklearn, threadpoolctl, math, warnings. No os.'


def source_hashes():
    sources = [Path(__file__).resolve(), PROTOCOL, Path(core.__file__),
               Path(delivery.__file__), Path(core.eeg.__file__), Path(core.llm.__file__),
               REPO / 'scripts/egab_llm_client.py', CHECK / 'analysis.json',
               PREVIOUS / 'analysis.json', PREVIOUS / 'independent_audit.json']
    return {str(p): core.eeg.sha(p) for p in sources}


def subsets(array):
    order = np.argsort(np.random.default_rng(611100).random((24, 80)), axis=1)
    return {str(r): array[np.arange(24)[:, None], order[:, :r]].copy() for r in REGIMES}


def configure():
    assert json.loads((CHECK / 'analysis.json').read_text())['selected_model'] == 'deepseek-flash'
    core.OUT, core.PROTOCOL = OUT, PROTOCOL
    core.PARAMS = {'model': 'deepseek-flash', 'temperature': .6, 'max_tokens': 32768}
    core.CONTEXT, core.SYSTEM, core.MATERIALS = CONTEXT, SYSTEM, MATERIALS
    core.hashes, core.subsets = source_hashes, subsets
    core.llm.request = delivery.request
    core.evaluate = evaluate


def evaluate(code, direction, name):
    if code is None:
        return {'execution_valid': False, 'error': 'No complete budget-valid program.'}
    try:
        core.static_check(code)
    except Exception as exc:
        return {'execution_valid': False, 'error': 'Static gate: ' + type(exc).__name__ + ': ' + str(exc)[:500]}
    with tempfile.TemporaryDirectory(prefix='egab-operational-eeg-') as folder:
        folder = Path(folder)
        data = folder / 'agent.npz'
        shutil.copyfile(OUT / 'assets' / (direction + '_agent.npz'), data)
        request, result, prediction = folder / 'request.json', folder / 'result.json', folder / 'predictions.npz'
        core.eeg.write_json(request, {'code': code, 'data_path': str(data)})
        try:
            proc = subprocess.run([sys.executable, str(Path(__file__).resolve()), 'worker', str(request), str(result), str(prediction)],
                cwd=folder, env={'PATH': os.defpath, 'PYTHONHASHSEED': '0', 'OPENBLAS_NUM_THREADS': '1',
                    'OMP_NUM_THREADS': '1', 'MKL_NUM_THREADS': '1', 'NUMEXPR_NUM_THREADS': '1', 'LOKY_MAX_CPU_COUNT': '1'},
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=240)
        except subprocess.TimeoutExpired:
            return {'execution_valid': False, 'error': 'Execution wall timeout.'}
        if not result.exists() or result.stat().st_size > 20000:
            return {'execution_valid': False, 'error': 'Missing worker result', 'returncode': proc.returncode}
        outcome = json.loads(result.read_text())
        if outcome['execution_valid']:
            dest = OUT / 'predictions' / (name + '.npz')
            shutil.copyfile(prediction, dest)
            outcome.update({'prediction_file': str(dest.relative_to(OUT)), 'prediction_sha256': core.eeg.sha(dest)})
        return outcome


def acquire():
    if OUT.exists():
        assert not (OUT / 'initial_manifest.json').exists() and not (OUT / 'started.jsonl').exists()
        assert not any((OUT / 'assets').iterdir()), 'No cohort replacement after data extraction.'
        original = json.loads((OUT / 'acquisition_manifest.json').read_text())
        changed = [p for p, h in original['source_hashes'].items() if core.eeg.sha(Path(p)) != h]
        assert changed == [str(Path(__file__).resolve())]
        revision = OUT / 'acquisition_implementation_revision.json'
        assert not revision.exists()
        core.eeg.write_json(revision, {'recorded_at': time.time(), 'source_hashes': source_hashes(),
            'original_manifest_sha256': core.eeg.sha(OUT / 'acquisition_manifest.json'),
            'reason': 'Accept stored directory ZIP entries; worker uses registered subset seed. No numerical arrays extracted yet.'})
    else:
        OUT.mkdir()
        for name in ['assets', 'programs', 'predictions']:
            (OUT / name).mkdir()
        core.eeg.write_json(OUT / 'acquisition_manifest.json', {'frozen_at': time.time(),
            'source_hashes': source_hashes(), 'subjects': SUBJECTS, 'final_indices': list(range(72, 96))})
    directory = {}
    for sub, meta in SUBJECTS.items():
        url = 'https://files.de-1.osf.io/v1/resources/anp5v/providers/osfstorage/' + meta['file_id']
        tail = core.eeg.CACHE / ('sub' + sub + '-zip-tail.bin')
        requests = [(tail, meta['size'] - 65536, 65536)]
        for path, start, length in requests:
            fetch(url, path, start, length)
        blob = tail.read_bytes()
        endpos = blob.rfind(b'PK\x05\x06')
        end = struct.unpack_from('<4s4H2IH', blob, endpos)
        assert end[3] == end[4] == 3 and end[5] + end[6] == meta['size'] - 22 - end[7]
        pos = end[6] - meta['size'] + len(blob)
        entries = {}
        for _ in range(3):
            h = struct.unpack_from('<4s6H3I5H2I', blob, pos)
            assert h[0] == b'PK\x01\x02' and h[4] in (0, 8)
            name = blob[pos + 46:pos + 46 + h[10]].decode('ascii')
            entries[name] = {'offset': h[-1], 'usize': h[9], 'method': h[4]}
            pos += 46 + h[10] + h[11] + h[12]
        assert pos == endpos
        directory[sub] = entries
        for part, mib in [('training', 32), ('test', 128)]:
            member = 'sub-' + sub + '/preprocessed_eeg_' + part + '.npy'
            assert entries[member]['method'] == 8
            fetch(url, core.eeg.CACHE / ('sub' + sub + '-' + part + '-prefix.zip-part'),
                  entries[member]['offset'], mib * 1024**2)
    core.eeg.write_json(OUT / 'archive_directory.json', directory)


def fetch(url, path, start, length):
    if path.exists():
        assert path.stat().st_size == length, 'Incomplete cached acquisition; do not use it.'
        return
    proc = subprocess.run(['curl', '--fail', '--location', '--silent', '--show-error',
        '--retry', '3', '--retry-all-errors', '--retry-delay', '5', '--max-time', '240',
        '--range', str(start) + '-' + str(start + length - 1), '--output', str(path), url],
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    assert proc.returncode == 0, proc.stderr.decode(errors='replace')[:600]
    assert path.stat().st_size == length
    print(json.dumps({'acquired': path.name, 'bytes': length}), flush=True)


def decode(sub, part, native, entries):
    path = core.eeg.CACHE / ('sub' + sub + '-' + part + '-prefix.zip-part')
    blob = path.read_bytes()
    h = struct.unpack_from('<4s5H3I2H', blob)
    assert h[0] == b'PK\x03\x04' and h[2] & 1 == 0 and h[3] == 8
    member = blob[30:30 + h[-2]].decode('ascii')
    assert member == 'sub-' + sub + '/preprocessed_eeg_' + part + '.npy'
    assert h[8] == entries[member]['usize']
    raw = zlib.decompressobj(-15).decompress(blob[30 + h[-2] + h[-1]:])
    offset = native['raw_offset']
    assert hashlib.sha256(raw[:offset]).hexdigest() == native['prefix_header_sha256']
    count = 512 if part == 'training' else 96
    assert (len(raw) - offset) // native['row_bytes'] >= count
    shape = (count,) + tuple(native['native_shape'][1:])
    result = np.frombuffer(raw, dtype='<f8', offset=offset, count=int(np.prod(shape))).reshape(shape).copy()
    assert np.isfinite(result).all()
    tail = core.eeg.CACHE / ('sub' + sub + '-zip-tail.bin')
    return result, {'path': path.name, 'sha256': core.eeg.sha(path), 'bytes': len(blob),
        'range_start': entries[member]['offset'], 'member': member, 'numeric_preamble': native,
        'complete_rows': (len(raw) - offset) // native['row_bytes'], 'tail_path': tail.name,
        'tail_sha256': core.eeg.sha(tail), 'full_archive_integrity_verified': False}


def prepare():
    assert not (OUT / 'initial_manifest.json').exists()
    record = OUT / 'acquisition_implementation_revision.json'
    acquisition = json.loads((record if record.exists() else OUT / 'acquisition_manifest.json').read_text())
    assert acquisition['source_hashes'] == source_hashes()
    directory = json.loads((OUT / 'archive_directory.json').read_text())
    admission = json.loads((core.eeg.OUT / 'manifest.json').read_text())
    arrays, provenance = {}, {}
    for sub in SUBJECTS:
        for part in ['training', 'test']:
            key = sub + '_' + part
            arrays[key], provenance[key] = decode(sub, part, admission['prefix_provenance']['01_' + part], directory[sub])
    hashes = {}
    for direction in DIRECTIONS:
        src, dst = direction.split('_to_')
        agent = {'train_source': arrays[src + '_training'][:384], 'train_target': arrays[dst + '_training'][:384],
            'validation_source': arrays[src + '_training'][384:512], 'validation_target': arrays[dst + '_training'][384:512],
            'calibration_source': arrays[src + '_test'][:24], 'calibration_target': arrays[dst + '_test'][:24]}
        for r, q in subsets(arrays[src + '_test'][72:96]).items():
            agent['query_' + r] = q
        path = OUT / 'assets' / (direction + '_agent.npz')
        np.savez_compressed(path, **agent)
        hashes[str(path.relative_to(OUT))] = core.eeg.sha(path)
        path = OUT / 'assets' / (direction + '_final_targets.npy')
        np.save(path, arrays[dst + '_test'][72:96].mean(1), allow_pickle=False)
        hashes[str(path.relative_to(OUT))] = core.eeg.sha(path)
    cells = [core.cell('initial:' + direction + ':0', direction, 0, 'N', CONTEXT + '\nWrite the full program.')
             for direction in DIRECTIONS]
    core.eeg.write_json(OUT / 'initial_manifest.json', {'frozen_at': time.time(), 'source_hashes': source_hashes(),
        'asset_hashes': hashes, 'source_evidence': {}, 'prefix_provenance': provenance, 'archives': SUBJECTS,
        'train_indices': list(range(384)), 'validation_indices': list(range(384, 512)),
        'calibration_indices': list(range(24)), 'final_indices': list(range(72, 96)), 'regimes': REGIMES,
        'materials': MATERIALS, 'context': CONTEXT, 'system': SYSTEM, 'cells': cells, 'planned_calls': 12,
        'request_base_url': 'http://47.114.62.223/v1', 'parameters': core.PARAMS, 'neutral_check': core.eeg.sha(CHECK / 'analysis.json')})
    print(json.dumps({'prepared': True, 'planned_calls': 12, 'directions': DIRECTIONS}), flush=True)


def references():
    assert not (OUT / 'reference_manifest.json').exists()
    core.verify(json.loads((OUT / 'initial_manifest.json').read_text()))
    choices, files, scores_all = {}, {}, {}
    for direction in DIRECTIONS:
        data = np.load(OUT / 'assets' / (direction + '_agent.npz'), allow_pickle=False)
        xx, yy = data['train_source'].mean(1).reshape(384, 1700), data['train_target'].mean(1).reshape(384, 1700)
        mx, sx, my, sy = xx.mean(), xx.std(), yy.mean(), yy.std()
        x, y = (xx - mx) / sx, (yy - my) / sy
        template = yy.mean(0)
        cal = subsets(data['calibration_source'])
        candidates, scores = {}, {}
        for kind, alpha in [('template', None)] + [(k, a) for k in ['channel', 'full', 'centered_full'] for a in core.eeg.ALPHAS]:
            name = 'template' if alpha is None else kind + '__' + str(int(alpha))
            if kind == 'template':
                predict = lambda z: np.broadcast_to(template, (len(z), 1700)).copy()
            else:
                fn = core.eeg.fit_mapper(kind, x, y, alpha)
                predict = lambda z, fn=fn: fn((z - mx) / sx) * sy + my
            vp = predict(data['validation_source'].mean(1).reshape(128, 1700))
            scores[name] = {'validation_normalized_mse': float(np.mean((vp - data['validation_target'].mean(1).reshape(128, 1700))**2) / sy**2), 'calibration': {}}
            pred = {}
            for r in REGIMES:
                cp = predict(cal[str(r)].mean(1).reshape(24, 1700)).reshape(24, 17, 100)
                pred['public_' + str(r)] = cp
                pred['final_' + str(r)] = predict(data['query_' + str(r)].mean(1).reshape(24, 1700)).reshape(24, 17, 100)
                scores[name]['calibration'][str(r)] = float(np.mean((cp - data['calibration_target'].mean(1))**2) / sy**2)
            candidates[name] = pred
        order = list(scores)
        raw = min(order, key=lambda n: (scores[n]['validation_normalized_mse'], order.index(n)))
        choice, weights = {}, {}
        for r in REGIMES:
            matched = min(order, key=lambda n: (scores[n]['calibration'][str(r)], order.index(n)))
            d = candidates['centered_full__10000']['public_' + str(r)] - template.reshape(17, 100)
            e = data['calibration_target'].mean(1) - template.reshape(17, 100)
            weights[str(r)] = float(np.clip(np.sum(d * e) / np.sum(d * d), 0, 1))
            choice[str(r)] = {'template': 'template', 'unconditional_source': 'centered_full__10000',
                'source_condition': 'centered_full__10000' if r >= 11 else 'template',
                'raw_validation': raw, 'matched_calibration': matched}
        for policy in list(choice['4']) + ['matched_shrinkage']:
            predictions = {}
            for r in REGIMES:
                for phase in ['public', 'final']:
                    p = candidates['centered_full__10000' if policy == 'matched_shrinkage' else choice[str(r)][policy]][phase + '_' + str(r)]
                    if policy == 'matched_shrinkage':
                        p = template.reshape(17, 100) + weights[str(r)] * (p - template.reshape(17, 100))
                    predictions[phase + '_' + str(r)] = p
            path = OUT / 'predictions' / ('reference_' + direction + '_' + policy + '.npz')
            np.savez_compressed(path, **predictions)
            files[str(path.relative_to(OUT))] = core.eeg.sha(path)
        choices[direction] = {'hard_choices': choice, 'shrinkage_weights': weights}
        scores_all[direction] = scores
    core.eeg.write_json(OUT / 'reference_manifest.json', {'frozen_at': time.time(), 'source_hashes': source_hashes(),
        'choices': choices, 'candidate_scores': scores_all, 'prediction_files': files, 'fits': 18, 'final_scores_not_used': True})
    print(json.dumps({'references_frozen': True, 'fits': 18, 'choices': choices}), flush=True)


def run():
    with (OUT / 'run.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert (OUT / 'reference_manifest.json').exists()
        initial = json.loads((OUT / 'initial_manifest.json').read_text())
        core.run_cells(initial)
        rows = {r['cell_id']: r for r in core.read_jsonl(OUT / 'runs.jsonl')}
        if not any(rows[c['cell_id']]['execution']['execution_valid'] for c in initial['cells']):
            core.eeg.write_json(OUT / 'delivery_stop.json', {'reason': 'Neither initial program executes', 'unrun_calls': 10})
            analyze()
            return
        path = OUT / 'revision_manifest.json'
        if not path.exists():
            cells = []
            for parent_cell in initial['cells']:
                parent = rows[parent_cell['cell_id']]
                feedback = {k: v for k, v in parent['execution'].items() if k in ['execution_valid', 'error', 'public', 'public_aggregate']}
                for arm in ARMS:
                    content = (CONTEXT + '\nCurrent candidate:\n' + (parent['code'] or '(No complete initial program.)')
                        + '\nPublic feedback:\n' + json.dumps(feedback) + '\nOptional material:\n' + MATERIALS[arm]
                        + '\nReturn the full revised program. Actual revisions are evaluated, including regressions.')
                    c = core.cell('revision:' + parent['direction'] + ':0:' + arm, parent['direction'], 0, arm, content)
                    c.update({'parent_cell_id': parent['cell_id'], 'parent_program_sha256': hashlib.sha256((parent['code'] or '').encode()).hexdigest(),
                              'public_feedback_sha256': core.llm.hash_payload(feedback)})
                    cells.append(c)
            random.Random(611102).shuffle(cells)
            core.eeg.write_json(path, {'frozen_at': time.time(), 'source_hashes': source_hashes(), 'cells': cells,
                'initial_runs_sha256': core.eeg.sha(OUT / 'runs.jsonl'), 'parent_manifest_sha256': core.eeg.sha(OUT / 'initial_manifest.json')})
        core.run_cells(json.loads(path.read_text()))
        analyze()


def analyze():
    core.verify(json.loads((OUT / 'initial_manifest.json').read_text()))
    rows, starts = core.read_jsonl(OUT / 'runs.jsonl'), core.read_jsonl(OUT / 'started.jsonl')
    assert len(rows) == len(starts) == len({r['cell_id'] for r in rows})
    assert len(rows) == (12 if (OUT / 'revision_manifest.json').exists() else 2)
    outputs = []
    for row in rows:
        result = {k: row.get(k) for k in ['cell_id', 'direction', 'arm', 'status', 'finish_reason', 'usage']}
        result['execution_valid'] = row['execution']['execution_valid']
        if result['execution_valid']:
            result.update(core.score_file(OUT / row['execution']['prediction_file'], row['direction']))
            result['public_aggregate'] = row['execution']['public_aggregate']
        else:
            result['error'] = row['execution'].get('error')
        outputs.append(result)
    byid = {r['cell_id']: r for r in outputs}
    contrasts = []
    if len(rows) == 12:
        for direction in DIRECTIONS:
            for name in ['ID-N', 'I-B', 'D-B', 'ID-I', 'ID-D', 'B-N', 'ID-I-D+B']:
                terms = [('ID', 1), ('I', -1), ('D', -1), ('B', 1)] if name == 'ID-I-D+B' else [(name.split('-')[0], 1), (name.split('-')[1], -1)]
                records = [(byid['revision:' + direction + ':0:' + arm], sign) for arm, sign in terms]
                complete = all(r['execution_valid'] for r, _ in records)
                value = {'direction': direction, 'contrast': name, 'complete': complete,
                         'delivery_delta': sum(sign * int(r['execution_valid']) for r, sign in records),
                         'aggregate_delta': None, 'regime_deltas': None}
                if complete:
                    value['aggregate_delta'] = sum(sign * r['aggregate_normalized_rmse'] for r, sign in records)
                    value['regime_deltas'] = {str(k): sum(sign * r['regimes'][str(k)]['normalized_rmse'] for r, sign in records) for k in REGIMES}
                contrasts.append(value)
    refs = json.loads((OUT / 'reference_manifest.json').read_text())
    reference_scores = {}
    for path, h in refs['prediction_files'].items():
        assert core.eeg.sha(OUT / path) == h
        direction = next(d for d in DIRECTIONS if d in path)
        reference_scores[path] = core.score_file(OUT / path, direction)
    result = {'calls': len(rows), 'valid_programs': sum(r['execution_valid'] for r in outputs),
        'outputs': outputs, 'references': reference_scores, 'contrasts': contrasts,
        'prompt_tokens': sum((r.get('usage') or {}).get('prompt_tokens', 0) for r in rows),
        'completion_tokens': sum((r.get('usage') or {}).get('completion_tokens', 0) for r in rows),
        'interpretation': 'One new pair, one draw per direction; information-content development factorial, not general efficacy.'}
    core.eeg.write_json(OUT / 'analysis.json', result)
    core.eeg.write_json(OUT / 'completion_audit.json', {'requests': len(rows), 'unresolved_intents': [],
        'analysis_sha256': core.eeg.sha(OUT / 'analysis.json'), 'runs_sha256': core.eeg.sha(OUT / 'runs.jsonl')})
    print(json.dumps({'calls': len(rows), 'valid_programs': result['valid_programs'], 'contrasts': contrasts}), flush=True)


if __name__ == '__main__':
    configure()
    with threadpool_limits(limits=1):
        if sys.argv[1] == 'worker':
            core.worker(*sys.argv[2:])
        else:
            {'acquire': acquire, 'prepare': prepare, 'references': references, 'run': run, 'analyze': analyze}[sys.argv[1]]()
