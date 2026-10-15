#!/usr/bin/env python3
"""Freeze and run FIRE/prose+gate/EGAB+gate on new uniform development claims."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import copy
import dataclasses
import json
import os
from pathlib import Path
import random
import shutil
import socket
import threading
import time
import types

import fire_egab_adapter as old_adapter
from fire_egab_v2_adapter import GatedEvidenceModel
import run_fire_egab_development as v1
import run_fire_pilot as pilot
import run_fire_serper_reproduction as serper

ROOT = pilot.PROJECT / 'artifacts/fire-egab-development-v2-20261014'
CONFIG = pilot.PROJECT / 'configs/fire_egab_prior_v2.json'
ARMS = v1.ARMS


def prepare():
    protocol = json.loads(CONFIG.read_text())
    previous = pilot.PROJECT / protocol['previous_version']
    old = json.loads((previous / 'manifest.json').read_text())
    config = json.loads((pilot.PROJECT / 'configs/fire_egab_prior_v1.json').read_text())
    assert pilot.sha(pilot.PROJECT / 'configs/fire_egab_prior_v1.json') == old['config_sha256']
    for name, digest in old['adapter_hashes'].items():
        assert pilot.sha(pilot.PROJECT / name) == digest, 'v1 implementation changed'
    for name, digest in old['source_hashes'].items():
        assert pilot.sha(pilot.UPSTREAM / name) == digest
    bundle = copy.deepcopy(json.loads((previous / 'prior_cards.json').read_text()))
    for source in bundle['sources']:
        source_path = ROOT / source['snapshot_path']
        source_path.parent.mkdir(parents=True, exist_ok=True)
        if not source_path.exists():
            shutil.copyfile(previous / source['snapshot_path'], source_path)
    bundle['task_id'] = 'fire-factcheckbench-development-v2'
    bundle['prior_version'] = protocol['version']
    bundle['runtime']['finalization_rule'] = (
        'Use a common executable gate in prose and EGAB. Early finalization requires an observed '
        'search and evidence_sufficient=true; unresolved early verdicts become searches in the '
        'same step. At original mandatory finalization always return True or False.')
    checks = {'bundle': v1.prior.validate_bundle(bundle),
              'sources': v1.prior.validate_source_snapshots(bundle, ROOT)}
    assert all(value['status'] == 'ok' for value in checks.values()), checks
    briefs = {a: (previous / f'{a}_brief.md').read_text() if a != 'fire' else '' for a in ARMS}
    data = pilot.UPSTREAM / 'datasets/factcheckbench/data.jsonl'
    assert pilot.sha(data) == old['dataset_sha256']
    rows = [json.loads(line) for line in data.read_text().splitlines() if line.strip()]
    excluded = {t['row_index'] for t in old['tasks']}
    pool = [i for i in range(len(rows)) if i not in excluded]
    selected = sorted(random.Random(protocol['seed']).sample(pool, protocol['sample_size']))
    tasks = [{'id': f'factcheckbench-{i:04d}', 'row_index': i, 'dataset': 'factcheckbench',
              'claim': rows[i]['claim'], 'label': str(rows[i]['label']).lower()} for i in selected]
    manifest = {**old, 'version': protocol['version'], 'seed': protocol['seed'], 'tasks': tasks,
        'expected_episodes': len(tasks) * len(ARMS),
        'labels': {v: sum(t['label'] == v for t in tasks) for v in ('true', 'false')},
        'selection': 'Uniform 80 of the remaining 551 development rows; exclude all v1 rows; no outcome filtering',
        'excluded_v1_indices': sorted(excluded), 'config_sha256': pilot.sha(CONFIG),
        'previous_manifest_sha256': pilot.sha(previous / 'manifest.json'),
        'previous_prior_config_sha256': old['config_sha256'], 'gate': protocol['gate'],
        'bundle_hash': v1.prior.sha256_payload(bundle),
        'adapter_hashes': {name: pilot.sha(pilot.PROJECT / name) for name in (
            'scripts/fire_egab_adapter.py', 'scripts/run_fire_egab_development.py',
            'scripts/fire_egab_v2_adapter.py', 'scripts/run_fire_egab_v2.py',
            'scripts/run_fire_pilot.py', 'scripts/run_fire_serper_reproduction.py',
            'scripts/run_fire_remaining_controls.py')},
        'primary_comparison': 'EGAB+gate vs original FIRE; prose+identical gate controls generic instruction and gate effects',
        'runtime_profile': 'Frozen v1 source rules and briefs; task-local self-reported state; common executable finalization gate',
        'limitations': old['limitations'] + [
            'v2 is motivated by v1 failures; this independent development sample is not a publication holdout',
            'Gate sufficiency is an unverified agent report, not a semantic evidence judge',
            'New live retrieval and stochastic generations prevent direct causal comparison to v1 scores'],
    }
    path = ROOT / 'manifest.json'
    if path.exists():
        assert json.loads(path.read_text()) == manifest, 'Frozen v2 protocol changed'
    else:
        pilot.write(ROOT / 'prior_cards.json', bundle)
        pilot.write(ROOT / 'prior-validation.json', checks)
        for arm in ('prose', 'egab'):
            (ROOT / f'{arm}_brief.md').write_text(briefs[arm])
        (ROOT / 'canonical_AGENTS.md').write_text(v1.prior.render_prior(bundle))
        pilot.write(path, manifest)
    return manifest, config, briefs


def bind_core(core, model, search_callback):
    """Explicitly flag the author's decision/final phases without changing its loop."""
    local = types.ModuleType('fire_v2_task_local')
    local.__dict__.update(core.__dict__)
    local.call_search = search_callback
    for name in ('final_answer_or_next_search', 'must_get_final_answer', 'verify_atomic_claim'):
        function = getattr(core, name)
        copied = types.FunctionType(function.__code__, local.__dict__, function.__name__,
                                    function.__defaults__, function.__closure__)
        copied.__kwdefaults__ = function.__kwdefaults__
        setattr(local, name, copied)
    decision, final = local.final_answer_or_next_search, local.must_get_final_answer
    def decision_phase(claim, *args, **kwargs):
        model.set_phase('decision', claim)
        return decision(claim, *args, **kwargs)
    def final_phase(claim, *args, **kwargs):
        model.set_phase('forced', claim)
        return final(claim, *args, **kwargs)
    local.final_answer_or_next_search = decision_phase
    local.must_get_final_answer = final_phase
    return local


def run_one(task, arm, core, config, brief, proxy):
    folder = ROOT / 'runs' / arm / task['id']
    path = folder / 'result.json'
    if path.exists():
        previous = json.loads(path.read_text())
        if previous['status'] != 'infrastructure_failure':
            return previous
        path.rename(folder / f'result-infrastructure-{time.time_ns()}.json')
    history = []
    model = GatedEvidenceModel(folder, arm, brief, config['cards'], history, proxy,
                               core.utils.extract_json_from_output)
    transport = serper.RecordedTransport(folder, proxy)
    token = v1.TRANSPORT.set(transport)
    def search(query, **kwargs):
        knowledge = core.call_search(query, **kwargs)
        search_id = f'S{len(history)+1}'
        history.append({'search_id': search_id, 'query': query, 'knowledge': knowledge})
        model.mark_search_executed(query, search_id)
        pilot.write(folder / 'public_searches.json', history)
        return knowledge
    local = bind_core(core, model, search)
    started = time.monotonic()
    row = {**task, 'arm': arm, 'status': 'infrastructure_failure', 'prediction': None, 'correct': None}
    try:
        answer, searches, _ = local.verify_atomic_claim(task['claim'], model)
        row['searches'] = searches
        if answer is not None and str(answer.answer).lower() in ('true', 'false'):
            prediction = str(answer.answer).lower()
            row.update(status='completed', prediction=prediction, correct=prediction == task['label'],
                       final_answer=dataclasses.asdict(answer))
        else:
            row['status'] = 'model_output_failure'
    except (Exception, old_adapter.ProviderUnavailable, serper.SearchUnavailable) as exc:
        row['error_type'] = type(exc).__name__
    finally:
        v1.TRANSPORT.reset(token)
        model.client.close()
        transport.session.close()
    usage = [json.loads(p.read_text()).get('usage') or {} for p in folder.glob('calls/*/response.json')]
    gate_events = [json.loads(p.read_text()) for p in folder.glob('gate_events/*.json')]
    row.update(seconds=time.monotonic()-started, model_calls=model.index, search_requests=transport.index,
        input_tokens=sum(u.get('prompt_tokens', 0) for u in usage),
        output_tokens=sum(u.get('completion_tokens', 0) for u in usage),
        accepted_state_changes=model.accepted_updates, rejected_updates=model.rejected_updates,
        final_evidence_state=model.state if arm == 'egab' else None,
        gate_interceptions=model.gate_events, fallback_queries=model.fallback_queries,
        gate_searches_executed=sum(e['executed'] for e in gate_events),
        forced_final_calls=model.forced_final_calls)
    pilot.write(path, row)
    return row


def check_adapter(config, briefs, core):
    # Reuse v1's quote provenance checks; add the actual original-loop gate boundaries.
    v1.check_adapter(config, briefs)
    checks = []
    class ScriptedModel(GatedEvidenceModel):
        def __init__(self, arm, responses, case='default'):
            self.folder = ROOT / 'adapter-check-traces' / arm / case
            self.arm, self.brief, self.cards = arm, briefs[arm], config['cards']
            self.history, self.responses, self.state = [], iter(responses), {}
            self.note, self.phase, self.claim = '', 'unset', ''
            self.index = self.accepted_updates = self.rejected_updates = 0
            self.gate_events = self.fallback_queries = self.forced_final_calls = 0
            self.pending_gate_event = None
            self.parse = core.utils.extract_json_from_output
        def generate(self, prompt):
            self.index += 1
            response = next(self.responses)
            return self._gate_final(response, self.parse(response))[0], {'input_tokens': 0, 'output_tokens': 0}
    for arm in ('prose', 'egab'):
        model = ScriptedModel(arm, [
            '{"final_answer":"False","evidence_sufficient":false,"next_query":"distinguishing query"}',
            '{"final_answer":"True","evidence_sufficient":true}'], 'interception')
        def search(query):
            assert query == 'distinguishing query'
            model.history.append({'search_id': 'S1', 'query': query, 'knowledge': 'An observed passage.'})
            model.mark_search_executed(query, 'S1')
            return 'An observed passage.'
        answer, searches, _ = bind_core(core, model, search).verify_atomic_claim('Example claim', model)
        assert answer.answer == 'True' and len(searches['google_searches']) == 1
        assert model.index == 2 and model.gate_events == 1 and model.forced_final_calls == 0
        event = json.loads((model.folder / 'gate_events/001.json').read_text())
        assert event['executed'] and event['raw_response'].startswith('{"final_answer"')
        checks.append(arm + '_unresolved_final_executes_query_same_step')
        forced = ScriptedModel(arm, ['{"final_answer":"False","evidence_sufficient":false}'], 'forced')
        answer, searches, _ = bind_core(core, forced, search).verify_atomic_claim(
            'Budget exhausted', forced, max_steps=0)
        assert answer.answer == 'False' and forced.gate_events == 0 and forced.forced_final_calls == 1
        checks.append(arm + '_forced_final_unblocked')
        forced.phase = 'decision'
        forced.claim = 'Fallback claim'
        raw = '{"final_answer":"True","evidence_sufficient":true}'
        rewritten, _ = forced._gate_final(raw, forced.parse(raw))
        assert forced.parse(rewritten)['search_query'] == 'Fallback claim'
        checks.append(arm + '_zero_search_final_blocked_even_if_self_report_sufficient')
        raw = '{"search_query":"native query"}'
        assert forced._gate_final(raw, forced.parse(raw))[0] == raw
        checks.append(arm + '_native_query_unchanged')
        limited = ScriptedModel(arm, [
            '{"final_answer":"False","evidence_sufficient":false,"next_query":"distinguishing query"}',
            '{"final_answer":"False","evidence_sufficient":false}'], 'step_limit')
        def limited_search(query):
            limited.history.append({'search_id': 'S1', 'query': query, 'knowledge': 'Observed.'})
            limited.mark_search_executed(query, 'S1')
            return 'Observed.'
        answer, searches, _ = bind_core(core, limited, limited_search).verify_atomic_claim(
            'Limited claim', limited, max_steps=1)
        assert answer.answer == 'False' and len(searches['google_searches']) == 1
        assert limited.index == 2 and limited.forced_final_calls == 1
        checks.append(arm + '_interception_consumes_original_step_budget')
    native = ScriptedModel('fire', ['{"final_answer":"True"}'])
    answer, searches, _ = bind_core(core, native, search).verify_atomic_claim('Native', native)
    assert answer.answer == 'True' and not searches['google_searches']
    assert native.render_prompt('Original FIRE prompt') == 'Original FIRE prompt'
    assert native.gate_events == 0 and native.index == 1
    checks.append('native_fire_prompt_action_and_early_final_preserved')
    pilot.write(ROOT / 'adapter-check.json', {'status': 'passed', 'model_requests': 0,
        'real_search_requests': 0, 'checks': checks + ['v1_provenance_checks_passed']})


def summarize(manifest, results):
    report = v1.summarize(manifest, results)
    report['gate_diagnostics'] = {arm: {
        key: sum(r.get(key, 0) for r in results[arm].values()) for key in (
            'gate_interceptions', 'fallback_queries', 'gate_searches_executed', 'forced_final_calls')}
        for arm in ARMS}
    pilot.write(ROOT / 'summary.json', report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepare-only', action='store_true')
    parser.add_argument('--workers', type=int, choices=(1, 2), default=2)
    args = parser.parse_args()
    assert socket.gethostname().split('.')[0] == 'nv-h100-022' and os.getenv('SLURM_JOB_ID')
    v1.ROOT = ROOT  # Reuse only stable validation/statistics; never write into the v1 root.
    manifest, config, briefs = prepare()
    os.environ.update(CUDA_VISIBLE_DEVICES='', HF_HOME=str(pilot.ROOT / 'hf-cache'),
                      HF_HUB_OFFLINE='1', HF_HUB_DISABLE_XET='1')
    core = pilot.load_core()
    check_adapter(config, briefs, core)
    if args.prepare_only:
        print(json.dumps({'status': 'prepared', 'claims': len(manifest['tasks']),
                          'labels': manifest['labels'], 'adapter_checks': 'passed'}), flush=True)
        return 0
    assert os.getenv('WESTLAKEHPC_API_KEY') and os.getenv('SERPER_API_KEY')
    proxy = os.getenv('FIRE_PROXY', 'http://127.0.0.1:18488')
    for key in ('http_proxy','https_proxy','HTTP_PROXY','HTTPS_PROXY','all_proxy','ALL_PROXY'):
        os.environ[key] = proxy
    serper.ROOT = ROOT
    preflight = serper.preflight(proxy)
    if preflight['status'] != 'passed':
        print(json.dumps(preflight), flush=True)
        return 2
    core.query_serper.requests = v1.ScopedRequests()
    results = {a: {} for a in ARMS}
    for task in manifest['tasks']:
        for arm in ARMS:
            path = ROOT / 'runs' / arm / task['id'] / 'result.json'
            if path.exists():
                results[arm][task['id']] = json.loads(path.read_text())
    summarize(manifest, results)
    stopped = threading.Event()
    def block(index, task):
        rows = []
        order = ARMS[index % 3:] + ARMS[:index % 3]
        for arm in order:
            if stopped.is_set():
                break
            row = run_one(task, arm, core, config, briefs[arm], proxy)
            rows.append(row)
            if row['status'] == 'infrastructure_failure':
                stopped.set()
        return rows
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = [executor.submit(block, i, task) for i, task in enumerate(manifest['tasks'])]
        for future in as_completed(futures):
            rows = future.result()
            if not rows:
                continue
            for row in rows:
                results[row['arm']][row['id']] = row
            report = summarize(manifest, results)
            progress = {'phase': 'running', 'completed': report['completed_episodes'],
                'expected': manifest['expected_episodes'],
                'failures': sum(m['failures'] for m in report['arms'].values()),
                'host': socket.gethostname(), 'job_id': os.environ['SLURM_JOB_ID']}
            pilot.write(ROOT / 'progress.json', progress)
            print(json.dumps(progress), flush=True)
    report = summarize(manifest, results)
    pilot.write(ROOT / 'progress.json', {'phase': 'finished', 'completed': report['completed_episodes'],
        'all_completed': report['all_episodes_completed'], 'host': socket.gethostname(),
        'job_id': os.environ['SLURM_JOB_ID']})
    return 0 if report['all_episodes_completed'] else 3


if __name__ == '__main__':
    raise SystemExit(main())
