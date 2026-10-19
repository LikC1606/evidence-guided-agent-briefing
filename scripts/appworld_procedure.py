"""Frozen, source-only procedural extraction and one-shot four-arm presentation.

This is a structural-trajectory adaptation inspired by ReasoningBank, not its
judge, embedding retrieval, online consolidation, or full algorithm.
"""
from __future__ import annotations

import ast
from collections import Counter
from copy import deepcopy
import hashlib
import json
import math
import re
import time

ARMS = ('NATIVE', 'REMINDER', 'EXPERIENCE', 'DOCUMENT')
SCHEMA = 'egab.appworld_procedure.v1'
METHOD = 'reasoningbank-inspired-structural-v1'
NEUTRAL = 'Supplementary reference'
HISTORICAL = 'Procedure extracted from historical experience'
ADVISORY = ('Apply only when supported by the current task and tools. '
            'This material is advisory; all original actions remain available.')
REMINDER = ('Read the current instructions and relevant tool documentation. '
            'Bind action arguments to current observations. Inspect complete results, '
            'including pagination when applicable. Check action preconditions and '
            'verify the requested final state before stopping.')
EXTRACT_PROMPT = """Extract reusable procedural insights from an AppWorld source trajectory.
This is a controlled adaptation inspired by ReasoningBank Appendix A.1 (Figure 9).
You receive API names, argument names, control-flow structure, and public execution
status only. Task instructions, literal arguments, raw observations, credentials,
entity IDs, answers, and private final-state scores are deliberately unavailable.
Execution status is not task correctness. Do not infer success or failure.
Return at most three non-overlapping items supported by the listed events, or an
empty list when this evidence is insufficient. Do not invent an API contract,
values, a task answer, or a successful outcome. Preserve useful API identifiers.
Each content field should contain one to three sentences. Include applicability
conditions and exact supporting event IDs. Do not add specific names, numbers,
URLs, credentials, or quoted task values. Return only a JSON object of the form:
{"items":[{"title":"...","description":"...","content":"...",
"applicability":"...","evidence_event_ids":["execute-001"]}]}
"""
_STOP = frozenset(('a an the and or to of in on for with from by is are be '
                   'as at it this that all each current task use using').split())
_IDENTIFIER = re.compile(r'[a-z][a-z0-9_]*\Z')
_SENSITIVE = re.compile(r'https?://|[\w.+-]+@[\w.-]+\.[a-z]{2,}|\bsk-[\w-]+|'
                        r'\b(?:[a-f0-9]{7}_[123]|[a-f0-9]{16,})\b', re.I)


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True,
                                     separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def export_source(config, trace, implementation):
    """Project native public events onto structure; never copy code or output text.

    AST parsing retains API/keyword names and control constructs, not literal
    values or arbitrary variable names. A malformed cell is recorded, not fixed.
    The source query and scorer output are deliberately not accepted as inputs.
    """
    _require(config.get('model', {}).get('mode') == 'live'
             and not {'memory', 'procedure', 'prefix'} & set(config)
             and trace.get('schema') == 'egab.operation_trace.v1'
             and trace.get('task_id') == config.get('task_id')
             and trace.get('ground_truth_loaded_in_actor') is False,
             'extraction requires a native live source trace without treatment')
    events = []
    controls = (ast.For, ast.While, ast.If, ast.Try, ast.ListComp, ast.DictComp,
                ast.SetComp, ast.GeneratorExp, ast.With, ast.Break, ast.Continue)
    for event in trace['events']:
        _require(event.get('tool') == 'execute' and event.get('visibility') == 'host_visible'
                 and re.fullmatch(r'execute-[0-9]+', event.get('event_id', ''))
                 and event.get('status') in ('completed', 'error'), 'invalid source event')
        calls, structure, parseable = [], [], True
        try:
            tree = ast.parse(event['arguments']['code'])
        except SyntaxError:
            parseable = False
        else:
            for node in ast.walk(tree):
                if isinstance(node, controls):
                    structure.append(type(node).__name__)
                if not isinstance(node, ast.Call):
                    continue
                path, cursor = [], node.func
                while isinstance(cursor, ast.Attribute):
                    path.insert(0, cursor.attr)
                    cursor = cursor.value
                if (isinstance(cursor, ast.Name) and cursor.id == 'apis' and len(path) == 2
                        and all(_IDENTIFIER.fullmatch(part) for part in path)):
                    calls.append({'api': '.'.join(path), 'argument_names': sorted(
                        keyword.arg for keyword in node.keywords if keyword.arg is not None)})
        events.append({'event_id': event['event_id'], 'status': event['status'],
                       'parseable': parseable, 'api_calls': calls, 'control_flow': structure,
                       'executed_api_count': len(event['native_api_calls'])})
    _require(len({event['event_id'] for event in events}) == len(events), 'duplicate source event')
    value = {'schema': 'egab.procedural_source_export.v1', 'method': METHOD,
             'source_task_id': config['task_id'], 'trace_sha256': fingerprint(trace),
             'implementation_sha256': fingerprint(implementation), 'events': events,
             'correctness': 'unavailable; no private grader input'}
    value['export_sha256'] = fingerprint(value)
    return value


def extraction_messages(export):
    # Source identity is provenance, not part of the model's extraction input.
    return [{'role': 'system', 'content': EXTRACT_PROMPT}, {'role': 'user', 'content':
             json.dumps({'events': export['events']}, sort_keys=True)}]


def validate_items(items, export):
    _require(isinstance(items, list) and len(items) <= 3, 'expected at most three items')
    ids = {event['event_id'] for event in export['events']}
    titles = set()
    for item in items:
        _require(isinstance(item, dict) and set(item) == {
            'title', 'description', 'content', 'applicability', 'evidence_event_ids'}, 'invalid item fields')
        for key, maximum in (('title', 120), ('description', 250), ('content', 700), ('applicability', 250)):
            value = item[key]
            _require(isinstance(value, str) and 0 < len(value.strip()) <= maximum
                     and not _SENSITIVE.search(value) and not re.search(r'\d', value),
                     'invalid or instance-specific procedure text: ' + key)
        refs = item['evidence_event_ids']
        _require(isinstance(refs, list) and bool(refs) and all(isinstance(ref, str) for ref in refs)
                 and len(set(refs)) == len(refs) and set(refs) <= ids, 'invalid evidence references')
        _require(item['title'].casefold() not in titles, 'duplicate extraction title')
        titles.add(item['title'].casefold())
    _require(len(body(items)) <= 3500, 'complete source body exceeds limit')


def build_bank(records):
    sources = []
    for export, extraction in records:
        _require(set(extraction) == {'items'}, 'unexpected extraction fields')
        validate_items(extraction['items'], export)
        sources.append({'task_id': export['source_task_id'], 'export': deepcopy(export),
                        'items': deepcopy(extraction['items'])})
    value = {'schema': 'egab.procedural_bank.v1', 'method': METHOD, 'sources': sources}
    value['bank_sha256'] = fingerprint(value)
    validate_bank(value)
    return value


def validate_bank(bank):
    _require(isinstance(bank, dict) and set(bank) == {'schema', 'method', 'sources', 'bank_sha256'}
             and bank['schema'] == 'egab.procedural_bank.v1' and bank['method'] == METHOD
             and bank['bank_sha256'] == fingerprint({k: v for k, v in bank.items() if k != 'bank_sha256'})
             and isinstance(bank['sources'], list) and bool(bank['sources']), 'invalid procedure bank')
    task_ids, groups = set(), set()
    for source in bank['sources']:
        _require(set(source) == {'task_id', 'export', 'items'}
                 and re.fullmatch(r'[a-f0-9]{7}_[123]', source['task_id']), 'invalid bank source')
        export = source['export']
        _require(export.get('schema') == 'egab.procedural_source_export.v1'
                 and export.get('method') == METHOD and export.get('source_task_id') == source['task_id']
                 and export.get('export_sha256') == fingerprint({k: v for k, v in export.items()
                                                               if k != 'export_sha256'}), 'invalid source export')
        validate_items(source['items'], export)
        task_ids.add(source['task_id'])
        groups.add(source['task_id'].rsplit('_', 1)[0])
    _require(len(task_ids) == len(groups) == len(bank['sources']), 'sources must be distinct families')


def body(items):
    return '\n\n'.join(item['title'] + '\n' + item['description'] + '\n'
                       + item['content'] + '\nApplies when: ' + item['applicability'] for item in items)


def _terms(text):
    return Counter(term for term in re.findall(r'[a-z]+', text.lower()) if term not in _STOP)


def retrieve(bank, instruction):
    """Top one source by fixed lexical TF-IDF cosine; zero overlap means abstain."""
    docs = [(source, _terms(body(source['items']))) for source in bank['sources'] if source['items']]
    query = _terms(instruction)
    frequency = Counter(term for _, terms in docs for term in terms)
    idf = {term: 1 + math.log((1 + len(docs)) / (1 + count)) for term, count in frequency.items()}

    def vector(terms):
        return {term: count * idf[term] for term, count in terms.items() if term in idf}

    def cosine(left, right):
        divisor = math.sqrt(sum(v * v for v in left.values()) * sum(v * v for v in right.values()))
        return sum(v * right.get(term, 0) for term, v in left.items()) / divisor if divisor else 0.0

    ranked = sorted(((cosine(vector(query), vector(terms)), source['task_id'], source)
                     for source, terms in docs), key=lambda row: (-row[0], row[1]))
    selected = ranked[0][2] if ranked and ranked[0][0] > 0 else None
    return {'source_task_id': selected['task_id'] if selected else None,
            'score': ranked[0][0] if ranked else 0.0,
            'body': body(selected['items']) if selected else '',
            'rule': 'top-one-source-tfidf-cosine-positive-v1'}


def validate_procedure(config, task_id):
    _require(isinstance(config, dict) and set(config) == {'schema', 'arm', 'bank', 'plan_sha256'}
             and config['schema'] == SCHEMA and config['arm'] in ARMS
             and re.fullmatch(r'[0-9a-f]{64}', config.get('plan_sha256', '')), 'invalid procedure config')
    validate_bank(config['bank'])
    _require(all(source['task_id'].rsplit('_', 1)[0] != task_id.rsplit('_', 1)[0]
                 for source in config['bank']['sources']), 'source/target families overlap')


class AppWorldProcedure:
    def __init__(self, config, *, task_id, instruction, sink):
        validate_procedure(config, task_id)
        self.config, self.sink = deepcopy(config), sink
        began = time.clock_gettime(time.CLOCK_MONOTONIC)
        self.selection = (retrieve(config['bank'], instruction)
                          if config['arm'] in ('EXPERIENCE', 'DOCUMENT') else {
                              'source_task_id': None, 'score': 0.0, 'body': '', 'rule': 'not_run'})
        self.retrieval_seconds = time.clock_gettime(time.CLOCK_MONOTONIC) - began
        self.calls, self.delivered = 0, False

    def prepare(self, messages, *, remaining_actions):
        rendered = deepcopy(messages)
        arm = self.config['arm']
        content = REMINDER if arm == 'REMINDER' else self.selection['body']
        addition = ''
        if self.calls == 0 and arm != 'NATIVE' and content:
            wrapper = HISTORICAL if arm == 'EXPERIENCE' else NEUTRAL
            addition = '\n\n' + wrapper + ':\n' + content + '\n' + ADVISORY
            _require(bool(rendered) and rendered[-1].get('role') == 'user',
                     'procedure insertion requires the native final user message')
            rendered[-1]['content'] += addition
        return {'messages': rendered, 'addition': addition, 'call_index': self.calls + 1}

    def submit(self, prepared, *, model_call_index, request):
        _require(model_call_index == prepared['call_index'] == self.calls + 1
                 and prepared['messages'] == request.get('messages', request.get('input')),
                 'procedure request differs from preparation')
        self.calls += 1
        self.delivered |= bool(prepared['addition'])
        self.sink({'schema': 'egab.procedure_delivery.v1', 'arm': self.config['arm'],
                   'model_call_index': model_call_index, 'plan_sha256': self.config['plan_sha256'],
                   'bank_sha256': self.config['bank']['bank_sha256'],
                   'source_task_id': self.selection['source_task_id'],
                   'procedure_body_sha256': fingerprint(self.selection['body']),
                   'added_utf8_bytes': len(prepared['addition'].encode()),
                   'request_sha256': fingerprint(request), 'provider_exposure': 'unknown'})

    def summary(self):
        return {'schema': SCHEMA, 'arm': self.config['arm'],
                'source_task_id': self.selection['source_task_id'], 'score': self.selection['score'],
                'retrieval_rule': self.selection['rule'], 'retrieval_seconds': self.retrieval_seconds,
                'body_sha256': fingerprint(self.selection['body']), 'submitted_calls': self.calls,
                'injection_submitted': self.delivered, 'adoption': None,
                'bank_sha256': self.config['bank']['bank_sha256']}
