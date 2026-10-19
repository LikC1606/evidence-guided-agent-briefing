"""Feedback-aware operation delivery using only ScienceWorld's public responses.

The host still owns prompts, model transport, parsing and environment execution.
No commands are repaired, selected or executed here. Do not append a historical
``retained_brief`` outside this runtime: it must own each new advice delivery.
"""
from __future__ import annotations

from collections import deque
from copy import deepcopy
import hashlib
import json
import re

from scripts.operation_memory import OperationRuntime

CURRENT_FEEDBACK = '\n\nCURRENT SCIENCEWORLD INTERACTION FEEDBACK (host observation):\n'
AMBIGUITY_RECOVERY_INSTRUCTION = (
    'The environment is waiting for disambiguation. Choose the intended listed option by its exact integer '
    'label as the next action; do not resend the natural-language command.\n'
)
_NAVIGATION_REPETITIONS = 3
_NAVIGATION_MAX_PERIOD = 4
_NAVIGATION_WINDOW = _NAVIGATION_REPETITIONS * _NAVIGATION_MAX_PERIOD


def action_feedback(observation):
    """Recognize explicit parser feedback, without enumerating valid actions."""
    if not isinstance(observation, str):
        return None
    text = observation.strip()
    if text.startswith(('No known action matches that input.', 'Unknown action.')):
        return 'parser_rejected'
    if text.startswith('Ambiguous request:'):
        return 'ambiguous'
    if text.startswith(('ERROR: Unknown response (', 'ERROR: Value out of range (')):
        return 'invalid_disambiguation'
    return None


def _device_constraint(action, observation):
    if not isinstance(action, dict) or action.get('tool') != 'scienceworld.step':
        return None
    arguments = action.get('arguments')
    command = arguments.get('command') if isinstance(arguments, dict) else None
    if (not isinstance(command, str) or not isinstance(observation, str)
            or not re.fullmatch(r'(?:activate|turn on|deactivate|turn off) [^\r\n]+', command.strip())):
        return None
    # Exact public ActionActivate/ActionDeactivate messages, not native status.
    text = observation.strip()
    if re.fullmatch(r"The [^\r\n]+ appears broken, and can't be activated or deactivated\.", text):
        return 'device_unavailable'
    if re.fullmatch(r'The [^\r\n]+ is not something that can be activated\.', text):
        return 'device_not_activatable'
    return None


def _confirmed_navigation(action, observation):
    if not isinstance(action, dict) or action.get('tool') != 'scienceworld.step':
        return False
    arguments = action.get('arguments')
    command = arguments.get('command') if isinstance(arguments, dict) else None
    if not isinstance(command, str) or not isinstance(observation, str):
        return False
    destination = re.fullmatch(r'go(?: to)? (.+)', command.strip())
    return (destination is not None
            and observation.strip() == f'You move to the {destination[1]}.')


def _numeric_disambiguation(action):
    if not isinstance(action, dict) or action.get('tool') != 'scienceworld.step':
        return False
    arguments = action.get('arguments')
    command = arguments.get('command') if isinstance(arguments, dict) else None
    return isinstance(command, str) and re.fullmatch(r'\d+', command.strip()) is not None


def _navigation_cycle_period(history):
    signatures = [(entry['action'], entry['observation']) for entry in history]
    for period in range(1, _NAVIGATION_MAX_PERIOD + 1):
        size = period * _NAVIGATION_REPETITIONS
        if len(signatures) >= size:
            tail = signatures[-size:]
            if all(tail[i] == tail[i % period] for i in range(period, size)):
                return period
    return None


class ScienceWorldOperationRuntime(OperationRuntime):
    """Compact advice, paused for public constraints or repeated navigation.

    Feed each actual ``env.step`` result through ``action``. While paused, the
    latest complete feedback is repeated after the original prompt within its
    own character budget. Repeated navigation only describes returned movements;
    it does not establish unchanged world state or lack of task progress.
    """

    def __init__(self, bank, *, format='compact', max_feedback_chars=4096,
                 detect_navigation_cycles=True, **kwargs):
        if type(max_feedback_chars) is not int or max_feedback_chars < 0:
            raise ValueError('max_feedback_chars must be a nonnegative integer')
        if type(detect_navigation_cycles) is not bool:
            raise ValueError('detect_navigation_cycles must be boolean')
        super().__init__(bank, format=format, delivery='feedback', **kwargs)
        self.initial_selection = None
        self.max_feedback_chars = max_feedback_chars
        self.detect_navigation_cycles = detect_navigation_cycles
        self._navigation_history = deque(maxlen=_NAVIGATION_WINDOW)
        self._current_feedback = None
        # Compatibility with hosts that read this attribute. The runtime never
        # retains an out-of-band brief that could bypass current eligibility.
        self.retained_brief = ''

    def _render_prompt(self, prompt, selection):
        rendered = super()._render_prompt(prompt, selection)
        if selection['delivery']['status'] != 'paused':
            return rendered
        current = self._current_feedback
        payload = ({'action': current['action'], 'observation': current['observation']}
                   if current else {})
        if current and current['kind'] == 'navigation_cycle':
            payload['navigation_cycle'] = current['navigation_cycle']
        if current and current['kind'] == 'ambiguous_retry':
            payload['ambiguity_event_id'] = current['ambiguity_event_id']
            payload['rejected_attempt'] = current['rejected_attempt']
            payload['source_event_ids'] = list(current['source_event_ids'])
        instruction = (AMBIGUITY_RECOVERY_INSTRUCTION
                       if current and current['kind'] in ('ambiguous', 'ambiguous_retry') else '')
        context = (CURRENT_FEEDBACK + instruction
                   + json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
                   if current else '')
        if self.max_feedback_chars == 0:
            status = 'disabled'
        elif not current:
            status = 'unavailable'
        elif len(context) > self.max_feedback_chars:
            status = 'over_character_budget'
        else:
            status = 'included'
        selection['current_feedback'] = {
            'status': status,
            'event_id': current['event_id'] if current else None,
            'kind': current['kind'] if current else None,
            'content_sha256': hashlib.sha256(context.encode('utf-8')).hexdigest(),
            'rendered_chars': len(context),
            'max_chars': self.max_feedback_chars,
        }
        if current and current['kind'] == 'ambiguous_retry':
            selection['current_feedback']['source_event_ids'] = list(current['source_event_ids'])
        return rendered + context if status == 'included' else rendered

    def prepare(self, prompt, state):
        prepared = super().prepare(prompt, state)
        if self.initial_selection is None:
            self.initial_selection = deepcopy(prepared['selection'])
        return prepared

    def action(self, call_id, action, observation, *, error_type=None, checks=None):
        self._validate_checks(checks)
        feedback = action_feedback(observation)
        constraint = _device_constraint(action, observation)
        known = isinstance(observation, str) and bool(observation.strip())
        # Build a candidate window; rejected or stale executions cannot alter it.
        navigation = deque(maxlen=_NAVIGATION_WINDOW)
        if (self.detect_navigation_cycles and error_type is None and feedback is None and constraint is None
                and _confirmed_navigation(action, observation)):
            navigation.extend(self._navigation_history)
            navigation.append({'action': deepcopy(action), 'observation': observation})
        period = _navigation_cycle_period(navigation)
        native_ready = (feedback is None and constraint is None and period is None
                        if known and error_type is None else None)
        host_ready = (checks or {}).get('interaction_ready', True)
        # Both sources must confirm recovery; an explicit veto takes priority.
        if native_ready is False or host_ready is False:
            ready = False
        elif native_ready is None or host_ready is None:
            ready = None
        else:
            ready = True
        host_checks = {
            **(checks or {}),
            'native_parser_feedback': feedback is not None if known else None,
            'native_action_constraint': constraint is not None if known and error_type is None else None,
            'repeated_navigation': (period is not None
                                    if self.detect_navigation_cycles and known and error_type is None else None),
            'interaction_ready': ready,
        }
        event = super().action(call_id, action, observation, error_type=error_type, checks=host_checks)
        if navigation:
            navigation[-1]['event_id'] = event['event_id']
        self._navigation_history = navigation
        # Only a validated execution may replace the latest native feedback.
        # Unknown results and exceptions cannot keep old numeric choices live.
        previous_feedback = self._current_feedback
        previous_ambiguity = (previous_feedback if previous_feedback
                              and previous_feedback['kind'] in ('ambiguous', 'ambiguous_retry') else None)
        same_ambiguous_retry = (previous_ambiguity is not None and action == previous_feedback['action'])
        failed_numeric_choice = (previous_ambiguity is not None and _numeric_disambiguation(action))
        kind = feedback or constraint or ('host_interaction_not_ready' if host_ready is False else None)
        if (feedback in ('parser_rejected', 'invalid_disambiguation')
                and (same_ambiguous_retry or failed_numeric_choice)
                and known and error_type is None):
            ambiguity_event_id = previous_feedback.get('ambiguity_event_id', previous_feedback['event_id'])
            source_event_ids = list(previous_feedback.get('source_event_ids', [ambiguity_event_id]))
            source_event_ids.append(event['event_id'])
            self._current_feedback = {
                'event_id': event['event_id'], 'kind': 'ambiguous_retry',
                'ambiguity_event_id': ambiguity_event_id,
                'source_event_ids': source_event_ids,
                'action': deepcopy(previous_feedback['action']),
                'observation': previous_feedback['observation'],
                'rejected_attempt': {
                    'event_id': event['event_id'],
                    'action': deepcopy(event['action']),
                    'observation': event['observation'],
                },
            }
        else:
            self._current_feedback = ({
                'event_id': event['event_id'], 'kind': kind,
                'action': deepcopy(event['action']), 'observation': event['observation'],
            } if kind is not None and known and error_type is None else None)
        if period is not None:
            repeated = list(navigation)[-period * _NAVIGATION_REPETITIONS:]
            self._current_feedback = {
                'event_id': event['event_id'], 'kind': 'navigation_cycle',
                'action': deepcopy(event['action']), 'observation': event['observation'],
                'navigation_cycle': {
                    'period': period, 'repetitions': _NAVIGATION_REPETITIONS,
                    'sequence': [{'action': deepcopy(entry['action']), 'observation': entry['observation']}
                                 for entry in repeated[:period]],
                    'source_event_ids': [entry['event_id'] for entry in repeated],
                },
            }
        return event
