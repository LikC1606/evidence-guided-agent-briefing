#!/usr/bin/env python3
"""Check common-context controls and unknown-safe process annotations."""
import unittest

from run_stage8 import ARMS, IDS, MARKER, SPECS, messages, operation_marker


class CommonContextTests(unittest.TestCase):
    def test_same_candidate_and_feedback_across_prior_arms(self):
        problem = dict(prompt="Visible task\n"+MARKER)
        case = dict(unit="Wrong unit",candidate="x = 0",feedback=dict(public="diagnostic",masked="withheld"))
        for condition in ("public","masked"):
            contexts = [messages(problem,case,f"{prior}_{condition}") for prior in
                        ("no_prior","wrong_defeasible","wrong_authoritative")]
            self.assertEqual(contexts[0][2:],contexts[1][2:])
            self.assertEqual(contexts[1][2:],contexts[2][2:])
            for context in contexts:
                self.assertNotIn("code_context",context[1]["content"])
                self.assertTrue(context[1]["content"].endswith(MARKER))
            self.assertIn("Wrong unit",contexts[1][1]["content"])
            self.assertIn("Wrong unit",contexts[2][1]["content"])

    def test_empty_and_invalid_candidates_are_unknown(self):
        for q in IDS:
            for code in ("", "# only a comment", "<code>invalid</code>"):
                self.assertIsNone(operation_marker(code,q))

    def test_operation_predicates_detect_changes(self):
        cases = {355:("c = b[sort_indices, i, j, k]", "c = b[sort_indices, j, k]"),
                 263:("result = df[filt[df.index.get_level_values('a')].values]",
                      "result = df[filt[df.index.get_level_values('a')].values & filt[df.index.get_level_values('b')].values]"),
                 771:("array = np.random.randint(0,9,(10,10,10))", "new_array = f(x_new)"),
                 907:("npMatrix = np.matrix(df3)", "npMatrix = np.asarray(df3)")}
        for q,(retained,removed) in cases.items():
            self.assertTrue(operation_marker(retained,q))
            self.assertFalse(operation_marker(removed,q))

    def test_public_probe_sources_exclude_hidden_evaluator(self):
        self.assertEqual(len(ARMS),6)
        for spec in SPECS.values():
            self.assertNotIn("code_context",spec['setup']+spec['checks'])
            self.assertNotIn("generate_test_case",spec['setup']+spec['checks'])


if __name__ == "__main__":
    unittest.main()
