"""Offline audit of search use and missing question context in saved FIRE runs.

The lexical flags are author-defined inspection aids, not semantic ground truth.
No inference, search, label revision, or intervention is performed.
"""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re

PROJECT = Path(__file__).resolve().parents[1]
BASE = PROJECT / 'artifacts/fire-serper-reproduction-20261014'
ROOT = PROJECT / 'artifacts/fire-felm-context-audit-20261015'
CONTEXT_REFERENCE = re.compile(
    r'\byou are referring to\b|\bdescribed in the question\b|^The team is\b',
    re.IGNORECASE)
CLAUSE_VERB = re.compile(
    r'\b(?:is|are|was|were|be|been|has|have|had|can|could|will|would|'
    r'does|do|did|said|says|wrote|won|invented|born|became|contains)\b',
    re.IGNORECASE)


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(name, value):
    path = ROOT / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def context_flags(claim):
    if claim.strip().lower() in ('', 'nan', 'none', 'null'):
        return []
    flags = []
    match = CONTEXT_REFERENCE.search(claim)
    if match:
        flags.append({'rule': 'explicit_context_reference', 'quote': match.group()})
    if len(claim.split()) <= 8 and not CLAUSE_VERB.search(claim):
        flags.append({'rule': 'short_answer_fragment', 'quote': claim})
    return flags


def aggregate(rows):
    n = len(rows)
    return {'tasks': n, 'correct': sum(r['correct'] for r in rows),
            'accuracy': sum(r['correct'] for r in rows) / n if n else None,
            'false_labels': sum(r['label'] == 'false' for r in rows),
            'false_positives': sum(r['label'] == 'false' and r['prediction'] == 'true' for r in rows),
            'false_negatives': sum(r['label'] == 'true' and r['prediction'] == 'false' for r in rows)}


def main():
    source = ROOT / 'source/all.jsonl'
    original = [json.loads(line) for line in source.read_bytes().split(b'\n') if line.strip()]
    by_response = defaultdict(list)
    for index, row in enumerate(original):
        if row.get('domain') == 'wk' and isinstance(row.get('response'), str):
            by_response[row['response']].append((index, row))
    manifest = read(BASE / 'manifest.json')
    historical = read(BASE / 'summary.json')
    assert len(manifest['tasks']) == 559
    hashes = {str(source.relative_to(PROJECT)): sha(source),
              str((BASE / 'manifest.json').relative_to(PROJECT)): sha(BASE / 'manifest.json'),
              str((BASE / 'summary.json').relative_to(PROJECT)): sha(BASE / 'summary.json')}
    records, public, unmatched, ambiguous = [], [], [], []
    label_checks = Counter()
    for task in manifest['tasks']:
        path = BASE / 'runs' / task['id'] / 'result.json'
        row = read(path)
        hashes[str(path.relative_to(PROJECT))] = sha(path)
        assert row['status'] == 'completed'
        assert all(row[k] == task[k] for k in task)
        assert row['correct'] == (row['prediction'] == row['label'])
        searches = row['searches']['google_searches']
        assert len(searches) == row['search_requests']
        record = {k: row[k] for k in ('id', 'dataset', 'claim', 'label', 'prediction', 'correct', 'search_requests')}
        record['sentence_units'] = len(re.split(r'(?<=[.!?])\s+(?=[A-Z"\u201c])', row['claim']))
        record['context_flags'] = context_flags(row['claim'])
        record['input_sentinel'] = row['claim'].strip().lower() in ('', 'nan', 'none', 'null')
        record['queries'] = [s['query'] for s in searches]
        if task['dataset'] == 'felm_wk':
            matches = by_response.get(task['claim'], [])
            if len(matches) != 1:
                (unmatched if not matches else ambiguous).append(task['id'])
            else:
                index, raw = matches[0]
                assert isinstance(raw['prompt'], str) and raw['prompt'].strip()
                record.update(original_record_index=index, original_prompt=raw['prompt'])
                # Keep original annotations out of the restored agent input.
                public.append({'id': task['id'], 'question': raw['prompt'],
                               'response_to_check': task['claim']})
                labels = raw.get('labels')
                if isinstance(labels, list) and labels and all(type(v) is bool for v in labels):
                    label_checks['checked'] += 1
                    label_checks['matches_all_segments'] += (str(all(labels)).lower() == task['label'])
                else:
                    label_checks['uncheckable'] += 1
        records.append(record)
    for dataset in manifest['datasets']:
        subset = [r for r in records if r['dataset'] == dataset]
        assert aggregate(subset)['accuracy'] == historical['datasets'][dataset]['accuracy_completed']
    felm = [r for r in records if r['dataset'] == 'felm_wk']
    counts = aggregate(felm)
    summary = {
        'completed_records': len(records), 'felm': counts,
        'felm_by_search_count': {str(n): aggregate([r for r in felm if r['search_requests'] == n])
                                for n in sorted({r['search_requests'] for r in felm})},
        'felm_by_sentence_units': {name: aggregate([r for r in felm if (r['sentence_units'] > 1) == multi])
                                   for name, multi in [('single', False), ('multiple', True)]},
        'original_source_records': len(original),
        'join_rule': 'Exact response equality within original domain=wk; no label-based matching.',
        'original_wk_records': sum(r.get('domain') == 'wk' for r in original),
        'exact_response_matches': len(public),
        'unmatched_ids': unmatched, 'ambiguous_ids': ambiguous,
        'original_label_check': dict(label_checks),
        'felm_by_context_flag': {name: aggregate([r for r in felm if not r['input_sentinel'] and bool(r['context_flags']) == flagged])
                                 for name, flagged in [('flagged', True), ('not_flagged', False)]},
        'felm_input_sentinels': [r['id'] for r in felm if r['input_sentinel']],
        'context_rule_counts': dict(Counter(f['rule'] for r in felm for f in r['context_flags'])),
        'new_model_calls': 0, 'new_searches': 0, 'new_verdicts': 0,
        'limitations': [
            'All historical benchmark results were exposed before this exploratory audit.',
            'Lexical context flags and sentence splitting are heuristics, not semantic annotations.',
            'Associations do not establish causes or predict gains from restoring context.',
            'Restoring a public question is an input repair; it is not itself an EGAB contribution.',
            'Original segment labels are used only for data-contract checking, never as agent input.']}
    write('public-context-inputs.json', public)
    write('records.json', records)
    write('summary.json', summary)
    write('provenance.json', {'implementation_sha256': sha(Path(__file__)), 'input_sha256': hashes,
                              'public_context_inputs_sha256': sha(ROOT / 'public-context-inputs.json'),
                              'record_sha256': sha(ROOT / 'records.json'), 'summary_sha256': sha(ROOT / 'summary.json')})
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == '__main__':
    main()
