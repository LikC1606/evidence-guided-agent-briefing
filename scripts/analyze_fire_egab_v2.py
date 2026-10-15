#!/usr/bin/env python3
"""Audit completed v2 actions without further model or search requests."""
from __future__ import annotations

from collections import Counter
import json
import os
import socket

import run_fire_egab_v2 as experiment
import run_fire_pilot as pilot


def main():
    assert socket.gethostname().split('.')[0] == 'nv-h100-022' and os.getenv('SLURM_JOB_ID')
    root = experiment.ROOT
    manifest = json.loads((root / 'manifest.json').read_text())
    summary = json.loads((root / 'summary.json').read_text())
    assert summary['all_episodes_completed']
    results, diagnostics = {}, {}
    for arm in experiment.ARMS:
        results[arm] = {}
        counts, state_counts, examples = Counter(), Counter(), []
        for task in manifest['tasks']:
            folder = root / 'runs' / arm / task['id']
            row = json.loads((folder / 'result.json').read_text())
            assert row['status'] == 'completed' and row['label'] == task['label']
            assert row['correct'] == (row['prediction'] == task['label'])
            searches = row['searches']['google_searches']
            assert len(searches) <= manifest['parameters']['max_steps']
            assert len(searches) == row['search_requests']
            counts['episodes'] += 1
            counts['episodes_with_gate'] += bool(row['gate_interceptions'])
            counts['episodes_with_forced_final'] += bool(row['forced_final_calls'])
            counts['episodes_reaching_five_searches'] += len(searches) == 5
            counts['model_calls'] += row['model_calls']
            for path in (folder / 'calls').glob('*/response.json'):
                response = json.loads(path.read_text())
                counts['provider_finish_' + str(response['choices'][0].get('finish_reason'))] += 1
            for path in sorted((folder / 'gate_events').glob('*.json')):
                event = json.loads(path.read_text())
                raw_answer = event['parsed_payload'].get('final_answer')
                binary = raw_answer in ('True', 'False')
                kind = 'binary_verdict' if binary else 'null_or_invalid_final_field'
                counts[kind + '_interceptions'] += 1
                counts[kind + '_searches_executed'] += bool(event['executed'])
                counts['gate_reason_' + event['reason']] += 1
                if event['executed']:
                    index = int(event['executed_search_id'][1:]) - 1
                    assert searches[index]['query'] == event['query']
                if binary:
                    raw_correct = raw_answer.lower() == row['label']
                    outcome = ('correct' if raw_correct else 'wrong') + '_proposal_to_' + (
                        'correct' if row['correct'] else 'wrong') + '_final'
                    counts[outcome] += 1
                    examples.append({'id': task['id'], 'claim': task['claim'], 'label': task['label'],
                        'proposed_verdict': raw_answer.lower(), 'final_prediction': row['prediction'],
                        'query': event['query'], 'executed': event['executed'],
                        'trace': str(path.relative_to(root))})
            actions = [json.loads(p.read_text()) for p in sorted((folder / 'action_events').glob('*.json'))]
            decisions = [event for event in actions if event['phase'] == 'decision']
            if row['forced_final_calls']:
                last = decisions[-1]['returned_payload'] if decisions else None
                if len(searches) == manifest['parameters']['max_steps']:
                    counts['forced_after_search_budget'] += 1
                elif isinstance(last, dict) and 'search_query' in last:
                    counts['forced_after_author_similarity_stop'] += 1
                else:
                    counts['forced_after_invalid_output_retries'] += 1
            for event in actions:
                returned = event['returned_payload']
                if event['phase'] == 'decision':
                    if not isinstance(returned, dict) or not any(
                            key in returned for key in ('search_query', 'final_answer')):
                        counts['decision_outputs_without_original_action'] += 1
                if arm == 'fire' or event['phase'] != 'decision' or not isinstance(returned, dict):
                    continue
                if returned.get('final_answer') in ('True', 'False'):
                    assert event['observed_search_ids'] and returned.get('evidence_sufficient') is True
                    counts['legal_early_finals'] += 1
            if arm == 'egab':
                states = row['final_evidence_state']
                state_counts.update({card + ':' + value['status']: 1 for card, value in states.items()})
                counts['all_final_cards_unresolved'] += all(v['status'] == 'unresolved' for v in states.values())
            results[arm][task['id']] = row
        diagnostics[arm] = {'counts': dict(counts), 'final_card_status_counts': dict(state_counts),
                            'binary_interception_traces': examples}
    discordant = {}
    for control in ('fire', 'prose'):
        rows = []
        for task in manifest['tasks']:
            identifier = task['id']
            egab, other = results['egab'][identifier], results[control][identifier]
            if egab['correct'] == other['correct']:
                continue
            rows.append({**task, 'winner': 'egab' if egab['correct'] else control,
                'predictions': {a: results[a][identifier]['prediction'] for a in experiment.ARMS},
                'queries': {a: [s['query'] for s in results[a][identifier]['searches']['google_searches']]
                            for a in experiment.ARMS},
                'result_paths': {a: f'runs/{a}/{identifier}/result.json' for a in experiment.ARMS}})
        discordant['egab_vs_' + control] = rows
    pilot.write(root / 'discordant-cases.json', discordant)
    report = {'status': 'passed', 'episodes_audited': manifest['expected_episodes'],
        'model_requests': 0, 'search_requests': 0,
        'checks': ['all_manifest_episodes_completed', 'label_prediction_correctness_consistent',
            'searches_within_original_five_step_budget', 'logical_search_counts_match',
            'gate_executed_search_bound_to_recorded_query', 'no_illegal_early_final_in_gated_arms'],
        'gate_event_interpretation': 'Null/invalid final fields are format repairs, not interrupted binary verdicts',
        'proposal_vs_final_caveat': 'Descriptive event-level comparison; not a randomized estimate of gate benefit',
        'arms': diagnostics}
    pilot.write(root / 'mechanism-audit.json', report)
    print(json.dumps({'status': 'passed', 'episodes': report['episodes_audited'],
        'arms': {a: v['counts'] for a, v in diagnostics.items()}}), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
