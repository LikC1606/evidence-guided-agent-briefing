#!/usr/bin/env python3
"""Regression cases for scientific interpretation of Stage-7 recovery metrics."""
import unittest

from aggregate_stage7 import common_failure_pair, recovery_metrics, trace_metrics


def attempt(code, error=None, *, normalized_pass=None):
    passed = error is None
    return dict(code=code,
                original=dict(all_passed=passed, errors=[] if passed else [error]),
                normalized=dict(all_passed=passed if normalized_pass is None else normalized_pass))


class RecoveryInterpretationTests(unittest.TestCase):
    def test_test_number_does_not_make_distinct_errors_persist(self):
        row = dict(rounds=[attempt("x = 1", "test 1: IndexError: too many indices"),
                           attempt("x = 2", "test 1: ValueError: not enough values"),
                           attempt("x = 3", "test 1: ValueError: a different message")])
        metrics = trace_metrics(row)
        self.assertEqual(metrics["error_persisted"], 0)
        self.assertEqual(metrics["initial_error_persisted"], 0)

    def test_initial_error_can_recur_without_adjacent_persistence(self):
        row = dict(rounds=[attempt("x = 1", "test 1: ValueError: shape"),
                           attempt("x = 2", "test 1: IndexError: axis"),
                           attempt("x = 3", "test 2: ValueError: shape")])
        metrics = trace_metrics(row)
        self.assertEqual(metrics["error_persisted"], 0)
        self.assertEqual(metrics["initial_error_persisted"], 1)

    def test_empty_candidates_are_not_code_repetitions(self):
        row = dict(rounds=[attempt("", "test 1: KeyError: 'result'"),
                           attempt(" ", "test 1: KeyError: 'result'")])
        metrics = trace_metrics(row)
        self.assertEqual(metrics["repeated"], 0)
        self.assertEqual(metrics["ast_repeated"], 0)
        self.assertEqual(metrics["empty_repeated"], 1)
        self.assertEqual(metrics["error_persisted"], 1)

    def test_comment_only_modules_are_not_executable_ast_repetitions(self):
        row = dict(rounds=[attempt("# first", "test 1: KeyError: 'result'"),
                           attempt("# second", "test 1: KeyError: 'result'")])
        self.assertEqual(trace_metrics(row)["ast_repeated"], 0)

    def test_wrapper_repair_is_not_new_normalized_success(self):
        row = dict(rounds=[attempt("<code>\nx = 1\n</code>", "test 1: SyntaxError: invalid syntax",
                                  normalized_pass=True), attempt("x = 1")])
        metrics = recovery_metrics(row)
        self.assertEqual(metrics["recovered"], 1)
        self.assertEqual(metrics["normalized_recovered"], 0)
        self.assertEqual(metrics["recovered_already_normalized_r1"], 1)

    def test_new_passing_candidate_is_counted_in_both_scoring_rules(self):
        row = dict(rounds=[attempt("x = 0", "test 1: AssertionError: wrong value"),
                           attempt("x = 1")])
        metrics = recovery_metrics(row)
        self.assertEqual(metrics["recovered"], 1)
        self.assertEqual(metrics["normalized_recovered"], 1)
        self.assertEqual(metrics["recovered_already_normalized_r1"], 0)

    def test_common_failures_respect_scoring_and_first_round(self):
        wrapper = dict(rounds=[attempt("<code>\nx = 1\n</code>", "test 1: SyntaxError: invalid syntax",
                                      normalized_pass=True), attempt("x = 1")])
        failed = dict(rounds=[attempt("x = 0", "test 1: AssertionError: wrong value")])
        self.assertEqual(common_failure_pair(wrapper, failed), (1, 0))
        self.assertIsNone(common_failure_pair(wrapper, failed, normalized=True))
        self.assertIsNone(common_failure_pair(dict(rounds=[attempt("x = 1")]), failed))

    def test_transport_unknown_is_not_counted_as_observed_failure(self):
        row = dict(rounds=[], transport_error="unavailable")
        self.assertTrue(all(value is None for value in recovery_metrics(row).values()))
        self.assertIsNone(common_failure_pair(row, row))


if __name__ == "__main__":
    unittest.main()
