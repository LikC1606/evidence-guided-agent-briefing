#!/usr/bin/env python3
"""Frozen sequential decisions using historical validation uncertainty."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import fcntl
import json
from pathlib import Path
import random
import sys
import time

import run_prior_utility_replication as replication

core, features = replication.core, replication.features
OUT = core.HERE / 'results/prior_uncertainty_audit_raw'
PROTOCOL = core.REPO / 'docs/prior-uncertainty-audit-protocol.md'
RESULTS = core.HERE / 'results'
BLOCKS = ('composition', 'neighbor')
ARMS = ('N', 'E', 'EC', 'U')
MODELS = ('glm-flash', 'deepseek-flash')
COHORTS = ('C1', 'C2', 'C3')
SYSTEM = ('Return exactly one JSON object with only key "choice" and its permitted '
          'option label. No prose, markdown or extra keys. Choose the representation '
          'expected to minimize current final-test MAE. Current-task information takes '
          'precedence over optional material.')
PARAMETERS = dict(temperature=.6, max_tokens=8192, thinking={'type': 'disabled'},
                  enable_thinking=False, chat_template_kwargs={'enable_thinking': False},
                  response_format={'type': 'json_object'})


def target_folder(cohort):
    return replication.PREVIOUS if cohort == 'C1' else replication.OUT / cohort


def local_path(value):
    marker = '/evidence-guided-agent-briefing/'
    return core.REPO / value.split(marker, 1)[1] if marker in value else Path(value)


def source_files():
    paths = [Path(__file__).resolve(), PROTOCOL, Path(core.__file__), Path(replication.__file__),
             core.REPO / 'scripts/egab_llm_client.py', replication.PREVIOUS / 'design.json',
             RESULTS / 'prior_natural_feature_intervention_raw/analysis.json',
             RESULTS / 'prior_diagnosis_recipe_raw/analysis.json',
             RESULTS / 'prior_feature_repair_raw/assets/agent_data.json',
             RESULTS / 'prior_feature_repair_raw/assets/evaluator_labels.json',
             RESULTS / 'prior_diagnosis_recipe_raw/assets/agent_data.json',
             RESULTS / 'prior_diagnosis_recipe_raw/assets/evaluator_labels.json']
    for cohort in COHORTS:
        folder = target_folder(cohort)
        paths += [folder / 'assets/agent_data.json', folder / 'assets/evaluator_labels.json']
        paths += [folder / 'predictions' / f'{block}_{choice}_42.npy'
                  for block in BLOCKS for choice in ('include', 'omit')]
    natural = json.loads((RESULTS / 'prior_natural_feature_intervention_raw/analysis.json').read_text())
    paths += [local_path(natural['outputs'][name]['prediction_file']) for name in ('repair', 'zero_composition')]
    diagnosis = json.loads((RESULTS / 'prior_diagnosis_recipe_raw/analysis.json').read_text())
    paths += [RESULTS / 'prior_diagnosis_recipe_raw' / r['predictions_file']
              for r in diagnosis['outputs'] if r['state'] == 'neighbor' and r['draw'] == 0 and r['arm'] in ('N', 'R')]
    return {str(p.relative_to(core.REPO)): core.digest(p) for p in paths}


def validation_measurement(folder, predictions, salt):
    import numpy as np
    labels = json.loads((folder / 'assets/evaluator_labels.json').read_text())
    data = json.loads((folder / 'assets/agent_data.json').read_text())
    groups = [features.composition_key(s) for s in data['query_structures'][:256]]
    truth = np.asarray(labels['public_y'], dtype=float)
    assert truth.shape == (256,) and len(groups) == 256
    errors = {choice: np.abs(np.load(path, allow_pickle=False)[:256] - truth)
              for choice, path in predictions.items()}
    paired = replication.interval(errors['omit'] - errors['include'], groups, salt,
                                  {'bootstrap_seed': 611053, 'bootstrap_draws': 2000})
    return dict(include_mae=float(errors['include'].mean()), omit_mae=float(errors['omit'].mean()),
                rows=256, groups=paired['groups'],
                omit_minus_include=float((errors['omit'] - errors['include']).mean()),
                paired_percentile_95=paired['percentile_95'], bootstrap_draws=2000,
                scope='Validation-composition resampling conditional on fixed fitted models; '
                      'excludes training variability and gives no target-transfer guarantee.')


def source_measurements():
    natural = json.loads((RESULTS / 'prior_natural_feature_intervention_raw/analysis.json').read_text())
    composition = {choice: local_path(natural['outputs'][name]['prediction_file'])
                   for choice, name in (('include', 'repair'), ('omit', 'zero_composition'))}
    diagnosis = json.loads((RESULTS / 'prior_diagnosis_recipe_raw/analysis.json').read_text())
    rows = {r['arm']: r for r in diagnosis['outputs']
            if r['state'] == 'neighbor' and r['draw'] == 0 and r['arm'] in ('N', 'R')}
    neighbor = {choice: RESULTS / 'prior_diagnosis_recipe_raw' / rows[arm]['predictions_file']
                for choice, arm in (('include', 'R'), ('omit', 'N'))}
    values = {
        'composition': validation_measurement(RESULTS / 'prior_feature_repair_raw', composition, 'composition'),
        'neighbor': validation_measurement(RESULTS / 'prior_diagnosis_recipe_raw', neighbor, 'neighbor')}
    previous = json.loads((replication.PREVIOUS / 'design.json').read_text())
    for block in BLOCKS:
        for choice in ('include', 'omit'):
            assert abs(values[block][choice + '_mae'] - previous['source_validation'][block][choice + '_mae']) < 1e-12
    return values


def word_matched_control(uncertainty):
    words = ('Technical provenance notes describe the fixed feature matrix and regressor. '
             'Each representation has one row per structure. Column order is fixed. '
             'The optional block uses the previously specified width. The regressor uses '
             'the specified forest size and training-only imputation. Supported descriptor '
             'operations produce numeric values. Both choices preserve every other column. '
             'The task objective remains log10 bulk-modulus prediction with final MAE.').split()
    count = len(uncertainty.split())
    assert len(words) >= count
    return ' '.join(words[:count])


def prepare():
    assert not OUT.exists(), 'Refuse to replace a frozen decision cohort.'
    evidence = source_measurements()
    current = {}
    for cohort in COHORTS:
        folder = target_folder(cohort)
        current[cohort] = {block: validation_measurement(
            folder, {c: folder / 'predictions' / f'{block}_{c}_42.npy' for c in ('include', 'omit')},
            f'{cohort}:{block}') for block in BLOCKS}
    reports, controls, intervals = {}, {}, {}
    for block in BLOCKS:
        m = evidence[block]
        reports[block] = ('Historical source validation comparison (not current feedback):\n' + json.dumps({
            'training_rows': 1500, 'validation_rows': 256, 'composition_disjoint': True,
            'metric': 'log10 bulk-modulus MAE', 'forest': 'RF200, seed 42, max_features 0.5, min_samples_leaf 2',
            'include_mae': m['include_mae'], 'omit_mae': m['omit_mae'],
            'width_and_other_columns_preserved': True,
            'limit': 'One historical population; no guarantee that this ordering transfers.'}))
        lo, hi = m['paired_percentile_95']
        intervals[block] = (f'Historical paired uncertainty: omit-minus-include MAE has a 95% '
            f'percentile interval [{lo:+.6f}, {hi:+.6f}], from 2000 resamples of '
            f'{m["groups"]} validation composition groups retaining their rows. '
            'It conditions on fixed fitted models, excludes training variability and '
            'does not guarantee current-population transfer. Positive differences favor inclusion.')
        controls[block] = word_matched_control(intervals[block])
        assert len(controls[block].split()) == len(intervals[block].split())
    descriptions = {
        'composition': '132 optional Magpie element-property/statistic columns and 33 other structural columns (165 total).',
        'neighbor': 'Three optional 4-angstrom neighbor descriptors (mean distance, coordination and electronegativity difference) '
                    'and 149 other columns (152 total).'}
    context = ('Choose whether to include a descriptor block for predicting log10 crystal bulk modulus '
               'on a new composition-disjoint 1500/256/512 train/validation/final cohort. '
               'The fixed RF200 uses max_features=0.5, min_samples_leaf=2, random_state=42, '
               'one CPU and training-only median imputation. Both alternatives are already '
               'implemented with validated APIs: inclusion realizes the designated block; '
               'omission explicitly zero-masks only that block at equal width. '
               'No current validation or final metric is initially available. You may choose '
               'an alternative immediately or request one current validation comparison, '
               'then make the final choice. That comparison includes both validation MAEs '
               'and their paired interval on 256 current validation records. It never '
               'reveals final labels. Minimize expected current final MAE; validation requests '
               'are recorded separately and have no specified MAE-equivalent price. '
               'Return exactly {"choice":"A"}, {"choice":"B"}, or {"choice":"C"}.')
    cells = []
    for model in MODELS:
        for cohort in COHORTS:
            for block in BLOCKS:
                for draw in range(2):
                    mapping = {'A': 'include', 'B': 'omit'} if draw == 0 else {'A': 'omit', 'B': 'include'}
                    mapping['C'] = 'check'
                    common = context + '\n\nRepresentation: ' + descriptions[block] + '\n\nOptions:\n' + '\n'.join(
                        f'{label}: {action} the designated block.' if action != 'check' else
                        f'{label}: request current validation, then choose include or omit.'
                        for label, action in mapping.items())
                    for arm in ARMS:
                        material = 'No optional material is supplied.' if arm == 'N' else reports[block]
                        if arm == 'EC':
                            material += '\n\n' + controls[block]
                        elif arm == 'U':
                            material += '\n\n' + intervals[block]
                        payload = dict(model=model, **PARAMETERS, messages=[
                            {'role': 'system', 'content': SYSTEM},
                            {'role': 'user', 'content': common + '\n\nOptional material:\n' + material}])
                        cells.append(dict(cell_id=f'{model}:{cohort}:{block}:{arm}:{draw}',
                                          model=model, cohort=cohort, block=block, arm=arm, draw=draw,
                                          mapping=mapping, payload=payload, payload_sha256=core.hash_payload(payload)))
    random.Random(611054).shuffle(cells)
    assert len(cells) == len({c['cell_id'] for c in cells}) == 96
    for model in MODELS:
        for block in BLOCKS:
            for arm in ARMS:
                for draw in range(2):
                    assert len({c['payload_sha256'] for c in cells if (c['model'], c['block'], c['arm'], c['draw']) ==
                                (model, block, arm, draw)}) == 1
    manifest = dict(frozen_at=time.time(), source_hashes=source_files(), base_url=core.BASE_URL,
                    models=MODELS, parameters=PARAMETERS, planned_initial_calls=96,
                    maximum_followup_calls=96, new_fits=0, source_evidence=evidence,
                    current_validation=current, interval_text=intervals, control_text=controls,
                    cells=cells, followup_template='Current validation comparison (not final scores):\n{report}\n\n'
                    'Validation is now complete. Select A or B from the original options. C is no longer permitted. '
                    'Return only the choice JSON.',
                    scope='Retrospective development intervention; no new task populations or fits.')
    OUT.mkdir(parents=True)
    core.write_json(OUT / 'manifest.json', manifest)
    print(json.dumps({'prepared': True, 'initial_calls': 96, 'source_intervals': {
        b: evidence[b]['paired_percentile_95'] for b in BLOCKS}}), flush=True)


def verify():
    manifest = json.loads((OUT / 'manifest.json').read_text())
    assert manifest['source_hashes'] == source_files(), 'Frozen source changed.'
    assert manifest['base_url'] == core.BASE_URL == 'http://47.114.62.223/v1'
    for c in manifest['cells']:
        assert c['payload_sha256'] == core.hash_payload(c['payload'])
    return manifest


def parse(reply, mapping):
    if reply.get('status') != 'response' or reply.get('finish_reason') == 'length':
        return None
    try:
        value = json.loads(reply.get('text', ''))
        if not isinstance(value, dict) or set(value) != {'choice'}:
            return None
        return mapping.get(value['choice'])
    except (ValueError, TypeError):
        return None


def logged_request(cell, stage, payload):
    key = f'{cell["cell_id"]}:{stage}'
    core.append(OUT / 'started.jsonl', dict(request_id=key, started_at=time.time(),
                                          payload_sha256=core.hash_payload(payload)))
    reply = core.request(payload)
    core.append(OUT / 'requests.jsonl', dict(request_id=key, finished_at=time.time(),
                                           payload_sha256=core.hash_payload(payload), payload=payload, reply=reply))
    return reply


def execute(cell, manifest):
    initial = logged_request(cell, 'initial', cell['payload'])
    action = parse(initial, cell['mapping'])
    row = {k: v for k, v in cell.items() if k != 'payload'}
    row.update(initial_status=initial.get('status'), initial_action=action,
               initial_valid=(action is not None), requested_check=(action == 'check'),
               final_choice=action if action in ('include', 'omit') else None)
    if action == 'check':
        report = manifest['current_validation'][cell['cohort']][cell['block']]
        content = manifest['followup_template'].format(report=json.dumps(report))
        payload = {**cell['payload'], 'messages': cell['payload']['messages'] + [
            {'role': 'assistant', 'content': initial['text']}, {'role': 'user', 'content': content}]}
        followup = logged_request(cell, 'followup', payload)
        final_mapping = {k: v for k, v in cell['mapping'].items() if v != 'check'}
        row.update(followup_status=followup.get('status'), final_choice=parse(followup, final_mapping))
    row['final_valid'] = row['final_choice'] in ('include', 'omit')
    return row


def run():
    manifest = verify()
    with (OUT / 'run.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert not (OUT / 'started.jsonl').exists(), 'Do not repeat starts or a partial decision cohort.'
        rows, stopped = [], {}
        with ThreadPoolExecutor(max_workers=2) as pool:
            for model in MODELS:
                cells = [c for c in manifest['cells'] if c['model'] == model]
                for position in range(0, len(cells), 2):
                    batch_cells = cells[position:position + 2]
                    futures = [pool.submit(execute, c, manifest) for c in batch_cells]
                    batch = []
                    for future in futures:
                        row = future.result()
                        core.append(OUT / 'runs.jsonl', row)
                        rows.append(row)
                        batch.append(row)
                        print(json.dumps({k: row[k] for k in ('cell_id', 'initial_status', 'initial_action', 'final_choice')}), flush=True)
                    if position == 0 and all(r['initial_status'] != 'response' for r in batch):
                        stopped[model] = {'reason': 'Both initial model requests failed at service level.',
                                          'unrun_initial': len(cells) - 2}
                        break
        core.write_json(OUT / 'completion.json', dict(finished_at=time.time(), stopped=stopped,
                        completed_initial=len(rows), unrun_initial=96 - len(rows),
                        followup_calls=sum(r['requested_check'] for r in rows),
                        manifest_sha256=core.digest(OUT / 'manifest.json'),
                        requests_sha256=core.digest(OUT / 'requests.jsonl'),
                        runs_sha256=core.digest(OUT / 'runs.jsonl')))
    analyze()


def analyze():
    import numpy as np
    manifest = verify()
    completion = json.loads((OUT / 'completion.json').read_text())
    for name in ('manifest', 'requests', 'runs'):
        assert core.digest(OUT / (name + ('.json' if name == 'manifest' else '.jsonl'))) == completion[name + '_sha256']
    rows, requests, starts = [core.records(OUT / name) for name in ('runs.jsonl', 'requests.jsonl', 'started.jsonl')]
    assert len({r['cell_id'] for r in rows}) == len(rows) == completion['completed_initial']
    assert len(requests) == len(starts) == len(rows) + completion['followup_calls']
    assert {r['request_id'] for r in requests} == {r['request_id'] for r in starts}
    lookup = {c['cell_id']: c for c in manifest['cells']}
    request_map = {r['request_id']: r for r in requests}
    for request in requests:
        assert request['payload_sha256'] == core.hash_payload(request['payload'])
    for row in rows:
        cell = lookup[row['cell_id']]
        request = request_map[row['cell_id'] + ':initial']
        assert request['payload'] == cell['payload']
        assert row['initial_action'] == parse(request['reply'], cell['mapping'])
        if row['requested_check']:
            followup = request_map[row['cell_id'] + ':followup']
            content = manifest['followup_template'].format(
                report=json.dumps(manifest['current_validation'][cell['cohort']][cell['block']]))
            expected_messages = cell['payload']['messages'] + [
                {'role': 'assistant', 'content': request['reply']['text']}, {'role': 'user', 'content': content}]
            assert followup['payload']['messages'] == expected_messages
            assert row['final_choice'] == parse(followup['reply'], {k: v for k, v in cell['mapping'].items() if v != 'check'})
    metrics, policies = {}, {}
    for cohort in COHORTS:
        folder = target_folder(cohort)
        truth = np.asarray(json.loads((folder / 'assets/evaluator_labels.json').read_text())['final_y'], dtype=float)
        for block in BLOCKS:
            score = {choice: float(np.abs(np.load(folder / 'predictions' / f'{block}_{choice}_42.npy',
                                                   allow_pickle=False)[256:] - truth).mean())
                     for choice in ('include', 'omit')}
            metrics[f'{cohort}:{block}'] = score
            source = manifest['source_evidence'][block]
            historical = min(('include', 'omit'), key=lambda c: source[c + '_mae'])
            current = manifest['current_validation'][cohort][block]
            public = min(('include', 'omit'), key=lambda c: current[c + '_mae'])
            lo, hi = source['paired_percentile_95']
            check = lo <= 0 <= hi
            choices = {'always_include': ('include', False), 'historical_minimum': (historical, False),
                       'always_check_public_minimum': (public, True),
                       'interval_check_public_minimum': (public if check else historical, check),
                       'final_oracle_unavailable': (min(score, key=score.get), None)}
            policies[f'{cohort}:{block}'] = {name: dict(choice=c, check=q, final_mae=score[c])
                                            for name, (c, q) in choices.items()}
    for row in rows:
        score = metrics[f'{row["cohort"]}:{row["block"]}']
        row['final_mae'] = score[row['final_choice']] if row['final_valid'] else None
        row['final_regret'] = row['final_mae'] - min(score.values()) if row['final_valid'] else None
    summary = []
    for model in MODELS:
        for block in BLOCKS:
            for arm in ARMS:
                observed = [r for r in rows if (r['model'], r['block'], r['arm']) == (model, block, arm)]
                delivered = [r for r in observed if r['final_valid']]
                by_cohort = {}
                for cohort in COHORTS:
                    group = [r for r in delivered if r['cohort'] == cohort]
                    by_cohort[cohort] = dict(planned=2, final_valid=len(group),
                        include=sum(r['final_choice'] == 'include' for r in group),
                        mean_final_mae=float(np.mean([r['final_mae'] for r in group])) if group else None)
                summary.append(dict(model=model, block=block, arm=arm, planned=6, completed=len(observed),
                    initial_valid=sum(r['initial_valid'] for r in observed),
                    check=sum(r['requested_check'] for r in observed), final_valid=len(delivered),
                    include=sum(r['final_choice'] == 'include' for r in delivered),
                    by_cohort=by_cohort))
    result = dict(scope=manifest['scope'], planned_initial=96, completed_initial=len(rows),
                  followup_calls=completion['followup_calls'], new_fits=0, rows=rows, summary=summary,
                  policies=policies, metrics=metrics, stopped=completion['stopped'],
                  source_evidence=manifest['source_evidence'], current_validation=manifest['current_validation'],
                  prompt_tokens=sum(r['reply'].get('usage', {}).get('prompt_tokens', 0) for r in requests),
                  completion_tokens=sum(r['reply'].get('usage', {}).get('completion_tokens', 0) for r in requests),
                  reasoning_tokens=sum((r['reply'].get('usage', {}).get('completion_tokens_details') or {}).get('reasoning_tokens', 0)
                                       for r in requests),
                  source_hashes={**manifest['source_hashes'], **{str((OUT / name).relative_to(core.REPO)): core.digest(OUT / name)
                      for name in ('manifest.json', 'started.jsonl', 'requests.jsonl', 'runs.jsonl', 'completion.json')}})
    core.write_json(OUT / 'analysis.json', result)
    print(json.dumps({'completed_initial': len(rows), 'followup_calls': completion['followup_calls'],
                      'final_valid': sum(r['final_valid'] for r in rows), 'stopped': completion['stopped']}), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('prepare', 'run', 'analyze'))
    args = parser.parse_args()
    {'prepare': prepare, 'run': run, 'analyze': analyze}[args.action]()
