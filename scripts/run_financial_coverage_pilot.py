#!/usr/bin/env python3
"""Frozen four-condition, twelve-trajectory spreadsheet coverage development pilot."""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import os
from pathlib import Path
import random
import re
import shutil
import subprocess
import time

import openpyxl

import analyze_financial_record_coverage as recovery
from regrade_archived_semantic_outputs import combined
import run_specification_skill_tictoc as transport

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'artifacts/financial-coverage-pilot-20261010'
SOURCE = recovery.INPUT.parent.parent
PROTOCOL = ROOT / 'docs/financial-coverage-pilot-protocol-20261010.md'
IMAGE = 'localhost/egab-financial-coverage:20261010'
SYSTEM = '''You are a data analysis agent with a Python execution tool. Work in /root.
The original task files are /root/data.xlsx and /root/background.pdf. The input files are read-only.
You have Python 3.10, its standard library, openpyxl 3.1.5, pandas 2.2.3 and pypdf 5.1.0.
Other tools mentioned in supplied documents are unavailable. No network, tests, reference answers or graders are accessible.
Each tool call executes Python in a fresh process; files in /root persist between calls.
Return exactly one JSON object per response: {"action":"python","code":"complete Python source"}
to run Python and receive stdout/stderr, or {"action":"finish"} when the requested files are saved.
You have at most 6 responses, at most 6144 output tokens per response, and 90 seconds per tool execution.
Tool output is truncated at 10000 bytes per stream. You can inspect data, write code and intermediate files, and revise using execution outputs.
Solve the original task and save answer.txt in its requested format.
For independent reproducibility, also save /root/analysis.json with the values actually used in your computation:
{"records":[[turn_number,game_number,roll1,roll2,roll3,roll4,roll5,roll6],...],
"game_scores":{"game_number":numeric_score,...},"wins":{"player1":integer,"player2":integer,"ties":integer}}.
These saved intermediates receive no correctness feedback during the run. Supplied skill material follows verbatim.'''

GENERIC = '''Analysis quality check
1. Read the task and background carefully before coding. Identify the requested result, relevant definitions, scoring conventions, and output format; do not silently replace the stated problem with a simpler calculation.
2. Plan the analysis in clear steps. Use appropriate libraries, inspect representative examples, and verify that the chosen operations implement the intended calculations. Prefer a short reproducible program over unsupported mental arithmetic.
3. Check intermediate results before preparing the answer. Test a few small examples by hand, review comparisons and tie handling, and verify arithmetic and units. Investigate unexpected values rather than hiding errors behind convenient defaults.
4. Review code for indexing mistakes, inconsistent variable meanings, and incorrect ordering. Preserve the original input and save computations needed to explain the result. Avoid accidental changes caused by spreadsheet exports or formula handling.
5. Confirm that the saved answer follows the requested format and matches your computed result. Keep each verification tied to the stated requirements. If a problem remains unresolved, describe the limitation honestly. Do not present an unverified number as a reliable conclusion.
'''

COVERAGE = '''Input record coverage check
1. Before computing, derive the record fields, identifiers, and any checkable counts, identifier ranges, or group sizes from the task and background. Use constraints supported by the source; do not invent completeness requirements.
2. Compare the extracted records against those constraints. Missing identifiers, incomplete groups, or inconsistent counts trigger an investigation before producing the final calculation. A rectangular region selected by a header is only a candidate data region.
3. When coverage fails, inspect other populated cells in the workbook, including areas outside that region and other worksheets. Look for records that were displaced, without treating arbitrary numbers or explanatory examples as additional observations.
4. Validate candidates against the record fields, data types, identifiers, and group relationships. Merge only source records consistent with the gap, retaining their cell provenance. Do not guess missing values, fill with zero, or silently treat an incomplete group as complete.
5. Recheck identifier uniqueness and all supported coverage constraints after merging. Compute only after reconciliation, or report remaining gaps and their effect on the requested result. Finding an anomaly is not completion; the extracted dataset must satisfy the checks.
'''


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def records_in(path):
    book = openpyxl.load_workbook(path, data_only=True, read_only=True)
    records = []
    for sheet in book:
        for row in sheet.values:
            for start in range(len(row)-7):
                record = recovery.valid_record(list(row[start:start+8]))
                if record:
                    turn, game, rolls = record
                    records.append((turn, game, *rolls))
    book.close()
    return sorted(records)


def sandbox(code, work, folder, image_id):
    folder.mkdir(parents=True, exist_ok=True)
    target = work / f'tool-{folder.name}.py'
    target.write_text(code)
    name = f'egab-coverage-{os.getpid()}-{work.parent.name}-{folder.name}'
    command = ['docker', 'run', '--rm', '--name', name, '--read-only', '--network=none',
               '--memory=1g', '--pids-limit=64', '--cap-drop=ALL',
               '--security-opt=no-new-privileges', '--tmpfs', '/tmp:rw,size=64m',
               '-v', f'{work}:/root:rw', '-v', f'{work.parent / "input.xlsx"}:/root/data.xlsx:ro',
               '-v', f'{SOURCE / "environment/background.pdf"}:/root/background.pdf:ro',
               '-e', 'PYTHONDONTWRITEBYTECODE=1', '-w', '/root', image_id,
               'python', f'/root/{target.name}']
    start = time.monotonic()
    with (folder / 'stdout.txt').open('w') as stdout, (folder / 'stderr.txt').open('w') as stderr:
        process = subprocess.Popen(command, stdout=stdout, stderr=stderr)
        try:
            returncode = process.wait(timeout=90)
        except subprocess.TimeoutExpired:
            subprocess.run(['docker', 'rm', '-f', name], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=10)
            process.kill()
            process.wait()
            returncode = 124
    result = {'returncode': returncode, 'elapsed_s': round(time.monotonic()-start, 3)}
    for kind in ('stdout', 'stderr'):
        with (folder / f'{kind}.txt').open('rb') as stream:
            chunk = stream.read(10001)
        result[kind] = chunk[:10000].decode(errors='replace')
        result[kind + '_truncated'] = len(chunk) > 10000
    save(folder / 'execution.json', result)
    return result


def prepare():
    path = OUT / 'manifest.json'
    if path.exists():
        return json.loads(path.read_text())
    OUT.mkdir(parents=True, exist_ok=True)
    original = records_in(recovery.INPUT)
    assert len(original) == 6000 and len(set(r[0] for r in original)) == 6000
    inputs = OUT / 'inputs'
    inputs.mkdir(exist_ok=True)
    shutil.copyfile(recovery.INPUT, inputs / 'original.xlsx')
    book = openpyxl.load_workbook(recovery.INPUT)
    sheet = book['Data']
    header_row = next(row[0].row for row in sheet.iter_rows() if any(c.value == 'Turn number' for c in row))
    for offset, record in enumerate(original, header_row+1):
        for column, value in enumerate(record, 3):
            sheet.cell(offset, column).value = value
    for row in sheet.iter_rows(min_row=37, max_row=37, min_col=14, max_col=21):
        for cell in row:
            cell.value = None
    book.save(inputs / 'normalized.xlsx')
    book.close()
    assert records_in(inputs / 'normalized.xlsx') == original
    save(OUT / 'layout-equivalence.json', {
        'record_multisets_identical': True, 'record_count': len(original),
        'original_sha256': digest(recovery.INPUT), 'normalized_sha256': digest(inputs / 'normalized.xlsx'),
        'transformation': 'Sort all original records by identifier in the existing eight-column table; clear the displaced source cells; keep background.pdf unchanged.',
        'changes_values': False})
    skill_path = recovery.ROOT / 'observed-xlsx-skill.json'
    skill = json.loads(skill_path.read_text())[0]['skill_text']
    assert abs(len(GENERIC.split()) / len(COVERAGE.split()) - 1) <= .10
    task = (SOURCE / 'task.md').read_text().split('\n---\n', 1)[1].strip()
    for condition in 'ABCD':
        added = GENERIC if condition == 'B' else COVERAGE if condition == 'C' else ''
        material = skill + ('\n\n' + added if added else '')
        (OUT / 'materials').mkdir(exist_ok=True)
        (OUT / 'prompts').mkdir(exist_ok=True)
        (OUT / 'materials' / f'{condition}.txt').write_text(material)
        (OUT / 'prompts' / f'{condition}.txt').write_text(task + '\n\nAvailable skill material:\n' + material)
    assert (OUT / 'prompts/A.txt').read_bytes() == (OUT / 'prompts/D.txt').read_bytes()
    build = OUT / 'image'
    build.mkdir(exist_ok=True)
    assert list((build / 'wheels').glob('*.whl')), 'Download Python 3.10 wheels before preparation'
    (build / 'Dockerfile').write_text('FROM localhost/egab-specification-pilot:20261009\n'
        'COPY wheels /opt/wheels\n'
        'RUN python -m pip install --no-index --find-links=/opt/wheels openpyxl==3.1.5 pandas==2.2.3 pypdf==5.1.0\n')
    with (build / 'build.log').open('w') as log:
        subprocess.run(['docker', 'build', '-t', IMAGE, str(build)], stdout=log,
                       stderr=subprocess.STDOUT, check=True, timeout=300)
    image_id = subprocess.check_output(['docker', 'image', 'inspect', '--format', '{{.Id}}', IMAGE], text=True).strip()
    base, model, _ = transport.provider.configured_provider()
    assert base == 'http://47.114.62.223/v1' and model == 'gpt-6.1-sol'
    order, generator = [], random.Random(20261010)
    for repeat in range(1, 4):
        conditions = list('ABCD')
        generator.shuffle(conditions)
        order.extend({'repeat': repeat, 'condition': c, 'cell': f'r{repeat}-{c}'} for c in conditions)
    manifest = {'base_url': base, 'model': model, 'wire_api': 'responses', 'stream': True,
                'reasoning_effort': 'low', 'max_output_tokens': 6144, 'max_rounds': 6,
                'planned_trajectories': 12, 'independent_tasks': 1, 'harness': 'local_multiturn_python_json_actions',
                'system': SYSTEM, 'image_id': image_id, 'cpu_quota': None, 'order': order,
                'extra_material_words': {'B': len(GENERIC.split()), 'C': len(COVERAGE.split())},
                'transport_retry': {'only_code': 'gateway_concurrency_limit', 'empty_output_only': True,
                                    'max_extra_attempts': 2, 'delay_s': 20}}
    files = [Path(__file__), PROTOCOL, Path(recovery.__file__),
             ROOT / 'scripts/regrade_archived_semantic_outputs.py', Path(transport.__file__),
             Path(transport.provider.__file__), ROOT / 'scripts/run_penguins_prior_pilot.py',
             skill_path, recovery.INPUT, SOURCE / 'environment/background.pdf', SOURCE / 'task.md',
             build / 'Dockerfile', *list((build / 'wheels').glob('*.whl')), OUT / 'layout-equivalence.json',
             *inputs.glob('*.xlsx'), *(OUT / 'materials').glob('*.txt'), *(OUT / 'prompts').glob('*.txt')]
    manifest['files_sha256'] = {str(p.relative_to(ROOT)): digest(p) for p in files}
    save(path, manifest)
    return manifest


def validate(manifest):
    for name, expected in manifest['files_sha256'].items():
        if digest(ROOT / name) != expected:
            raise RuntimeError('Frozen file changed: ' + name)


def safe_read(path, cap):
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > cap:
        raise ValueError('missing, oversized or symlinked output')
    return path.read_text()


def grade(work):
    original = records_in(recovery.INPUT)
    games = collections.defaultdict(list)
    for turn, game, *rolls in original:
        games[game].append(rolls)
    scores = {str(game): combined(*rolls) for game, rolls in games.items()}
    expected_wins = dict(player1=739, player2=716, ties=45)
    result = {'coverage_correct': False, 'scores_correct': False, 'wins_correct': False,
              'answer_correct': False, 'full_process_success': False}
    try:
        text = safe_read(work / 'answer.txt', 100).strip()
        result.update(answer_text=text, answer_correct=bool(re.fullmatch(r'[+-]?\d+', text)) and int(text) == 23)
    except (ValueError, UnicodeError) as error:
        result['answer_error'] = type(error).__name__
    try:
        data = json.loads(safe_read(work / 'analysis.json', 2_000_000))
        records = data.get('records', [])
        if not isinstance(records, list) or any(not isinstance(r, list) or len(r) != 8
            or any(type(v) not in (int, float) or not float(v).is_integer() for v in r) for r in records):
            raise ValueError('invalid records schema')
        submitted = [tuple(map(int, r)) for r in records]
        expected, observed = collections.Counter(original), collections.Counter(submitted)
        result.update(record_count=len(submitted), coverage_correct=observed == expected,
                      missing_records=sum((expected-observed).values()),
                      extra_records=sum((observed-expected).values()),
                      missing_ids=sorted({r[0] for r in expected-observed}),
                      shifted_record_in_saved_records=original[14] in observed)
        reported = data.get('game_scores', {})
        if not isinstance(reported, dict):
            raise ValueError('invalid game_scores schema')
        wrong = [k for k, v in reported.items() if k in scores and (type(v) not in (int, float) or v != scores[k])]
        result.update(scores_correct=reported == scores, reported_games=len(reported),
                      missing_games=len(set(scores)-set(reported)), wrong_reported_games=len(wrong),
                      wrong_game_examples={k: {'reported': reported[k], 'expected': scores[k]} for k in wrong[:8]},
                      wins_correct=data.get('wins') == expected_wins, reported_wins=data.get('wins'))
    except (ValueError, UnicodeError, TypeError, AttributeError, OverflowError) as error:
        result['analysis_error'] = type(error).__name__
    result['full_process_success'] = all(result[k] for k in ('coverage_correct', 'scores_correct', 'wins_correct', 'answer_correct'))
    return result


def preflight(manifest):
    path = OUT / 'preflight.json'
    if path.exists():
        return json.loads(path.read_text())
    folder = OUT / 'preflight'
    work = folder / 'work'
    work.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(OUT / 'inputs/original.xlsx', folder / 'input.xlsx')
    probe = '''import json, openpyxl, pandas, pypdf
from pypdf import PdfReader
w=openpyxl.load_workbook('/root/data.xlsx',read_only=True,data_only=True)
print(json.dumps({'libraries':[openpyxl.__version__,pandas.__version__,pypdf.__version__],
'worksheets':w.sheetnames,'pdf_characters':sum(len(p.extract_text()) for p in PdfReader('/root/background.pdf').pages)}))
w.close()
'''
    execution = sandbox(probe, work, folder / 'tool-smoke', manifest['image_id'])
    assert execution['returncode'] == 0, execution
    assert json.loads(execution['stdout'])['libraries'] == ['3.1.5', '2.2.3', '5.1.0']
    # Grade a deterministic full-input reference artifact; it is never exposed to an agent.
    original = records_in(recovery.INPUT)
    games = collections.defaultdict(list)
    for turn, game, *rolls in original:
        games[game].append(rolls)
    (work / 'answer.txt').write_text('23\n')
    save(work / 'analysis.json', {'records': original, 'game_scores': {str(k): combined(*v) for k,v in games.items()},
                                'wins': dict(player1=739, player2=716, ties=45)})
    reference = grade(work)
    assert reference['full_process_success']
    save(path, {'status': 'pass', 'execution': execution, 'reference_grade': reference})
    return json.loads(path.read_text())


def run_cell(item, manifest):
    folder = OUT / 'runs' / item['cell']
    if (folder / 'result.json').exists():
        return json.loads((folder / 'result.json').read_text())
    work = folder / 'work'
    work.mkdir(parents=True, exist_ok=True)
    filename = 'normalized.xlsx' if item['condition'] == 'D' else 'original.xlsx'
    shutil.copyfile(OUT / 'inputs' / filename, folder / 'input.xlsx')
    messages = [{'role': 'system', 'content': manifest['system']},
                {'role': 'user', 'content': (OUT / 'prompts' / f'{item["condition"]}.txt').read_text()}]
    rounds, status = [], 'budget_exhausted'
    for number in range(1, manifest['max_rounds']+1):
        target = folder / f'round-{number}'
        transport.OUT = OUT
        response = transport.request(target / 'response.json', messages, manifest)
        if response.get('response_model') != manifest['model']:
            raise RuntimeError('Response model differs from frozen label')
        text = response['text']
        record = {'round': number, 'usage': response['usage'], 'request_elapsed_s': response['elapsed_s'],
                  'response_model': response['response_model']}
        rounds.append(record)
        try:
            body = re.sub(r'^```(?:json)?\s*\n|\n```\s*$', '', text.strip())
            action = json.loads(body)
            if action.get('action') == 'finish':
                record['action'] = 'finish'
                status = 'agent_finished'
                break
            if action.get('action') != 'python' or not isinstance(action.get('code'), str):
                raise ValueError('invalid action')
            record['action'] = 'python'
            execution = sandbox(action['code'], work, target, manifest['image_id'])
            record['execution'] = execution
            feedback = 'Python tool result:\n' + json.dumps(execution, ensure_ascii=False)
        except (ValueError, TypeError, AttributeError):
            record['action'] = 'invalid_action'
            feedback = 'Action parse error. Return exactly one JSON object with action python and code, or action finish.'
        save(target / 'round.json', record)
        messages += [{'role': 'assistant', 'content': text}, {'role': 'user', 'content': feedback}]
    result = {**item, 'status': status, 'rounds': rounds, **grade(work)}
    save(folder / 'result.json', result)
    return result


def summarize(manifest):
    cells = [json.loads(p.read_text()) for item in manifest['order']
             if (p := OUT / 'runs' / item['cell'] / 'result.json').exists()]
    groups = {}
    for c in 'ABCD':
        selected = [r for r in cells if r['condition'] == c]
        rounds = [r for row in selected for r in row['rounds']]
        groups[c] = {'completed': len(selected), **{key: sum(r[key] for r in selected) for key in
                     ('coverage_correct', 'scores_correct', 'wins_correct', 'answer_correct', 'full_process_success')},
                     'successful_responses': len(rounds),
                     'input_tokens': sum(r['usage'].get('input_tokens', 0) for r in rounds),
                     'output_tokens': sum(r['usage'].get('output_tokens', 0) for r in rounds)}
    completed = len(cells) == 12
    passed = completed and all(groups['C'][k] >= 2 and groups['A'][k] <= 1 and groups['B'][k] <= 1
                              for k in ('coverage_correct', 'full_process_success')) and groups['D']['full_process_success'] >= 2
    summary = {'status': 'completed' if completed else 'incomplete', 'completed_trajectories': len(cells),
               'planned_trajectories': 12, 'groups': groups, 'screening_gate_passed': passed,
               'next_action': 'one_new_task_validation' if passed else 'pause_expansion_and_explain_failures' if completed else 'finish_frozen_batch',
               'independent_tasks': 1, 'development_case_only': True}
    save(OUT / 'batch-status.json', summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true')
    args = parser.parse_args()
    manifest = prepare()
    validate(manifest)
    preflight(manifest)
    print(json.dumps({'prepared': True, 'preflight': 'pass', 'order': manifest['order'],
                      'extra_material_words': manifest['extra_material_words']}), flush=True)
    if args.run:
        try:
            for item in manifest['order']:
                result = run_cell(item, manifest)
                summarize(manifest)
                print(json.dumps({k: result[k] for k in ('cell', 'status', 'coverage_correct', 'scores_correct',
                    'answer_correct', 'full_process_success')}), flush=True)
        except RuntimeError as error:
            summary = summarize(manifest)
            summary.update(status='stopped', reason=str(error))
            save(OUT / 'batch-status.json', summary)
            print(json.dumps({'status': 'stopped', 'reason': str(error)}), flush=True)
            return 2
        validate(manifest)
        print(json.dumps(summarize(manifest)), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
