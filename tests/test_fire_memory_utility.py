"""Offline regression checks, not measurements of memory quality or transfer."""
from contextlib import redirect_stderr, redirect_stdout
import copy
import io
import json
from pathlib import Path
import tempfile
import unittest

from scripts.fire_memory_conditions import item_sha
from scripts.fire_memory_utility import (
    audit_screen, build_utilities, fingerprint, main, render_advisory, select_experience,
)


MEMORY = 'Use the documented alternate endpoint after an empty result.'
OTHER = 'Use a different documented recovery operation.'
CONTEXT = {'model_sha256': fingerprint('model settings'),
           'environment_sha256': fingerprint('frozen tool responses'),
           'metric': 'independently-scored-evidence-coverage:v1',
           'budget': {'max_actions': 2, 'max_input_tokens': 4096, 'max_output_tokens': 1024}}


def request(knowledge='N/A'):
    return {'messages': [
        {'role': 'system', 'content': 'You are a fact-checking agent responsible for verifying the accuracy of claims.'},
        {'role': 'user', 'content': f'Instructions:\nKNOWLEDGE:\n{knowledge}\n\nSTATEMENT:\nA target claim.'}]}


def pair(index=0, memory=MEMORY, control_score=0, treatment_score=1):
    outcome = {**copy.deepcopy(CONTEXT), 'status': 'completed',
               'prefix': {'request': request(), 'searches': []}}
    return {'pair_id': f'pair-{index}', 'fact_group_id': f'group-{index}',
            'split': 'development', 'assignment': 'paired_frozen_replay',
            'control': {**copy.deepcopy(outcome), 'memory_items': [], 'score': control_score},
            'treatment': {**copy.deepcopy(outcome), 'memory_items': [memory], 'score': treatment_score}}


def candidate(text=MEMORY, similarity=.6):
    return {'text': text, 'similarity': similarity, 'source_group_ids': ['source-group']}


def card(text=MEMORY, condition='knowledge_empty'):
    return {'item_sha256': item_sha(text), 'condition': condition}


class MemoryUtilityTests(unittest.TestCase):
    def select(self, bank=None, **changes):
        kwargs = {'candidates': [candidate()], 'cards': [card()],
                  'bank': bank if bank is not None else build_utilities([pair(i) for i in range(16)]),
                  'request': request(), 'context': CONTEXT, 'target_group_id': 'unseen-group'}
        kwargs.update(changes)
        return select_experience(**kwargs)

    def test_paired_gain_keeps_negative_feedback_and_uses_observed_state(self):
        bank = build_utilities([pair(0), pair(1, control_score=1, treatment_score=0)])
        self.assertEqual([r['gain'] for r in bank['observations']], [1, -1])
        self.assertEqual(bank['rejected'], [])
        self.assertEqual(bank['observations'][0]['observations'],
                         {'agent_claim_verification': True, 'knowledge_empty': True})

    def test_rejects_bundle_feedback_without_splitting_reward(self):
        item = pair()
        item['treatment']['memory_items'].append(OTHER)
        bank = build_utilities([item])
        self.assertEqual(bank['observations'], [])
        self.assertEqual(bank['rejected'][0]['reason'], 'requires_single_memory_contrast')

    def test_requires_development_feedback_and_controlled_replay(self):
        for change, reason in [({'split': 'confirmation'}, 'feedback_not_development'),
                               ({'assignment': 'legacy_live_search'}, 'uncontrolled_replay'),
                               ({'fact_group_id': ''}, 'missing_fact_group')]:
            with self.subTest(change=change):
                bank = build_utilities([{**pair(), **change}])
                self.assertEqual(bank['rejected'][0]['reason'], reason)

    def test_state_model_environment_budget_and_metric_must_match(self):
        changes = [('prefix', {'request': request('Changed evidence.'), 'searches': []}, 'prefix_mismatch'),
                   ('model_sha256', fingerprint('another model'), 'context_mismatch'),
                   ('environment_sha256', fingerprint('live search'), 'context_mismatch'),
                   ('metric', 'verdict-accuracy:v1', 'context_mismatch'),
                   ('budget', {**CONTEXT['budget'], 'max_actions': 3}, 'context_mismatch')]
        for key, value, reason in changes:
            with self.subTest(key=key):
                item = pair()
                item['treatment'][key] = value
                self.assertEqual(build_utilities([item])['rejected'][0]['reason'], reason)

    def test_invalid_scores_and_incomplete_outcomes_cannot_train(self):
        for value in [True, None, float('nan'), float('inf'), -1, 1.01]:
            with self.subTest(value=value):
                item = pair(treatment_score=value)
                self.assertEqual(build_utilities([item])['rejected'][0]['reason'], 'invalid_score')
        item = pair()
        item['control']['status'] = 'infrastructure_failure'
        self.assertEqual(build_utilities([item])['rejected'][0]['reason'], 'incomplete_outcome')

    def test_duplicate_pair_ids_are_rejected(self):
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            build_utilities([pair(), pair()])

    def test_empty_bank_preserves_original_prompt_exactly(self):
        selection = self.select(build_utilities([]))
        self.assertEqual((selection['status'], selection['brief']), ('fallback', ''))
        prompt = 'Original FIRE prompt.\n'
        self.assertEqual(render_advisory(prompt, selection), prompt)

    def test_selects_one_positive_gain_memory_over_similar_harmful_memory(self):
        pairs = [pair(i) for i in range(16)]
        pairs += [pair(i + 16, OTHER, 1, 0) for i in range(16)]
        selection = self.select(build_utilities(pairs),
                                candidates=[candidate(OTHER, .99), candidate(MEMORY, .6)],
                                cards=[card(OTHER), card()])
        self.assertEqual(selection['selected'], item_sha(MEMORY))
        self.assertEqual(selection['brief'], MEMORY)
        self.assertEqual([r['reason'] for r in selection['decisions']], ['nonpositive_lower_bound', 'selected'])
        self.assertIn(MEMORY, render_advisory('Original prompt.', selection))
        self.assertNotIn(OTHER, render_advisory('Original prompt.', selection))

    def test_repeats_of_one_fact_cannot_inflate_independent_sample_size(self):
        pairs = [pair(i) for i in range(100)]
        for item in pairs:
            item['fact_group_id'] = 'one-fact'
        selection = self.select(build_utilities(pairs))
        self.assertEqual(selection['status'], 'fallback')
        self.assertEqual(selection['decisions'][0]['groups'], 1)

    def test_unknown_false_ambiguous_and_wrong_source_conditions_skip_only_current_use(self):
        for cards, current in [([card(condition='unobserved')], request()),
                               ([card()], request('Evidence already present.')),
                               ([card(), card()], request()), ([card(OTHER)], request())]:
            with self.subTest(cards=cards, request=current):
                self.assertEqual(self.select(cards=cards, request=current)['status'], 'fallback')
        self.assertEqual(self.select()['status'], 'selected')

    def test_state_and_environment_specific_feedback_does_not_transfer_implicitly(self):
        selection = self.select(request=request('Evidence present.'),
                                cards=[card(condition={'not': 'knowledge_empty'})])
        self.assertEqual(selection['decisions'][0]['reason'], 'no_matched_feedback')
        selection = self.select(context={**CONTEXT, 'environment_sha256': fingerprint('new environment')})
        self.assertEqual(selection['decisions'][0]['reason'], 'no_matched_feedback')

    def test_source_and_feedback_groups_do_not_leak_to_target(self):
        self.assertEqual(self.select(target_group_id='source-group')['status'], 'fallback')
        pairs = [pair(i) for i in range(16)]
        for item in pairs:
            item['fact_group_id'] = 'target-group'
        selection = self.select(build_utilities(pairs), target_group_id='target-group')
        self.assertEqual(selection['decisions'][0]['reason'], 'no_matched_feedback')

    def test_recall_budget_and_character_budget_do_not_silently_truncate_memory(self):
        selection = self.select(candidates=[candidate(OTHER, .99), candidate()],
                                cards=[card(OTHER), card()], recall_k=1)
        self.assertEqual(selection['status'], 'fallback')
        self.assertEqual(selection['decisions'][1]['reason'], 'outside_recall')
        selection = self.select(max_chars=len(MEMORY) - 1)
        self.assertEqual(selection['decisions'][0]['reason'], 'over_character_budget')
        self.assertEqual(selection['brief'], '')

    def test_duplicate_candidates_do_not_inflate_selection_penalty(self):
        once = self.select()
        twice = self.select(candidates=[candidate(), candidate(similarity=.5)])
        self.assertEqual(twice['brief'], once['brief'])
        self.assertEqual(twice['decisions'][0]['lower_bound'], once['decisions'][0]['lower_bound'])
        self.assertEqual(twice['decisions'][1]['reason'], 'duplicate_candidate')

    def test_corrupted_bank_cannot_promote_unbounded_or_duplicate_feedback(self):
        for value in [True, float('nan'), float('inf'), 2]:
            with self.subTest(value=value):
                bank = build_utilities([pair()])
                bank['observations'][0]['gain'] = value
                with self.assertRaisesRegex(ValueError, 'invalid utility'):
                    self.select(bank)
        bank = build_utilities([pair()])
        bank['observations'] *= 2
        with self.assertRaisesRegex(ValueError, 'invalid utility'):
            self.select(bank)

    def test_cli_audits_legacy_pairs_without_learning_or_overwriting(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            files = {'manifest.json': {'version': 'egab.reasoningbank_screen.v1'},
                     'retrieval.json': {'task-a': {'source_task_id': 'source-a'}},
                     'extractions/source-a/candidates.json': {'memory_items': [MEMORY, OTHER]},
                     'runs/fire/task-a/result.json': {'status': 'completed', 'correct': False},
                     'runs/experience/task-a/result.json': {'status': 'completed', 'correct': True}}
            for name, data in files.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(data), encoding='utf-8')
            audit = audit_screen(root)
            self.assertEqual((audit['corrected'], audit['harmed']), (1, 0))
            self.assertEqual(audit['eligible_item_utility_observations'], 0)
            output = root / 'audit.json'
            args = ['audit-screen', '--input', str(root), '--output', str(output)]
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(main(args), 0)
                with self.assertRaises(SystemExit):
                    main(args)
            self.assertEqual(json.loads(output.read_text()), json.loads(json.dumps(audit)))


if __name__ == '__main__':
    unittest.main()
