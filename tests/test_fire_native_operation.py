"""Optional fixed-source FIRE protocol regression with offline dependency fixtures.

Set EGAB_FIRE_SOURCE_ROOT to an external checkout containing the exact source
files named in provenance.json. No upstream source is distributed in this repo.
Only dependency imports and encoder initialization are removed from the core;
its function bodies, dataclasses, constants, parser and retry loops are original.
"""
from __future__ import annotations

import ast
from contextlib import contextmanager, redirect_stdout
import dataclasses
import hashlib
import io
import itertools
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

from scripts.fire_operation_adapter import ObservedOperationModel, bind_core
from scripts.operation_memory import OperationRuntime, build_bank


FIXTURE = Path(__file__).parent / 'fixtures/fire-cd7cb4a'
PROVENANCE = json.loads((FIXTURE / 'provenance.json').read_text())
_MODULE_IDS = itertools.count()


def _source(root, name):
    path = Path(root) / name
    source = path.read_bytes()
    if hashlib.sha256(source).hexdigest() != PROVENANCE['files'][name]['sha256']:
        raise ValueError(f'FIRE source hash mismatch: {name}')
    return ast.parse(source.decode('utf-8'), filename=str(path)), str(path)


def _compile(tree, filename, namespace):
    exec(compile(tree, filename, 'exec', dont_inherit=True), namespace)


@contextmanager
def native_core(source_root, *, observations=None, failures=None):
    """Load hash-checked native functions with equality/search fixtures only."""
    observations = observations or {}
    failures = failures or {}
    searches, similarities = [], []

    class Embedding:
        def __init__(self, value):
            self.value = value

        def to(self, device):
            return self

    class Encoder:
        def encode(self, value, convert_to_tensor):
            return Embedding(value)

    class Scalar:
        def __init__(self, value):
            self.value = value

        def item(self):
            return self.value

    def cos_sim(left, right):
        similarities.append({'new': left.value, 'previous': list(right.value)})
        return [[Scalar(float(left.value == value)) for value in right.value]]

    class SearchFixture:
        def __init__(self, key, k):
            self.k = k

        def run(self, query, **kwargs):
            searches.append({'query': query, 'k': self.k, 'kwargs': kwargs})
            if query in failures:
                raise failures[query]
            return observations.get(query, 'Observed public passage: ' + query)

    utils = types.ModuleType('native_fire_fixture_utils')
    utils.__dict__.update(json=json, re=re)
    tree, filename = _source(source_root, 'common/utils.py')
    tree.body = [node for node in tree.body if isinstance(node, ast.FunctionDef)
                 and node.name in ('strip_string', 'extract_json_from_output')]
    _compile(tree, filename, utils.__dict__)

    config = types.ModuleType('native_fire_fixture_config')
    tree, filename = _source(source_root, 'eval/fire/config.py')
    tree.body = [node for node in tree.body if not isinstance(node, (ast.Import, ast.ImportFrom))]
    _compile(tree, filename, config.__dict__)

    core = types.ModuleType(f'egab_native_fire_fixture_{next(_MODULE_IDS)}')
    core.__dict__.update(
        modeling=types.SimpleNamespace(Model=object),
        shared_config=types.SimpleNamespace(serper_api_key='offline-fixture-key'),
        utils=utils, fire_config=config,
        torch=types.SimpleNamespace(device=lambda device: device),
        sbert_model=Encoder(), util=types.SimpleNamespace(cos_sim=cos_sim),
        query_serper=types.SimpleNamespace(SerperAPI=SearchFixture), SerperAPI=SearchFixture,
    )
    tree, filename = _source(source_root, 'eval/fire/verify_atomic_claim.py')
    kept = []
    for node in tree.body:
        if isinstance(node, ast.Import) and [alias.name for alias in node.names] != ['dataclasses']:
            continue
        if isinstance(node, ast.ImportFrom) and node.module != 'typing':
            continue
        if isinstance(node, ast.Assign) and any(
                isinstance(target, ast.Name) and target.id in ('device', 'sbert_model')
                for target in node.targets):
            continue
        kept.append(node)
    tree.body = kept
    sys.modules[core.__name__] = core
    try:
        _compile(tree, filename, core.__dict__)
        yield core, searches, similarities
    finally:
        sys.modules.pop(core.__name__, None)


class ScriptedModel:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.prompts, self.usages = [], []

    def generate(self, prompt):
        self.prompts.append(prompt)
        response = next(self.responses)
        if isinstance(response, BaseException):
            raise response
        usage = {'input_tokens': 10 * len(self.prompts), 'output_tokens': len(self.prompts)}
        self.usages.append(usage)
        return response, usage


@unittest.skipUnless(os.environ.get('EGAB_FIRE_SOURCE_ROOT'),
                     'Set EGAB_FIRE_SOURCE_ROOT to hash-checked external FIRE cd7cb4a sources')
class NativeFireOperationTests(unittest.TestCase):
    def setUp(self):
        self.source_root = Path(os.environ['EGAB_FIRE_SOURCE_ROOT'])
        self.bank = build_bank({'schema': 'egab.operation_drafts.v1', 'items': []}, '.')

    def runtime(self):
        return OperationRuntime(self.bank, task_id='offline-task', task_group_id='offline-group',
                                environment_id='fire-cd7cb4a-offline-fixture', query='offline')

    def episode(self, responses, *, wrapped, keywords=False, failures=None, **kwargs):
        with native_core(self.source_root, failures=failures) as (core, searches, similarities):
            delegate = ScriptedModel(responses)
            runtime = self.runtime()
            model = ObservedOperationModel(delegate, runtime, core.utils.extract_json_from_output)
            host = bind_core(core, model, core.call_search) if wrapped else core
            rater = model if wrapped else delegate
            with redirect_stdout(io.StringIO()):
                if keywords:
                    answer, history, usage = host.verify_atomic_claim(
                        atomic_claim='Synthetic claim.', rater=rater, **kwargs)
                else:
                    answer, history, usage = host.verify_atomic_claim('Synthetic claim.', rater, **kwargs)
            return {
                'answer': dataclasses.asdict(answer) if answer is not None else None,
                'answer_type': type(answer).__name__, 'history': history, 'usage': usage,
                'prompts': delegate.prompts, 'delegate_usages': delegate.usages,
                'searches': searches, 'similarities': similarities, 'events': runtime.events,
            }

    def compare_episode(self, responses, **kwargs):
        native = self.episode(responses, wrapped=False, **kwargs)
        wrapped = self.episode(responses, wrapped=True, **kwargs)
        self.assertEqual({k: v for k, v in native.items() if k != 'events'},
                         {k: v for k, v in wrapped.items() if k != 'events'})
        return wrapped

    def test_native_positional_and_atomic_claim_rater_keywords_match(self):
        for keywords in (False, True):
            with self.subTest(keywords=keywords):
                result = self.compare_episode(['{"final_answer":"True"}'], keywords=keywords)
                self.assertEqual(result['answer_type'], 'FinalAnswer')
                self.assertEqual(result['answer']['answer'], 'True')
                self.assertEqual(result['history'], {'google_searches': []})
                self.assertEqual(result['usage'], {'input_tokens': 10, 'output_tokens': 1})
                self.assertEqual(result['events'][-1]['checks'], {'host_accepted_final': True})

    def test_native_decision_and_atomic_fact_keywords_preserve_dataclass_returns(self):
        for wrapped in (False, True):
            with self.subTest(wrapped=wrapped):
                with native_core(self.source_root) as (core, searches, _):
                    delegate = ScriptedModel(['{"search_query":"q"}', '{"final_answer":"False"}'])
                    runtime = self.runtime()
                    model = ObservedOperationModel(delegate, runtime, core.utils.extract_json_from_output)
                    host = bind_core(core, model, core.call_search) if wrapped else core
                    active = model if wrapped else delegate
                    decision, decision_usage = host.final_answer_or_next_search(
                        atomic_claim='Synthetic claim.', past_searches=[], model=active,
                        diverse_prompt=False, tolerance=2)
                    self.assertIsInstance(decision, core.GoogleSearchResult)
                    final, final_usage = host.must_get_final_answer(
                        atomic_fact='Synthetic claim.', searches=[decision], model=active)
                    self.assertIsInstance(final, core.FinalAnswer)
                    self.assertEqual(final.answer, 'False')
                    self.assertEqual(decision_usage, {'input_tokens': 10, 'output_tokens': 1})
                    self.assertEqual(final_usage, {'input_tokens': 20, 'output_tokens': 2})
                    self.assertEqual([row['query'] for row in searches], ['q'])
                    if wrapped:
                        self.assertEqual([e['state']['phase'] for e in runtime.events
                                          if e['kind'] == 'fallback'], ['decision', 'forced'])
                        self.assertEqual([e['action']['tool'] for e in runtime.events
                                          if e['kind'] == 'executed'], ['search'])

    def test_native_search_query_keyword_retains_postamble_and_num_searches(self):
        for wrapped in (False, True):
            with self.subTest(wrapped=wrapped):
                with native_core(self.source_root) as (core, searches, _):
                    runtime = self.runtime()
                    model = ObservedOperationModel(ScriptedModel([]), runtime,
                                                   core.utils.extract_json_from_output)
                    host = bind_core(core, model, core.call_search) if wrapped else core
                    result = host.call_search(search_query='q', num_searches=2,
                                              search_postamble='site:example.org')
                    self.assertEqual(result, 'Observed public passage: q site:example.org')
                    self.assertEqual(searches, [{'query': 'q site:example.org', 'k': 2,
                                                 'kwargs': {'k': 2}}])
                    if wrapped:
                        action = runtime.events[-1]
                        self.assertIsNone(action['call_id'])
                        self.assertEqual(action['action']['arguments']['query'], 'q')
                        self.assertEqual(action['action']['arguments']['search_postamble'],
                                         'site:example.org')

    def test_failed_parse_retry_keeps_original_parser_and_usage_loss(self):
        result = self.compare_episode(['No JSON here.', 'Reasoning\n{"final_answer":"True"}'],
                                      max_steps=1, max_retries=1)
        self.assertEqual(len(result['prompts']), 2)
        self.assertEqual(result['usage'], {'input_tokens': 20, 'output_tokens': 2})
        self.assertEqual(sum(u['input_tokens'] for u in result['delegate_usages']), 30)
        proposed = [e for e in result['events'] if e['kind'] == 'proposed']
        self.assertIsNone(proposed[0]['proposed_action'])
        self.assertEqual(proposed[1]['proposed_action']['tool'], 'final_answer')

    def test_original_retry_limits_include_max_retries_plus_one_each_phase(self):
        result = self.compare_episode(['no JSON', 'still no JSON',
                                       '{"final_answer":"unknown"}', '{"final_answer":"unknown"}'],
                                      max_steps=1, max_retries=1)
        self.assertIsNone(result['answer'])
        self.assertEqual(len(result['prompts']), 4)
        self.assertEqual(result['usage'], {'input_tokens': 0, 'output_tokens': 0})
        self.assertEqual([e['state']['phase'] for e in result['events'] if e['kind'] == 'fallback'],
                         ['decision', 'decision', 'forced', 'forced'])
        self.assertEqual([e for e in result['events'] if e['kind'] == 'executed'], [])

    def test_search_budget_forces_original_final_phase_and_history_shape(self):
        result = self.compare_episode(['{"search_query":"q"}', '{"final_answer":"False"}'],
                                      max_steps=1)
        self.assertEqual(result['history'], {'google_searches': [
            {'query': 'q', 'result': 'Observed public passage: q'}]})
        self.assertEqual([e['state']['phase'] for e in result['events'] if e['kind'] == 'fallback'],
                         ['decision', 'forced'])
        self.assertEqual([e['action']['tool'] for e in result['events'] if e['kind'] == 'executed'],
                         ['search', 'final_answer'])
        self.assertEqual(len(result['prompts']), 2)

    def test_early_stop_proposal_executes_no_search_before_forced_answer(self):
        result = self.compare_episode(['{"search_query":"same"}', '{"search_query":"same"}',
                                       '{"final_answer":"True"}'], max_steps=5, tolerance=2)
        self.assertEqual(len(result['searches']), 1)
        self.assertEqual(len(result['prompts']), 3)
        self.assertEqual(result['similarities'], [{'new': 'same', 'previous': ['same']}])
        proposals = [e for e in result['events'] if e['kind'] == 'proposed']
        executions = [e for e in result['events'] if e['kind'] == 'executed']
        self.assertEqual(proposals[1]['proposed_action']['tool'], 'search')
        self.assertNotIn(proposals[1]['call_id'], [e['call_id'] for e in executions])
        self.assertEqual([e['action']['tool'] for e in executions], ['search', 'final_answer'])
        self.assertEqual(result['events'][-1]['call_id'], proposals[-1]['call_id'])

    def test_decision_provider_and_search_exceptions_still_propagate(self):
        for failure_at in ('provider', 'search'):
            for wrapped in (False, True):
                with self.subTest(failure_at=failure_at, wrapped=wrapped):
                    error = OSError('original failure')
                    failures = {'q': error} if failure_at == 'search' else {}
                    responses = ['{"search_query":"q"}'] if failure_at == 'search' else [error]
                    with native_core(self.source_root, failures=failures) as (core, searches, _):
                        runtime = self.runtime()
                        delegate = ScriptedModel(responses)
                        model = ObservedOperationModel(delegate, runtime,
                                                       core.utils.extract_json_from_output)
                        host = bind_core(core, model, core.call_search) if wrapped else core
                        with self.assertRaises(OSError) as caught:
                            host.verify_atomic_claim('Synthetic claim.', model if wrapped else delegate)
                        self.assertIs(caught.exception, error)
                        self.assertEqual(len(delegate.prompts), 1)
                        self.assertEqual(len(searches), int(failure_at == 'search'))
                        if wrapped:
                            self.assertEqual(runtime.events[-1]['error_type'], 'OSError')
                            self.assertEqual(runtime.events[-1]['kind'],
                                             'executed' if failure_at == 'search' else 'proposed')

    def test_forced_exception_retries_and_base_exception_still_escapes(self):
        result = self.compare_episode([OSError('recoverable'), '{"final_answer":"False"}'],
                                      max_steps=0, max_retries=1)
        self.assertEqual(result['answer']['answer'], 'False')
        self.assertEqual(len(result['prompts']), 2)
        self.assertEqual(result['usage'], {'input_tokens': 20, 'output_tokens': 2})
        self.assertEqual([e['state']['phase'] for e in result['events'] if e['kind'] == 'fallback'],
                         ['forced', 'forced'])

        class ProviderUnavailable(BaseException):
            pass

        for wrapped in (False, True):
            with self.subTest(wrapped=wrapped):
                error = ProviderUnavailable('original provider abort')
                with native_core(self.source_root) as (core, _, _):
                    runtime = self.runtime()
                    delegate = ScriptedModel([error])
                    model = ObservedOperationModel(delegate, runtime, core.utils.extract_json_from_output)
                    host = bind_core(core, model, core.call_search) if wrapped else core
                    with self.assertRaises(ProviderUnavailable) as caught:
                        host.verify_atomic_claim('Synthetic claim.', model if wrapped else delegate,
                                                 max_steps=0, max_retries=1)
                    self.assertIs(caught.exception, error)
                    self.assertEqual(len(delegate.prompts), 1)
                    self.assertEqual([e for e in runtime.events if e['kind'] == 'executed'], [])

    def test_unknown_decision_verdict_is_returned_without_inventing_acceptance(self):
        result = self.compare_episode(['{"final_answer":"unknown"}'])
        self.assertEqual(result['answer']['answer'], 'unknown')
        self.assertEqual([e for e in result['events'] if e['kind'] == 'executed'], [])

    def test_native_five_arm_study_counts_parse_failure_usage_from_actual_calls(self):
        from scripts import operation_study as study
        from scripts import operation_study_demo as synthetic

        example = Path(__file__).resolve().parents[1] / 'examples' / 'operation-memory'
        drafts, tasks, config = [json.loads((example / name).read_text()) for name in
                                 ('drafts.json', 'study-tasks.json', 'study-config.json')]
        bank = build_bank(drafts, example)
        config['seeds'] = [17]
        config['identity'].update(host='fire-cd7cb4a-offline-fixture', model='scripted-native-study-v1')
        config['code_paths'] = [str(self.source_root / name) for name in PROVENANCE['files']]
        config['code_paths'].append(str(Path(__file__).resolve()))
        query = 'current synthetic entity primary records'
        observation = 'Synthetic current-entity record supports the claim.'
        hosts = []

        def create_host(*, task, seed, out, config):
            self.assertEqual(set(task), study.PUBLIC_FIELDS)
            self.assertEqual(seed, 17)
            context = native_core(self.source_root, observations={query: observation})
            core, searches, _ = context.__enter__()
            delegate = ScriptedModel(['No JSON here.', json.dumps({'search_query': query}),
                                      json.dumps({'final_answer': 'True'})])
            host = {'identity': dict(identity), 'core': core, 'model': delegate,
                    'search': core.call_search, 'parse': core.utils.extract_json_from_output,
                    'host_state': lambda: {'observations': {'needs_primary_lookup': not searches}},
                    'close': lambda: context.__exit__(None, None, None)}
            hosts.append((host, searches))
            return host

        identity = dict(config['identity'])
        with tempfile.TemporaryDirectory(prefix='egab-native-study-') as folder:
            out = Path(folder) / 'run'
            with patch.object(synthetic, 'create_host', create_host), redirect_stdout(io.StringIO()):
                plan = study.freeze(bank, example, tasks, config)
                self.assertEqual(study.audit(plan)['status'], 'ok')
                report = study.run(plan, out)
            self.assertEqual(report['status'], 'ok')
            self.assertTrue(report['synthetic'])
            self.assertEqual(report['performance_improvement'], 'unmeasured')
            self.assertEqual(report['expected_episodes'], len(study.ARMS))
            self.assertEqual({entry['arm'] for entry in plan['schedule']}, set(study.ARMS))
            self.assertEqual(len({id(host['core']) for host, _ in hosts}), len(study.ARMS))
            self.assertEqual(len({id(host['model']) for host, _ in hosts}), len(study.ARMS))
            for entry, (host, searches) in zip(plan['schedule'], hosts):
                with self.subTest(arm=entry['arm']):
                    episode = out / 'episodes' / entry['episode_id']
                    record, calls, native, events = [json.loads((episode / name).read_text())
                        for name in ('episode.json', 'model-calls.json', 'native-result.json', 'memory-events.json')]
                    self.assertIs(record['score'], True)
                    self.assertIs(record['task_success'], True)
                    self.assertEqual(record['costs']['model_calls'], 3)
                    self.assertEqual(record['search_calls'], 1)
                    self.assertTrue(record['costs']['usage_complete'])
                    self.assertEqual(record['costs']['input_tokens'], 60)
                    self.assertEqual(record['costs']['output_tokens'], 6)
                    self.assertEqual(native[2], {'input_tokens': 50, 'output_tokens': 5})
                    self.assertEqual(native[1], {'google_searches': [{'query': query, 'result': observation}]})
                    self.assertEqual([row['query'] for row in searches], [query])
                    self.assertEqual(calls[0]['response'], 'No JSON here.')
                    self.assertEqual([call['prompt'] for call in calls], host['model'].prompts)
                    selections = [event['selection'] for event in events
                                  if event['kind'] in ('selected', 'fallback')]
                    self.assertEqual(bool(selections[0]['selected']), entry['arm'] in study.FORMATS)
                    self.assertIsNone(selections[-1]['selected'])
                    actions = [event['action']['tool'] for event in events if event['kind'] == 'executed']
                    self.assertEqual(actions, ['search', 'final_answer'])
                    self.assertNotIn(host['core'].__name__, sys.modules)
            self.assertEqual(study.analyze(out), report)

    def test_changed_source_is_rejected_before_core_load(self):
        with tempfile.TemporaryDirectory(prefix='egab-fire-source-hash-') as folder:
            root = Path(folder)
            for name in PROVENANCE['files']:
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(self.source_root / name, target)
            core_file = root / 'eval/fire/verify_atomic_claim.py'
            core_file.write_bytes(core_file.read_bytes() + b'\n')
            with self.assertRaisesRegex(ValueError, 'source hash mismatch'):
                with native_core(root):
                    self.fail('Changed source must not be loaded')


if __name__ == '__main__':
    unittest.main()
