#!/usr/bin/env python3
"""Audit frozen public diagnostic receipts; no model or scientific runtime calls.

This is evidence triage, not a rerun of a diagnostic agent or a repair benchmark.
Only manifest diagnosis/code is read; evaluator labels and endpoint scores are not.
"""
import ast
import hashlib
import json
from collections import Counter
from pathlib import Path


ROOT = Path('/home/lzh/workspace/projects/agents/research/egab')
MANIFEST = ROOT / 'history/paper/analysis/results/prior_diagnosis_recipe_raw/manifest.json'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    raw = MANIFEST.read_bytes()
    manifest = json.loads(raw)
    states = []
    for state in ('fallback', 'neighbor', 'working'):
        cells = [c for c in manifest['cells'] if c['state'] == state]
        programs = []
        prefixes = []
        for cell in cells:
            content = cell['payload']['messages'][1]['content']
            prefix = content.split('\n\nOptional material:', 1)[0]
            prefixes.append(prefix)
            programs.append(prefix.split('Current feature program:\n', 1)[1])
        program = programs[0]
        tree = ast.parse(program)
        diagnosis = json.loads(manifest['diagnosis'][state])
        trace = diagnosis.get('feature_call_trace', {})
        api_errors = [
            {'boundary': name, 'calls': value['calls'], 'errors': value['errors'],
             'first_errors': value.get('first_errors', [])}
            for name, value in trace.items() if value.get('errors', 0)
        ]
        helper_rows = diagnosis.get('neighbor_probe', {}).get('rows', [])
        helper_errors = [r['raw_caught_error'] for r in helper_rows if r.get('raw_caught_error')]
        observed_errors = [e for row in api_errors for e in row['first_errors']] + helper_errors
        states.append({
            'state': state,
            'frozen_cells': len(cells),
            'unique_programs': len(set(programs)),
            'task_and_program_equal_across_arms': len(set(prefixes)) == 1,
            'program_sha256': digest(program.encode()),
            'ast_try_blocks': sum(isinstance(n, ast.Try) for n in ast.walk(tree)),
            'training_all_zero_columns': diagnosis['feature_diagnostics']['training_all_zero_columns'],
            'existing_api_trace_errors': api_errors,
            'existing_helper_probe_rows': len(helper_rows),
            'existing_helper_error_counts': dict(Counter(helper_errors)),
            'native_diagnostic_error_signature_present': bool(observed_errors),
            'signature_kind': sorted(set(e.split(':', 1)[0] for e in observed_errors)),
        })
    archived = MANIFEST.parent
    result = {
        'status': 'completed_read_only_receipt_audit',
        'source_path': str(MANIFEST),
        'source_sha256': digest(raw),
        'independent_states': len(states),
        'frozen_request_cells_not_independent_states': len(manifest['cells']),
        'states': states,
        'summary': {
            'zero_column_heuristic_flags': sum(s['training_all_zero_columns'] > 0 for s in states),
            'states_with_existing_native_error_signature': sum(s['native_diagnostic_error_signature_present'] for s in states),
            'working_control_flagged_by_zero_column_heuristic': next(s for s in states if s['state'] == 'working')['training_all_zero_columns'] > 0,
            'working_control_has_existing_error_signature': next(s for s in states if s['state'] == 'working')['native_diagnostic_error_signature_present'],
        },
        'archived_raw_files_present': {
            name: (archived / name).is_file()
            for name in ('runs.jsonl', 'preflight.json', 'realization_and_case_audit.json', 'assets/agent_data.json')
        },
        'model_calls': 0,
        'gpu_calls': 0,
        'scientific_environment_executions': 0,
        'evaluator_labels_read': False,
        'endpoint_scores_read': False,
        'interpretation': 'Two defective selected seeds already have native diagnostic signatures in the frozen public manifest. This is not new logger/agent accuracy, cost, repair, or endpoint evidence; original scientific execution was not repeated.',
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
