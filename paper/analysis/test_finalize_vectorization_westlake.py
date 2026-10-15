"""Check endpoint opening guards without running any hidden evaluator."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import finalize_vectorization_westlake as followup


class FinalizeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.search = self.root / "search"
        self.control = self.root / "control"
        self.search.mkdir()
        self.control.mkdir()
        self.paths = (self.search, self.root / "materialized", self.root / "endpoint", self.control)

    def write_plan(self, freeze=followup.EXPECTED_FREEZE):
        (self.search / "process_exit.json").write_text('{"returncode": 0}')
        plan = {"freeze_hash": freeze, "repeats": 24, "rounds_per_arm": 3, "proposal_count": 288,
                "preregistration": {"path": str(self.root / "protocol.md"), "sha256": followup.EXPECTED_PROTOCOL}}
        (self.search / "search_plan.json").write_text(json.dumps(plan))

    def test_unfinished_or_failed_search_cannot_open_endpoint(self):
        with patch.object(followup.scorer, "run") as evaluate:
            for exit_record in (None, '{"returncode": 1}'):
                if exit_record:
                    (self.search / "process_exit.json").write_text(exit_record)
                with self.assertRaisesRegex(ValueError, "not exited successfully"):
                    followup.finalize(*self.paths)
            evaluate.assert_not_called()
        self.assertFalse((self.control / "analysis_contract.json").exists())

    def test_changed_freeze_or_failed_hash_audit_cannot_open_endpoint(self):
        with patch.object(followup.scorer, "run") as evaluate:
            self.write_plan(freeze="sha256:" + "0" * 64)
            with self.assertRaisesRegex(ValueError, "freeze differs"):
                followup.finalize(*self.paths)
            self.write_plan()
            with patch.object(followup.scorer, "sha256_file", return_value=followup.EXPECTED_PROTOCOL), \
                 patch.object(followup.scorer, "verify_search", side_effect=ValueError("hash mismatch")):
                with self.assertRaisesRegex(ValueError, "hash mismatch"):
                    followup.finalize(*self.paths)
            evaluate.assert_not_called()
        self.assertFalse((self.control / "analysis_contract.json").exists())

    def test_contract_is_bound_before_opening_and_second_opening_is_refused(self):
        self.write_plan()
        search = {"search_complete_hash": "sha256:" + "1" * 64, "freeze_hash": followup.EXPECTED_FREEZE}
        materialized = {"sha256": "sha256:" + "2" * 64}

        def evaluate(args):
            contract = json.loads(args.analysis_contract.read_text())
            self.assertEqual(contract["search_complete_hash"], search["search_complete_hash"])
            self.assertEqual(contract["materialization_manifest_hash"], materialized["sha256"])
            self.assertEqual(contract["minimum_valid_blocks"], 24)
            self.assertEqual(contract["bootstrap_samples"], 10000)
            self.assertEqual(contract["practical_relative_improvement"], 0.05)
            self.assertTrue(contract["frozen_before_endpoint"])
            return {"endpoint_opened": True, "observation_count": 96, "valid_observation_count": 96,
                    "analysis": {"primary": {"recommendation": "NO_CLEAR_ENDPOINT_EFFECT"}},
                    "claim_scope": "within_task_endpoint_descriptive"}

        with patch.object(followup.scorer, "sha256_file", return_value=followup.EXPECTED_PROTOCOL), \
             patch.object(followup.scorer, "verify_search", return_value=search), \
             patch.object(followup.scorer, "verify_materialization", return_value=materialized), \
             patch.object(followup.scorer, "run", side_effect=evaluate) as opening:
            self.assertEqual(followup.finalize(*self.paths)["status"], "complete")
            with self.assertRaisesRegex(ValueError, "second opening"):
                followup.finalize(*self.paths)
            opening.assert_called_once()


if __name__ == "__main__":
    unittest.main()
