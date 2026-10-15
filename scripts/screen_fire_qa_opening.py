"""Coverage screen for opening retrieved Q&A pages, using public inputs only.

This selects exposed development material. It does not establish evidence
sufficiency, factual labels, or the value of opening a page.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

PROJECT = Path(__file__).resolve().parents[1]
SOURCE = PROJECT / 'artifacts/fire-evidence-targeting-20261015'
ROOT = PROJECT / 'artifacts/fire-qa-opening-screen-20261015'
QUESTION_TITLE = re.compile(
    r'(?:\?|\b(?:FAQ|FAQs|frequently asked questions|questions and answers|Q&A|ask)\b'
    r'|^\s*(?:what|why|how|when|where|who|which|is|are|do|does|did|can|could|should|would|will)\b)',
    re.IGNORECASE)


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def prepare():
    saved = ROOT / 'protocol.json'
    if saved.exists():
        protocol = read(saved)
        for rel, digest in protocol['input_hashes'].items():
            assert sha(PROJECT / rel) == digest, rel
        assert sha(Path(__file__)) == protocol['implementation_sha256']
        return protocol
    # Read only public search material; do not load the source task manifest,
    # verdicts, gold labels, annotations, or the joint-error audit.
    inputs, leads, hashes = [], [], {}
    for path in sorted((SOURCE / 'runs').glob('factcheckbench-*/initial/sources.json')):
        public = read(path)
        task_id = path.parent.parent.name
        assert len(public['sources']) <= 3 and public['query'].strip()
        sources = [{key: source[key] for key in ('rank', 'title', 'url', 'snippet')}
                   for source in public['sources']]
        inputs.append({'id': task_id, 'claim': public['query'], 'sources': sources})
        hashes[str(path.relative_to(PROJECT))] = sha(path)
        for source in sources:
            if QUESTION_TITLE.search(source['title']):
                leads.append({'lead_id': f'{task_id}:S1.{source["rank"]}', 'task_id': task_id,
                              'claim': public['query'], **source})
    assert len(inputs) == 80 and len({row['id'] for row in inputs}) == 80
    write(ROOT / 'public-inputs.json', inputs)
    write(ROOT / 'question-title-leads.json', leads)
    protocol = {'version': 'fire-qa-opening-coverage-v1', 'tasks': len(inputs),
        'title_rule': QUESTION_TITLE.pattern,
        'review_fields': ['question-title lead', 'claim', 'title', 'snippet'],
        'statuses': {'candidate': 'The title targets a relevant object/relation, and its snippet leaves an explicit missing answer or qualifier.',
                     'snippet_resolves': 'The snippet already gives a directly relevant answer; opening is not motivated by snippet truncation.',
                     'relation_or_object_mismatch': 'The title concerns a different object or relation, or only a broader neighboring topic.',
                     'claim_scope_unresolved': 'The claim lacks the comparison/scope needed to define which page answer would resolve it.'},
        'selection': 'Review every title lead, retain all candidate leads, then select the lowest original rank per task. No factual verdicts or model confidence.',
        'completion': 'Every title lead must receive exactly one status, reason and literal public-input quote.',
        'coverage_floor': {'minimum_candidate_tasks': 12, 'minimum_domains': 6,
                           'interpretation': 'Pragmatic lower bound for a small mixed-case diagnostic, not a power calculation or publication requirement.'},
        'read_gate': 'Only if coverage floor passes: freeze cohort, attempt one page per candidate task, preserve failed reads; require at least 80% usable bodies before a generation experiment.',
        'limitations': ['Analyst has seen earlier development outcomes; public-only inputs are not independent blinding.',
                       'Author scope judgments and title heuristics are not validated semantic annotations.',
                       'A page candidate does not imply a task needs new evidence or that its body contains an answer.',
                       'No held-out sample, benchmark verdict or new EGAB intervention is produced.'],
        'implementation_sha256': sha(Path(__file__)), 'input_hashes': hashes,
        'public_inputs_sha256': sha(ROOT / 'public-inputs.json'),
        'title_leads_sha256': sha(ROOT / 'question-title-leads.json')}
    write(saved, protocol)
    return protocol


def analyze(protocol):
    assert sha(ROOT / 'public-inputs.json') == protocol['public_inputs_sha256']
    assert sha(ROOT / 'question-title-leads.json') == protocol['title_leads_sha256']
    leads = read(ROOT / 'question-title-leads.json')
    review = read(ROOT / 'review-decisions.json')
    decisions = {row['lead_id']: row for row in review['decisions']}
    assert len(decisions) == len(review['decisions']) == len(leads)
    assert set(decisions) == {lead['lead_id'] for lead in leads}
    records, selected = [], {}
    for lead in leads:
        decision = decisions[lead['lead_id']]
        assert set(decision) == {'lead_id', 'status', 'quote_field', 'quote', 'reason'}
        assert decision['status'] in protocol['statuses'] and decision['reason'].strip()
        assert decision['quote_field'] in ('claim', 'title', 'snippet')
        assert decision['quote'].strip() and decision['quote'] in lead[decision['quote_field']]
        record = {**lead, 'review': decision}
        records.append(record)
        if decision['status'] == 'candidate':
            previous = selected.get(lead['task_id'])
            if previous is None or lead['rank'] < previous['rank']:
                selected[lead['task_id']] = record
    domains = Counter(urlsplit(row['url']).hostname for row in selected.values())
    floor = protocol['coverage_floor']
    passes = len(selected) >= floor['minimum_candidate_tasks'] and len(domains) >= floor['minimum_domains']
    write(ROOT / 'reviewed-leads.json', records)
    write(ROOT / 'candidate-cohort.json', list(selected.values()))
    summary = {'tasks_screened': protocol['tasks'], 'initial_sources_screened': sum(len(r['sources']) for r in read(ROOT / 'public-inputs.json')),
        'question_title_leads': len(leads), 'tasks_with_title_leads': len({r['task_id'] for r in leads}),
        'lead_status_counts': dict(Counter(row['status'] for row in decisions.values())),
        'candidate_leads': sum(row['status'] == 'candidate' for row in decisions.values()),
        'candidate_tasks': len(selected), 'candidate_task_fraction': len(selected) / protocol['tasks'],
        'candidate_domains': dict(domains), 'coverage_floor': floor, 'coverage_passes': passes,
        'decision': 'Freeze candidate cohort before page reads.' if passes else 'Stop before page reads and generation: coverage below the fixed exploratory floor.',
        'new_model_calls': 0, 'new_web_reads': 0, 'new_searches': 0,
        'limitation': 'Public-field author review of exposed development tasks; this does not measure accuracy, answer sufficiency or generalization.'}
    write(ROOT / 'summary.json', summary)
    paths = [ROOT / name for name in ['protocol.json', 'review-decisions.json', 'reviewed-leads.json', 'candidate-cohort.json', 'summary.json']]
    write(ROOT / 'provenance.json', {'artifact_sha256': {p.name: sha(p) for p in paths},
          'checks': ['All 80 source tasks included', 'Every title lead reviewed exactly once',
                     'All review quotes match public input fields', 'Lowest source rank determines one candidate page per task',
                     'No benchmark labels or verdict records loaded by the screen']})
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--analyze', action='store_true')
    args = parser.parse_args()
    protocol = prepare()
    if args.analyze:
        analyze(protocol)
    else:
        print(json.dumps({'protocol_saved': True, 'tasks': protocol['tasks'],
                          'leads': len(read(ROOT / 'question-title-leads.json'))}))
