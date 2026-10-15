#!/usr/bin/env python3
"""Descriptive post-run diagnoses and integrity checks; no generation or repair."""
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'artifacts/entity-evidence-prior-20261009'
OLD = ROOT / 'artifacts/specification-skill-tictoc-20261009'


def save(path, record):
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + '\n')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    manifest = json.loads((OUT / 'manifest.json').read_text())
    for name, expected_hash in manifest['files_sha256'].items():
        assert digest(ROOT / name) == expected_hash, name
    old_baseline = set(json.loads((OLD / 'runs/r1-A/round-1/work/unnecessary_aborts.json').read_text()))
    original_classes = json.loads((OLD / 'preflight/independent/classes.json').read_text())
    tictoc_sets = {name: set(values) for name, values in original_classes.items()}
    tictoc_sets['all_soft_by_transaction'] = tictoc_sets['all_abort'] - tictoc_sets['hard_abort']
    reflow = json.loads((OUT / 'preflight.json').read_text())
    mixed = set(reflow['reflow_audit']['mixed_runs'])
    expected = reflow['reflow_expected']
    peaks = defaultdict(dict)
    data = OUT / 'source/manufacturing-equipment-maintenance/environment/data'
    for row in csv.DictReader((data / 'thermocouples.csv').open()):
        group = peaks[row['run_id']]
        group[row['tc_id']] = max(group.get(row['tc_id'], float('-inf')), float(row['temp_c']))
    response_models, transport = Counter(), Counter()
    cells, latency = [], []
    for item in manifest['order']:
        result_path = OUT / 'runs' / item['cell'] / 'result.json'
        if not result_path.exists():
            cells.append({**item, 'status': 'missing_result'})
            continue
        result = json.loads(result_path.read_text())
        rounds = result['rounds']
        work = result_path.parent / f'round-{len(rounds)}' / 'work'
        for round_record in rounds:
            response_models[round_record.get('response_model')] += 1
            latency.append(round_record['request_elapsed_s'])
        record = {**item, 'status': result['status'], 'exact': result['exact'],
                  'program_sha256': digest(work / 'program.py'),
                  'fp': result.get('fp'), 'fn': result.get('fn'),
                  'content_mismatch_count': result.get('content_mismatch_count')}
        if result['status'] == 'program_completed' and result.get('schema_valid'):
            if item['task'] == 'tictoc':
                predicted = set(json.loads((work / 'unnecessary_aborts.json').read_text()))
                record['matches_basic_sets'] = [name for name, values in tictoc_sets.items() if predicted == values]
                record['same_as_previous_baseline_union'] = predicted == old_baseline
                record['error_counts'] = {
                    'fp_hard': len(predicted & tictoc_sets['hard_abort']),
                    'fp_necessary_soft': len(predicted & tictoc_sets['necessary_soft']),
                    'fp_non_abort': len(predicted - tictoc_sets['all_abort']),
                    'missed_unnecessary': len(tictoc_sets['unnecessary'] - predicted),
                }
            else:
                output = json.loads((work / 'output/q03.json').read_text())
                flagged = set(output['failing_runs'])
                records = output['min_peak_by_run']
                incorrect_minima = []
                for run_id, reference in expected['min_peak_by_run'].items():
                    actual = records.get(run_id, {})
                    if actual.get('peak_temp_c') != reference['peak_temp_c']:
                        incorrect_minima.append({'run_id': run_id, 'expected_minimum': reference['peak_temp_c'],
                                                 'actual': actual, 'all_sensor_peaks': peaks[run_id]})
                record.update(mixed_runs_detected=sorted(flagged & mixed),
                              mixed_runs_missed=sorted(mixed - flagged),
                              minimum_peak_mismatches=incorrect_minima,
                              required_threshold_mismatch_count=sum(
                                  records.get(run_id, {}).get('required_min_peak_c') != values['required_min_peak_c']
                                  for run_id, values in expected['min_peak_by_run'].items()))
        cells.append(record)
    for p in (OUT / 'runs').glob('*/*/round-*/response*.json'):
        r = json.loads(p.read_text())
        if 'status' in r:
            transport[r['status']] += 1
    summary = json.loads((OUT / 'batch-status.json').read_text())
    all_rounds = []
    for item in manifest['order']:
        p = OUT / 'runs' / item['cell'] / 'result.json'
        if p.exists():
            all_rounds.extend(json.loads(p.read_text())['rounds'])
    integrity = {
        'status': summary['status'], 'manifest_sha256': digest(OUT / 'manifest.json'),
        'all_frozen_hashes_match': True, 'frozen_file_count': len(manifest['files_sha256']),
        'audit_script_sha256': digest(Path(__file__)), 'response_models': dict(response_models),
        'transport_statuses': dict(transport), 'completed_cells': sum(c['status'] != 'missing_result' for c in cells),
        'successful_requests': len(all_rounds),
        'known_input_tokens': sum(r['usage'].get('input_tokens', 0) for r in all_rounds),
        'known_output_tokens': sum(r['usage'].get('output_tokens', 0) for r in all_rounds),
        'request_elapsed_s': round(sum(latency), 3),
        'execution_elapsed_s': round(sum(r['execution']['elapsed_s'] for r in all_rounds), 3),
        'model_output_or_score_modified': False,
    }
    save(OUT / 'integrity-and-transport-summary.json', integrity)
    save(OUT / 'post-run-mechanism-audit.json', {
        'status': summary['status'], 'analysis_timing': 'post-run diagnosis; no output repair or score changes',
        'cells': cells,
    })
    print(json.dumps({'integrity': integrity, 'cells': [{k: r.get(k) for k in (
        'cell', 'status', 'exact', 'fp', 'fn', 'same_as_previous_baseline_union', 'mixed_runs_missed',
        'required_threshold_mismatch_count')} for r in cells]}))


if __name__ == '__main__':
    main()
