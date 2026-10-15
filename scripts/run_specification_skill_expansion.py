#!/usr/bin/env python3
"""Two frozen independent task cases, with identical code access in all cells."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import random
import re
import shutil
import signal
import subprocess
import sys
import time

import run_specification_skill_prefix_pilot as shared
import run_tau_policy_configured_provider as provider

ROOT = shared.ROOT
OUT = ROOT / 'artifacts/specification-skill-expansion-20261009'
SOURCE = OUT / 'source'
PROTOCOL = ROOT / 'docs/specification-skill-expansion-protocol-20261009.md'
CHECKS = ROOT / 'scripts/specification_skill_expansion_checks.py'
IMAGE = 'localhost/egab-specification-pilot:20261009'
TASKS = {
    'dialogue-parser': {
        'source': SOURCE / 'skillsbench/tasks/dialogue-parser', 'cwd': '/app',
        'task': 'task.md', 'skill': 'environment/skills/dialogue-graph/SKILL.md',
        'test': 'verifier/test_outputs.py', 'output': 'dialogue.json',
        'inputs': ['script.txt'], 'program': 'solution.py',
    },
    'offer-letter-generator': {
        'source': SOURCE / 'tasks/offer-letter-generator/offer-letter-generator-1', 'cwd': '/root',
        'task': 'instruction.md', 'skill': '../../../skills/human_authored/offer-letter-generator/docx/SKILL.md',
        'test': 'tests/test_outputs.py', 'output': 'offer_letter_filled.docx',
        'inputs': ['employee_data.json', 'offer_letter_template.docx'], 'program': 'program.py',
    },
}


def sandbox(task, work, argv, image, timeout=30, evaluation=None):
    cfg = TASKS[task]
    container_name = 'egab-spec-' + shared.digest(work / cfg['program'])[:10] + '-' + str(os.getpid())
    cmd = ['docker', 'run', '--rm', '--name', container_name, '--read-only', '--network=none',
           '--memory=512m', '--pids-limit=64', '--cap-drop=ALL', '--security-opt=no-new-privileges',
           '--tmpfs', '/tmp:rw,size=64m', '-v', f'{work}:{cfg["cwd"]}:rw', '-w', cfg['cwd']]
    for name in cfg['inputs']:
        cmd += ['-v', f'{cfg["source"] / "environment" / name}:{cfg["cwd"]}/{name}:ro']
    if task == 'dialogue-parser':
        lib = cfg['source'] / 'environment/skills/dialogue-graph/scripts/dialogue_graph.py'
        cmd += ['-v', f'{lib}:/app/dialogue_graph.py:ro']
    if evaluation:
        cmd += ['-v', f'{cfg["source"] / cfg["test"]}:/grader/test_outputs.py:ro',
                '-v', f'{CHECKS}:/grader/checks.py:ro', '-v', f'{evaluation}:/evaluation-output:rw']
    cmd += [image, *argv]
    log_dir = evaluation or work
    log_dir.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    with (log_dir / 'stdout.txt').open('w') as stdout, (log_dir / 'stderr.txt').open('w') as stderr:
        proc = subprocess.Popen(cmd, stdout=stdout, stderr=stderr)
        try:
            rc = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            subprocess.run(['docker', 'rm', '-f', container_name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
            proc.kill()
            proc.wait()
            rc = 124
    result = {'returncode': rc, 'elapsed_s': round(time.monotonic() - started, 3)}
    for name in ('stdout', 'stderr'):
        with (log_dir / f'{name}.txt').open('rb') as f:
            result[name] = f.read(6000).decode(errors='replace')
    shared.save(log_dir / 'execution.json', result)
    return result


def execute(task, work, code, image):
    cfg = TASKS[task]
    work.mkdir(parents=True, exist_ok=True)
    (work / cfg['program']).write_text(code)
    output = work / cfg['output']
    if output.exists():
        output.unlink()
    result = sandbox(task, work, ['python', cfg['cwd'] + '/' + cfg['program']], image)
    result['output_loadable'] = False
    if output.exists() and output.stat().st_size < 4_000_000:
        try:
            if task == 'dialogue-parser':
                json.loads(output.read_text())
            else:
                import zipfile
                with zipfile.ZipFile(output) as z:
                    assert 'word/document.xml' in z.namelist()
            result['output_loadable'] = True
        except Exception:
            pass
    shared.save(work / 'execution.json', result)
    return result


def grade(task, work, image):
    folder = work.parent / 'evaluation'
    # Freeze tests and checks are mounted only here; generated programs never run on host.
    wrapper = """import json,subprocess,sys
from pathlib import Path
r=subprocess.run([sys.executable,'-I','-m','pytest','-q','-p','no:cacheprovider','/grader/test_outputs.py'],capture_output=True,text=True)
Path('/evaluation-output/native.log').write_text(r.stdout+'\\n'+r.stderr)
Path('/evaluation-output/native.json').write_text(json.dumps({'returncode':r.returncode,'stdout':r.stdout[-4000:],'stderr':r.stderr[-1000:]}))
s=subprocess.run([sys.executable,'/grader/checks.py',sys.argv[1]],capture_output=True,text=True)
Path('/evaluation-output/checks.log').write_text(s.stdout+'\\n'+s.stderr)
"""
    execution = sandbox(task, work, ['python', '-I', '-c', wrapper, task], image, evaluation=folder)
    if execution['returncode'] != 0 or not (folder / 'native.json').exists():
        raise RuntimeError('evaluation infrastructure failed for ' + task)
    native = json.loads((folder / 'native.json').read_text())
    if native['returncode'] not in (0, 1):
        raise RuntimeError('pytest infrastructure error for ' + task + ': ' + native['stdout'][-500:])
    additional = json.loads((folder / 'additional.json').read_text())
    native_pass = native['returncode'] == 0
    extra_pass = additional.get('content_exact', False)
    if task == 'dialogue-parser':
        extra_pass = extra_pass and additional.get('interface_transfer_all_pass', False)
    else:
        extra_pass = extra_pass and additional.get('non_xml_assets_preserved', False)
    result = {'native_all_pass': native_pass, 'strict_content_success': native_pass and extra_pass,
              'additional': additional, 'native': native}
    shared.save(folder / 'grade.json', result)
    return result


def prepare():
    path = OUT / 'manifest.json'
    if path.exists():
        return json.loads(path.read_text())
    base, model, _ = provider.configured_provider()
    image_id = subprocess.check_output(['docker', 'image', 'inspect', '--format', '{{.Id}}', IMAGE], text=True).strip()
    hashes = [Path(__file__), CHECKS, Path(shared.__file__), Path(provider.__file__), PROTOCOL, OUT / 'runtime/Dockerfile']
    systems = {}
    order = []
    randomizer = random.Random(20261010)
    for task, cfg in TASKS.items():
        path = cfg['source'] / cfg['task']
        text = path.read_text()
        if text.startswith('---\n'):
            text = text.split('\n---\n', 1)[1].strip()
        skill_path = (cfg['source'] / cfg['skill']).resolve()
        skill = skill_path.read_text()
        clarification_path = OUT / 'clarifications' / (task + '.txt')
        clarification = clarification_path.read_text()
        systems[task] = ('Return one complete Python program, optionally inside one python code fence. '
                         'The harness runs it in a fresh network-disabled container with Python 3.10, standard library, '
                         'python-docx and the graphviz Python package. The Graphviz system executable is unavailable; '
                         'write DOT source directly if needed. Read the input files and write the requested outputs. '
                         'Only runtime errors can trigger a revised complete program; correctness-test feedback is unavailable. ')
        if task == 'dialogue-parser':
            systems[task] += ('Your complete program is saved as /app/solution.py and executed in /app. '
                              'The shared optional module /app/dialogue_graph.py can be imported in every condition. '
                              'Keep parse_script available for later callers. Guard script execution with if __name__ == "__main__". ')
            preview = '\n\nShared preview: first 18 script lines:\n' + '\n'.join((cfg['source'] / 'environment/script.txt').read_text().splitlines()[:18])
            hashes += [cfg['source'] / 'environment/skills/dialogue-graph/scripts/dialogue_graph.py']
        else:
            systems[task] += 'Your program executes with /root as its working directory. '
            preview = '\n\nShared input preview, employee_data.json:\n' + (cfg['source'] / 'environment/employee_data.json').read_text()
        for c in 'ABCD':
            prompt = text + preview
            if c in 'CD':
                prompt += '\n\n' + clarification
            if c in 'BD':
                prompt += '\n\nAvailable reusable skill material:\n' + skill
            prompt_path = OUT / 'prompts' / task / (c + '.txt')
            prompt_path.parent.mkdir(parents=True, exist_ok=True)
            prompt_path.write_text(prompt + '\n')
            hashes.append(prompt_path)
        hashes += [path, skill_path, clarification_path, cfg['source'] / cfg['test'], OUT / 'references' / (task + '.py')]
        hashes += [cfg['source'] / 'environment' / name for name in cfg['inputs']]
        for repeat in (1, 2):
            cells = list('ABCD')
            randomizer.shuffle(cells)
            order += [{'task': task, 'repeat': repeat, 'condition': c, 'cell': f'{task}/r{repeat}-{c}'} for c in cells]
    manifest = {'base_url': base, 'model': model, 'wire_api': 'responses', 'stream': True, 'reasoning_effort': 'low',
                'max_output_tokens': 6144, 'max_rounds': 3, 'repeats': 2, 'independent_tasks': 2,
                'systems': systems, 'order': order, 'image_tag': IMAGE, 'image_id': image_id,
                'files_sha256': {str(p.relative_to(ROOT)): shared.digest(p) for p in hashes}}
    shared.save(OUT / 'manifest.json', manifest)
    return manifest


def preflight(manifest):
    path = OUT / 'preflight.json'
    if path.exists():
        result = json.loads(path.read_text())
        assert result['status'] == 'pass'
        return result
    cases = {}
    for task, cfg in TASKS.items():
        work = OUT / 'preflight' / task / 'work'
        execution = execute(task, work, (OUT / 'references' / (task + '.py')).read_text(), manifest['image_id'])
        assert execution['returncode'] == 0 and execution['output_loadable'], execution
        result = grade(task, work, manifest['image_id'])
        assert result['strict_content_success'], result
        cases[task] = result
    record = {'status': 'pass', 'tasks': cases, 'no_reference_code_exposed_to_agent': True}
    shared.save(path, record)
    return record


def run_cell(item, manifest):
    cell = OUT / 'runs' / item['cell']
    result_path = cell / 'result.json'
    if result_path.exists():
        return json.loads(result_path.read_text())
    task = item['task']
    messages = [{'role': 'system', 'content': manifest['systems'][task]},
                {'role': 'user', 'content': (OUT / 'prompts' / task / (item['condition'] + '.txt')).read_text()}]
    rounds = []
    graded = {'native_all_pass': False, 'strict_content_success': False}
    status = 'program_failure'
    for round_no in range(1, 4):
        folder = cell / f'round-{round_no}'
        response = provider.request(folder / 'response.json', messages, manifest, max_tokens=6144)
        text = response['text']
        fenced = re.fullmatch(r'\s*```(?:python|py)?\s*\n(.*?)\n```\s*', text, re.DOTALL)
        code = fenced[1] if fenced else text.strip()
        execution = execute(task, folder / 'work', code, manifest['image_id'])
        rounds.append({'round': round_no, 'usage': response['usage'], 'request_elapsed_s': response['elapsed_s'], 'execution': execution})
        if execution['returncode'] == 0 and execution['output_loadable']:
            graded = grade(task, folder / 'work', manifest['image_id'])
            status = 'program_completed'
            break
        messages += [{'role': 'assistant', 'content': text},
                     {'role': 'user', 'content': 'Execution tool result:\n' + json.dumps(execution) + '\nReturn a revised complete Python program.'}]
    result = {**item, 'status': status, 'rounds': rounds, **graded}
    shared.save(result_path, result)
    return result


def summarize(manifest):
    records = []
    for item in manifest['order']:
        path = OUT / 'runs' / item['cell'] / 'result.json'
        if path.exists():
            records.append(json.loads(path.read_text()))
    by_task = {}
    for task in TASKS:
        groups = {}
        for c in 'ABCD':
            rs = [r for r in records if r['task'] == task and r['condition'] == c]
            groups[c] = {'completed': len(rs), 'native_successes': sum(r['native_all_pass'] for r in rs),
                         'strict_successes': sum(r['strict_content_success'] for r in rs),
                         'requests': sum(len(r['rounds']) for r in rs),
                         'input_tokens': sum(x['usage'].get('input_tokens', 0) for r in rs for x in r['rounds']),
                         'output_tokens': sum(x['usage'].get('output_tokens', 0) for r in rs for x in r['rounds'])}
        by_task[task] = groups
    record = {'status': 'completed' if len(records) == 16 else 'incomplete', 'model': manifest['model'],
              'independent_tasks': 2, 'completed_cells': len(records), 'by_task': by_task,
              'service_failures_are_not_task_failures': True}
    shared.save(OUT / 'batch-status.json', record)
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true')
    args = parser.parse_args()
    manifest = prepare()
    shared.validate(manifest)
    preflight(manifest)
    print(json.dumps({'prepared': True, 'model': manifest['model'], 'tasks': list(TASKS), 'planned_cells': 16}), flush=True)
    if args.run:
        try:
            for item in manifest['order']:
                result = run_cell(item, manifest)
                print(json.dumps({k: result[k] for k in ('cell', 'status', 'native_all_pass', 'strict_content_success')}), flush=True)
        except RuntimeError as error:
            result = summarize(manifest)
            result.update(status='stopped', reason=str(error))
            shared.save(OUT / 'batch-status.json', result)
            print(json.dumps(result), flush=True)
            return 2
        print(json.dumps(summarize(manifest)), flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
