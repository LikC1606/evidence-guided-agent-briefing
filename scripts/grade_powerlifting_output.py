#!/usr/bin/env python3
"""Grade submitted DOTS formulas; retain the upstream verifier unchanged."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re
import zipfile

import openpyxl
import audit_scope_boundary_verifier as audit


def load(path):
    if path.stat().st_size > 4_000_000:
        raise ValueError('Workbook byte limit')
    with zipfile.ZipFile(path) as archive:
        if sum(x.file_size for x in archive.infolist()) > 30_000_000:
            raise ValueError('Workbook decompressed byte limit')
    return openpyxl.load_workbook(path, data_only=False)


def grade(path):
    book = load(path)
    original = openpyxl.load_workbook(audit.INPUT, data_only=True)
    rows = list(original['Data'].values)
    records = [dict(zip(rows[0], row)) for row in rows[1:]]
    params = audit.parameters()
    structure = {
        'data_preserved': 'Data' in book and list(book['Data'].values) == rows,
        'dots_exists': 'Dots' in book,
    }
    if not structure['dots_exists']:
        return {'exact': False, 'structure': structure, 'rows': len(records), 'reason': 'Missing Dots sheet'}
    sheet = book['Dots']
    structure['headers_exact'] = [x.value for x in sheet[1]] == audit.HEADERS
    structure['row_count_exact'] = sheet.max_row == len(records) + 1
    structure['identity_preserved'] = all(
        [sheet.cell(index, col+1).value for col in range(6)] == [record[x] for x in audit.HEADERS[:6]]
        for index, record in enumerate(records, 2))
    raw_formulas = {cell.coordinate: cell.value for line in sheet for cell in line
                    if cell.column in (7, 8) and cell.row >= 2}
    structure['all_G_H_are_formulas'] = all(isinstance(raw_formulas.get(f'{col}{row}'), str)
                                           and raw_formulas[f'{col}{row}'].startswith('=')
                                           for row in range(2, len(records)+2) for col in ('G', 'H'))
    # Removing absolute-reference markers changes no value for a fixed cell.
    # This normalization is in memory; the submitted workbook stays untouched.
    for line in sheet:
        for cell in line:
            if isinstance(cell.value, str) and cell.value.startswith('='):
                cell.value = cell.value.replace('$', '')
    mismatches, unresolved, values = [], [], []
    for index, record in enumerate(records, 2):
        total = sum(record[k] for k in audit.HEADERS[3:6])
        expected = audit.reference(record['Sex'], record['BodyweightKg'], total, params)
        result = {'row': index, 'sex': record['Sex']}
        for col, wanted, tolerance in (('G', total, .001), ('H', expected, .01)):
            try:
                actual = audit.evaluate_cell(sheet, f'{col}{index}')
                if type(actual) not in (int, float) or not math.isfinite(actual):
                    raise ValueError('Formula did not produce a finite number')
                result[col] = actual
                if abs(actual - wanted) > tolerance:
                    mismatches.append({'row': index, 'sex': record['Sex'], 'column': col,
                                       'expected': wanted, 'actual': actual})
            except Exception as exc:
                unresolved.append({'row': index, 'column': col, 'error_type': type(exc).__name__,
                                   'reason': str(exc)[:250]})
        values.append(result)
    return {'exact': all(structure.values()) and not mismatches and not unresolved,
            'structure': structure, 'rows': len(records),
            'numeric_mismatch_count': len(mismatches), 'mismatches': mismatches,
            'formula_unresolved_count': len(unresolved), 'formula_errors': unresolved,
            'wrong_score_sex_counts': dict(Counter(x['sex'] for x in mismatches if x['column'] == 'H')),
            'submitted_formula_values': values, 'output_sha256': audit.digest(path)}


def native(path, report_path):
    import pytest
    reports = []
    class Paths:
        def pytest_collection_modifyitems(self, items):
            for item in items:
                item.module.OUTPUT_FILE = str(path)
                item.module.GROUND_TRUTH_FILE = str(audit.GOLD)

        def pytest_runtest_logreport(self, report):
            if report.when == 'call' or (report.when == 'setup' and report.failed):
                reports.append({'test': report.nodeid, 'phase': report.when, 'outcome': report.outcome})
    code = pytest.main([str(audit.TESTS), '-q', '-p', 'no:cacheprovider', '--tb=short'], plugins=[Paths()])
    result = {'pass': int(code) == 0, 'returncode': int(code),
              'test_counts': dict(Counter(x['outcome'] for x in reports)), 'reports': reports,
              'formulas_and_cache_are_original_agent_output': True}
    audit.save(report_path, result)
    return result


def preflight():
    old = audit.OUT / 'outputs'
    results = {name: grade(old / (name + '.xlsx')) for name in audit.VARIANTS}
    assert results['correct']['exact'], results['correct']
    for name, expected in (('male-for-all', 10), ('zero-for-all', 20)):
        assert not results[name]['exact'] and results[name]['numeric_mismatch_count'] == expected
        assert results[name]['formula_unresolved_count'] == 0
    return {'status': 'pass', 'correct_accepted': True, 'male_for_all_rejected': True,
            'zero_for_all_rejected': True, 'control_mismatches':
            {name: r['numeric_mismatch_count'] for name, r in results.items()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workbook', nargs='?', type=Path)
    parser.add_argument('--preflight', action='store_true')
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    result = preflight() if args.preflight else grade(args.workbook)
    if args.report:
        audit.save(args.report, result)
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
