#!/usr/bin/env python3
"""Re-evaluate frozen workbooks after fixing unsupported IF comparisons."""
from __future__ import annotations

import ast
from collections import Counter
import json
import operator
from pathlib import Path
import re

import openpyxl
import grade_powerlifting_output as grader
import run_powerlifting_prior as experiment

OUT = experiment.OUT / 'comparison-parser-diagnostic'
AMENDMENT = experiment.ROOT / 'docs/powerlifting-comparison-parser-amendment-20261010.md'


def evaluate_cell(sheet, address, active=None):
    active = set() if active is None else active
    if address in active or len(active) >= 64:
        raise ValueError('Circular or excessive cell references')
    value = sheet[address].value
    if not isinstance(value, str) or not value.startswith('='):
        return value
    active.add(address)
    try:
        body = value[1:].replace('$', '')
        def expand(match):
            return ','.join(cell.coordinate for line in sheet[match[1]+':'+match[2]] for cell in line)
        body = re.sub(r'([A-Z]+\d+):([A-Z]+\d+)', expand, body)
        body = re.sub(r'(?<![<>=!])=(?!=)', '==', body).replace('<>', '!=').replace('^', '**')
        binary = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
                  ast.Div: operator.truediv, ast.Pow: operator.pow}
        comparisons = {ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Gt: operator.gt,
                       ast.GtE: operator.ge, ast.Lt: operator.lt, ast.LtE: operator.le}
        def visit(node):
            if isinstance(node, ast.Constant) and type(node.value) in (str, int, float, bool):
                return node.value
            if isinstance(node, ast.Name):
                if node.id in ('TRUE', 'FALSE'):
                    return node.id == 'TRUE'
                if re.fullmatch(r'[A-Z]+\d+', node.id):
                    return evaluate_cell(sheet, node.id, active)
            if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
                return -visit(node.operand) if isinstance(node.op, ast.USub) else visit(node.operand)
            if isinstance(node, ast.BinOp) and type(node.op) in binary:
                return binary[type(node.op)](visit(node.left), visit(node.right))
            if isinstance(node, ast.Compare) and len(node.ops) == 1 and type(node.ops[0]) in comparisons:
                return comparisons[type(node.ops[0])](visit(node.left), visit(node.comparators[0]))
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords:
                if node.func.id == 'IF' and len(node.args) == 3:
                    return visit(node.args[1] if visit(node.args[0]) else node.args[2])
                functions = {'SUM': lambda *x: sum(x), 'MIN': min, 'MAX': max, 'ROUND': round}
                if node.func.id in functions:
                    return functions[node.func.id](*[visit(x) for x in node.args])
            raise ValueError('Unsupported expression: ' + ast.dump(node)[:200])
        tree = ast.parse(body, mode='eval')
        if len(list(ast.walk(tree))) > 2500:
            raise ValueError('Formula node limit')
        return visit(tree.body)
    finally:
        active.remove(address)


def main():
    if (OUT / 'summary.json').exists():
        raise RuntimeError('Diagnostic already completed; preserving records')
    manifest = json.loads((experiment.OUT / 'manifest.json').read_text())
    experiment.validate(manifest)
    files = [Path(__file__), AMENDMENT, experiment.OUT / 'manifest.json']
    for item in manifest['order']:
        cell = experiment.OUT / 'runs' / item['cell']
        record = json.loads((cell / 'result.json').read_text())
        folder = cell / f'round-{len(record["rounds"])}'
        files.extend([folder / 'independent-grade.json', folder / 'work/data/openipf.xlsx'])
    grader.audit.save(OUT / 'manifest.json', {
        'stage': 'post_generation_evaluator_compatibility_fix', 'new_model_calls': 0,
        'files_sha256': {str(p.relative_to(experiment.ROOT)): grader.audit.digest(p) for p in files}})
    sheet = openpyxl.Workbook().active
    sheet['A1'], sheet['B1'] = 2, 3
    conditions = {'A1>B1': 11, 'A1<B1': 7, 'A1>=2': 7, 'B1<=A1': 11,
                  'A1<>B1': 7, 'A1=B1': 11, 'TRUE': 7, 'FALSE': 11}
    for condition, wanted in conditions.items():
        sheet['C1'] = f'=IF({condition},7,11)'
        assert evaluate_cell(sheet, 'C1') == wanted, condition
    grader.audit.evaluate_cell = evaluate_cell
    preflight = grader.preflight()
    grader.audit.save(OUT / 'preflight.json', {**preflight, 'condition_checks': conditions})
    records, cells = [], []
    for item in manifest['order']:
        cell = experiment.OUT / 'runs' / item['cell']
        record = json.loads((cell / 'result.json').read_text())
        folder = cell / f'round-{len(record["rounds"])}'
        result = grader.grade(folder / 'work/data/openipf.xlsx')
        grader.audit.save(OUT / 'runs' / item['cell'] / 'grade.json', result)
        records.append(record)
        cells.append({**item, 'original_exact': record['exact'],
                      'original_unresolved': record['independent']['formula_unresolved_count'],
                      'corrected_exact': result['exact'],
                      'corrected_unresolved': result['formula_unresolved_count'],
                      'numeric_mismatches': result['numeric_mismatch_count'],
                      'wrong_score_sex_counts': result['wrong_score_sex_counts'],
                      'native_pass': record['native']['pass']})
    responses = []
    for p in sorted((experiment.OUT / 'runs').glob('*/round-*/response*.json')):
        r = json.loads(p.read_text())
        if 'status' in r:
            responses.append({'path': str(p.relative_to(experiment.OUT)), 'status': r['status'],
                              'model': r.get('response_model'), 'elapsed_s': r.get('elapsed_s', 0),
                              'usage': {k: r.get('usage', {}).get(k, 0)
                                        for k in ('input_tokens', 'output_tokens', 'total_tokens')}})
    groups = {c: {'corrected_exact': sum(x['corrected_exact'] for x in cells if x['condition'] == c),
                  'trajectories': sum(x['condition'] == c for x in cells)} for c in experiment.CONDITIONS}
    result = {'status': 'completed', 'groups': groups, 'cells': cells,
              'model_calls': len(responses), 'service_failures': sum(x['status'] != 'response' for x in responses),
              'runtime_repairs': sum(len(x['rounds'])-1 for x in records),
              'responses': responses,
              'usage': {k: sum(x['usage'][k] for x in responses)
                        for k in ('input_tokens', 'output_tokens', 'total_tokens')},
              'request_elapsed_s': round(sum(x['elapsed_s'] for x in responses), 3),
              'execution_elapsed_s': round(sum(r['execution']['elapsed_s'] for x in records for r in x['rounds']), 3)}
    experiment.validate(manifest)
    assert all(grader.audit.digest(experiment.ROOT / p) == h for p, h in
               json.loads((OUT / 'manifest.json').read_text())['files_sha256'].items())
    result.update(original_frozen_files_intact=True,
                  checked_experiment_files=len(manifest['files_sha256']),
                  checked_dependency_files=len(manifest['dependency_files_sha256']))
    grader.audit.save(OUT / 'summary.json', result)
    print(json.dumps({k: v for k, v in result.items() if k not in ('responses', 'cells')}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
