#!/usr/bin/env python3
"""Six new trajectories comparing completeness checks with the frozen recovery prior."""
import argparse
import json
from pathlib import Path
import random
import shutil

import run_financial_coverage_pilot as base

ROOT = base.ROOT
OUT = ROOT / 'artifacts/coverage-check-ablation-20261010'
PREVIOUS = ROOT / 'artifacts/financial-coverage-pilot-20261010'
PROTOCOL = ROOT / 'docs/coverage-check-vs-recovery-protocol-20261010.md'
CHECK_TAIL = '''3. Review the completeness checks together rather than relying on the total record count alone. Distinguish missing identifiers, repeated identifiers, invalid field values, and incomplete groups. Explain which source-supported requirements passed and which failed.
4. Make failed checks visible in your analysis. Do not guess missing values, fill gaps with zero, or silently treat an incomplete group as complete. Keep confirmed observations separate from unresolved gaps, and avoid reporting a speculative assumption as a source record.
5. Recheck the same constraints before presenting the final result. Report unresolved identifiers, counts, or groups and explain whether the final calculation is based on complete observations. A successful arithmetic operation is not evidence that its input records are complete.
'''


def prepare():
    target = OUT / 'manifest.json'
    if target.exists():
        return json.loads(target.read_text())
    old = json.loads((PREVIOUS / 'manifest.json').read_text())
    base.validate(old)
    route, model, _ = base.transport.provider.configured_provider()
    assert route == old['base_url'] and model == old['model']
    skill = (PREVIOUS / 'materials/A.txt').read_text()
    full = (PREVIOUS / 'materials/C.txt').read_text()
    assert full.startswith(skill + '\n\n')
    prior = full[len(skill)+2:]
    prefix = prior[:prior.index('3. When coverage fails,')]
    check = prefix + CHECK_TAIL
    assert abs(len(check.split()) / len(prior.split()) - 1) <= .10
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'inputs').mkdir(exist_ok=True)
    shutil.copyfile(PREVIOUS / 'inputs/original.xlsx', OUT / 'inputs/original.xlsx')
    task = (base.SOURCE / 'task.md').read_text().split('\n---\n', 1)[1].strip()
    for condition, material in [('K', skill+'\n\n'+check), ('F', full)]:
        (OUT / 'materials').mkdir(exist_ok=True)
        (OUT / 'prompts').mkdir(exist_ok=True)
        (OUT / 'materials' / f'{condition}.txt').write_text(material)
        (OUT / 'prompts' / f'{condition}.txt').write_text(task+'\n\nAvailable skill material:\n'+material)
    assert (OUT / 'materials/F.txt').read_bytes() == (PREVIOUS / 'materials/C.txt').read_bytes()
    assert (OUT / 'prompts/F.txt').read_bytes() == (PREVIOUS / 'prompts/C.txt').read_bytes()
    order, generator = [], random.Random(20261012)
    for repeat in range(1, 4):
        conditions = list('KF')
        generator.shuffle(conditions)
        order.extend({'repeat': repeat, 'condition': c, 'cell': f'r{repeat}-{c}'} for c in conditions)
    manifest = {k: old[k] for k in ('base_url','model','wire_api','stream','reasoning_effort',
        'max_output_tokens','max_rounds','image_id','cpu_quota','system','transport_retry','harness')}
    manifest.update(planned_trajectories=6, independent_tasks=1, development_case_only=True,
        order=order, extra_material_words={'K':len(check.split()),'F':len(prior.split())},
        common_prefix=prefix, full_prior_byte_identical=True, input_modified=False)
    files = [Path(__file__), PROTOCOL, Path(base.__file__), Path(base.recovery.__file__),
        ROOT / 'scripts/regrade_archived_semantic_outputs.py', Path(base.transport.__file__),
        Path(base.transport.provider.__file__), ROOT / 'scripts/run_penguins_prior_pilot.py',
        PREVIOUS / 'manifest.json', base.recovery.INPUT, base.SOURCE / 'environment/background.pdf',
        base.SOURCE / 'task.md', OUT / 'inputs/original.xlsx',
        *(OUT / 'materials').glob('*.txt'), *(OUT / 'prompts').glob('*.txt')]
    manifest['files_sha256'] = {str(p.relative_to(ROOT)):base.digest(p) for p in files}
    base.save(target, manifest)
    return manifest


def summarize(manifest):
    rows = [json.loads(p.read_text()) for item in manifest['order']
        if (p := OUT / 'runs' / item['cell'] / 'result.json').exists()]
    groups = {}
    for condition in 'KF':
        selected = [r for r in rows if r['condition']==condition]
        rounds = [r for row in selected for r in row['rounds']]
        groups[condition] = {'completed':len(selected), **{key:sum(row[key] for row in selected)
            for key in ('coverage_correct','scores_correct','wins_correct','answer_correct','full_process_success')},
            'successful_responses':len(rounds), 'invalid_actions':sum(r['action']=='invalid_action' for r in rounds),
            'runtime_errors':sum(r.get('execution',{}).get('returncode',0)!=0 for r in rounds),
            'input_tokens':sum(r['usage'].get('input_tokens',0) for r in rounds),
            'output_tokens':sum(r['usage'].get('output_tokens',0) for r in rounds)}
    complete = len(rows)==6
    metrics = ('coverage_correct','full_process_success')
    interpretation = 'pending'
    if complete:
        if all(groups['F'][m]>=2 and groups['K'][m]<=1 for m in metrics):
            interpretation = 'supports_recovery_bundle_over_checks_in_this_case'
        elif all(groups[c][m]>=2 for c in 'KF' for m in metrics):
            interpretation = 'checks_sufficient_no_observed_extra_recovery_gain'
        elif any(groups['F'][m]<=1 for m in metrics):
            interpretation = 'earlier_full_prior_success_not_stably_reproduced'
        else:
            interpretation = 'mixed_or_inconclusive'
    result = {'status':'completed' if complete else 'incomplete','completed_trajectories':len(rows),
        'planned_trajectories':6,'groups':groups,'interpretation':interpretation,
        'next_action':'report_and_stop_expansion' if complete else 'finish_frozen_batch',
        'independent_tasks':1,'development_case_only':True}
    base.save(OUT / 'batch-status.json', result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',action='store_true')
    args = parser.parse_args()
    manifest = prepare()
    base.validate(manifest)
    base.OUT = OUT
    base.preflight(manifest)
    print(json.dumps({'prepared':True,'preflight':'pass','order':manifest['order'],
        'extra_material_words':manifest['extra_material_words']}),flush=True)
    if args.run:
        try:
            for item in manifest['order']:
                row = base.run_cell(item,manifest)
                summarize(manifest)
                print(json.dumps({k:row[k] for k in ('cell','status','coverage_correct','scores_correct',
                    'answer_correct','full_process_success')}),flush=True)
        except RuntimeError as error:
            result = summarize(manifest)
            result.update(status='stopped',reason=str(error))
            base.save(OUT / 'batch-status.json',result)
            print(json.dumps({'status':'stopped','reason':str(error)}),flush=True)
            return 2
        base.validate(manifest)
        print(json.dumps(summarize(manifest)),flush=True)
    return 0


if __name__=='__main__':
    raise SystemExit(main())
