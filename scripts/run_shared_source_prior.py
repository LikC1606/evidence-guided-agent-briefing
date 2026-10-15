#!/usr/bin/env python3
"""Six diagnostic trajectories with identical source exposure per task."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import random
import subprocess

import run_entity_evidence_prior as prior

previous, shared, provider = prior.previous, prior.shared, prior.provider
ROOT = shared.ROOT
OUT = ROOT / 'artifacts/shared-source-prior-20261010'
OLD = prior.OUT
TICTOC = prior.OLD
PROTOCOL = ROOT / 'docs/shared-source-prior-protocol-20261010.md'
TASKS = ('tictoc', 'reflow-peak')
CONDITIONS = 'AGR'


def preview(directory, names, lines):
    parts = ['Raw input preview; complete files remain on disk.']
    for name in names:
        with (directory / name).open() as stream:
            parts.append(name + ':\n' + ''.join(next(stream) for _ in range(lines)))
    return '\n\n'.join(parts)


def prepare():
    path = OUT / 'manifest.json'
    if path.exists():
        return json.loads(path.read_text())
    old = json.loads((OLD / 'manifest.json').read_text())
    previous.validate(old)
    for directory in (OLD, TICTOC):
        assert json.loads((directory / 'preflight.json').read_text())['status'] == 'pass'
    base, model, _ = provider.configured_provider()
    assert base == old['base_url'] == 'http://47.114.62.223/v1'
    assert model == old['model']
    image_id = subprocess.check_output(
        ['docker', 'image', 'inspect', '--format', '{{.Id}}', old['image_id']], text=True).strip()
    assert image_id.removeprefix('sha256:') == old['image_id'].removeprefix('sha256:')
    data = prior.REFLOW / 'environment/data'
    handbook = data / 'handbook.txt'
    pages = handbook.read_text().split('\f')
    assert 'WHAT IS THE IMPORTANCE OF THE PROFILE?' in pages[4]
    assert 'WHAT IS THE PROFILE PROCESS BAND?' in pages[6]
    packets = {
        'tictoc': preview(TICTOC / 'inputs', ('writes.tsv', 'aborts.tsv'), 2),
        'reflow-peak': preview(data, ('mes_log.csv', 'thermocouples.csv'), 3),
    }
    for index in (4, 6):
        packets['reflow-peak'] += (
            f'\n\nRaw source: /app/data/handbook.txt, PDF page {index + 1} (1-based), complete extracted page.\n'
            + pages[index])
    tasks = {
        'tictoc': (TICTOC / 'prompts/A.txt').read_text().split('\nShared file preview', 1)[0].rstrip(),
        'reflow-peak': (OLD / 'reflow-peak-task.txt').read_text().rstrip(),
    }
    guide = (OLD / 'materials/G.txt').read_text()
    assert len(guide.split()) == 99
    skill = prior.REFLOW / 'environment/skills/reflow-machine-maintenance-guidance/SKILL.md'
    body = skill.read_text()
    start, end = body.index('For each TC,'), body.index('Given heated length')
    rule = body[start:end]
    rules = {
        'tictoc': (TICTOC / 'materials/C.txt').read_text(),
        'reflow-peak': ('Source excerpt: reflow-machine-maintenance-guidance/SKILL.md, '
                        'continuous peak computation sentences.\n\n' + rule),
    }
    provenance = {
        'selection_after_previous_failures': True,
        'common_pages': [{'path': str(handbook.relative_to(ROOT)), 'sha256': shared.digest(handbook),
                          'pdf_page_1based': i + 1, 'full_extracted_page': True} for i in (4, 6)],
        'G': {'path': str((OLD / 'materials/G.txt').relative_to(ROOT)), 'unchanged': True},
        'R_tictoc': {'path': str((TICTOC / 'materials/C.txt').relative_to(ROOT)), 'unchanged': True,
                     'source_split': str((TICTOC / 'material-split.json').relative_to(ROOT))},
        'R_reflow': {'path': str(skill.relative_to(ROOT)), 'sha256': shared.digest(skill),
                     'start_character': start, 'end_character_exclusive': end, 'verbatim': rule},
    }
    shared.save(OUT / 'source-provenance.json', provenance)
    prefixes = {}
    systems = dict(old['systems'])
    for task in TASKS:
        packet = OUT / 'packets' / f'{task}.txt'
        packet.parent.mkdir(parents=True, exist_ok=True)
        packet.write_text(packets[task])
        prefix = (tasks[task] + '\n\nCommon source inspection packet (identical in all conditions):\n'
                  + packets[task])
        prefix_path = OUT / 'common-prompts' / f'{task}.txt'
        prefix_path.parent.mkdir(parents=True, exist_ok=True)
        prefix_path.write_text(prefix)
        prefixes[task] = shared.digest(prefix_path)
        for condition in CONDITIONS:
            material = '' if condition == 'A' else guide if condition == 'G' else rules[task]
            material_path = OUT / 'materials' / task / f'{condition}.txt'
            material_path.parent.mkdir(parents=True, exist_ok=True)
            material_path.write_text(material)
            prompt_path = OUT / 'prompts' / task / f'{condition}.txt'
            prompt_path.parent.mkdir(parents=True, exist_ok=True)
            prompt_path.write_text(prefix + ('\n\nAvailable prior material (verbatim):\n' + material if material else ''))
        systems[task] += (' The common source inspection packet is reproduced verbatim before any prior '
                          'material; you may interpret its text directly when implementing the program.')
    order, generator = [], random.Random(20261010)
    for task in TASKS:
        conditions = list(CONDITIONS)
        generator.shuffle(conditions)
        order.extend({'task': task, 'repeat': 1, 'condition': c, 'cell': f'{task}/r1-{c}'} for c in conditions)
    files = [Path(__file__), PROTOCOL, OLD / 'manifest.json', OLD / 'preflight.json',
             TICTOC / 'manifest.json', TICTOC / 'preflight.json', OUT / 'source-provenance.json',
             *(OUT / 'packets').glob('*.txt'), *(OUT / 'common-prompts').glob('*.txt'),
             *(OUT / 'materials').rglob('*.txt'), *(OUT / 'prompts').rglob('*.txt')]
    hashes = dict(old['files_sha256'])
    hashes.update({str(p.relative_to(ROOT)): shared.digest(p) for p in files})
    manifest = {k: old[k] for k in ('base_url', 'model', 'wire_api', 'stream', 'reasoning_effort',
                                   'max_output_tokens', 'max_rounds', 'image_id', 'transport_retry',
                                   'execution_timeout_s', 'memory_limit', 'cpu_quota')}
    manifest.update(systems=systems, order=order, repeats=1, planned_trajectories=6,
                    new_independent_task_cases=0, total_task_cases=2,
                    design='fixed common source exposure, exploratory material comparison',
                    common_prefix_sha256=prefixes, files_sha256=hashes,
                    prompt_bytes={t: {c: (OUT / 'prompts' / t / f'{c}.txt').stat().st_size
                                      for c in CONDITIONS} for t in TASKS})
    shared.save(path, manifest)
    return manifest


def preflight(manifest):
    for task in TASKS:
        prefix = (OUT / 'common-prompts' / f'{task}.txt').read_bytes()
        for c in CONDITIONS:
            prompt = (OUT / 'prompts' / task / f'{c}.txt').read_bytes()
            material = (OUT / 'materials' / task / f'{c}.txt').read_bytes()
            assert prompt == prefix + (b'\n\nAvailable prior material (verbatim):\n' + material if material else b'')
    assert (OUT / 'materials/tictoc/R.txt').read_bytes() == (TICTOC / 'materials/C.txt').read_bytes()
    assert (OUT / 'materials/tictoc/G.txt').read_bytes() == (OLD / 'materials/G.txt').read_bytes()
    assert (OUT / 'materials/reflow-peak/G.txt').read_bytes() == (OLD / 'materials/G.txt').read_bytes()
    provenance = json.loads((OUT / 'source-provenance.json').read_text())['R_reflow']
    original = (ROOT / provenance['path']).read_text()
    assert provenance['verbatim'] == original[provenance['start_character']:provenance['end_character_exclusive']]
    assert '20' not in provenance['verbatim']
    result = {'status': 'pass', 'all_conditions_identical_common_source_prefix': True,
              'R_is_verbatim_public_material': True, 'historical_reference_preflights_reused': True,
              'old_and_new_frozen_files_checked': len(manifest['files_sha256']),
              'generated_code_execution_only_in_container': True}
    path = OUT / 'preflight.json'
    if not path.exists():
        shared.save(path, result)
    return result


def summarize(manifest):
    cells = []
    for item in manifest['order']:
        path = OUT / 'runs' / item['cell'] / 'result.json'
        if path.exists():
            cells.append(json.loads(path.read_text()))
    groups = {task: {} for task in TASKS}
    for task in TASKS:
        for c in CONDITIONS:
            selected = [x for x in cells if x['task'] == task and x['condition'] == c]
            rounds = [r for x in selected for r in x['rounds']]
            groups[task][c] = {'completed': len(selected), 'exact': sum(x['exact'] for x in selected),
                               'tp': [x.get('tp') for x in selected], 'fp': [x.get('fp') for x in selected],
                               'fn': [x.get('fn') for x in selected],
                               'content_mismatch_count': [x.get('content_mismatch_count') for x in selected],
                               'successful_requests': len(rounds),
                               'input_tokens': sum(r['usage'].get('input_tokens', 0) for r in rounds),
                               'output_tokens': sum(r['usage'].get('output_tokens', 0) for r in rounds)}
    summary = {'status': 'completed' if len(cells) == 6 else 'incomplete', 'completed_trajectories': len(cells),
               'planned_trajectories': 6, 'groups': groups, 'model': manifest['model']}
    shared.save(OUT / 'batch-status.json', summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true')
    args = parser.parse_args()
    manifest = prepare()
    previous.validate(manifest)
    audit = preflight(manifest)
    print(json.dumps({'prepared': True, 'preflight': audit['status'], 'order': manifest['order']}), flush=True)
    if not args.run:
        return 0
    # Load trusted scorers before the historical runner changes its in-memory OUT for transport paths.
    scorer, classes = previous.native_classes()
    reflow = prior.reflow_reference()
    prior.OUT = OUT
    try:
        for item in manifest['order']:
            result = prior.run_cell(item, manifest, scorer, classes, reflow)
            summarize(manifest)
            print(json.dumps({k: result.get(k) for k in ('cell', 'status', 'exact', 'native_pass',
                                                        'tp', 'fp', 'fn', 'content_mismatch_count')}), flush=True)
    except RuntimeError as exc:
        summary = summarize(manifest)
        summary.update(status='stopped', reason=str(exc))
        shared.save(OUT / 'batch-status.json', summary)
        print(json.dumps({'status': 'stopped', 'reason': str(exc)}), flush=True)
        return 2
    summary = summarize(manifest)
    print(json.dumps({'status': summary['status'], 'groups': summary['groups']}), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
