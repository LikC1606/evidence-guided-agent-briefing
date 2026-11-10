"""Exercise both analyzers using explicitly reused 7B receipts, never 14B evidence."""

from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import subprocess
import sys

import prepare_replication as config

fixture = config.PREP / 'offline-integration-7b-receipt-fixture'
fixture.mkdir(exist_ok=False)
(fixture / 'run').mkdir()
(fixture / 'README.md').write_text(
    '# Synthetic integration fixture; no new model calls\n\n'
    'This deliberately reuses archived 7B receipts with the prospective 14B plan '
    'to exercise validation and rendering. It is NOT 14B experimental evidence. '
    'All derived numbers are test outputs and must not be pooled or published as results.\n')
plan = json.loads((config.CAMPAIGN / 'plan.json').read_text())
plan['campaign'] = fixture.name
config.write_new(fixture / 'plan.json', plan)
config.write_new(fixture / 'run/plan.json', plan)
shutil.copytree(config.CAMPAIGN / 'source', fixture / 'source')
for name in ('notice-position-control-pool.json', 'notice-position-control-exposure.json',
             'notice_position_control.py', 'notice_position_replication.py'):
    shutil.copyfile(config.CAMPAIGN / name, fixture / name)
protocol = fixture / 'notice-position-control-protocol.md'
protocol.write_text('Synthetic offline integration only; no new model calls or efficacy evidence.\n')
for path in (config.REFERENCE / 'run').glob('*--notice_*.json'):
    (fixture / 'run' / path.name).symlink_to(path)
shutil.copyfile(config.REFERENCE / 'run/rows.json', fixture / 'run/rows.json')
config.write_new(fixture / 'protocol-lock.json', {
    'stage': 'confirmation', 'plan_sha256': config.digest(fixture / 'plan.json'),
    'protocol_sha256': config.digest(protocol), 'confirmation_target_count': 36,
    'analysis_script_sha256': config.digest(fixture / 'notice_position_control.py')})
config.write_new(fixture / 'replication-lock.json', {
    'reference_campaign': config.REFERENCE.name,
    'reference_plan_sha256': config.digest(config.REFERENCE / 'plan.json'),
    'reference_result_sha256': config.digest(config.REFERENCE / 'derived/result.json'),
    'base_analyzer_sha256': config.digest(fixture / 'notice_position_control.py'),
    'replication_analyzer_sha256': config.digest(fixture / 'notice_position_replication.py')})
started = datetime.now(timezone.utc).isoformat()
command = [sys.executable, '-I', '-B', str(fixture / 'notice_position_replication.py'),
           '--campaign', str(fixture), '--reference-campaign', str(config.REFERENCE),
           '--out', str(fixture / 'derived')]
process = subprocess.run(command, capture_output=True, text=True)
record = {'started_at_utc': started, 'completed_at_utc': datetime.now(timezone.utc).isoformat(),
          'fixture_kind': 'reused_7b_receipts_with_prospective_plan_not_14b_evidence',
          'model_calls': 0, 'command': command, 'returncode': process.returncode,
          'stdout': process.stdout, 'stderr': process.stderr}
if process.returncode == 0:
    result = json.loads((fixture / 'derived/result.json').read_text())
    reference = json.loads((config.REFERENCE / 'derived/result.json').read_text())
    assert result['primary'] == reference['primary']
    assert result['secondary_cross_model_descriptive']['difference'] == 0
    assert result['secondary_cross_model_descriptive']['stratified_bootstrap_95_percentile_interval'] == [0, 0]
    assert 'same-task 14B replication' in (fixture / 'derived/result.md').read_text()
    record.update(status='passed', episodes_exercised=108,
                  reference_primary_reproduced=True, synthetic_cross_model_difference=0,
                  base_analyzer_sha256=config.digest(fixture / 'notice_position_control.py'),
                  replication_analyzer_sha256=config.digest(fixture / 'notice_position_replication.py'))
config.write_new(config.PREP / 'offline-integration-check.json', record)
print(json.dumps({k: v for k, v in record.items() if k not in ('command', 'stdout', 'stderr')}))
if process.returncode:
    print(process.stderr)
raise SystemExit(process.returncode)
