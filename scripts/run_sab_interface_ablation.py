#!/usr/bin/env python3
"""Frozen RRV evidence ablation with automatic public-doc retrieval.

No new controller or evaluator: reuse the previous isolated native pilot.
The retrieval query uses only the visible task and original domain knowledge.
"""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re
import time

import tiktoken

import run_sab_interface_native_pilot as native

sab = native.sab
PREVIOUS = sab.ROOT / 'execution/interface-native-pilot'
OUT = sab.ROOT / 'execution/interface-ablation'
CORPUS = OUT / 'public-rsp-docs.json'
ARMS = ['original', 'signatures', 'objects', 'combined', 'retrieval', 'matched_docs']
BUDGET = 3000
RETRIEVAL_BUDGET = 1200
ENCODING = tiktoken.get_encoding('cl100k_base')
SELECTED = ['rsp_clean', 'rsp_peaks', 'rsp_rate', 'rsp_rrv']
SOURCE = ('Public NeuroKit2 0.2.10 interfaces, '
          'https://github.com/neuropsychology/NeuroKit/tree/0.2.10/neurokit2/rsp .\n')
OBJECTS = """Input/output object facts, verified against this version's public definitions:
- rsp_clean takes a raw respiration channel and returns a cleaned continuous vector.
- rsp_peaks takes that cleaned vector. Its return order is (peak_signal, info).
  peak_signal is a DataFrame of full-length zero/one markers; info is a dictionary
  of event sample indices and sampling rate. The return statement and example
  establish this order; the Returns prose lists info first.
- info['RSP_Peaks'] denotes exhalation onsets; info['RSP_Troughs'] denotes
  inhalation onsets. Event sample indices, zero/one markers, and continuous
  signals are different representations and are not interchangeable.
- rsp_rate consumes a cleaned respiration signal. Its troughs input can be the
  info dictionary from rsp_peaks: the default method reads its RSP_Troughs key.
  Its output is a continuous instantaneous respiratory-rate vector.
- rsp_rrv consumes respiratory rate and the inhalation information dictionary
  under RSP_Troughs. Its output is already a one-row DataFrame of RRV_ metrics.
- Sampling rate is in Hz (samples per second); the value must describe the
  acquisition of the signal whose event indices are used.
"""


def terms(text):
    words = re.findall(r'[a-z][a-z0-9_]*', text.lower())
    return [part for word in words for part in ([word] + word.split('_')
            if '_' in word else [word])]


def retrieve(corpus, query):
    started = time.monotonic()
    chunks = []
    # Fixed overlapping raw-document windows; no hand-selected Returns sections.
    for name, entry in sorted(corpus.items()):
        tokens = ENCODING.encode(entry['doc'])
        for start in range(0, len(tokens), 160):
            body = ENCODING.decode(tokens[start:start + 192])
            text = name + entry['signature'] + '\n' + body
            chunks.append({'name': name, 'start_token': start, 'text': text,
                           'counts': Counter(terms(text))})
    df = Counter(term for c in chunks for term in c['counts'])
    average = sum(sum(c['counts'].values()) for c in chunks) / len(chunks)
    q = sorted(set(terms(query)))
    for c in chunks:
        length = sum(c['counts'].values())
        score = 0.0
        for term in q:
            tf = c['counts'][term]
            if tf:
                idf = math.log(1 + (len(chunks) - df[term] + .5) / (df[term] + .5))
                score += idf * tf * 2.5 / (tf + 1.5 * (.25 + .75 * length / average))
        c['score'] = score
    ranked = sorted(chunks, key=lambda c: (-c['score'], c['name'], c['start_token']))
    packet = SOURCE + 'Automatically retrieved raw documentation excerpts:\n'
    selected = []; counts = Counter()
    for c in ranked:
        if c['score'] <= 0 or counts[c['name']] >= 2:
            continue
        addition = '\n[' + c['name'] + ']\n' + c['text'] + '\n'
        if len(ENCODING.encode(packet + addition)) > RETRIEVAL_BUDGET:
            continue
        packet += addition; counts[c['name']] += 1
        selected.append({k: c[k] for k in ['name', 'start_token', 'score']})
    return packet, {'query': query, 'corpus_functions': len(corpus),
                    'chunks': len(chunks), 'selected': selected,
                    'evidence_tokens': len(ENCODING.encode(packet)),
                    'seconds': time.monotonic() - started,
                    'algorithm': 'BM25 k1=1.5 b=.75; 192-token windows, stride 160; max two chunks/function; 1200-token total ceiling.'}


def prepare():
    corpus = sab.read(CORPUS)
    public = sab.read(PREVIOUS / 'sources/neurokit-0.2.10-rsp.json')
    assert len(corpus) == 18
    for name in SELECTED:
        assert corpus[name]['signature'] == public[name]['signature']
        assert corpus[name]['doc'] == public[name]['doc']
    row = next(r for r in sab.read(sab.ROOT / 'primary/sab-verified-all.json')
               if r['instance_id'] == 35)
    query = row['task_inst'] + '\n' + row['domain_knowledge']
    retrieved, retrieval = retrieve(corpus, query)
    signatures = 'Function signatures only:\n' + '\n'.join(
        name + corpus[name]['signature'] for name in SELECTED) + '\n'
    matched_docs = SOURCE + 'Complete unedited docstrings for the same four selected APIs:\n\n' + '\n\n'.join(
        name + corpus[name]['signature'] + '\n' + corpus[name]['doc'] for name in SELECTED)
    packets = {'original': '', 'signatures': SOURCE + signatures,
               'objects': SOURCE + OBJECTS,
               'combined': SOURCE + signatures + '\n' + OBJECTS,
               'retrieval': retrieved, 'matched_docs': matched_docs}
    for arm, packet in packets.items():
        assert len(ENCODING.encode(packet)) <= BUDGET
        path = OUT / ('evidence-' + arm + '.txt')
        if path.exists():
            assert path.read_text() == packet, 'evidence changed: ' + arm
        else:
            path.write_text(packet)
    saved = OUT / 'retrieval.json'
    if not saved.exists():
        sab.write(saved, retrieval)
    else:
        previous = sab.read(saved)
        assert {k: v for k, v in previous.items() if k != 'seconds'} == {
            k: v for k, v in retrieval.items() if k != 'seconds'}
    return {arm: {35: packet} for arm, packet in packets.items()}


def configure():
    native.OUT, native.IDS, native.REPEATS = OUT, [35], 2


def extra_protocol():
    return {'experiment': 'Exploratory RRV interface components and task-query documentation retrieval',
            'evidence_token_ceiling': BUDGET, 'evidence_tokenizer': 'cl100k_base (budget proxy, not service tokenizer)',
            'corpus_sha256': sab.checksum(CORPUS),
            'evidence_tokens': {arm: len(ENCODING.encode((OUT / ('evidence-' + arm + '.txt')).read_text())) for arm in ARMS},
            'retrieval': sab.read(OUT / 'retrieval.json'),
            'primary_question': 'Does object representation evidence outperform signatures alone, and does it add value beyond automatic raw-document retrieval?',
            'manual_selection': 'The same four functions are manually selected for signatures, objects, combined and matched_docs. Retrieval searches all 18 public rsp functions without benchmark outputs.',
            'comparison_budget': 'Same maximum evidence ceiling and native repair budget, not equal actual evidence tokens. Retrieval is fixed before generation, not adaptively queried after errors.',
            'qualification_reused': str(PREVIOUS / 'qualification.json'),
            'limits': ['One already-explored task; two fresh draws per arm; mechanistic diagnostic, no significance or transfer claim.',
                       'Objects arm combines input/output types, return order, representation meaning and units; does not isolate those subcomponents.',
                       'Different packet lengths and hand-selected function names confound causal attribution to representation alone.',
                       'RRV reference and generated values can differ from eight gold metrics in this environment.',
                       'BM25 static retrieval is a transparent baseline, not a strong adaptive browsing agent. matched_docs uses the same manual function selection and more actual tokens to control coverage.',
                       'All previous model samples are historical only, not pooled with these new draws.'],
            'preflight_revision': 'Before any target call, added matched_docs after observing unrelated APIs in BM25 results. Preserved initial prepare-only protocol as protocol-preflight-v0.json. No outcome-informed evidence edits.',
            'decision_rule': 'If raw retrieval or matched_docs matches combined evidence, do not claim a new evidence representation method; prioritize documented version/source quality or stop this mechanistic direction. If signatures match combined, do not claim object semantics adds value.'}


def audit():
    protocol = sab.read(OUT / 'protocol.json')
    results = [sab.read(OUT / 'jobs/35' / str(rep) / arm / 'result.json')
               for rep in range(2) for arm in ARMS]
    assert len(results) == 2 * len(ARMS)
    assert sab.checksum(sab.UPSTREAM / 'agent.py') == protocol['agent_sha256']
    first = {}; reference_checks = []; calls = 0; tokens = 0
    truncated = []; early_stops = []; error_sequences = []
    with (PREVIOUS / 'reference/35/pred_results/rrv_analysis_pred.csv').open() as f:
        import csv
        reference = list(csv.DictReader(f))
    goldkeys = sab.read(PREVIOUS / 'rrv-reference-audit.json')['columns']
    for r in results:
        job = OUT / 'jobs/35' / str(r['repeat']) / r['arm']
        assert 'agent_error' not in r
        raw = sorted((job / 'calls').glob('*/response.json'))
        assert len(raw) == r['calls']
        for f in raw:
            reason = sab.read(f)['choices'][0]['finish_reason']
            assert reason in ['stop', 'length']
            if reason == 'length':
                truncated.append({'arm': r['arm'], 'repeat': r['repeat'], 'call': int(f.parent.name)})
        assert r['tokens'] == sum(sab.read(f)['usage']['total_tokens'] for f in raw)
        first[r['repeat'], r['arm']] = sab.read(job / 'calls/01/request.json')
        for f in raw:
            request = sab.read(f.parent / 'request.json')
            text = '\n'.join(m['content'] for m in request['messages'])
            assert not any(v in text for v in ['gold_programs/', 'gold_results/', 'benchmark/eval_programs', 'rrv_analysis_gold.csv'])
            stage = job / 'attempts' / f.parent.name
            match = re.search(r'```python(.*?)```', sab.read(f)['choices'][0]['message']['content'], re.DOTALL)
            program = match.group(1).strip() if match else 'ERROR'
            if (stage / 'program.py').exists():
                assert (stage / 'program.py').read_text() == program
        if len(r['executed_calls']) < r['calls']:
            def extract(path):
                m = re.search(r'```python(.*?)```', sab.read(path)['choices'][0]['message']['content'], re.DOTALL)
                return m.group(1).strip() if m else 'ERROR'
            assert extract(raw[-1]) == extract(raw[-2])
            early_stops.append({'arm': r['arm'], 'repeat': r['repeat'], 'call': r['calls']})
        errors = []
        for path in sorted((job / 'execution').glob('*/stderr.txt')):
            lines = [line for line in path.read_text().splitlines()
                     if re.match(r'\w*Error:', line)]
            if lines:
                errors.append({'call': int(path.parent.name), 'error': lines[-1][:500]})
        error_sequences.append({'arm': r['arm'], 'repeat': r['repeat'], 'errors': errors})
        if r['execution_success']:
            with (job / 'pred_results/rrv_analysis_pred.csv').open() as f:
                pred = list(csv.DictReader(f))
            assert len(pred) == 1
            exact = all(math.isfinite(float(pred[0][k])) and float(pred[0][k]) == float(reference[0][k]) for k in goldkeys)
            comparisons = [(float(pred[0][k]), float(reference[0][k])) for k in goldkeys]
            reference_checks.append({'arm': r['arm'], 'repeat': r['repeat'],
                                     'all_20_columns_equal_reference': exact,
                                     'finite_columns': sum(math.isfinite(x) for x, y in comparisons),
                                     'exact_matches': sum(x == y for x, y in comparisons),
                                     'max_abs_difference': max(abs(x-y) for x, y in comparisons),
                                     'official_success': r['official_success'],
                                     'finite_gold_matches': r['numeric_audit']['finite_matches']})
        calls += r['calls']; tokens += r['tokens']
    for rep in range(2):
        original = first[rep, 'original']
        for arm in ARMS[1:]:
            clone = json.loads(json.dumps(first[rep, arm]))
            packet = protocol['evidence'][arm]['35']
            assert sum(m['content'].count(packet) for m in clone['messages']) == 1
            for m in clone['messages']:
                m['content'] = m['content'].replace('\n\n' + packet, '', 1)
            assert clone == original
    result = {'passed': True, 'trajectories': len(results), 'calls': calls, 'tokens': tokens,
              'paired_initial_requests_checked': 2 * (len(ARMS) - 1),
              'executable_output_reference_comparisons': reference_checks,
              'length_limited_responses': truncated,
              'unchanged_program_early_stops': early_stops,
              'error_sequences': error_sequences}
    sab.write(OUT / 'validation.json', result)
    print(json.dumps(result), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['prepare', 'infer', 'summarize'])
    args = parser.parse_args()
    configure()
    if args.mode == 'summarize':
        native.summarize(); audit()
    else:
        packets = prepare()
        native.infer(condition_evidence=packets,
                     qualification_path=PREVIOUS / 'qualification.json',
                     protocol_extra=extra_protocol(), freeze_only=args.mode == 'prepare')
        if args.mode == 'infer':
            audit()
