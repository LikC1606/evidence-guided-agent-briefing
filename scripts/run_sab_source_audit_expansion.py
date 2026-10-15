#!/usr/bin/env python3
"""Frozen, six-task expansion of the unchanged public documentation audit."""
import argparse
import csv
import json
import math
import re
import shutil
import subprocess
import time

import audit_public_api_docs as checker
import run_sab_interface_transfer as transfer

sab, native = transfer.sab, transfer.native
OUT = sab.ROOT / 'execution/source-audit-expansion'
IDS = [29, 35, 37, 45, 87, 92]
REPEATS = 5
ARMS = ['raw_docs', 'docs_source', 'audited_docs']
SELECTED = {
    29: ['neurokit2.bio_process', 'neurokit2.events_find', 'neurokit2.epochs_create', 'neurokit2.bio_analyze'],
    35: ['neurokit2.rsp_clean', 'neurokit2.rsp_peaks', 'neurokit2.rsp_rate', 'neurokit2.rsp_rrv'],
    37: transfer.SELECTED,
    45: ['biopsykit.questionnaires.pss'],
    87: ['iris.load_cube', 'iris.cube.Cube.coord', 'iris.cube.Cube.collapsed',
         'iris.coord_categorisation.add_year', 'numpy.polyfit', 'numpy.polyval'],
    92: ['numpy.sum', 'numpy.transpose'],
}
GOLD = {29: 'bio_eventrelated_100hz_analysis_gold.csv', 34: 'hrv_analysis_gold.csv',
        87: 'polynomial_fit_gold.csv'}


def numeric_audit(row, stage):
    iid = row['instance_id']
    if iid == 37:
        return transfer.evaluate(row, stage)['numeric_audit']
    if iid == 92:
        try:
            gold = sab.read(sab.BENCHMARK / 'eval_programs/gold_results/jnmf_h_importances_gold.json')
            pred = sab.read(stage / row['output_fname'])
            matches = sum(k in pred and isinstance(pred[k], (int, float)) and not isinstance(pred[k], bool)
                          and math.isfinite(pred[k]) and abs(pred[k] - v) <= 1e-4 for k, v in gold.items())
            return {'passed': matches == len(gold), 'finite_matches': matches, 'entries': len(gold)}
        except (ValueError, TypeError, OSError):
            return {'passed': False}
    if iid in (35, 45):
        return native.numeric_audit(row, stage)
    try:
        with (stage / row['output_fname']).open() as f:
            pred = list(csv.DictReader(f))
        with (sab.BENCHMARK / 'eval_programs/gold_results' / GOLD[iid]).open() as f:
            gold = list(csv.DictReader(f))
        if iid == 29:
            requested = ['Condition', 'ECG_Rate_Mean', 'RSP_Rate_Mean', 'EDA_Peak_Amplitude']
            gold = [{k: row[k] for k in requested} for row in gold]
        shape = len(pred) == len(gold) and bool(pred) and all(set(gold[0]) <= set(p) for p in pred)
        matches = 0
        nonfinite = []
        if iid == 87:
            pred = sorted(pred, key=lambda p: tuple(p.values()))
            gold = sorted(gold, key=lambda p: tuple(p.values()))
        for key in gold[0]:
            if not shape:
                continue
            if iid == 29 and key == 'Condition':
                matches += int(all(p[key] == g[key] for p, g in zip(pred, gold)))
                continue
            try:
                pairs = [(float(p[key]), float(g[key])) for p, g in zip(pred, gold)]
                if not all(math.isfinite(a) and math.isfinite(b) for a, b in pairs):
                    nonfinite.append(key)
                    continue
                if iid == 29:
                    tolerance = 1.0 if key == 'EDA_Peak_Amplitude' else .5
                    good = all(abs(round(a, 3) - round(b, 3)) <= tolerance for a, b in pairs)
                elif iid == 34:
                    good = all(abs(round(a, 3) - round(b, 3)) <= .5 for a, b in pairs)
                else:
                    good = all(math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9) for a, b in pairs)
                matches += int(good)
            except (ValueError, KeyError, TypeError):
                continue
        fraction = .9 if iid == 34 else 1.0
        return {'passed': shape and matches >= len(gold[0]) * fraction,
                'pred_rows': len(pred), 'gold_rows': len(gold), 'columns': len(gold[0]),
                'finite_matching_columns': matches, 'nonfinite_columns': nonfinite,
                'note': 'Post-trajectory full-row diagnostic; no score feedback. Event task checks the four requested columns using actual absolute differences, unlike buggy official comparisons.'}
    except (ValueError, KeyError, TypeError, OSError) as exc:
        return {'passed': False, 'error': str(exc)[:500]}


def evaluate(row, stage):
    if not (stage / row['output_fname']).exists():
        return {'official_success': False, 'numeric_audit': {'passed': False}}
    result = sab.grade(row, stage)
    # Avoid grading CFT twice.
    if row['instance_id'] == 37:
        gold = sab.read(sab.BENCHMARK / 'eval_programs/gold_results/biopsykit_cft_gold_results.json')
        try:
            pred = sab.read(stage / row['output_fname'])
            matches = sum(k in pred and isinstance(pred[k], (int, float)) and not isinstance(pred[k], bool)
                          and math.isfinite(pred[k]) and math.isclose(pred[k], v) for k, v in gold.items())
            result['numeric_audit'] = {'passed': matches == len(gold) == 3, 'finite_matches': matches, 'entries': 3}
        except (ValueError, TypeError, OSError):
            result['numeric_audit'] = {'passed': False}
    else:
        result['numeric_audit'] = numeric_audit(row, stage)
    return result


def qualify():
    rows = sab.read(sab.ROOT / 'primary/sab-verified-all.json')
    records = []
    reuse = {35: 'interface-native-pilot/reference/35',
             37: 'interface-transfer-pilot/reference/37',
             45: 'semantic-prior-pilot/reference'}
    for iid in IDS:
        row = next(r for r in rows if r['instance_id'] == iid)
        saved = OUT / 'reference' / str(iid) / 'result.json'
        if saved.exists():
            previous = sab.read(saved)
            if previous.get('qualified'):
                records.append(previous); continue
            job = saved.parent
            previous['numeric_audit'] = numeric_audit(row, job)
            previous['qualified'] = bool(previous.get('official_success') and previous['numeric_audit']['passed'])
            sab.write(saved, previous)
            records.append(previous); continue
        if iid in reuse:
            job = sab.ROOT / 'execution' / reuse[iid]
            previous = sab.read(job / 'result.json')
            result = {'instance_id': iid, **previous, 'reused_from': str(job.relative_to(sab.PROJECT))}
            result['numeric_audit'] = numeric_audit(row, job)
        else:
            job = saved.parent
            sab.setup(job)
            source = sab.BENCHMARK / 'gold_programs' / row['gold_program_name']
            shutil.copyfile(source, job / 'reference.py')
            started = time.monotonic()
            process = sab.execute(row, job, ['python', 'reference.py'])
            (job / 'stdout.txt').write_bytes(process.stdout)
            (job / 'stderr.txt').write_bytes(process.stderr)
            result = {'instance_id': iid, 'reference_exit': process.returncode,
                      'elapsed_seconds': time.monotonic() - started, 'reference_sha256': sab.checksum(source)}
            if process.returncode == 0:
                result.update(evaluate(row, job))
            else:
                result.update({'official_success': False, 'reference_error': process.stderr.decode(errors='replace')[-1200:]})
        result['evaluator_sha256'] = sab.checksum(sab.BENCHMARK / 'eval_programs' / row['eval_script_name'])
        result['qualified'] = bool(result.get('official_success') and result.get('numeric_audit', {}).get('passed'))
        sab.write(saved, result)
        records.append(result)
        print(json.dumps({'instance_id': iid, 'qualified': result['qualified'], 'numeric_audit': result.get('numeric_audit')}), flush=True)
    sab.write(OUT / 'qualification.json', {'runtime': native.IMAGE, 'results': records})
    assert all(r['qualified'] for r in records), 'Qualification failed; do not spend model calls'


def collect():
    job = OUT / 'public-source-collection'
    sab.setup(job)
    sab.write(job / 'selected.json', sorted({name for names in SELECTED.values() for name in names}))
    code = '''import ast, importlib, inspect, json, textwrap
from pathlib import Path
import neurokit2, biopsykit, iris, iris.cube, iris.coord_categorisation, numpy
result = {}
for name in json.loads(Path('selected.json').read_text()):
    parts = name.split('.')
    obj = importlib.import_module(parts[0])
    for part in parts[1:]:
        obj = getattr(obj, part)
    source = inspect.getsource(obj)
    try:
        node = ast.parse(textwrap.dedent(source)).body[0]
    except IndentationError:
        node = ast.parse('if True:\\n' + source).body[0].body[0]
    result[name] = {'signature': str(inspect.signature(obj)), 'doc': inspect.getdoc(obj) or '',
                    'source': ast.unparse(node)}
Path('corpus.json').write_text(json.dumps(result, indent=2))
print('Collected', len(result), 'public definitions')
'''
    (job / 'collect.py').write_text(code)
    row = next(r for r in sab.read(sab.ROOT / 'primary/sab-verified-all.json') if r['instance_id'] == 37)
    process = sab.execute(row, job, ['python', 'collect.py'])
    (job / 'stderr.txt').write_bytes(process.stderr)
    assert process.returncode == 0, process.stderr.decode(errors='replace')[-1500:]
    shutil.copyfile(job / 'corpus.json', OUT / 'public-corpus.json')
    print(process.stdout.decode()[:200], flush=True)


def packets():
    corpus = sab.read(OUT / 'public-corpus.json')
    findings = [f for name, entry in sorted(corpus.items()) for f in checker.audit(name, entry)]
    output = {arm: {} for arm in ARMS}
    for iid, names in SELECTED.items():
        for arm in ARMS:
            entries = []
            for name in names:
                entry = corpus[name]
                matches = [f for f in findings if f['function'] == name]
                doc = checker.corrected_doc(entry, matches) if arm == 'audited_docs' else entry['doc']
                text = name + entry['signature'] + '\n' + doc
                if arm == 'docs_source':
                    text += '\nPublic implementation (docstring removed):\n```python\n' + checker.implementation(entry) + '\n```'
                entries.append(text)
            packet = ('Public definitions from the frozen runtime: BioPsyKit 0.14.0, NeuroKit2 0.2.10, Iris and NumPy.\n'
                      'Selected public interfaces: ' + ', '.join(names) + '.\n\n' + '\n\n'.join(entries))
            size = len(transfer.ENCODING.encode(packet))
            assert size <= 14000, (iid, arm, size)
            output[arm][iid] = packet
            f = OUT / 'evidence' / str(iid) / (arm + '.txt')
            if f.exists():
                assert f.read_text() == packet
            else:
                f.parent.mkdir(parents=True, exist_ok=True); f.write_text(packet)
    path = OUT / 'source-audit.json'
    report = {'functions': len(corpus), 'findings': findings, 'rules_changed': False,
              'scope': 'Literal keys, defaults and tuple return order; not an independent detector accuracy test.'}
    if path.exists():
        assert sab.read(path) == report
    else:
        sab.write(path, report)
    return output


def run(freeze_only=False, worker=None):
    schema = sab.read(transfer.OUT / 'schema/schema.json')
    preview = '[START Preview of mist_hr/hr_sample_mist.xlsx, sheet "MIST3"]\n' + schema['raw_first_rows_csv'] + '[END Preview]\n'
    evidence = packets()
    extra = {
        'experiment': 'Six-task frozen source-audit expansion; 5 draws per arm',
        'selected_interfaces': SELECTED, 'evidence_token_ceiling': 14000,
        'evidence_tokens': {arm: {iid: len(transfer.ENCODING.encode(p)) for iid, p in group.items()} for arm, group in evidence.items()},
        'checker_sha256': sab.checksum(sab.PROJECT / 'scripts/audit_public_api_docs.py'),
        'corpus_sha256': sab.checksum(OUT / 'public-corpus.json'),
        'runner_sha256': sab.checksum(__file_path()),
        'schema_controls': {'37': 'Same actual MIST3 preview', '45': 'Same input index clarification'},
        'exclusions': {'34': 'Official 86/91 includes blank/NaN comparisons; finite full-row audit matches only 81/91 under frozen runtime. Replaced before target calls.',
                       '44': 'Previously failed unmodified reference', '85': 'Previously failed gold agreement'},
        'primary_estimand': 'Task-level official and finite-audit success, first-call success, false completion, and tokens under native stopping.',
        'limits': ['Selected six feasible tasks, not all ScienceAgentBench; same/library-related tasks are not independent studies.',
                   'Five stochastic draws per arm; repeat labels do not guarantee paired random seeds.',
                   'Previously explored tasks and known conflict rules; not a blinded held-out evaluation.',
                   'Manual API selection shared across arms; source access is in-prompt, not adaptive browsing.',
                   'Different evidence lengths; same ceiling and repair budget, not equal total tokens.',
                   'Event official scorer has malformed RSP/EDA comparisons; finite numerical audit is reported separately.',
                   'RRV tolerates partial column agreement; passing is not complete scientific correctness.',
                   'No-findings audit material is exactly raw docs; repeated draws cannot establish a treatment effect there.'],
        'decision_rule': 'Report every frozen trajectory, including null results. Do not change evidence/rules after model outcomes.',
        'audit_cost': 'No model calls; manual selection, collection, and rule engineering costs remain unpriced.',
    }
    filt = None if worker is None else lambda iid, rep, arm: IDS.index(iid) % 3 == worker
    native.infer(condition_evidence=evidence, qualification_path=OUT / 'qualification.json',
                 protocol_extra=extra, freeze_only=freeze_only, evaluate_attempt=evaluate,
                 task_overrides={37: {'dataset_preview': preview}}, job_filter=filt, summarize_when_done=False)


def __file_path():
    from pathlib import Path
    return Path(__file__)


def validate():
    protocol = sab.read(OUT / 'protocol.json')
    assert sab.checksum(sab.UPSTREAM / 'agent.py') == protocol['agent_sha256']
    assert sab.checksum(sab.PROJECT / 'scripts/audit_public_api_docs.py') == protocol['checker_sha256']
    assert sab.checksum(OUT / 'public-corpus.json') == protocol['corpus_sha256']
    rows = sab.read(OUT / 'summary.json')['rows']
    expected = {(iid, rep, arm) for iid in IDS for rep in range(REPEATS) for arm in ARMS}
    assert len(rows) == len(expected) == 90
    assert {(r['instance_id'], r['repeat'], r['arm']) for r in rows} == expected
    errors, truncated, first, all_calls = [], [], {}, []
    for row in rows:
        assert 'agent_error' not in row, row
        iid, rep, arm = row['instance_id'], row['repeat'], row['arm']
        job = OUT / 'jobs' / str(iid) / str(rep) / arm
        paths = sorted((job / 'calls').glob('*/response.json'))
        assert len(paths) == row['calls']
        responses = [sab.read(p) for p in paths]
        assert row['tokens'] == sum(r['usage']['total_tokens'] for r in responses)
        first[iid, rep, arm] = sab.read(job / 'calls/01/request.json')
        for path, response in zip(paths, responses):
            request = sab.read(path.parent / 'request.json')
            text = '\n'.join(m['content'] for m in request['messages'])
            assert not any(p in text for p in ['gold_programs/', 'gold_results/', 'benchmark/eval_programs'])
            reason = response['choices'][0]['finish_reason']
            assert reason in ('stop', 'length')
            if reason == 'length': truncated.append([iid, rep, arm, int(path.parent.name)])
            program = job / 'attempts' / path.parent.name / 'program.py'
            if program.exists():
                match = re.search(r'```python(.*?)```', response['choices'][0]['message']['content'], re.DOTALL)
                assert program.read_text() == (match.group(1).strip() if match else 'ERROR')
        for f in sorted((job / 'execution').glob('*/stderr.txt')):
            lines = [l for l in f.read_text().splitlines() if re.match(r'\w*Error:', l)]
            if lines: errors.append({'instance_id': iid, 'repeat': rep, 'arm': arm, 'call': int(f.parent.name), 'error': lines[-1][:350]})
        all_calls.extend(responses)
    for iid in IDS:
        for rep in range(REPEATS):
            base = None
            for arm in ARMS:
                clone = json.loads(json.dumps(first[iid, rep, arm]))
                packet = protocol['evidence'][arm][str(iid)]
                assert sum(m['content'].count(packet) for m in clone['messages']) == 1
                for m in clone['messages']: m['content'] = m['content'].replace('\n\n' + packet, '', 1)
                if base is None: base = clone
                assert clone == base
    sab.write(OUT / 'validation.json', {'passed': True, 'trajectories': 90,
              'calls': len(all_calls), 'tokens': sum(r['tokens'] for r in rows),
              'length_limited_responses': truncated, 'errors': errors, 'paired_initial_requests_checked': 60})
    print(json.dumps({'validated': 90, 'calls': len(all_calls), 'truncated': len(truncated)}), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['qualify', 'collect', 'prepare', 'infer', 'summarize'])
    parser.add_argument('--worker', type=int, choices=[0, 1, 2])
    args = parser.parse_args()
    sab.IMAGE = native.IMAGE
    native.OUT, native.IDS, native.REPEATS = OUT, IDS, REPEATS
    if args.mode == 'qualify': qualify()
    elif args.mode == 'collect': collect()
    elif args.mode == 'prepare': run(freeze_only=True)
    elif args.mode == 'infer': run(worker=args.worker)
    else: native.summarize(); validate()
