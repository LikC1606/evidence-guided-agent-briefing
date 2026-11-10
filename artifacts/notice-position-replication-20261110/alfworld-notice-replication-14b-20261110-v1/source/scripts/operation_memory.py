"""Source-bound operational memory and observable use, without model dependencies.

Bindings establish which host-recorded events were cited. They do not certify a
draft's interpretation, successful transfer, adherence, or causal contribution.
"""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path
import re
import sys

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.fire_memory_conditions import evaluate

TRACE_SCHEMA = 'egab.operation_trace.v1'
DRAFT_SCHEMA = 'egab.operation_drafts.v1'
BANK_SCHEMA = 'egab.operation_bank.v1'
EVENT_SCHEMA = 'egab.operation_use.v1'
REPRESENTATIONS = ('rule', 'workflow', 'raw', 'compact')
ADVISORY = ('\n\nHISTORICAL OPERATION EXPERIENCE (optional advice):\n'
            'Use current-task parameters and observations. Source examples are not '
            'current evidence. All original actions remain legal.\n')


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    allow_nan=False).encode('utf-8')).hexdigest()


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _strings(value):
    return (isinstance(value, list) and bool(value) and all(_text(v) for v in value)
            and len(set(value)) == len(value))


def _read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def _write_new(path, value):
    with Path(path).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write('\n')


def _source_path(root, name):
    if not _text(name) or Path(name).is_absolute() or '..' in Path(name).parts:
        raise ValueError('source path must be relative and stay within source root')
    path = (Path(root) / name).resolve()
    if not path.is_relative_to(Path(root).resolve()):
        raise ValueError('source path escapes source root')
    return path


def _visible_event(event):
    """Only explicit host-visible action/observation fields can enter raw prompts."""
    if (not isinstance(event, dict) or not _text(event.get('event_id'))
            or event.get('visibility') != 'host_visible'):
        raise ValueError('source event must be explicitly host-visible')
    kind = event.get('kind')
    if kind == 'tool_result':
        if (not _text(event.get('tool')) or not isinstance(event.get('arguments'), dict)
                or event.get('status') not in ('completed', 'error')
                or 'observation' not in event):
            raise ValueError('tool_result needs an executed action and its observation')
        keys = ('event_id', 'kind', 'tool', 'arguments', 'observation', 'status')
    elif kind in ('observation', 'proposed_action'):
        keys = (('event_id', 'kind', 'observation') if kind == 'observation'
                else ('event_id', 'kind', 'tool', 'arguments'))
        if any(key not in event for key in keys):
            raise ValueError('incomplete source observation or proposal')
    else:
        raise ValueError('unsupported source event kind')
    return {key: deepcopy(event[key]) for key in keys}


def _load_trace(root, name):
    data = _source_path(root, name).read_bytes()
    trace = json.loads(data)
    if (not isinstance(trace, dict) or trace.get('schema') != TRACE_SCHEMA
            or trace.get('split') != 'development'
            or any(not _text(trace.get(k)) for k in
                   ('trace_id', 'task_id', 'task_group_id', 'environment_id'))
            or not isinstance(trace.get('events'), list)):
        raise ValueError('sources must be identified development traces')
    ids = [e.get('event_id') for e in trace['events'] if isinstance(e, dict)]
    if (len(ids) != len(trace['events']) or any(not _text(e) for e in ids)
            or len(set(ids)) != len(ids)):
        raise ValueError('trace event IDs must be nonempty and unique')
    return trace, _sha(data)


def _item_fields(item):
    """Validate the public operation contract, excluding source bindings."""
    if (not isinstance(item, dict)
            or any(not _text(item.get(k)) for k in
                   ('item_id', 'title', 'environment_id', 'expected_observation', 'abstain_if'))
            or item.get('kind') not in ('observed_workflow', 'hypothesis')
            or item.get('review_status') not in ('unreviewed', 'human_reviewed')
            or not _strings(item.get('phases')) or not _strings(item.get('required_tools'))
            or 'condition' not in item
            or not isinstance(item.get('steps'), list) or not item['steps']):
        raise ValueError('invalid operation item')
    minimum = item.get('min_remaining_actions')
    if minimum is not None and (type(minimum) is not int or minimum <= 0):
        raise ValueError('min_remaining_actions must be positive or null')
    for step in item['steps']:
        if (not isinstance(step, dict) or not _text(step.get('instruction'))
                or step.get('tool') not in item['required_tools']
                or not isinstance(step.get('parameter_sources'), dict)
                or any(not _text(k) or not _text(v) for k, v in step['parameter_sources'].items())
                or not isinstance(step.get('source_spans'), list) or not step['source_spans']):
            raise ValueError('each step needs a tool, parameter bindings and source spans')


def build_bank(drafts, source_root):
    """Bind each operation to exact, portable source events; retain hypotheses."""
    if (not isinstance(drafts, dict) or drafts.get('schema') != DRAFT_SCHEMA
            or not isinstance(drafts.get('items'), list)):
        raise ValueError('invalid operation drafts')
    items, seen, traces, trace_ids = [], set(), {}, {}
    fields = ('item_id', 'title', 'environment_id', 'kind', 'review_status', 'phases',
              'required_tools', 'condition', 'expected_observation', 'abstain_if')
    for draft in drafts['items']:
        _item_fields(draft)
        evaluate(draft['condition'], {})  # reject malformed condition trees at authoring
        if draft['item_id'] in seen:
            raise ValueError('duplicate operation item_id')
        seen.add(draft['item_id'])
        item = {k: deepcopy(draft[k]) for k in fields}
        item['min_remaining_actions'] = draft.get('min_remaining_actions')
        steps, tasks, groups, last_index = [], set(), set(), {}
        for step in draft['steps']:
            bound = {k: deepcopy(step[k]) for k in ('tool', 'instruction', 'parameter_sources')}
            bound['source_spans'] = []
            for span in step['source_spans']:
                if not isinstance(span, dict) or set(span) != {'path', 'event_id'}:
                    raise ValueError('draft source span needs path and event_id')
                name = span['path']
                if name not in traces:
                    traces[name] = _load_trace(source_root, name)
                trace, digest = traces[name]
                if trace_ids.setdefault(trace['trace_id'], name) != name:
                    raise ValueError('ambiguous trace_id across source paths')
                matches = [(i, e) for i, e in enumerate(trace['events'])
                           if e['event_id'] == span['event_id']]
                if len(matches) != 1:
                    raise ValueError('source event not found')
                index, event = matches[0]
                snapshot = _visible_event(event)
                if trace['environment_id'] != item['environment_id']:
                    raise ValueError('source environment mismatch')
                if item['kind'] == 'observed_workflow':
                    if snapshot['kind'] != 'tool_result' or snapshot['tool'] != step['tool']:
                        raise ValueError('observed step requires an actual matching tool result')
                    if index <= last_index.get(name, -1):
                        raise ValueError('observed steps must follow source execution order')
                    last_index[name] = index
                bound['source_spans'].append({
                    'path': name, 'trace_id': trace['trace_id'], 'trace_sha256': digest,
                    'task_id': trace['task_id'], 'task_group_id': trace['task_group_id'],
                    'event_id': snapshot['event_id'], 'event_index': index,
                    'event_sha256': fingerprint(snapshot), 'event': snapshot})
                tasks.add(trace['task_id'])
                groups.add(trace['task_group_id'])
            steps.append(bound)
        if item['kind'] == 'observed_workflow':
            source_sets = [{span['path'] for span in step['source_spans']} for step in steps]
            if any(paths != source_sets[0] for paths in source_sets):
                raise ValueError('each observed source trace must support the entire workflow')
        item.update(steps=steps, source_task_ids=sorted(tasks), source_group_ids=sorted(groups),
                    source_support='trace_bound', semantic_verification='not_established',
                    target_utility='unmeasured')
        item['content_sha256'] = fingerprint(item)
        items.append(item)
    bank = {'schema': BANK_SCHEMA, 'items': items}
    bank['bank_sha256'] = fingerprint(bank)
    validate_bank(bank)
    return bank


def validate_bank(bank):
    """Check content identity and internal bindings; audit reopens original files."""
    if (not isinstance(bank, dict) or bank.get('schema') != BANK_SCHEMA
            or not isinstance(bank.get('items'), list)
            or bank.get('bank_sha256') != fingerprint({k: v for k, v in bank.items()
                                                       if k != 'bank_sha256'})):
        raise ValueError('invalid bank or bank hash mismatch')
    seen = set()
    for item in bank['items']:
        _item_fields(item)
        if (item['item_id'] in seen or item.get('content_sha256') != fingerprint(
                {k: v for k, v in item.items() if k != 'content_sha256'})
                or item.get('source_support') != 'trace_bound'
                or item.get('semantic_verification') != 'not_established'
                or item.get('target_utility') != 'unmeasured'):
            raise ValueError('invalid item identity or evidence status')
        seen.add(item['item_id'])
        tasks, groups, last_index = set(), set(), {}
        for step in item['steps']:
            for span in step['source_spans']:
                if (not isinstance(span, dict)
                        or any(not _text(span.get(k)) for k in
                               ('path', 'trace_id', 'trace_sha256', 'task_id', 'task_group_id', 'event_id'))
                        or type(span.get('event_index')) is not int or span['event_index'] < 0
                        or not isinstance(span.get('event'), dict)
                        or span['event_id'] != span['event'].get('event_id')
                        or span.get('event_sha256') != fingerprint(span['event'])):
                    raise ValueError('invalid bound source span')
                snapshot = _visible_event(dict(span['event'], visibility='host_visible'))
                if snapshot != span['event']:
                    raise ValueError('unapproved raw source fields')
                if item['kind'] == 'observed_workflow':
                    if (snapshot['kind'] != 'tool_result' or snapshot['tool'] != step['tool']
                            or span['event_index'] <= last_index.get(span['path'], -1)):
                        raise ValueError('invalid observed source sequence')
                    last_index[span['path']] = span['event_index']
                tasks.add(span['task_id'])
                groups.add(span['task_group_id'])
        if item['kind'] == 'observed_workflow':
            source_sets = [{span['path'] for span in step['source_spans']} for step in item['steps']]
            if any(paths != source_sets[0] for paths in source_sets):
                raise ValueError('source traces do not support the entire workflow')
        if sorted(tasks) != item.get('source_task_ids') or sorted(groups) != item.get('source_group_ids'):
            raise ValueError('source isolation metadata does not match bindings')


def audit_bank(bank, source_root):
    errors, sources = [], {}
    try:
        validate_bank(bank)
        for item in bank['items']:
            evaluate(item['condition'], {})
            for step in item['steps']:
                for span in step['source_spans']:
                    name = span['path']
                    if name not in sources:
                        sources[name] = _load_trace(source_root, name)
                    trace, digest = sources[name]
                    if (digest != span['trace_sha256'] or trace['trace_id'] != span['trace_id']
                            or trace['task_id'] != span['task_id']
                            or trace['task_group_id'] != span['task_group_id']
                            or trace['environment_id'] != item['environment_id']
                            or _visible_event(trace['events'][span['event_index']]) != span['event']):
                        raise ValueError('source content or metadata changed: ' + name)
    except (ValueError, OSError, KeyError, IndexError, TypeError, RecursionError) as exc:
        errors.append(str(exc))
    return {'status': 'failed' if errors else 'ok', 'errors': errors,
            'source_files': len(sources),
            'bank_sha256': bank.get('bank_sha256') if isinstance(bank, dict) else None,
            'scope': 'Source correspondence only; semantic correctness and utility are unmeasured.'}


def render_item(item, format='rule'):
    """Every representation keeps the same prerequisites and completion guard."""
    if format not in REPRESENTATIONS:
        raise ValueError('unknown operation representation')
    json_options = {'ensure_ascii': False, 'sort_keys': True}
    if format == 'compact':
        json_options['separators'] = (',', ':')
    header = (f"{item['item_id']}: {item['title']}\n"
              f"Evidence: {item['kind']}; review: {item['review_status']}; utility unmeasured.\n"
              f"Phases: {', '.join(item['phases'])}; tools: {', '.join(item['required_tools'])}.\n"
              f"Prerequisite: {json.dumps(item['condition'], **json_options)}\n")
    if item['min_remaining_actions'] is not None or format != 'compact':
        header += f"Required remaining actions: {item['min_remaining_actions']}\n"
    if format == 'raw':
        events = [span['event'] for step in item['steps'] for span in step['source_spans']]
        body = 'Historical host-visible events:\n' + json.dumps(events, ensure_ascii=False, sort_keys=True)
    else:
        bindings_lines, lines, scoped_lines = [], [], []
        shared = {}
        shared_tool = None
        if format == 'compact' and len(item['steps']) > 1:
            shared = {key: value for key, value in item['steps'][0]['parameter_sources'].items()
                      if all(step['parameter_sources'].get(key) == value for step in item['steps'])}
            if shared:
                bindings_lines.append('Shared parameter bindings (all steps): ' + json.dumps(
                    shared, **json_options))
            tool = item['steps'][0]['tool']
            if all(step['tool'] == tool for step in item['steps']):
                shared_tool = tool
        for i, step in enumerate(item['steps'], 1):
            instruction = step['instruction']
            if format == 'compact':
                bindings = {key: value for key, value in step['parameter_sources'].items()
                            if key not in shared}
                if bindings:
                    instruction += '\n   Bind parameters: ' + json.dumps(bindings, **json_options)
            elif format == 'rule':
                instruction += '\n   Bind parameters: ' + json.dumps(step['parameter_sources'], ensure_ascii=False, sort_keys=True)
            else:
                instruction += '\n   Parameters: ' + '; '.join(f'{k}: {v}' for k, v in step['parameter_sources'].items())
            lines.append(f"{i}. {step['tool']}: {instruction}")
            if shared_tool:
                scoped_lines.append(f'{i}. {instruction}')
        body = '\n'.join(bindings_lines + lines)
        if shared_tool:
            scoped_body = '\n'.join([f'Tool for all steps: {shared_tool}', *bindings_lines, *scoped_lines])
            if len(scoped_body) < len(body):
                body = scoped_body
    return header + body + (f"\nCheck: {item['expected_observation']}\n"
                            f"Abstain/exit: {item['abstain_if']}")


def _tokens(text):
    return re.findall(r'\w+', text.casefold())


def _bm25(items, query):
    """Deterministic lexical retrieval, with no embeddings or learning calls."""
    docs = [Counter(_tokens(render_item(item, 'rule'))) for item in items]
    terms = sorted(set(_tokens(query)))
    lengths = [sum(doc.values()) for doc in docs]
    average = sum(lengths) / max(1, len(docs)) or 1
    document_frequency = Counter(term for doc in docs for term in doc)
    idfs = {term: math.log(1 + (len(docs) - document_frequency[term] + 0.5)
                          / (document_frequency[term] + 0.5)) for term in terms}
    scores = []
    for doc, length in zip(docs, lengths):
        score = 0.0
        for term in terms:
            frequency = doc[term]
            score += idfs[term] * frequency * 2.2 / (frequency + 1.2 * (0.25 + 0.75 * length / average))
        scores.append(score)
    return scores


def select_operation(bank, state, query, *, max_chars=4096, format='rule', condition_gate=True):
    """Select at most one full operation. Unknown prerequisites abstain this use."""
    return _select_operation(bank, state, query, max_chars=max_chars, format=format,
                             condition_gate=condition_gate)


def _select_operation(bank, state, query, *, max_chars, format, condition_gate,
                      score_cache=None, render_cache=None):
    validate_bank(bank)
    if (not isinstance(state, dict) or not isinstance(query, str)
            or type(max_chars) is not int or max_chars <= 0
            or format not in REPRESENTATIONS or type(condition_gate) is not bool):
        raise ValueError('invalid operation selection input')
    if score_cache is None:
        scores = _bm25(bank['items'], query)
    else:
        key = (bank['bank_sha256'], query)
        if score_cache.get('key') != key:
            scores = tuple(_bm25(bank['items'], query))
            # Cache only numbers, never mutable items or state-dependent choices.
            score_cache.clear()
            score_cache.update(key=key, scores=scores)
        scores = score_cache['scores']
    if render_cache is None:
        rendered_items = (ADVISORY + render_item(item, format) for item in bank['items'])
    else:
        key = (bank['bank_sha256'], format)
        if format == 'workflow':
            # Unlike JSON rendering, workflow preserves binding insertion order.
            # The sorted-key bank hash does not encode that presentation detail.
            key += (tuple(tuple(tuple(step['parameter_sources']) for step in item['steps'])
                          for item in bank['items']),)
        if render_cache.get('key') != key:
            rendered_items = tuple(ADVISORY + render_item(item, format) for item in bank['items'])
            # Only the latest format's immutable text; eligibility is never cached.
            render_cache.clear()
            render_cache.update(key=key, briefs=rendered_items)
        rendered_items = render_cache['briefs']
    ranked = sorted(zip(bank['items'], scores, rendered_items),
                    key=lambda row: (-row[1], row[0]['item_id']))
    decisions, selected, brief = [], None, ''
    for item, score, rendered in ranked:
        reason, trigger = None, None
        if any(not _text(state.get(k)) for k in ('task_id', 'task_group_id', 'environment_id', 'phase')):
            reason = 'unknown_host_context'
        elif state['task_id'] in item['source_task_ids'] or state['task_group_id'] in item['source_group_ids']:
            reason = 'source_target_overlap'
        elif item['environment_id'] != state['environment_id']:
            reason = 'environment_mismatch'
        elif item['kind'] != 'observed_workflow':
            reason = 'hypothesis_not_selectable'
        elif state['phase'] not in item['phases']:
            reason = 'phase_mismatch'
        elif (not isinstance(state.get('available_tools'), list)
              or not all(_text(t) for t in state['available_tools'])
              or not set(item['required_tools']).issubset(state['available_tools'])):
            reason = 'required_tool_unavailable_or_unknown'
        elif item['min_remaining_actions'] is not None:
            remaining = state.get('remaining_actions')
            if type(remaining) is not int or remaining < 0:
                reason = 'remaining_budget_unknown'
            elif remaining < item['min_remaining_actions']:
                reason = 'insufficient_remaining_budget'
        if reason is None and condition_gate:
            try:
                observations = state.get('observations', {})
                if not isinstance(observations, dict):
                    raise ValueError('invalid observations')
                trigger = evaluate(item['condition'], observations)
                if trigger is not True:
                    reason = 'condition_false' if trigger is False else 'condition_unknown'
            except (ValueError, TypeError, AttributeError, RecursionError):
                reason = 'invalid_condition_or_observation'
        if reason is None:
            if score <= 0:
                reason = 'no_lexical_match'
            elif len(rendered) > max_chars:
                reason = 'over_character_budget'
            elif selected is not None:
                reason = 'lower_ranked'
            else:
                reason, brief = 'selected', rendered
                selected = {'item_id': item['item_id'], 'content_sha256': item['content_sha256']}
        decisions.append({'item_id': item['item_id'], 'content_sha256': item['content_sha256'],
                          'score': score, 'trigger': trigger, 'reason': reason,
                          'rendered_chars': len(rendered)})
    return {'status': 'selected' if selected else 'fallback', 'selected': selected,
            'brief': brief, 'decisions': decisions, 'format': format,
            'condition_gate': condition_gate, 'bank_sha256': bank['bank_sha256']}


def render_advisory(prompt, selection):
    return prompt + selection['brief'] if selection['brief'] else prompt


class OperationRuntime:
    """Observe handoff to a delegate and host actions; never grant causal credit."""

    def __init__(self, bank, *, task_id, task_group_id, environment_id, query,
                 max_chars=4096, format='rule', condition_gate=True, sink=None,
                 split='unspecified', delivery='continuous'):
        validate_bank(bank)
        if any(not _text(v) for v in (task_id, task_group_id, environment_id)):
            raise ValueError('runtime needs identified host task/group/environment')
        if split not in ('development', 'evaluation', 'confirmation', 'unspecified'):
            raise ValueError('invalid runtime split')
        if delivery not in ('continuous', 'feedback'):
            raise ValueError('invalid operation delivery policy')
        self.bank = deepcopy(bank)
        self.context = {'task_id': task_id, 'task_group_id': task_group_id,
                        'environment_id': environment_id}
        self.query, self.max_chars = query, max_chars
        self.format, self.condition_gate, self.sink = format, condition_gate, sink
        self.split = split
        self.delivery = delivery
        self.events, self._calls = [], {}
        self.sink_errors = []
        self._pending_call_id = None
        self._active_call_id = None
        self._repair_event_id = None
        self._retrieval_cache = {}
        self._render_cache = {}

    def _emit(self, kind, **data):
        event = {'schema': EVENT_SCHEMA, 'event_id': f'e{len(self.events) + 1:06d}',
                 'kind': kind, **deepcopy(self.context), **deepcopy(data)}
        self.events.append(event)
        if self.sink is not None:
            try:
                self.sink(deepcopy(event))
            except Exception as exc:
                # Observational logging must not replace a host/tool exception.
                event['sink_error_type'] = type(exc).__name__
                self.sink_errors.append({'event_id': event['event_id'],
                                         'error_type': type(exc).__name__})
        return deepcopy(event)

    def _select(self, state):
        return _select_operation(self.bank, state, self.query, max_chars=self.max_chars,
                                 format=self.format, condition_gate=self.condition_gate,
                                 score_cache=self._retrieval_cache, render_cache=self._render_cache)

    def _render_prompt(self, prompt, selection):
        return render_advisory(prompt, selection)

    def prepare(self, prompt, state):
        if not isinstance(prompt, str) or not isinstance(state, dict):
            raise ValueError('prepare needs a prompt and host state')
        state = {**deepcopy(state), **self.context}
        self._pending_call_id = None
        selection = self._select(state)
        if self.delivery == 'feedback':
            # A host-confirmed interaction problem takes precedence over advice.
            # Keep evaluating eligibility; a later recovery must not revive stale
            # prerequisites, phases, tools or budgets.
            selection = deepcopy(selection)
            selection['delivery'] = {
                'policy': self.delivery,
                'status': 'paused' if self._repair_event_id else 'active',
                'feedback_event_id': self._repair_event_id,
            }
            if self._repair_event_id:
                for decision in selection['decisions']:
                    if decision['reason'] == 'selected':
                        decision['reason'] = 'host_interaction_repair'
                selection.update(status='fallback', selected=None, brief='',
                                 reason='host_interaction_repair')
        rendered = self._render_prompt(prompt, selection)
        original_hash = _sha(prompt.encode('utf-8'))
        prompt_hash = _sha(rendered.encode('utf-8'))
        call_id = f'c{len(self._calls) + 1:06d}'
        self._active_call_id = call_id
        self._calls[call_id] = {'selection': deepcopy(selection), 'prompt_sha256': prompt_hash,
                                'submitted': False, 'responded': False, 'consumed': False}
        self._emit('selected' if selection['selected'] else 'fallback',
                   call_id=call_id, selection=selection, state=state,
                   original_prompt_sha256=original_hash, prompt_sha256=prompt_hash)
        return {'call_id': call_id, 'prompt': rendered, 'selection': deepcopy(selection)}

    def submit(self, call_id):
        call = self._calls[call_id]
        if call['submitted']:
            raise ValueError('call already submitted')
        call['submitted'] = True
        return self._emit('delivered', call_id=call_id, selected=call['selection']['selected'],
                          prompt_sha256=call['prompt_sha256'],
                          advisory_sha256=_sha(call['selection']['brief'].encode('utf-8')),
                          exposure_scope='delegate_input', provider_exposure='unknown')

    def response(self, call_id, response, proposed_action=None, *, error_type=None):
        call = self._calls[call_id]
        if not call['submitted'] or call['responded']:
            raise ValueError('response requires one submitted, unanswered call')
        if proposed_action is not None:
            self._validate_action(proposed_action)
        if error_type is not None and proposed_action is not None:
            raise ValueError('failed model call cannot supply a proposal')
        call.update(responded=True, proposed_action=deepcopy(proposed_action),
                    response_failed=error_type is not None)
        if call_id == self._active_call_id:
            self._pending_call_id = call_id if proposed_action is not None else None
        return self._emit('proposed', call_id=call_id, selected=call['selection']['selected'],
                          response=response, proposed_action=proposed_action,
                          status='error' if error_type else 'returned', error_type=error_type,
                          current_for_action=call_id == self._active_call_id,
                          executed=False, adherence='unmeasured')

    @staticmethod
    def _validate_action(action):
        if (not isinstance(action, dict) or set(action) != {'tool', 'arguments'}
                or not _text(action['tool']) or not isinstance(action['arguments'], dict)):
            raise ValueError('action needs tool and arguments')

    @staticmethod
    def _validate_checks(checks):
        if checks is not None and (not isinstance(checks, dict) or any(
                not _text(k) or (v is not None and type(v) is not bool) for k, v in checks.items())):
            raise ValueError('host checks must be boolean or unknown')

    def action(self, call_id, action, observation, *, error_type=None, checks=None):
        self._validate_action(action)
        self._validate_checks(checks)
        selected = None
        if call_id is not None:
            call = self._calls[call_id]
            if (not call['responded'] or call['response_failed'] or call['consumed']
                    or call_id != self._pending_call_id
                    or call['proposed_action'] is None
                    or call['proposed_action']['tool'] != action['tool']
                    or any(k not in action['arguments'] or
                           fingerprint(action['arguments'][k]) != fingerprint(v) for k, v in
                           call['proposed_action']['arguments'].items())):
                raise ValueError('action does not match one unconsumed delivered proposal')
            call['consumed'] = True
            selected = call['selection']['selected']
        self._pending_call_id = None
        event = self._emit('executed', call_id=call_id, selected=selected, action=action,
                           observation=observation, status='error' if error_type else 'completed',
                           error_type=error_type, checks=checks, executed=True,
                           adherence='unmeasured', causal_credit='unmeasured')
        if self.delivery == 'feedback':
            ready = checks.get('interaction_ready') if checks else None
            if error_type is not None or ready is False:
                self._repair_event_id = event['event_id']
            elif ready is True:
                self._repair_event_id = None
        return event

    def source_trace(self, trace_id):
        """Export actual actions for future development drafts; never auto-extract."""
        if not _text(trace_id):
            raise ValueError('trace_id required')
        events = [{'event_id': event['event_id'], 'kind': 'tool_result',
                   'visibility': 'host_visible', **deepcopy(event['action']),
                   'observation': deepcopy(event['observation']), 'status': event['status']}
                  for event in self.events if event['kind'] == 'executed']
        return {'schema': TRACE_SCHEMA, 'trace_id': trace_id, **deepcopy(self.context),
                'split': self.split, 'events': events}


def demo(out):
    """Exercise the real adapter with a tiny local protocol, without a model/API."""
    import types
    from scripts.fire_operation_adapter import ObservedOperationModel, bind_core

    out = Path(out)
    root = Path(__file__).resolve().parents[1]
    fixtures = root / 'examples' / 'operation-memory'
    if not fixtures.is_dir():
        fixtures = Path(sys.prefix) / 'examples' / 'operation-memory'
    inputs = {name: _read(fixtures / name) for name in ('trace.json', 'drafts.json', 'state.json')}
    out.mkdir()  # an existing output, even an empty directory, is never overwritten
    for name, data in inputs.items():
        _write_new(out / name, data)
    bank = build_bank(inputs['drafts.json'], out)
    state = inputs['state.json']
    _write_new(out / 'bank.json', bank)
    audit = audit_bank(bank, out)
    runtime = OperationRuntime(bank, task_id=state['task_id'], task_group_id=state['task_group_id'],
                               environment_id=state['environment_id'], query='search primary records',
                               split='development')

    class LocalModel:
        def __init__(self):
            self.prompts = []

        def generate(self, prompt):
            self.prompts.append(prompt)
            return (json.dumps({'search_query': 'current entity primary records'}
                               if len(self.prompts) == 1 else {'final_answer': 'true'}),
                    {'input_tokens': 0, 'output_tokens': 0})

    core = types.ModuleType('local_fire_protocol')
    core.json = json
    core.types = types
    exec('def final_answer_or_next_search(prompt, model):\n'
         '    return json.loads(model.generate(prompt)[0])\n'
         'def must_get_final_answer(prompt, model):\n'
         '    return json.loads(model.generate(prompt)[0])\n'
         'def verify_atomic_claim(claim, model):\n'
         '    decision = final_answer_or_next_search(claim, model)\n'
         '    call_search(decision["search_query"])\n'
         '    answer = must_get_final_answer(claim, model)["final_answer"]\n'
         '    return types.SimpleNamespace(answer=answer), [], []\n', core.__dict__)
    delegate = LocalModel()
    model = ObservedOperationModel(delegate, runtime, json.loads,
                                   host_state=lambda: {'observations': state['observations']})
    bound = bind_core(core, model, lambda query, **kwargs: [{'snippet': 'Synthetic observation.'}])
    verdict = bound.verify_atomic_claim('Synthetic claim: inspect primary records', model)[0].answer
    selections = {format: select_operation(bank, state, 'search primary records', format=format)
                  for format in ('rule', 'workflow', 'raw')}
    unknown = deepcopy(state)
    unknown['observations'] = {}
    fallback = select_operation(bank, unknown, 'search primary records')
    _write_new(out / 'audit.json', audit)
    _write_new(out / 'selections.json', selections)
    _write_new(out / 'fallback.json', fallback)
    _write_new(out / 'events.json', runtime.events)
    _write_new(out / 'requests.json', delegate.prompts)
    _write_new(out / 'executed-trace.json', runtime.source_trace('synthetic-demo-target'))
    report = {'status': 'ok', 'synthetic': True, 'model_calls': len(delegate.prompts),
              'verdict': verdict, 'source_audit': audit['status'],
              'unknown_state_fallback': fallback['status'] == 'fallback',
              'performance_improvement': 'unmeasured'}
    _write_new(out / 'report.json', report)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    build = commands.add_parser('build', help='Bind drafts to observed development actions')
    build.add_argument('--sources', type=Path, required=True)
    build.add_argument('--drafts', type=Path, required=True)
    build.add_argument('--out', type=Path, required=True)
    audit = commands.add_parser('audit', help='Recheck bound source files and content hashes')
    audit.add_argument('--sources', type=Path, required=True)
    audit.add_argument('--bank', type=Path, required=True)
    select = commands.add_parser('select', help='Offline host-state selection; no model calls')
    select.add_argument('--bank', type=Path, required=True)
    select.add_argument('--state', type=Path, required=True)
    select.add_argument('--query', required=True)
    select.add_argument('--format', choices=REPRESENTATIONS, default='rule')
    select.add_argument('--max-chars', type=int, default=4096)
    select.add_argument('--no-condition-gate', action='store_true')
    sample = commands.add_parser('demo', help='Run a local synthetic adapter demo')
    sample.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'build':
            bank = build_bank(_read(args.drafts), args.sources)
            _write_new(args.out, bank)
            result = {'status': 'ok', 'items': len(bank['items']), 'bank_sha256': bank['bank_sha256']}
        elif args.command == 'audit':
            result = audit_bank(_read(args.bank), args.sources)
        elif args.command == 'select':
            result = select_operation(_read(args.bank), _read(args.state), args.query,
                                      format=args.format, max_chars=args.max_chars,
                                      condition_gate=not args.no_condition_gate)
        else:
            result = demo(args.out)
    except (ValueError, OSError, TypeError, KeyError, RecursionError) as exc:
        print(json.dumps({'status': 'failed', 'error': str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    return 1 if result.get('status') == 'failed' else 0


if __name__ == '__main__':
    raise SystemExit(main())
