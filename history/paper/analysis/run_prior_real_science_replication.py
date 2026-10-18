#!/usr/bin/env python3
"""Four-draw shared-state replication of the real scientific prior screen."""

import copy
import fcntl
import hashlib
import json
import random
import sys
import time
from pathlib import Path

import run_prior_real_science_screen as core


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
PARENT = HERE / 'results/prior_real_science_deepseek_raw'
OUT = HERE / 'results/prior_real_science_replication_raw'
PROTOCOL = REPO / 'docs/prior-real-science-replication-protocol.md'


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def configure():
    core.OUT = OUT
    core.ASSETS = OUT / 'assets'
    core.PROTOCOL = PROTOCOL
    core.PARAMS = {'model': 'deepseek-flash', 'temperature': .6, 'max_tokens': 8192}

    def source_hashes():
        paths = [
            Path(__file__), PROTOCOL,
            REPO / 'scripts/egab_llm_client.py',
            PARENT / 'initial_manifest.json', PARENT / 'preflight.json',
            core.ASSETS / 'matbench_log_kvrh.json.gz',
            core.ASSETS / 'agent_data.json',
            core.ASSETS / 'evaluator_labels.json',
        ]
        return {str(p): digest(p) for p in paths}

    core.source_hashes = source_hashes


def records(path):
    return core.records(path)


def runs_digest(rows, prefix):
    text = ''.join(
        json.dumps(row, ensure_ascii=False, allow_nan=False) + '\n'
        for row in rows if row['cell_id'].startswith(prefix)
    )
    return hashlib.sha256(text.encode()).hexdigest()


def prepare():
    assert not (OUT / 'initial_manifest.json').exists()
    OUT.mkdir(parents=True, exist_ok=True)
    core.ASSETS.mkdir(parents=True, exist_ok=True)
    for name in ('matbench_log_kvrh.json.gz', 'agent_data.json', 'evaluator_labels.json'):
        target = core.ASSETS / name
        target.write_bytes((PARENT / 'assets' / name).read_bytes())
        assert digest(target) == digest(PARENT / 'assets' / name)
    (OUT / 'preflight.json').write_bytes((PARENT / 'preflight.json').read_bytes())
    (OUT / 'predictions').mkdir(exist_ok=True)

    # This is an information-control artifact and is never used to select a branch.
    reference = core.evaluate(core.DOMAIN, 'same_information_reference')
    if reference.get('execution_valid'):
        labels = json.loads((core.ASSETS / 'evaluator_labels.json').read_text())
        path = OUT / reference['prediction_file']
        reference['final'] = core.metric(path, labels['final_y'], 256, 768)
    core.write_json(OUT / 'reference.json', reference)
    assert reference.get('execution_valid'), reference

    parent = json.loads((PARENT / 'initial_manifest.json').read_text())
    context = parent['context']
    materials = parent['materials']
    cells = []
    for draw in range(4):
        cells.append(core.make_cell(
            f'initial:N:{draw}', 'N', draw,
            [{'role': 'system', 'content': core.SYSTEM},
             {'role': 'user', 'content': context + '\n\nOptional material:\n' + materials['N']}],
        ))
    manifest = {
        'planned_calls_max': 16,
        'cells': cells,
        'materials': materials,
        'context': context,
        'base_url': core.BASE_URL,
        'source_hashes': core.source_hashes(),
        'python': sys.executable,
        'parent_manifest_sha256': digest(PARENT / 'initial_manifest.json'),
        'parent_analysis_sha256': digest(PARENT / 'analysis.json'),
        'reference_sha256': digest(OUT / 'reference.json'),
        'frozen_at': time.time(),
        'basis': 'four-draw shared-state replication on the frozen Matbench-derived task',
    }
    core.write_json(OUT / 'initial_manifest.json', manifest)
    print(json.dumps({'prepared': True, 'initial_calls': 4, 'revision_calls': 12,
                      'reference': reference}, ensure_ascii=False), flush=True)


def make_revision_manifest(initial, rows):
    cells = []
    for draw in range(4):
        parent = rows[f'initial:N:{draw}']
        execution = parent.get('execution', {})
        feedback = {key: execution[key] for key in ('execution_valid', 'error', 'public')
                    if key in execution}
        for arm in ('N', 'B', 'M'):
            content = (
                initial['context'] + '\n\nCurrent candidate:\n' +
                (parent.get('code') or '(No complete initial program.)') +
                '\n\nPublic execution/validation feedback:\n' + json.dumps(feedback) +
                '\n\nOptional material:\n' + initial['materials'][arm] +
                '\n\nReview and return the full revised program. Preserve useful behavior; '
                'any legal feature representation is accepted.'
            )
            cells.append(core.make_cell(
                f'revision:{arm}:{draw}', arm, draw,
                [{'role': 'system', 'content': core.SYSTEM}, {'role': 'user', 'content': content}],
            ))
    random.Random(20261007).shuffle(cells)
    return {
        'cells': cells,
        'source_hashes': core.source_hashes(),
        'initial_runs_sha256': runs_digest(list(rows.values()), 'initial:'),
        'parent_manifest_sha256': digest(OUT / 'initial_manifest.json'),
        'frozen_at': time.time(),
        'draws': 4,
        'arms': ['N', 'B', 'M'],
    }


def run():
    with (OUT / 'run.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        initial = json.loads((OUT / 'initial_manifest.json').read_text())
        core.run_cells(initial)
        raw_rows = records(OUT / 'runs.jsonl')
        rows = {row['cell_id']: row for row in raw_rows}
        if not any(rows[cell['cell_id']]['execution']['execution_valid'] for cell in initial['cells']):
            core.write_json(OUT / 'screen_stop.json', {
                'reason': 'All four initial candidates failed to deliver a valid predictor.',
                'unrun_revision_calls': 12,
            })
            analyze()
            return
        revision_path = OUT / 'revision_manifest.json'
        if not revision_path.exists():
            revision = make_revision_manifest(initial, rows)
            core.write_json(revision_path, revision)
        core.run_cells(json.loads(revision_path.read_text()))
        analyze()


def analyze():
    rows = records(OUT / 'runs.jsonl')
    starts = records(OUT / 'started.jsonl')
    assert len(rows) == len(starts) == len({row['cell_id'] for row in rows})
    initial = json.loads((OUT / 'initial_manifest.json').read_text())
    core.verify(initial)
    revision_path = OUT / 'revision_manifest.json'
    manifests = [initial]
    if revision_path.exists():
        revision = json.loads(revision_path.read_text())
        core.verify(revision)
        manifests.append(revision)
        assert len(rows) == 16
        initial_rows = [row for row in rows if row['cell_id'].startswith('initial:')]
        assert revision['initial_runs_sha256'] == runs_digest(initial_rows, 'initial:')
    else:
        assert len(rows) == 4 and (OUT / 'screen_stop.json').exists()

    cells = {cell['cell_id']: cell for manifest in manifests for cell in manifest['cells']}
    assert set(cells) == {row['cell_id'] for row in rows} == {row['cell_id'] for row in starts}
    for row in rows + starts:
        assert row['payload_sha256'] == cells[row['cell_id']]['payload_sha256']

    labels = json.loads((core.ASSETS / 'evaluator_labels.json').read_text())
    outputs = []
    for row in rows:
        execution = row['execution']
        output = {
            'cell_id': row['cell_id'], 'arm': row['arm'], 'draw': row['draw'],
            'execution_valid': execution['execution_valid'], 'status': row['status'],
            'finish_reason': row.get('finish_reason'), 'usage': row.get('usage', {}),
            'execution_seconds': execution.get('execution_seconds'),
        }
        if execution['execution_valid']:
            path = OUT / execution['prediction_file']
            assert digest(path) == execution['prediction_sha256']
            output.update({
                'public': execution['public'],
                'final': core.metric(path, labels['final_y'], 256, 768),
                'fit_calls': execution['fit_calls'],
            })
        else:
            output['error'] = execution.get('error')
        outputs.append(output)

    by_id = {output['cell_id']: output for output in outputs}
    contrasts = []
    if revision_path.exists():
        for draw in range(4):
            n = by_id[f'revision:N:{draw}']
            for arm in ('B', 'M'):
                a = by_id[f'revision:{arm}:{draw}']
                both = a['execution_valid'] and n['execution_valid']
                contrasts.append({
                    'draw': draw, 'contrast': f'{arm}-N',
                    'both_predictors_valid': both,
                    'delivery_delta': int(a['execution_valid']) - int(n['execution_valid']),
                    'final_mae_delta': a['final']['mae'] - n['final']['mae'] if both else None,
                    'final_rmse_delta': a['final']['rmse'] - n['final']['rmse'] if both else None,
                    'public_mae_delta': a['public']['mae'] - n['public']['mae'] if both else None,
                })

    aggregate = {}
    for arm in ('B', 'M'):
        paired = [row for row in contrasts if row['contrast'] == f'{arm}-N' and row['both_predictors_valid']]
        mae = [row['final_mae_delta'] for row in paired]
        rmse = [row['final_rmse_delta'] for row in paired]
        aggregate[arm] = {
            'planned_draws': 4,
            'paired_valid_draws': len(paired),
            'delivery_delta_total': sum(row['delivery_delta'] for row in contrasts
                                        if row['contrast'] == f'{arm}-N'),
            'paired_final_mae_delta_mean': sum(mae) / len(mae) if mae else None,
            'paired_final_rmse_delta_mean': sum(rmse) / len(rmse) if rmse else None,
            'paired_final_mae_deltas': mae,
        }

    analysis = {
        'planned_cells': 16,
        'calls': len(rows),
        'valid_predictors': sum(int(output['execution_valid']) for output in outputs),
        'outputs': outputs,
        'contrasts': contrasts,
        'aggregate': aggregate,
        'reference': json.loads((OUT / 'reference.json').read_text()),
        'prompt_tokens': sum(row.get('usage', {}).get('prompt_tokens', 0) for row in rows),
        'completion_tokens': sum(row.get('usage', {}).get('completion_tokens', 0) for row in rows),
        'summed_request_seconds': sum(row['elapsed_s'] for row in rows),
        'interpretation': 'Four repeated stochastic draws of one Matbench-derived property task; no independent-task or universal-effect claim.',
    }
    core.write_json(OUT / 'analysis.json', analysis)
    core.write_json(OUT / 'completion_audit.json', {
        'started': len(starts), 'recorded': len(rows), 'unresolved': [],
        'payload_hashes_match': True, 'source_hashes_match': True,
        'initial_manifest_sha256': digest(OUT / 'initial_manifest.json'),
        'revision_manifest_sha256': digest(revision_path) if revision_path.exists() else None,
        'runs_sha256': digest(OUT / 'runs.jsonl'), 'analysis_sha256': digest(OUT / 'analysis.json'),
        'final_labels_not_in_worker_inputs': True,
    })
    print(json.dumps(analysis, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    configure()
    command = sys.argv[1]
    if command == 'prepare':
        prepare()
    elif command == 'run':
        run()
    elif command == 'analyze':
        analyze()
    else:
        raise ValueError(command)
