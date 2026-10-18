"""Checks for the selection counterexample and planned-loss decomposition."""

import unittest

from analyze_prior_validity_selection import loss_contrast


class ValiditySelectionTest(unittest.TestCase):
    def test_same_delivery_and_survivor_contrast_can_hide_opposite_policy_signs(self):
        harm = loss_contrast([0.3, 0.9, None, None], [0.4, None, 0.1, None])
        benefit = loss_contrast([0.3, 0.1, None, None], [0.4, None, 0.9, None])
        for result in (harm, benefit):
            self.assertEqual(result["validity_partition"], {
                "both_valid": 1, "prior_only": 1, "baseline_only": 1, "neither_valid": 1})
            self.assertEqual(result["prior_valid"], result["baseline_valid"])
            self.assertAlmostEqual(result["common_valid_loss_delta_mean"], -0.1)
            self.assertEqual(result["policy_loss_delta_failure_cost_slope"], 0)
        self.assertAlmostEqual(harm["policy_loss_delta_intercept"], 0.175)
        self.assertAlmostEqual(benefit["policy_loss_delta_intercept"], -0.225)

    def test_failure_cost_can_reverse_the_policy_contrast(self):
        p, b = [0.1, None, None], [0.4, 0.4, None]
        result = loss_contrast(p, b)
        self.assertAlmostEqual(result["policy_loss_delta_zero_crossing"], 0.7)
        for cost in (0, 0.25, 0.7, 1):
            direct = sum((x if x is not None else cost) - (y if y is not None else cost)
                         for x, y in zip(p, b)) / 3
            self.assertAlmostEqual(result["policy_loss_delta_intercept"] +
                                   result["policy_loss_delta_failure_cost_slope"] * cost, direct)
        self.assertGreater(result["policy_loss_delta_intercept"] + result["policy_loss_delta_failure_cost_slope"], 0)

    def test_no_valid_artifacts_leave_scientific_contrast_undefined(self):
        result = loss_contrast([None, None], [None, None])
        self.assertIsNone(result["common_valid_loss_delta_mean"])
        self.assertIsNone(result["prior_valid_loss_mean"])
        self.assertEqual(result["policy_loss_delta_intercept"], 0)
        self.assertEqual(result["policy_loss_delta_failure_cost_slope"], 0)


if __name__ == "__main__":
    unittest.main()
