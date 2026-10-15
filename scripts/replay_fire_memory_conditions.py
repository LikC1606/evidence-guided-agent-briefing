"""Replay six author-compiled memory triggers on saved, label-free FIRE inputs."""
from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.fire_memory_conditions import item_sha, observe_request, select_memory

PROJECT = Path(__file__).resolve().parents[1]
SCREEN = PROJECT / 'artifacts/fire-reasoningbank-screen-20261015'
SCOPE = PROJECT / 'artifacts/fire-memory-scope-diagnosis-20261015'
AUDIT = PROJECT / 'artifacts/fire-memory-scope-semantic-audit-20261015'
ROOT = PROJECT / 'artifacts/fire-memory-conditions-20261015'

# Explicit author interpretations of entire original descriptions. This is a
# six-item mechanics prototype, not a learned/general purpose scope compiler.
SPECS = [
    ('0092', 1, 'search', ['knowledge_empty', 'no_basis_for_judgment']),
    ('0367', 1, 'search', ['claim_software_or_technical_capability',
                         {'any': ['knowledge_empty', {'not': 'knowledge_relevant'}]}]),
    ('0520', 1, 'search', [{'any': ['knowledge_empty', {'not': 'knowledge_relevant'}]}]),
    ('0520', 2, 'compare_evidence', ['knowledge_relevant']),
    ('0520', 3, 'check_before_second_search', ['before_second_search']),
    ('0321', 3, 'judge_partial_evidence', ['knowledge_suggestive', {'not': 'knowledge_exhaustive'}]),
]


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def main():
    cards, hashes = [], {}
    for suffix, index, operation, conditions in SPECS:
        task_id = 'factcheckbench-' + suffix
        path = SCREEN / 'extractions' / task_id / 'candidates.json'
        memory = read(path)['memory_items'][index - 1]
        description = memory.split('## Description ', 1)[1].split('\n## Content', 1)[0].strip()
        cards.append({'source_task_id': task_id, 'source_item_index': index,
                      'item_sha256': item_sha(memory), 'description_quote': description,
                      'source_path': str(path.relative_to(PROJECT)), 'source_sha256': sha(path),
                      'origin': 'model-extracted unverified hypothesis',
                      'review': 'author compilation; not independent semantic validation',
                      'guidance_operation': operation,
                      'condition': {'all': ['agent_claim_verification', *conditions]}})
        hashes[str(path.relative_to(PROJECT))] = sha(path)
    write(ROOT / 'cards.json', {'schema': 'egab.memory_trigger_prototype.v1',
          'status': 'partial author prototype; not promoted EGAB prior cards', 'cards': cards})

    inputs = read(SCOPE / 'annotation-inputs.json')
    retrieval = read(SCREEN / 'retrieval.json')
    review = read(AUDIT / 'review.json')
    task_to_case = {task: hashlib.sha256(('memory-scope-v1:' + task).encode()).hexdigest()[:16]
                    for task in retrieval}
    # Check the old ten unsupported decisions against a claim-only context.
    # These are regression checks on known cases, not an independent evaluation.
    regressions = []
    for record in review['records']:
        if record['review'] != 'unsupported_drop':
            continue
        source = SCREEN / 'extractions' / record['source_task_id'] / 'candidates.json'
        index = int(record['id'][1:])
        memory = read(source)['memory_items'][index - 1]
        selection = select_memory([memory], cards, {'agent_claim_verification': True})
        decision = selection['decisions'][0]
        assert decision['trigger'] == 'unknown' and decision['keep']
        regressions.append({'task_id': record['task_id'], 'source_item_index': index,
                            'source_task_id': record['source_task_id'], **decision})
    assert len(regressions) == 10
    write(ROOT / 'known-case-regressions.json', regressions)

    traces, counts, compiled_counts = [], Counter(), Counter()
    malformed = []
    for task_id, retrieved in sorted(retrieval.items()):
        assert task_to_case[task_id] in inputs
        source = SCREEN / 'extractions' / retrieved['source_task_id'] / 'candidates.json'
        memories = read(source)['memory_items']
        requests = sorted((SCREEN / 'runs/fire' / task_id / 'calls').glob('*/request.json'))
        assert requests, task_id
        for request_path in requests:
            observation = observe_request(read(request_path))
            if not observation:
                malformed.append(str(request_path.relative_to(PROJECT)))
            result = select_memory(memories, cards, observation)
            for decision in result['decisions']:
                counts[decision['trigger']] += 1
                if decision['reason'] == 'condition_evaluated':
                    compiled_counts[decision['trigger']] += 1
            traces.append({'task_id': task_id, 'request_path': str(request_path.relative_to(PROJECT)),
                           'observations': observation, 'decisions': result['decisions']})
            hashes[str(request_path.relative_to(PROJECT))] = sha(request_path)
        hashes[str(source.relative_to(PROJECT))] = sha(source)
    write(ROOT / 'replay.json', traces)
    compiled_total = sum(compiled_counts.values())
    summary = {'tasks': len(retrieval), 'saved_model_inputs_replayed': len(traces),
        'compiled_unique_memory_items': len(cards), 'source_memory_pool_items': 79,
        'known_unsupported_drop_regressions_preserved': len(regressions),
        'all_item_decisions': dict(counts), 'compiled_item_decisions': dict(compiled_counts),
        'compiled_trigger_resolution_fraction': (compiled_counts['true'] + compiled_counts['false']) / compiled_total,
        'malformed_input_count': len(malformed), 'malformed_inputs': malformed,
        'new_model_calls': 0, 'new_searches': 0, 'new_embeddings': 0,
        'limitations': ['Six manually selected/compiled memories from the preceding failure audit; no general compiler is evaluated.',
                       'Known-case regressions and runtime replay establish mechanics only, not generalization or answer quality.',
                       'Nonempty evidence does not establish relevance, sufficiency, or correctness.',
                       'False-trigger removal is prototype routing, not tested as a FIRE intervention.',
                       'No held-out tasks or final-answer records were used in the replay.']}
    write(ROOT / 'summary.json', summary)
    for path in [Path(__file__), PROJECT / 'scripts/fire_memory_conditions.py',
                 SCOPE / 'annotation-inputs.json', SCREEN / 'retrieval.json', AUDIT / 'review.json']:
        hashes[str(path.relative_to(PROJECT))] = sha(path)
    write(ROOT / 'provenance.json', {'inputs_and_code_sha256': hashes,
          'output_sha256': {p.name: sha(p) for p in [ROOT / name for name in
              ['cards.json', 'known-case-regressions.json', 'replay.json', 'summary.json']]}})
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == '__main__':
    main()
