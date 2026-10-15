"""Offline checks for feedback validity, trace binding, and split isolation."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest

from scripts.reasoningbank_prior import collect, main, prepare


MEMORY = """# Memory Item 1
## Title Check the observation's scope
## Description Use when a retrieved statement covers only a subset of the claim.
## Content Compare the populations before transferring an observation. A narrower population leaves the broader claim unresolved."""


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


class ReasoningBankPriorTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.dev = self.root / "development.json"
        self.evaluation = self.root / "evaluation.json"
        self.run = self.root / "runs" / "fire" / "dev-a"
        self.episode = self.run, self.dev, self.evaluation
        self.result = {"id": "dev-a", "claim": "A test claim", "arm": "fire",
                       "status": "completed", "prediction": "true", "correct": True,
                       "private_annotation": "RESULT_ONLY_MARKER"}
        write(self.dev, {"tasks": [{"id": "dev-a", "claim": "A test claim", "label": "true",
                                   "private_annotation": "GOLD_ONLY_MARKER"}]})
        write(self.evaluation, {"tasks": [{"id": "eval-a", "claim": "A different claim", "label": "false"}]})
        write(self.run / "result.json", self.result)
        write(self.run / "calls/001/request.json", {"messages": [
            {"role": "system", "content": "Verify from public evidence."},
            {"role": "user", "content": "A test claim. Retrieved observation: limited to one population."}]})
        write(self.run / "calls/001/response.json", {"choices": [{"message": {"content": '{"final_answer":"True"}'}}]})

    def test_success_preserves_trace_without_gold_text(self):
        from scripts._vendor_reasoningbank import SUCCESSFUL_SI
        request = prepare(*self.episode)
        self.assertEqual((request["status"], request["outcome"]), ("ready", "success"))
        self.assertTrue(request["messages"][0]["content"].startswith(SUCCESSFUL_SI))
        serialized = json.dumps(request["messages"])
        self.assertIn("Retrieved observation: limited to one population.", serialized)
        self.assertIn("final_answer", serialized)
        self.assertNotIn("GOLD_ONLY_MARKER", serialized)
        self.assertNotIn("RESULT_ONLY_MARKER", serialized)
        self.assertEqual(len(request["sources"]), 5)
        self.assertEqual(request["feedback"], {"kind": "development_gold_correctness", "causal_attribution_verified": False})

    def test_valid_incorrect_answer_uses_failure_prompt(self):
        from scripts._vendor_reasoningbank import FAILED_SI
        write(self.run / "result.json", {**self.result, "prediction": "false", "correct": False})
        request = prepare(*self.episode)
        self.assertEqual(request["outcome"], "failure")
        self.assertTrue(request["messages"][0]["content"].startswith(FAILED_SI))

    def test_invalid_feedback_produces_no_extraction_request(self):
        for status, correct in [("infrastructure_failure", False), ("model_output_failure", False),
                                ("completed", None), ("completed", 0), ("completed", "false")]:
            with self.subTest(status=status, correct=correct):
                write(self.run / "result.json", {**self.result, "status": status, "correct": correct})
                request = prepare(*self.episode)
                self.assertEqual((request["status"], request["messages"]), ("skipped", []))
                with self.assertRaisesRegex(ValueError, "valid completed"):
                    collect(request, MEMORY)

    def test_rejects_split_overlap_including_renamed_claims(self):
        for heldout in [{"id": "dev-a", "claim": "A different claim"},
                        {"id": "renamed-a", "claim": "  A TEST   CLAIM "}]:
            with self.subTest(heldout=heldout):
                write(self.evaluation, {"tasks": [heldout]})
                with self.assertRaisesRegex(ValueError, "overlap"):
                    prepare(*self.episode)

    def test_rejects_overlap_outside_selected_source_task(self):
        manifest = json.loads(self.dev.read_text())
        manifest["tasks"].append({"id": "dev-b", "claim": "Another dev claim", "label": "false"})
        write(self.dev, manifest)
        write(self.evaluation, {"tasks": [{"id": "dev-b", "claim": "Other text"}]})
        with self.assertRaisesRegex(ValueError, "overlap"):
            prepare(*self.episode)

    def test_rejects_foreign_treatment_or_inconsistent_results(self):
        cases = [({"arm": "egab"}, "baseline"), ({"id": "foreign"}, "baseline"),
                 ({"claim": "Changed claim"}, "claim differs"), ({"correct": False}, "correctness disagrees")]
        for change, error in cases:
            with self.subTest(change=change):
                write(self.run / "result.json", {**self.result, **change})
                with self.assertRaisesRegex(ValueError, error):
                    prepare(*self.episode)

    def test_incomplete_trace_is_skipped(self):
        (self.run / "calls/001/response.json").unlink()
        request = prepare(*self.episode)
        self.assertEqual((request["status"], request["reason"]), ("skipped", "incomplete_saved_trace"))

    def test_candidates_keep_same_prose_and_remain_unreviewed(self):
        request = prepare(*self.episode)
        candidates = collect(request, MEMORY)
        self.assertEqual(candidates["status"], "needs_review")
        self.assertEqual(candidates["prose"], MEMORY)
        self.assertEqual(candidates["memory_items"], [MEMORY])
        self.assertEqual(candidates["sources"], request["sources"])
        self.assertNotIn("cards", candidates)

    def test_invalid_memory_format_is_not_promoted(self):
        responses = ["A general suggestion.", MEMORY.replace("# Memory Item 1", "# Memory Item 2"),
                     MEMORY.replace("## Description", "## Missing"),
                     "\n\n".join(MEMORY.replace("# Memory Item 1", f"# Memory Item {i}") for i in range(1, 5))]
        request = prepare(*self.episode)
        for response in responses:
            with self.subTest(response=response[:40]):
                with self.assertRaisesRegex(ValueError, "format|numbering|one to three"):
                    collect(request, response)

    def test_changed_trace_invalidates_provenance(self):
        request = prepare(*self.episode)
        write(self.run / "calls/001/response.json", {"changed": True})
        with self.assertRaisesRegex(ValueError, "source changed"):
            collect(request, MEMORY)

    def test_offline_cli_round_trip_and_no_overwrite(self):
        prepared, response, output = (self.root / name for name in ("prepared.json", "response.md", "candidates.json"))
        arguments = ["prepare", "--run-dir", str(self.run), "--development-manifest", str(self.dev),
                     "--evaluation-manifest", str(self.evaluation), "--output", str(prepared)]
        response.write_text(MEMORY, encoding="utf-8")
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(main(arguments), 0)
            self.assertEqual(main(["collect", "--prepared", str(prepared), "--response", str(response),
                                   "--output", str(output)]), 0)
            with self.assertRaises(SystemExit):
                main(arguments)
        self.assertEqual(json.loads(output.read_text())["prose"], MEMORY)


if __name__ == "__main__":
    unittest.main()
