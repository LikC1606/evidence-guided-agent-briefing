"""The independent process uses the same chat and task lifetime as Python."""

import json

import pytest

from tests.test_run_collaboration import cli, cli_env, endpoint, responses


@pytest.mark.parametrize('retain', [True, False])
def test_one_process_closes_then_starts_a_second_task_with_explicit_retention(tmp_path, cli_env, retain):
    def respond(request, turn):
        visible = json.dumps(request['messages'])
        assert ('Q0:O1' in visible) is retain
        return {'tool': 'respond_to_main_agent', 'arguments': {
            'message': 'No useful additional conclusion.', 'sources': []}}

    commands = [
        {'op': 'start', 'task': 'First task', 'environment_id': 'clbench-database', 'environment': 'v1'},
        {'op': 'observe', 'action': {'action': 'QUERY', 'content': 'PRAGMA table_info(events)'},
         'observation': 'Query result:\n\ncid | name | type | notnull | dflt_value | pk\n'
                        '----+------+------+---------+------------+---\n0 | event_id | INTEGER | 0 | NULL | 0'},
        {'op': 'close'},
        {'op': 'start', 'task': 'Second task', 'environment_id': 'clbench-database', 'environment': 'v1'},
        {'op': 'chat', 'question': 'Which columns of events exist?'},
        {'op': 'close'},
    ]
    args = ['--experience', '--out', str(tmp_path / 'reports')]
    if not retain:
        args.append('--no-retain-experience')
    with endpoint(respond) as (url, requests):
        output = responses(cli(commands, tmp_path, {**cli_env, 'EGAB_BASE_URL': url, 'EGAB_MODEL': 'fixture'}, args))
    assert all(item['ok'] for item in output) and len(output) == 6 and len(requests) == 1
    assert output[2]['result']['experience_extraction']['added_count'] == 1
    assert output[4]['result']['status'] == 'ok'
    assert output[4]['result']['sources'] == [] and 'progress' not in output[4]['result']
    assert output[4]['result']['delivered_evidence'] == []
    saved = json.loads((tmp_path / 'reports/report.json').read_text())
    assert len(saved['sessions']) == 2 and saved['model_calls'] == 1


def test_stdio_chat_can_decline_and_change_question_without_ids(tmp_path, cli_env):
    def respond(request, turn):
        if turn == 1:
            return {'tool': 'respond_to_main_agent', 'arguments': {
                'message': 'Inspect the public response to check pagination.', 'sources': []}}
        return {'tool': 'respond_to_main_agent', 'arguments': {
            'message': 'New question considered.', 'sources': []}}

    commands = [{'op': 'start', 'task': 'Inspect an API', 'environment_id': 'api'},
                {'op': 'chat', 'question': 'What is missing?'},
                {'op': 'cancel', 'reason': 'I will not fetch that response.'},
                {'op': 'chat', 'question': 'Help with another issue.'}, {'op': 'close'}]
    with endpoint(respond) as (url, requests):
        output = responses(cli(commands, tmp_path, {**cli_env, 'EGAB_BASE_URL': url, 'EGAB_MODEL': 'fixture'}))
    assert all(item['ok'] for item in output) and len(requests) == 2
    assert output[1]['result']['status'] == output[3]['result']['status'] == 'ok'
    assert 'request' not in output[1]['result'] and 'progress' not in output[1]['result']
    jobs = output[-1]['result']['jobs']
    assert len(jobs) == 2 and jobs[0]['job_id'] != jobs[1]['job_id']
    assert output[-1]['result']['model_calls'] == 2
