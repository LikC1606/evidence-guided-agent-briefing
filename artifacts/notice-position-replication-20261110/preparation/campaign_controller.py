"""Run the frozen smoke then confirmation once; never resume or select on success."""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import traceback

import prepare_replication as config


def now():
    return datetime.now(timezone.utc).isoformat()


def status(phase, **details):
    record = {'updated_at_utc': now(), 'controller_pid': os.getpid(), 'phase': phase, **details}
    target = config.PREP / 'controller-status.json'
    temporary = target.with_suffix('.tmp')
    temporary.write_text(json.dumps(record, indent=2) + '\n')
    temporary.replace(target)
    with (config.PREP / 'controller-events.jsonl').open('a') as stream:
        stream.write(json.dumps(record) + '\n')
    print(json.dumps(record), flush=True)


def verify_frozen(campaign):
    lock = json.loads((campaign / 'protocol-lock.json').read_text())
    for name, key in (('plan.json', 'plan_sha256'),
                      ('notice-position-control-protocol.md', 'protocol_sha256'),
                      ('runtime.sh', 'runtime_launcher_sha256'),
                      ('notice_position_control.py', 'analysis_script_sha256'),
                      ('notice_position_replication.py', 'replication_analysis_script_sha256'),
                      ('model-verification.json', 'model_verification_sha256')):
        assert config.digest(campaign / name) == lock[key], f'Frozen file changed: {name}'
    plan = json.loads((campaign / 'plan.json').read_text())
    for name, sha in plan['source_hashes'].items():
        assert config.digest(campaign / 'source' / name) == sha
    for name, sha in plan['input_hashes'].items():
        assert config.digest(config.PILOT / name) == sha
    return lock, plan


def accounting(campaign, returncode):
    plan = json.loads((campaign / 'plan.json').read_text())
    rows = []
    for item in plan['schedule']:
        path = campaign / 'run' / f"{item['task']}--{item['arm']}.json"
        if path.exists():
            rows.append(json.loads(path.read_text())['row'])
    log = campaign / 'run.log'
    starts = re.findall(r'^\[\d+/\d+\] START (\S+) (\S+)$', log.read_text(), re.M) if log.exists() else []
    closed = {(row['task'], row['arm']) for row in rows}
    unclosed = [dict(task=task, arm=arm) for task, arm in starts if (task, arm) not in closed]
    record = {'recorded_at_utc': now(), 'campaign': campaign.name, 'returncode': returncode,
              'planned_episodes': len(plan['schedule']), 'closed_receipts': len(rows),
              'complete_without_infrastructure_error': sum(row['error'] is None for row in rows),
              'infrastructure_failed_receipts': sum(row['error'] is not None for row in rows),
              'started_without_closed_receipt': unclosed,
              'unattempted_episodes': len(plan['schedule']) - len(set(starts) | closed),
              'known_closed_receipt_usage': {key: sum(row[key] for row in rows) for key in
                  ('model_calls', 'actor_calls', 'egab_calls', 'prompt_tokens', 'generated_tokens', 'seconds')},
              'unclosed_episode_usage': 'unknown; not counted as zero' if unclosed else 'none',
              'rows': rows}
    config.write_new(campaign / 'attempt-accounting.json', record)
    return record


def run_stage(campaign, phase):
    verify_frozen(campaign)
    assert not (campaign / 'run').exists(), 'Refusing to resume or overwrite an existing run'
    status(phase, campaign=campaign.name, started_at_utc=now())
    command = ['bash', str(campaign / 'runtime.sh'), '--run', '--plan', str(campaign / 'plan.json'),
               '--out', str(campaign / 'run')]
    with (campaign / 'run.log').open('x') as log:
        process = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT)
    record = accounting(campaign, process.returncode)
    if process.returncode:
        raise RuntimeError(f'{phase} stopped with returncode {process.returncode}; retained all evidence')
    analysis = json.loads((campaign / 'run/analysis.json').read_text())
    assert analysis['status'] == 'ok'
    assert analysis['receipts_verified'] == record['closed_receipts'] == record['planned_episodes']
    assert record['infrastructure_failed_receipts'] == 0
    return analysis


def main():
    config.write_new(config.PREP / 'controller-start.json', {
        'started_at_utc': now(), 'pid': os.getpid(),
        'controller_sha256': config.digest(__file__), 'autorun_stages': ['smoke', 'confirmation', 'offline_analysis'],
        'authorizing_instruction': 'User explicitly requested launch after the documented preparation',
        'no_success_based_gate_or_tuning': True, 'no_resume_or_partial_pooling': True})
    try:
        smoke = run_stage(config.SMOKE, 'smoke_running')
        lock, plan = verify_frozen(config.CAMPAIGN)
        assert smoke['receipts_verified'] == 9
        replication = config.load_module('frozen_replication_checks', config.CAMPAIGN / 'notice_position_replication.py')
        reference_plan = json.loads((config.REFERENCE / 'plan.json').read_text())
        replication.verify_replication_settings(plan, reference_plan)
        config.write_new(config.CAMPAIGN / 'execution-gate.json', {
            'opened_at_utc': now(), 'decision': 'run_frozen_confirmation',
            'smoke_integrity': 'passed', 'smoke_episodes': 9, 'smoke_success_not_used_as_gate': True,
            'source_settings_schedule_budgets_equal_reference': True,
            'smoke_analysis_sha256': config.digest(config.SMOKE / 'run/analysis.json'),
            'preflight_sha256': lock['preflight_sha256'], 'confirmation_preflight_resets': 36,
            'model_verification_sha256': lock['model_verification_sha256'],
            'runtime_probe_sha256': lock['runtime_probe_sha256'],
            'protocol_lock_sha256': config.digest(config.CAMPAIGN / 'protocol-lock.json'),
            'reuses_smoke_or_partial_episodes': False})
        run_stage(config.CAMPAIGN, 'confirmation_running')
        status('offline_analysis', campaign=config.CAMPAIGN.name)
        command = [sys.executable, '-I', '-B', str(config.CAMPAIGN / 'notice_position_replication.py'),
                   '--campaign', str(config.CAMPAIGN), '--reference-campaign', str(config.REFERENCE),
                   '--out', str(config.CAMPAIGN / 'derived')]
        with (config.CAMPAIGN / 'derivation.log').open('x') as log:
            subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, check=True)
        status('complete', campaign=config.CAMPAIGN.name,
               episodes=108, result_json_sha256=config.digest(config.CAMPAIGN / 'derived/result.json'))
    except Exception as error:
        status('stopped', error_type=type(error).__name__, message=str(error))
        traceback.print_exc()
        raise


if __name__ == '__main__':
    main()
