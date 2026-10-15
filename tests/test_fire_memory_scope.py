import unittest

from scripts.fire_memory_scope import filter_items, request_messages, scope_input


CHEMISTRY = '''# Memory Item 1
## Title Check reaction feasibility
## Description Use when a claim presents a metal displacement equation.
## Content Check the reactivity ordering.'''
GENERAL = '''# Memory Item 2
## Title Verify the claimed relation
## Description Use for factual verification tasks.
## Content Compare the stated relation with observed evidence.'''


class MemoryScopeTests(unittest.TestCase):
    def setUp(self):
        self.items = [CHEMISTRY, GENERAL]
        self.payload = scope_input('Add milk to an iced matcha latte.', self.items)
        self.annotation = {'items': [
            {'id': 'M1', 'status': 'inapplicable', 'scope_quote': 'metal displacement equation',
             'claim_quote': 'iced matcha latte', 'reason': 'The described procedure concerns a different domain.'},
            {'id': 'M2', 'status': 'uncertain', 'scope_quote': '', 'claim_quote': '', 'reason': 'General advice.'}]}

    def test_explicit_mismatch_removes_only_that_item_without_rewriting(self):
        result = filter_items(self.payload, self.annotation, self.items)
        self.assertEqual(result['status'], 'valid')
        self.assertEqual(result['dropped'], ['M1'])
        self.assertEqual(result['brief'], GENERAL)

    def test_unavailable_or_invalid_annotation_preserves_all_memory(self):
        for annotation in [None, {}, {'items': []}, {'items': self.annotation['items'] * 2}]:
            with self.subTest(annotation=annotation):
                result = filter_items(self.payload, annotation, self.items)
                self.assertEqual(result['status'], 'invalid_annotation')
                self.assertEqual(result['brief'], '\n\n'.join(self.items))

    def test_wrong_or_missing_quote_cannot_authorize_removal(self):
        for change in [{'claim_quote': ''}, {'scope_quote': 'fabricated scope'},
                       {'claim_quote': 'milk to an unrelated dish'}, {'scope_quote': ' '}, {'id': 'M999'}]:
            with self.subTest(change=change):
                annotation = {'items': [{**self.annotation['items'][0], **change}, self.annotation['items'][1]]}
                self.assertEqual(filter_items(self.payload, annotation, self.items)['brief'], '\n\n'.join(self.items))

    def test_uncertainty_and_applicability_both_keep_original_text(self):
        for status in ['applicable', 'uncertain']:
            annotation = {'items': [{**item, 'status': status} for item in self.annotation['items']]}
            result = filter_items(self.payload, annotation, self.items)
            self.assertEqual(result['dropped'], [])
            self.assertEqual(result['brief'], '\n\n'.join(self.items))

    def test_input_excludes_content_and_outcome_metadata(self):
        self.assertEqual(set(self.payload), {'claim', 'memories'})
        self.assertEqual(set(self.payload['memories'][0]), {'id', 'title', 'description'})
        self.assertNotIn('reactivity ordering', request_messages(self.payload)[1]['content'])


if __name__ == '__main__':
    unittest.main()
