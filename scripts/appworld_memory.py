"""One pinned AppWorld memory exposure, gated by public intent and observed docs.

Intent is a frozen human annotation of public instructions, not an automatic
selector. Only the host's real API return boundary may call ``observe_api``.
"""
from __future__ import annotations

from copy import deepcopy
import re

from scripts.operation_memory import (
    ADVISORY, BANK_SCHEMA, fingerprint, render_item, select_operation, validate_bank,
)

ARMS = ('NO_MEMORY', 'STRONG_REMINDER', 'RAW_BOUND_EVENTS', 'WORKFLOW', 'RULE')
FORMATS = {'RAW_BOUND_EVENTS': 'raw', 'WORKFLOW': 'workflow', 'RULE': 'rule'}
REMINDER = ('\n\nOPERATION VERIFICATION REMINDER:\nUse current-task instructions and '
            'observations. Check tool documentation, bind parameters to current '
            'observations, inspect whether results are complete, and verify the '
            'requested outcome before stopping. All original actions remain available.\n')
INTENT = 'task_requires_current_user_spotify_playlist_library'
CONTRACT = 'observed_api_docs_match_spotify_library_contract'
DOCS = (('spotify', 'show_playlist_library'), ('spotify', 'login'),
        ('supervisor', 'show_account_passwords'))


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def validate_memory(memory, task_id, environment_id):
    if (not isinstance(memory, dict) or set(memory) != {
            'arm', 'bank', 'item_id', 'max_chars', 'plan_sha256', 'task'}
            or memory['arm'] not in ARMS or not _text(memory['item_id'])
            or type(memory['max_chars']) is not int or memory['max_chars'] <= 0
            or not isinstance(memory['plan_sha256'], str)
            or not re.fullmatch(r'[0-9a-f]{64}', memory['plan_sha256'])
            or not _text(task_id) or not _text(environment_id)):
        raise ValueError('invalid AppWorld memory configuration')
    task = memory['task']
    if (not isinstance(task, dict) or set(task) != {
            'task_id', 'task_group_id', 'instruction', 'split', 'intent'}
            or task['task_id'] != task_id
            or task['task_group_id'] != task_id.rsplit('_', 1)[0]
            or not _text(task['instruction'])
            or task['split'] not in ('development', 'evaluation', 'confirmation')):
        raise ValueError('memory task must bind its public instruction and native group')
    intent = task['intent']
    if (not isinstance(intent, dict) or set(intent) != {'value', 'quote'}
            or (intent['value'] is not None and type(intent['value']) is not bool)
            or not isinstance(intent['quote'], str)
            or (intent['value'] is not None and (not intent['quote'].strip()
                or intent['quote'] not in task['instruction']))):
        raise ValueError('boolean intent annotations require an exact public instruction quote')
    validate_bank(memory['bank'])
    items = {item['item_id']: item for item in memory['bank']['items']}
    item = items.get(memory['item_id'])
    if (item is None or item['environment_id'] != environment_id
            or item['kind'] != 'observed_workflow' or 'decision' not in item['phases']):
        raise ValueError('pin a matching observed workflow available at decision time')
    for source in items.values():
        groups = set(source['source_group_ids']) | {
            identifier.rsplit('_', 1)[0] for identifier in source['source_task_ids']}
        if task_id in source['source_task_ids'] or task['task_group_id'] in groups:
            raise ValueError('memory sources overlap the target task or native scenario')
    if (len(REMINDER) > memory['max_chars'] or any(
            len(ADVISORY + render_item(item, format)) > memory['max_chars']
            for format in FORMATS.values())):
        raise ValueError('all complete presentations and reminder must fit max_chars')


def _parameter(type_, required, default, constraints=()):
    return {'type': type_, 'required': required, 'default': default,
            'constraints': list(constraints)}


_CONTRACTS = {
    ('spotify', 'show_playlist_library'): {
        'method': 'GET', 'path': '/library/playlists',
        'parameters': {
            'access_token': _parameter('string', True, None),
            'is_public': _parameter('boolean', False, None),
            'page_index': _parameter('integer', False, 0, ('value >= 0.0',)),
            'page_limit': _parameter('integer', False, 5, ('value >= 1.0, <= 20.0',)),
        },
        'success': [{'playlist_id': 1, 'title': 'string', 'is_public': True,
                     'rating': 0.0, 'like_count': 1, 'review_count': 1,
                     'owner': {'name': 'string', 'email': 'string'},
                     'created_at': 'string', 'song_ids': [1]}],
    },
    ('spotify', 'login'): {
        'method': 'POST', 'path': '/auth/token',
        'parameters': {'username': _parameter('string', True, None),
                       'password': _parameter('string', True, None)},
        'success': {'access_token': 'string', 'token_type': 'string'},
    },
    ('supervisor', 'show_account_passwords'): {
        'method': 'GET', 'path': '/account_passwords',
        'parameters': {}, 'success': [{'account_name': 'string', 'password': 'string'}],
    },
}


def _shape(value, expected):
    """Check schema examples by structure/types, without matching sample values."""
    if isinstance(expected, dict):
        if not isinstance(value, dict):
            return False
        if set(expected) - set(value):
            return None
        results = [_shape(value[key], child) for key, child in expected.items()]
        if None in results:
            return None
        return set(value) == set(expected) and all(results)
    if isinstance(expected, list):
        if not isinstance(value, list):
            return False
        if not value:
            return None
        results = [_shape(child, expected[0]) for child in value]
        return None if None in results else all(results)
    return type(value) is type(expected)


def _matches_doc(response, key):
    fields = {'app_name', 'api_name', 'path', 'method', 'parameters', 'response_schemas'}
    if not isinstance(response, dict) or fields - set(response):
        return None
    parameters, schemas = response['parameters'], response['response_schemas']
    if not isinstance(parameters, list) or not isinstance(schemas, dict):
        return False
    if 'success' not in schemas:
        return None
    actual = {}
    parameter_fields = {'name', 'type', 'required', 'default', 'constraints'}
    for parameter in parameters:
        if not isinstance(parameter, dict) or parameter_fields - set(parameter):
            return None
        if not _text(parameter['name']) or parameter['name'] in actual:
            return False
        actual[parameter['name']] = {name: parameter[name] for name in parameter_fields - {'name'}}
    expected = _CONTRACTS[key]
    shape = _shape(schemas['success'], expected['success'])
    if set(expected['parameters']) - set(actual) or shape is None:
        return None
    paths = (expected['path'], '/' + key[0] + expected['path'])
    return (response['app_name'] == key[0] and response['api_name'] == key[1]
            and response['method'] == expected['method'] and response['path'] in paths
            and fingerprint(actual) == fingerprint(expected['parameters']) and shape)


class AppWorldMemory:
    def __init__(self, memory, *, task_id, environment_id, instruction, sink):
        validate_memory(memory, task_id, environment_id)
        if instruction != memory['task']['instruction']:
            raise ValueError('actual native instruction differs from the frozen instruction')
        if not callable(sink):
            raise ValueError('memory events require a callable sink')
        self.memory = deepcopy(memory)
        self.item = next(item for item in self.memory['bank']['items']
                         if item['item_id'] == self.memory['item_id'])
        self.bank = {'schema': BANK_SCHEMA, 'items': [deepcopy(self.item)]}
        self.bank['bank_sha256'] = fingerprint(self.bank)
        self.environment_id, self.sink = environment_id, sink
        self._docs, self._api_calls, self._prepared = {}, {}, {}
        self._event_count, self._submitted_calls, self._delivered_calls = 0, 0, 0
        self._last_model_call_index = 0
        self.opportunity_used = False
        self.exposure_call_index = self.opportunity_call_index = None

    def _observations(self, docs=None):
        docs = self._docs if docs is None else docs
        values = [docs.get(key, {}).get('compatible') for key in DOCS]
        contract = None if any(value is None for value in values) else all(values)
        return {INTENT: self.memory['task']['intent']['value'], CONTRACT: contract}

    def _emit(self, kind, **data):
        event = {'schema': 'egab.appworld_memory_event.v1',
                 'event_id': f'm{self._event_count + 1:06d}', 'kind': kind,
                 'arm': self.memory['arm'], 'plan_sha256': self.memory['plan_sha256'],
                 'task_id': self.memory['task']['task_id'], **deepcopy(data)}
        self.sink(event)
        self._event_count += 1

    def observe_api(self, app_name, api_name, arguments, response, api_call_index):
        if app_name != 'api_docs' or api_name != 'show_api_doc' or not isinstance(arguments, dict):
            return
        key = (arguments.get('app_name'), arguments.get('api_name'))
        if key not in DOCS:
            return
        if type(api_call_index) is not int or api_call_index <= 0:
            raise ValueError('observed docs require a positive actual API call index')
        identity = fingerprint({'arguments': arguments, 'response': response})
        if api_call_index in self._api_calls:
            if self._api_calls[api_call_index] != identity:
                raise ValueError('API call index reused for a different observation')
            return
        if self._api_calls and api_call_index <= max(self._api_calls):
            raise ValueError('API observations must retain actual execution order')
        document = {'api_call_index': api_call_index, 'response_sha256': fingerprint(response),
                    'compatible': _matches_doc(response, key)}
        docs = {**self._docs, key: document}
        self._emit('api_doc_observed', app_name=key[0], api_name=key[1],
                   document=document, observations=self._observations(docs))
        self._docs, self._api_calls[api_call_index] = docs, identity

    def prepare(self, messages, *, remaining_actions):
        if (not isinstance(messages, list) or not messages
                or any(not isinstance(message, dict) or not isinstance(message.get('content'), str)
                       for message in messages)
                or (remaining_actions is not None
                    and (type(remaining_actions) is not int or remaining_actions < 0))):
            raise ValueError('prepare needs native text messages and an explicit remaining action count')
        user_indices = [index for index, message in enumerate(messages) if message.get('role') == 'user']
        if not user_indices:
            raise ValueError('native messages need a user message for optional advice')
        task = self.memory['task']
        state = {'task_id': task['task_id'], 'task_group_id': task['task_group_id'],
                 'environment_id': self.environment_id, 'phase': 'decision',
                 'available_tools': ['execute'], 'remaining_actions': remaining_actions,
                 'observations': self._observations()}
        arm = self.memory['arm']
        candidate = select_operation(self.bank, state, render_item(self.item, 'rule'),
            max_chars=self.memory['max_chars'], format=FORMATS.get(arm, 'rule'))
        observations = state['observations']
        eligible = (candidate['selected'] is not None and observations[INTENT] is True
                    and observations[CONTRACT] is True and remaining_actions != 0)
        opportunity = eligible and not self.opportunity_used
        selection = deepcopy(candidate)
        selection.update(arm=arm, gate_eligible=eligible,
                         opportunity_available=opportunity,
                         study_bank_sha256=self.memory['bank']['bank_sha256'])
        if not opportunity or arm not in FORMATS:
            brief = REMINDER if opportunity and arm == 'STRONG_REMINDER' else ''
            selection.update(selected=None, brief=brief, format=None,
                             status='reminder' if brief else 'fallback')
        rendered = deepcopy(messages)
        rendered[user_indices[-1]]['content'] += selection['brief']
        prepared = {'prepared_id': f'p{len(self._prepared) + 1:06d}', 'messages': rendered,
                    'selection': selection, 'state': state}
        self._emit('selected' if selection['selected'] else 'fallback',
                   prepared_id=prepared['prepared_id'], selection=selection, state=state,
                   intent_source='manual_public_instruction_annotation',
                   original_messages_sha256=fingerprint(messages), messages_sha256=fingerprint(rendered))
        self._prepared[prepared['prepared_id']] = {'sha256': fingerprint(prepared), 'submitted': False}
        return prepared

    def submit(self, prepared, *, model_call_index, request):
        stored = self._prepared.get(prepared.get('prepared_id')) if isinstance(prepared, dict) else None
        if (stored is None or stored['submitted'] or stored['sha256'] != fingerprint(prepared)
                or type(model_call_index) is not int or model_call_index <= self._last_model_call_index):
            raise ValueError('submit needs one unchanged preparation and a fresh model call index')
        if (prepared['state']['observations'] != self._observations()
                or (prepared['selection']['opportunity_available'] and self.opportunity_used)):
            raise ValueError('prepared gate state or opportunity is stale')
        if not isinstance(request, dict) or sum(key in request for key in ('messages', 'input')) != 1:
            raise ValueError('request must identify exactly one native message input')
        actual = request.get('messages', request.get('input'))
        if fingerprint(actual) != fingerprint(prepared['messages']):
            raise ValueError('request differs from the prepared native messages')
        selection, brief = prepared['selection'], prepared['selection']['brief']
        self._emit('delegate_input', prepared_id=prepared['prepared_id'],
                   model_call_index=model_call_index, selected=selection['selected'],
                   request_sha256=fingerprint(request), messages_sha256=fingerprint(actual),
                   observations=prepared['state']['observations'],
                   gate_eligible=selection['gate_eligible'],
                   opportunity_available=selection['opportunity_available'], brief=brief,
                   provider_exposure='unknown')
        stored['submitted'] = True
        self._last_model_call_index = model_call_index
        self._submitted_calls += 1
        if selection['opportunity_available']:
            self.opportunity_used, self.opportunity_call_index = True, model_call_index
        if brief:
            self._delivered_calls += 1
            self.exposure_call_index = model_call_index

    def summary(self):
        return {'schema': 'egab.appworld_memory.v1', 'arm': self.memory['arm'],
                'plan_sha256': self.memory['plan_sha256'], 'selection_mode': 'manual_pinned_content',
                'intent_source': 'manual_public_instruction_annotation',
                'observations': self._observations(),
                'api_docs': {'.'.join(key): deepcopy(value) for key, value in self._docs.items()},
                'opportunity_used': self.opportunity_used, 'submitted_calls': self._submitted_calls,
                'delivered_calls': self._delivered_calls, 'exposure_call_index': self.exposure_call_index,
                'opportunity_call_index': self.opportunity_call_index,
                'item_id': self.item['item_id'], 'content_sha256': self.item['content_sha256'],
                'bank_sha256': self.memory['bank']['bank_sha256']}
