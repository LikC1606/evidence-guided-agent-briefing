"""Freeze prospective identities after zero-model checks, before any inference."""

from datetime import datetime, timezone
import json
import shutil

import prepare_replication as config

protocol = config.REPO / 'paper/notice-position-replication-protocol.md'
model_check = json.loads((config.PREP / 'model-verification.json').read_text())
runtime = json.loads((config.PREP / 'runtime-probe-validated.json').read_text())
integration = json.loads((config.PREP / 'offline-integration-check.json').read_text())
assert model_check['status'] == 'verified' and model_check['verified_files'] == 18
assert runtime['returncode'] == 0 and runtime['result']['visible_gpu_uuids'] == [config.GPU]
assert runtime['result']['device_count'] == 1
assert integration['status'] == 'passed' and integration['model_calls'] == 0
reference_plan_sha = config.digest(config.REFERENCE / 'plan.json')
reference_result_sha = config.digest(config.REFERENCE / 'derived/result.json')
assert reference_plan_sha == '065fcdc2192dc28d8ee71e27c73e63c09c7ebffe144f3c7e8e4eabc745db01f7'
assert reference_result_sha == '6cd1f21d51de6bd92228cc38b1630bf32cac0870055fc30127cfcabad06929c4'
frozen_at = datetime.now(timezone.utc).isoformat()
for campaign, reference, stage, seconds in (
        (config.CAMPAIGN, config.REFERENCE, 'confirmation', 10800),
        (config.SMOKE, config.OLD_SMOKE, 'smoke', 2700)):
    assert not (campaign / 'run').exists(), 'No freeze is allowed after a run directory exists'
    plan = json.loads((campaign / 'plan.json').read_text())
    preflight = json.loads((campaign / 'preflight.json').read_text())
    old_preflight = json.loads((reference / 'preflight.json').read_text())
    assert preflight['status'] == 'ok' and preflight['model_calls'] == 0
    assert preflight['episodes_reset'] == len(plan['tasks'])
    assert preflight['records'] == old_preflight['records']
    for name, expected in plan['source_hashes'].items():
        assert config.digest(campaign / 'source' / name) == expected
    for name, expected in plan['input_hashes'].items():
        assert config.digest(config.PILOT / name) == expected
    shutil.copyfile(protocol, campaign / 'notice-position-control-protocol.md')
    shutil.copyfile(config.PREP / 'model-verification.json', campaign / 'model-verification.json')
    base_sha = config.digest(campaign / 'notice_position_control.py')
    wrapper_sha = config.digest(campaign / 'notice_position_replication.py')
    assert base_sha == 'b268807e3c605f347937aad7875b81cf4ef1acfbf20fb816d5a2c16d8815e2b7'
    assert wrapper_sha == integration['replication_analyzer_sha256']
    lock = {
        'schema': 'egab.notice_position_replication.v1', 'frozen_at_utc': frozen_at,
        'stage': stage, 'protocol_sha256': config.digest(protocol),
        'plan_sha256': config.digest(campaign / 'plan.json'),
        'analysis_script_sha256': base_sha, 'replication_analysis_script_sha256': wrapper_sha,
        'confirmation_target_count': len(plan['tasks']), 'planned_episodes': len(plan['schedule']),
        'campaign_wall_seconds': seconds, 'model': plan['model'], 'model_revision': plan['model_revision'],
        'model_verification_sha256': config.digest(config.PREP / 'model-verification.json'),
        'runtime_probe_sha256': config.digest(config.PREP / 'runtime-probe-validated.json'),
        'runtime_launcher_sha256': config.digest(campaign / 'runtime.sh'),
        'image': config.IMAGE, 'gpu_uuid': config.GPU,
        'preflight_sha256': config.digest(campaign / 'preflight.json'),
        'initial_observation_hashes_match_reference': True,
        'smoke_success_not_used_as_gate': True, 'prior_7b_results_used_for_selection': False,
        'same_previously_exposed_36_tasks': stage == 'confirmation',
        'independent_task_count_not_pooled_across_models': True,
        'offline_integration_sha256': config.digest(config.PREP / 'offline-integration-check.json'),
    }
    config.write_new(campaign / 'protocol-lock.json', lock)
    config.write_new(campaign / 'replication-lock.json', {
        'reference_campaign': config.REFERENCE.name, 'reference_plan_sha256': reference_plan_sha,
        'reference_result_sha256': reference_result_sha,
        'base_analyzer_sha256': base_sha, 'replication_analyzer_sha256': wrapper_sha})
print(json.dumps({'status': 'frozen_before_model_calls', 'frozen_at_utc': frozen_at,
                  'protocol_sha256': config.digest(protocol),
                  'campaign_plan_sha256': config.digest(config.CAMPAIGN / 'plan.json'),
                  'smoke_plan_sha256': config.digest(config.SMOKE / 'plan.json')}))
