from copy import deepcopy
import json
from pathlib import Path
import shutil
import sys

import pytest

from scripts import operation_study as study
from scripts import operation_study_demo as synthetic
from scripts.operation_memory import ADVISORY, build_bank, fingerprint, render_item

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / 'examples' / 'operation-memory'


@pytest.fixture
def inputs(tmp_path):
    source = tmp_path / 'source'
    shutil.copytree(EXAMPLE, source)
    drafts, tasks, config = [json.loads((source / name).read_text()) for name in
                             ('drafts.json', 'study-tasks.json', 'study-config.json')]
    return build_bank(drafts, source), source, tasks, config


def read(path):
    return json.loads(Path(path).read_text())


def episode_records(out):
    return [read(path) for path in sorted((out / 'episodes').glob('*/episode.json'))]


def install_factory(monkeypatch, transform):
    original = synthetic.create_host

    def factory(**kwargs):
        return transform(original(**kwargs), kwargs)

    monkeypatch.setattr(synthetic, 'create_host', factory)


def test_five_arms_freeze_same_item_fresh_episodes_private_grade_and_all_call_costs(inputs, tmp_path, monkeypatch):
    seen = []

    def inspect_factory(host, kwargs):
        assert set(kwargs) == {'task', 'seed', 'out', 'config'}
        assert set(kwargs['task']) == study.PUBLIC_FIELDS
        assert 'private_label' not in json.dumps(kwargs['task'])
        seen.append((host, deepcopy(kwargs)))
        kwargs['task']['claim'] = 'Factory mutation must not change the frozen task.'
        return host

    install_factory(monkeypatch, inspect_factory)
    plan = study.freeze(*inputs)
    assert study.audit(plan)['status'] == 'ok'
    before = deepcopy(plan)
    out = tmp_path / 'run'
    report = study.run(plan, out)
    assert report['status'] == 'ok'
    assert report['performance_improvement'] == 'unmeasured'
    assert report['independent_tasks'] == report['independent_groups'] == 1
    assert report['repetitions_per_task'] == 2
    assert report['paired_vs_raw']['RULE']['reference_arm'] == 'RAW_BOUND_EVENTS'
    assert report['paired_vs_strong_reminder']['RULE']['reference_arm'] == 'STRONG_REMINDER'
    assert report['paired_vs_no_memory']['RULE']['mean_task_input_tokens_delta'] > 0
    assert len(seen) == 10
    assert len({id(host['core']) for host, _ in seen}) == 10
    assert len({id(host['model']) for host, _ in seen}) == 10
    assert len({id(host['search']) for host, _ in seen}) == 10
    assert len({args['out'] for _, args in seen}) == 10
    assert arms_by_seed(plan) == {17: set(study.ARMS), 29: set(study.ARMS)}
    assert plan == before
    item = plan['bank']['items'][0]
    expected = {'item_id': item['item_id'], 'content_sha256': item['content_sha256']}
    for entry in plan['schedule']:
        episode = out / 'episodes' / entry['episode_id']
        record, calls, events = [read(episode / name) for name in
                                ('episode.json', 'model-calls.json', 'memory-events.json')]
        assert record['score'] is record['task_success'] is True
        assert record['costs']['model_calls'] == 3
        assert record['search_calls'] == 1
        assert record['costs']['usage_complete']
        assert record['costs']['output_tokens'] > read(episode / 'native-result.json')[2]['output_tokens']
        assert len(calls) == 3 and all(call['prompt'] and call['usage'] for call in calls)
        selections = [event['selection'] for event in events if event['kind'] in ('selected', 'fallback')]
        if entry['arm'] in study.FORMATS:
            assert all(selection['selected'] == expected for selection in selections)
            for call in calls:
                assert item['expected_observation'] in call['prompt']
                assert item['abstain_if'] in call['prompt']
            assert ADVISORY + render_item(item, study.FORMATS[entry['arm']]) in calls[0]['prompt']
        else:
            assert all(selection['selected'] is None for selection in selections)
            assert (study.REMINDER in calls[0]['prompt']) == (entry['arm'] == 'STRONG_REMINDER')
        actual_searches = [event for event in events if event['kind'] == 'executed' and event['action']['tool'] == 'search']
        assert len(actual_searches) == 1
        assert actual_searches[0]['call_id'] == 'c000002'
    assert report == study.analyze(out)


def arms_by_seed(plan):
    return {seed: {entry['arm'] for entry in plan['schedule'] if entry['seed'] == seed}
            for seed in plan['config']['seeds']}


def test_freeze_does_not_import_or_initialize_external_factory(inputs, tmp_path, monkeypatch):
    bank, source, tasks, config = inputs
    module = tmp_path / 'never_import_at_freeze.py'
    module.write_text('raise RuntimeError("model initialization attempted")\n')
    monkeypatch.syspath_prepend(str(tmp_path))
    config['host_factory'] = 'never_import_at_freeze:create_host'
    plan = study.freeze(bank, source, tasks, config)
    assert study.audit(plan)['status'] == 'ok'
    assert 'never_import_at_freeze' not in sys.modules
    with pytest.raises(RuntimeError, match='initialization attempted'):
        study.run(plan, tmp_path / 'run')


def test_all_three_complete_formats_must_fit_without_substitution(inputs):
    bank, source, tasks, config = inputs
    trace = read(source / 'trace.json')
    trace['events'][1]['observation'] = 'long source observation ' * 200
    (source / 'trace.json').write_text(json.dumps(trace))
    bank = build_bank(read(source / 'drafts.json'), source)
    config['max_memory_chars'] = 2000
    assert len(ADVISORY + render_item(bank['items'][0], 'rule')) < 2000
    with pytest.raises(ValueError, match='all three complete'):
        study.freeze(bank, source, tasks, config)


@pytest.mark.parametrize('field,value', [('task_id', 'synthetic-source-task'),
                                       ('task_group_id', 'synthetic-source-entity'),
                                       ('environment_id', 'other')])
def test_source_target_and_environment_isolation(inputs, field, value):
    bank, source, tasks, config = inputs
    tasks['tasks'][0]['public'][field] = value
    with pytest.raises(ValueError):
        study.freeze(bank, source, tasks, config)


@pytest.mark.parametrize('change', ['duplicate', 'cross_split_group', 'private_public_field', 'missing_label', 'hypothesis'])
def test_reject_ambiguous_task_contract(inputs, change):
    bank, source, tasks, config = inputs
    if change in ('duplicate', 'cross_split_group'):
        second = deepcopy(tasks['tasks'][0])
        if change == 'cross_split_group':
            second['public'].update(task_id='second-instance', split='confirmation')
        tasks['tasks'].append(second)
    elif change == 'private_public_field':
        tasks['tasks'][0]['public']['label'] = True
    elif change == 'missing_label':
        del tasks['tasks'][0]['private_label']
    else:
        tasks['tasks'][0]['item_id'] = 'missing-record-repair-hypothesis'
    with pytest.raises(ValueError):
        study.freeze(bank, source, tasks, config)


def test_audit_rejects_changed_sources_code_labels_settings_and_schedule(inputs, tmp_path):
    bank, source, tasks, config = inputs
    external = tmp_path / 'host-source.py'
    external.write_text('HOST_VERSION = 1\n')
    config['code_paths'] = [str(external)]
    plan = study.freeze(bank, source, tasks, config)
    for mutate in (lambda p: p['tasks']['tasks'][0].update(private_label=False),
                   lambda p: p['config']['native_kwargs'].update(max_steps=8),
                   lambda p: p['schedule'][0].update(seed=99),
                   lambda p: p['bank']['items'][0].update(title='changed')):
        changed = deepcopy(plan)
        mutate(changed)
        assert study.audit(changed)['status'] == 'failed'
    external.write_text('HOST_VERSION = 2\n')
    assert study.audit(plan)['status'] == 'failed'
    external.write_text('HOST_VERSION = 1\n')
    assert study.audit(plan)['status'] == 'ok'
    trace = source / 'trace.json'
    trace.write_text(trace.read_text() + ' ')
    assert study.audit(plan)['status'] == 'failed'


@pytest.mark.parametrize('arm', study.ARMS)
def test_forced_phase_has_no_study_advice_and_unknown_conditions_abstain(inputs, arm):
    bank, _, tasks, config = inputs
    runtime = study.StudyRuntime(bank, tasks['tasks'][0], arm, config['max_memory_chars'])
    forced = runtime.prepare('unchanged prompt', {'phase': 'forced', 'available_tools': ['final_answer']})
    assert forced['prompt'] == 'unchanged prompt'
    assert forced['selection']['selected'] is None
    if arm in study.FORMATS:
        unknown = runtime.prepare('unchanged prompt', {'phase': 'decision', 'available_tools': ['search']})
        assert unknown['prompt'] == 'unchanged prompt'
        assert unknown['selection']['decisions'][0]['reason'] == 'condition_unknown'


def test_private_label_changes_grade_without_changing_delegate_inputs(inputs, tmp_path):
    bank, source, tasks, config = inputs
    config['seeds'] = [17]
    first = study.freeze(bank, source, tasks, config)
    study.run(first, tmp_path / 'true')
    tasks['tasks'][0]['private_label'] = False
    second = study.freeze(bank, source, tasks, config)
    report = study.run(second, tmp_path / 'false')
    assert report['arms']['RULE']['correct_episodes'] == 0
    for entry in first['schedule']:
        name = Path('episodes') / entry['episode_id'] / 'model-calls.json'
        left, right = read(tmp_path / 'true' / name), read(tmp_path / 'false' / name)
        assert [call['prompt'] for call in left] == [call['prompt'] for call in right]
        assert [call['response'] for call in left] == [call['response'] for call in right]


def test_common_budget_cannot_be_swallowed_or_counted_as_success(inputs, tmp_path):
    bank, source, tasks, config = inputs
    config['limits']['max_model_calls'] = 1
    report = study.run(study.freeze(bank, source, tasks, config), tmp_path / 'run')
    assert report['status'] == 'incomplete'
    for record in episode_records(tmp_path / 'run'):
        assert record['status'] == 'budget_exhausted'
        assert record['score'] is None and record['task_success'] is False
        assert record['costs']['model_calls'] == 1 and record['search_calls'] == 0
    assert report['arms']['RULE']['episode_task_success_rate'] == 0
    assert report['paired_vs_no_memory']['RULE']['paired_tasks'] == 1


def test_search_budget_blocks_before_actual_tool_and_is_not_an_executed_source(inputs, tmp_path):
    bank, source, tasks, config = inputs
    config['limits']['max_search_calls'] = 0
    out = tmp_path / 'run'
    report = study.run(study.freeze(bank, source, tasks, config), out)
    assert report['status'] == 'incomplete'
    for record in episode_records(out):
        assert record['status'] == 'budget_exhausted'
        assert record['search_calls'] == 0
        episode = out / 'episodes' / record['episode_id']
        events = read(episode / 'memory-events.json')
        assert not any(event['kind'] == 'executed' for event in events)
        assert len([event for event in events if event['kind'] == 'blocked' and event['executed'] is False]) == 1


def test_no_answer_is_a_failed_completion_with_native_return_and_costs(inputs, tmp_path, monkeypatch):
    def no_answer_verify(atomic_claim, rater, **kwargs):
        rater.generate('Synthetic no-answer attempt: ' + atomic_claim)
        return None, {'google_searches': []}, None

    install_factory(monkeypatch, lambda host, _: {**host, 'core': _with_verify(host['core'], no_answer_verify)})
    report = study.run(study.freeze(*inputs), tmp_path / 'run')
    assert report['status'] == 'incomplete'
    for record in episode_records(tmp_path / 'run'):
        assert record['status'] == 'no_accepted_answer'
        assert record['score'] is None and record['task_success'] is False
        assert record['costs']['model_calls'] == 1
    assert report['arms']['RULE']['episode_task_success_rate'] == 0
    assert report['paired_vs_no_memory']['RULE']['paired_tasks'] == 1


def _with_verify(core, verify):
    core.verify_atomic_claim = verify
    return core


def test_missing_usage_is_preserved_as_unknown_cost_not_zero(inputs, tmp_path, monkeypatch):
    class MissingUsage(synthetic.ScriptedModel):
        def generate(self, prompt):
            response, usage = super().generate(prompt)
            return response, None if self.calls == 1 else usage

    install_factory(monkeypatch, lambda host, _: {**host, 'model': MissingUsage()})
    report = study.run(study.freeze(*inputs), tmp_path / 'run')
    assert report['status'] == 'ok'
    for record in episode_records(tmp_path / 'run'):
        assert record['costs']['input_tokens'] is None
        assert record['costs']['known_input_tokens'] > 0
        assert record['costs']['calls_with_usage'] == 2
        assert record['score'] is True
    assert report['arms']['RULE']['input_tokens'] is None
    assert report['paired_vs_no_memory']['RULE']['tasks'][0]['input_tokens_delta'] is None


@pytest.mark.parametrize('failure', ['identity', 'provider', 'search', 'close', 'base_exception_close'])
def test_infrastructure_errors_record_costs_without_becoming_losses(inputs, tmp_path, monkeypatch, failure):
    class HostFailure(BaseException):
        pass

    class BrokenModel:
        def generate(self, prompt):
            raise HostFailure('offline provider failure')

    def broken_search(*args, **kwargs):
        raise HostFailure('offline tool failure')

    def broken_close():
        if failure == 'base_exception_close':
            raise HostFailure('offline cleanup failure')
        raise RuntimeError('offline cleanup failure')

    def transform(host, _):
        if failure == 'identity':
            host['identity'] = {**host['identity'], 'model': 'unfrozen-model'}
        elif failure == 'provider':
            host['model'] = BrokenModel()
        elif failure == 'search':
            host['search'] = broken_search
        else:
            host['close'] = broken_close
        return host

    install_factory(monkeypatch, transform)
    report = study.run(study.freeze(*inputs), tmp_path / 'run')
    assert report['status'] == 'incomplete'
    assert report['paired_vs_no_memory']['RULE']['paired_tasks'] == 0
    for record in episode_records(tmp_path / 'run'):
        assert record['status'] == 'infrastructure_error'
        assert record['score'] is record['task_success'] is None
        assert record['error']
        if failure == 'provider':
            assert record['failed_model_calls'] == 1
            assert record['costs']['input_tokens'] is None
        if failure == 'search':
            assert record['search_calls'] == record['failed_search_calls'] == 1
            assert record['costs']['model_calls'] == 2


def test_run_never_imports_or_invokes_factory_for_existing_output(inputs, tmp_path, monkeypatch):
    plan = study.freeze(*inputs)
    out = tmp_path / 'exists'
    out.mkdir()
    (out / 'retain.txt').write_text('retain')
    monkeypatch.setattr(study.importlib, 'import_module', lambda _: pytest.fail('unexpected import'))
    with pytest.raises(FileExistsError):
        study.run(plan, out)
    assert (out / 'retain.txt').read_text() == 'retain'


def test_cleanup_interrupt_preserves_record_and_stops_campaign(inputs, tmp_path, monkeypatch):
    def close():
        raise KeyboardInterrupt('synthetic interruption')

    install_factory(monkeypatch, lambda host, _: {**host, 'close': close})
    out = tmp_path / 'run'
    with pytest.raises(KeyboardInterrupt, match='synthetic interruption'):
        study.run(study.freeze(*inputs), out)
    records = episode_records(out)
    assert len(records) == 1 and records[0]['status'] == 'interrupted'
    assert records[0]['score'] is records[0]['task_success'] is None
    assert records[0]['costs']['model_calls'] == 3
    assert study.analyze(out)['status'] == 'incomplete'


def test_report_detects_missing_episodes_and_changed_artifacts(inputs, tmp_path):
    out = tmp_path / 'run'
    plan = study.freeze(*inputs)
    study.run(plan, out)
    episode = out / 'episodes' / plan['schedule'][0]['episode_id']
    original = (episode / 'episode.json').read_text()
    (episode / 'episode.json').unlink()
    partial = study.analyze(out)
    assert partial['status'] == 'incomplete'
    assert partial['missing_episodes'] == [plan['schedule'][0]['episode_id']]
    (episode / 'episode.json').write_text(original)
    calls = episode / 'model-calls.json'
    calls.write_text(calls.read_text() + ' ')
    with pytest.raises(ValueError, match='artifact changed'):
        study.analyze(out)


def test_report_rechecks_private_grade_even_for_rehashed_record(inputs, tmp_path):
    out = tmp_path / 'run'
    plan = study.freeze(*inputs)
    study.run(plan, out)
    path = out / 'episodes' / plan['schedule'][0]['episode_id'] / 'episode.json'
    record = read(path)
    record.update(score=False, task_success=False)
    record['episode_sha256'] = fingerprint({key: value for key, value in record.items() if key != 'episode_sha256'})
    path.write_text(json.dumps(record))
    with pytest.raises(ValueError, match='private grading'):
        study.analyze(out)


def test_paired_analysis_counts_tasks_and_groups_and_preserves_help_harm():
    records = []
    for task, group, base, memory in [('a', 'shared', False, True),
                                      ('b', 'shared', True, False),
                                      ('c', 'separate', False, True)]:
        for seed in (17, 29):
            for arm, success in [('NO_MEMORY', base), ('RULE', memory)]:
                records.append({'task_id': task, 'task_group_id': group, 'seed': seed,
                                'arm': arm, 'task_success': success, 'costs': {
                                    'input_tokens': 10, 'output_tokens': 2, 'model_calls': 1},
                                'search_calls': 0, 'elapsed_seconds': 0.01})
    result = study._comparison(records, 'RULE', [17, 29])
    assert result['paired_tasks'] == 3 and result['paired_groups'] == 2
    assert result['helped_tasks'] == 2 and result['harmed_tasks'] == 1
    assert result['mean_task_success_delta'] == pytest.approx(1 / 3)
    assert result['mean_group_success_delta'] == pytest.approx(0.5)
    records.pop()
    result = study._comparison(records, 'RULE', [17, 29])
    assert result['paired_tasks'] == 2 and result['paired_groups'] == 1


def test_audit_tracks_condition_interpreter_code(inputs, tmp_path, monkeypatch):
    original = study._digest
    plan = study.freeze(*inputs)
    assert any(Path(code['path']).name == 'fire_memory_conditions.py' for code in plan['code'])
    monkeypatch.setattr(study, '_digest', lambda path: 'changed-condition-code'
                        if Path(path).name == 'fire_memory_conditions.py' else original(path))
    assert study.audit(plan)['status'] == 'failed'


def test_help_demo_cli_and_no_overwrite(tmp_path, capsys):
    out = tmp_path / 'demo'
    assert study.main(['demo', '--out', str(out)]) == 0
    assert read(out / 'report.json')['performance_improvement'] == 'unmeasured'
    assert study.main(['demo', '--out', str(out)]) == 1
    assert 'already exists' in capsys.readouterr().err
