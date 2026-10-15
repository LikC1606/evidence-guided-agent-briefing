#!/usr/bin/env python3
"""Check submitted record constraints, without a workbook, scores or reference answer."""
from collections import Counter
import json
import math
from pathlib import Path


def inspect_records(data, spec):
    if not isinstance(data, dict) or not isinstance(data.get('records'), list):
        return {'status': 'fail', 'issues': ['records_must_be_a_list']}
    records = data['records']
    width = 2 + spec['rolls_per_turn']
    invalid = []
    turns, games = [], []
    for index, row in enumerate(records):
        valid = isinstance(row, list) and len(row) == width
        if valid:
            valid = all(type(v) in (int, float) and math.isfinite(v) and float(v).is_integer() for v in row)
        if valid:
            valid = (spec['turn_first'] <= row[0] <= spec['turn_last'] and
                     spec['game_first'] <= row[1] <= spec['game_last'] and
                     all(spec['die_first'] <= v <= spec['die_last'] for v in row[2:]))
        if not valid:
            invalid.append(index)
            continue
        turns.append(int(row[0])); games.append(int(row[1]))
    turn_counts, game_counts = Counter(turns), Counter(games)
    missing_turns = sorted(set(range(spec['turn_first'], spec['turn_last'] + 1)) - set(turn_counts))
    missing_games = sorted(set(range(spec['game_first'], spec['game_last'] + 1)) - set(game_counts))
    duplicates = sorted(k for k, n in turn_counts.items() if n > 1)
    incomplete = sorted(k for k, n in game_counts.items() if n != spec['turns_per_game'])
    issues = []
    for name, condition in (
        ('record_count', len(records) != spec['expected_turns']),
        ('invalid_records', bool(invalid)), ('missing_turn_ids', bool(missing_turns)),
        ('duplicate_turn_ids', bool(duplicates)), ('missing_game_ids', bool(missing_games)),
        ('incomplete_game_groups', bool(incomplete))):
        if condition:
            issues.append(name)
    result = {'status': 'fail' if issues else 'pass', 'issues': issues,
              'observed_records': len(records), 'expected_records': spec['expected_turns'],
              'observed_games': len(game_counts), 'expected_games': spec['expected_games']}
    for name, values in (('invalid_record_indices', invalid), ('missing_turn_ids', missing_turns),
                         ('missing_game_ids', missing_games), ('duplicate_turn_ids', duplicates),
                         ('incomplete_game_ids', incomplete)):
        result[name + '_count'] = len(values)
        result[name] = values[:30]
        result[name + '_truncated'] = len(values) > 30
    return result


def inspect_work(work, spec):
    path = Path(work) / 'analysis.json'
    if not path.exists() and not path.is_symlink():
        return {'status': 'not_available', 'issues': ['analysis_json_not_saved']}
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 2_000_000:
        return {'status': 'fail', 'issues': ['analysis_json_invalid_file']}
    try:
        return inspect_records(json.loads(path.read_text()), spec)
    except (ValueError, UnicodeError, OSError, OverflowError):
        return {'status': 'fail', 'issues': ['analysis_json_unreadable']}


def answer_saved(work):
    path = Path(work) / 'answer.txt'
    return not path.is_symlink() and path.is_file() and 0 < path.stat().st_size <= 100
