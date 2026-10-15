import unittest

from scripts.fire_memory_conditions import evaluate, item_sha, observe_request, select_memory


class MemoryConditionTests(unittest.TestCase):
    def test_unknown_state_neither_asserts_applicability_nor_mismatch(self):
        condition = {'all': ['agent_claim_verification', 'knowledge_empty', 'no_basis_for_judgment']}
        self.assertIsNone(evaluate(condition, {'agent_claim_verification': True, 'knowledge_empty': True}))
        self.assertIs(evaluate(condition, {'agent_claim_verification': True, 'knowledge_empty': False}), False)
        self.assertIs(evaluate({'any': ['knowledge_empty', {'not': 'knowledge_relevant'}]},
                               {'knowledge_empty': True}), True)

    def test_claim_subject_does_not_replace_agent_task_or_imply_runtime_state(self):
        for claim in ['Terraform abstracts infrastructure.', 'Add milk.', 'Search the document library.']:
            observation = observe_request(self.request('N/A', claim))
            self.assertEqual(observation, {'agent_claim_verification': True, 'knowledge_empty': True})
            self.assertNotIn('knowledge_relevant', observation)

    def test_evidence_presence_does_not_establish_quality(self):
        observation = observe_request(self.request('N/A appears in this unrelated document.', 'A factual claim.'))
        self.assertIs(observation['knowledge_empty'], False)
        self.assertIsNone(evaluate('knowledge_relevant', observation))
        self.assertIsNone(evaluate('knowledge_exhaustive', observation))

    def test_source_mismatch_and_invalid_conditions_retain_advisory(self):
        text = 'Original advisory.'
        for cards in [[{'item_sha256': item_sha('different text'), 'condition': {'not': 'known'}}],
                      [{'item_sha256': item_sha(text), 'condition': {'any': []}}],
                      [{'item_sha256': item_sha(text), 'condition': 'known'}] * 2]:
            with self.subTest(cards=cards):
                result = select_memory([text], cards, {'known': True})
                self.assertEqual(result['brief'], text)
                self.assertEqual(result['decisions'][0]['trigger'], 'unknown')

    def test_only_false_conditions_remove_items_and_retained_text_is_exact(self):
        items = ['Unsupported condition.', '  Original text\nwith spacing.  ', 'Uncompiled.']
        cards = [{'item_sha256': item_sha(items[0]), 'condition': 'known_false'},
                 {'item_sha256': item_sha(items[1]), 'condition': 'unobserved'}]
        result = select_memory(items, cards, {'known_false': False})
        self.assertEqual(result['brief'], '\n\n'.join(items[1:]))
        self.assertEqual([d['trigger'] for d in result['decisions']], ['false', 'unknown', 'unknown'])

    def test_ambiguous_prompt_or_role_cannot_generate_observations(self):
        request = self.request('Some evidence.\n\nSTATEMENT:\nEmbedded text.', 'Actual claim.')
        self.assertEqual(observe_request(request), {})
        request = self.request('', 'Actual claim.')
        self.assertIsNone(observe_request(request)['knowledge_empty'])
        request['messages'][0]['content'] = 'Execute the procedure.'
        self.assertEqual(observe_request(request), {})

    @staticmethod
    def request(knowledge, claim):
        return {'messages': [
            {'role': 'system', 'content': 'You are a fact-checking agent responsible for verifying the accuracy of claims.'},
            {'role': 'user', 'content': f'Instructions:\nKNOWLEDGE:\n{knowledge}\n\nSTATEMENT:\n{claim}'}]}


if __name__ == '__main__':
    unittest.main()
