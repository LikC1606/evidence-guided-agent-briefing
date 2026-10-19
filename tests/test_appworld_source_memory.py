"""Offline source-context, model-judge, and extraction integrity checks."""
import json
from pathlib import Path

import pytest

from scripts import appworld_source_memory as memory
from scripts._vendor_reasoningbank import FAILED_SI, SUCCESSFUL_SI
from scripts.appworld_episode import UsageUnavailable


MEMORY = ('# Memory Item 1\n## Title Inspect all pages\n'
          '## Description Use when the endpoint returns paginated collections.\n'
          '## Content Iterate until the API reports no further results before updating records.')


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding='utf-8')
    return path


def response(text, *, responses=False, model='fixture-model'):
    if responses:
        return {'model': model, 'status': 'completed', 'output': [
            {'type': 'reasoning', 'summary': [{'text': 'NON_VISIBLE_REASONING'}]},
            {'type': 'message', 'role': 'assistant', 'content': [
                {'type': 'output_text', 'text': text}]}],
            'usage': {'input_tokens': 10, 'output_tokens': 5, 'total_tokens': 15}}
    return {'model': model, 'choices': [{'message': {'role': 'assistant', 'content': text},
                                        'finish_reason': 'stop'}],
            'usage': {'prompt_tokens': 10, 'completion_tokens': 5, 'total_tokens': 15}}


@pytest.fixture
def source(tmp_path):
    run = tmp_path / 'source'
    task_id = '692c77d_1'
    save(run / 'config.json', {'schema': 'egab.appworld_episode_config.v1', 'task_id': task_id,
                              'model': {'mode': 'live', 'name': 'fixture-model'}})
    save(run / 'public-task.json', {'task_id': task_id, 'dataset': 'train',
         'instruction': 'Update all playlists named Spring, including later pages.',
         'supervisor': {'first_name': 'Fixture', 'email': 'fixture@example.test'}})
    save(run / 'actor.json', {'schema': 'egab.appworld_actor.v1', 'task_id': task_id,
         'model_mode': 'live', 'requested_model': 'fixture-model', 'status': 'supervisor_complete',
         'world_closed': True, 'ground_truth_loaded_in_actor': False,
         'generate_attempts': 2, 'execute_attempts': 2,
         'supervisor_marked_complete': True, 'private_annotation': 'ACTOR_ONLY_MARKER'})
    outputs = [
        'Inspect the next page.\n```python\npassword = "fixture_password"\n'
        'result = apis.spotify.show_playlist_library(access_token="fixture_token", page_index=2)\n'
        'print(result)\n```',
        'Verify all matching records.\n```python\nprint("Spring", result)\n```',
    ]
    events = []
    for index, output in enumerate(outputs, 1):
        code = output.split('```python\n')[1].split('```')[0].strip()
        observation = ("{'playlists': [{'id': 123, 'name': 'Spring'}], 'has_next': True, "
                       "'password': 'fixture_password', 'access_token': 'fixture_token'}"
                       if index == 1 else 'Verified playlist Spring has the requested final state.')
        events.append({'event_id': f'execute-{index:03d}', 'model_call_index': index,
            'kind': 'tool_result', 'tool': 'execute', 'visibility': 'host_visible',
            'arguments': {'code': code}, 'observation': observation, 'status': 'completed',
            'native_api_calls': [{'data': {'access_token': 'fixture_token'},
                                  'url': '/private/host/instrumentation'}]})
        save(run / f'calls/{index:03d}/request.json', {'model': 'fixture-model',
            'input': [{'role': 'user', 'content':
                'Update all playlists named Spring, including later pages.'}]})
        save(run / f'calls/{index:03d}/response.json', response(output, responses=index == 2))
    save(run / 'trace.json', {'schema': 'egab.operation_trace.v1', 'task_id': task_id,
        'source_method': 'native_base_react_live', 'split': 'development',
        'ground_truth_loaded_in_actor': False, 'events': events})
    adapter = run / 'adapter.py'
    adapter.write_text('# archived fixture adapter\n', encoding='utf-8')
    save(run / 'implementation.json', {'adapter_sha256': memory.digest(adapter),
                                      'native_files': {'native/source.py': 'a' * 64}})
    save(run / 'score.json', {'private_correctness': 'SCORE_ONLY_MARKER'})
    save(run / 'episode.json', {'private_correctness': 'EPISODE_ONLY_MARKER'})
    return run


def judge_response(source, text='success'):
    return save(source.parent / 'judge-response.json', response(text, responses=True))


def extraction_packet(source, text='success'):
    return memory.prepare_extraction(memory.prepare_judge(source), judge_response(source, text))


def test_complete_public_context_and_consistent_credential_masking(source, monkeypatch):
    original = Path.read_bytes

    def guarded_read(path):
        assert path.name not in ('score.json', 'episode.json')
        return original(path)

    monkeypatch.setattr(Path, 'read_bytes', guarded_read)
    packet = memory.prepare_judge(source)
    text = json.dumps(packet)
    for forbidden in ('fixture_password', 'fixture_token', 'SCORE_ONLY_MARKER',
                      'EPISODE_ONLY_MARKER', 'ACTOR_ONLY_MARKER', 'NON_VISIBLE_REASONING',
                      '/private/host/instrumentation'):
        assert forbidden not in text
    assert packet['masking']['unique_values'] == 2
    steps = packet['context']['steps']
    assert len(steps) == 2
    assert "'has_next': True" in steps[0]['execution_feedback']
    assert "'id': 123" in steps[0]['execution_feedback']
    assert 'page_index=2' in steps[0]['executed_code']
    assert 'Spring' in steps[1]['execution_feedback']
    assert '[CREDENTIAL_001]' in steps[0]['assistant_text']
    assert '[CREDENTIAL_001]' in steps[0]['execution_feedback']
    assert packet['temperature_intent'] == 0 and packet['transport_verified'] is False
    assert packet['feedback']['private_grader_used'] is False


@pytest.mark.parametrize('outcome,system', [('success', SUCCESSFUL_SI), ('fail', FAILED_SI)])
def test_judge_only_selects_branch_not_private_scores(source, outcome, system):
    prepared = extraction_packet(source, outcome)
    assert prepared['messages'][0]['content'].startswith(system)
    assert prepared['judge']['outcome'] == outcome
    assert prepared['judge']['usage']['total_tokens'] == 15
    assert prepared['feedback']['correctness_verified'] is False
    assert prepared['temperature_intent'] == 1
    assert 'Spring' in prepared['messages'][1]['content']


@pytest.mark.parametrize('text', ['Success', 'failure', 'success or fail', 'success\nExplanation',
                                  '{"status":"success"}', '', ' fail.'])
def test_malformed_judgment_stops_without_guessing(source, text):
    with pytest.raises(ValueError, match='exactly|missing assistant'):
        extraction_packet(source, text)


@pytest.mark.parametrize('change', [
    {'model': 'different-model'}, {'status': 'incomplete'},
    {'usage': {'input_tokens': 10, 'output_tokens': 5, 'total_tokens': 9}},
])
def test_saved_judge_requires_model_complete_output_and_real_usage(source, change):
    saved = response('success', responses=True)
    saved.update(change)
    path = save(source.parent / 'judge-response.json', saved)
    with pytest.raises((ValueError, UsageUnavailable)):
        memory.prepare_extraction(memory.prepare_judge(source), path)


def test_collection_preserves_candidate_text_and_both_stage_usage(source):
    prepared = extraction_packet(source)
    path = save(source.parent / 'extraction-response.json', response(MEMORY))
    result = memory.collect(prepared, path)
    assert result['status'] == 'needs_review' and result['prose'] == MEMORY
    assert result['memory_items'][0]['title'] == 'Inspect all pages'
    assert result['judge']['usage']['total_tokens'] == result['extraction_usage']['total_tokens'] == 15
    assert result['transport_verified'] is False
    assert all(Path(item['path']).name not in ('score.json', 'episode.json') for item in result['sources'])


@pytest.mark.parametrize('text', ['Unsupported advice', MEMORY.replace('Item 1', 'Item 2'),
    MEMORY.replace('## Description', '## Unknown'), MEMORY + '\n## Unexpected Header',
    MEMORY + '\nUse [CREDENTIAL_001].', MEMORY + '\nUse fixture_token.'])
def test_malformed_or_credential_bearing_memory_is_not_promoted(source, text):
    path = save(source.parent / 'extraction-response.json', response(text))
    with pytest.raises(ValueError):
        memory.collect(extraction_packet(source), path)


def test_empty_memory_is_retained_without_retry(source):
    path = save(source.parent / 'extraction-response.json', response('NONE'))
    assert memory.collect(extraction_packet(source, 'fail'), path)['memory_items'] == []


@pytest.mark.parametrize('name', ['trace.json', 'calls/001/response.json', 'adapter.py'])
def test_changed_sources_invalidate_prepared_packet(source, name):
    prepared = memory.prepare_judge(source)
    path = source / name
    path.write_text(path.read_text() + '\n', encoding='utf-8')
    with pytest.raises(ValueError, match='source changed'):
        memory.prepare_extraction(prepared, judge_response(source))


def test_changed_packet_or_judge_response_cannot_keep_old_provenance(source):
    prepared = memory.prepare_judge(source)
    prepared['context']['query'] = 'Another task'
    with pytest.raises(ValueError, match='changed packet'):
        memory.prepare_extraction(prepared, judge_response(source))
    prepared = extraction_packet(source)
    judge_response(source, 'fail')
    path = save(source.parent / 'extraction-response.json', response(MEMORY))
    with pytest.raises(ValueError, match='source changed'):
        memory.collect(prepared, path)


@pytest.mark.parametrize('file,change', [
    ('config.json', {'procedure': {}}), ('actor.json', {'ground_truth_loaded_in_actor': True}),
    ('actor.json', {'status': 'provider_failure'}), ('actor.json', {'world_closed': False}),
    ('trace.json', {'split': 'confirmation'}), ('public-task.json', {'dataset': 'test_normal'}),
    ('trace.json', {'events': []}),
])
def test_ineligible_or_incomplete_source_is_rejected(source, file, change):
    path = source / file
    data = memory.read(path)
    save(path, {**data, **change})
    with pytest.raises(ValueError):
        memory.prepare_judge(source)


def test_hash_checked_recovered_adapter_is_supported(source):
    original = source / 'adapter.py'
    original.rename(source / 'adapter-recovered.py')
    save(source / 'adapter-recovery.json', {'path': 'adapter-recovered.py',
         'sha256': memory.read(source / 'implementation.json')['adapter_sha256']})
    assert memory.prepare_judge(source)['stage'] == 'judge'
    save(source / 'adapter-recovery.json', {'path': '../foreign.py', 'sha256': 'a' * 64})
    with pytest.raises(ValueError, match='recovered adapter'):
        memory.prepare_judge(source)


def test_native_parser_discarded_suffix_cannot_claim_success_to_judge(source):
    path = source / 'calls/001/response.json'
    raw = memory.read(path)
    raw['choices'][0]['message']['content'] += '\nDISCARDED_CLAIM\n```python\nnever_executed()\n```'
    save(path, raw)
    packet = memory.prepare_judge(source)
    assert 'DISCARDED_CLAIM' not in json.dumps(packet['messages'])
    assert 'never_executed' not in json.dumps(packet['context'])
    trace = memory.read(source / 'trace.json')
    trace['events'][0]['arguments']['code'] = 'another_action()'
    save(source / 'trace.json', trace)
    with pytest.raises(ValueError, match='parsed action differs'):
        memory.prepare_judge(source)


@pytest.mark.parametrize('text,code,expected', [
    ('No code.', '', 'No code.'),
    ('```python\nprint(1)', 'print(1)', '```python\nprint(1)\n```'),
    ('```python\nprint(1)\n', 'print(1)', '```python\nprint(1)\n```'),
])
def test_native_partial_code_view(text, code, expected):
    assert memory._executed_assistant(text, code) == expected


def test_mask_handles_structured_values_escaping_and_preserves_noncredential_text():
    token = 'fixture_"quoted_token'
    task = {'instruction': 'Search all pages, return count 123.'}
    events = [{'arguments': {'code': 'print("ordinary code")'}, 'native_api_calls': [
        {'data': {'access_token': token}}], 'observation': json.dumps({'access_token': token, 'count': 123})}]
    mask = memory.CredentialMask(task, events, [])
    result = mask.structured({'query': task['instruction'], 'feedback': events[0]['observation']})
    assert token not in json.dumps(result) and 'quoted_token' not in json.dumps(result)
    assert result['query'] == task['instruction'] and '123' in result['feedback']
    with pytest.raises(ValueError, match='short credential'):
        memory.CredentialMask({'password': 'abc'}, [], [])
    mask = memory.CredentialMask({'password': 123456}, [], [])
    assert mask.structured({'password': 123456, 'count': 42}) == {
        'password': '[CREDENTIAL_001]', 'count': 42}


def test_credential_only_in_public_task_free_text_is_discovered(source):
    path = source / 'public-task.json'
    task = memory.read(path)
    task['instruction'] += ' Login password="fixture_task_pass".'
    save(path, task)
    request_path = source / 'calls/001/request.json'
    save(request_path, {'model': 'fixture-model', 'input': [
        {'role': 'user', 'content': task['instruction']}]})
    packet = memory.prepare_judge(source)
    assert 'fixture_task_pass' not in json.dumps(packet)
    assert packet['masking']['unique_values'] == 3


@pytest.mark.parametrize('code,feedback,credential', [
    ('password = "password"\nlogin(password=password)', '', 'password'),
    ('print(account_password)', '', 'pass'),
    ('print(result["field_value"])', '', 'field_value'),
    ('print(result.get("field_value"))', '', 'field_value'),
    ('print(result)', '{"field_value": 123}', 'field_value'),
])
def test_ambiguous_identifier_or_field_masking_stops_before_corrupting_code(code, feedback, credential):
    events = [{'arguments': {'code': code}, 'observation': feedback, 'native_api_calls': [
        {'data': {'access_token': credential}}]}]
    with pytest.raises(ValueError, match='collides'):
        memory.CredentialMask({}, events, [])


def test_task_string_token_fields_and_basic_authorization_are_masked():
    task = {'instruction': 'account_token="account_secret_value"; Authorization: Basic ZXhhbXBsZQ=='}
    mask = memory.CredentialMask(task, [], [])
    text = mask.structured(task)['instruction']
    assert 'account_secret_value' not in text and 'ZXhhbXBsZQ==' not in text
    assert mask.occurrences == 2


def test_cli_round_trip_is_offline_and_does_not_overwrite(source, capsys):
    prepared, extraction, candidates = [source.parent / name for name in
                                        ('judge.json', 'extraction.json', 'candidates.json')]
    arguments = ['prepare-judge', '--run-dir', str(source), '--output', str(prepared)]
    assert memory.main(arguments) == 0
    with pytest.raises(SystemExit):
        memory.main(arguments)
    assert memory.main(['prepare-extraction', '--prepared', str(prepared),
        '--response', str(judge_response(source)), '--output', str(extraction)]) == 0
    path = save(source.parent / 'extraction-response.json', response(MEMORY))
    assert memory.main(['collect', '--prepared', str(extraction), '--response', str(path),
                        '--output', str(candidates)]) == 0
    assert memory.read(candidates)['status'] == 'needs_review'
    assert '"new_model_calls": 0' in capsys.readouterr().out
