#!/usr/bin/env python3
"""Exploratory follow-up: remove contradictory doc text instead of appending errata.

This protocol is created after the CFT three-arm outcomes. It is not a prespecified
arm of that experiment and its samples must not be pooled with those draws.
"""
import argparse

import run_sab_interface_transfer as transfer

native, sab = transfer.native, transfer.sab
BASE = transfer.OUT
OUT = sab.ROOT / 'execution/interface-transfer-clean-docs'


def evidence():
    source = sab.read(transfer.SOURCE)
    docs = []
    for name in transfer.SELECTED:
        entry = source[name]
        text = entry['doc']
        if name.endswith('.onset'):
            assert text.count('onset_hr_brady_percent') == 1
            text = text.replace('onset_hr_brady_percent', 'onset_hr_percent')
        if name.endswith('.load_pandas_dict_excel'):
            assert text.count('Default: "Europe/Berlin"') == 1
            text = text.replace('Default: "Europe/Berlin"', 'Default: None (leave timestamps unlocalized)')
        docs.append(name + entry['signature'] + '\n' + text)
    return (transfer.HEADER + '\nComplete public docstrings with the two verified corrections applied in place:\n\n'
            + '\n\n'.join(docs) + '\n\n' + transfer.ERRATA)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['prepare', 'infer'])
    args = parser.parse_args()
    packet = evidence()
    path = OUT / 'evidence-clean_docs.txt'
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        assert path.read_text() == packet
    else:
        path.write_text(packet)
    schema = sab.read(BASE / 'schema/schema.json')
    preview = ('[START Preview of mist_hr/hr_sample_mist.xlsx, sheet "MIST3"]\n' +
               schema['raw_first_rows_csv'] + '[END Preview]\n')
    native.OUT, native.IDS, native.REPEATS = OUT, [37], 2
    extra = transfer.protocol_extra()
    extra.update({'experiment': 'Exploratory in-place corrected-document follow-up after CFT outcomes',
                  'evidence_tokens': {'clean_docs': len(transfer.ENCODING.encode(packet))},
                  'parent_protocol': str(BASE / 'protocol.json'),
                  'schema_source': str(BASE / 'schema/schema.json'),
                  'input_preview_correction': {'reason': 'Same corrected input preview as parent experiment'},
                  'followup_timing': 'Chosen after observing parent results; two new draws, not randomized with parent arms and not pooled.',
                  'document_edits': ['CFT.onset doc field onset_hr_brady_percent -> onset_hr_percent',
                                     'Excel-loader timezone default Europe/Berlin -> None'],
                  'primary_question': 'Does removing the two contradictory documentation claims explain the repair gap?',
                  'decision_rule': 'If both clean-doc draws pass immediately, do not attribute parent repair difference to compact object representation beyond document correction.'})
    native.infer(condition_evidence={'clean_docs': {37: packet}},
                 qualification_path=BASE / 'qualification.json',
                 protocol_extra=extra, freeze_only=args.mode == 'prepare',
                 evaluate_attempt=transfer.evaluate, task_overrides={37: {'dataset_preview': preview}})
    if args.mode == 'infer':
        results = sab.read(OUT / 'summary.json')['rows']
        assert len(results) == 2 and all('agent_error' not in r for r in results)
        original_request = sab.read(BASE / 'jobs/37/0/original/calls/01/request.json')
        for r in results:
            request = sab.read(OUT / 'jobs/37' / str(r['repeat']) / 'clean_docs/calls/01/request.json')
            for m in request['messages']:
                m['content'] = m['content'].replace('\n\n' + packet, '', 1)
            assert request == original_request
        sab.write(OUT / 'validation.json', {'passed': True, 'trajectories': 2,
            'initial_requests_match_parent_after_evidence_removal': True,
            'calls': sum(r['calls'] for r in results), 'tokens': sum(r['tokens'] for r in results),
            'final_correct': sum(r['official_success'] and r['numeric_audit']['passed'] for r in results),
            'finish_reasons': [reason for r in results for reason in r['finish_reasons']]})
