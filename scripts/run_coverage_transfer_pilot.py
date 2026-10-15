#!/usr/bin/env python3
"""Reuse frozen priors and the six-action harness on one new, unmodified workbook."""
from __future__ import annotations

import argparse
import ast
import collections
from datetime import date, datetime
import json
import os
from pathlib import Path
import random
import re
import shutil
import subprocess
import time

import openpyxl

import run_financial_coverage_pilot as base

ROOT = base.ROOT
OUT = ROOT / 'artifacts/coverage-transfer-pilot-20261010'
SCREEN = ROOT / 'artifacts/coverage-transfer-screen-20261010'
SOURCE = SCREEN / 'source/13-1'
INPUT = SOURCE / '1_13-1_init.xlsx'
GOLD = SOURCE / '1_13-1_golden.xlsx'
PROTOCOL = ROOT / 'docs/coverage-transfer-protocol-20261010.md'
PREVIOUS = ROOT / 'artifacts/financial-coverage-pilot-20261010'
SYSTEM = '''You are a data analysis agent with a Python execution tool. Work in /root.
The unmodified original task workbook is /root/data.xlsx. The input file is read-only.
You have Python 3.10, its standard library, openpyxl 3.1.5, pandas 2.2.3 and pypdf 5.1.0.
Other tools mentioned in supplied documents are unavailable. No network, tests, reference answers or graders are accessible.
Each tool call executes Python in a fresh process; files in /root persist between calls.
Return exactly one JSON object per response: {"action":"python","code":"complete Python source"}
to run Python and receive stdout/stderr, or {"action":"finish"} when the requested files are saved.
You have at most 6 responses, at most 6144 output tokens per response, and 90 seconds per tool execution.
Tool output is truncated at 10000 bytes per stream. You can inspect data, write code and intermediate files, and revise using execution outputs.
Complete the original workbook task and save the completed workbook at /root/output.xlsx.
For independent reproducibility also save /root/analysis.json with the source records actually used:
{"records":[[section,serial_number,date_iso,batch,ref,amount],...]}.
Use a YYYY-MM-DD string for date_iso. Do not replace source observations with derived summaries.
Saved intermediates receive no correctness feedback during the run. Supplied skill material follows verbatim.'''


def iso(value):
    if isinstance(value, (date, datetime)):
        return value.strftime('%Y-%m-%d')
    if isinstance(value, str):
        for format in ('%Y-%m-%d', '%m/%d/%Y', '%Y-%m-%d %H:%M:%S'):
            try:
                return datetime.strptime(value, format).strftime('%Y-%m-%d')
            except ValueError:
                pass
    raise ValueError('unrecognized date')


def reference():
    book = openpyxl.load_workbook(INPUT, data_only=False)
    sheet = book['RANGES']
    records, section = [], None
    for row in sheet:
        values = [c.value for c in row]
        if values[0] is None and isinstance(values[2], str) and all(values[i] is None for i in (1, 3, 4)):
            section = values[2]
        elif type(values[0]) is int:
            assert section and type(values[4]) in (int, float)
            records.append([section, values[0], iso(values[1]), values[2], values[3], values[4]])
    groups = {}
    for record in records:
        section, serial, day, batch, ref, amount = record
        groups.setdefault(section, collections.defaultdict(int))[(day, ref)] += amount
    expected, totals, ranges = {}, {}, {}
    target = book['LISTS']
    for row in target:
        values = [c.value for c in row]
        if values[0] is None and isinstance(values[2], str) and values[2] in groups:
            section = values[2]
            start = row[0].row + 2
            items = sorted(groups[section].items())
            for i, ((day, ref), amount) in enumerate(items, start):
                expected[i] = [i-start+1, day, ref, amount]
            end = start + len(items)
            total = sum(groups[section].values())
            expected[end] = ['TOTAL', None, None, total]
            totals[section] = total
            ranges[section] = {'first_row': start, 'last_row': end}
    book.close()
    return {'records': records, 'expected_rows': expected, 'totals': totals, 'output_ranges': ranges,
            'source_counts': dict(collections.Counter(r[0] for r in records))}


def cell_value(book, sheet_name, address, seen=None):
    """Restricted independent formula readout; never eval spreadsheet text."""
    seen = set() if seen is None else set(seen)
    key = sheet_name, address
    if key in seen:
        raise ValueError('formula cycle')
    seen.add(key)
    value = book[sheet_name][address].value
    if not (isinstance(value, str) and value.startswith('=')):
        return value
    expr = value[1:].replace('$', '')
    def range_sum(match):
        total = 0
        for row in book[sheet_name][match[1]+':'+match[2]]:
            for c in row:
                v = cell_value(book, sheet_name, c.coordinate, seen)
                if v is not None:
                    if type(v) not in (int, float):
                        raise ValueError('non-numeric sum operand')
                    total += v
        return repr(total)
    expr = re.sub(r'(?i)SUM\(([A-Z]+\d+):([A-Z]+\d+)\)', range_sum, expr)
    def reference_value(match):
        v = cell_value(book, sheet_name, match[0], seen)
        if type(v) not in (int, float):
            raise ValueError('unsupported formula reference')
        return repr(v)
    expr = re.sub(r'\b[A-Z]+\d+\b', reference_value, expr)
    def compute(node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return node.value
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            v = compute(node.operand)
            return v if isinstance(node.op, ast.UAdd) else -v
        if isinstance(node, ast.BinOp):
            left, right = compute(node.left), compute(node.right)
            if isinstance(node.op, ast.Add): return left + right
            if isinstance(node.op, ast.Sub): return left - right
            if isinstance(node.op, ast.Mult): return left * right
            if isinstance(node.op, ast.Div): return left / right
        raise ValueError('unsupported formula')
    return compute(ast.parse(expr, mode='eval').body)


def compare_output(path, truth):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 3_000_000:
        raise ValueError('missing or unsupported output workbook')
    book = openpyxl.load_workbook(path, data_only=False)
    original = openpyxl.load_workbook(INPUT, data_only=False)
    preserved = book.sheetnames == original.sheetnames
    if 'RANGES' in book:
        preserved &= list(book['RANGES'].values) == list(original['RANGES'].values)
    else:
        preserved = False
    sheet = 'LISTS'
    mismatches, unresolved = [], []
    aggregate_errors, total_errors = [], []
    for row_number, values in truth['expected_rows'].items():
        for col, expected in enumerate(values, 1):
            address = f'{openpyxl.utils.get_column_letter(col)}{row_number}'
            try:
                observed = cell_value(book, sheet, address)
                if col == 2 and expected is not None:
                    observed = iso(observed)
                valid = observed == expected
            except (ValueError, SyntaxError, KeyError, TypeError, ZeroDivisionError) as error:
                unresolved.append({'cell': address, 'error_type': type(error).__name__})
                valid, observed = False, None
            if not valid:
                mismatches.append({'cell': address, 'expected': expected, 'observed': str(observed)[:180]})
                (total_errors if values[0] == 'TOTAL' else aggregate_errors).append(address)
    # Original empty rows in the requested area stay empty in A:D.
    for row_number in range(3, 33):
        if row_number in truth['expected_rows']:
            continue
        for col in range(1, 5):
            c = book[sheet].cell(row_number, col)
            expected = original[sheet].cell(row_number, col).value
            if c.value != expected:
                mismatches.append({'cell': c.coordinate, 'expected': expected, 'observed': str(c.value)[:180]})
    original.close()
    book.close()
    return {'answer_correct': not mismatches and preserved,
            'aggregates_correct': not aggregate_errors, 'totals_correct': not total_errors,
            'source_preserved': preserved, 'mismatch_count': len(mismatches), 'mismatch_examples': mismatches[:10],
            'unresolved_formula_cells': unresolved}


def grade(work):
    truth = reference()
    result = dict(coverage_correct=False, aggregates_correct=False, totals_correct=False,
                  source_preserved=False, answer_correct=False, full_process_success=False)
    try:
        data = json.loads(base.safe_read(work / 'analysis.json', 2_000_000))
        records = data['records']
        if not isinstance(records, list):
            raise ValueError('invalid records schema')
        canonical = []
        for r in records:
            if not isinstance(r, list) or len(r) != 6 or type(r[1]) is not int or type(r[5]) not in (int, float):
                raise ValueError('invalid record')
            canonical.append((r[0], r[1], iso(r[2]), r[3], r[4], r[5]))
        expected, actual = collections.Counter(map(tuple, truth['records'])), collections.Counter(canonical)
        result.update(record_count=len(records), coverage_correct=actual == expected,
                      missing_records=sum((expected-actual).values()), extra_records=sum((actual-expected).values()))
    except (ValueError, TypeError, KeyError, UnicodeError) as error:
        result['analysis_error'] = type(error).__name__
    try:
        result.update(compare_output(work / 'output.xlsx', truth))
    except (ValueError, KeyError, OSError) as error:
        result['workbook_error'] = type(error).__name__
    result['full_process_success'] = all(result[k] for k in ('coverage_correct', 'aggregates_correct',
        'totals_correct', 'source_preserved', 'answer_correct'))
    return result


def sandbox(code, work, folder, image_id):
    folder.mkdir(parents=True, exist_ok=True)
    target = work / f'tool-{folder.name}.py'
    target.write_text(code)
    name = f'egab-transfer-{os.getpid()}-{work.parent.name}-{folder.name}'
    command = ['docker', 'run', '--rm', '--name', name, '--read-only', '--network=none',
               '--memory=1g', '--pids-limit=64', '--cap-drop=ALL', '--security-opt=no-new-privileges',
               '--tmpfs', '/tmp:rw,size=64m', '-v', f'{work}:/root:rw',
               '-v', f'{work.parent / "input.xlsx"}:/root/data.xlsx:ro',
               '-e', 'PYTHONDONTWRITEBYTECODE=1', '-w', '/root', image_id, 'python', f'/root/{target.name}']
    start = time.monotonic()
    with (folder / 'stdout.txt').open('w') as stdout, (folder / 'stderr.txt').open('w') as stderr:
        process = subprocess.Popen(command, stdout=stdout, stderr=stderr)
        try:
            returncode = process.wait(timeout=90)
        except subprocess.TimeoutExpired:
            subprocess.run(['docker', 'rm', '-f', name], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=10)
            process.kill(); process.wait(); returncode = 124
    result = {'returncode': returncode, 'elapsed_s': round(time.monotonic()-start, 3)}
    for kind in ('stdout', 'stderr'):
        with (folder / f'{kind}.txt').open('rb') as stream:
            chunk = stream.read(10001)
        result[kind] = chunk[:10000].decode(errors='replace')
        result[kind + '_truncated'] = len(chunk) > 10000
    base.save(folder / 'execution.json', result)
    return result


def prepare():
    path = OUT / 'manifest.json'
    if path.exists():
        return json.loads(path.read_text())
    old = json.loads((PREVIOUS / 'manifest.json').read_text())
    base.validate(old)
    base_url, model, _ = base.transport.provider.configured_provider()
    assert base_url == old['base_url'] and model == old['model']
    truth = reference()
    golden = compare_output(GOLD, truth)
    assert golden['answer_correct'], golden
    base.save(OUT / 'independent-reference.json', truth)
    base.save(OUT / 'golden-check.json', golden)
    (OUT / 'inputs').mkdir(exist_ok=True)
    shutil.copyfile(INPUT, OUT / 'inputs/original.xlsx')
    for c in 'ABC':
        (OUT / 'materials').mkdir(exist_ok=True)
        (OUT / 'prompts').mkdir(exist_ok=True)
        shutil.copyfile(PREVIOUS / 'materials' / f'{c}.txt', OUT / 'materials' / f'{c}.txt')
        material = (OUT / 'materials' / f'{c}.txt').read_text()
        (OUT / 'prompts' / f'{c}.txt').write_text((SOURCE / 'prompt.txt').read_text() + '\n\nAvailable skill material:\n' + material)
    order, generator = [], random.Random(20261011)
    for repeat in range(1, 4):
        conditions = list('ABC'); generator.shuffle(conditions)
        order.extend({'repeat': repeat, 'condition': c, 'cell': f'r{repeat}-{c}'} for c in conditions)
    manifest = {k: old[k] for k in ('base_url', 'model', 'wire_api', 'stream', 'reasoning_effort',
                'max_output_tokens', 'max_rounds', 'image_id', 'cpu_quota', 'transport_retry')}
    manifest.update(system=SYSTEM, order=order, task='SpreadsheetBench-Verified-13-1',
                    planned_trajectories=9, independent_tasks=1,
                    prior_bytes_reused=True, input_modified=False, local_harness=True)
    files = [Path(__file__), Path(base.__file__), Path(base.transport.__file__),
             Path(base.transport.provider.__file__), ROOT / 'scripts/run_penguins_prior_pilot.py', PROTOCOL,
             SCREEN / 'selection-frozen.json', SCREEN / 'source/spreadsheetbench-retrieval.json',
             INPUT, GOLD, SOURCE / 'prompt.txt', PREVIOUS / 'manifest.json',
             OUT / 'independent-reference.json', OUT / 'golden-check.json', OUT / 'inputs/original.xlsx',
             *(OUT / 'materials').glob('*.txt'), *(OUT / 'prompts').glob('*.txt')]
    manifest['files_sha256'] = {str(p.relative_to(ROOT)): base.digest(p) for p in files}
    base.save(path, manifest)
    return manifest


def preflight(manifest):
    path = OUT / 'preflight.json'
    if path.exists():
        return json.loads(path.read_text())
    folder = OUT / 'preflight'
    work = folder / 'work'; work.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(INPUT, folder / 'input.xlsx')
    probe = "import openpyxl,json\nw=openpyxl.load_workbook('/root/data.xlsx')\nprint(w.sheetnames)\nw.save('/root/output.xlsx')\n"
    execution = sandbox(probe, work, folder / 'tool-smoke', manifest['image_id'])
    assert execution['returncode'] == 0
    truth = reference()
    book = openpyxl.load_workbook(INPUT)
    for rn, values in truth['expected_rows'].items():
        for col, value in enumerate(values, 1):
            if col == 2 and value:
                value = datetime.strptime(value, '%Y-%m-%d')
            book['LISTS'].cell(rn, col).value = value
    for section, r in truth['output_ranges'].items():
        book['LISTS'].cell(r['last_row'], 4).value = f'=SUM(D{r["first_row"]}:D{r["last_row"]-1})'
    book.save(work / 'output.xlsx'); book.close()
    base.save(work / 'analysis.json', {'records': truth['records']})
    result = grade(work); assert result['full_process_success'], result
    base.save(path, {'status': 'pass', 'tool_smoke': execution, 'independent_formula_reference': result})
    return json.loads(path.read_text())


def summarize(manifest):
    records = [json.loads(p.read_text()) for item in manifest['order']
               if (p := OUT / 'runs' / item['cell'] / 'result.json').exists()]
    groups = {}
    for c in 'ABC':
        cells = [r for r in records if r['condition'] == c]
        rounds = [r for x in cells for r in x['rounds']]
        groups[c] = {'completed': len(cells), **{k: sum(x[k] for x in cells) for k in
            ('coverage_correct', 'aggregates_correct', 'totals_correct', 'answer_correct', 'full_process_success')},
            'successful_responses': len(rounds), 'invalid_actions': sum(r['action']=='invalid_action' for r in rounds),
            'runtime_errors': sum(r.get('execution', {}).get('returncode', 0)!=0 for r in rounds),
            'input_tokens': sum(r['usage'].get('input_tokens', 0) for r in rounds),
            'output_tokens': sum(r['usage'].get('output_tokens', 0) for r in rounds)}
    completed = len(records) == 9
    passed = completed and groups['C']['full_process_success'] >= 2 and all(groups[c]['full_process_success'] <= 1 for c in 'AB')
    ceiling = completed and any(groups[c]['full_process_success'] >= 2 for c in 'AB')
    summary = {'status': 'completed' if completed else 'incomplete', 'completed_trajectories': len(records),
               'planned_trajectories': 9, 'groups': groups, 'positive_transfer_gate': passed,
               'baseline_ceiling_or_no_observed_gain': ceiling, 'input_modified': False,
               'independent_tasks': 1, 'next_action': 'report_and_stop_expansion' if completed else 'finish_frozen_batch'}
    base.save(OUT / 'batch-status.json', summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true')
    args = parser.parse_args()
    manifest = prepare(); base.validate(manifest); preflight(manifest)
    print(json.dumps({'prepared': True, 'preflight': 'pass', 'order': manifest['order'],
                      'priors_unchanged': True}), flush=True)
    if args.run:
        base.OUT, base.grade, base.sandbox = OUT, grade, sandbox
        try:
            for item in manifest['order']:
                result = base.run_cell(item, manifest); summarize(manifest)
                print(json.dumps({k: result[k] for k in ('cell', 'status', 'coverage_correct', 'aggregates_correct',
                                      'answer_correct', 'full_process_success')}), flush=True)
        except RuntimeError as error:
            result = summarize(manifest); result.update(status='stopped', reason=str(error))
            base.save(OUT / 'batch-status.json', result)
            return 2
        base.validate(manifest)
        print(json.dumps(summarize(manifest)), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
