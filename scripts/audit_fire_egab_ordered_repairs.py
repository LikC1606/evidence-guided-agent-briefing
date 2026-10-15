#!/usr/bin/env python3
"""Frozen-evidence accounting and targeted archived-trace checks, on 022 only."""
from __future__ import annotations

import copy
import json
import math
import os
from pathlib import Path
import socket

from fire_egab_v3_adapter import RepairedEvidenceModel
import run_fire_pilot as pilot

ROOT = pilot.PROJECT / 'artifacts/fire-egab-ordered-repairs-20261015'
FINAL = pilot.PROJECT / 'artifacts/fire-egab-final-repair-20261015'
V2 = pilot.PROJECT / 'artifacts/fire-egab-development-v2-20261014'


def final_audit():
    manifest = json.loads((FINAL / 'manifest.json').read_text())
    results = {arm: [json.loads((FINAL / 'runs' / arm / task['id'] / 'result.json').read_text())
                     for task in manifest['inputs']] for arm in manifest['arms']}
    metrics = {arm: {'attempted': len(rows), 'valid': sum(r['status'] == 'completed' for r in rows),
                     'correct': sum(r['correct'] is True for r in rows),
                     'accuracy_all_80': sum(r['correct'] is True for r in rows) / len(rows),
                     'tokens': sum(r['input_tokens'] + r['output_tokens'] for r in rows)}
               for arm, rows in results.items()}
    paired = {}
    for a, b in [('native_final', 'v2_final'), ('calibrated_final', 'v2_final'),
                 ('calibrated_final', 'native_final')]:
        helped = sum(x['correct'] is True and y['correct'] is not True for x, y in zip(results[a], results[b]))
        harmed = sum(x['correct'] is not True and y['correct'] is True for x, y in zip(results[a], results[b]))
        n = helped + harmed
        paired[a + '_vs_' + b] = {'n': 80, 'first_only_correct': helped, 'second_only_correct': harmed,
            'mcnemar_exact_p': min(1., 2 * sum(math.comb(n, k) for k in range(min(helped, harmed) + 1)) / 2**n) if n else 1.}
    selected = ('calibrated_final' if metrics['calibrated_final']['accuracy_all_80'] > metrics['v2_final']['accuracy_all_80']
                and metrics['calibrated_final']['accuracy_all_80'] >= metrics['native_final']['accuracy_all_80'] else 'native_final')
    report = {'all_240_attempted': True, 'legal_answers': sum(m['valid'] for m in metrics.values()),
              'failure_policy': 'Preserve initial failure; all-80 accuracy treats invalid action as unsuccessful; no reroll',
              'arms': metrics, 'paired': paired, 'selected_final_prompt': selected,
              'missing_calibrated_evidence_status': sum(r.get('evidence_status') not in ('supported', 'refuted', 'insufficient')
                                                       for r in results['calibrated_final']),
              'new_searches': 0, 'limitations': manifest['limitations']}
    pilot.write(ROOT / 'final-prompt-audit.json', report)
    return report


def stub(config, core, history):
    model = RepairedEvidenceModel.__new__(RepairedEvidenceModel)
    model.arm, model.brief, model.cards = 'egab', '', config['cards']
    model.history = history
    model.parse = core.utils.extract_json_from_output
    model.phase, model.claim, model.epoch = 'decision', '', len(history)
    model.accepted_updates = model.rejected_updates = 0
    model.state = {c['card_id']: {'hypothesis': c['task_hypothesis'], 'status': 'unresolved',
        'evidence_refs': [], 'reason': 'No knowledge provided.', 'next_test': 'old query',
        'assessed_searches': -1, 'stale': True} for c in config['cards']}
    return model


def trace_checks(core):
    config = json.loads((pilot.PROJECT / 'configs/fire_egab_prior_v1.json').read_text())
    model = stub(config, core, [])
    events = [json.loads(p.read_text()) for p in (V2 / 'runs/egab').glob('*/gate_events/*.json')]
    repaired_null_queries = sum(e['parsed_payload'].get('final_answer') is None and
        'search_query' in model.normalize_action(e['parsed_payload']) for e in events)
    assert model.normalize_action({'final_answer': 'True', 'evidence_sufficient': False}) == {'final_answer': 'True'}
    assert model.normalize_action({'final_answer': 'False', 'search_query': 'conflicting query'}) == {}
    model.phase = 'forced'
    assert model.normalize_action({'search_query': 'not allowed'}) == {}
    histories = [json.loads(p.read_text()) for p in (V2 / 'runs/egab').glob('*/state_events/*.json')]
    checked, removed = 0, 0
    for event in histories:
        if not event['observed_search_ids']:
            continue
        model = stub(config, core, [{'search_id': i, 'query': 'archived query', 'knowledge': 'Archived nonempty passage.'}
                                    for i in event['observed_search_ids']])
        for key, state in event['before'].items():
            model.state[key] = {**copy.deepcopy(state), 'assessed_searches': len(model.history) - 1, 'stale': False}
        model.epoch -= 1
        view = model.current_view()
        assert all(s['status'] == 'stale' and 'reason' not in s and 'evidence_refs' not in s for s in view.values())
        removed += sum(bool(s.get('reason')) for s in event['before'].values())
        checked += 1
    model = stub(config, core, [{'search_id': 'S1', 'query': 'entity', 'knowledge': 'An observed passage about a named entity.'}])
    item = {'card_id': 'identity', 'status': 'supported', 'assessed_searches': 1,
            'evidence_refs': [{'search_id': 'S1', 'quote': model.history[0]['knowledge']}], 'reason': 'Observed entity.'}
    for bad in [{**item, 'assessed_searches': 0},
                {**item, 'evidence_refs': [{'search_id': 'S2', 'quote': item['evidence_refs'][0]['quote']}]},
                {**item, 'evidence_refs': [{'search_id': 'S1', 'quote': 'A fabricated passage about a different entity.'}]}]:
        _, accepted, rejected = model.update_state({'evidence_updates': [bad]})
        assert not accepted and rejected
    _, accepted, rejected = model.update_state({'evidence_updates': [item]})
    assert accepted and not rejected and not model.current_view()['identity'].get('stale', False)
    model.history.append({'search_id': 'S2', 'query': 'new fact', 'knowledge': 'Another observed passage.'})
    assert model.current_view()['identity']['status'] == 'stale'
    # Exercise the real author's early-stop branch on an archived repeated-query failure.
    row = json.loads((V2 / 'runs/egab/factcheckbench-0361/result.json').read_text())
    past = [core.GoogleSearchResult(**s) for s in row['searches']['google_searches']]
    class RepeatedQuery:
        def generate(self, prompt):
            return json.dumps({'search_query': past[-1].query}), {'input_tokens': 0, 'output_tokens': 0}
    answer, _ = core.final_answer_or_next_search(row['claim'], past, RepeatedQuery(), tolerance=2)
    assert answer == '_Early_Stop'
    report = {'status': 'passed', 'live_model_calls': 0, 'new_searches': 0,
        'gate_events_examined': len(events), 'null_final_with_valid_query_preserved': repaired_null_queries,
        'archived_post_search_states_checked': checked, 'old_reasons_hidden': removed,
        'checks': ['valid_binary_action_not_vetoed_by_boolean', 'conflicting_actions_use_bounded_retry',
                   'forced_query_rejected', 'new_evidence_invalidates_memory', 'stale_reasons_hidden',
                   'wrong_epoch_rejected', 'unobserved_and_fabricated_quotes_rejected',
                   'current_observed_quote_accepted', 'author_similarity_stop_preserved'],
        'limitations': ['Mechanical checks do not establish better search or semantic evidence quality']}
    pilot.write(ROOT / 'trace-checks.json', report)
    return report


def ambiguity_audit():
    tasks = json.loads((V2 / 'manifest.json').read_text())['tasks']
    explicit = {'factcheckbench-0003': {'flag': 'time_interval_interpretation',
        'reason': 'The archived passage gives death on 1980-01-19; alive during part of 1980 versus alive later in 1980 are different readings.'},
        'factcheckbench-0236': {'flag': 'underspecified_evaluative_claim',
        'reason': 'The claim lacks a criterion for significant contributions and an unambiguous field/entity context.'}}
    rows = [{**task, 'review_flag': explicit.get(task['id']), 'gold_changed': False, 'excluded': False} for task in tasks]
    pilot.write(ROOT / 'ambiguity-annotations.json', {'rows': rows, 'original_dataset_sha256': pilot.sha(
        pilot.UPSTREAM / 'datasets/factcheckbench/data.jsonl'), 'policy': 'Flags are interpretation cautions, not corrected gold. All 80 retain original labels and scoring.',
        'limitations': ['Two already documented cases; not an exhaustive independent dataset review']})


def main():
    assert socket.gethostname().split('.')[0] == 'nv-h100-022' and os.getenv('SLURM_JOB_ID')
    os.environ.update(CUDA_VISIBLE_DEVICES='', HF_HUB_OFFLINE='1', HF_HOME=str(pilot.ROOT / 'hf-cache'))
    final = final_audit()
    core = pilot.load_core()
    checks = trace_checks(core)
    ambiguity_audit()
    print(json.dumps({'selected_final_prompt': final['selected_final_prompt'], 'arms': final['arms'], 'checks': checks}))


if __name__ == '__main__':
    main()
