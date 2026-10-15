#!/usr/bin/env python3
"""Six DOTS program trajectories, graded from the submitted formulas."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import random
import re
import shutil
import subprocess
import time

import et_xmlfile
import openpyxl
import grade_powerlifting_output as grader
import run_specification_skill_tictoc as previous

audit = grader.audit
shared, provider = previous.shared, previous.provider
ROOT = shared.ROOT
OUT = ROOT / 'artifacts/powerlifting-prior-20261010'
PROTOCOL = ROOT / 'docs/powerlifting-prior-protocol-20261010.md'
CONDITIONS = 'AGR'
IMAGE = 'localhost/egab-specification-pilot:20261009'
SYSTEM = (
    'Return one complete Python program, optionally in one python code fence. '
    'The program runs in /root with Python 3.10, standard library and openpyxl 3.1.5, '
    'no network, 1 GiB memory, 64 processes and 90 seconds. '
    'Read /root/data/openipf.xlsx and /root/data/data-readme.md; modify and save the same workbook. '
    'Tests, reference outputs and evaluators are unavailable. Only runtime errors or unreadable '
    'workbooks can trigger a revised program, with no correctness feedback. '
    'Use local worksheet cell references (A1 or $A$1), numeric/string literals, basic arithmetic '
    'and SUM, IF, MIN, MAX, ROUND for the G/H formulas. Do not use other spreadsheet functions, '
    'external references or macros. Final scores use three decimal places; preserve precision '
    'of any calculation constants. Links are source identifiers; their text is available only '
    'when reproduced inline. Any supplied prior material is reproduced verbatim.')


def validate(manifest):
    for name, expected in manifest['files_sha256'].items():
        if audit.digest(ROOT / name) != expected:
            raise RuntimeError('Frozen experiment file changed: ' + name)
    for name, expected in manifest['dependency_files_sha256'].items():
        if audit.digest(Path(name)) != expected:
            raise RuntimeError('Frozen dependency changed: ' + name)


def sandbox(work, code, manifest):
    work.mkdir(parents=True, exist_ok=True)
    data = work / 'data'
    data.mkdir(exist_ok=True)
    shutil.copyfile(audit.INPUT, data / 'openipf.xlsx')
    shutil.copyfile(audit.SOURCE / 'environment/data-readme.md', data / 'data-readme.md')
    (work / 'program.py').write_text(code)
    name = 'egab-dots-' + audit.digest(work / 'program.py')[:10] + '-' + str(os.getpid())
    command = ['docker', 'run', '--rm', '--name', name, '--read-only', '--network=none',
               '--memory=1g', '--pids-limit=64', '--cap-drop=ALL', '--security-opt=no-new-privileges',
               '--tmpfs', '/tmp:rw,size=64m', '-v', f'{work}:/root:rw',
               '-e', 'PYTHONPATH=/opt/egabdeps', '-w', '/root']
    for package, directory in manifest['dependency_directories'].items():
        command.extend(['-v', f'{directory}:/opt/egabdeps/{package}:ro'])
    command.extend([manifest['image_id'], 'python', '/root/program.py'])
    started = time.monotonic()
    with (work / 'stdout.txt').open('w') as stdout, (work / 'stderr.txt').open('w') as stderr:
        process = subprocess.Popen(command, stdout=stdout, stderr=stderr)
        try:
            returncode = process.wait(timeout=90)
        except subprocess.TimeoutExpired:
            subprocess.run(['docker', 'rm', '-f', name], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=10)
            process.kill()
            process.wait()
            returncode = 124
    result = {'returncode': returncode, 'elapsed_s': round(time.monotonic()-started, 3),
              'output_loadable': False}
    for kind in ('stdout', 'stderr'):
        with (work / f'{kind}.txt').open('rb') as stream:
            result[kind] = stream.read(3000).decode(errors='replace')
    try:
        grader.load(data / 'openipf.xlsx').close()
        result['output_loadable'] = True
    except Exception as exc:
        result['workbook_error_type'] = type(exc).__name__
    audit.save(work / 'execution.json', result)
    return result


def prepare():
    path = OUT / 'manifest.json'
    if path.exists():
        return json.loads(path.read_text())
    old = json.loads((audit.OUT / 'manifest.json').read_text())
    for name, value in old['files_sha256'].items():
        assert audit.digest(ROOT / name) == value
    assert openpyxl.__version__ == '3.1.5'
    dependencies = {name: str(Path(module.__file__).resolve().parent)
                    for name, module in (('openpyxl', openpyxl), ('et_xmlfile', et_xmlfile))}
    image_id = subprocess.check_output(['docker', 'image', 'inspect', '--format', '{{.Id}}', IMAGE],
                                       text=True).strip()
    base, model, _ = provider.configured_provider()
    assert base == 'http://47.114.62.223/v1' and model == 'gpt-6.1-sol'
    body = audit.SKILL.read_text()
    start, end = body.index('## Dynamic Objective Team Scoring'), body.index('## IPF Good Lift Coefficient')
    materials = {'A': '', 'G': (ROOT / 'artifacts/entity-evidence-prior-20261009/materials/G.txt').read_text(),
                 'R': body[start:end]}
    assert len(materials['G'].split()) == 99
    original = (audit.SOURCE / 'task.md').read_text().split('\n---\n', 1)[1].strip()
    rows = list(openpyxl.load_workbook(audit.INPUT, data_only=True)['Data'].values)
    records = [dict(zip(rows[0], row)) for row in rows[1:]]
    preview = [record for sex in ('M', 'F') for record in [r for r in records if r['Sex'] == sex][:2]]
    common = (original + '\n\nCommon input inspection (same in all groups):\n'
              + json.dumps({'headers': rows[0], 'rows': len(records),
                            'examples': [{key: row[key] for key in audit.HEADERS[:6]} for row in preview]},
                           ensure_ascii=False, indent=2)
              + '\n\nOriginal data-readme.md (complete, verbatim):\n'
              + (audit.SOURCE / 'environment/data-readme.md').read_text())
    target = OUT / 'common-prompt.txt'
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(common)
    for c, material in materials.items():
        p = OUT / 'materials' / f'{c}.txt'
        p.parent.mkdir(exist_ok=True)
        p.write_text(material)
        prompt = OUT / 'prompts' / f'{c}.txt'
        prompt.parent.mkdir(exist_ok=True)
        prompt.write_text(common + ('\n\nAvailable prior material (verbatim):\n' + material if material else ''))
        assert prompt.read_text().startswith(common)
    audit.save(OUT / 'material-provenance.json', {
        'R': {'path': str(audit.SKILL.relative_to(ROOT)), 'source_sha256': audit.digest(audit.SKILL),
              'start_character': start, 'end_character_exclusive': end, 'continuous_verbatim_excerpt': True},
        'G': {'path': 'artifacts/entity-evidence-prior-20261009/materials/G.txt', 'unchanged': True},
        'scope': 'Original 20 input records; no independent task or boundary-outside-clamp examples'})
    order, generator = [], random.Random(20261014)
    for repeat in (1, 2):
        conditions = list(CONDITIONS)
        generator.shuffle(conditions)
        order.extend({'condition': c, 'repeat': repeat, 'cell': f'r{repeat}-{c}'} for c in conditions)
    manifest = {'base_url': base, 'model': model, 'system': SYSTEM, 'wire_api': 'responses',
                'stream': True, 'reasoning_effort': 'low', 'max_output_tokens': 6144,
                'max_rounds': 3, 'planned_trajectories': 6, 'repeats': 2, 'task_cases': 1,
                'image_id': image_id, 'dependency_directories': dependencies,
                'transport_retry': {'only_code': 'gateway_concurrency_limit', 'empty_output_only': True,
                                    'max_extra_attempts': 2, 'delay_s': 20}, 'order': order}
    preflight = grader.preflight()
    smoke = ('import openpyxl\nfrom openpyxl import load_workbook\n'
             'w = load_workbook("/root/data/openipf.xlsx")\n'
             'w.create_sheet("__dependency_probe__")["A1"] = openpyxl.__version__\n'
             'w.save("/root/data/openipf.xlsx")\n')
    execution = sandbox(OUT / 'preflight/sandbox-work', smoke, manifest)
    assert execution['returncode'] == 0 and execution['output_loadable'], execution
    assert grader.load(OUT / 'preflight/sandbox-work/data/openipf.xlsx')['__dependency_probe__']['A1'].value == '3.1.5'
    audit.save(OUT / 'preflight.json', {**preflight, 'container_xlsx_smoke': execution,
                                      'common_prefix_identical': True, 'historical_files_intact': True})
    files = [Path(__file__), Path(grader.__file__), Path(previous.__file__), Path(shared.__file__),
             Path(provider.__file__), PROTOCOL, audit.OUT / 'manifest.json', audit.OUT / 'summary.json',
             audit.OUT / 'preflight.json', OUT / 'preflight.json', OUT / 'material-provenance.json',
             OUT / 'common-prompt.txt', *(OUT / 'materials').glob('*.txt'), *(OUT / 'prompts').glob('*.txt')]
    hashes = dict(old['files_sha256'])
    hashes.update({str(p.relative_to(ROOT)): audit.digest(p) for p in files})
    for name in audit.VARIANTS:
        p = audit.OUT / 'outputs' / (name + '.xlsx')
        hashes[str(p.relative_to(ROOT))] = audit.digest(p)
    manifest.update(files_sha256=hashes,
                    dependency_files_sha256={str(p): audit.digest(p) for directory in dependencies.values()
                                             for p in Path(directory).rglob('*.py')},
                    prompt_bytes={c: (OUT / 'prompts' / f'{c}.txt').stat().st_size for c in CONDITIONS})
    audit.save(path, manifest)
    return manifest


def run_cell(item, manifest):
    cell = OUT / 'runs' / item['cell']
    if (cell / 'result.json').exists():
        return json.loads((cell / 'result.json').read_text())
    messages = [{'role': 'system', 'content': manifest['system']},
                {'role': 'user', 'content': (OUT / 'prompts' / f'{item["condition"]}.txt').read_text()}]
    rounds, result, native, status = [], {'exact': False}, {}, 'program_failure'
    for number in range(1, manifest['max_rounds']+1):
        folder = cell / f'round-{number}'
        previous.OUT = OUT
        response = previous.request(folder / 'response.json', messages, manifest)
        if response.get('response_model') != manifest['model']:
            raise RuntimeError('Returned model label does not match frozen configuration')
        text = response['text']
        fenced = re.fullmatch(r'\s*```(?:python|py)?\s*\n(.*?)\n```\s*', text, re.DOTALL)
        execution = sandbox(folder / 'work', fenced.group(1) if fenced else text.strip(), manifest)
        rounds.append({'round': number, 'usage': response['usage'], 'response_model': response['response_model'],
                       'request_elapsed_s': response['elapsed_s'], 'execution': execution})
        if execution['returncode'] == 0 and execution['output_loadable']:
            output = folder / 'work/data/openipf.xlsx'
            result = grader.grade(output)
            audit.save(folder / 'independent-grade.json', result)
            native = grader.native(output, folder / 'native-grade.json')
            status = 'program_completed'
            break
        messages.extend([{'role': 'assistant', 'content': text},
                         {'role': 'user', 'content': 'Execution result:\n' + json.dumps(execution)
                          + '\nReturn a revised complete program. No correctness feedback is available.'}])
    record = {**item, 'status': status, 'rounds': rounds, 'independent': result,
              'native': native, 'exact': result['exact']}
    audit.save(cell / 'result.json', record)
    return record


def summarize(manifest):
    cells = []
    for item in manifest['order']:
        p = OUT / 'runs' / item['cell'] / 'result.json'
        if p.exists():
            cells.append(json.loads(p.read_text()))
    groups = {}
    for c in CONDITIONS:
        selected = [x for x in cells if x['condition'] == c]
        rounds = [r for x in selected for r in x['rounds']]
        groups[c] = {'completed': len(selected), 'exact': sum(x['exact'] for x in selected),
                     'native_pass': sum(x['native'].get('pass', False) for x in selected),
                     'numeric_mismatches': [x['independent'].get('numeric_mismatch_count') for x in selected],
                     'wrong_score_sex_counts': [x['independent'].get('wrong_score_sex_counts') for x in selected],
                     'unresolved_formula_counts': [x['independent'].get('formula_unresolved_count') for x in selected],
                     'successful_requests': len(rounds),
                     'input_tokens': sum(r['usage'].get('input_tokens', 0) for r in rounds),
                     'output_tokens': sum(r['usage'].get('output_tokens', 0) for r in rounds)}
    summary = {'status': 'completed' if len(cells) == 6 else 'incomplete',
               'completed_trajectories': len(cells), 'planned_trajectories': 6, 'groups': groups}
    audit.save(OUT / 'batch-status.json', summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true')
    args = parser.parse_args()
    manifest = prepare()
    validate(manifest)
    print(json.dumps({'prepared': True, 'preflight': 'pass', 'order': manifest['order']}), flush=True)
    if args.run:
        try:
            for item in manifest['order']:
                result = run_cell(item, manifest)
                summarize(manifest)
                print(json.dumps({'cell': result['cell'], 'status': result['status'], 'exact': result['exact'],
                                  'native_pass': result['native'].get('pass'),
                                  'numeric_mismatch_count': result['independent'].get('numeric_mismatch_count'),
                                  'formula_unresolved_count': result['independent'].get('formula_unresolved_count')}), flush=True)
        except RuntimeError as exc:
            summary = summarize(manifest)
            summary.update(status='stopped', reason=str(exc))
            audit.save(OUT / 'batch-status.json', summary)
            print(json.dumps({'status': 'stopped', 'reason': str(exc)}), flush=True)
            return 2
        validate(manifest)
        print(json.dumps({'status': 'completed', 'groups': summarize(manifest)['groups']}), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
