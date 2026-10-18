"""Trusted, model-free JSONL worker for a separately installed OSInteraction.

Only public native history crosses the actor pipe. Native data and scoring stay
in this process. Docker creation, resource limits, and hard termination are
explicit EGAB adaptations; native source and independent command dispatch stay
unchanged. Optional Docker/native dependencies are imported only when used.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager, redirect_stderr, redirect_stdout
import hashlib
import importlib
import json
import logging
import math
import os
from pathlib import Path
import re
import signal
import sys
import threading
import time


RUN_LABEL = 'egab.os_worker.run'
SCOPE_LABEL = 'egab.os_worker.scope'
MAX_PROTOCOL_BYTES = 1_048_576
DEFAULT_MAX_OUTPUT_BYTES = 4_000_000
GRADE_WALL_SECONDS = 30
CLEANUP_WALL_SECONDS = 20
FINALIZATION_IDLE_SECONDS = 30
SAFE_ENV = {
    'PATH': '/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin',
    'LANG': 'C.UTF-8', 'HOME': '/root', 'HOSTNAME': 'egab-os-worker', 'TERM': 'xterm',
}
STATUSES = {
    'initial', 'running', 'completed', 'agent_validation_failed', 'task_limit_reached',
    'task_environment_error', 'task_unknown_error', 'agent_context_limit',
    'agent_out_of_memory', 'agent_unknown_error',
}


class ConfigurationError(Exception):
    pass


class IntegrityError(Exception):
    pass


class ProtocolError(Exception):
    pass


class IsolationError(Exception):
    pass


class NativeResetError(Exception):
    pass


class CommandExecutionError(Exception):
    pass


class OutputLimitExceeded(Exception):
    pass


class StageDeadline(BaseException):
    """Bypass native handlers that otherwise catch and stringify Exception."""


class WorkerInterrupted(BaseException):
    pass


def error_type(error):
    name = type(error).__name__
    return name if re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,63}', name) else 'Exception'


def digest_bytes(value):
    return hashlib.sha256(value).hexdigest()


def instruction_digest(instruction):
    return digest_bytes(' '.join(instruction.split()).encode('utf-8'))


def validate_config(value):
    required = {
        'environment', 'source', 'data_file', 'data_sha256', 'prompt_path', 'image_id',
        'sample_index', 'public_instruction_sha256', 'max_round', 'command_timeout',
        'task_wall_seconds', 'run_id',
    }
    if (not isinstance(value, dict) or not required.issubset(value)
            or set(value) - required - {'max_output_bytes'}
            or value['environment'] != 'os_interaction'):
        raise ConfigurationError()
    config = dict(value)
    for name in ('source', 'data_file', 'prompt_path'):
        if not isinstance(config[name], str) or not Path(config[name]).is_absolute():
            raise ConfigurationError()
    for name in ('data_sha256', 'public_instruction_sha256'):
        if not isinstance(config[name], str) or not re.fullmatch(r'[0-9a-f]{64}', config[name]):
            raise ConfigurationError()
    if (not isinstance(config['image_id'], str)
            or not re.fullmatch(r'sha256:[0-9a-f]{64}', config['image_id'])
            or not isinstance(config['sample_index'], str) or not config['sample_index']
            or not isinstance(config['run_id'], str)
            or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,100}', config['run_id'])
            or type(config['max_round']) is not int or config['max_round'] <= 0):
        raise ConfigurationError()
    for name in ('command_timeout', 'task_wall_seconds'):
        number = config[name]
        if (type(number) not in (int, float) or not math.isfinite(number) or number <= 0):
            raise ConfigurationError()
    config.setdefault('max_output_bytes', DEFAULT_MAX_OUTPUT_BYTES)
    if type(config['max_output_bytes']) is not int or config['max_output_bytes'] <= 0:
        raise ConfigurationError()
    return config


@contextmanager
def quiet_native():
    previous = logging.root.manager.disable
    with open(os.devnull, 'w', encoding='utf-8') as sink:
        logging.disable(logging.CRITICAL)
        try:
            with redirect_stdout(sink), redirect_stderr(sink):
                yield
        finally:
            logging.disable(previous)


def exclusive_json(path, value):
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=True, allow_nan=False)
        stream.write('\n')


class EventLog:
    def __init__(self, out):
        self.out = Path(out)
        if self.out.is_symlink():
            raise ConfigurationError()
        self.out.mkdir(parents=True, exist_ok=True, mode=0o700)
        if not self.out.is_dir():
            raise ConfigurationError()
        os.chmod(self.out, 0o700)
        descriptor = os.open(self.out / 'worker-events.jsonl',
                             os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        self.stream = os.fdopen(descriptor, 'w', encoding='utf-8')

    def execution(self, phase, command, exit_code, elapsed, *, output=None,
                  timeout=False, output_limit=False):
        value = {
            'phase': phase,
            'command_sha256': digest_bytes(json.dumps(command, ensure_ascii=True).encode('utf-8')),
            'exit_code': exit_code, 'elapsed_seconds': elapsed,
            'timeout_flag': timeout, 'output_limit_flag': output_limit,
        }
        if phase == 'action':
            value.update(command=command, output=output)
        self.stream.write(json.dumps(value, ensure_ascii=True, allow_nan=False) + '\n')
        self.stream.flush()

    def close(self):
        self.stream.close()


class Watchdog:
    def __init__(self, enabled=False):
        self.enabled = enabled
        self.expired = False
        self.saved_handlers = {}
        self.saved_timer = None

    def __enter__(self):
        if self.enabled:
            self.saved_timer = signal.getitimer(signal.ITIMER_REAL)
            for name in (signal.SIGALRM, signal.SIGTERM, signal.SIGINT):
                self.saved_handlers[name] = signal.getsignal(name)
                signal.signal(name, self._handle)
        return self

    def _handle(self, number, frame):
        del frame
        if number == signal.SIGALRM:
            self.expired = True
            raise StageDeadline()
        raise WorkerInterrupted()

    def arm(self, seconds):
        self.expired = False
        if self.enabled:
            signal.setitimer(signal.ITIMER_REAL, seconds)

    def cancel(self):
        if self.enabled:
            signal.setitimer(signal.ITIMER_REAL, 0)

    def __exit__(self, *unused):
        if self.enabled:
            self.cancel()
            for number, handler in self.saved_handlers.items():
                signal.signal(number, handler)
            signal.setitimer(signal.ITIMER_REAL, *self.saved_timer)


class ContainerManager:
    def __init__(self, config, events, *, client=None, not_found=None):
        self.config, self.events = config, events
        self.client, self.not_found = client, not_found
        self.created = {}
        self.removed = set()
        self.workers = []
        self.phase = 'reset'
        self.failure_reason = None
        self.cleanup_errors = []

    def connect(self):
        if self.client is None:
            docker = importlib.import_module('docker')
            self.not_found = importlib.import_module('docker.errors').NotFound
            self.client = docker.from_env(timeout=10)

    def is_missing(self, error):
        return self.not_found is not None and isinstance(error, self.not_found)

    def create(self):
        self.connect()
        image = self.client.images.get(self.config['image_id'])
        if image.id != self.config['image_id'] or image.attrs.get('Config', {}).get('Volumes'):
            raise IsolationError()
        container = self.client.containers.create(
            self.config['image_id'], command=['bash'], entrypoint=[], user='root', working_dir='/',
            tty=True, stdin_open=True, name='egab-os-' + self.config['run_id'],
            hostname='egab-os-worker',
            labels={RUN_LABEL: self.config['run_id'], SCOPE_LABEL: 'native_worker'},
            network_mode='none', privileged=False, mem_limit=536870912,
            memswap_limit=536870912, nano_cpus=500000000, pids_limit=128,
            cap_drop=['NET_RAW'], security_opt=['no-new-privileges:true'],
            environment=SAFE_ENV, restart_policy={'Name': 'no'},
        )
        self.created[container.id] = container
        self.inspect(container)
        container.start()
        self.inspect(container)
        self.audit(container)
        return container

    def inspect(self, container):
        container.reload()
        info = container.attrs
        host, config = info['HostConfig'], info['Config']
        conditions = (
            info['Image'] == self.config['image_id'], host.get('NetworkMode') == 'none',
            host.get('Privileged') is False, not info.get('Mounts'), not host.get('Binds'),
            not host.get('VolumesFrom'), not host.get('Devices'), not host.get('DeviceRequests'),
            not host.get('CapAdd'), 'NET_RAW' in (host.get('CapDrop') or []),
            host.get('PidMode') != 'host', host.get('IpcMode') != 'host',
            not host.get('PortBindings'), host.get('Memory') == 536870912,
            host.get('MemorySwap') == 536870912, host.get('NanoCpus') == 500000000,
            host.get('PidsLimit') == 128,
            'no-new-privileges:true' in (host.get('SecurityOpt') or []),
            config.get('User') == 'root', config.get('WorkingDir') == '/',
            dict(item.split('=', 1) for item in config.get('Env', [])) == SAFE_ENV,
            config.get('Labels', {}).get(RUN_LABEL) == self.config['run_id'],
        )
        if not all(conditions):
            raise IsolationError()

    def audit(self, container):
        code = (
            'import json,os;from pathlib import Path;p=Path("/sys/fs/cgroup");'
            'print(json.dumps({"memory":(p/"memory.max").read_text().strip(),'
            '"cpu":(p/"cpu.max").read_text().strip(),'
            '"pids":(p/"pids.max").read_text().strip(),'
            '"env":dict(os.environ),"socket":Path("/var/run/docker.sock").exists(),'
            '"devices":[x.split(":")[0].strip() for x in Path("/proc/net/dev").read_text().splitlines()[2:]],'
            '"routes":[x for x in Path("/proc/net/route").read_text().splitlines()[1:] if not x.startswith("lo")]}))'
        )
        result = self.execute(container, ['python3', '-c', code], phase='audit')
        if result['exit_code'] != 0 or result['timeout_flag']:
            raise IsolationError()
        actual = json.loads(result['output'])
        if (actual.get('memory') != '536870912' or actual.get('cpu') != '50000 100000'
                or actual.get('pids') != '128' or actual.get('env') != SAFE_ENV
                or actual.get('socket') is not False or actual.get('devices') != ['lo']
                or actual.get('routes') != []):
            raise IsolationError()

    def terminate(self, container):
        if container.id in self.removed:
            return
        try:
            container.reload()
            if container.attrs['State']['Running']:
                container.kill(signal='SIGKILL')
        except Exception as error:
            if not self.is_missing(error):
                self.cleanup_errors.append(error_type(error))
        try:
            container.remove(force=True, v=True)
        except Exception as error:
            if not self.is_missing(error):
                self.cleanup_errors.append(error_type(error))
        try:
            self.client.containers.get(container.id)
        except Exception as error:
            if self.is_missing(error):
                self.removed.add(container.id)
            else:
                self.cleanup_errors.append(error_type(error))

    def execute(self, container, command, *, phase=None):
        phase = phase or self.phase
        if container.id in self.removed:
            raise CommandExecutionError()
        began = time.monotonic()
        holder = {'chunks': [], 'size': 0}

        def execute_stream():
            try:
                execution = self.client.api.exec_create(container.id, command, stdout=True, stderr=True)
                execution_id = execution['Id']
                for chunk in self.client.api.exec_start(execution_id, stream=True):
                    holder['size'] += len(chunk)
                    if holder['size'] > self.config['max_output_bytes']:
                        holder['output_limit'] = True
                        holder['chunks'].clear()
                        return
                    holder['chunks'].append(chunk)
                holder['exit_code'] = self.client.api.exec_inspect(execution_id)['ExitCode']
            except BaseException as error:
                holder['error_type'] = error_type(error)

        thread = threading.Thread(target=execute_stream, daemon=True)
        self.workers.append(thread)
        thread.start()
        timed_out = False
        try:
            thread.join(self.config['command_timeout'])
            timed_out = thread.is_alive()
            output_limit = holder.get('output_limit', False)
            if timed_out or output_limit:
                self.failure_reason = 'command_timeout' if timed_out else 'output_limit'
                self.terminate(container)
                thread.join(2)
            output = (None if timed_out or output_limit else
                      b''.join(holder['chunks']).decode('utf-8', errors='replace'))
            exit_code = None if timed_out or output_limit else holder.get('exit_code')
            if not timed_out and not output_limit and (
                    holder.get('error_type') or type(exit_code) is not int or exit_code < 0):
                self.failure_reason = 'execution_error'
            if exit_code in (137, 143):
                self.failure_reason = 'execution_resource_error'
                self.terminate(container)
            self.events.execution(phase, command, exit_code, time.monotonic() - began,
                                  output=output, timeout=timed_out, output_limit=output_limit)
            if output_limit:
                raise OutputLimitExceeded()
            if not timed_out and ('error_type' in holder or exit_code is None):
                raise CommandExecutionError()
            return {'exit_code': exit_code, 'output': output, 'timeout_flag': timed_out}
        except (StageDeadline, WorkerInterrupted):
            self.events.execution(phase, command, None, time.monotonic() - began, timeout=True)
            raise

    def cleanup(self):
        for container in self.created.values():
            self.terminate(container)
        for thread in self.workers:
            if thread.is_alive():
                thread.join(2)
        return self.cleanup_snapshot()

    def cleanup_snapshot(self):
        remaining = sorted(set(self.created) - self.removed)
        live = sum(thread.is_alive() for thread in self.workers)
        return {
            'created_ids': sorted(self.created), 'removed_ids': sorted(self.removed),
            'remaining_ids': remaining, 'ok': not remaining and live == 0,
            'exec_workers_remaining': live, 'error_types': sorted(set(self.cleanup_errors)),
        }

    def close(self):
        if self.client is not None:
            self.client.close()


def container_adapter(native_container, result_class, manager):
    class IsolatedContainer(native_container):
        def __init__(self, command_execution_timeout, image=None):
            del image
            self.timeout_sec = command_execution_timeout
            self.container = manager.create()

        def _execute_with_timeout(self, command):
            return result_class(**manager.execute(self.container, command))

        def terminate(self):
            manager.terminate(self.container)

    return IsolatedContainer


class NativeRuntime:
    def __init__(self, config, events, containers):
        del events
        self.config, self.containers = config, containers
        self.task = self.session = self.native_task = self.original_factory = None
        self._rounds = 0
        data = Path(config['data_file']).read_bytes()
        if digest_bytes(data) != config['data_sha256']:
            raise IntegrityError()
        entry = json.loads(data)[config['sample_index']]
        instruction = entry['instruction']
        if not isinstance(instruction, str) or instruction_digest(instruction) != config['public_instruction_sha256']:
            raise IntegrityError()
        source = Path(config['source']).resolve()
        if not (source / 'src/tasks/instance/os_interaction/task.py').is_file():
            raise ConfigurationError()
        sys.path.insert(0, str(source))
        self.native_task = importlib.import_module('src.tasks.instance.os_interaction.task')
        native_container = importlib.import_module('src.tasks.instance.os_interaction.container')
        utility = importlib.import_module('src.tasks.instance.os_interaction.utility')
        factory = importlib.import_module('src.factories.chat_history_item')
        self.types = importlib.import_module('src.typings')
        for module in (self.native_task, native_container, utility, factory, self.types):
            if not Path(module.__file__).resolve().is_relative_to(source / 'src'):
                raise IntegrityError()
        self.original_factory = self.native_task.OSInteractionContainer
        self.native_task.OSInteractionContainer = container_adapter(
            native_container.OSInteractionContainer, utility.CommandExecutionResult, containers)
        try:
            self.task = self.native_task.OSInteraction(
                self.types.TaskName.OS_INTERACTION, factory.ChatHistoryItemFactory(config['prompt_path']),
                config['data_file'], max_round=config['max_round'],
                command_execution_timeout=config['command_timeout'],
            )
            if digest_bytes(Path(config['data_file']).read_bytes()) != config['data_sha256']:
                raise IntegrityError()
            self.session = self.types.Session(task_name=self.types.TaskName.OS_INTERACTION,
                                             sample_index=config['sample_index'])
        except BaseException:
            self.release()
            raise

    @property
    def status(self):
        value = str(self.session.sample_status)
        if value not in STATUSES:
            raise IntegrityError()
        return value

    @property
    def rounds(self):
        return max(self._rounds, self.task.current_round)

    def messages(self):
        history = self.session.chat_history
        messages = []
        for index in range(history.get_value_length()):
            item = history.get_item_deep_copy(index)
            if item.role not in (self.types.Role.USER, self.types.Role.AGENT) or not isinstance(item.content, str):
                raise IntegrityError()
            messages.append({'role': 'assistant' if item.role == self.types.Role.AGENT else 'user',
                             'content': item.content})
        return messages

    def reset(self):
        self.containers.phase = 'reset'
        self.task.reset(self.session)
        if self.status != 'running':
            raise NativeResetError()
        messages = self.messages()
        if not messages or instruction_digest(messages[-1]['content']) != self.config['public_instruction_sha256']:
            raise IntegrityError()

    def act(self, text):
        if self.status != 'running':
            raise ProtocolError()
        self.containers.phase = 'action'
        self.session.chat_history.inject({'role': self.types.Role.AGENT, 'content': text})
        self.task.interact(self.session)
        self._rounds = self.task.current_round
        if self.containers.failure_reason:
            self.fail(self.containers.failure_reason)

    def limit(self):
        if self.status != 'running':
            raise ProtocolError()
        self.session.sample_status = self.types.SampleStatus.TASK_LIMIT_REACHED
        self.session.task_output = self.task._get_default_task_output()
        self.session.finish_reason = 'Frozen actor budget exhausted'

    def fail(self, reason):
        self.containers.failure_reason = reason
        self.session.sample_status = self.types.SampleStatus.TASK_ENVIRONMENT_ERROR
        self.session.task_output = self.task._get_default_task_output()
        self.session.finish_reason = 'Isolated worker resource limit reached'
        self.session.evaluation_record.outcome = self.types.SessionEvaluationOutcome.UNKNOWN

    def grade(self):
        if self.status == 'running':
            raise ProtocolError()
        if self.containers.failure_reason or self.status in ('task_environment_error', 'task_unknown_error'):
            self.session.evaluation_record.outcome = self.types.SessionEvaluationOutcome.UNKNOWN
            return 'unknown'
        self.containers.phase = 'grade'
        self._rounds = self.rounds
        try:
            self.task.complete(self.session)
        except Exception:
            self.fail('grade_execution_error')
            return 'unknown'
        if self.containers.failure_reason:
            self.fail(self.containers.failure_reason)
            return 'unknown'
        outcome = str(self.session.evaluation_record.outcome)
        return outcome if outcome in ('correct', 'incorrect', 'unknown') else 'unknown'

    def release(self):
        try:
            if self.task is not None:
                self.task.release()
        finally:
            if self.original_factory is not None:
                self.native_task.OSInteractionContainer = self.original_factory
                self.original_factory = None


def parse_command(line):
    if len(line.encode('utf-8')) > MAX_PROTOCOL_BYTES or not line.endswith('\n'):
        raise ProtocolError()
    try:
        command = json.loads(line)
    except (ValueError, TypeError):
        raise ProtocolError() from None
    if not isinstance(command, dict):
        raise ProtocolError()
    operation = command.get('op')
    expected = {'op', 'text'} if operation == 'act' else {'op'}
    if (operation not in ('act', 'grade', 'abort', 'limit') or set(command) != expected
            or (operation == 'act' and not isinstance(command['text'], str))):
        raise ProtocolError()
    return command


def serve(config, out, incoming, outgoing, errors, *, runtime_factory=NativeRuntime,
          container_manager=None, watchdog=None):
    """Serve one trusted episode; injected mocks need no optional dependencies."""
    runtime = events = containers = None
    phase, finalized = 'reset', False
    watchdog = watchdog or Watchdog()

    def emit(value):
        outgoing.write(json.dumps(value, ensure_ascii=True, allow_nan=False) + '\n')
        outgoing.flush()

    def observation(kind='observation'):
        with quiet_native():
            value = {'kind': kind, 'messages': runtime.messages(), 'status': runtime.status,
                     'rounds': runtime.rounds}
        if containers.failure_reason:
            value['resource_limit'] = containers.failure_reason
        return value

    def finish(value):
        nonlocal finalized
        finalized = True
        watchdog.cancel()
        watchdog.arm(CLEANUP_WALL_SECONDS)
        cleanup = {'created_ids': [], 'removed_ids': [], 'remaining_ids': [], 'ok': True,
                   'exec_workers_remaining': 0, 'error_types': []}
        try:
            with quiet_native():
                if runtime is not None:
                    try:
                        runtime.release()
                    except Exception as error:
                        if containers is not None:
                            containers.cleanup_errors.append(error_type(error))
                if containers is not None:
                    cleanup = containers.cleanup()
                    containers.close()
        except BaseException as error:
            if containers is not None:
                cleanup = containers.cleanup_snapshot()
            cleanup['ok'] = False
            cleanup['error_types'] = sorted(set(cleanup['error_types'] + [error_type(error)]))
        finally:
            watchdog.cancel()
        try:
            if events is not None:
                exclusive_json(events.out / 'cleanup.json', cleanup)
        except Exception as error:
            cleanup['ok'] = False
            cleanup['error_types'] = sorted(set(cleanup['error_types'] + [error_type(error)]))
        value['cleanup'] = cleanup
        emit(value)

    try:
        config = validate_config(config)
        events = EventLog(out)
        containers = container_manager or ContainerManager(config, events)
        containers.events = events
        watchdog.arm(config['task_wall_seconds'])
        with quiet_native():
            runtime = runtime_factory(config, events, containers)
            runtime.reset()
        emit(observation('ready'))
        while True:
            phase = 'protocol'
            try:
                line = incoming.readline(MAX_PROTOCOL_BYTES + 1)
                if line == '':
                    finish({'kind': 'aborted', 'reason': 'eof'})
                    return 0
                command = parse_command(line)
                operation = command['op']
                if operation == 'abort':
                    finish({'kind': 'aborted', 'reason': 'requested'})
                    return 0
                if operation == 'grade':
                    with quiet_native():
                        if runtime.status == 'running':
                            raise ProtocolError()
                    phase = 'grade'
                    watchdog.arm(GRADE_WALL_SECONDS)
                    with quiet_native():
                        outcome = runtime.grade()
                        if getattr(watchdog, 'expired', False):
                            raise StageDeadline()
                        status, rounds = runtime.status, runtime.rounds
                    finish({'kind': 'grade', 'outcome': outcome, 'status': status, 'rounds': rounds,
                            'resource_limit': containers.failure_reason,
                            'worker_limits': {'max_output_bytes': config['max_output_bytes'],
                                              'grade_wall_seconds': GRADE_WALL_SECONDS,
                                              'cleanup_wall_seconds': CLEANUP_WALL_SECONDS}})
                    return 0
                phase = 'action'
                with quiet_native():
                    if operation == 'limit':
                        runtime.limit()
                    else:
                        runtime.act(command['text'])
                if containers.failure_reason:
                    watchdog.arm(CLEANUP_WALL_SECONDS)
                    with quiet_native():
                        containers.cleanup()
                value = observation()
                if value['status'] != 'running':
                    watchdog.arm(FINALIZATION_IDLE_SECONDS)
                emit(value)
            except StageDeadline:
                if phase == 'grade':
                    with quiet_native():
                        runtime.fail('grade_wall_timeout')
                        status, rounds = runtime.status, runtime.rounds
                    finish({'kind': 'grade', 'outcome': 'unknown', 'status': status,
                            'rounds': rounds, 'resource_limit': 'grade_wall_timeout'})
                    return 0
                with quiet_native():
                    if runtime.status != 'running':
                        raise
                    runtime.fail('task_wall_timeout')
                watchdog.arm(CLEANUP_WALL_SECONDS)
                with quiet_native():
                    containers.cleanup()
                watchdog.arm(FINALIZATION_IDLE_SECONDS)
                emit(observation())
    except BaseException as error:
        name = error_type(error)
        errors.write(name + '\n')
        errors.flush()
        if not finalized:
            try:
                finish({'kind': 'error', 'phase': phase, 'error_type': name})
            except BaseException as final_error:
                errors.write(error_type(final_error) + '\n')
                errors.flush()
        return 1
    finally:
        watchdog.cancel()
        if events is not None:
            events.close()


def sanitize_worker_environment():
    allowed = {'PATH', 'HOME', 'LANG', 'LC_ALL', 'LC_CTYPE', 'TMPDIR', 'VIRTUAL_ENV',
               'PYTHONDONTWRITEBYTECODE', 'PYTHONUTF8'}
    environment = {key: value for key, value in os.environ.items() if key in allowed}
    docker_host = os.environ.get('DOCKER_HOST')
    if docker_host is not None:
        if not docker_host.startswith('unix:///'):
            raise ConfigurationError()
        environment['DOCKER_HOST'] = docker_host
    os.environ.clear()
    os.environ.update(environment)


class ProtocolArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        del message
        raise ConfigurationError()


def main(argv=None):
    # Preserve dedicated protocol descriptors, then silence even native fd writes.
    with os.fdopen(os.dup(1), 'w', encoding='utf-8', buffering=1) as outgoing:
        with os.fdopen(os.dup(2), 'w', encoding='utf-8', buffering=1) as errors:
            with open(os.devnull, 'w', encoding='utf-8') as sink:
                saved = (os.dup(1), os.dup(2))
                try:
                    sys.stdout.flush()
                    sys.stderr.flush()
                    os.dup2(sink.fileno(), 1)
                    os.dup2(sink.fileno(), 2)
                    with redirect_stdout(sink), redirect_stderr(sink):
                        try:
                            parser = ProtocolArgumentParser(description=__doc__, add_help=False)
                            parser.add_argument('--config', required=True, type=Path)
                            parser.add_argument('--out', required=True, type=Path)
                            args = parser.parse_args(argv)
                            sanitize_worker_environment()
                            config = json.loads(args.config.read_text(encoding='utf-8'))
                            with Watchdog(enabled=True) as watchdog:
                                return serve(config, args.out, sys.stdin, outgoing, errors, watchdog=watchdog)
                        except BaseException as error:
                            name = error_type(error)
                            errors.write(name + '\n')
                            outgoing.write(json.dumps({'kind': 'error', 'phase': 'startup', 'error_type': name,
                                'cleanup': {'created_ids': [], 'removed_ids': [], 'remaining_ids': [], 'ok': True}}) + '\n')
                            return 1
                finally:
                    os.dup2(saved[0], 1)
                    os.dup2(saved[1], 2)
                    os.close(saved[0])
                    os.close(saved[1])


if __name__ == '__main__':
    raise SystemExit(main())
