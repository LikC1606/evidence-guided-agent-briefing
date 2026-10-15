#!/usr/bin/env python3
"""Post-run, zero-model-call diagnosis; never modify frozen scores or outputs."""
import bisect
from collections import defaultdict
import hashlib
import json
from pathlib import Path

import run_specification_skill_prefix_pilot as shared

OUT = shared.ROOT / 'artifacts/specification-skill-tictoc-20261009'


def main():
    manifest = json.loads((OUT / 'manifest.json').read_text())
    assert all((OUT / 'runs' / item['cell'] / 'result.json').exists() for item in manifest['order'])
    classes = json.loads((OUT / 'preflight/independent/classes.json').read_text())
    expected, hard, necessary = (set(classes[name]) for name in ('unnecessary', 'hard_abort', 'necessary_soft'))
    aborts = [tuple(map(int, line.split())) for line in (OUT / 'inputs/aborts.tsv').open()]
    keys = {row[1] for row in aborts}
    writes = defaultdict(list)
    for line in (OUT / 'inputs/writes.tsv').open():
        _, key, timestamp, access = map(int, line.split())
        if key in keys:
            writes[key].append((timestamp, access))
    for values in writes.values():
        values.sort()
    timestamps = {key: [w for w, _ in values] for key, values in writes.items()}
    any_safe = set()
    access_sensitive_rows = 0
    by_txn = defaultdict(list)
    for txn, key, local, current, commit, access in aborts:
        row = {'key': key, 'local_wts': local, 'current_wts': current,
               'commit_ts': commit, 'ats_at_abort': access}
        if current <= commit:
            row['class'] = 'hard'
        else:
            values, times = writes[key], timestamps[key]
            left, right = bisect.bisect_right(times, local), bisect.bisect_right(times, commit)
            witness = next(((w, a) for w, a in values[left:right] if a < access), None)
            access_sensitive_rows += left < right and witness is None
            row['class'] = 'necessary_soft' if witness else 'unnecessary_row'
            if witness:
                row['blocking_write'] = {'new_wts': witness[0], 'ats_at_write': witness[1]}
            elif local < current:
                any_safe.add(txn)
        by_txn[txn].append(row)
    variants = {
        'correct_transaction_veto': expected,
        'any_unnecessary_row_union': any_safe,
        'row_union_with_hard_veto_only': any_safe - hard,
        'row_union_with_necessary_soft_veto_only': any_safe - necessary,
    }
    sensitivity = json.loads((OUT / 'pre-outcome-rule-sensitivity.json').read_text())
    variant_hashes = {name: hashlib.sha256((json.dumps(sorted(ids)) + '\n').encode()).hexdigest()
                      for name, ids in variants.items()}
    variant_hashes.update({name: row['predicted_sha256'] for name, row in sensitivity['variants'].items()})
    cells = []
    for item in manifest['order']:
        result_path = OUT / 'runs' / item['cell'] / 'result.json'
        result = json.loads(result_path.read_text())
        work = result_path.parent / f'round-{len(result["rounds"])}' / 'work'
        if result['status'] != 'program_completed' or not result.get('schema_valid'):
            cells.append({**item, 'diagnosis': 'no valid completed output'})
            continue
        predicted = set(json.loads((work / 'unnecessary_aborts.json').read_text()))
        fingerprint = hashlib.sha256((json.dumps(sorted(predicted)) + '\n').encode()).hexdigest()
        matches = [name for name, value in variant_hashes.items() if value == fingerprint]
        witnesses = []
        for label, ids in [('hard', predicted & hard), ('necessary_soft', predicted & necessary),
                           ('missed_unnecessary', expected - predicted)]:
            if ids:
                txn = min(ids)
                witnesses.append({'error_class': label, 'txn_id': txn, 'abort_rows': by_txn[txn]})
        cells.append({**item, 'exact': result['exact'], 'matching_rule_variants': matches,
                      'prediction_count': len(predicted), 'program_sha256': shared.digest(work / 'program.py'),
                      'first_error_witnesses': witnesses})
    comparison = {name: {'predicted_count': len(ids), 'tp': len(ids & expected),
                          'fp': len(ids - expected), 'fn': len(expected - ids),
                          'fp_hard': len(ids & hard), 'fp_necessary_soft': len(ids & necessary)}
                  for name, ids in variants.items()}
    record = {'status': 'completed', 'analysis_timing': 'post-run diagnosis, no output repair or rescoring',
              'manifest_sha256': shared.digest(OUT / 'manifest.json'),
              'sensitivity_record_sha256': shared.digest(OUT / 'pre-outcome-rule-sensitivity.json'),
              'aggregation_variants': comparison,
              'domain_edge_counts': {'abort_rows_current_not_greater_than_local': sum(r[3] <= r[2] for r in aborts),
                                     'abort_rows_commit_below_local': sum(r[4] < r[2] for r in aborts),
                                     'soft_rows_access_changes_classification': access_sensitive_rows},
              'cells': cells}
    shared.save(OUT / 'post-run-mechanism-audit.json', record)
    print(json.dumps({'aggregation_variants': comparison, 'cells': [
        {key: r.get(key) for key in ('cell', 'exact', 'matching_rule_variants')} for r in cells]}))


if __name__ == '__main__':
    main()
