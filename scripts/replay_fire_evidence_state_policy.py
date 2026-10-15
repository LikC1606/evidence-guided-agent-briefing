"""Retrospective policy stitching and attainable-score bounds, with no new inference.

The routing plan is saved before merging cached predictions. Prior outcomes
have already been observed: this is not a preregistered or independent test.
"""
from __future__ import annotations

import argparse
from collections import Counter
from fractions import Fraction
import hashlib
import json
from math import comb
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
SOURCE = PROJECT / 'artifacts/fire-evidence-targeting-20261015'
STATE = PROJECT / 'artifacts/fire-evidence-obligations-20261015'
ROOT = PROJECT / 'artifacts/fire-evidence-state-policy-20261015'
ARMS = ('initial_only', 'generic_search', 'targeted_search')


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def prepare():
    path = ROOT / 'routing-plan.json'
    if path.exists():
        plan = read(path)
        for rel, digest in plan['input_and_code_sha256'].items():
            assert sha(PROJECT / rel) == digest, rel
        return plan
    manifest = read(STATE / 'manifest.json')  # Contains claims but no task gold labels.
    assert sha(SOURCE / 'manifest.json') == manifest['source_manifest_sha256']
    assert read(STATE / 'audit.json')['record_integrity_audit_passed']
    assert read(SOURCE / 'audit.json')['all_valid']
    routes, paths = [], [Path(__file__), STATE / 'manifest.json', STATE / 'audit.json',
                        STATE / 'summary.json', SOURCE / 'manifest.json',
                        SOURCE / 'audit.json', SOURCE / 'summary.json']
    for task in manifest['tasks']:
        state_path = STATE / 'runs' / task['id'] / 'result.json'
        state = read(state_path)
        paths.append(state_path)
        assessment = state.get('aggregation', {}).get('assessment') if state['status'] == 'completed' else None
        assert assessment in ('support', 'refute', 'insufficient', None)
        routes.append({'id': task['id'], 'claim': task['claim'], 'state_status': state['status'],
                       'assessment': assessment,
                       'chosen_arm': 'targeted_search' if assessment == 'insufficient' else 'initial_only',
                       'state_tokens': state['tokens'], 'state_calls': state['model_calls']})
        initial = SOURCE / 'runs' / task['id'] / 'initial/sources.json'
        assert sha(initial) == manifest['initial_hashes'][task['id']]
        paths.append(initial)
        # Hash the cached outcome files without reading them into routing inputs.
        paths.extend(SOURCE / 'runs' / task['id'] / arm / 'result.json' for arm in ARMS)
    assert len(routes) == 80
    plan = {'version': 'fire-evidence-state-policy-replay-v1',
        'rule': 'insufficient -> targeted_search; support/refute/invalid -> initial_only',
        'timing': 'Retrospective plan sealed before this merge, after previous outcomes were already observed.',
        'fallback': 'Invalid state output retains the first-evidence verdict; no imputation or resampling.',
        'cost_policy': 'Charge all observed two-stage state costs plus the chosen cached planner/verdict costs; one shared initial search per task.',
        'routes': routes, 'input_and_code_sha256': {str(p.relative_to(PROJECT)): sha(p) for p in paths}}
    write(path, plan)
    return plan


def metrics(rows, state_tokens=0, state_calls=0):
    matrix = Counter((r['label'], r['prediction']) for r in rows)
    f1 = []
    for label in ('true', 'false'):
        tp = matrix[label, label]
        fp = sum(v for (truth, pred), v in matrix.items() if pred == label and truth != label)
        fn = sum(v for (truth, pred), v in matrix.items() if truth == label and pred != label)
        f1.append(2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0)
    return {'tasks': len(rows), 'correct': sum(r['correct'] for r in rows),
            'accuracy': sum(r['correct'] for r in rows) / len(rows), 'macro_f1': sum(f1) / 2,
            'tokens': state_tokens + sum(r['input_tokens'] + r['output_tokens'] for r in rows),
            'model_calls': state_calls + sum(r['model_calls'] for r in rows),
            'logical_searches': sum(r['search_requests'] for r in rows)}


def random_gain_distribution(beneficial, harmful, neutral, budget):
    """Exact uniform-subset control, matched on number of extra searches only."""
    n = beneficial + harmful + neutral
    denominator = comb(n, budget)
    distribution = Counter()
    for positive in range(beneficial + 1):
        for negative in range(harmful + 1):
            remaining = budget - positive - negative
            if 0 <= remaining <= neutral:
                distribution[positive - negative] += Fraction(
                    comb(beneficial, positive) * comb(harmful, negative) * comb(neutral, remaining), denominator)
    assert sum(distribution.values()) == 1
    return distribution


def analyze(plan):
    selected, rows_by_arm, details = [], {a: [] for a in ARMS}, []
    for route in plan['routes']:
        rows = {arm: read(SOURCE / 'runs' / route['id'] / arm / 'result.json') for arm in ARMS}
        for arm, row in rows.items():
            assert row['status'] == 'completed' and row['id'] == route['id'] and row['claim'] == route['claim']
            assert row['correct'] == (row['prediction'] == row['label'])
            assert row['label'] == rows['initial_only']['label']
            rows_by_arm[arm].append(row)
        selected.append(rows[route['chosen_arm']])
        details.append({**route, 'label': rows['initial_only']['label'],
            'correct': {arm: row['correct'] for arm, row in rows.items()},
            'policy_correct': rows[route['chosen_arm']]['correct']})
    annotation_tokens = sum(r['state_tokens'] for r in plan['routes'])
    annotation_calls = sum(r['state_calls'] for r in plan['routes'])
    assert annotation_tokens == read(STATE / 'summary.json')['total_tokens']
    assert annotation_calls == read(STATE / 'summary.json')['new_model_calls']
    baselines = {arm: metrics(rows) for arm, rows in rows_by_arm.items()}
    for arm, metric in baselines.items():
        previous = read(SOURCE / 'summary.json')['arms'][arm]
        assert metric['correct'] == round(previous['accuracy'] * previous['completed'])
        assert metric['tokens'] == previous['input_tokens'] + previous['output_tokens']
    policy = metrics(selected, annotation_tokens, annotation_calls)
    contrasts = {}
    for arm in ARMS:
        corrected = sum(p['correct'] and not b['correct'] for p, b in zip(selected, rows_by_arm[arm]))
        harmed = sum(b['correct'] and not p['correct'] for p, b in zip(selected, rows_by_arm[arm]))
        contrasts[arm] = {'corrected': corrected, 'harmed': harmed, 'net': corrected - harmed,
                          'token_ratio': policy['tokens'] / baselines[arm]['tokens']}
    base_correct = baselines['initial_only']['correct']
    deltas = [int(t['correct']) - int(b['correct']) for t, b in
              zip(rows_by_arm['targeted_search'], rows_by_arm['initial_only'])]
    delta_counts = Counter(deltas)
    budget = sum(r['chosen_arm'] == 'targeted_search' for r in plan['routes'])
    distribution = random_gain_distribution(delta_counts[1], delta_counts[-1], delta_counts[0], budget)
    realized_gain = policy['correct'] - base_correct
    random_expected_gain = sum(gain * probability for gain, probability in distribution.items())
    random_expected_tokens = (annotation_tokens + baselines['initial_only']['tokens'] + budget / len(selected)
        * (baselines['targeted_search']['tokens'] - baselines['initial_only']['tokens']))
    random_control = {'matched_extra_searches': budget,
        'sampling': 'Uniform subset of all 80 tasks of exactly this size; includes identical full state overhead.',
        'expected_correct': base_correct + float(random_expected_gain),
        'expected_tokens': random_expected_tokens,
        'correct_gain_distribution': {str(k): float(v) for k, v in sorted(distribution.items())},
        'chance_to_match_or_exceed_policy_given_cached_predictions': float(sum(
            p for gain, p in distribution.items() if gain >= realized_gain)),
        'interpretation': 'Conditional reference distribution over these recorded predictions, not a population significance test; tokens are matched in expectation only.'}
    bounds = {'initial_or_targeted': base_correct + delta_counts[1],
              'any_recorded_arm': sum(any(d['correct'].values()) for d in details),
              'targeted_corrects_initial_errors': delta_counts[1],
              'targeted_harms_initial_correct': delta_counts[-1],
              'warning': 'Outcome-aware oracle over recorded predictions only; not deployable, not a bound on future queries, models, or reruns.'}
    strata = {}
    for status in ['support', 'refute', 'insufficient', None]:
        subset = [d for d in details if d['assessment'] == status]
        strata[str(status)] = {'tasks': len(subset),
            'correct_initial': sum(d['correct']['initial_only'] for d in subset),
            'targeted_corrects': sum(not d['correct']['initial_only'] and d['correct']['targeted_search'] for d in subset),
            'targeted_harms': sum(d['correct']['initial_only'] and not d['correct']['targeted_search'] for d in subset)}
    report = {'analysis': 'Retrospective cached policy stitching; no online agent intervention',
        'baselines': baselines, 'policy_including_state_cost': policy,
        'state_cost': {'tokens': annotation_tokens, 'model_calls': annotation_calls},
        'extra_searches_selected': budget, 'state_output_status': dict(Counter(r['state_status'] for r in plan['routes'])),
        'paired_vs_baselines': contrasts, 'state_strata': strata,
        'same_search_budget_random_reference': random_control, 'recorded_prediction_oracles': bounds,
        'new_model_calls': 0, 'new_searches': 0, 'new_embeddings': 0,
        'limitations': ['All 80 development tasks and prior results were already exposed; routing is retrospective.',
                       'Policy splices frozen predictions without exposing the state to the cached query planner or verifier.',
                       'Matching initial evidence does not establish the semantic validity of the state labels.',
                       'No natural-group-independent evaluation or full FIRE/EGAB comparison is performed.',
                       'Benchmark-label agreement can differ from evidence sufficiency and factual validity.']}
    write(ROOT / 'per-task.json', details)
    write(ROOT / 'summary.json', report)
    write(ROOT / 'provenance.json', {'routing_plan_sha256': sha(ROOT / 'routing-plan.json'),
          'outputs_sha256': {p.name: sha(p) for p in [ROOT / 'per-task.json', ROOT / 'summary.json']},
          'checks': ['80 aligned task IDs and claims, identical frozen initial-evidence hashes',
                     'Source manifest binding and cached result hashes',
                     'Original accuracy and token totals independently recomputed',
                     'All state costs and both output failures retained',
                     'Exact matched-budget random-reference probabilities sum to one']})
    print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--analyze', action='store_true')
    args = parser.parse_args()
    plan = prepare()
    if args.analyze:
        analyze(plan)
    else:
        print(json.dumps({'routing_plan_saved': True, 'tasks': len(plan['routes']),
                          'supplemental_searches_selected': sum(r['chosen_arm'] == 'targeted_search' for r in plan['routes'])}))
