import copy
import inspect
import json
from pathlib import Path
import types
import unittest

from scripts.fire_operation_adapter import ObservedOperationModel, bind_core


class RecordingRuntime:
    def __init__(self):
        self.events = []
        self.prepared = []

    def prepare(self, prompt, state):
        call_id = f'call-{len(self.prepared) + 1}'
        self.prepared.append({'call_id': call_id, 'prompt': prompt, 'state': copy.deepcopy(state)})
        self.events.append({'kind': 'prepare', 'call_id': call_id})
        return {'call_id': call_id, 'prompt': prompt + '\nSelected operation.', 'selection': {}}

    def submit(self, call_id):
        self.events.append({'kind': 'submit', 'call_id': call_id})

    def response(self, call_id, response, proposed_action=None, *, error_type=None):
        self.events.append({'kind': 'response', 'call_id': call_id, 'response': response,
                            'proposed_action': proposed_action, 'error_type': error_type})

    def action(self, call_id, action, observation, *, error_type=None, checks=None):
        event = {'kind': 'action', 'call_id': call_id, 'action': action,
                 'observation': observation, 'error_type': error_type, 'checks': checks}
        self.events.append(event)
        return event

    @property
    def actions(self):
        return [event for event in self.events if event['kind'] == 'action']


class ScriptedDelegate:
    def __init__(self, runtime, responses):
        self.runtime = runtime
        self.responses = iter(responses)
        self.prompts = []
        self.client = object()

    def generate(self, prompt):
        self.prompts.append(prompt)
        self.runtime.events.append({'kind': 'delegate'})
        response = next(self.responses)
        if isinstance(response, BaseException):
            raise response
        if isinstance(response, tuple):
            return response
        return response, {'input_tokens': 7, 'output_tokens': 3}


def make_model(responses, **kwargs):
    runtime = RecordingRuntime()
    delegate = ScriptedDelegate(runtime, responses)
    return ObservedOperationModel(delegate, runtime, json.loads, **kwargs), runtime, delegate


def make_core():
    """A local FIRE-shaped loop: no upstream import, model API, search or encoder."""
    core = types.ModuleType('tiny_fire')
    core.__dict__.update(json=json, types=types, on_accept=lambda: None, accepted_override=None)
    exec('''
def call_search(query, **kwargs):
    raise AssertionError('original search must never run')

def final_answer_or_next_search(claim, model):
    response, usage = model.generate('decision: ' + claim)
    return json.loads(response), usage

def must_get_final_answer(claim, model):
    response, usage = model.generate('forced: ' + claim)
    return json.loads(response), usage

def verify_atomic_claim(claim, model, max_steps=2):
    searches, usages = [], []
    for _ in range(max_steps):
        payload, usage = final_answer_or_next_search(claim, model)
        usages.append(usage)
        if 'final_answer' in payload:
            on_accept()
            answer = accepted_override if accepted_override is not None else payload['final_answer']
            return types.SimpleNamespace(answer=answer), searches, usages
        searches.append(call_search(payload['search_query']))
    payload, usage = must_get_final_answer(claim, model)
    usages.append(usage)
    on_accept()
    answer = accepted_override if accepted_override is not None else payload['final_answer']
    return types.SimpleNamespace(answer=answer), searches, usages
''', core.__dict__)
    return core


def make_keyword_core():
    core = types.ModuleType('keyword_fire')
    core.__dict__.update(json=json, types=types)
    exec('''
def call_search(search_query, *, search_postamble=''):
    return search_query + search_postamble

def final_answer_or_next_search(atomic_claim, past_searches, model):
    return model.generate('decision: ' + atomic_claim)

def must_get_final_answer(atomic_fact, searches, model):
    return model.generate('forced: ' + atomic_fact)

def verify_atomic_claim(atomic_claim, rater, max_steps=1):
    response, usage = must_get_final_answer(atomic_fact=atomic_claim, searches=[], model=rater)
    return types.SimpleNamespace(answer=json.loads(response)['final_answer']), {}, usage
''', core.__dict__)
    return core


class FireOperationAdapterTests(unittest.TestCase):
    def test_handoff_precedes_delegate_and_response_usage_are_preserved(self):
        response = '{"search_query":"exact query"}'
        usage = {'input_tokens': 9, 'custom': object()}
        result = (response, usage)
        model, runtime, delegate = make_model([result])
        self.assertIs(model.generate('Original FIRE prompt'), result)
        self.assertEqual(delegate.prompts, ['Original FIRE prompt\nSelected operation.'])
        self.assertEqual([event['kind'] for event in runtime.events],
                         ['prepare', 'submit', 'delegate', 'response'])
        self.assertEqual(runtime.events[-1]['proposed_action'],
                         {'tool': 'search', 'arguments': {'query': 'exact query'}})
        self.assertEqual(runtime.actions, [])
        self.assertIs(model.client, delegate.client)

    def test_native_keywords_are_forwarded_to_all_host_functions(self):
        model, runtime, delegate = make_model([
            '{"search_query":"query"}', '{"final_answer":"False"}', '{"final_answer":"True"}',
        ])
        core = make_keyword_core()
        local = bind_core(core, model, core.call_search)
        decision = local.final_answer_or_next_search(atomic_claim='claim', past_searches=[], model=model)
        self.assertEqual(decision[0], '{"search_query":"query"}')
        final = local.must_get_final_answer(atomic_fact='claim', searches=[], model=model)
        self.assertEqual(final[0], '{"final_answer":"False"}')
        self.assertEqual(runtime.actions, [])
        result = local.verify_atomic_claim(atomic_claim='claim', rater=model, max_steps=0)
        self.assertEqual(result[0].answer, 'True')
        self.assertEqual([row['state']['phase'] for row in runtime.prepared],
                         ['decision', 'forced', 'forced'])
        self.assertEqual(len(delegate.prompts), 3)
        self.assertEqual(runtime.actions[-1]['action']['tool'], 'final_answer')
        for name in ('final_answer_or_next_search', 'must_get_final_answer', 'verify_atomic_claim'):
            self.assertEqual(list(inspect.signature(getattr(local, name)).parameters),
                             list(inspect.signature(getattr(core, name)).parameters))

    def test_native_search_query_keyword_preserves_callback_and_matches_proposal(self):
        model, runtime, _ = make_model(['{"search_query":"exact"}'])
        calls = []

        def search(search_query, *, search_postamble=''):
            calls.append((search_query, search_postamble))
            return search_query + search_postamble

        local = bind_core(make_keyword_core(), model, search)
        model.generate('prompt')
        self.assertEqual(local.call_search(search_query='exact', search_postamble=' site:example.org'),
                         'exact site:example.org')
        self.assertEqual(calls, [('exact', ' site:example.org')])
        self.assertEqual(runtime.actions[0]['call_id'], 'call-1')
        self.assertEqual(runtime.actions[0]['action']['arguments'], {
            'query': 'exact', 'search_query': 'exact', 'search_postamble': ' site:example.org'})
        self.assertEqual(list(inspect.signature(local.call_search).parameters),
                         list(inspect.signature(search).parameters))

    def test_existing_query_keyword_still_reaches_callback_unchanged(self):
        model, runtime, _ = make_model(['{"search_query":"exact"}'])
        local = bind_core(make_core(), model, lambda query: query)
        model.generate('prompt')
        self.assertEqual(local.call_search(query='exact'), 'exact')
        self.assertEqual(runtime.actions[0]['call_id'], 'call-1')
        self.assertEqual(runtime.actions[0]['action']['arguments'], {'query': 'exact'})

    def test_real_search_result_and_arguments_are_preserved(self):
        model, runtime, _ = make_model(['{"search_query":"  exact query  "}'])
        result = {'organic': [{'snippet': 'Raw observation.'}]}
        calls = []

        def search(*args, **kwargs):
            calls.append((args, kwargs))
            return result

        local = bind_core(make_core(), model, search)
        model.generate('prompt')
        self.assertIs(local.call_search('  exact query  ', 2, locale='en'), result)
        self.assertEqual(calls, [(('  exact query  ', 2), {'locale': 'en'})])
        self.assertIs(runtime.actions[0]['observation'], result)
        self.assertEqual(runtime.actions[0]['call_id'], 'call-1')
        self.assertEqual(runtime.actions[0]['action'], {'tool': 'search', 'arguments': {
            'query': '  exact query  ', 'positional_args': [2], 'locale': 'en'}})

    def test_duplicate_query_is_associated_only_once(self):
        model, runtime, _ = make_model(['{"search_query":"same"}'])
        local = bind_core(make_core(), model, lambda query: 'Observed ' + query)
        model.generate('prompt')
        local.call_search('same')
        local.call_search('same')
        self.assertEqual([event['call_id'] for event in runtime.actions], ['call-1', None])

    def test_mismatch_discards_association_before_later_matching_query(self):
        model, runtime, _ = make_model(['{"search_query":"intended"}'])
        local = bind_core(make_core(), model, lambda query: query)
        model.generate('prompt')
        local.call_search('other')
        local.call_search('intended')
        self.assertEqual([event['call_id'] for event in runtime.actions], [None, None])

    def test_failed_search_is_recorded_and_consumes_association(self):
        class SearchUnavailable(BaseException):
            pass

        error = SearchUnavailable('original failure')
        responses = iter([error, 'Recovered observation.'])

        def search(query):
            result = next(responses)
            if isinstance(result, BaseException):
                raise result
            return result

        model, runtime, _ = make_model(['{"search_query":"query"}'])
        local = bind_core(make_core(), model, search)
        model.generate('prompt')
        with self.assertRaises(SearchUnavailable) as caught:
            local.call_search('query')
        self.assertIs(caught.exception, error)
        self.assertEqual(local.call_search('query'), 'Recovered observation.')
        self.assertEqual([event['call_id'] for event in runtime.actions], ['call-1', None])
        self.assertEqual(runtime.actions[0]['error_type'], 'SearchUnavailable')
        self.assertIsNone(runtime.actions[0]['observation'])

    def test_invalid_or_ambiguous_new_response_cannot_reuse_older_proposal(self):
        invalid = ['not JSON', '[]', '{}', '{"search_query":""}',
                   '{"search_query":5}', '{"final_answer":"unknown"}',
                   '{"search_query":"old","final_answer":null}']
        for response in invalid:
            with self.subTest(response=response):
                model, runtime, delegate = make_model(['{"search_query":"old"}', response])
                local = bind_core(make_core(), model, lambda query: 'Observed.')
                model.generate('first')
                result = model.generate('second')
                self.assertEqual(result[0], response)
                self.assertEqual(len(delegate.prompts), 2)
                self.assertIsNone(runtime.events[-1]['proposed_action'])
                local.call_search('old')
                self.assertIsNone(runtime.actions[0]['call_id'])

    def test_provider_failure_is_preserved_and_clears_pending_proposal(self):
        class ProviderUnavailable(BaseException):
            pass

        error = ProviderUnavailable('original failure')
        model, runtime, _ = make_model(['{"search_query":"old"}', error])
        local = bind_core(make_core(), model, lambda query: 'Observed.')
        model.generate('first')
        with self.assertRaises(ProviderUnavailable) as caught:
            model.generate('second')
        self.assertIs(caught.exception, error)
        self.assertEqual(runtime.events[-1]['error_type'], 'ProviderUnavailable')
        self.assertIsNone(runtime.events[-1]['response'])
        local.call_search('old')
        self.assertIsNone(runtime.actions[0]['call_id'])

    def test_new_call_and_phase_boundary_do_not_keep_prior_proposals(self):
        model, runtime, _ = make_model(['{"search_query":"old"}', '{"search_query":"new"}'])
        local = bind_core(make_core(), model, lambda query: query)
        model.generate('first')
        model.generate('second')
        local.call_search('old')
        local.call_search('new')
        self.assertEqual([event['call_id'] for event in runtime.actions], [None, None])
        model, runtime, _ = make_model(['{"search_query":"old"}'])
        local = bind_core(make_core(), model, lambda query: query)
        model.generate('first')
        model.set_phase('forced')
        local.call_search('old')
        self.assertIsNone(runtime.actions[0]['call_id'])

    def test_host_final_is_recorded_after_return_with_only_acceptance_observation(self):
        model, runtime, _ = make_model(['{"final_answer":"True","reasoning":"model claim"}'])
        core = make_core()
        core.on_accept = lambda: self.assertEqual(runtime.actions, [])
        local = bind_core(core, model, lambda query: self.fail('unexpected search'))
        result = local.verify_atomic_claim('Example claim.', model)
        self.assertEqual(result[0].answer, 'True')
        self.assertEqual(runtime.actions, [{
            'kind': 'action', 'call_id': 'call-1',
            'action': {'tool': 'final_answer', 'arguments': {'answer': 'true'}},
            'observation': {'accepted': True}, 'error_type': None,
            'checks': {'host_accepted_final': True},
        }])

    def test_different_host_verdict_is_not_associated_with_model_proposal(self):
        model, runtime, _ = make_model(['{"final_answer":"True"}'])
        core = make_core()
        core.accepted_override = 'False'
        result = bind_core(core, model, lambda query: query).verify_atomic_claim('claim', model)
        self.assertEqual(result[0].answer, 'False')
        self.assertIsNone(runtime.actions[0]['call_id'])
        self.assertEqual(runtime.actions[0]['action']['arguments'], {'answer': 'false'})

    def test_invalid_or_missing_returned_answer_is_not_accepted(self):
        for answer in ('unknown', None, ' true '):
            with self.subTest(answer=answer):
                model, runtime, _ = make_model([json.dumps({'final_answer': answer})])
                local = bind_core(make_core(), model, lambda query: query)
                local.verify_atomic_claim('claim', model)
                self.assertEqual(runtime.actions, [])

    def test_exception_before_verify_returns_cannot_confirm_final(self):
        model, runtime, _ = make_model(['{"final_answer":"True"}'])
        core = make_core()
        error = RuntimeError('host rejected result')

        def reject():
            raise error

        core.on_accept = reject
        local = bind_core(core, model, lambda query: query)
        with self.assertRaises(RuntimeError) as caught:
            local.verify_atomic_claim('claim', model)
        self.assertIs(caught.exception, error)
        self.assertEqual(runtime.actions, [])
        self.assertIsNone(model._pending)

    def test_native_loop_keeps_search_budget_forced_final_and_usage(self):
        usage1, usage2 = {'tokens': 3}, {'tokens': 5}
        model, runtime, delegate = make_model([
            ('{"search_query":"question"}', usage1), ('{"final_answer":"False"}', usage2),
        ])
        observation = 'Observed public passage.'
        local = bind_core(make_core(), model, lambda query: observation)
        answer, searches, usages = local.verify_atomic_claim('claim', model, max_steps=1)
        self.assertEqual(answer.answer, 'False')
        self.assertEqual(searches, [observation])
        self.assertIs(usages[0], usage1)
        self.assertIs(usages[1], usage2)
        self.assertEqual(len(delegate.prompts), 2)
        self.assertEqual([row['state'] for row in runtime.prepared], [
            {'phase': 'decision', 'available_tools': ['search', 'final_answer'],
             'observations': {}, 'remaining_actions': None},
            {'phase': 'forced', 'available_tools': ['final_answer'],
             'observations': {}, 'remaining_actions': None},
        ])
        self.assertEqual([event['action']['tool'] for event in runtime.actions],
                         ['search', 'final_answer'])
        self.assertEqual([event['call_id'] for event in runtime.actions], ['call-1', 'call-2'])

    def test_explicit_host_state_cannot_override_phase_or_add_forced_search(self):
        state = {'phase': 'decision', 'available_tools': ['search', 'final_answer'],
                 'observations': {'knowledge_empty': True}, 'remaining_actions': 0,
                 'private_label': 'ignored'}
        model, runtime, _ = make_model(['{"final_answer":"False"}'], host_state=lambda: state)
        local = bind_core(make_core(), model, lambda query: query)
        local.verify_atomic_claim('claim', model, max_steps=0)
        self.assertEqual(runtime.prepared[0]['state'], {
            'phase': 'forced', 'available_tools': ['final_answer'],
            'observations': {'knowledge_empty': True}, 'remaining_actions': 0,
        })
        self.assertEqual(state['available_tools'], ['search', 'final_answer'])

    def test_binding_is_task_local_and_does_not_mutate_shared_core(self):
        core = make_core()
        originals = dict(core.__dict__)
        model_a, runtime_a, _ = make_model(['{"search_query":"a"}', '{"final_answer":"True"}'])
        model_b, runtime_b, _ = make_model(['{"final_answer":"False"}'])
        calls = []
        local_a = bind_core(core, model_a, lambda query: calls.append(('a', query)) or 'A')
        local_b = bind_core(core, model_b, lambda query: calls.append(('b', query)) or 'B')
        self.assertEqual(local_b.verify_atomic_claim('B', model_b)[0].answer, 'False')
        self.assertEqual(local_a.verify_atomic_claim('A', model_a)[0].answer, 'True')
        self.assertEqual(calls, [('a', 'a')])
        self.assertEqual(len(runtime_a.actions), 2)
        self.assertEqual(len(runtime_b.actions), 1)
        self.assertEqual(core.__dict__, originals)

    def test_real_runtime_records_search_kwargs_and_exception_without_reusing_proposal(self):
        from scripts.operation_memory import OperationRuntime, build_bank

        source = Path(__file__).resolve().parents[1] / 'examples/operation-memory'
        bank = build_bank(json.loads((source / 'drafts.json').read_text()), source)
        runtime = OperationRuntime(
            bank, task_id='adapter-target', task_group_id='adapter-target-group',
            environment_id='fire-protocol-v1', query='Search primary records',
        )
        responses = iter(['{"search_query":"first"}', '{"search_query":"second"}'])
        delegate = types.SimpleNamespace(generate=lambda prompt: (next(responses), {}))
        model = ObservedOperationModel(delegate, runtime, json.loads, host_state=lambda: {
            'observations': {'needs_primary_lookup': True}})
        result = {'organic': [{'snippet': 'Observed primary record.'}]}
        error = OSError('original search failure')
        outcomes = iter([result, error, result])

        def search(query, **kwargs):
            observation = next(outcomes)
            if isinstance(observation, BaseException):
                raise observation
            return observation

        local = bind_core(make_core(), model, search)
        local.final_answer_or_next_search('claim', model)
        self.assertIs(local.call_search('first', locale='en'), result)
        local.final_answer_or_next_search('claim', model)
        with self.assertRaises(OSError) as caught:
            local.call_search('second', locale='en')
        self.assertIs(caught.exception, error)
        self.assertIs(local.call_search('second', locale='en'), result)
        events = [event for event in runtime.events if event['kind'] == 'executed']
        self.assertEqual([event['call_id'] for event in events], ['c000001', 'c000002', None])
        self.assertEqual([event['status'] for event in events], ['completed', 'error', 'completed'])
        self.assertEqual(events[0]['action']['arguments'], {'query': 'first', 'locale': 'en'})
        self.assertEqual(events[0]['selected']['item_id'], 'primary-record-lookup')
        self.assertEqual(events[0]['observation'], result)
        self.assertEqual(events[1]['error_type'], 'OSError')
        self.assertIsNone(events[1]['observation'])
        self.assertIsNone(events[2]['selected'])
        self.assertTrue(all(event['adherence'] == 'unmeasured' for event in events))
        self.assertTrue(all(event['causal_credit'] == 'unmeasured' for event in events))

    def test_real_runtime_forced_loop_falls_back_to_original_prompt_and_accepts_final(self):
        from scripts.operation_memory import OperationRuntime, build_bank

        source = Path(__file__).resolve().parents[1] / 'examples/operation-memory'
        bank = build_bank(json.loads((source / 'drafts.json').read_text()), source)
        runtime = OperationRuntime(
            bank, task_id='adapter-target', task_group_id='adapter-target-group',
            environment_id='fire-protocol-v1', query='Search primary records',
        )
        prompts, usage = [], {'input_tokens': 2, 'output_tokens': 1}

        def generate(prompt):
            prompts.append(prompt)
            return '{"final_answer":"False"}', usage

        model = ObservedOperationModel(
            types.SimpleNamespace(generate=generate), runtime, json.loads,
            host_state=lambda: {'observations': {'needs_primary_lookup': True},
                                'remaining_actions': 0},
        )
        local = bind_core(make_core(), model, lambda query: self.fail('unexpected search'))
        answer, searches, usages = local.verify_atomic_claim('claim', model, max_steps=0)
        self.assertEqual(answer.answer, 'False')
        self.assertEqual(searches, [])
        self.assertIs(usages[0], usage)
        self.assertEqual(prompts, ['forced: claim'])
        self.assertEqual([event['kind'] for event in runtime.events],
                         ['fallback', 'delivered', 'proposed', 'executed'])
        self.assertEqual(runtime.events[0]['state']['phase'], 'forced')
        self.assertEqual(runtime.events[0]['selection']['status'], 'fallback')
        self.assertEqual(runtime.events[1]['exposure_scope'], 'delegate_input')
        self.assertEqual(runtime.events[-1]['action'],
                         {'tool': 'final_answer', 'arguments': {'answer': 'false'}})
        self.assertEqual(runtime.events[-1]['checks'], {'host_accepted_final': True})
        self.assertIsNone(runtime.events[-1]['selected'])

    def test_persistence_failure_does_not_hide_provider_or_search_exception(self):
        from scripts.operation_memory import OperationRuntime, build_bank

        def failed_sink(event):
            raise ValueError('Log storage unavailable')

        bank = build_bank({'schema': 'egab.operation_drafts.v1', 'items': []}, '.')
        for origin in ('provider', 'search'):
            with self.subTest(origin=origin):
                runtime = OperationRuntime(
                    bank, task_id='target', task_group_id='target-group',
                    environment_id='test', query='query', sink=failed_sink,
                )
                error = OSError('Original ' + origin + ' failure')

                def generate(prompt):
                    if origin == 'provider':
                        raise error
                    return '{"search_query":"query"}', {}

                def search(query):
                    raise error

                model = ObservedOperationModel(types.SimpleNamespace(generate=generate), runtime, json.loads)
                local = bind_core(make_core(), model, search)
                with self.assertRaises(OSError) as caught:
                    local.verify_atomic_claim('claim', model)
                self.assertIs(caught.exception, error)
                self.assertTrue(runtime.sink_errors)
                self.assertEqual(runtime.events[-1]['error_type'], 'OSError')
                self.assertEqual(runtime.events[-1]['sink_error_type'], 'ValueError')


if __name__ == '__main__':
    unittest.main()
