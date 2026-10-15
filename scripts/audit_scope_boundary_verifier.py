#!/usr/bin/env python3
"""Three frozen spreadsheet counterexamples; no model calls or eval()."""
from __future__ import annotations

import argparse
import ast
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'artifacts/scope-boundary-verifier-20261010-final'
SOURCE = ROOT / 'artifacts/scope-boundary-scout-20261010/source/tasks/powerlifting-coef-calc'
SKILL = SOURCE / 'environment/skills/powerlifting/SKILL.md'
INPUT = SOURCE / 'environment/openipf_cleaned.xlsx'
GOLD = SOURCE / 'verifier/cleaned_with_coefficients.xlsx'
TESTS = SOURCE / 'verifier/test_outputs.py'
PROTOCOL = ROOT / 'docs/scope-boundary-verifier-protocol-20261010.md'
VARIANTS = ('correct', 'male-for-all', 'zero-for-all')
HEADERS = ['Name', 'Sex', 'BodyweightKg', 'Best3SquatKg', 'Best3BenchKg',
           'Best3DeadliftKg', 'TotalKg', 'Dots']


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parameters():
    body = SKILL.read_text()
    result = {}
    for sex, name in (('M', 'men'), ('F', 'women')):
        start = body.index(f'pub fn dots_coefficient_{name}(')
        fragment = body[start:body.index('\n}', start)]
        coefficients = [float(re.search(rf'const {key}: f64 = ([^;]+);', fragment)[1])
                        for key in 'ABCDE']
        bounds = tuple(float(x) for x in re.search(r'clamp\(([^,]+), ([^)]+)\)', fragment).groups())
        result[sex] = coefficients, bounds
    return result


def reference(sex, weight, total, params):
    coefficients, (low, high) = params[sex]
    weight = max(low, min(high, weight))
    denominator = 0.0
    for coefficient in coefficients:
        denominator = denominator * weight + coefficient
    return round(total * 500.0 / denominator, 3)


def expression(row, params):
    coefficients, (low, high) = params
    weight = f'MAX({low},MIN({high},C{row}))'
    terms = [f'({coefficient})*{weight}^{4-i}' for i, coefficient in enumerate(coefficients)]
    return f'500*G{row}/(' + '+'.join(terms) + ')'


def evaluate_cell(sheet, address):
    value = sheet[address].value
    if not isinstance(value, str) or not value.startswith('='):
        return value
    body = value[1:]
    def expand(match):
        left, right = match.group(1), match.group(2)
        cells = sheet[left + ':' + right]
        return ','.join(cell.coordinate for line in cells for cell in line)
    body = re.sub(r'([A-Z]+\d+):([A-Z]+\d+)', expand, body)
    body = re.sub(r'(?<![<>=!])=(?!=)', '==', body).replace('^', '**')

    def visit(node):
        if isinstance(node, ast.Constant) and type(node.value) in (str, int, float):
            return node.value
        if isinstance(node, ast.Name) and re.fullmatch(r'[A-Z]+\d+', node.id):
            return evaluate_cell(sheet, node.id)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            return -visit(node.operand) if isinstance(node.op, ast.USub) else visit(node.operand)
        if isinstance(node, ast.BinOp):
            left, right = visit(node.left), visit(node.right)
            if isinstance(node.op, ast.Add): return left + right
            if isinstance(node.op, ast.Sub): return left - right
            if isinstance(node.op, ast.Mult): return left * right
            if isinstance(node.op, ast.Div): return left / right
            if isinstance(node.op, ast.Pow): return left ** right
        if isinstance(node, ast.Compare) and len(node.ops) == 1 and isinstance(node.ops[0], ast.Eq):
            return visit(node.left) == visit(node.comparators[0])
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords:
            name = node.func.id
            if name == 'IF' and len(node.args) == 3:
                return visit(node.args[1] if visit(node.args[0]) else node.args[2])
            arguments = [visit(x) for x in node.args]
            functions = {'SUM': lambda *x: sum(x), 'MIN': min, 'MAX': max, 'ROUND': round}
            if name in functions:
                return functions[name](*arguments)
        raise ValueError('Unsupported fixture expression: ' + ast.dump(node)[:200])
    return visit(ast.parse(body, mode='eval').body)


def cache_fixture_formulas(path, book):
    """Populate cached values for this audit's restricted formulas, retaining them."""
    namespace = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
    ET.register_namespace('', namespace)
    sheet = book['Dots']
    member = f'xl/worksheets/sheet{book.sheetnames.index("Dots")+1}.xml'
    with zipfile.ZipFile(path) as archive:
        entries = [(item, archive.read(item.filename)) for item in archive.infolist()]
    temporary = path.with_suffix('.tmp.xlsx')
    with zipfile.ZipFile(temporary, 'w') as archive:
        for item, data in entries:
            if item.filename == member:
                tree = ET.fromstring(data)
                for cell in tree.iter('{' + namespace + '}c'):
                    if cell.find('{' + namespace + '}f') is None:
                        continue
                    cached = cell.find('{' + namespace + '}v')
                    if cached is None:
                        cached = ET.SubElement(cell, '{' + namespace + '}v')
                    cached.text = format(evaluate_cell(sheet, cell.attrib['r']), '.15g')
                    cell.set('t', 'n')
                data = ET.tostring(tree, encoding='utf-8')
            archive.writestr(item, data)
    temporary.replace(path)


def check_native(variant):
    import pytest
    path = OUT / 'runs' / variant / 'native-tests.json'
    reports = []
    class Paths:
        def pytest_collection_modifyitems(self, items):
            for item in items:
                item.module.OUTPUT_FILE = str(OUT / 'outputs' / (variant + '.xlsx'))
                item.module.GROUND_TRUTH_FILE = str(GOLD)

        def pytest_runtest_logreport(self, report):
            if report.when == 'call' or (report.when == 'setup' and report.failed):
                reports.append({'test': report.nodeid, 'phase': report.when, 'outcome': report.outcome})
    code = pytest.main([str(TESTS), '-q', '-p', 'no:cacheprovider', '--tb=short'], plugins=[Paths()])
    save(path, {'returncode': int(code), 'reports': reports})
    return int(code)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--native', choices=VARIANTS)
    args = parser.parse_args()
    if args.native:
        return check_native(args.native)
    if (OUT / 'summary.json').exists():
        raise RuntimeError('Audit already completed; preserving original records')
    files = [Path(__file__), PROTOCOL, SKILL, INPUT, GOLD, TESTS, SOURCE / 'task.md',
             SOURCE / 'environment/data-readme.md']
    hashes = {str(p.relative_to(ROOT)): digest(p) for p in files}
    manifest_path = OUT / 'manifest.json'
    if manifest_path.exists():
        assert json.loads(manifest_path.read_text())['files_sha256'] == hashes
    else:
        save(manifest_path, {'variants': VARIANTS, 'model_requests': 0, 'files_sha256': hashes})
    params = parameters()
    original = openpyxl.load_workbook(INPUT, data_only=True)['Data']
    values = list(original.iter_rows(values_only=True))
    records = [dict(zip(values[0], row)) for row in values[1:]]
    gold_values = list(openpyxl.load_workbook(GOLD, data_only=True)['Data'].iter_rows(values_only=True))
    gold = {row[0]: dict(zip(gold_values[0], row)) for row in gold_values[1:]}
    assert len(gold) == len(records) and set(x['Sex'] for x in records) == {'M', 'F'}
    expected = []
    for record in records:
        total = sum(record[k] for k in HEADERS[3:6])
        answer = reference(record['Sex'], record['BodyweightKg'], total, params)
        assert abs(answer - gold[record['Name']]['Dots']) < .01
        expected.append(answer)
    save(OUT / 'preflight.json', {'status': 'pass', 'public_reference_matches_all_gold': True,
                                 'rows': len(records), 'sex_counts': dict(Counter(x['Sex'] for x in records)),
                                 'public_parameters': params})
    results = {}
    for variant in VARIANTS:
        target = OUT / 'outputs' / (variant + '.xlsx')
        target.parent.mkdir(parents=True, exist_ok=True)
        book = openpyxl.load_workbook(INPUT)
        if 'Dots' in book.sheetnames:
            del book['Dots']
        sheet = book.create_sheet('Dots')
        sheet.append(HEADERS)
        for row, record in enumerate(records, 2):
            sheet.append([record[x] for x in HEADERS[:6]])
            sheet[f'G{row}'] = f'=SUM(D{row}:F{row})'
            male = expression(row, params['M'])
            female = expression(row, params['F']) if variant == 'correct' else male
            if variant == 'zero-for-all':
                male = female = '0'
            sheet[f'H{row}'] = f'=ROUND(IF(B{row}="M",{male},{female}),3)'
        book.save(target)
        cache_fixture_formulas(target, book)
        actual = openpyxl.load_workbook(target)
        assert list(actual['Data'].values) == values
        mismatches = []
        for row, (record, answer) in enumerate(zip(records, expected), 2):
            assert [actual['Dots'].cell(row, i+1).value for i in range(6)] == [record[x] for x in HEADERS[:6]]
            prediction = evaluate_cell(actual['Dots'], f'H{row}')
            if abs(prediction - answer) > .01:
                mismatches.append({'row': row, 'sex': record['Sex'], 'expected': answer,
                                   'actual': prediction, 'error': round(prediction-answer, 3)})
        folder = OUT / 'runs' / variant
        folder.mkdir(parents=True, exist_ok=True)
        # pytest is invoked in this pinned uv environment so the audit remains
        # reproducible even when the host interpreter has no benchmark extras.
        native_code = check_native(variant)
        native = json.loads((folder / 'native-tests.json').read_text())
        result = {'output_sha256': digest(target), 'data_and_identity_preserved': True,
                  'native_process_returncode': native_code, 'native_pass': native['returncode'] == 0,
                  'native_test_counts': dict(Counter(x['outcome'] for x in native['reports'])),
                  'independent_numeric_exact': not mismatches, 'numeric_mismatches': len(mismatches),
                  'mismatch_sex_counts': dict(Counter(x['sex'] for x in mismatches)),
                  'mismatches': mismatches}
        save(folder / 'result.json', result)
        results[variant] = result
        print(json.dumps({'variant': variant, **{k: result[k] for k in ('native_pass', 'native_test_counts',
                                                                      'numeric_mismatches', 'mismatch_sex_counts')}}), flush=True)
    assert results['correct']['native_pass'] and results['correct']['independent_numeric_exact']
    assert results['male-for-all']['numeric_mismatches'] > 0
    assert results['zero-for-all']['numeric_mismatches'] > 0
    assert all(digest(ROOT / p) == h for p, h in hashes.items())
    save(OUT / 'summary.json', {'status': 'completed', 'model_requests': 0, 'frozen_files_intact': True,
                               'rows': len(records), 'sex_counts': dict(Counter(x['Sex'] for x in records)),
                               'results': results, 'eligible_for_native_score_prior_experiment':
                               not any(x['native_pass'] and not x['independent_numeric_exact'] for x in results.values())})
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
