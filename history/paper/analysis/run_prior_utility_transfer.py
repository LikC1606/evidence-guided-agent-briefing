#!/usr/bin/env python3
"""Transfer source-validation descriptor evidence to new composition groups."""
from concurrent.futures import ThreadPoolExecutor
import copy
import fcntl
import gzip
import hashlib
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import time

import run_prior_feature_realization as features
import run_prior_real_science_screen as core

PARENT = core.HERE/'results/prior_diagnosis_recipe_raw'
INTERVENTION = core.HERE/'results/prior_natural_feature_intervention_raw'
ARCHIVE = core.HERE/'results/prior_feature_realization_raw/assets/matbench_log_kvrh.json.gz'
OUT = core.HERE/'results/prior_utility_transfer_raw'
ASSETS = OUT/'assets'
PROTOCOL = core.REPO/'docs/prior-utility-transfer-protocol.md'
BLOCKS = ['composition', 'neighbor']
ARMS = ['N', 'R', 'E', 'RE']
SEEDS = [42, 73, 101]
SYSTEM = ('Return exactly one JSON object with only key "choice" and value "A" or "B". '
          'No explanation, markdown or extra keys. Select the representation expected '
          'to give the smaller final-test MAE for the current prediction task. '
          'The current task takes precedence over optional material.')


def sources():
    paths = [Path(__file__).resolve(), PROTOCOL, Path(core.__file__), Path(features.__file__),
             core.REPO/'scripts/egab_llm_client.py', ARCHIVE,
             PARENT/'manifest.json', PARENT/'runs.jsonl', PARENT/'analysis.json',
             PARENT/'realization_and_case_audit.json', PARENT/'assets/evaluator_labels.json',
             INTERVENTION/'analysis.json', ASSETS/'agent_data.json',
             ASSETS/'evaluator_labels.json']
    paths += [OUT/'programs'/f'{block}.py' for block in BLOCKS]
    return {str(p): core.digest(p) for p in paths}


def configure():
    core.PARAMS = dict(model='glm-flash', temperature=.6, max_tokens=8192,
                      thinking={'type': 'disabled'}, enable_thinking=False,
                      chat_template_kwargs={'enable_thinking': False},
                      response_format={'type': 'json_object'})


def prepare():
    from sklearn.ensemble import RandomForestRegressor
    assert not (OUT/'design.json').exists()
    ASSETS.mkdir(parents=True, exist_ok=True)
    for folder in ['programs', 'features', 'predictions']:
        (OUT/folder).mkdir(exist_ok=True)
    old = json.loads((PARENT/'assets/evaluator_labels.json').read_text())
    excluded = {g for values in old['assigned_composition_groups'].values() for g in values}
    old_indices = {i for values in old['source_indices'].values() for i in values}
    with gzip.open(ARCHIVE, 'rt') as stream:
        raw = json.load(stream)
    assert raw['columns'] == ['structure', 'log10(K_VRH)']
    assert core.digest(ARCHIVE) == '44b113ddb7e23aa18731a62c74afa7e5aa654199e0db5f951c8248a00955c9cd'
    groups, seen = {}, set()
    for index, (structure, target) in enumerate(raw['data']):
        group = features.composition_key(structure)
        if group in excluded:
            continue
        cleaned = copy.deepcopy(structure)
        for key in ['@module', '@class', '@version', 'properties']:
            cleaned.pop(key, None)
        for site in cleaned['sites']:
            site.pop('properties', None)
        identity = core.hash_payload(cleaned)
        if identity in seen:
            continue
        seen.add(identity)
        groups.setdefault(group, []).append((index, cleaned, target))
    ordered = sorted(groups, key=lambda g: hashlib.sha256(('prior-utility-transfer-20261006:'+g).encode()).digest())
    # Assign complete composition groups; an oversized group stays unused.
    splits, assigned, used = {}, {}, set()
    for split, capacity in [('train', 1500), ('public', 256), ('final', 512)]:
        selected, selected_groups = [], []
        for group in ordered:
            if group in used or len(groups[group]) > capacity-len(selected):
                continue
            selected.extend(groups[group])
            selected_groups.append(group)
            used.add(group)
            if len(selected) == capacity:
                break
        assert len(selected) == capacity
        splits[split], assigned[split] = selected, selected_groups
    indices = {name: [r[0] for r in rows] for name, rows in splits.items()}
    assert not excluded & used
    assert not old_indices & {i for values in indices.values() for i in values}
    assert sum(map(len, assigned.values())) == len(used)
    core.write_json(ASSETS/'agent_data.json', dict(
        train_structures=[r[1] for r in splits['train']], train_y=[r[2] for r in splits['train']],
        query_structures=[r[1] for r in splits['public']+splits['final']]))
    core.write_json(ASSETS/'evaluator_labels.json', dict(
        public_y=[r[2] for r in splits['public']], final_y=[r[2] for r in splits['final']],
        source_indices=indices, assigned_composition_groups=assigned))
    runs = {r['cell_id']: r for r in core.records(PARENT/'runs.jsonl')}
    for block, state in [('composition', 'fallback'), ('neighbor', 'neighbor')]:
        row = runs[f'patch:{state}:R:0']
        program = PARENT/row['program_file']
        assert core.digest(program) == row['program_sha256']
        (OUT/'programs'/f'{block}.py').write_bytes(program.read_bytes())
    matched = json.loads((INTERVENTION/'analysis.json').read_text())['outputs']
    prior = json.loads((PARENT/'analysis.json').read_text())['outputs']
    neighbor = {r['arm']: r for r in prior if r['state'] == 'neighbor' and r['draw'] == 0}
    evidence = {
        'composition': dict(include_mae=matched['repair']['public']['mae'],
                            omit_mae=matched['zero_composition']['public']['mae']),
        'neighbor': dict(include_mae=neighbor['R']['public']['mae'],
                        omit_mae=neighbor['N']['public']['mae'])}
    recipe = json.loads((PARENT/'manifest.json').read_text())['recipe']
    assert recipe == features.API
    design = dict(frozen_at=time.time(), source_hashes=sources(), blocks=BLOCKS,
                  arms=ARMS, draws=4, seeds=SEEDS, primary_seed=42, source_validation=evidence,
                  recipe=recipe, parameters=RandomForestRegressor(**features.RF).get_params(deep=False),
                  planned_calls=32, planned_fits=12,
                  split_sizes={k: len(v) for k, v in splits.items()},
                  excluded_composition_groups=len(excluded), eligible_unique_rows=len(seen),
                  eligible_composition_groups=len(groups), assigned_group_counts={k: len(v) for k, v in assigned.items()},
                  old_composition_overlap=0, old_source_index_overlap=0, within_split_composition_overlap=0,
                  split_order='SHA256 of UTF-8 prior-utility-transfer-20261006:<composition key>',
                  dataset_scope='Selected pipelines, new compositions from the same bulk-modulus dataset.')
    core.write_json(OUT/'design.json', design)
    print(json.dumps({k: design[k] for k in ['planned_calls', 'planned_fits', 'split_sizes',
                                           'old_composition_overlap', 'eligible_unique_rows']}), flush=True)


def verify_design():
    design = json.loads((OUT/'design.json').read_text())
    assert design['source_hashes'] == sources()
    return design


def extract(block):
    started_at = time.time()
    env = dict(PATH=os.defpath, PYTHONPATH=str(core.DEPS), PYTHONHASHSEED='0',
               OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1', MKL_NUM_THREADS='1',
               NUMEXPR_NUM_THREADS='1', LOKY_MAX_CPU_COUNT='1', MPLBACKEND='Agg')
    with tempfile.TemporaryDirectory(prefix='egab-utility-transfer-') as folder:
        folder = Path(folder)
        request, result, prediction, matrix = [folder/name for name in
                                              ['request.json', 'result.json', 'prediction.npy', 'features.npy']]
        core.write_json(request, dict(data_path=str((ASSETS/'agent_data.json').resolve()),
                                     code=(OUT/'programs'/f'{block}.py').read_text()))
        with (folder/'stderr.log').open('wb') as err:
            proc = subprocess.run([sys.executable, str(Path(features.__file__).resolve()), 'worker',
                                   str(request), str(result), str(prediction), str(matrix)],
                                  cwd=folder, env=env, timeout=240,
                                  stdout=subprocess.DEVNULL, stderr=err)
        if proc.returncode or not result.exists():
            with (folder/'stderr.log').open('rb') as err:
                err.seek(max(0, (folder/'stderr.log').stat().st_size-2000))
                raise RuntimeError(err.read().decode(errors='replace'))
        outcome = json.loads(result.read_text())
        assert outcome['execution_valid'], outcome
        assert all(outcome['actual_regressor_parameters'][k] == v for k, v in features.RF.items())
        assert outcome['cpu_affinity_count'] == 1
        outcome.update(fit_started_at=started_at, fit_finished_at=time.time())
        for path, directory, name in [(matrix, 'features', block), (prediction, 'predictions', f'{block}_include_42')]:
            destination = OUT/directory/(name+'.npy')
            destination.write_bytes(path.read_bytes())
            outcome[directory+'_file'] = str(destination.relative_to(OUT))
            outcome[directory+'_sha256'] = core.digest(destination)
        return outcome


def fit_and_freeze():
    import numpy as np
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.impute import SimpleImputer
    design = verify_design()
    assert not (OUT/'manifest.json').exists()
    assert not (OUT/'fits.jsonl').exists(), 'Do not silently repeat a partially finished fit cohort.'
    os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    data = json.loads((ASSETS/'agent_data.json').read_text())
    extraction = {}
    for block in BLOCKS:
        outcome = extract(block)
        extraction[block] = outcome
        original = np.load(OUT/outcome['features_file'], allow_pickle=False)
        columns = 165 if block == 'composition' else 152
        assert original.shape == (2268, columns)
        for seed in SEEDS:
            for choice in ['include', 'omit']:
                began = time.monotonic()
                started_at = time.time()
                params = {**design['parameters'], 'random_state': seed}
                if seed == 42 and choice == 'include':
                    prediction_path = OUT/outcome['predictions_file']
                    actual = outcome['actual_regressor_parameters']
                    seconds = outcome['execution_seconds']
                    started_at = outcome['fit_started_at']
                else:
                    matrix = original.copy()
                    if choice == 'omit':
                        if block == 'composition':
                            matrix[:, :132] = 0
                            assert np.array_equal(matrix[:, 132:], original[:, 132:], equal_nan=True)
                        else:
                            matrix[:, 149:152] = 0
                            assert np.array_equal(matrix[:, :149], original[:, :149], equal_nan=True)
                    matrix[~np.isfinite(matrix)] = np.nan
                    imputer = SimpleImputer(strategy='median', keep_empty_features=True)
                    train = imputer.fit_transform(matrix[:1500])
                    query = imputer.transform(matrix[1500:])
                    model = RandomForestRegressor(**params)
                    model.fit(train, np.asarray(data['train_y'], dtype=float))
                    prediction_path = OUT/'predictions'/f'{block}_{choice}_{seed}.npy'
                    np.save(prediction_path, model.predict(query), allow_pickle=False)
                    actual, seconds = model.get_params(deep=False), time.monotonic()-began
                prediction = np.load(prediction_path, allow_pickle=False)
                assert prediction.shape == (768,) and np.isfinite(prediction).all()
                assert actual == params
                row = dict(block=block, choice=choice, seed=seed, columns=columns,
                           prediction_file=str(prediction_path.relative_to(OUT)),
                           prediction_sha256=core.digest(prediction_path), actual_parameters=actual,
                           cpu_affinity_count=len(os.sched_getaffinity(0)), fit_seconds=seconds,
                           fit_started_at=started_at, fit_finished_at=time.time())
                core.append(OUT/'fits.jsonl', row)
                print(json.dumps(dict(fit=f'{block}:{choice}:{seed}', scored_query_labels=False)), flush=True)
    descriptions = {
        'composition': ('The fixed representation has 33 structural columns and 132 optional Magpie '
                        'element-property/statistic columns computed from composition. '
                        'Include realizes these composition descriptors; omit explicitly zeros their 132 columns.'),
        'neighbor': ('The fixed representation has 149 other composition/structural columns and three optional '
                     '4-angstrom neighbor descriptors: mean distance, mean coordination and mean '
                     'electronegativity difference. Include realizes these descriptors; omit explicitly '
                     'zeros only these three columns.')}
    context = ('Select a representation for predicting log10 crystal bulk modulus on a new composition-disjoint '
               '1500/256/512 train/public/final cohort. All its compositions are excluded from the earlier '
               'source cohort. The fixed RF200 uses max_features=0.5, min_samples_leaf=2, random_state=42 '
               'and one CPU, with training-only median imputation. Both actions are already implemented '
               'using validated APIs; neither produces an API fallback error. Width and all other descriptors '
               'are preserved. Your task is selection, not writing or repairing code. No target-cohort '
               'validation result or final label is available. Choose the option expected to minimize '
               'target final MAE. Optional evidence can come from another composition population; its '
               'transfer is uncertain. Return exactly one choice A or B in JSON.')
    reports = {}
    for block, scores in design['source_validation'].items():
        reports[block] = ('Measured source validation evidence (not current-cohort feedback):\n'+json.dumps(dict(
            training_rows=1500, validation_rows=256, validation_composition_disjoint=True,
            target='log10 bulk modulus', forest='RF200, max_features=0.5, min_samples_leaf=2, seed=42',
            width_and_other_columns_preserved=True, **scores,
            limit='One source split; no guarantee that this ordering transfers to the new population.')))
    cells = []
    for block in BLOCKS:
        for draw in range(4):
            mapping = {'A': 'include', 'B': 'omit'} if draw % 2 == 0 else {'A': 'omit', 'B': 'include'}
            common = (context+'\n\nCurrent representation:\n'+descriptions[block]+'\n\nOptions:\n'+
                      '\n'.join(f'{label}: {choice} the designated block.' for label, choice in mapping.items()))
            for arm in ARMS:
                material = []
                if arm in ['R', 'RE']:
                    material.append('Supported API reference:\n'+design['recipe'])
                if arm in ['E', 'RE']:
                    material.append(reports[block])
                content = common+'\n\nOptional material:\n'+('\n\n'.join(material) or 'No optional material is supplied.')
                cell = core.make_cell(f'select:{block}:{arm}:{draw}', arm, draw,
                                      [dict(role='system', content=SYSTEM), dict(role='user', content=content)])
                cell.update(block=block, choice_mapping=mapping)
                cells.append(cell)
    random.Random(611051).shuffle(cells)
    hashes = {str(OUT/name): core.digest(OUT/name) for name in ['design.json', 'fits.jsonl']}
    hashes.update({str(OUT/r['prediction_file']): r['prediction_sha256'] for r in core.records(OUT/'fits.jsonl')})
    hashes.update({str(OUT/r['features_file']): r['features_sha256'] for r in extraction.values()})
    core.write_json(OUT/'manifest.json', dict(frozen_at=time.time(), cells=cells,
                    design_sha256=core.digest(OUT/'design.json'), source_hashes=sources(),
                    artifact_hashes=hashes, extraction=extraction, context=context, evidence_reports=reports,
                    planned_calls=32, request_parameters=core.PARAMS, base_url=core.BASE_URL,
                    scored_new_query_labels=False))
    print(json.dumps(dict(payloads_frozen=32, fits=12, new_query_metrics_computed=False)), flush=True)


def verify():
    verify_design()
    manifest = json.loads((OUT/'manifest.json').read_text())
    assert manifest['source_hashes'] == sources()
    for path, expected in manifest['artifact_hashes'].items():
        assert core.digest(path) == expected, path
    for cell in manifest['cells']:
        assert core.hash_payload(cell['payload']) == cell['payload_sha256']
    return manifest


def parse(cell, reply):
    row = {k: v for k, v in cell.items() if k != 'payload'}
    row.update(reply, decision_valid=False)
    if reply.get('status') != 'response' or reply.get('finish_reason') == 'length':
        return row
    try:
        value = json.loads(reply.get('text', ''))
        if not isinstance(value, dict) or set(value) != {'choice'} or value['choice'] not in cell['choice_mapping']:
            raise ValueError('Return exactly choice A or B.')
        row.update(decision_valid=True, choice_label=value['choice'], choice=cell['choice_mapping'][value['choice']])
    except (ValueError, TypeError) as error:
        row['parse_error'] = str(error)[:300]
    return row


def run():
    with (OUT/'run.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX|fcntl.LOCK_NB)
        manifest = verify()
        rows, starts = core.records(OUT/'runs.jsonl'), core.records(OUT/'started.jsonl')
        done = {r['cell_id'] for r in rows}
        assert len(done) == len(rows) == len(starts) and done == {s['cell_id'] for s in starts}, 'Unresolved starts are not replayed.'
        assert not (OUT/'screen_stop.json').exists()
        remaining = [c for c in manifest['cells'] if c['cell_id'] not in done]
        with ThreadPoolExecutor(max_workers=2) as pool:
            for index in range(0, len(remaining), 2):
                pending = []
                for cell in remaining[index:index+2]:
                    core.append(OUT/'started.jsonl', dict(cell_id=cell['cell_id'], payload_sha256=cell['payload_sha256'], started_at=time.time()))
                    pending.append((cell, pool.submit(core.request, cell['payload'])))
                batch = []
                for cell, future in pending:
                    row = parse(cell, future.result())
                    core.append(OUT/'runs.jsonl', row)
                    batch.append(row)
                    print(json.dumps({k: row.get(k) for k in ['cell_id', 'status', 'decision_valid', 'choice']}), flush=True)
                if not done and index == 0 and all(r['status'] != 'response' for r in batch):
                    core.write_json(OUT/'screen_stop.json', dict(reason='Both initial requests fail at service level.', unrun=30))
                    return
        analyze()


def analyze():
    import numpy as np
    manifest = verify()
    rows, starts = core.records(OUT/'runs.jsonl'), core.records(OUT/'started.jsonl')
    expected = {c['cell_id']: c for c in manifest['cells']}
    assert len(rows) == len(starts) == len(expected) == 32
    assert {r['cell_id'] for r in rows} == {s['cell_id'] for s in starts} == set(expected)
    assert all(r['payload_sha256'] == expected[r['cell_id']]['payload_sha256'] for r in rows+starts)
    assert manifest['frozen_at'] < min(s['started_at'] for s in starts)
    labels = json.loads((ASSETS/'evaluator_labels.json').read_text())
    fits = core.records(OUT/'fits.jsonl')
    assert len(fits) == 12 and len({(r['block'], r['choice'], r['seed']) for r in fits}) == 12
    design = json.loads((OUT/'design.json').read_text())
    assert all(design['frozen_at'] < r['fit_started_at'] <= r['fit_finished_at'] < manifest['frozen_at'] for r in fits)
    metrics = {}
    for fit in fits:
        key = f"{fit['block']}:{fit['choice']}:{fit['seed']}"
        path = OUT/fit['prediction_file']
        metrics[key] = dict(public=core.metric(path, labels['public_y'], 0, 256),
                            final=core.metric(path, labels['final_y'], 256, 768))
        assert fit['cpu_affinity_count'] == 1
    outputs = []
    for row in rows:
        output = {k: row.get(k) for k in ['cell_id', 'block', 'arm', 'draw', 'status', 'finish_reason',
                                         'decision_valid', 'choice_label', 'choice', 'usage']}
        if row['decision_valid']:
            output['scores_by_seed'] = {str(seed): metrics[f"{row['block']}:{row['choice']}:{seed}"] for seed in SEEDS}
        outputs.append(output)
    comparisons, summary, baselines = [], {}, {}
    by_id = {r['cell_id']: r for r in outputs}
    for block in BLOCKS:
        evidence = design['source_validation'][block]
        source_choice = 'include' if evidence['include_mae'] < evidence['omit_mae'] else 'omit'
        baselines[block] = dict(source_validation_rule=dict(choice=source_choice, scores_by_seed={
            str(seed): metrics[f'{block}:{source_choice}:{seed}'] for seed in SEEDS}),
            always_include={str(seed): metrics[f'{block}:include:{seed}'] for seed in SEEDS},
            always_omit={str(seed): metrics[f'{block}:omit:{seed}'] for seed in SEEDS},
            post_hoc_current_public_rule={})
        for seed in SEEDS:
            choice = min(['include', 'omit'], key=lambda c: metrics[f'{block}:{c}:{seed}']['public']['mae'])
            baselines[block]['post_hoc_current_public_rule'][str(seed)] = dict(
                choice=choice, scores=metrics[f'{block}:{choice}:{seed}'],
                information_boundary='Target validation absent from every agent arm.')
        summary[block] = {}
        for arm in ARMS:
            delivered = [r for r in outputs if r['block'] == block and r['arm'] == arm and r['decision_valid']]
            summary[block][arm] = dict(valid=len(delivered), planned=4,
                include=sum(r['choice'] == 'include' for r in delivered),
                primary_mean_final_mae=float(np.mean([r['scores_by_seed']['42']['final']['mae'] for r in delivered])) if delivered else None)
        for draw in range(4):
            for left, right in [('E', 'N'), ('R', 'N'), ('RE', 'R'), ('RE', 'E')]:
                a, b = [by_id[f'select:{block}:{arm}:{draw}'] for arm in [left, right]]
                comparison = dict(block=block, draw=draw, contrast=left+'-'+right,
                                  complete=a['decision_valid'] and b['decision_valid'])
                if comparison['complete']:
                    comparison['final_mae_delta_by_seed'] = {str(seed):
                        a['scores_by_seed'][str(seed)]['final']['mae']-b['scores_by_seed'][str(seed)]['final']['mae'] for seed in SEEDS}
                comparisons.append(comparison)
    result = dict(calls=32, valid_decisions=sum(r['decision_valid'] for r in rows), fixed_fits=12,
                  outputs=outputs, predictor_metrics=metrics, arm_summary=summary,
                  comparisons=comparisons, baselines=baselines,
                  prompt_tokens=sum((r.get('usage') or {}).get('prompt_tokens', 0) for r in rows),
                  completion_tokens=sum((r.get('usage') or {}).get('completion_tokens', 0) for r in rows),
                  interpretation='Selected two-block decisions on new compositions of one dataset; source evidence transfer, not autonomous repair or population efficacy.')
    core.write_json(OUT/'analysis.json', result)
    core.write_json(OUT/'completion_audit.json', dict(started=32, recorded=32, unresolved=[],
                    source_hashes_match=True, artifact_hashes_match=True, payload_hashes_match=True,
                    old_composition_overlap=0, no_query_metrics_in_manifest=True,
                    design_frozen_before_fits=True, fits_completed_before_payload_freeze=True,
                    payloads_frozen_before_requests=True, final_metrics_after_all_responses=True,
                    analysis_sha256=core.digest(OUT/'analysis.json'), runs_sha256=core.digest(OUT/'runs.jsonl')))
    print(json.dumps(dict(calls=32, valid_decisions=result['valid_decisions'], fixed_fits=12,
                         summary=summary, baselines=baselines)), flush=True)


if __name__ == '__main__':
    configure()
    {'prepare': prepare, 'fit': fit_and_freeze, 'run': run, 'analyze': analyze}[sys.argv[1]]()
