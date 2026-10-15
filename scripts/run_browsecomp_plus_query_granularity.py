#!/usr/bin/env python3
"""Frozen, question-only offline query diagnostic. No model/API calls."""
from collections import Counter
from pathlib import Path
import json
import re

import run_browsecomp_plus_baseline as baseline

ROOT = baseline.ROOT
OUTPUT = ROOT / 'artifacts/browsecomp-plus-query-granularity-20261011'
read, write, require, sha, now = baseline.read, baseline.write_new, baseline.require, baseline.sha, baseline.now


def main():
    tasks, facets, design = (read(OUTPUT / name) for name in ('tasks.json', 'private-facets.json', 'design.json'))
    require(len(tasks) == len(facets) == 12, 'Cohort size differs')
    require([t['query_id'] for t in tasks] == [f['query_id'] for f in facets], 'Facet order differs')
    parent = read(ROOT / 'artifacts/browsecomp-plus-native-deepseek-20261011/protocol.json')
    protocol = {**design, 'index_path': parent['index_path'], 'index_bytes': parent['index_bytes'],
                'index_mtime_ns': parent['index_mtime_ns'], 'retriever': parent['retriever'], 'limits': parent['limits']}
    queries = []
    for task, spec in zip(tasks, facets):
        fs, spans = spec['facets'], []
        require(len(fs) == 3 and len(set(fs)) == 3, 'Three distinct facets required')
        for text in fs:
            start = task['question'].find(text)
            require(start >= 0, 'Facet is not verbatim question text: ' + task['query_id'])
            spans.append([start, start + len(text)])
        require(all(b <= c or d <= a for i, (a, b) in enumerate(spans) for c, d in spans[i + 1:]), 'Facet spans overlap')
        arms = {'single': fs, 'combined': [fs[0] + ' ' + fs[1], fs[0] + ' ' + fs[2], fs[1] + ' ' + fs[2]]}
        for arm, texts in arms.items():
            for n, text in enumerate(texts):
                terms = list(dict.fromkeys(t for t in re.findall(r'[a-z0-9]+', text.lower()) if t not in baseline.STOPWORDS))
                require(0 < len(text) <= 400 and 0 < len(terms) <= 32, 'Query would exceed/truncate limits')
                queries.append({'query_id': task['query_id'], 'arm': arm, 'query_number': n, 'query': text, 'effective_terms': terms})
    require(len(queries) == 72, 'Query budget differs')
    manifest_path = OUTPUT / 'manifest.json'
    if not manifest_path.exists():
        write(OUTPUT / 'protocol.json', protocol)
        write(OUTPUT / 'private-queries.json', queries)
        write(manifest_path, {'frozen_at_utc': now(), 'sha256': {n: sha(OUTPUT / n) for n in
            ('tasks.json', 'selection.json', 'design.json', 'private-facets.json', 'protocol.json', 'private-queries.json')},
            'code_sha256': {str(p): sha(p) for p in (Path(__file__).resolve(), Path(baseline.__file__).resolve())}})
    manifest = read(manifest_path)
    require(read(OUTPUT / 'private-queries.json') == queries and read(OUTPUT / 'protocol.json') == protocol, 'Frozen query/protocol differs')
    for name, expected in manifest['sha256'].items():
        require(sha(OUTPUT / name) == expected, 'Frozen input changed: ' + name)
    for path, expected in manifest['code_sha256'].items():
        require(sha(Path(path)) == expected, 'Frozen code changed')
    index = Path(protocol['index_path'])
    require(index.stat().st_size == protocol['index_bytes'] and index.stat().st_mtime_ns == protocol['index_mtime_ns'], 'Index changed')
    if (OUTPUT / 'analysis.json').exists():
        print(json.dumps(read(OUTPUT / 'analysis.json')['summary']), flush=True)
        return
    corpus, observations = baseline.Corpus(index, protocol['limits']), []
    try:
        for q in queries:
            path = OUTPUT / 'observations' / q['query_id'] / f"{q['arm']}-{q['query_number']}.json"
            if path.exists():
                observation = read(path)
                require(observation['query'] == q['query'], 'Cached query differs')
            else:
                observation = corpus.search(q['query'])
                write(path, observation)
            observations.append({**q, 'observation_path': str(path.relative_to(ROOT)), 'observation_sha256': sha(path), 'hits': observation['hits']})
            print(json.dumps({'query_id': q['query_id'], 'arm': q['arm'], 'query_number': q['query_number'], 'hits': len(observation['hits'])}), flush=True)
    finally:
        corpus.connection.close()
    # Labels are opened for assessment only after both arms' observations are saved.
    data_path = ROOT / 'artifacts/browsecomp-plus-data-20261011/private-queries.json'
    require(sha(data_path) == read(OUTPUT / 'selection.json')['source_sha256'], 'Source questions changed')
    reference = {r['query_id']: r for r in read(data_path)}
    write(OUTPUT / 'private-reference.json', [reference[t['query_id']] for t in tasks])
    scores = []
    for task in tasks:
        qid, ref = task['query_id'], reference[task['query_id']]
        gold, evidence = set(ref['gold_docids']), set(ref['evidence_docids'])
        require(bool(gold) and bool(evidence), 'Reference IDs missing')
        s = {'query_id': qid, 'gold_documents': len(gold), 'evidence_documents': len(evidence), 'arms': {}}
        for arm in ('single', 'combined'):
            obs = [o for o in observations if o['query_id'] == qid and o['arm'] == arm]
            ids = [h['docid'] for o in obs for h in o['hits']]
            seen = set(ids)
            s['arms'][arm] = {'search_calls': len(obs), 'result_exposures': len(ids), 'unique_documents': len(seen),
                'duplicate_result_exposures': len(ids) - len(seen), 'gold_hit': bool(seen & gold),
                'gold_doc_recall': len(seen & gold) / len(gold), 'evidence_doc_recall': len(seen & evidence) / len(evidence),
                'surfaced_gold_docids': sorted(seen & gold), 'surfaced_evidence_docids': sorted(seen & evidence)}
        scores.append(s)
    summary = {'questions': len(scores), 'offline_search_calls': len(observations), 'model_api_calls': 0, 'arms': {}}
    for arm in ('single', 'combined'):
        summary['arms'][arm] = {'questions_with_gold_hit': sum(s['arms'][arm]['gold_hit'] for s in scores),
            'mean_gold_doc_recall': sum(s['arms'][arm]['gold_doc_recall'] for s in scores) / len(scores),
            'mean_evidence_doc_recall': sum(s['arms'][arm]['evidence_doc_recall'] for s in scores) / len(scores),
            'unique_document_exposures_across_questions': sum(s['arms'][arm]['unique_documents'] for s in scores),
            'duplicate_result_exposures': sum(s['arms'][arm]['duplicate_result_exposures'] for s in scores)}
    gains = sum(s['arms']['single']['gold_hit'] and not s['arms']['combined']['gold_hit'] for s in scores)
    losses = sum(s['arms']['combined']['gold_hit'] and not s['arms']['single']['gold_hit'] for s in scores)
    evidence_delta = summary['arms']['single']['mean_evidence_doc_recall'] - summary['arms']['combined']['mean_evidence_doc_recall']
    summary.update(single_gold_hit_gains=gains, single_gold_hit_losses=losses, mean_evidence_recall_delta_single_minus_combined=evidence_delta,
        positive_pilot_gate_pass=gains >= 3 and losses <= 1 and evidence_delta >= 0)
    write(OUTPUT / 'analysis.json', {'analyzed_at_utc': now(), 'development_only': True, 'agent_run': False,
        'metric_limit': 'Document-ID retrieval proxies only; no claim that snippets supply target facts, that agents answer correctly, or that a strategy generalizes.',
        'source_sha256': {'manifest.json': sha(manifest_path), 'private-reference.json': sha(OUTPUT / 'private-reference.json')},
        'observations': observations, 'questions': scores, 'summary': summary})
    print(json.dumps(summary), flush=True)


if __name__ == '__main__':
    main()
