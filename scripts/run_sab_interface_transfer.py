#!/usr/bin/env python3
"""A fresh CFT probe with source corrections shared by both evidence arms."""
import argparse
import json
import math
import re

import tiktoken

import run_sab_interface_native_pilot as native

sab = native.sab
OUT = sab.ROOT / 'execution/interface-transfer-pilot'
SOURCE = OUT / 'sources/cft-0.14.0-selected.json'
ARMS = ['original', 'corrected_docs', 'objects']
SELECTED = ['biopsykit.io.load_pandas_dict_excel',
            'biopsykit.protocols.CFT.__init__',
            'biopsykit.protocols.CFT.baseline_hr',
            'biopsykit.protocols.CFT.onset',
            'biopsykit.protocols.CFT.compute_cft_parameter']
ENCODING = tiktoken.get_encoding('cl100k_base')
HEADER = ('Public BioPsyKit 0.14.0 definitions, https://pypi.org/project/biopsykit/0.14.0/ .\n'
          'Selected public interfaces: ' + ', '.join(SELECTED) + '.\n')
ERRATA = """Source verification notes, identical in both evidence conditions:
- CFT.onset returns onset_hr_percent. Its docstring list instead calls it
  onset_hr_brady_percent. The actual value is (1 - onset_hr / baseline_hr) * 100:
  a percent decrease relative to baseline, not an absolute heart rate or fraction.
- load_pandas_dict_excel(timezone=None) leaves a DatetimeIndex unlocalized;
  the docstring's claimed default Europe/Berlin is not applied by the implementation.
These are public interface definitions, not participant-specific expected values.
"""
OBJECTS = """Input/output object contracts:
- load_pandas_dict_excel loads a workbook into a dictionary of DataFrames keyed
  by sheet names, not a single DataFrame. Its default index_col is 'time'.
  A selected sheet has the time values in its DatetimeIndex and a numeric heart-rate
  column. Select the requested sheet from the returned dictionary.
- CFT is a class exported by biopsykit.protocols. Its constructor accepts an
  optional structure dictionary mapping protocol phase names to durations in seconds.
  The documented default is Baseline=60 seconds, CFT=120 seconds, Recovery=60 seconds.
- CFT.baseline_hr consumes the heart-rate DataFrame covering the recording and
  returns a numeric scalar, rather than a DataFrame or feature dictionary.
- CFT.onset consumes that DataFrame and returns a dictionary. Its values include
  onset timestamps, elapsed seconds, sample positions and heart rates: they are
  different quantities. onset_hr is a scalar heart rate in bpm; onset_hr_percent
  is a scalar percent relative to baseline. Neither is the timestamp named onset.
- CFT.compute_cft_parameter returns a one-row DataFrame by default, with feature
  names as columns. With return_dict=True it returns a feature dictionary, including
  baseline_hr, onset_hr and onset_hr_percent. Preserve the requested scalar JSON
  values rather than serializing the whole DataFrame or timestamp objects.
"""


def packets():
    source = sab.read(SOURCE)
    docs = HEADER + '\nComplete public docstrings:\n\n' + '\n\n'.join(
        name + source[name]['signature'] + '\n' + source[name]['doc'] for name in SELECTED)
    texts = {'original': '', 'corrected_docs': docs + '\n\n' + ERRATA,
             'objects': HEADER + '\n' + OBJECTS + '\n' + ERRATA}
    for arm, text in texts.items():
        assert len(ENCODING.encode(text)) <= 3000
        path = OUT / ('evidence-' + arm + '.txt')
        if path.exists():
            assert path.read_text() == text, 'evidence changed'
        else:
            path.write_text(text)
    return {arm: {37: text} for arm, text in texts.items()}


def evaluate(row, stage):
    if not (stage / row['output_fname']).exists():
        return {'official_success': False, 'numeric_audit': {'passed': False}}
    result = sab.grade(row, stage)
    try:
        pred = sab.read(stage / row['output_fname'])
        gold = sab.read(sab.BENCHMARK / 'eval_programs/gold_results/biopsykit_cft_gold_results.json')
        matches = [k for k in gold if k in pred and isinstance(pred[k], (int, float))
                   and not isinstance(pred[k], bool) and math.isfinite(pred[k])
                   and math.isclose(pred[k], gold[k])]
        result['numeric_audit'] = {'entries': len(gold), 'finite_matches': len(matches),
                                   'passed': len(matches) == len(gold) == 3,
                                   'note': 'Retrospective finite numeric audit only; no evaluator or gold feedback.'}
    except (ValueError, KeyError, TypeError, OSError) as exc:
        result['numeric_audit'] = {'passed': False, 'error': str(exc)[:500]}
    return result


def protocol_extra():
    rows = sab.read(sab.ROOT / 'primary/sab-verified-all.json')
    original = next(r for r in rows if r['instance_id'] == 37)['dataset_preview']
    return {'experiment': 'Fresh CFT transfer probe controlling public-doc corrections',
            'evidence_source_sha256': sab.checksum(SOURCE),
            'evidence_token_ceiling': 3000, 'evidence_tokenizer': 'cl100k_base (length proxy)',
            'evidence_tokens': {a: len(ENCODING.encode((OUT / ('evidence-' + a + '.txt')).read_text())) for a in ARMS},
            'shared_source_corrections': ERRATA,
            'input_preview_correction': {'original': original,
                'reason': 'Official preview incorrectly contains EEG sensor columns. All arms receive the actual public MIST3 workbook rows.',
                'source': 'schema/schema.json'},
            'schema_controls': {},
            'evaluation': 'Unmodified official three-value scorer and retrospective finite three-value audit. Scoring assets never enter generation containers or model feedback.',
            'exclusions': {'44': 'Unmodified reference fails with ns timestamps interpreted as us inside the library; zero model calls.',
                           '90': 'Metadata-only fallback candidate; no data download or model calls. Not an evaluated task.'},
            'primary_question': 'Do compact object contracts reduce repairs beyond complete versioned documentation when both receive identical source-correction notes?',
            'limits': ['One new task, two draws per arm, no significance claim.',
                       'Manual API selection and source review, with common corrections shared by evidence arms.',
                       'Different actual evidence lengths; same ceiling and native repair budget.',
                       'Shared corrected input preview and frozen environment mean this is not an exact paper reproduction.',
                       'Packet covers types, units, return fields and public defaults jointly.'],
            'decision_rule': 'If corrected documentation matches contracts in calls and correctness, do not claim a transferable efficiency advantage. No outcome-based reruns or prompt edits.'}


def audit():
    protocol = sab.read(OUT / 'protocol.json')
    assert sab.checksum(sab.UPSTREAM / 'agent.py') == protocol['agent_sha256']
    summary = sab.read(OUT / 'summary.json'); rows = summary['rows']
    assert len(rows) == len({(r['instance_id'], r['repeat'], r['arm']) for r in rows}) == 6
    first = {}; truncated = []; outputs = []
    for row in rows:
        job = OUT / 'jobs/37' / str(row['repeat']) / row['arm']
        assert 'agent_error' not in row
        responses = sorted((job / 'calls').glob('*/response.json'))
        assert len(responses) == row['calls']
        assert row['tokens'] == sum(sab.read(p)['usage']['total_tokens'] for p in responses)
        first[row['repeat'], row['arm']] = sab.read(job / 'calls/01/request.json')
        for path in responses:
            res = sab.read(path); req = sab.read(path.parent / 'request.json')
            text = '\n'.join(m['content'] for m in req['messages'])
            assert not any(s in text for s in ['benchmark/eval_programs', 'gold_results/', 'gold_programs/'])
            assert 'TP9,AF7' not in text and 'time,Heart_Rate' in text
            assert res['choices'][0]['finish_reason'] in ['stop', 'length']
            if res['choices'][0]['finish_reason'] == 'length':
                truncated.append({'repeat': row['repeat'], 'arm': row['arm'], 'call': int(path.parent.name)})
            stage = job / 'attempts' / path.parent.name
            if (stage / 'program.py').exists():
                match = re.search(r'```python(.*?)```', res['choices'][0]['message']['content'], re.DOTALL)
                assert (stage / 'program.py').read_text() == (match.group(1).strip() if match else 'ERROR')
        if row['execution_success']:
            pred = sab.read(job / 'pred_results/cft_pred_results.json')
            gold = sab.read(sab.BENCHMARK / 'eval_programs/gold_results/biopsykit_cft_gold_results.json')
            good = all(k in pred and isinstance(pred[k], (int, float))
                       and not isinstance(pred[k], bool) and math.isfinite(pred[k])
                       and math.isclose(pred[k], v) for k, v in gold.items())
            assert good == row['numeric_audit']['passed']
            outputs.append({'arm': row['arm'], 'repeat': row['repeat'],
                            'official_success': row['official_success'],
                            'all_three_finite_values_match': good})
    for rep in range(2):
        original = first[rep, 'original']
        for arm in ARMS[1:]:
            clone = json.loads(json.dumps(first[rep, arm]))
            packet = protocol['evidence'][arm]['37']
            assert sum(m['content'].count(packet) for m in clone['messages']) == 1
            assert ERRATA in packet
            for m in clone['messages']:
                m['content'] = m['content'].replace('\n\n' + packet, '', 1)
            assert clone == original
    result = {'passed': True, 'trajectories': 6, 'calls': sum(r['calls'] for r in rows),
              'tokens': sum(r['tokens'] for r in rows), 'length_limited_responses': truncated,
              'paired_initial_requests_checked': 4, 'executable_outputs': outputs}
    sab.write(OUT / 'validation.json', result)
    print(json.dumps(result), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['prepare', 'infer', 'summarize'])
    args = parser.parse_args()
    native.OUT, native.IDS, native.REPEATS = OUT, [37], 2
    if args.mode == 'summarize':
        native.summarize(); audit()
    else:
        schema = sab.read(OUT / 'schema/schema.json')
        preview = ('[START Preview of mist_hr/hr_sample_mist.xlsx, sheet "MIST3"]\n' +
                   schema['raw_first_rows_csv'] + '[END Preview]\n')
        native.infer(condition_evidence=packets(), qualification_path=OUT / 'qualification.json',
                     protocol_extra=protocol_extra(), freeze_only=args.mode == 'prepare',
                     evaluate_attempt=evaluate, task_overrides={37: {'dataset_preview': preview}})
        if args.mode == 'infer':
            audit()
