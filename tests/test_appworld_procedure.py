import json

import pytest

from scripts import appworld_episode as episode
from scripts import appworld_procedure as procedure
from paper.analysis import run_pilot as pilot


def settings_and_order():
    return (episode.read(pilot.ROOT / 'paper/pilot-config.json'),
            episode.read(pilot.ROOT / 'paper/pilot-task-order.json'))


def source_export(task='b7a9ee9_1'):
    config = {'task_id': task, 'model': {'mode': 'live'}}
    event = {'event_id': 'execute-001', 'tool': 'execute', 'visibility': 'host_visible',
             'status': 'completed', 'arguments': {'code':
                 "password = 'fixture_value'\n"
                 "for page in range(20):\n"
                 "    result = apis.spotify.show_playlist_library(access_token=password, page_index=page)\n"
                 "    print(result)\n"},
             'observation': 'private answer and an access token must never reach extraction',
             'native_api_calls': [{'url': '/spotify/private/entity/123',
                                   'data': {'access_token': 'fixture_token'}}]}
    trace = {'schema': 'egab.operation_trace.v1', 'task_id': task,
             'ground_truth_loaded_in_actor': False, 'events': [event]}
    return procedure.export_source(config, trace, {'adapter_sha256': 'source-identity'})


def item():
    return {'title': 'Inspect complete playlist results', 'description': 'Check paginated playlist output.',
            'content': 'Inspect the complete playlist collection before selecting records.',
            'applicability': 'The playlist endpoint returns a paginated collection.',
            'evidence_event_ids': ['execute-001']}


def bank():
    return procedure.build_bank([(source_export(), {'items': [item()]})])


def procedure_config(arm, source_bank=None):
    return {'schema': procedure.SCHEMA, 'arm': arm, 'bank': source_bank or bank(),
            'plan_sha256': 'a' * 64}


def funding():
    return {'currency': 'USD', 'max_dollars': '100000', 'max_total_tokens': 100000000,
            'max_model_calls': 10000, 'wall_seconds': 100000,
            'input_per_million': '1', 'output_per_million': '3',
            'rate_source': 'fixture conservative upper rates'}


def test_source_projection_discards_literals_output_credentials_and_variable_names():
    exported = source_export()
    messages = json.dumps(procedure.extraction_messages(exported))
    for secret in ('fixture_value', 'fixture_token', 'private answer',
                   '/spotify/private/entity/123', 'access token must never', 'b7a9ee9_1'):
        assert secret not in messages
    assert exported['events'][0]['api_calls'] == [{
        'api': 'spotify.show_playlist_library', 'argument_names': ['access_token', 'page_index']}]
    assert exported['events'][0]['control_flow'] == ['For']
    assert exported['events'][0]['executed_api_count'] == 1
    assert exported['correctness'].startswith('unavailable')


def test_empty_extraction_is_valid_and_never_replaced_with_authored_advice():
    empty = procedure.build_bank([(source_export(), {'items': []})])
    selected = procedure.retrieve(empty, 'Inspect my playlists')
    assert selected['source_task_id'] is None and selected['body'] == ''
    runner = procedure.AppWorldProcedure(procedure_config('EXPERIENCE', empty),
        task_id='76f2c72_2', instruction='Inspect my playlists', sink=lambda event: None)
    messages = [{'role': 'user', 'content': 'Inspect my playlists'}]
    assert runner.prepare(messages, remaining_actions=40)['messages'] == messages


def test_same_procedure_body_common_neutral_wrapper_and_one_shot_actual_request():
    original = [{'role': 'system', 'content': 'Native prompt including examples'},
                {'role': 'user', 'content': 'Inspect my playlists'}]
    rendered, receipts = {}, {}
    for arm in procedure.ARMS:
        receipts[arm] = []
        runner = procedure.AppWorldProcedure(procedure_config(arm), task_id='76f2c72_2',
            instruction=original[-1]['content'], sink=receipts[arm].append)
        first = runner.prepare(original, remaining_actions=40)
        rendered[arm] = first
        runner.submit(first, model_call_index=1, request={'messages': first['messages']})
        second = runner.prepare(original, remaining_actions=39)
        assert second['messages'] == original
        assert runner.summary()['adoption'] is None
    assert original[-1]['content'] == 'Inspect my playlists'
    assert rendered['NATIVE']['messages'] == original
    assert rendered['DOCUMENT']['addition'].replace(procedure.NEUTRAL, procedure.HISTORICAL, 1) == \
        rendered['EXPERIENCE']['addition']
    assert procedure.NEUTRAL in rendered['REMINDER']['addition']
    assert receipts['DOCUMENT'][0]['procedure_body_sha256'] == \
        receipts['EXPERIENCE'][0]['procedure_body_sha256']
    assert receipts['NATIVE'][0]['added_utf8_bytes'] == 0


def test_bank_tampering_source_overlap_and_unbound_evidence_are_rejected():
    changed = bank()
    changed['sources'][0]['items'][0]['content'] = 'Changed after sealing.'
    with pytest.raises(ValueError, match='bank'):
        procedure.validate_bank(changed)
    with pytest.raises(ValueError, match='overlap'):
        procedure.validate_procedure(procedure_config('DOCUMENT'), 'b7a9ee9_3')
    changed_item = item()
    changed_item['evidence_event_ids'] = ['execute-999']
    with pytest.raises(ValueError, match='references'):
        procedure.build_bank([(source_export(), {'items': [changed_item]})])


def test_whole_source_size_is_rejected_during_extraction_validation():
    items = [{**item(), 'title': chr(71 + index) * 120, 'description': 'x' * 250,
              'content': 'y' * 700, 'applicability': 'z' * 250} for index in range(3)]
    with pytest.raises(ValueError, match='source body'):
        procedure.validate_items(items, source_export())


def test_invalid_provider_body_cannot_erase_known_partial_cost_or_abort_ledger(tmp_path):
    for index, response in enumerate(({'usage': {'input_tokens': 10, 'output_tokens': 5,
                                               'total_tokens': 15}}, ['invalid response']), 1):
        folder = tmp_path / 'calls' / f'{index:03d}'
        folder.mkdir(parents=True)
        episode.write(folder / 'request.json', {})
        episode.write(folder / 'response.json', response)
    costs = pilot.raw_costs(tmp_path, funding())
    assert costs['usage_complete'] is False and costs['usage'] is None
    assert costs['conservative_dollars'] is None
    assert costs['model_call_attempts'] == 2 and costs['known_partial_usage']['total_tokens'] == 15
    assert costs['invalid_response_calls'] == ['002']


def test_preflight_has_balanced_repeats_disjoint_families_and_no_live_activity():
    plan = pilot.build_plan(*settings_and_order())
    result = pilot.preflight(plan)
    assert result['target_episodes'] == 32 and result['source_episodes'] == 3
    assert result['independent_target_families'] == 4
    assert result['new_model_calls'] == result['new_worlds'] == result['new_scorer_calls'] == 0
    assert result['live_ready'] is False
    assert all(set(block['arms']) == set(procedure.ARMS) for block in plan['target_blocks'])
    assert result['maximum_reservation']['total_tokens'] == 8900000
    assert result['maximum_reservation']['model_calls'] == 1403


def test_campaign_reservation_counts_unknown_usage_as_unknown_and_blocks_whole_pairs():
    plan = pilot.build_plan(*settings_and_order())
    funded = funding()
    assert pilot.can_reserve(plan, funded, [], episode.clock(), 4)
    funded['max_total_tokens'] = 999999
    assert not pilot.can_reserve(plan, funded, [], episode.clock(), 4)
    assert not pilot.can_reserve(plan, funding(), [{'costs': {'usage_complete': False}}], episode.clock(), 1)
    with pytest.raises(ValueError, match='finite and positive'):
        pilot.money('NaN')


@pytest.mark.parametrize('fault', ['none', 'unknown_usage', 'native_drift'])
def test_campaign_keeps_ordinary_failures_and_stops_with_a_complete_ledger(tmp_path, monkeypatch, fault):
    plan = pilot.build_plan(*settings_and_order())
    environment = {'source': str(tmp_path / 'source'), 'root': str(tmp_path),
                   'cache': str(tmp_path / 'cache'), 'python': '/python'}
    for name in episode.NATIVE_FILES:
        path = tmp_path / 'source' / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('fixture native file', encoding='ascii')
    monkeypatch.setenv('EGAB_PILOT_API_KEY', 'fixture-no-network')
    executed = []

    def raw_call(out, content, *, invalid=False):
        call = out / 'calls/001'
        call.mkdir(parents=True)
        episode.write(call / 'request.json', {'model': 'gpt-6.1-sol'})
        response = {'model': 'gpt-6.1-sol', 'usage': {
            'input_tokens': 10, 'output_tokens': 5, 'total_tokens': 15},
            'choices': [{'message': {'content': content}}]}
        if invalid:
            response = ['malformed provider body']
        episode.write(call / 'response.json', response)
        return response

    def fake_episode(config, out, *, deadline=None):
        assert deadline is not None and deadline > episode.clock()
        first_target = 'procedure' in config and not any('procedure' in prior for prior in executed)
        executed.append(config)
        out.mkdir()
        episode.write(out / 'config.json', config)
        # Source acquisition can fail the task; that is not an infrastructure failure.
        trace = {'schema': 'egab.operation_trace.v1', 'task_id': config['task_id'],
                 'ground_truth_loaded_in_actor': False, 'events': [{
                     'event_id': 'execute-001', 'tool': 'execute', 'visibility': 'host_visible',
                     'status': 'completed', 'arguments': {'code': 'apis.spotify.show_playlist_library()'},
                     'observation': 'not exported', 'native_api_calls': []}]}
        episode.write(out / 'trace.json', trace)
        episode.write(out / 'implementation.json', {'adapter_sha256': 'fixture'})
        raw_call(out, 'fixture native response', invalid=first_target and fault == 'unknown_usage')
        if first_target and fault == 'native_drift':
            (tmp_path / 'source' / episode.NATIVE_FILES[0]).write_text('changed native file', encoding='ascii')
        return {'status': 'incomplete' if first_target and fault == 'unknown_usage' else 'scored',
                'task_success': False,
                'actor': {'native_api_calls': 0, 'memory': None},
                'native_score': {'elapsed_seconds': 0.1}}

    class FakeExtraction:
        def __init__(self, config, out, started):
            self.out = out

        def __call__(self, *, messages):
            assert 'source_task_id' not in messages[1]['content']
            return raw_call(self.out, json.dumps({'items': [item()]}))

        def close(self):
            pass

    monkeypatch.setattr(pilot.episode, 'run', fake_episode)
    monkeypatch.setattr(pilot.episode, 'RecordedTransport', FakeExtraction)
    result = pilot.run(plan, environment, funding(), tmp_path / 'run')
    if fault != 'none':
        assert result['status'] == 'stopped' and len(result['entries']) == 7
        assert len(result['not_started']) == 31 and len(executed) == 4
        assert result['stop_reason'] == 'target_infrastructure_or_accounting_failure'
        assert episode.read(tmp_path / 'run/result.json') == result
        if fault == 'unknown_usage':
            assert result['entries'][-1]['costs']['usage_complete'] is False
            assert result['entries'][-1]['costs']['conservative_dollars'] is None
        else:
            assert result['entries'][-1]['error_type'] == 'ValueError'
            assert result['entries'][-1]['costs']['known_partial_usage']['total_tokens'] == 15
        return
    assert result['status'] == 'complete' and result['not_started'] == []
    assert len(executed) == 35 and len(result['entries']) == 38
    targets = [row for row in result['entries'] if row['stage'] == 'target']
    assert len(targets) == 32 and all(row['task_success'] is False for row in targets)
    assert {config['procedure']['arm'] for config in executed if 'procedure' in config} == set(procedure.ARMS)
    assert sum(row['costs']['usage']['total_tokens'] for row in result['entries']) == 570
    assert all(row['costs']['calls'][0]['usage']['cached_input_tokens'] is None for row in result['entries'])


def test_no_funding_cannot_start_or_create_output(tmp_path):
    plan = pilot.build_plan(*settings_and_order())
    with pytest.raises(ValueError, match='funding'):
        pilot.run(plan, {}, {}, tmp_path / 'run')
    assert not (tmp_path / 'run').exists()
