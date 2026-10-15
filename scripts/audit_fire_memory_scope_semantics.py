"""Review saved scope rejections without reading task labels or answer records.

These are author/model reviews of the written scope contract, not human gold
annotations or a new efficacy experiment. No model, embedding, or search runs.
"""
from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
SCOPE = PROJECT / 'artifacts/fire-memory-scope-diagnosis-20261015'
SCREEN = PROJECT / 'artifacts/fire-reasoningbank-screen-20261015'
ROOT = PROJECT / 'artifacts/fire-memory-scope-semantic-audit-20261015'
DATA = PROJECT / 'artifacts/fire-pilot-20261014/upstream/datasets/factcheckbench'

# Review only claim + stated description + original scope reason. In particular,
# unsupported does NOT mean applicable: an unobserved trigger remains uncertain.
UNSUPPORTED = {
    (33, 'M1'): 'Empty KNOWLEDGE is a runtime condition absent from the input; a galaxy claim does not exclude the search procedure.',
    (52, 'M1'): 'The absence of a missing-knowledge statement in a claim does not establish that the verifier has evidence.',
    (375, 'M1'): 'The annotation acknowledges no task-type mismatch, then invents a given-knowledge state that the input does not supply.',
    (518, 'M1'): 'A claim about Terraform is the object of verification; its subject matter does not exclude the verifier searching.',
    (518, 'M3'): 'Checking evidence before a second search is an agent operation, not something the factual claim must itself describe.',
    (542, 'M1'): 'The verifier is checking a claim about legacy systems; it is not executing a legacy-system assessment.',
    (542, 'M2'): 'Comparing evidence to the claim is the verification task itself. The claim subject does not establish a mismatch.',
    (542, 'M3'): 'The claim subject does not exclude checking existing evidence before another search; the search state was not supplied.',
    (584, 'M3'): 'The agent must judge a claim describing a procedure. It is not executing that procedure; evidence sufficiency is unknown.',
    (591, 'M1'): 'An empty-KNOWLEDGE trigger need not be mentioned in the claim. A C# capability claim is within the written technical scope.',
}
AMBIGUOUS = {
    (16, 'M1'): 'An existential presidency claim might be checked through office holders across periods; the description does not establish exclusion.',
    (16, 'M3'): 'The claim includes a named office-holder attribution. Applicability also depends on unseen evidence about another holder.',
    (27, 'M1'): 'The stated scope says software library OR technical capability; excluding an abacus from the latter requires interpretation.',
    (101, 'M1'): 'The broad phrase historical events can include a court case; the claimed domain exclusion is not unambiguous.',
    (628, 'M1'): 'Publisher OR organization output is broader than publisher genre; whether a band/album attribution fits is ambiguous.',
}
EXPLICIT = {
    27: ['M2'], 33: ['M2'], 52: ['M2'], 101: ['M3'],
    300: ['M2'], 312: ['M1', 'M2', 'M3'], 328: ['M1', 'M2', 'M3'],
    350: ['M1'], 402: ['M1'], 457: ['M1'], 486: ['M1'], 494: ['M1'],
    498: ['M1'], 511: ['M1', 'M2', 'M3'], 516: ['M1'],
    584: ['M1'], 604: ['M1', 'M2'],
}
EXPLICIT = {(row, item) for row, items in EXPLICIT.items() for item in items}


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def main():
    inputs = read(SCOPE / 'annotation-inputs.json')
    freeze = read(SCOPE / 'annotation-freeze.json')
    retrieval = read(SCREEN / 'retrieval.json')
    # Reconstruct IDs by the original deterministic case hash. Avoid loading the
    # scope manifest: it also contains labels, evidence, and final-task context.
    cases = {}
    for row in range(631):
        task_id = f'factcheckbench-{row:04d}'
        case_id = hashlib.sha256(('memory-scope-v1:' + task_id).encode()).hexdigest()[:16]
        if case_id in inputs:
            cases[case_id] = (row, task_id)
    assert len(cases) == len(inputs) == 32
    expected = set(UNSUPPORTED) | set(AMBIGUOUS) | EXPLICIT
    assert len(expected) == len(UNSUPPORTED) + len(AMBIGUOUS) + len(EXPLICIT) == 39
    records, seen, invalid, hashes = [], set(), [], {}
    for case_id, payload in inputs.items():
        row, task_id = cases[case_id]
        path = SCOPE / 'annotations' / case_id / 'result.json'
        digest = sha(path)
        assert freeze['annotation_hashes'][case_id] == digest
        hashes[str(path.relative_to(PROJECT))] = digest
        result = read(path)
        if result['status'] != 'valid':
            invalid.append(task_id)
            continue
        memories = {m['id']: m for m in payload['memories']}
        for decision in result['annotation']['items']:
            if decision['status'] != 'inapplicable':
                continue
            key = (row, decision['id'])
            assert key in expected and key not in seen
            seen.add(key)
            if key in UNSUPPORTED:
                review, reason = 'unsupported_drop', UNSUPPORTED[key]
            elif key in AMBIGUOUS:
                review, reason = 'scope_ambiguity', AMBIGUOUS[key]
            else:
                review = 'explicit_mismatch'
                reason = 'The stated object/relation requirement is absent or incompatible; see the quoted scope and claim. This does not assess memory utility.'
            records.append({'task_id': task_id, 'source_task_id': retrieval[task_id]['source_task_id'],
                            'claim': payload['claim'], **memories[decision['id']],
                            'original_decision': decision, 'review': review, 'review_reason': reason})
    assert seen == expected
    counts = Counter(r['review'] for r in records)
    unsupported = [r for r in records if r['review'] == 'unsupported_drop']
    write(ROOT / 'review.json', {'reviewer': 'Codex author/model review; not independent human gold',
          'input_policy': 'Only claim, titles/descriptions, and saved scope annotations; no correctness labels, final responses, or memory bodies.',
          'scope': 'All 39 rejections from 30 schema-valid annotations; retained decisions are not reviewed.',
          'records': records, 'schema_invalid_tasks_not_reviewed': invalid})

    # Dataset inventory is separate from the semantic review. Row-level reserve
    # status cannot certify a fact/entity-group-disjoint test partition.
    screen = read(SCREEN / 'manifest.json')
    rows = [json.loads(s) for s in (DATA / 'data.jsonl').read_text().splitlines() if s.strip()]
    original = [json.loads(s) for s in (DATA / 'claim_factuality.jsonl').read_text().splitlines() if s.strip()]
    norm = lambda s: ' '.join(s.casefold().split())
    exposed = {int(task.rsplit('-', 1)[1]) for task in screen['excluded_task_ids']}
    exposed.update(t['row_index'] for t in screen['tasks'])
    reserve = set(screen['reserved_indices'])
    assert not (exposed & reserve) and exposed | reserve == set(range(len(rows)))
    exposed_claims = {norm(rows[i]['claim']) for i in exposed}
    fields = sorted({key for row in original for key in row})
    inventory = {'processed_rows': len(rows), 'auxiliary_rows': len(original),
        'auxiliary_fields': fields, 'previously_manifested_row_ids': len(exposed),
        'reserved_row_ids': len(reserve), 'exact_claim_overlap_with_manifested_rows':
            sum(norm(rows[i]['claim']) in exposed_claims for i in reserve),
        'original_group_metadata_present': False,
        'holdout_decision': 'Not certified as fact/entity-group-disjoint. No new benchmark evaluation was run.',
        'warning': 'Missing grouping metadata does not prove all groups overlap or that no clean split exists.'}
    assert fields == ['claim', 'label', 'revised_claim']
    write(ROOT / 'dataset-inventory.json', inventory)
    for path in [Path(__file__), SCOPE / 'annotation-inputs.json', SCOPE / 'annotation-freeze.json',
                 SCREEN / 'manifest.json', SCREEN / 'retrieval.json',
                 DATA / 'data.jsonl', DATA / 'claim_factuality.jsonl']:
        hashes[str(path.relative_to(PROJECT))] = sha(path)
    report = {'reviewed_rejections': len(records), 'review_counts': dict(counts),
        'unsupported_drop_tasks': len({r['task_id'] for r in unsupported}),
        'unsupported_drop_source_groups': len({r['source_task_id'] for r in unsupported}),
        'unsupported_drop_fraction': len(unsupported) / len(records),
        'new_generation_calls': 0, 'new_search_requests': 0, 'new_embedding_runs': 0,
        'decision': 'Do not use these saved automatic scope annotations as gold for a retrieval screen.',
        'implication': 'Separate verifier operation from claim subject and represent unobserved runtime predicates as unknown.',
        'limitations': ['Author/model semantic review, without independent human adjudication.',
                       'Unsupported rejection does not establish that advice is applicable or useful.',
                       'Retained decisions were not audited; no filter precision/recall is estimated.',
                       'No effect on benchmark accuracy or EGAB advantage is established.']}
    write(ROOT / 'summary.json', report)
    write(ROOT / 'provenance.json', {'inputs_and_implementation_sha256': hashes,
        'outputs_sha256': {p.name: sha(p) for p in [ROOT / 'review.json', ROOT / 'dataset-inventory.json', ROOT / 'summary.json']}})
    print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    main()
