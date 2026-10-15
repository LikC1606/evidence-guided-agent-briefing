#!/usr/bin/env python3
"""Broader paired cohort using the unchanged SAB self-debug agent."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import shutil
import time

import run_sab_source_audit_expansion as previous

sab, native = previous.sab, previous.native
OUT = sab.ROOT / 'execution/task-coverage'
IMAGE = 'localhost/egab-sab-coverage:20261013'
NEW_IDS = [5, 16, 18, 22, 40, 58, 60, 90]
OLD_IDS = [29, 35, 37, 45]
REQUESTED = NEW_IDS + OLD_IDS
REPEATS = 2
AUDITOR = Path(__file__).with_name('audit_sab_task_coverage.py')
BASE_BENCHMARK = sab.BENCHMARK
VISIBLE_BENCHMARK = OUT / 'agent-visible/benchmark'
REMOVED = ['ind_data_for_plot.csv', 'accuracies_data_for_plot.csv']

# Selected from task descriptions, not reference code or model outcomes.
SELECTED = {
    5: ['sklearn.ensemble.RandomForestClassifier.fit', 'sklearn.ensemble.RandomForestClassifier.predict_proba'],
    16: ['rdkit.Chem.MolFromSmiles', 'rdkit.Chem.FilterCatalog.FilterCatalogParams.AddCatalog',
         'rdkit.Chem.FilterCatalog.FilterCatalog.GetFirstMatch', 'rdkit.Chem.AllChem.GetMorganFingerprintAsBitVect',
         'rdkit.DataStructs.BulkTanimotoSimilarity'],
    18: ['rdkit.Chem.AllChem.GetMorganFingerprintAsBitVect', 'sklearn.model_selection.GridSearchCV',
         'sklearn.ensemble.RandomForestClassifier.predict_proba'],
    22: ['papyrus_scripts.preprocess.keep_quality', 'papyrus_scripts.preprocess.keep_protein_class',
         'papyrus_scripts.preprocess.keep_type', 'papyrus_scripts.preprocess.keep_organism'],
    40: ['sklearn.model_selection.GridSearchCV', 'sklearn.model_selection.GroupKFold',
         'sklearn.ensemble.RandomForestClassifier.predict_proba'],
    58: ['ccobra.Item', 'ccobra.syllogistic.Syllogism', 'ccobra.syllogistic.encode_task',
         'ccobra.syllogistic.encode_response'],
    60: ['ccobra.Item', 'ccobra.syllogistic.Syllogism', 'ccobra.syllogistic.encode_task',
         'ccobra.syllogistic.encode_response'],
    90: ['sklearn.decomposition.NMF.fit_transform', 'numpy.linalg.norm'],
    **{i: previous.SELECTED[i] for i in OLD_IDS},
}


def prepare_data():
    rows = sab.read(sab.ROOT / 'primary/sab-verified-all.json')
    manifests = []
    for folder in sorted({sab.folder(r) for r in rows if r['instance_id'] in REQUESTED}):
        source = BASE_BENCHMARK / 'datasets' / folder
        target = VISIBLE_BENCHMARK / 'datasets' / folder
        if folder != 'nvc':
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                target.symlink_to(source, target_is_directory=True)
        else:
            target.mkdir(parents=True, exist_ok=True)
            for item in source.iterdir():
                if item.name in REMOVED:
                    continue
                dest = target / item.name
                if not dest.exists():
                    if item.is_dir():
                        shutil.copytree(item, dest)
                    else:
                        shutil.copyfile(item, dest)
            assert not any((target / f).exists() for f in REMOVED)
        for path in sorted(target.rglob('*')):
            if path.is_file():
                manifests.append({'path': str(path.relative_to(VISIBLE_BENCHMARK)), 'sha256': sab.checksum(path)})
    evaluator = VISIBLE_BENCHMARK / 'eval_programs'
    if not evaluator.exists():
        evaluator.symlink_to(BASE_BENCHMARK / 'eval_programs', target_is_directory=True)
    sab.write(OUT / 'visible-data-manifest.json', manifests)
    sab.BENCHMARK = VISIBLE_BENCHMARK
    sab.IMAGE = IMAGE


def evaluate(row, stage):
    if row['instance_id'] in OLD_IDS:
        return previous.evaluate(row, stage)
    result = sab.grade(row, stage)
    shutil.copyfile(AUDITOR, stage / 'coverage_audit.py')
    process = sab.execute(row, stage, ['python', 'coverage_audit.py', str(row['instance_id'])], evaluation=True)
    (stage / 'audit.stdout.txt').write_bytes(process.stdout)
    (stage / 'audit.stderr.txt').write_bytes(process.stderr)
    lines = [line.removeprefix('COVERAGE_AUDIT=') for line in process.stdout.decode(errors='replace').splitlines()
             if line.startswith('COVERAGE_AUDIT=')]
    result['numeric_audit'] = json.loads(lines[-1]) if process.returncode == 0 and lines else {
        'passed': False, 'error': process.stderr.decode(errors='replace')[-700:]}
    return result


def qualify_one(row):
    iid = row['instance_id']
    job = OUT / 'reference' / str(iid)
    saved = job / 'result.json'
    if saved.exists():
        return sab.read(saved)
    sab.setup(job)
    source = BASE_BENCHMARK / 'gold_programs' / row['gold_program_name']
    shutil.copyfile(source, job / 'reference.py')
    started = time.monotonic()
    result = {'instance_id': iid, 'reference_sha256': sab.checksum(source),
              'evaluator_sha256': sab.checksum(BASE_BENCHMARK / 'eval_programs' / row['eval_script_name'])}
    try:
        process = sab.execute(row, job, ['python', 'reference.py'])
        (job / 'stdout.txt').write_bytes(process.stdout)
        (job / 'stderr.txt').write_bytes(process.stderr)
        result['reference_exit'] = process.returncode
        if process.returncode == 0:
            result.update(evaluate(row, job))
        else:
            result.update({'official_success': False, 'reference_error': process.stderr.decode(errors='replace')[-1000:]})
    except sab.subprocess.TimeoutExpired:
        result.update({'official_success': False, 'reference_error': '900s timeout'})
    result['qualified'] = bool(result.get('official_success') and result.get('numeric_audit', {}).get('passed'))
    result['elapsed_seconds'] = time.monotonic() - started
    sab.write(saved, result)
    print(json.dumps({'id': iid, 'qualified': result['qualified'], 'seconds': round(result['elapsed_seconds'], 1)}), flush=True)
    return result


def qualify():
    rows = [r for r in sab.read(sab.ROOT / 'primary/sab-verified-all.json') if r['instance_id'] in REQUESTED]
    with ThreadPoolExecutor(max_workers=3) as pool:
        records = list(pool.map(qualify_one, rows))
    sab.write(OUT / 'qualification.json', {'runtime': IMAGE, 'results': records,
              'exclusions_before_model': {'3': 'Deferred: additional matminer feature-engineering dependencies. Target column is a constant placeholder, not verified answer leakage.',
              '48,56,81,82,94,96': 'Official evaluator requires an external GPT figure judge; excluded from numerical cohort.'}})


def collect():
    # Collection depends on the candidate descriptions, not reference outcomes.
    # Failed qualifications will still never be sent to the target model.
    ids = REQUESTED
    job = OUT / 'public-api-collection'
    sab.setup(job)
    sab.write(job / 'selected.json', sorted({name for i in ids for name in SELECTED[i]}))
    code = '''import importlib, inspect, json
from pathlib import Path
import sklearn.ensemble, sklearn.model_selection, sklearn.decomposition
import rdkit.Chem.AllChem, rdkit.Chem.FilterCatalog, rdkit.DataStructs
import papyrus_scripts.preprocess, ccobra.syllogistic
import neurokit2, biopsykit.questionnaires, numpy
corpus = {}
for name in json.loads(Path('selected.json').read_text()):
    parts = name.split('.')
    obj = importlib.import_module(parts[0])
    for part in parts[1:]: obj = getattr(obj, part)
    try: signature = str(inspect.signature(obj))
    except (ValueError, TypeError): signature = 'See C++ signature in docstring.'
    try: filename = inspect.getsourcefile(obj)
    except TypeError: filename = None
    corpus[name] = {'signature': signature, 'doc': inspect.getdoc(obj) or '', 'source_file': filename}
Path('corpus.json').write_text(json.dumps(corpus, indent=2))
print('Collected', len(corpus), 'public APIs')
'''
    (job / 'collect.py').write_text(code)
    row = next(r for r in sab.read(sab.ROOT / 'primary/sab-verified-all.json') if r['instance_id'] == ids[0])
    process = sab.execute(row, job, ['python', 'collect.py'])
    (job / 'stderr.txt').write_bytes(process.stderr)
    assert process.returncode == 0, process.stderr.decode(errors='replace')[-1200:]
    corpus = sab.read(job / 'corpus.json')
    packets = {'original': {}, 'public_api': {}}
    for iid in ids:
        entries = []
        for name in SELECTED[iid]:
            entry = corpus[name]
            # One mechanical extraction rule for every task. No paraphrase,
            # source solutions, exact task parameters, or gold-derived repairs.
            doc = entry['doc']
            lines = doc.splitlines()
            prefix = '\n'.join(lines[:14])
            match = re.search(r'(?m)^Returns\s*\n[-=]+\s*\n', doc)
            returns = doc[match.start():match.start() + 1400] if match else ''
            selected = doc if len(doc) <= 4200 else prefix[:1800] + '\n[Parameter detail omitted]\n' + returns
            entries.append(name + '\nSignature: ' + entry['signature'] + '\n' + selected)
        packets['public_api'][iid] = 'Public API excerpts from the installed versions:\n\n' + '\n\n'.join(entries)
    sab.write(OUT / 'public-corpus.json', corpus)
    sab.write(OUT / 'packets.json', packets)
    print({'candidate_tasks': ids, 'apis': len(corpus)}, flush=True)


def configure():
    q = sab.read(OUT / 'qualification.json')
    native.OUT, native.IMAGE = OUT, IMAGE
    native.IDS = [r['instance_id'] for r in q['results'] if r['qualified']]
    native.REPEATS = REPEATS
    packets = {a: {int(i): text for i, text in items.items()} for a, items in sab.read(OUT / 'packets.json').items()}
    overrides = {}
    for row in sab.read(sab.ROOT / 'primary/sab-verified-all.json'):
        iid = row['instance_id']
        overrides[iid] = {'domain_knowledge': row['domain_knowledge'] or ''}
        if iid in (58, 60):
            tree = '\n'.join(line for line in row['dataset_folder_tree'].splitlines() if not any(f in line for f in REMOVED))
            preview = row['dataset_preview']
            for filename in REMOVED:
                preview = re.sub(r'\[START Preview of nvc/' + re.escape(filename) + r'\].*?\[END Preview of nvc/' +
                                 re.escape(filename) + r'\]\s*', '', preview, flags=re.S)
            overrides[iid].update({'dataset_folder_tree': tree, 'dataset_preview': preview})
    extra = {'schema_controls': {'45': 'Existing PSS subject-index clarification is identical in both arms.'},
             'exclusions': q['exclusions_before_model'],
             'data_adaptation': {'nvc': 'Precomputed individuals/accuracies plotting tables withheld in both arms; raw observations, rule modules, and per-model predictions retained.'},
             'primary_estimand': 'Task-level average difference in first-call and native-final benchmark success with full-output numeric checks.',
             'selection': 'Qualifications and evidence extraction frozen before any target response; no selection by target results.',
             'limits': ['Exploratory cohort; earlier tasks and their failures are known.',
                        'Tasks sharing source repositories or datasets are correlated; task count is not independent repository count.',
                        'Public API packets have different lengths from baseline; this is not a length-matched causal ablation.',
                        'Original task 5 omits label threshold; task 16 omits fingerprint radius; task 90 omits latent rank/shared-factor constraint.',
                        'No new output-format requirements added. Native CPU environment and nvc withholding differ from exact paper reproduction.'],
             'numeric_auditor_sha256': sab.checksum(AUDITOR),
             'visible_data_manifest_sha256': sab.checksum(OUT / 'visible-data-manifest.json')}
    return packets, overrides, extra


def infer(freeze=False, shard=0, shards=1):
    packets, overrides, extra = configure()
    execute_original = sab.execute

    def execute_snapshot(row, job, command, evaluation=False):
        process = execute_original(row, job, command, evaluation=evaluation)
        if not evaluation and 'jobs' in job.parts:
            # Native wrapper snapshots the primary output only. Capture every
            # artifact now so multi-file tasks are graded per actual attempt.
            index = len(list((job / 'calls').glob('*/response.json')))
            stage = job / 'attempts' / f'{index:02d}'
            sab.setup(stage)
            shutil.copytree(job / 'pred_results', stage / 'pred_results', dirs_exist_ok=True)
        return process

    sab.execute = execute_snapshot
    native.infer(condition_evidence=packets, qualification_path=OUT / 'qualification.json',
                 protocol_extra=extra, freeze_only=freeze, evaluate_attempt=evaluate,
                 task_overrides=overrides,
                 job_filter=lambda iid, rep, arm: ((iid * REPEATS + rep) * 2 + ['original', 'public_api'].index(arm)) % shards == shard,
                 summarize_when_done=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['qualify', 'collect', 'freeze', 'infer', 'summarize'])
    parser.add_argument('--shard', type=int, default=0)
    parser.add_argument('--shards', type=int, default=1)
    args = parser.parse_args()
    if args.mode == 'qualify':
        prepare_data()
    else:
        sab.BENCHMARK, sab.IMAGE = VISIBLE_BENCHMARK, IMAGE
    if args.mode == 'qualify': qualify()
    elif args.mode == 'collect': collect()
    elif args.mode in ('freeze', 'infer'): infer(args.mode == 'freeze', args.shard, args.shards)
    else:
        configure()
        native.summarize()
