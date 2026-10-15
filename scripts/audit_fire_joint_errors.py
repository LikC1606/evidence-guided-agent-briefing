"""Source-grounded author review of all nine cached three-arm joint errors.

This outcome-selected audit does not change labels, construct same-task priors,
or measure the accuracy of any intervention. No model inference is performed.
"""
from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
ROOT = PROJECT / 'artifacts/fire-joint-error-review-20261015'
ACQUISITION = PROJECT / 'artifacts/fire-evidence-targeting-20261015'
STITCHED = PROJECT / 'artifacts/fire-evidence-state-policy-20261015'
ORIGINAL = PROJECT / 'artifacts/fire-pilot-20261014/upstream/datasets/factcheckbench/claim_factuality.jsonl'

REVIEWS = {
    '0029': {
        'category': 'source_annotation_conflict', 'evidence_status': 'E',
        'source': 'abacus',
        'quotes': ['Calculating devices such as the abacus date back to at least 2400 BCE and used negligible amounts of energy.'],
        'finding': 'The read reference explicitly describes negligible abacus energy use, in conflict with the direction of the original false annotation and its revision.',
        'limit': 'A single reference is not independent label adjudication; claim energy scale and context remain unspecified.',
        'action': 'Hold out from correction-target selection pending independent annotation review; more retrieval should not be optimized to force the false label.'},
    '0042': {
        'category': 'definition_or_scope_concern', 'evidence_status': 'I',
        'source': 'quasar',
        'quotes': ['Quasars occur when immense amounts of matter fall into a supermassive black hole, spiraling around it in the form of a disk before entering.'],
        'finding': 'NASA describes a quasar through accretion, not by defining it as the bright burst from two supermassive black holes merging. The claim appears to conflate related mechanisms.',
        'limit': 'This passage does not rule out mergers triggering quasar activity; the awkward original wording and intended causal scope are unresolved.',
        'action': 'Adjudicate the intended definition and causal relation before treating a false verdict as a retrieval failure.'},
    '0047': {
        'category': 'specific_fulltext_acquisition_opportunity', 'evidence_status': 'E',
        'source': 'magnetic',
        'quotes': ['So, magnetic fields do exist around supermassive black holes, but their source is the accretion disk, not the black hole itself.',
                   'But that is a tiny magnetic field compared with the magnetic fields around pulsars and magnetars. In particular, magnetars retain the strongest magnetic fields in the universe, at a thousand trillion times stronger than Earth’s field.'],
        'finding': 'A page already retrieved in both searches contains the missing comparison in its body. The snippets omit the completed pulsar/magnetar comparison and intrinsic-versus-disk distinction.',
        'limit': 'The quantitative example concerns M87 and magnetars/pulsars; it does not establish a universal ordering for every neutron star and black-hole environment.',
        'action': 'A diagnostic can test opening the already retrieved expert Q&A to recover its answer, with scope retained; this audit does not show that an agent would choose or use it correctly.'},
    '0099': {
        'category': 'underspecified_claim_scope', 'evidence_status': 'I',
        'source': 'space',
        'quotes': ['These proteins seem to help protect the body during stressful conditions, like those found in space.'],
        'finding': 'The read review discusses biological processes in spaceflight. That interpretation can support a narrow reading, but does not establish a broad claim about processes in outer space.',
        'limit': 'The claim does not say whether space means astronaut biology, all space phenomena, or another scope. A general biological source cannot resolve the missing referent.',
        'action': 'Obtain the original question/response context or record ambiguity; do not add an interpretation merely to reproduce the label.'},
    '0214': {
        'category': 'attribution_evidence_gap', 'evidence_status': 'E',
        'source': 'peach_quantity',
        'quotes': ['Still, Georgia produces over 130 million pounds of peaches each year and UGA Extension provides both farmers and home gardeners a variety of information to help have the best output with the least amount of labor possible.'],
        'finding': 'UGA explicitly states the approximate production magnitude, but the read passage does not attribute it to USDA. Numeric agreement cannot resolve the attribution clause.',
        'limit': 'No read USDA report establishes or contradicts that exact claim. Failure to find an attribution is not proof it is false; undated each-year wording also creates temporal ambiguity.',
        'action': 'The discriminating observation would be a dated USDA/NASS report with state, quantity, units and year, or original citation context. Do not inject a guessed year.'},
    '0217': {
        'category': 'annotation_semantic_concern', 'evidence_status': 'I',
        'source': None, 'quotes': [],
        'finding': 'The original revision changes a major producer to one of the major producers while retaining the nineteenth-century claim. These formulations do not supply a clear truth-changing correction.',
        'limit': 'The history sources were not successfully read, and major/since require historical evidence. No factual relabeling is supported by this audit.',
        'action': 'Review annotation rationale and intended historical scope before designing corrective evidence.'},
    '0388': {
        'category': 'definition_or_scope_concern', 'evidence_status': 'I',
        'source': 'bpe_repository',
        'quotes': ['4. Applying the merge rules learned in order on those splits'],
        'finding': 'The author-maintained Hugging Face course describes ordered BPE tokenization rules, rather than a randomized encryption procedure. Ordinary BPE does not directly justify the claim as written.',
        'limit': 'This does not exclude a custom stochastic tokenizer or BPE-based cipher in omitted original context. Determinism is inferred for the described fixed-rule algorithm, not asserted for all variants.',
        'action': 'Recover the intended algorithm/context or adjudicate the encoding/encryption distinction before chasing a true benchmark answer.'},
    '0406': {
        'category': 'appointment_attribution_unverified', 'evidence_status': '?',
        'source': None, 'quotes': [],
        'finding': 'Cached snippets describe appointment by a House resolution or MPs after Commission nomination, whereas the claim attributes appointment to the Speaker. Full-text verification did not succeed.',
        'limit': 'The official FAQ returned 403 and the secondary source could not be read. Search snippets remain leads; this is not a verified label error.',
        'action': 'Read the applicable House standing order or appointment resolution before settling which actor appoints, nominates or manages the process.'},
    '0547': {
        'category': 'responsibility_scope_ambiguity', 'evidence_status': 'I',
        'source': 'recruiter',
        'quotes': ['The hiring manager makes the final decision on who gets hired, while the recruiter manages the process, laying the foundation for hiring the right people.',
                   'When talking about responsibility in hiring, we actually refer to the outcome (the person who gets hired), not the entire process (the journey up to the point when they get hired).'],
        'finding': 'The read source distinguishes managing a process from making the final decision. It does not support replacing the former with the latter to determine the label.',
        'limit': 'Entire, responsibility, and variation across recruiter roles leave scope ambiguity. The original false annotation repeats the claim unchanged in revised_claim.',
        'action': 'Adjudicate management versus exclusive decision authority and the scope of entire before prescribing new retrieval.'},
}


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def main():
    original = {r['claim']: r for r in map(json.loads, ORIGINAL.read_text().splitlines())}
    joint = [r for r in read(STITCHED / 'per-task.json') if not any(r['correct'].values())]
    assert {r['id'].rsplit('-', 1)[1] for r in joint} == set(REVIEWS) and len(joint) == 9
    sources, hashes = {}, {}
    for path in sorted((ROOT / 'sources').glob('*/read.json')):
        row = read(path)
        hashes[str(path.relative_to(PROJECT))] = sha(path)
        payload = row.get('payload', {})
        sources[path.parent.name] = {'status': row['status'], 'path': str(path.relative_to(PROJECT)),
            'requested_url': row['requested_url'], 'resolved_url': payload.get('resolved_url'),
            'title': payload.get('title'), 'extracted_chars': payload.get('extracted_chars', 0),
            'error_type': row.get('error_type'), 'body': payload.get('_body', '')}
    records = []
    for task in joint:
        review = REVIEWS[task['id'].rsplit('-', 1)[1]]
        record = {'id': task['id'], 'claim': task['claim'], 'original_annotation': original[task['claim']],
            'three_arm_correctness': task['correct'],
            **{key: value for key, value in review.items() if key not in ('source', 'quotes')},
            'fulltext_evidence': [], 'cached_materials': []}
        if review['source']:
            source = sources[review['source']]
            assert source['status'] == 'read' and source['body']
            for quote in review['quotes']:
                offset = source['body'].find(quote)
                assert offset >= 0, (task['id'], quote)
                record['fulltext_evidence'].append({'read_path': source['path'],
                    'citation_url': source['resolved_url'], 'quote': quote,
                    'body_character_start': offset, 'body_character_end': offset + len(quote),
                    'interpretation_status': review['evidence_status']})
        for arm in ('initial_only', 'generic_search', 'targeted_search'):
            folder = ACQUISITION / 'runs' / task['id'] / arm
            path = folder / 'material.json'
            material = read(path)
            hashes[str(path.relative_to(PROJECT))] = sha(path)
            record['cached_materials'].append({'arm': arm, 'path': str(path.relative_to(PROJECT)),
                                              'searches': material['searches']})
        records.append(record)
    status = Counter(s['status'] for s in sources.values())
    opportunity = [r['id'] for r in records if r['category'] == 'specific_fulltext_acquisition_opportunity']
    write(ROOT / 'review.json', {'reviewer': 'Codex author/model review, not independent human adjudication',
        'selection': 'All nine tasks on which all three cached arms disagree with the original benchmark label',
        'evidence_codes': {'E': 'Read body directly supports the narrow finding',
                           'I': 'Explicit interpretation of read evidence or original annotation; no new factual finding',
                           '?': 'Full-text verification incomplete; snippet leads only'},
        'records': records})
    write(ROOT / 'source-catalog.json', {'sources': {key: {k: v for k, v in value.items() if k != 'body'}
          for key, value in sources.items()},
          'allowed_citation_urls': sorted({s['resolved_url'] for s in sources.values() if s['status'] == 'read'})})
    report = {'joint_errors_reviewed': len(records), 'public_pages_attempted': len(sources),
        'public_pages_read': status['read'], 'public_pages_unread': status['unread'],
        'categories': dict(Counter(r['category'] for r in records)),
        'evidence_status_counts': dict(Counter(r['evidence_status'] for r in records)),
        'concrete_fulltext_acquisition_candidates': opportunity,
        'candidate_boundary': 'One source-body recovery opportunity, not one guaranteed correction; remaining cases have annotation, scope, attribution or unread-source issues.',
        'new_model_calls': 0, 'new_search_queries': 0, 'new_benchmark_evaluations': 0,
        'labels_changed': 0, 'scores_recalculated_with_new_labels': False,
        'decision': 'Do not use all nine errors as correction targets. Preserve the full-text Q&A opportunity, and require source/annotation adjudication for the remaining disagreements.',
        'next_experiment_constraint': 'If testing source opening, select all eligible retrieved Q&A pages by public text before verdicts, include previously correct controls, and charge reads; do not select only the observed magnetic-field error.',
        'limitations': ['Outcome-selected nine-case audit, not an error-rate estimate or generalization test.',
                       'Single author/model review; no independent label correction.',
                       'Seven readable pages are not seven independently confirmed labels.',
                       'Original revised_claim and benchmark labels are reviewer-only, never same-task prior construction inputs.',
                       'No EGAB intervention or accuracy improvement has been demonstrated.']}
    write(ROOT / 'summary.json', report)
    for path in [Path(__file__), PROJECT / 'scripts/read_fire_joint_error_sources.py',
                 ROOT / 'need-map.md', STITCHED / 'per-task.json', ORIGINAL]:
        hashes[str(path.relative_to(PROJECT))] = sha(path)
    write(ROOT / 'provenance.json', {'input_and_code_sha256': hashes,
        'output_sha256': {p.name: sha(p) for p in [ROOT / 'review.json', ROOT / 'source-catalog.json', ROOT / 'summary.json']},
        'checks': ['All and only nine joint errors retained', 'Every full-text quote located exactly with character offsets',
                   'Failed reads retained', 'Original annotations included unchanged', 'No historical experiment files edited']})
    print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    main()
