#!/usr/bin/env python3
"""Summarize the frozen coverage cohort without additional model calls."""
from collections import Counter
import csv
import json
import math
from pathlib import Path

import run_sab_task_coverage as experiment

sab, OUT = experiment.sab, experiment.OUT


def dkpes_scope_diagnostic():
    """Post hoc column-name normalization; never replace the frozen metric."""
    with (experiment.BASE_BENCHMARK / 'eval_programs/gold_results/dkpes_test_gold.csv').open() as f:
        gold = list(csv.DictReader(f))
    diagnoses = []
    for path in sorted(OUT.glob('jobs/5/*/*/result.json')):
        record = sab.read(path)
        result = {k: record[k] for k in ['instance_id', 'repeat', 'arm']}
        try:
            with (path.parent / 'pred_results/dkpes_test_pred.csv').open() as f:
                pred = list(csv.DictReader(f))
            candidates = [k for k in pred[0] if k != 'index']
            assert len(candidates) == 1, 'not a unique prediction column'
            name = candidates[0]
            assert len(pred) == len(gold) and [r['index'] for r in pred] == [r['index'] for r in gold]
            scores = [float(r[name]) for r in pred]
            assert all(math.isfinite(v) for v in scores)
            positive = [i for i, r in enumerate(gold) if float(r['Signal-inhibition']) == 1]
            negative = [i for i, r in enumerate(gold) if float(r['Signal-inhibition']) == 0]
            auc = sum((scores[i] > scores[j]) + .5 * (scores[i] == scores[j])
                      for i in positive for j in negative) / (len(positive) * len(negative))
            result.update({'column': name, 'auc_after_column_rename': auc,
                           'passes_auc_after_rename': auc >= .91})
        except (OSError, ValueError, KeyError, IndexError, AssertionError) as exc:
            result['error'] = str(exc)[:400]
        diagnoses.append(result)
    return {'scope': 'Post hoc diagnostic under a renamed prediction column. Does not replace original scorer or primary success.',
            'records': diagnoses}


def dili_label_diagnostic():
    """Separate prediction quality from frozen output-preservation checks."""
    diagnoses = []
    for iid in (18, 40):
        name = 'test_DILI_gold.csv' if iid == 18 else 'MD_gold.csv'
        with (experiment.BASE_BENCHMARK / 'eval_programs/gold_results' / name).open() as handle:
            gold = list(csv.DictReader(handle))
        for path in sorted(OUT.glob(f'jobs/{iid}/*/*/result.json')):
            record = sab.read(path)
            result = {k: record[k] for k in ['instance_id', 'repeat', 'arm']}
            scores = {}
            try:
                for split in ['all', 'MCNC', 'MCLCNC']:
                    prefix = '' if iid == 18 else 'MD_'
                    with (path.parent / 'pred_results' / f'{prefix}{split}_RF.csv').open() as handle:
                        pred = list(csv.DictReader(handle))
                    assert len(pred) == len(gold) and all(p['label'] in ('DILI', 'NoDILI') for p in pred)
                    if iid == 18:
                        assert [p['standardised_smiles'] for p in pred] == [g['standardised_smiles'] for g in gold]
                    tp = sum(p['label'] == g['label'] == 'DILI' for p, g in zip(pred, gold))
                    fp = sum(p['label'] == 'DILI' and g['label'] != 'DILI' for p, g in zip(pred, gold))
                    fn = sum(p['label'] != 'DILI' and g['label'] == 'DILI' for p, g in zip(pred, gold))
                    scores[split] = 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0.0
                mean = sum(scores.values()) / len(scores)
                result.update({'f1': scores, 'mean_f1': mean, 'passes_label_metric': mean >= .73,
                               'frozen_joint_passed': record['official_success'] and record['numeric_audit']['passed']})
            except (OSError, ValueError, KeyError, AssertionError) as exc:
                result['error'] = str(exc)[:400]
            diagnoses.append(result)
    return {'scope': 'Post hoc finite categorical-label and sample-count check; task 18 also checks SMILES alignment. Task 40 uses benchmark positional row order without requiring descriptor columns. Frozen primary audit is unchanged.',
            'records': diagnoses}


def main():
    protocol = sab.read(OUT / 'protocol.json')
    expected = {tuple(job) for job in protocol['job_order']}
    paths = list(OUT.glob('jobs/*/*/*/result.json'))
    records = [sab.read(p) for p in paths]
    observed = {(r['instance_id'], r['repeat'], r['arm']) for r in records}
    assert observed <= expected and len(observed) == len(records)
    arm_names = protocol['arms']
    rows = []
    for iid in protocol['task_ids']:
        row = {'instance_id': iid, 'new': iid in experiment.NEW_IDS}
        for arm in arm_names:
            selected = [r for r in records if r['instance_id'] == iid and r['arm'] == arm]
            row[arm] = {'n': len(selected), 'first_joint': sum(r['correct_within_1_call'] for r in selected),
                        'final_joint': sum(r['official_success'] and r['numeric_audit']['passed'] for r in selected),
                        'official': sum(r['official_success'] for r in selected),
                        'audit': sum(r['numeric_audit']['passed'] for r in selected),
                        'executable': sum(r['execution_success'] for r in selected),
                        'calls': sum(r['calls'] for r in selected), 'tokens': sum(r['tokens'] for r in selected)}
        rows.append(row)
    groups = {}
    for subset in ['all', 'new', 'previous']:
        group = [r for r in rows if subset == 'all' or r['new'] == (subset == 'new')]
        groups[subset] = {'tasks': len(group), 'arms': {}}
        for arm in arm_names:
            keys = ['n', 'first_joint', 'final_joint', 'official', 'audit', 'executable', 'calls', 'tokens']
            summary = {k: sum(r[arm][k] for r in group) for k in keys}
            completed = [r for r in group if r[arm]['n'] == protocol['repeats']]
            summary['task_mean_final_joint'] = (sum(r[arm]['final_joint'] / r[arm]['n'] for r in completed) /
                                                len(completed)) if completed else None
            groups[subset]['arms'][arm] = summary
    returned_models, finishes = Counter(), Counter()
    errors = []
    for path, record in zip(paths, records):
        calls = sorted(path.parent.glob('calls/*/response.json'))
        assert len(calls) == record['calls']
        for call in calls:
            raw = sab.read(call)
            returned_models[raw.get('model', 'unknown')] += 1
            finishes[raw['choices'][0].get('finish_reason', 'unknown')] += 1
        if record.get('agent_error'):
            errors.append({'id': record['instance_id'], 'repeat': record['repeat'], 'arm': record['arm'],
                           'error': record['agent_error']})
    qualified = sab.read(OUT / 'qualification.json')
    definitions = [r for r in sab.read(sab.ROOT / 'primary/sab-verified-all.json') if r['instance_id'] in protocol['task_ids']]
    coverage = {'benchmark_tasks': len(definitions), 'new_tasks': sum(r['instance_id'] in experiment.NEW_IDS for r in definitions),
                'source_repositories': len({r['github_name'] for r in definitions}),
                'dataset_folders': len({sab.folder(r) for r in definitions})}
    exclusions = [{'id': r['instance_id'], 'reason': r.get('reference_error') or
                   r.get('numeric_audit') or r.get('official_info') or r.get('evaluator_error')}
                  for r in qualified['results'] if not r['qualified']]
    result = {'complete': expected == observed, 'expected_trajectories': len(expected),
              'completed_trajectories': len(records), 'missing': sorted(expected - observed),
              'groups': groups, 'tasks': rows, 'records': records, 'coverage': coverage,
              'returned_models': dict(returned_models), 'finish_reasons': dict(finishes),
              'agent_errors': errors, 'qualification_exclusions': exclusions,
              'dkpes_column_diagnostic': dkpes_scope_diagnostic(),
              'dili_label_diagnostic': dili_label_diagnostic(),
              'nmf_orientation_diagnostic': sab.read(OUT / 'diagnostics/nmf-orientation/result.json') if
                  (OUT / 'diagnostics/nmf-orientation/result.json').exists() else None,
              'runtime_limits': sab.read(OUT / 'runtime-repair.json')}
    sab.write(OUT / 'coverage-analysis.json', result)
    header = '| ID | 新增 | 原始首次/最终 | API 首次/最终 | 原评分 原始/API | 完整核验 原始/API |'
    lines = [header, '|---|---|---|---|---|---|']
    for r in rows:
        a, b = (r[name] for name in arm_names)
        lines.append(f"| {r['instance_id']} | {'是' if r['new'] else '否'} | "
                     f"{a['first_joint']}/{a['n']}，{a['final_joint']}/{a['n']} | "
                     f"{b['first_joint']}/{b['n']}，{b['final_joint']}/{b['n']} | "
                     f"{a['official']}/{a['n']}，{b['official']}/{b['n']} | "
                     f"{a['audit']}/{a['n']}，{b['audit']}/{b['n']} |")
    (OUT / 'results-table.md').write_text('\n'.join(lines) + '\n')
    print(json.dumps({k: result[k] for k in ['complete', 'completed_trajectories', 'expected_trajectories',
                                           'groups', 'finish_reasons', 'agent_errors', 'qualification_exclusions']},
                     ensure_ascii=False))


if __name__ == '__main__':
    main()
