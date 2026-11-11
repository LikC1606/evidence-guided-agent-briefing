"""CPU interface probe against reviewed public MRSQLGen code; no natural task efficacy."""
import ast
import hashlib
import json
import pathlib
import sqlite3
import time

ROOT = pathlib.Path(__file__).resolve().parent
INPUTS = ['mr_checker_interface.py', 'mr_basic_checker.py', 'mr_checker_factory.py', 'mr_bug_detector.py']
ns = {}
started = time.perf_counter()
for filename in INPUTS:
    tree = ast.parse((ROOT / filename).read_text())
    # Only remove package-relative imports; use the actual reviewed class/factory definitions.
    tree.body = [node for node in tree.body if not (
        isinstance(node, ast.ImportFrom) and (node.level or (node.module or '').startswith('app.'))
    )]
    exec(compile(ast.fix_missing_locations(tree), filename, 'exec'), ns)

con = sqlite3.connect(':memory:')
def run(sql):
    try:
        rows = con.execute(sql).fetchall()
        return rows, len(rows), ''
    except sqlite3.Error as exc:
        return [], -1, str(exc)

cases = [
    ('valid_equal_control', 'SELECT 1', ['SELECT 1']),
    ('valid_mismatch_control', 'SELECT 1', ['SELECT 2']),
    ('valid_target_bad_mutant', 'SELECT 1', ['SELECT missing_column']),
    ('bad_target_bad_mutant', 'SELECT missing_column', ['SELECT missing_column']),
    ('no_mutants', 'SELECT 1', []),
    ('one_equal_one_error', 'SELECT 1', ['SELECT 1', 'SELECT missing_column']),
]
results = []
for name, original, variants in cases:
    target = run(original)
    mutants = [run(s) for s in variants]
    detector = ns['BugDetector']('basic', target, mutants, 'SELECT', ['equivalent'] * len(mutants), False, 0.8)
    detected, relation_results = detector.check_bug()
    effective = sum(type(v) is bool for v in relation_results)
    results.append({
        'name': name, 'original_sql': original, 'variant_sql': variants,
        'target_result': target, 'mutant_results': mutants,
        'relation_results': relation_results, 'effective_relations': effective,
        'public_code_is_hallucination': detected,
        'interpretation': 'UNKNOWN: no evaluable relation' if not effective else 'ordinary evaluable control',
    })
raw = {
    'purpose': 'Public verifier interface behavior only; authored SQLite boundary inputs, not natural traces or efficacy.',
    'inputs': {n: hashlib.sha256((ROOT / n).read_bytes()).hexdigest() for n in INPUTS + ['probe.py']},
    'sqlite_version': sqlite3.sqlite_version, 'threshold': 0.8, 'results': results,
    'no_evaluable_cases': sum(r['effective_relations'] == 0 for r in results),
    'no_evaluable_returning_no_hallucination': sum(r['effective_relations'] == 0 and not r['public_code_is_hallucination'] for r in results),
    'elapsed_seconds': time.perf_counter() - started,
    'model_calls': 0, 'gpu_calls': 0, 'independence': 'Six authored API cases, not six independent natural failures; no task outcome labels.',
}
(ROOT / 'raw-result.json').write_text(json.dumps(raw, ensure_ascii=False, indent=2) + '\n')
print(json.dumps({k: v for k, v in raw.items() if k not in ('inputs', 'results')}, ensure_ascii=False, indent=2))
