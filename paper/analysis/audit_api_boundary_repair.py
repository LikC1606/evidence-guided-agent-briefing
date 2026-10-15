#!/usr/bin/env python3
"""Post-run provenance and contrast audit; no new model calls or rescoring."""
from collections import Counter
import json
from pathlib import Path
import statistics
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import api_boundary_semantics as semantics
import run_real_prior_transfer as rt

OUT = HERE / 'results/api_boundary_repair_raw'


def main():
    manifest = json.loads((OUT / 'manifest.json').read_text())
    tasks = json.loads((OUT / 'tasks.json').read_text())['tasks']
    documents = json.loads((OUT / 'doc_snapshot.json').read_text())['documents']
    rows = rt.records(OUT / 'runs.jsonl')
    by_id = {r['cell_id']: r for r in rows}
    starts = {s['cell_id']: s for s in rt.records(OUT / 'started.jsonl')}
    cells = {c['cell_id']: c for c in manifest['cells']}
    quote_count = 0
    for task in tasks:
        assert task['source_quotes']['T'] in task['prompt']
        for arm in ('G', 'F'):
            for quote in task['source_quotes'][arm]:
                document = documents[quote['api']]
                assert document[quote['start']:quote['end']] == quote['text']
                import hashlib
                assert hashlib.sha256(document.encode()).hexdigest() == quote['doc_sha256']
                assert hashlib.sha256(quote['text'].encode()).hexdigest() == quote['text_sha256']
                quote_count += 1
        for state in ('correct', 'incorrect'):
            for draw in (0, 1):
                group = [cells[f'{task["problem_id"]}:{state}:{draw}:{a}'] for a in ('N', 'G', 'T', 'F')]
                common = group[0]['payload']['messages'][:3]
                for cell in group:
                    assert cell['payload']['messages'][:3] == common
                    final = cell['payload']['messages'][3]['content']
                    left, rest = final.split('\n\nOptional prior material:\n', 1)
                    material, right = rest.rsplit('\n\nReturn the final complete continuation only.', 1)
                    assert material == task['materials'][cell['arm']]
                    baseline = group[0]['payload']['messages'][3]['content']
                    assert left == baseline.split('\n\nOptional prior material:\n', 1)[0]
                    assert right == baseline.rsplit('\n\nReturn the final complete continuation only.', 1)[1]
            for arm in ('N', 'G', 'T', 'F'):
                first, second = (cells[f'{task["problem_id"]}:{state}:{d}:{arm}'] for d in (0, 1))
                assert first['payload'] == second['payload']
    assert all(starts[key]['payload_sha256'] == cells[key]['payload_sha256'] for key in cells)
    comparisons = {}
    for arm in ('G', 'T'):
        pairs = []
        for task in tasks:
            for draw in (0, 1):
                a, n = (by_id[f'{task["problem_id"]}:incorrect:{draw}:{x}'] for x in (arm, 'N'))
                pairs.append({'problem_id': task['problem_id'], 'draw': draw,
                              'arm_cell': a['cell_id'], 'n_cell': n['cell_id'],
                              'delta': int(a['final_pass']) - int(n['final_pass']),
                              'both_delivered': a['delivery_valid'] and n['delivery_valid']})
        comparisons[arm + '-N'] = {'wins': sum(p['delta'] == 1 for p in pairs),
            'losses': sum(p['delta'] == -1 for p in pairs), 'ties': sum(p['delta'] == 0 for p in pairs),
            'net': sum(p['delta'] for p in pairs),
            'complete_code_net': sum(p['delta'] for p in pairs if p['both_delivered']),
            'missing_delivery_net': sum(p['delta'] for p in pairs if not p['both_delivered']), 'pairs': pairs}
    # Show the excluded reference's actual numbers, without changing any endpoint.
    p = next(p for p in rt.records(rt.DATASET) if int(p['metadata']['problem_id']) == 167)
    fixture = semantics.fixtures(167)[0]
    env = semantics.namespace()
    env.update(fixture)
    exec(p['reference_code'], env)
    buckets = {g: [v for v, label in zip(fixture['df']['a'], fixture['df']['b']) if label == g]
               for g in sorted(set(fixture['df']['b']))}
    sample = [statistics.stdev(v) for v in buckets.values()]
    population = [statistics.pstdev(v) for v in buckets.values()]
    reference = env['result']['std'].tolist()
    result = {'model_calls': 0, 'existing_outputs_rescored': 0,
        'verbatim_api_quotes': quote_count, 'verbatim_task_quotes': len(tasks),
        'common_history_feedback_and_instruction_match': True, 'identical_payload_between_draws': True,
        'started_payload_hashes_match': True, 'returned_models': dict(Counter(r['body']['model'] for r in rows)),
        'finish_reasons': dict(Counter(r['finish_reason'] for r in rows)),
        'additional_descriptive_comparisons_not_preregistered_primary': comparisons,
        'complete_code_failure': [{'cell_id': r['cell_id'], 'code': r['code'], 'semantic': r['semantic'],
                                   'equals_supplied_incorrect_candidate': r['code'] == semantics.SPECS[r['problem_id']]['incorrect']}
                                  for r in rows if r['delivery_valid'] and not r['final_pass']],
        'format_failures': [{'cell_id': r['cell_id'], 'text': r['text']} for r in rows
                           if r['status'] == 'response' and r['finish_reason'] != 'length' and not r['delivery_valid']],
        'excluded_reference_example': {'problem_id': 167, 'reference_std': reference,
            'visible_example_sample_std': sample, 'population_std': population,
            'max_population_difference': max(abs(a-b) for a, b in zip(reference, population))},
        'audit_source_sha256': rt.digest(Path(__file__))}
    rt.write_json(OUT / 'provenance_and_case_audit.json', result)
    print(json.dumps({k: v for k, v in result.items() if k not in ('format_failures', 'complete_code_failure', 'additional_descriptive_comparisons_not_preregistered_primary')}))
    print(json.dumps({'additional_comparisons': {a: {k: v for k, v in c.items() if k != 'pairs'} for a, c in comparisons.items()}}))


if __name__ == '__main__':
    main()
