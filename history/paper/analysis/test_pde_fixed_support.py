"""Required reference points must be scored independently of submission masks."""

import unittest
import numpy as np
from gate_pdeagentbench_runtime import fixed_support_error


class SupportTest(unittest.TestCase):
    def test_reference_exterior_is_ignored_but_missing_interior_is_rejected(self):
        reference = np.array([1.0, 2.0, np.nan])
        result = fixed_support_error(np.array([1.0, 2.0, np.nan]), reference)
        self.assertTrue(result["valid"])
        self.assertEqual(result["rel_l2"], 0)
        for missing in (np.nan, np.inf):
            self.assertFalse(fixed_support_error(np.array([1.0, missing, np.nan]), reference)["valid"])

    def test_error_uses_all_reference_points(self):
        result = fixed_support_error(np.array([1.0, 3.0]), np.array([1.0, 2.0]))
        self.assertAlmostEqual(result["rel_l2"], 1 / np.sqrt(5))
        self.assertEqual(result["domain_points"], 2)

    def test_shape_and_complex_values_are_rejected(self):
        reference = np.array([1.0, 2.0])
        for values in (np.ones((1, 2)), reference + 1j):
            self.assertFalse(fixed_support_error(values, reference)["valid"])


if __name__ == "__main__":
    unittest.main()
