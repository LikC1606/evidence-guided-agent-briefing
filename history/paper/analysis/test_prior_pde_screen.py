"""Check shared-initial prompts and planned loss with different valid survivors."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

import run_prior_pde_screen as screen


class PDEScreenTest(unittest.TestCase):
    def test_revision_prompts_share_source_and_feedback(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            bundle = root / "task_bundle"
            bundle.mkdir()
            initial = root / "initial"
            initial.mkdir()
            (bundle / "case.json").write_text('{"pde": {"type": "poisson"}}')
            (bundle / "common_api.md").write_text("same API")
            (bundle / "materials.json").write_text(json.dumps({"B": "background", "M": {"poisson": "method"}}))
            (initial / "solution.py").write_text("def solve(case_spec):\n    return {}\n")
            (initial / "cell_result.json").write_text('{"feedback": {"program_valid": false, "error": "same initial failure"}}')
            block = {"case_id": "case", "family": "poisson"}
            prompts = {arm: screen.prompt(root, block, arm, initial) for arm in ("N", "B", "M")}
            for text in prompts.values():
                self.assertIn("same API", text)
                self.assertIn("same initial failure", text)
                self.assertIn("def solve(case_spec)", text)
                self.assertNotIn("accuracy_threshold", text)
            self.assertEqual(prompts["N"], prompts["B"].replace("\n\nOptional prior material:\nbackground", ""))
            self.assertEqual(prompts["N"], prompts["M"].replace("\n\nOptional prior material:\nbackground\n\nmethod", ""))

    def test_endpoint_refuses_incomplete_search(self):
        with tempfile.TemporaryDirectory() as temporary, patch.object(screen, "verify_plan", return_value={}):
            with self.assertRaisesRegex(ValueError, "incomplete search"):
                screen.analyze(Path(temporary))

    def test_planned_loss_retains_invalid_cells_and_different_survivors(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "verifier_bundle").mkdir()
            tasks = [{"case_id": f"case-{i}", "family": f"family-{i // 2}"} for i in range(7)]
            blocks = [{**task, "draw": draw} for task in tasks for draw in range(2)]
            plan = {"freeze_hash": "test-freeze", "tasks": tasks, "blocks": blocks}
            for task in tasks:
                np.savez(root / "verifier_bundle" / f"{task['case_id']}.npz", u=np.ones((2, 2)))
            for block in blocks:
                for arm in ("initial", "N", "B", "M"):
                    directory = root / "runs" / block["case_id"] / str(block["draw"]) / arm
                    directory.mkdir(parents=True)
                    valid = arm in ("initial", "B") or (arm == "N" and block["draw"] == 0) or (arm == "M" and block["draw"] == 1)
                    result = {**block, "arm": arm, "feedback": {"program_valid": valid}}
                    (directory / "cell_result.json").write_text(json.dumps(result))
                    if valid:
                        error = 0.1 if arm == "M" else 0.2
                        np.savez(directory / "prediction.npz", u=np.full((2, 2), 1 + error))
            (root / "search_complete.json").write_text(json.dumps({"freeze_hash": "test-freeze", "request_count": 56, "artifact_hashes": {}}))
            with patch.object(screen, "verify_plan", return_value=plan):
                result = screen.analyze(root)
            self.assertAlmostEqual(result["case_equal_M_minus_N_loss"], -0.05)
            self.assertEqual(result["common_valid_quality"]["common_valid_case_count"], 0)
            self.assertEqual(result["common_valid_quality"]["validity_partitions"], {"both": 0, "M_only": 7, "N_only": 7, "neither": 0})
            self.assertEqual(result["validity_by_arm"]["M"], {"valid": 7, "planned": 14})
            self.assertEqual(result["validity_by_arm"]["N"], {"valid": 7, "planned": 14})


if __name__ == "__main__":
    unittest.main()
