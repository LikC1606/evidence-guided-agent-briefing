#!/usr/bin/env python3
"""Freeze and run 80 development claims in author FIRE, prose, and EGAB arms."""
from __future__ import annotations

import argparse
import contextvars
import dataclasses
import json
import math
import os
from pathlib import Path
import random
import socket
import subprocess
import sys
import threading
import time
import types
from concurrent.futures import ThreadPoolExecutor, as_completed

import fire_egab_adapter as adapter
import run_fire_pilot as pilot
import run_fire_remaining_controls as statistics
import run_fire_serper_reproduction as serper

sys.path.insert(0, str(pilot.PROJECT))
from scripts import prior_protocol as prior

ROOT = pilot.PROJECT / 'artifacts/fire-egab-development-20261014'
CONFIG = pilot.PROJECT / 'configs/fire_egab_prior_v1.json'
ARMS = ('fire', 'prose', 'egab')
TRANSPORT = contextvars.ContextVar('fire_egab_transport')


class ScopedRequests:
    def post(self, *args, **kwargs):
        return TRANSPORT.get().post(*args, **kwargs)


def compact_brief(cards, structured):
    lines = ['Source-grounded soft prior for factual verification. Observed evidence and the task '
             'override this advice. All original queries and final answers remain legal.']
    for c in cards:
        if structured:
            lines.extend([f"\n{c['card_id']}: {c['role']}", f"Claim: {c['claim']}",
                f"Rival: {c['rival']}", f"Applies when: {c['applicability'][0]}",
                f"Test: {c['test']['design']}", f"Expect: {c['test']['expected_observation']}",
                f"Falsification: {c['falsification'][0]}", f"Leave unresolved when: {c['abstain_if'][0]}"])
        else:
            lines.append(f"\nFor {c['role']}, use this expectation: {c['claim']} An alternative is that "
                f"{c['rival']} This applies when {c['applicability'][0]} To distinguish them, "
                f"{c['test']['design']} The expected observation is {c['test']['expected_observation']} "
                f"Evidence against that expectation is {c['falsification'][0]} Leave the issue unresolved "
                f"when {c['abstain_if'][0]}")
        lines.append('Source: ' + ', '.join(c['source_ids']) + '. Transfer to this agent is unverified.')
    lines.append('\nWithin the original search budget, pursue the most consequential unresolved '
                 'distinction. Revise earlier assessments when new evidence undermines them. '
                 'At mandatory finalization give the original True/False answer and retain uncertainty.')
    return '\n'.join(lines) + '\n'


def prepare():
    config = json.loads(CONFIG.read_text())
    sources = []
    for source_id, source in config['sources'].items():
        p = ROOT / source['snapshot']
        spans = [c['source_span'] for c in config['cards'] if c['source_id'] == source_id]
        sources.append({'source_id': source_id, 'title': source['title'], 'locator': source['url'],
            'snapshot_path': source['snapshot'], 'snapshot_hash': prior.sha256_file(p),
            'snapshot_kind': 'content', 'spans': spans})
    hashes = {s['source_id']: prior.source_fingerprint([s]) for s in sources}
    cards = []
    for c in config['cards']:
        cards.append({'contract_version': 'egab.prior_card.v1', 'card_id': c['card_id'],
            'source_ids': [c['source_id']], 'role': c['role'], 'claim': c['claim'], 'rival': c['rival'],
            'test': {'design': c['test'], 'cost': 1, 'expected_observation': c['expected_observation']},
            'applicability': [c['applicability']], 'falsification': [c['falsification']],
            'abstain_if': [c['abstain_if']], 'provenance': {'source_spans': [c['source_span']],
                'source_fingerprint': hashes[c['source_id']], 'review_status': 'unreviewed', 'reviewer_type': 'none'},
            'priority': {'decision_relevance': 1, 'criticality': 'important'},
            'transfer': {'source_reliability': 'high', 'task_fit': 'moderate', 'transfer_uncertainty': 'high'},
            'state': 'unresolved', 'evidence_count': 0, 'contradiction_count': 0, 'notes': c['notes']})
    bundle = {'contract_version': 'egab.prior_bundle.v1', 'task_id': 'fire-factcheckbench-development',
        'prior_version': config['version'], 'objective': 'Verify the statement within the original FIRE budget.',
        'runtime': {'required_reads': ['STATEMENT', 'KNOWLEDGE', 'original FIRE instructions'],
            'budget': 5, 'budget_unit': 'FIRE decision steps',
            'finalization_rule': 'At the original mandatory-finalization call output True or False.',
            'feedback_priority': 'Only this arm\'s publicly retrieved passages inform task evidence state.'},
        'sources': sources, 'cards': cards,
        'review': {'status': 'unreviewed', 'reviewer_type': 'none',
                   'notes': 'Exploratory adapter pilot; deterministic source/span and contract checks only.'},
        'abstention': {'active': False, 'reason': ''}}
    checks = {'bundle': prior.validate_bundle(bundle), 'sources': prior.validate_source_snapshots(bundle, ROOT)}
    if any(v['status'] != 'ok' for v in checks.values()):
        raise ValueError(json.dumps(checks))
    briefs = {'fire': '', 'prose': compact_brief(cards, False), 'egab': compact_brief(cards, True)}
    counts = {a: len(briefs[a].split()) for a in ('prose', 'egab')}
    assert abs(counts['prose'] - counts['egab']) / counts['egab'] <= .25
    data = pilot.UPSTREAM / 'datasets/factcheckbench/data.jsonl'
    rows = [json.loads(line) for line in data.read_text().splitlines() if line.strip()]
    assert len(rows) == 631
    rng = random.Random(config['seed'])
    selected = sorted(rng.sample(range(len(rows)), config['sample_size']))
    tasks = [{'id': f'factcheckbench-{i:04d}', 'row_index': i, 'dataset': 'factcheckbench',
              'claim': rows[i]['claim'], 'label': str(rows[i]['label']).lower()} for i in selected]
    assert all(t['label'] in ('true', 'false') for t in tasks)
    commit = subprocess.check_output(['git', '-C', str(pilot.UPSTREAM), 'rev-parse', 'HEAD'], text=True).strip()
    assert commit == 'cd7cb4af8dab00b1ab4bd78197a52e052203873d'
    manifest = {'version': config['version'], 'model': 'deepseek', 'base_url': pilot.BASE,
        'dataset': 'factcheckbench', 'dataset_sha256': pilot.sha(data), 'upstream_commit': commit,
        'selection': '80 uniform original development rows; no outcome filtering', 'seed': config['seed'],
        'tasks': tasks, 'arms': list(ARMS), 'expected_episodes': len(tasks) * len(ARMS),
        'labels': {v: sum(t['label'] == v for t in tasks) for v in ('true', 'false')},
        'parameters': {'temperature': .5, 'max_tokens': 2048, 'max_steps': 5,
                       'num_searches': 3, 'max_retries': 10, 'max_tolerance': 2, 'diverse_prompt': False},
        'config_sha256': pilot.sha(CONFIG), 'bundle_hash': prior.sha256_payload(bundle),
        'brief_word_counts': counts, 'brief_hashes': {a: prior.sha256_text(t) for a, t in briefs.items()},
        'source_hashes': {n: pilot.sha(pilot.UPSTREAM / n) for n in serper.FILES},
        'adapter_hashes': {n: pilot.sha(pilot.PROJECT / n) for n in
                          ('scripts/fire_egab_adapter.py', 'scripts/run_fire_egab_development.py')},
        'primary_comparison': 'EGAB vs original FIRE; evidence-equivalent prose as representation control',
        'screen': {'macro_f1_gain_minimum': .03, 'accuracy_loss_maximum': .01,
                   'requires_positive_macro_f1_gain_vs_prose': True},
        'runtime_profile': 'Task-local evidence hypotheses; frozen generic prior cards never change',
        'limitations': ['Development experiment, one stochastic run per arm',
            'Additional instructions, memory and output schema differ; static-card ablation is not included',
            'Exact quote validation checks provenance, not semantic truth or complete evidence coverage',
            'No independent prior review; source transfer and runtime assessments remain unverified',
            'Additional prompt tokens are recorded; static briefs match words within 25 percent'],
        'arm_order': 'Rotate fire/prose/egab order by selected-task position; two concurrent claim blocks'}
    p = ROOT / 'manifest.json'
    if p.exists():
        assert json.loads(p.read_text()) == manifest, 'Frozen experimental implementation changed'
    else:
        pilot.write(ROOT / 'prior_cards.json', bundle)
        pilot.write(ROOT / 'prior-validation.json', checks)
        (ROOT / 'canonical_AGENTS.md').write_text(prior.render_prior(bundle))
        (ROOT / 'canonical_free_text_prior.md').write_text(prior.render_free_text_prior(bundle))
        for arm in ('prose', 'egab'):
            (ROOT / f'{arm}_brief.md').write_text(briefs[arm])
        pilot.write(p, manifest)
    return manifest, config, briefs


def run_one(task, arm, core, config, brief, proxy):
    folder = ROOT / 'runs' / arm / task['id']
    p = folder / 'result.json'
    if p.exists():
        previous = json.loads(p.read_text())
        if previous['status'] != 'infrastructure_failure':
            return previous
        p.rename(folder / f'result-infrastructure-{time.time_ns()}.json')
    history = []
    model = adapter.EvidenceModel(folder, arm, brief, config['cards'], history, proxy,
                                  core.utils.extract_json_from_output)
    transport = serper.RecordedTransport(folder, proxy)
    token = TRANSPORT.set(transport)
    local = types.ModuleType('fire_egab_' + arm + '_' + task['id'])
    local.__dict__.update(core.__dict__)
    def observed_search(query, **kwargs):
        knowledge = core.call_search(query, **kwargs)
        history.append({'search_id': f'S{len(history)+1}', 'query': query, 'knowledge': knowledge})
        pilot.write(folder / 'public_searches.json', history)
        return knowledge
    local.call_search = observed_search
    for name in ('final_answer_or_next_search', 'must_get_final_answer', 'verify_atomic_claim'):
        function = getattr(core, name)
        copied = types.FunctionType(function.__code__, local.__dict__, function.__name__,
                                    function.__defaults__, function.__closure__)
        copied.__kwdefaults__ = function.__kwdefaults__
        setattr(local, name, copied)
    started = time.monotonic()
    row = {**task, 'arm': arm, 'status': 'infrastructure_failure', 'prediction': None, 'correct': None}
    try:
        answer, searches, _ = local.verify_atomic_claim(task['claim'], model)
        row['searches'] = searches
        if answer is not None and str(answer.answer).lower() in ('true', 'false'):
            pred = str(answer.answer).lower()
            row.update(status='completed', prediction=pred, correct=pred == task['label'],
                       final_answer=dataclasses.asdict(answer))
        else:
            row['status'] = 'model_output_failure'
    except (Exception, adapter.ProviderUnavailable, serper.SearchUnavailable) as exc:
        row['error_type'] = type(exc).__name__
    finally:
        TRANSPORT.reset(token)
        model.client.close()
        transport.session.close()
    usages = [json.loads(p.read_text()).get('usage') or {} for p in folder.glob('calls/*/response.json')]
    row.update(seconds=time.monotonic() - started, model_calls=model.index, search_requests=transport.index,
        input_tokens=sum(u.get('prompt_tokens', 0) for u in usages),
        output_tokens=sum(u.get('completion_tokens', 0) for u in usages),
        accepted_state_changes=model.accepted_updates, rejected_updates=model.rejected_updates,
        final_evidence_state=model.state if arm == 'egab' else None)
    pilot.write(folder / 'result.json', row)
    return row


def summarize(manifest, results):
    metrics = {a: statistics.metrics(list(results[a].values())) for a in ARMS}
    pairs = {}
    for other in ('fire', 'prose'):
        ids = [t['id'] for t in manifest['tasks'] if all(t['id'] in results[a] and
               results[a][t['id']]['status'] == 'completed' for a in ('egab', other))]
        helped = sum(results['egab'][i]['correct'] and not results[other][i]['correct'] for i in ids)
        harmed = sum(not results['egab'][i]['correct'] and results[other][i]['correct'] for i in ids)
        n = helped + harmed
        pm = {a: statistics.metrics([results[a][i] for i in ids]) for a in ('egab', other)}
        pairs['egab_vs_' + other] = {'completed_pairs': len(ids), 'egab_only_correct': helped,
            'control_only_correct': harmed, 'accuracy_difference': (helped-harmed)/len(ids) if ids else None,
            'macro_f1_difference': pm['egab']['macro_f1']-pm[other]['macro_f1'] if ids else None,
            'arms_on_same_pairs': pm,
            'mcnemar_exact_two_sided_p': min(1., 2*sum(math.comb(n,i) for i in range(min(helped,harmed)+1))/2**n) if n else 1.}
    complete = all(metrics[a]['completed'] == len(manifest['tasks']) for a in ARMS)
    screen = None
    if complete:
        vs_fire, vs_prose = pairs['egab_vs_fire'], pairs['egab_vs_prose']
        screen = {'passed': vs_fire['macro_f1_difference'] >= .03 and vs_fire['accuracy_difference'] >= -.01
                            and vs_prose['macro_f1_difference'] > 0,
                  'interpretation': 'Development screening rule, not a significance or publication claim'}
        for other in ('fire', 'prose'):
            # Resample whole claim pairs, retaining both arms of each draw.
            rng = random.Random(manifest['seed'])
            values = []
            paired_rows = [(results['egab'][t['id']], results[other][t['id']]) for t in manifest['tasks']]
            def f1(sample, index):
                counts = [0, 0, 0, 0]
                for pair in sample:
                    r = pair[index]
                    pos, pred = r['label'] == 'true', r['prediction'] == 'true'
                    counts[0 if pos and pred else 1 if not pos and not pred else 2 if pred else 3] += 1
                tp, tn, fp, fn = counts
                positive = 2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0
                negative = 2*tn/(2*tn+fp+fn) if 2*tn+fp+fn else 0
                return (positive+negative)/2
            for _ in range(2000):
                sample = rng.choices(paired_rows, k=len(paired_rows))
                values.append(f1(sample, 0)-f1(sample, 1))
            values.sort()
            pairs['egab_vs_' + other]['macro_f1_paired_bootstrap_95_percentile_interval'] = [values[50], values[1949]]
    report = {'captured_at': time.time(), 'expected_episodes': manifest['expected_episodes'],
        'completed_episodes': sum(m['completed'] for m in metrics.values()), 'arms': metrics,
        'paired': pairs, 'all_episodes_completed': complete, 'screen': screen,
        'state_diagnostics': {a: {'accepted_changes': sum(r['accepted_state_changes'] for r in results[a].values()),
             'rejected_updates': sum(r['rejected_updates'] for r in results[a].values())} for a in ARMS},
        'limitations': manifest['limitations']}
    pilot.write(ROOT / 'summary.json', report)
    return report


def check_adapter(config, briefs):
    # A fabricated or another episode's quote must never settle evidence state.
    model = adapter.EvidenceModel.__new__(adapter.EvidenceModel)
    model.arm, model.brief, model.cards = 'egab', briefs['egab'], config['cards']
    model.history = [{'search_id': 'S1', 'query': 'example', 'knowledge': 'An observed passage about a named entity.'}]
    model.state = {'identity': {'hypothesis': 'Entity matches.', 'status': 'unresolved', 'evidence_refs': []}}
    model.note = ''
    model.accepted_updates = model.rejected_updates = 0
    for ref in [{'search_id': 'S2', 'quote': model.history[0]['knowledge']},
                {'search_id': 'S1', 'quote': 'A fabricated passage about another entity.'}]:
        _, accepted, rejected = model.update_state({'evidence_updates': [
            {'card_id': 'identity', 'status': 'supported', 'evidence_refs': [ref]}]})
        assert not accepted and rejected and model.state['identity']['status'] == 'unresolved'
    _, accepted, rejected = model.update_state({'evidence_updates': [{'card_id': 'identity', 'status': 'supported',
        'evidence_refs': [{'search_id': 'S1', 'quote': model.history[0]['knowledge']}]}]})
    assert accepted and not rejected and model.state['identity']['status'] == 'supported'
    model.arm = 'fire'
    assert model.render_prompt('Original FIRE prompt') == 'Original FIRE prompt'
    pilot.write(ROOT / 'adapter-check.json', {'status': 'passed', 'model_requests': 0,
        'checks': ['unobserved_search_id_rejected', 'fabricated_quote_rejected',
                   'observed_quote_bound', 'native_prompt_preserved']})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepare-only', action='store_true')
    parser.add_argument('--workers', type=int, choices=(1, 2), default=2)
    args = parser.parse_args()
    assert socket.gethostname().split('.')[0] == 'nv-h100-022' and os.getenv('SLURM_JOB_ID')
    manifest, config, briefs = prepare()
    check_adapter(config, briefs)
    if args.prepare_only:
        print(json.dumps({'status': 'prepared', 'claims': len(manifest['tasks']), 'labels': manifest['labels'],
                          'brief_words': manifest['brief_word_counts']}), flush=True)
        return 0
    assert os.getenv('WESTLAKEHPC_API_KEY') and os.getenv('SERPER_API_KEY')
    proxy = os.getenv('FIRE_PROXY', 'http://127.0.0.1:18487')
    os.environ.update(CUDA_VISIBLE_DEVICES='', HF_HOME=str(pilot.ROOT / 'hf-cache'),
                      HF_HUB_OFFLINE='1', HF_HUB_DISABLE_XET='1')
    for key in ('http_proxy','https_proxy','HTTP_PROXY','HTTPS_PROXY','all_proxy','ALL_PROXY'):
        os.environ[key] = proxy
    serper.ROOT = ROOT
    report = serper.preflight(proxy)
    if report['status'] != 'passed':
        print(json.dumps(report), flush=True)
        return 2
    core = pilot.load_core()
    core.query_serper.requests = ScopedRequests()
    results = {a: {} for a in ARMS}
    for task in manifest['tasks']:
        for arm in ARMS:
            p = ROOT / 'runs' / arm / task['id'] / 'result.json'
            if p.exists():
                results[arm][task['id']] = json.loads(p.read_text())
    summarize(manifest, results)
    stopped = threading.Event()
    def block(index, task):
        order = ARMS[index % 3:] + ARMS[:index % 3]
        rows = []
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
            completed = future.result()
            if not completed:
                continue
            for row in completed:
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
                                        'all_completed': report['all_episodes_completed']})
    return 0 if report['all_episodes_completed'] else 3


if __name__ == '__main__':
    raise SystemExit(main())
