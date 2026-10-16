"""Observe operation-memory delivery and real actions in the native FIRE loop.

The delegate owns model transport.  Submitting a prepared prompt here establishes
handoff to that delegate; it does not establish network exposure or memory utility.
Search results and accepted final answers are observed at their host boundaries.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from functools import wraps
import types
from typing import Any


def _verdict(value: Any) -> str | None:
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, str) and value.lower() in ('true', 'false'):
        return value.lower()
    return None


def _proposal(payload: Any) -> dict | None:
    """Recognize a single native action without repairing the model's output."""
    if not isinstance(payload, dict):
        return None
    has_search = 'search_query' in payload
    has_final = 'final_answer' in payload
    if has_search == has_final:
        return None
    if has_search:
        query = payload['search_query']
        if isinstance(query, str) and query.strip():
            return {'tool': 'search', 'arguments': {'query': query}}
        return None
    answer = _verdict(payload['final_answer'])
    if answer is not None:
        return {'tool': 'final_answer', 'arguments': {'answer': answer}}
    return None


class ObservedOperationModel:
    """Inject runtime-selected memory while preserving delegate responses and usage.

    ``host_state()`` may supply observations, explicit remaining action budget,
    and available tools.  The binder supplies the phase.  None of those values
    are inferred from prompt text, model claims, or a count of model calls.
    """

    def __init__(self, delegate, runtime, parse, *, host_state: Callable | None = None):
        self.delegate = delegate
        self.runtime = runtime
        self.parse = parse
        self.host_state = host_state
        self.phase = 'unknown'
        self._pending: tuple[Any, str, str] | None = None

    def __getattr__(self, name):
        return getattr(self.delegate, name)

    def set_phase(self, phase, claim=None):
        # A phase boundary cannot retain an unconsumed action from an older call.
        self.phase = phase
        self._pending = None

    def _state(self):
        supplied = self.host_state() if self.host_state is not None else {}
        supplied = {} if supplied is None else supplied
        if not isinstance(supplied, Mapping):
            raise TypeError('host_state must return a mapping or None')
        phase_tools = {
            'decision': ['search', 'final_answer'],
            'forced': ['final_answer'],
        }.get(self.phase)
        tools = supplied.get('available_tools', phase_tools)
        if tools is not None:
            tools = list(tools)
            if phase_tools is not None:
                tools = [tool for tool in tools if tool in phase_tools]
        return {
            'phase': self.phase,
            'available_tools': tools,
            'observations': dict(supplied.get('observations') or {}),
            'remaining_actions': supplied.get('remaining_actions'),
        }

    def generate(self, prompt):
        self._pending = None
        prepared = self.runtime.prepare(prompt, self._state())
        call_id = prepared['call_id']
        self.runtime.submit(call_id)
        try:
            result = self.delegate.generate(prepared['prompt'])
            response, _usage = result
        except BaseException as exc:
            # Historical FIRE provider/search exceptions also use BaseException.
            self.runtime.response(call_id, None, error_type=type(exc).__name__)
            raise
        try:
            proposed = _proposal(self.parse(response))
        except Exception:
            # Diagnostic parsing must not repair output or add a model call.
            proposed = None
        self.runtime.response(call_id, response, proposed_action=proposed)
        if proposed is not None:
            argument = 'query' if proposed['tool'] == 'search' else 'answer'
            self._pending = (call_id, proposed['tool'], proposed['arguments'][argument])
        return result

    def _consume(self, tool, argument):
        pending, self._pending = self._pending, None
        if pending is not None and pending[1:] == (tool, argument):
            return pending[0]
        return None

    def _accepted_final(self, result):
        answer = result[0] if isinstance(result, (tuple, list)) and result else None
        if isinstance(answer, Mapping):
            value = answer.get('answer')
        else:
            value = getattr(answer, 'answer', answer)
        verdict = _verdict(value)
        call_id = self._consume('final_answer', verdict)
        if verdict is not None:
            self.runtime.action(
                call_id,
                {'tool': 'final_answer', 'arguments': {'answer': verdict}},
                {'accepted': True},
                checks={'host_accepted_final': True},
            )


def bind_core(core, model: ObservedOperationModel, search_callback):
    """Clone FIRE functions into a task-local namespace and observe host actions.

    The original search callback receives exactly the original arguments.  Its
    result or exception is preserved.  Only the current response's proposal may
    be associated with the next actual action, and that association is consumed
    even on a mismatch or failed search.
    """
    local = types.ModuleType('fire_operation_task_local')
    local.__dict__.update(core.__dict__)

    @wraps(search_callback)
    def observed_search(*args, **kwargs):
        query = args[0] if args else kwargs.get('search_query', kwargs.get('query'))
        call_id = model._consume('search', query)
        arguments = {**kwargs, 'query': query}
        if len(args) > 1:
            arguments['positional_args'] = list(args[1:])
        action = {'tool': 'search', 'arguments': arguments}
        try:
            observation = search_callback(*args, **kwargs)
        except BaseException as exc:
            model.runtime.action(call_id, action, None, error_type=type(exc).__name__)
            raise
        model.runtime.action(call_id, action, observation)
        return observation

    local.call_search = observed_search
    for name in ('final_answer_or_next_search', 'must_get_final_answer', 'verify_atomic_claim'):
        function = getattr(core, name)
        copied = types.FunctionType(
            function.__code__, local.__dict__, function.__name__,
            function.__defaults__, function.__closure__,
        )
        copied.__kwdefaults__ = function.__kwdefaults__
        setattr(local, name, copied)
    decision = local.final_answer_or_next_search
    final = local.must_get_final_answer
    verify = local.verify_atomic_claim

    @wraps(decision)
    def decision_phase(*args, **kwargs):
        model.set_phase('decision')
        return decision(*args, **kwargs)

    @wraps(final)
    def final_phase(*args, **kwargs):
        model.set_phase('forced')
        return final(*args, **kwargs)

    @wraps(verify)
    def verified(*args, **kwargs):
        model.set_phase('unknown')
        try:
            result = verify(*args, **kwargs)
        except BaseException:
            model._pending = None
            raise
        model._accepted_final(result)
        return result

    local.final_answer_or_next_search = decision_phase
    local.must_get_final_answer = final_phase
    local.verify_atomic_claim = verified
    return local
