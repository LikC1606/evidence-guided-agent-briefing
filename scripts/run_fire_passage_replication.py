#!/usr/bin/env python3
"""Replicate the frozen passage candidate on a new development batch."""
import hashlib
import os
import random

import run_fire_passage_cards as run

ORIGINAL_ROOT = run.ROOT
ROOT = run.pilot.PROJECT/'artifacts/fire-passage-replication-20261015'
SEED = 2026101512
original_fetch, original_summarize = run.fetch_page, run.summarize


def prepare():
    previous = run.read(ORIGINAL_ROOT/'manifest.json')
    assert run.read(ORIGINAL_ROOT/'audit.json')['records_valid']
    for name, digest in previous['code_hashes'].items():
        assert run.pilot.sha(run.pilot.PROJECT/name)==digest, 'Frozen candidate changed'
    data = run.pilot.UPSTREAM/'datasets/factcheckbench/data.jsonl'
    assert run.pilot.sha(data)==previous['dataset_sha256']
    rows = [run.json.loads(line) for line in data.read_text().splitlines() if line.strip()]
    excluded = set(previous['excluded_indices']) | {t['row_index'] for t in previous['tasks']}
    assert len(excluded)==400 and len(rows)==631
    selected = sorted(random.Random(SEED).sample([i for i in range(631) if i not in excluded], 80))
    manifest = {**previous, 'version':'fire-passage-cards-replication-v1', 'seed':SEED,
        'tasks':[{'id':f'factcheckbench-{i:04d}', 'row_index':i, 'dataset':'factcheckbench',
                  'claim':rows[i]['claim'], 'label':str(rows[i]['label']).lower()} for i in selected],
        'excluded_indices':sorted(excluded),
        'previous_manifest_sha256':run.pilot.sha(ORIGINAL_ROOT/'manifest.json'),
        'code_hashes':{**previous['code_hashes'],
            'scripts/run_fire_passage_replication.py':run.pilot.sha(run.pilot.PROJECT/'scripts/run_fire_passage_replication.py')},
        'replication':{'candidate_changed':False, 'new_claims':80,
            'selection':'Uniform sample excluding the five named earlier development batches; no outcome or label filtering',
            'cache':'Reuse original URL bodies and failures read-only on demand; fetch only unseen URLs',
            'inheritance_root':str(ORIGINAL_ROOT.relative_to(run.pilot.PROJECT)),
            'evaluation':'Same pre-existing screen applied to this batch alone; no pooling to rescue a failed replication'},
        'limitations':previous['limitations']+[
            'New claim rows can share original documents or topics with earlier development rows',
            'Prior URL cache snapshots and failures are reused; this is not a fresh-page reproducibility test',
            'Exclusion refers to the five named batches, not an assertion of zero exposure in every historical diagnostic']}
    path = ROOT/'manifest.json'
    if path.exists():
        assert run.read(path)==manifest, 'Frozen replication changed'
    else:
        run.pilot.write(path, manifest)
    return manifest


def fetch_page(url, proxy):
    key = hashlib.sha256(url.encode()).hexdigest()
    cached = ORIGINAL_ROOT/'page-cache'/key
    target = ROOT/'page-cache'/key
    if (cached/'result.json').exists() and not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            target.symlink_to(cached, target_is_directory=True)
        except FileExistsError:
            pass
    return original_fetch(url, proxy)


def summarize(manifest, results):
    report = original_summarize(manifest, results)
    inherited, added = [], []
    for path in (ROOT/'page-cache').glob('*/result.json'):
        (inherited if path.parent.is_symlink() else added).append(run.read(path))
    report['web_cache'].update({
        'inherited_url_entries':len(inherited), 'new_url_requests':len(added),
        'new_recorded_body_bytes':sum(p.get('bytes', 0) for p in added),
        'new_request_seconds':sum(p['seconds'] for p in added),
        'cost_scope':'Base bytes/seconds include inherited snapshots; new_* measures only this batch network activity'})
    run.pilot.write(ROOT/'summary.json', report)
    return report


def main():
    run.ROOT, run.SEED = ROOT, SEED
    run.prepare, run.fetch_page, run.summarize = prepare, fetch_page, summarize
    return run.main()


if __name__=='__main__':
    raise SystemExit(main())
