#!/usr/bin/env python3
"""Uniform secondary readout of task formulas; preserve frozen primary grades."""
import ast
import json
from pathlib import Path
import re

import openpyxl

import run_coverage_transfer_pilot as experiment

REFERENCE = re.compile(r"(?:(?:'([^']+)'|([A-Za-z_][A-Za-z0-9_ ]*))!)?(\$?[A-Za-z]{1,3}\$?\d+)(?::(\$?[A-Za-z]{1,3}\$?\d+))?")


def cell_value(book, sheet, address, seen=None):
    seen = set() if seen is None else set(seen)
    key = sheet, address
    if key in seen or len(seen) > 25:
        raise ValueError('formula cycle or depth limit')
    seen.add(key)
    value = book[sheet][address].value
    if not (isinstance(value, str) and value.startswith('=')):
        return value
    expression = value[1:].strip()
    if len(expression) > 10000:
        raise ValueError('formula size limit')
    def referenced(match):
        selected = match[1] or match[2] or sheet
        first = match[3].replace('$', '')
        if match[4]:
            last = match[4].replace('$', '')
            return [cell_value(book, selected, c.coordinate, seen) for row in book[selected][first+':'+last] for c in row]
        return cell_value(book, selected, first, seen)
    match = REFERENCE.fullmatch(expression)
    if match and not match[4]:
        return referenced(match)
    def replacement(match):
        values = referenced(match)
        if not isinstance(values, list):
            values = [values]
        if any(v is not None and type(v) not in (str, int, float) for v in values):
            raise ValueError('non-numeric formula operand')
        return repr(values if match[4] else values[0])
    rewritten = REFERENCE.sub(replacement, expression)
    def flatten(value):
        if isinstance(value, list):
            return [n for v in value for n in flatten(v)]
        return [value] if type(value) in (int, float) else []
    def compute(node):
        if isinstance(node, ast.Constant) and (node.value is None or type(node.value) in (str, int, float)):
            return node.value
        if isinstance(node, ast.List):
            return [compute(v) for v in node.elts]
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id.upper() == 'SUM' and not node.keywords:
            return sum(n for arg in node.args for n in flatten(compute(arg)))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            v = compute(node.operand)
            return v if isinstance(node.op, ast.UAdd) else -v
        if isinstance(node, ast.BinOp):
            a, b = compute(node.left), compute(node.right)
            if isinstance(node.op, ast.Add): return a+b
            if isinstance(node.op, ast.Sub): return a-b
            if isinstance(node.op, ast.Mult): return a*b
            if isinstance(node.op, ast.Div): return a/b
        raise ValueError('unsupported spreadsheet expression')
    return compute(ast.parse(rewritten, mode='eval').body)


def main():
    root = experiment.OUT
    target = root / 'formula-audit-summary.json'
    if target.exists():
        raise RuntimeError('Completed formula audit is preserved')
    manifest = json.loads((root/'manifest.json').read_text())
    experiment.base.validate(manifest)
    batch = json.loads((root/'batch-status.json').read_text())
    assert batch['status'] == 'completed' and batch['completed_trajectories'] == 9
    experiment.cell_value = cell_value
    assert experiment.compare_output(experiment.GOLD, experiment.reference())['answer_correct']
    cells = []
    for item in manifest['order']:
        folder = root/'runs'/item['cell']
        primary = json.loads((folder/'result.json').read_text())
        result = experiment.grade(folder/'work')
        row = {**item, **result,
               'primary_answer_correct': primary['answer_correct'],
               'primary_unresolved_formula_cells': primary.get('unresolved_formula_cells', []),
               'output_sha256': experiment.base.digest(folder/'work/output.xlsx') if (folder/'work/output.xlsx').is_file() else None}
        experiment.base.save(folder/'formula-audit.json', row)
        cells.append(row)
    groups = {}
    for c in 'ABC':
        selected = [row for row in cells if row['condition'] == c]
        groups[c] = {'completed': len(selected), **{k: sum(row[k] for row in selected) for k in
            ('coverage_correct', 'aggregates_correct', 'totals_correct', 'answer_correct', 'full_process_success')},
            'primary_unresolved_formula_cells': sum(len(row['primary_unresolved_formula_cells']) for row in selected),
            'remaining_unresolved_formula_cells': sum(len(row.get('unresolved_formula_cells', [])) for row in selected)}
    passed = groups['C']['full_process_success'] >= 2 and all(groups[c]['full_process_success'] <= 1 for c in 'AB')
    result = {'status': 'completed', 'grading_scope': 'post-output formula support amendment; all nine outputs uniformly regraded',
              'groups': groups, 'positive_transfer_gate': passed,
              'baseline_ceiling_or_no_observed_gain': any(groups[c]['full_process_success'] >= 2 for c in 'AB'),
              'input_modified': False, 'model_feedback': False, 'new_model_calls': 0,
              'primary_grades_preserved': True, 'cells': cells,
              'audit_script_sha256': experiment.base.digest(Path(__file__)),
              'amendment_sha256': experiment.base.digest(experiment.ROOT/'docs/coverage-transfer-formula-audit-20261010.md')}
    experiment.base.save(target, result)
    print(json.dumps({k: result[k] for k in ('status', 'groups', 'positive_transfer_gate', 'baseline_ceiling_or_no_observed_gain')}))


if __name__ == '__main__':
    main()
