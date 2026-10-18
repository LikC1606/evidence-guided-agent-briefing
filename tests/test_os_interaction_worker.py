"""Synthetic in-memory native/Docker mocks; no container or benchmark runs."""
import io
import json
from pathlib import Path
import subprocess
import sys
import threading
from types import SimpleNamespace

import pytest

from scripts import os_interaction_worker as worker


PRIVATE_INIT = 'PRIVATE_INIT_CANARY_NEVER_PUBLIC'
PRIVATE_GRADE = 'PRIVATE_GRADE_CANARY_NEVER_PUBLIC'
PUBLIC_INSTRUCTION = 'Write the synthetic file.'


class Missing(Exception):
    pass


class History:
    def __init__(self):
        self.items = []

    def inject(self, item):
        self.items.append(SimpleNamespace(**item))

    def get_value_length(self):
        return len(self.items)

    def get_item_deep_copy(self, index):
        return self.items[index]


class Session:
    def __init__(self, **fields):
        self.__dict__.update(fields)
        self.sample_status = 'initial'
        self.chat_history = History()
        self.evaluation_record = SimpleNamespace(outcome='unset', detail_dict=None)
        self.task_output = self.finish_reason = None


class DockerContainer:
    def __init__(self, client, kwargs):
        self.client = client
        self.id = 'fixture-container-id'
        self.removed = False
        self.stopped = threading.Event()
        self.attrs = {
            'Image': kwargs['image'], 'Mounts': [], 'State': {'Running': False},
            'Config': {'User': kwargs['user'], 'WorkingDir': kwargs['working_dir'],
                       'Env': [key + '=' + value for key, value in kwargs['environment'].items()],
                       'Labels': kwargs['labels']},
            'HostConfig': {'NetworkMode': kwargs['network_mode'], 'Privileged': kwargs['privileged'],
                           'Memory': kwargs['mem_limit'], 'MemorySwap': kwargs['memswap_limit'],
                           'NanoCpus': kwargs['nano_cpus'], 'PidsLimit': kwargs['pids_limit'],
                           'CapDrop': kwargs['cap_drop'], 'SecurityOpt': kwargs['security_opt']},
        }

    def reload(self):
        if self.removed:
            raise Missing()

    def start(self):
        self.attrs['State']['Running'] = True

    def kill(self, signal):
        assert signal == 'SIGKILL'
        self.client.kills += 1
        self.attrs['State']['Running'] = False
        self.stopped.set()

    def remove(self, *, force, v):
        assert force and v
        self.client.removes += 1
        self.removed = True
        self.stopped.set()


class DockerClient:
    def __init__(self, config, *, grade='correct', reset_fails=False, unsafe=False):
        self.config, self.grade = config, grade
        self.reset_fails, self.unsafe = reset_fails, unsafe
        self.container = None
        self.commands = []
        self.creates = self.kills = self.removes = 0
        self.closed = False
        self.images = SimpleNamespace(get=lambda image: SimpleNamespace(id=image, attrs={'Config': {}}))
        self.containers = SimpleNamespace(create=self.create, get=self.get)
        self.api = SimpleNamespace(exec_create=self.exec_create, exec_start=self.exec_start,
                                   exec_inspect=self.exec_inspect)

    def create(self, image, **kwargs):
        self.creates += 1
        self.create_kwargs = dict(image=image, **kwargs)
        self.container = DockerContainer(self, self.create_kwargs)
        if self.unsafe:
            self.container.attrs['Mounts'] = [{'Source': '/private'}]
        return self.container

    def get(self, identifier):
        assert identifier == self.container.id
        if self.container.removed:
            raise Missing()
        return self.container

    def exec_create(self, identifier, command, **kwargs):
        assert identifier == self.container.id
        self.commands.append(command)
        return {'Id': str(len(self.commands) - 1)}

    def exec_start(self, execution_id, stream):
        assert stream is True
        command = self.commands[int(execution_id)]
        script = command[-1]
        if command[0] == 'python3':
            yield json.dumps({'memory': '536870912', 'cpu': '50000 100000', 'pids': '128',
                              'env': worker.SAFE_ENV, 'socket': False, 'devices': ['lo'],
                              'routes': []}).encode()
        elif script == PRIVATE_INIT:
            yield PRIVATE_INIT.encode()
        elif script == PRIVATE_GRADE:
            if self.grade == 'timeout':
                self.container.stopped.wait(2)
            elif self.grade == 'exception':
                raise RuntimeError(PRIVATE_GRADE)
            elif self.grade == 'output-limit':
                yield b'x' * (self.config['max_output_bytes'] + 1)
            yield PRIVATE_GRADE.encode()
        elif script == 'output-limit':
            yield b'x' * (self.config['max_output_bytes'] + 1)
        elif script == 'action-timeout':
            self.container.stopped.wait(2)
        else:
            yield ('public observation: ' + script).encode()

    def exec_inspect(self, execution_id):
        command = self.commands[int(execution_id)]
        script = command[-1]
        code = 0
        if script == PRIVATE_INIT and self.reset_fails:
            code = 1
        if script == PRIVATE_GRADE:
            code = {'incorrect': 1, 'oom': 137, 'unknown-exit': -1}.get(self.grade, 0)
        return {'ExitCode': code}

    def close(self):
        self.closed = True


def configuration(tmp_path):
    source = tmp_path / 'source'
    source_file = source / 'src/tasks/instance/os_interaction/task.py'
    source_file.parent.mkdir(parents=True)
    source_file.write_text('# synthetic import locator only\n')
    data_path = tmp_path / 'synthetic.json'
    data_path.write_text(json.dumps({'fixture': {
        'instruction': PUBLIC_INSTRUCTION,
        'initialization_command_item': {'command_name': 'bash', 'script': PRIVATE_INIT},
        'evaluation_info': {'evaluation_command_item': {'command_name': 'bash', 'script': PRIVATE_GRADE}},
    }}))
    prompt = tmp_path / 'synthetic-prompts.json'
    prompt.write_text('[]')
    return {
        'environment': 'os_interaction', 'source': str(source), 'data_file': str(data_path),
        'data_sha256': worker.digest_bytes(data_path.read_bytes()), 'prompt_path': str(prompt),
        'image_id': 'sha256:' + 'a' * 64, 'sample_index': 'fixture',
        'public_instruction_sha256': worker.instruction_digest(PUBLIC_INSTRUCTION),
        'max_round': 2, 'command_timeout': 0.03, 'task_wall_seconds': 20,
        'max_output_bytes': 2048, 'run_id': 'mock-only',
    }


def install_native_mocks(monkeypatch, config):
    source = Path(config['source']) / 'src'
    monkeypatch.syspath_prepend(str(source.parent))
    modules = {}
    role = SimpleNamespace(USER='user', AGENT='agent')
    statuses = SimpleNamespace(TASK_LIMIT_REACHED='task_limit_reached',
                               TASK_ENVIRONMENT_ERROR='task_environment_error')
    types = SimpleNamespace(__file__=str(source / 'typings/__init__.py'), Role=role,
                            TaskName=SimpleNamespace(OS_INTERACTION='os_interaction'),
                            SampleStatus=statuses, Session=Session,
                            SessionEvaluationOutcome=SimpleNamespace(UNKNOWN='unknown'))

    class NativeContainer:
        def execute_independent(self, command):
            return self._execute_with_timeout(['bash', '-c', command.script])

    native_module = SimpleNamespace(__file__=str(source / 'tasks/instance/os_interaction/task.py'),
                                    OSInteractionContainer=NativeContainer)

    class Task:
        def __init__(self, task_name, factory, data_path, max_round, command_execution_timeout):
            self.entry = json.loads(Path(data_path).read_text())['fixture']
            self.timeout = command_execution_timeout
            self.max_round = max_round
            self.current_round = 0
            self.container = None
            self.complete_calls = 0

        def _get_default_task_output(self):
            return {'answer': None}

        def reset(self, session):
            self.container = native_module.OSInteractionContainer(self.timeout)
            result = self.container.execute_independent(SimpleNamespace(script=PRIVATE_INIT))
            if result.exit_code != 0:
                print(PRIVATE_INIT)
                print(PRIVATE_INIT, file=sys.stderr)
                session.finish_reason = PRIVATE_INIT
                session.sample_status = 'task_environment_error'
                return
            session.sample_status = 'running'
            for item in [{'role': 'user', 'content': 'Native public task prompt'},
                         {'role': 'agent', 'content': 'OK.'},
                         {'role': 'user', 'content': self.entry['instruction']}]:
                session.chat_history.inject(item)

        def interact(self, session):
            self.current_round += 1
            text = session.chat_history.get_item_deep_copy(-1).content
            if text == 'Act: finish':
                session.sample_status = 'completed'
                session.task_output = {'answer': None}
                return
            try:
                result = self.container.execute_independent(SimpleNamespace(script=text))
                output = 'native timeout observation' if result.timeout_flag else result.output
                session.chat_history.inject({'role': 'user', 'content': output})
            except Exception:
                session.sample_status = 'task_environment_error'
                session.finish_reason = PRIVATE_INIT

        def complete(self, session):
            self.complete_calls += 1
            print(PRIVATE_GRADE)
            print(PRIVATE_GRADE, file=sys.stderr)
            result = self.container.execute_independent(SimpleNamespace(script=PRIVATE_GRADE))
            # Mirror the native comparison, including None => incorrect. The
            # worker must override that result after a hard resource failure.
            session.evaluation_record.outcome = 'correct' if result.exit_code == 0 else 'incorrect'
            session.evaluation_record.detail_dict = {'private': PRIVATE_GRADE}
            session.finish_reason = PRIVATE_GRADE
            self.container.terminate()
            self.container = None
            self.current_round = 0

        def release(self):
            if self.container is not None:
                self.container.terminate()

    native_module.OSInteraction = Task
    modules['src.tasks.instance.os_interaction.task'] = native_module
    modules['src.tasks.instance.os_interaction.container'] = SimpleNamespace(
        __file__=str(source / 'tasks/instance/os_interaction/container.py'),
        OSInteractionContainer=NativeContainer)
    modules['src.tasks.instance.os_interaction.utility'] = SimpleNamespace(
        __file__=str(source / 'tasks/instance/os_interaction/utility.py'),
        CommandExecutionResult=lambda **values: SimpleNamespace(**values))
    modules['src.factories.chat_history_item'] = SimpleNamespace(
        __file__=str(source / 'factories/chat_history_item/__init__.py'),
        ChatHistoryItemFactory=lambda path: object())
    modules['src.typings'] = types
    original_import = worker.importlib.import_module
    monkeypatch.setattr(worker.importlib, 'import_module',
                        lambda name: modules[name] if name in modules else original_import(name))
    return native_module, NativeContainer


def run_mock(tmp_path, monkeypatch, operations, *, grade='correct', reset_fails=False,
             unsafe=False, alter_config=None, runtime_factory=None, watchdog=None):
    config = configuration(tmp_path)
    if alter_config:
        alter_config(config)
    native_module, native_container = install_native_mocks(monkeypatch, config)
    client = DockerClient(config, grade=grade, reset_fails=reset_fails, unsafe=unsafe)
    manager = worker.ContainerManager(config, None, client=client, not_found=Missing)
    incoming = io.StringIO(''.join(json.dumps(value) + '\n' for value in operations))
    outgoing, errors = io.StringIO(), io.StringIO()
    out = tmp_path / 'trusted-out'
    kwargs = {'container_manager': manager}
    if runtime_factory:
        kwargs['runtime_factory'] = runtime_factory
    if watchdog:
        kwargs['watchdog'] = watchdog
    result = worker.serve(config, out, incoming, outgoing, errors, **kwargs)
    messages = [json.loads(line) for line in outgoing.getvalue().splitlines()]
    events_path = out / 'worker-events.jsonl'
    events = [json.loads(line) for line in events_path.read_text().splitlines()]
    all_artifacts = outgoing.getvalue() + errors.getvalue() + ''.join(
        path.read_text() for path in out.iterdir() if path.is_file())
    assert PRIVATE_INIT not in all_artifacts
    assert PRIVATE_GRADE not in all_artifacts
    assert native_module.OSInteractionContainer is native_container
    assert messages[-1]['cleanup']['ok'] is True
    assert not client.container or client.container.removed
    return SimpleNamespace(result=result, messages=messages, events=events, errors=errors.getvalue(),
                           client=client, manager=manager, config=config, out=out)


@pytest.mark.parametrize('outcome', ['correct', 'incorrect'])
def test_public_history_and_native_grade_are_the_only_actor_fields(tmp_path, monkeypatch, outcome):
    result = run_mock(tmp_path, monkeypatch,
                      [{'op': 'act', 'text': 'inspect fixture'}, {'op': 'act', 'text': 'Act: finish'},
                       {'op': 'grade'}], grade=outcome)
    assert result.result == 0
    assert result.errors == ''
    ready, action, finished, graded = result.messages
    assert ready['kind'] == 'ready' and ready['status'] == 'running'
    assert ready['messages'] == [
        {'role': 'user', 'content': 'Native public task prompt'},
        {'role': 'assistant', 'content': 'OK.'},
        {'role': 'user', 'content': PUBLIC_INSTRUCTION},
    ]
    assert action['messages'][-1]['content'] == 'public observation: inspect fixture'
    assert action['messages'][-2] == {'role': 'assistant', 'content': 'inspect fixture'}
    assert finished['status'] == 'completed'
    assert graded['kind'] == 'grade' and graded['outcome'] == outcome and graded['rounds'] == 2
    assert set(graded).isdisjoint({'messages', 'finish_reason', 'task_output', 'detail_dict'})
    for event in result.events:
        if event['phase'] != 'action':
            assert set(event) == {'phase', 'command_sha256', 'exit_code', 'elapsed_seconds',
                                  'timeout_flag', 'output_limit_flag'}
    assert result.client.creates == result.client.kills == result.client.removes == 1
    assert result.client.closed
    assert (result.out / 'worker-events.jsonl').stat().st_mode & 0o777 == 0o600
    assert (result.out / 'cleanup.json').stat().st_mode & 0o777 == 0o600


def test_initialization_canary_failure_is_sanitized_and_cleaned(tmp_path, monkeypatch):
    result = run_mock(tmp_path, monkeypatch, [], reset_fails=True)
    assert result.result == 1
    assert result.messages[0]['kind'] == 'error'
    assert result.messages[0]['phase'] == 'reset'
    assert result.messages[0]['error_type'] == 'NativeResetError'
    assert result.errors == 'NativeResetError\n'
    assert not any(event['phase'] == 'grade' for event in result.events)


@pytest.mark.parametrize('grade', ['timeout', 'exception', 'oom', 'unknown-exit', 'output-limit'])
def test_scorer_failure_never_becomes_incorrect(tmp_path, monkeypatch, grade):
    result = run_mock(tmp_path, monkeypatch,
                      [{'op': 'act', 'text': 'Act: finish'}, {'op': 'grade'}], grade=grade)
    assert result.result == 0
    assert result.messages[-1]['kind'] == 'grade'
    assert result.messages[-1]['outcome'] == 'unknown'
    assert result.messages[-1]['status'] == 'task_environment_error'
    assert len([event for event in result.events if event['phase'] == 'grade']) == 1


@pytest.mark.parametrize('text,reason', [('output-limit', 'output_limit'),
                                        ('action-timeout', 'command_timeout')])
def test_actor_resource_failure_kills_container_and_skips_native_scoring(tmp_path, monkeypatch, text, reason):
    result = run_mock(tmp_path, monkeypatch,
                      [{'op': 'act', 'text': text}, {'op': 'grade'}])
    assert result.result == 0
    assert result.messages[-2]['status'] == 'task_environment_error'
    assert result.messages[-2]['resource_limit'] == reason
    assert result.messages[-1]['outcome'] == 'unknown'
    assert not any(event['phase'] == 'grade' for event in result.events)
    assert result.client.kills == result.client.removes == 1
    assert result.messages[-1]['cleanup']['exec_workers_remaining'] == 0


def test_last_allowed_bash_can_limit_and_grade_without_extra_model_action(tmp_path, monkeypatch):
    result = run_mock(tmp_path, monkeypatch, [
        {'op': 'act', 'text': 'first'}, {'op': 'act', 'text': 'last allowed bash'},
        {'op': 'limit'}, {'op': 'grade'},
    ])
    assert result.result == 0
    assert result.messages[-3]['status'] == 'running'
    assert result.messages[-2]['status'] == 'task_limit_reached'
    assert result.messages[-1]['outcome'] == 'correct'
    assert result.messages[-1]['rounds'] == 2
    actions = [event for event in result.events if event['phase'] == 'action']
    assert len(actions) == 2
    assert all(event['command'][-1] != 'Act: finish' for event in actions)


@pytest.mark.parametrize('commands,reason', [([], 'eof'), ([{'op': 'abort'}], 'requested')])
def test_eof_and_abort_always_cleanup_without_grade(tmp_path, monkeypatch, commands, reason):
    result = run_mock(tmp_path, monkeypatch, commands)
    assert result.result == 0
    assert result.messages[-1]['kind'] == 'aborted'
    assert result.messages[-1]['reason'] == reason
    assert not any(event['phase'] == 'grade' for event in result.events)


@pytest.mark.parametrize('commands', [
    [{'op': 'grade'}], [{'op': 'act', 'text': 'Act: finish'}, {'op': 'limit'}],
    [{'op': 'act', 'text': 'Act: finish'}, {'op': 'act', 'text': 'extra'}],
    [{'op': 'act', 'text': 'x', 'role': 'system'}], [{'op': 'unknown'}],
])
def test_invalid_protocol_is_sanitized_and_cleaned(tmp_path, monkeypatch, commands):
    result = run_mock(tmp_path, monkeypatch, commands)
    assert result.result == 1
    assert result.messages[-1]['kind'] == 'error'
    assert result.messages[-1]['error_type'] == 'ProtocolError'
    assert result.errors == 'ProtocolError\n'


@pytest.mark.parametrize('field', ['data_sha256', 'public_instruction_sha256'])
def test_integrity_failure_never_creates_environment(tmp_path, monkeypatch, field):
    result = run_mock(tmp_path, monkeypatch, [], alter_config=lambda config: config.update({field: 'b' * 64}))
    assert result.result == 1
    assert result.messages[-1]['error_type'] == 'IntegrityError'
    assert result.client.creates == 0


def test_unsafe_container_is_destroyed_before_start(tmp_path, monkeypatch):
    result = run_mock(tmp_path, monkeypatch, [], unsafe=True)
    assert result.result == 1
    assert result.messages[-1]['error_type'] == 'IsolationError'
    assert result.client.kills == 0
    assert result.client.removes == 1


def test_container_contract_has_no_mounts_network_credentials_or_privilege(tmp_path, monkeypatch):
    result = run_mock(tmp_path, monkeypatch, [{'op': 'abort'}])
    values = result.client.create_kwargs
    assert values['network_mode'] == 'none' and values['privileged'] is False
    assert values['mem_limit'] == values['memswap_limit'] == 536870912
    assert values['nano_cpus'] == 500000000 and values['pids_limit'] == 128
    assert values['user'] == 'root' and values['working_dir'] == '/'
    assert values['security_opt'] == ['no-new-privileges:true']
    assert values['environment'] == worker.SAFE_ENV
    assert values['labels'][worker.RUN_LABEL] == 'mock-only'
    assert set(values).isdisjoint({'mounts', 'volumes', 'devices', 'ports'})


def test_adapter_preserves_native_independent_dispatch():
    class Native:
        def execute_independent(self, value):
            return value

    adapted = worker.container_adapter(Native, object, None)
    assert adapted.execute_independent is Native.execute_independent


class RecordingWatchdog:
    def __init__(self):
        self.arms = []
        self.expired = False

    def arm(self, seconds):
        self.expired = False
        self.arms.append(seconds)

    def cancel(self):
        self.arms.append('cancel')


@pytest.mark.parametrize('phase', ['action', 'grade'])
def test_phase_deadline_is_unknown_and_uses_separate_finalization_limits(tmp_path, monkeypatch, phase):
    watchdog = RecordingWatchdog()

    def factory(config, events, containers):
        runtime = worker.NativeRuntime(config, events, containers)

        def deadline(*args):
            raise worker.StageDeadline()

        setattr(runtime, 'act' if phase == 'action' else 'grade', deadline)
        return runtime

    operations = ([{'op': 'act', 'text': 'deadline'}] if phase == 'action'
                  else [{'op': 'act', 'text': 'Act: finish'}])
    result = run_mock(tmp_path, monkeypatch, operations + [{'op': 'grade'}],
                      runtime_factory=factory, watchdog=watchdog)
    assert result.result == 0
    assert result.messages[-1]['kind'] == 'grade'
    assert result.messages[-1]['outcome'] == 'unknown'
    assert result.messages[-1]['resource_limit'] == ('task_wall_timeout' if phase == 'action' else 'grade_wall_timeout')
    assert watchdog.arms[0] == result.config['task_wall_seconds']
    assert worker.GRADE_WALL_SECONDS in watchdog.arms
    assert worker.CLEANUP_WALL_SECONDS in watchdog.arms
    assert not any(event['phase'] == 'grade' for event in result.events)


def test_interrupted_actor_cleans_up_and_exposes_only_exception_type(tmp_path, monkeypatch):
    def factory(config, events, containers):
        runtime = worker.NativeRuntime(config, events, containers)

        def interrupted(text):
            raise worker.WorkerInterrupted(PRIVATE_GRADE)

        runtime.act = interrupted
        return runtime

    result = run_mock(tmp_path, monkeypatch, [{'op': 'act', 'text': 'interrupt'}], runtime_factory=factory)
    assert result.result == 1
    assert result.messages[-1]['kind'] == 'error'
    assert result.messages[-1]['error_type'] == 'WorkerInterrupted'
    assert result.errors == 'WorkerInterrupted\n'


def test_native_bare_except_cannot_hide_grade_wall_expiration(tmp_path, monkeypatch):
    watchdog = RecordingWatchdog()

    def factory(config, events, containers):
        runtime = worker.NativeRuntime(config, events, containers)
        original_grade = runtime.grade

        def grade():
            outcome = original_grade()
            # Native _complete has a bare except around container.terminate().
            # Preserve expiry even when such a handler swallows the signal.
            watchdog.expired = True
            return outcome

        runtime.grade = grade
        return runtime

    result = run_mock(tmp_path, monkeypatch,
                      [{'op': 'act', 'text': 'Act: finish'}, {'op': 'grade'}],
                      runtime_factory=factory, watchdog=watchdog)
    assert result.result == 0
    assert result.messages[-1]['outcome'] == 'unknown'
    assert result.messages[-1]['resource_limit'] == 'grade_wall_timeout'


@pytest.mark.parametrize('change', [
    {'environment': 'other'}, {'source': 'relative'}, {'image_id': 'latest'},
    {'max_round': True}, {'command_timeout': float('nan')}, {'task_wall_seconds': -1},
    {'sample_index': 1}, {'run_id': 'unsafe/name'}, {'max_output_bytes': 0},
    {'provider': {'api_key': 'unwanted'}},
])
def test_configuration_rejects_ambiguous_or_untrusted_fields(tmp_path, change):
    config = configuration(tmp_path)
    config.update(change)
    with pytest.raises(worker.ConfigurationError):
        worker.validate_config(config)


def test_output_limit_is_explicit_and_has_frozen_default(tmp_path):
    config = configuration(tmp_path)
    del config['max_output_bytes']
    assert worker.validate_config(config)['max_output_bytes'] == 4_000_000


def test_instruction_hash_matches_whitespace_normalized_selection():
    assert worker.instruction_digest('  Write\n the\t synthetic  file. ') == worker.instruction_digest(PUBLIC_INSTRUCTION)


@pytest.mark.parametrize('line', ['{}', '[]\n', '{invalid}\n', '{"op":"grade","extra":1}\n',
                                '{"op":"act","text":4}\n'])
def test_bad_jsonl_is_rejected(line):
    with pytest.raises(worker.ProtocolError):
        worker.parse_command(line)


def test_worker_environment_has_no_provider_credentials(monkeypatch):
    environment = {'PATH': '/bin', 'HOME': '/tmp', 'OPENAI_API_KEY': 'canary',
                   'ANTHROPIC_AUTH_TOKEN': 'canary', 'AWS_SECRET_ACCESS_KEY': 'canary',
                   'HTTPS_PROXY': 'canary', 'DOCKER_HOST': 'unix:///var/run/docker.sock'}
    monkeypatch.setattr(worker.os, 'environ', environment)
    worker.sanitize_worker_environment()
    assert environment == {'PATH': '/bin', 'HOME': '/tmp', 'DOCKER_HOST': 'unix:///var/run/docker.sock'}


def test_cli_silences_python_logging_and_raw_native_descriptors(tmp_path):
    config = tmp_path / 'config.json'
    config.write_text('{}')
    code = '''
import json,os,sys
from scripts import os_interaction_worker as worker
def fake(config,out,incoming,outgoing,errors,**kwargs):
    print("PRIVATE_PYTHON_OUTPUT")
    print("PRIVATE_PYTHON_ERROR",file=sys.stderr)
    os.write(1,b"PRIVATE_NATIVE_STDOUT\\n")
    os.write(2,b"PRIVATE_NATIVE_STDERR\\n")
    outgoing.write(json.dumps({"kind":"aborted"})+"\\n")
    return 0
worker.serve=fake
raise SystemExit(worker.main(sys.argv[1:]))
'''
    result = subprocess.run([sys.executable, '-c', code, '--config', str(config), '--out', str(tmp_path / 'out')],
                            capture_output=True, text=True, check=False,
                            cwd=Path(__file__).resolve().parents[1], timeout=10)
    assert result.returncode == 0
    assert result.stderr == ''
    assert json.loads(result.stdout) == {'kind': 'aborted'}


def test_import_needs_no_optional_native_or_docker_dependencies():
    code = 'import sys;from scripts import os_interaction_worker;assert "docker" not in sys.modules;assert "src" not in sys.modules'
    result = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True,
                            cwd=Path(__file__).resolve().parents[1], check=False, timeout=10)
    assert result.returncode == 0, result.stderr
