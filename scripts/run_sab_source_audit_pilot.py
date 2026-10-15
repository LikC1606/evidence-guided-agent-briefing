#!/usr/bin/env python3
"""Public-source conflict audit plus six fresh CFT trajectories.

Generic detector uses no task values, author reference, hidden scores or known
correction constants. The already-explored task remains an exploratory probe.
"""
import argparse
import ast
import json
import math
import re

import audit_public_api_docs as checker
import run_sab_interface_transfer as transfer

sab, native = transfer.sab, transfer.native
OUT = sab.ROOT / 'execution/source-audit-pilot'
ARMS = ['raw_docs', 'docs_source', 'audited_docs']


def prepare():
    corpus = sab.read(OUT / 'public-corpus.json')
    findings = [finding for name, entry in sorted(corpus.items()) for finding in checker.audit(name, entry)]
    report = {'corpus_functions': len(corpus), 'findings': findings,
              'scope': 'Three syntactic check classes. Return-key candidates may be false positives; no semantic type or scientific validity check.',
              'known_omission': 'rsp_rate input-container requirement is not detected by these rules.'}
    path = OUT / 'source-audit.json'
    if path.exists():
        assert sab.read(path) == report
    else:
        sab.write(path, report)
    packets = {}
    for arm in ARMS:
        docs = []
        for name in transfer.SELECTED:
            entry = corpus[name]
            detected = [f for f in findings if f['function'] == name]
            doc = checker.corrected_doc(entry, detected) if arm == 'audited_docs' else entry['doc']
            text = name + entry['signature'] + '\n' + doc
            if arm == 'docs_source':
                text += '\nPublic implementation (docstring removed):\n```python\n' + checker.implementation(entry) + '\n```'
            docs.append(text)
        packet = transfer.HEADER + '\nPublic API evidence:\n\n' + '\n\n'.join(docs)
        assert len(transfer.ENCODING.encode(packet)) <= 6000
        path = OUT / ('evidence-' + arm + '.txt')
        if path.exists():
            assert path.read_text() == packet
        else:
            path.write_text(packet)
        packets[arm] = {37: packet}
    return packets


def protocol_extra():
    report = sab.read(OUT / 'source-audit.json')
    return {'experiment': 'Automatic syntactic documentation/source conflict audit',
            'corpus_sha256': sab.checksum(OUT / 'public-corpus.json'),
            'checker_sha256': sab.checksum(sab.PROJECT / 'scripts/audit_public_api_docs.py'),
            'evidence_tokens': {a: len(transfer.ENCODING.encode((OUT / ('evidence-' + a + '.txt')).read_text())) for a in ARMS},
            'evidence_token_ceiling': 6000, 'evidence_tokenizer': 'cl100k_base (length proxy)',
            'audit_cost': 'Zero model calls; deterministic AST/doc inspection. API selection and one-time detector engineering remain manual and unpriced.',
            'audit_findings': report,
            'schema_controls': {}, 'exclusions': {},
            'input_preview_correction': 'Same actual public workbook preview as CFT transfer pilot, shared in all arms.',
            'primary_question': 'Can automatic literal doc/source checks reduce CFT field errors compared with raw docs, and do they outperform direct source access?',
            'limits': ['One already-explored task; two new draws per arm; no significance or generalization claim.',
                       'Detector designed with known examples. Other functions are a coverage scan, not an independent benchmark.',
                       'Return-key similarity only proposes corrections; scientific meaning is not guaranteed.',
                       'Manual function selection shared in all arms; no gold-derived corrections or participant values.',
                       'Different actual evidence lengths under a common ceiling; not equal total token budget.',
                       'Source baseline is source in the prompt, not adaptive browsing.',
                       'Three literal checks miss container semantics and many scientific definition conflicts.'],
            'decision_rule': 'If raw docs already work or direct source matches audited docs, do not claim a proven new task-success method. Report detection coverage and costs regardless of outcomes.'}


def validate():
    protocol = sab.read(OUT / 'protocol.json')
    assert sab.checksum(sab.UPSTREAM / 'agent.py') == protocol['agent_sha256']
    assert sab.checksum(sab.PROJECT / 'scripts/audit_public_api_docs.py') == protocol['checker_sha256']
    rows = sab.read(OUT / 'summary.json')['rows']
    assert len(rows) == len({(r['repeat'], r['arm']) for r in rows}) == 6
    first = {}; outputs = []; truncated = []; errors = []
    gold = sab.read(sab.BENCHMARK / 'eval_programs/gold_results/biopsykit_cft_gold_results.json')
    for row in rows:
        assert 'agent_error' not in row
        job = OUT / 'jobs/37' / str(row['repeat']) / row['arm']
        paths = sorted((job / 'calls').glob('*/response.json'))
        assert len(paths) == row['calls']
        assert row['tokens'] == sum(sab.read(p)['usage']['total_tokens'] for p in paths)
        first[row['repeat'], row['arm']] = sab.read(job / 'calls/01/request.json')
        for path in paths:
            res = sab.read(path); request = sab.read(path.parent / 'request.json')
            text = '\n'.join(m['content'] for m in request['messages'])
            assert not any(p in text for p in ['gold_programs/', 'gold_results/', 'benchmark/eval_programs'])
            reason = res['choices'][0]['finish_reason']; assert reason in ['stop', 'length']
            if reason == 'length':
                truncated.append([row['repeat'], row['arm'], int(path.parent.name)])
            stage = job / 'attempts' / path.parent.name
            if (stage / 'program.py').exists():
                match = re.search(r'```python(.*?)```', res['choices'][0]['message']['content'], re.DOTALL)
                assert (stage / 'program.py').read_text() == (match.group(1).strip() if match else 'ERROR')
        for path in sorted((job / 'execution').glob('*/stderr.txt')):
            lines = [l for l in path.read_text().splitlines() if re.match(r'\w*Error:', l)]
            if lines:
                errors.append({'arm': row['arm'], 'repeat': row['repeat'], 'call': int(path.parent.name), 'error': lines[-1][:500]})
        if row['execution_success']:
            pred = sab.read(job / 'pred_results/cft_pred_results.json')
            good = all(k in pred and isinstance(pred[k], (int, float)) and not isinstance(pred[k], bool)
                       and math.isfinite(pred[k]) and math.isclose(pred[k], value) for k, value in gold.items())
            assert good == row['numeric_audit']['passed']
            outputs.append({'arm': row['arm'], 'repeat': row['repeat'], 'all_three_finite_values_match': good})
    for rep in range(2):
        base = None
        for arm in ARMS:
            clone = json.loads(json.dumps(first[rep, arm])); packet = protocol['evidence'][arm]['37']
            assert sum(m['content'].count(packet) for m in clone['messages']) == 1
            for m in clone['messages']:
                m['content'] = m['content'].replace('\n\n' + packet, '', 1)
            if base is None:
                base = clone
            assert clone == base
    result = {'passed': True, 'trajectories': 6, 'calls': sum(r['calls'] for r in rows),
              'tokens': sum(r['tokens'] for r in rows), 'length_limited_responses': truncated,
              'numeric_checks': outputs, 'errors': errors}
    sab.write(OUT / 'validation.json', result)
    print(json.dumps(result), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['prepare', 'infer', 'summarize'])
    args = parser.parse_args()
    native.OUT, native.IDS, native.REPEATS = OUT, [37], 2
    if args.mode == 'summarize':
        native.summarize(); validate()
    else:
        schema = sab.read(transfer.OUT / 'schema/schema.json')
        preview = ('[START Preview of mist_hr/hr_sample_mist.xlsx, sheet "MIST3"]\n'
                   + schema['raw_first_rows_csv'] + '[END Preview]\n')
        native.infer(condition_evidence=prepare(), qualification_path=transfer.OUT / 'qualification.json',
                     protocol_extra=protocol_extra(), freeze_only=args.mode == 'prepare',
                     evaluate_attempt=transfer.evaluate, task_overrides={37: {'dataset_preview': preview}})
        if args.mode == 'infer':
            validate()
