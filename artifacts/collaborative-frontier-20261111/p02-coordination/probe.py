"""Finite-predicate replay on a real development receipt. No SQL/model execution."""
import hashlib
import json
import time
from decimal import Decimal
from pathlib import Path

LANE = Path(__file__).resolve().parent
SOURCE = Path('/home/lzh/workspace/outputs/research/egab-core-research-20261016/clbench-database-20261022/pilot-v11-ordered-fixes-20261025/run/egab_experience--run-0--q-18.json')


def read_rows(observation):
    rows = []
    for line in observation.splitlines():
        cells = [cell.strip() for cell in line.split('|')]
        if len(cells) == 4 and cells[2] not in ('prc', '') and not set(cells[2]) <= {'-', '+'}:
            try:
                left = None if cells[2] == 'NULL' else Decimal(cells[2])
                right = None if cells[3] == 'NULL' else Decimal(cells[3])
            except Exception:
                continue
            rows.append({'main_cat': cells[1], 'prc': left, 'prc_usd': right})
    return rows


def update(rows):
    joint = [row for row in rows if row['prc'] is not None and row['prc_usd'] is not None]
    unequal = [row for row in joint if row['prc'] != row['prc_usd']]
    return {
        'exists_joint_nonnull': 'witnessed_true' if joint else 'open',
        'exists_unequal_pair': 'witnessed_true' if unequal else 'open',
        'exists_office_label': 'witnessed_true' if any(row['main_cat'] == 'Office Products' for row in rows) else 'open',
        'all_nonnull_pairs_have_scale_100': 'open',
        'complete_null_coverage': 'open',
    }


def main():
    start = time.perf_counter()
    raw = SOURCE.read_bytes()
    data = json.loads(raw)
    rows_empty = read_rows(data['receipts'][3]['observation'])
    rows_sample = read_rows(data['receipts'][4]['observation'])
    before = update(rows_empty)
    after = update(rows_sample)
    assert rows_empty == []
    assert len(rows_sample) == 10
    assert before['exists_joint_nonnull'] == 'open'
    assert after['exists_joint_nonnull'] == 'witnessed_true'
    assert after['all_nonnull_pairs_have_scale_100'] == 'open'
    example = {
        'input': {
            'task': data['prompt'],
            'advice_text': data['consultations'][0]['reply']['message'],
            'advice_sql': 'SELECT ttl, main_cat, prc, prc_usd FROM items_g2 LIMIT 10;',
            'actual_sql': data['actions'][3]['content'],
            'observation': data['receipts'][3]['observation'],
            'budget_remaining': data['consultations'][1]['context']['queries_remaining'],
            'hypothesis_questions': [
                {'id': 'exists_joint_nonnull', 'quantifier': 'exists', 'columns': ['prc', 'prc_usd'], 'predicate': 'both_nonnull'},
                {'id': 'exists_unequal_pair', 'quantifier': 'exists', 'columns': ['prc', 'prc_usd'], 'predicate': 'both_nonnull_and_unequal'},
            ],
            'hypothesis_generation': 'manually initialized example of constrained advice translator; not an evaluated automatic translator',
        },
        'output': {
            'state': before,
            'selected_probe': 'SELECT prc, prc_usd FROM items_g2 WHERE prc IS NOT NULL AND prc_usd IS NOT NULL AND prc <> prc_usd LIMIT 1;',
            'potential_positive_closures': ['exists_joint_nonnull', 'exists_unequal_pair'],
            'probe_executed': False,
            'selection_note': 'simple candidate covering two questions with a positive witness; not expected information gain or proof of minimum cost',
            'competitor_probe': 'original advice SQL',
        },
    }
    (LANE / 'interface-example.json').write_text(json.dumps(example, ensure_ascii=False, indent=2) + '\n')
    result = {
        'input': {'path': str(SOURCE), 'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw)},
        'json_pointers': ['/prompt', '/consultations/0/reply/message', '/actions/3', '/receipts/3', '/actions/4', '/receipts/4'],
        'scope': 'one purposefully inspected development task; factual receipt replay only',
        'filtered_empty_state': before,
        'sample_state': after,
        'observed_sample_size': len(rows_sample),
        'observed_joint_nonnull_count': sum(row['prc'] is not None and row['prc_usd'] is not None for row in rows_sample),
        'observed_pairs': [[str(row['prc']), str(row['prc_usd'])] for row in rows_sample if row['prc'] is not None and row['prc_usd'] is not None],
        'new_model_calls': 0,
        'sql_executions': 0,
        'wall_seconds': time.perf_counter() - start,
        'limitations': ['No automatic hypothesis generation evaluated.', 'No residual probe was executed.', 'The logic is standard evidence logic; no novelty or task-efficacy claim.', 'No synthetic health case is presented as natural evidence.'],
    }
    (LANE / 'raw-result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
