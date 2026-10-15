#!/usr/bin/env python3
"""Descriptive analysis; format normalization is explicitly post hoc."""
import csv
import json
from pathlib import Path
import re

import run_sab_boundary_transfer as trial


def binary(value):
    value = value.strip().lower()
    if value not in ('true','false','1','0','1.0','0.0'):
        raise ValueError('nonbinary value')
    return value in ('true','1','1.0')


def format_diagnostic(path):
    """Rename/recombine identifiers only; never fill absent fingerprint values."""
    gold = trial.table(trial.sab.BENCHMARK / 'eval_programs/gold_results/ligand_fingerprint_gold.csv')
    expected = {r['names']: binary(r['Y']) for r in gold}
    try:
        pred = trial.table(path)
        result = {}
        for row in pred:
            fields = {k.lower(): v for k,v in row.items()}
            if all(k in fields for k in ('ligand','protein','interaction','frame')):
                frame = float(fields['frame'])
                if not frame.is_integer():
                    raise ValueError('noninteger frame')
                key = '_'.join([fields['ligand'], fields['protein'], fields['interaction'], str(int(frame))])
            else:
                candidates = [k for k in ('names','name','interaction_name','fingerprint','id') if k in fields]
                if len(candidates) != 1:
                    raise ValueError('unsupported identifier schema')
                key = re.sub(r'_(?:[Ff]rame_?)?([0-9]+)(?:\.0)?$', r'_\1', fields[candidates[0]])
            if key in result:
                raise ValueError('duplicate identifier')
            result[key] = binary(fields['y'])
        return {'passed': result == expected, 'matches': sum(k in result and result[k] == v for k,v in expected.items()),
                'expected_entries': len(expected), 'exported_entries': len(result),
                'unknown_entries': len(set(result)-set(expected)), 'missing_entries': len(set(expected)-set(result))}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return {'passed': False, 'error': str(exc)[:300]}


def main():
    validation = trial.sab.read(trial.OUT / 'validation.json')
    assert validation['complete'] and validation['trajectories'] == 60
    rows = trial.sab.read(trial.OUT / 'summary.json')['rows']
    out = []
    for row in rows:
        job = trial.OUT / 'jobs' / str(row['instance_id']) / str(row['repeat']) / row['arm']
        record = {k: row[k] for k in ['instance_id','repeat','arm','calls','tokens','execution_success','official_success','numeric_audit']}
        if row['instance_id'] == 26:
            record['posthoc_format_diagnostic'] = format_diagnostic(job / 'pred_results/ligand_fingerprint_pred.csv')
            first = job / 'attempts/01/pred_results/ligand_fingerprint_pred.csv'
            record['posthoc_first_format_diagnostic'] = format_diagnostic(first)
        else:
            if row['numeric_audit']['passed'] and not row['official_success']:
                pred = trial.table(job / 'pred_results/CogSci_pattern_high_sim_data_pred.csv')
                gold = trial.table(trial.sab.BENCHMARK / 'eval_programs/gold_results/CogSci_pattern_high_sim_data_gold.csv')
                model_key = next(k for k in pred[0] if k not in ('conscientiousness','openness'))
                gold_key = next(k for k in gold[0] if k not in ('conscientiousness','openness'))
                record['model_row_order_matches'] = [r[model_key] for r in pred] == [r[gold_key] for r in gold]
            audit = row['numeric_audit']
            record['error_class'] = ('numeric_correct' if audit['passed'] else
                'vector_valued_cells' if 'could not convert string to float' in audit.get('error','') else
                'finite_scalar_values_wrong' if audit.get('all_pred_finite') and audit.get('model_keys_match') else
                'other_export_or_execution_failure')
        out.append(record)
    groups = {}
    for iid in trial.IDS:
        groups[str(iid)] = {}
        for arm in trial.ARMS:
            selected = [r for r in out if r['instance_id'] == iid and r['arm'] == arm]
            extra = {}
            if iid == 26:
                extra = {'posthoc_format_success': sum(r['posthoc_format_diagnostic']['passed'] for r in selected),
                         'posthoc_first_format_success': sum(r['posthoc_first_format_diagnostic']['passed'] for r in selected)}
            else:
                extra = {'error_classes': {label:sum(r['error_class'] == label for r in selected)
                                          for label in sorted({r['error_class'] for r in selected})},
                         'numeric_correct_but_official_failure_with_order_mismatch':
                         sum(r.get('model_row_order_matches') is False for r in selected)}
            groups[str(iid)][arm] = {**validation['groups'][str(iid)][arm], **extra}
    analysis = {'groups': groups, 'rows': out,
                'posthoc_policy': 'Task 26 only: case-insensitive identifier headers; recombine separate ligand/protein/interaction/frame fields; strip Frame prefix and integer-valued .0 from frame identifiers. Exact all-entry binary comparison. No missing-value filling or value changes. Not a primary or prespecified score.',
                'primary_results_unchanged': True,
                'analysis_script_sha256': trial.sab.checksum(Path(__file__))}
    trial.sab.write(trial.OUT / 'analysis.json', analysis)
    print(json.dumps(groups), flush=True)


if __name__ == '__main__':
    main()
