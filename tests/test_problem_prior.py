import json
from pathlib import Path
import tempfile
import unittest

from scripts.problem_prior import ProblemPrior


class ProblemPriorTests(unittest.TestCase):
    def setUp(self):
        self.source = {"ref": "D1", "title": "Period measurement", "locator": "lab://period",
                       "excerpt": "Specify the length and release angle."}
        self.prior = ProblemPrior("pendulum", "Measure the period", sources=[self.source])
        self.args = {"length": 1, "config": {"damped": False, "replicate": 1}}
        self.prediction = dict(claim="The period is close to two seconds.", check="Measure the specified setup.",
                               tool="measure", arguments=self.args, pointer="/results/0/period", expected=2.0,
                               tolerance=0.1, refs=["D1"])

    def measure(self, period):
        return self.prior.observe("measure", self.args, {"results": [{"period": period}]})

    def test_only_future_matching_observations_can_grade_a_prediction(self):
        past = self.measure(2.0)
        self.assertEqual(past["updates"], [])
        h = self.prior.propose(**{**self.prediction, "refs": [past["id"]]})
        self.assertEqual(h["supporting"], [])
        self.assertEqual(h["status"], "untested")
        result = {"results": [{"period": 7}]}
        self.assertEqual(self.prior.observe("another tool", self.args, result)["updates"], [])
        # Python's True == 1 must not silently change the registered experiment.
        other_args = {"config": {"replicate": True, "damped": False}, "length": 1}
        self.assertEqual(self.prior.observe("measure", other_args, result)["updates"], [])
        args_reordered = {"config": {"replicate": 1, "damped": False}, "length": 1}
        measured = self.prior.observe("measure", args_reordered, {"results": [{"period": 2.1}]})
        self.assertEqual(measured["updates"][0]["status"], "supported")
        self.assertIn("O4", self.prior.guidance())

    def test_type_failure_truncation_or_missing_data_is_inconclusive(self):
        self.prior.propose(**self.prediction)
        results = [
            ({"results": [{"period": 18}]}, False),
            ({"error": "instrument disconnected", "results": [{"period": 18}]}, True),
            ({"status_code": 503, "results": [{"period": -1}]}, True),
            ({"results": []}, True),
            ({"truncated": True, "results": [{"period": -1}]}, True),
            ({"has_more": True, "results": [{"period": 0}]}, True),
            ({"results": [{"period": -1}, "<5 more entries; inspect this path>"]}, True),
            ({"preview": {"results": []}, "source": "E4", "next": "read full result"}, True),
            ({"results": [{"period": 0, "_remaining_keys": 3}]}, True),
            *[({"results": [{"period": x}]}, True) for x in (False, None, "2.1", float("nan"), float("inf"), {})],
        ]
        for result, ok in results:
            with self.subTest(result=result):
                receipt = self.prior.observe("measure", self.args, result, ok=ok)
                self.assertEqual(receipt["updates"][0]["outcome"], "gap")
                self.assertEqual(receipt["updates"][0]["status"], "untested")
                self.assertNotIn("numeric_comparisons", receipt)
        self.assertEqual(self.prior.snapshot()["hypotheses"][0]["contradicting"], [])
        self.assertIn("inconclusive", self.prior.guidance())

    def test_numeric_verdicts_use_inclusive_exact_decimal_limits(self):
        self.prior.propose(**{**self.prediction, "expected": -0.3, "tolerance": 0.1})
        for observed, outcome, position, residual, excess in (
            (-0.4, "support", "inside", "-0.1", "0"),
            (-0.2, "support", "inside", "0.1", "0"),
            (-0.43, "contradict", "below", "-0.13", "0.03"),
            (0, "contradict", "above", "0.3", "0.2"),
        ):
            with self.subTest(observed=observed):
                receipt = self.measure(observed)
                self.assertEqual(receipt["updates"][0]["outcome"], outcome)
                self.assertEqual(receipt["numeric_comparisons"]["H1"],
                                 {"lower": "-0.4", "upper": "-0.2", "position": position,
                                  "observed_minus_expected": residual, "outside_by": excess})
        self.prior.propose(**{**self.prediction, "expected": 10**30, "tolerance": 0.01})
        large = self.measure(10**30 + 1)["numeric_comparisons"]["H2"]
        self.assertEqual((large["position"], large["outside_by"]), ("above", "0.99"))

    def test_resumed_revision_shows_original_limits_and_result_at_the_new_condition(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "prior.json"
            self.prior = ProblemPrior("instrument", "Estimate a response", path=path)
            self.prior.propose(**{**self.prediction, "refs": []})
            self.measure(2.52)
            legacy = self.prior.snapshot()
            del legacy["observations"][0]["numeric_comparisons"]
            del legacy["hypotheses"][0]["previous_condition_observation"]
            path.write_text(json.dumps(legacy), encoding="utf-8")
            prior = ProblemPrior("instrument", "Estimate a response", path=path)
            self.assertIn("predicted interval [1.9, 2.1]: outside by 0.42 (above)", prior.evidence_review("H1"))
            self.assertEqual(prior.snapshot(), legacy)
            prior.propose(**{**self.prediction, "refs": ["O1"], "arguments": {"length": 9},
                             "claim": "Period grows with length", "expected": 7.5, "supersedes": "H1"})
            prior.observe("measure", {"length": 9}, {"results": [{"period": 7.55}]})
            guide = prior.evidence_review("H2")
            self.assertIn("unknown (older record)", guide)
            self.assertIn("No successful return for these arguments", guide)
            self.assertIn("H1/O1", guide)
            self.assertIn("outside by 0.42 (above); observed minus predicted = 0.52", guide)
            self.assertIn('H2/O2 at {"length":9}', guide)
            self.assertIn("predicted interval [7.4, 7.6]: inside", guide)

    def test_prior_exposure_is_recorded_before_registration_and_is_specific_to_the_condition(self):
        self.prior.observe("measure", self.args, {}, ok=False)
        first = self.prior.propose(**self.prediction)
        self.assertIsNone(first["previous_condition_observation"])
        observation = self.measure(1.85)
        old = self.prior.propose(**{**self.prediction, "expected": 1.85, "supersedes": first["id"]})
        self.assertEqual(old["previous_condition_observation"], observation["id"])
        self.assertEqual(old["supporting"], [])
        self.measure(1.85)
        self.assertIn("had already returned O2 before registration", self.prior.evidence_review(old["id"]))
        fresh = self.prior.propose(**{**self.prediction, "arguments": {"length": 2}})
        self.assertIsNone(fresh["previous_condition_observation"])

    def test_live_advice_is_one_new_fact_and_the_full_record_stays_available(self):
        self.assertEqual(self.prior.resume_advisory(), "")
        self.prior.propose(**self.prediction)
        self.assertEqual(self.prior.advisory(self.measure(2.0)), "")
        conflict = self.measure(2.52)
        note = self.prior.advisory(conflict)
        self.assertIn("H1/O2", note)
        self.assertIn("2.52, outside [1.9, 2.1]", note)
        self.assertNotIn("\n", note)
        self.assertLessEqual(len(note), 180)
        self.assertEqual(self.prior.advisory(self.measure(2.52)), "")
        self.prior.propose(**{**self.prediction, "claim": "A differently named mechanism", "supersedes": "H1"})
        self.assertEqual(self.prior.advisory(self.measure(2.52)), "")
        # Fitting the known reading under the same condition is not a new predictive success.
        self.prior.propose(**{**self.prediction, "expected": 2.52, "supersedes": "H2"})
        self.assertEqual(self.prior.advisory(self.measure(2.52)), "")
        fresh = {"length": 11}
        self.prior.propose(**{**self.prediction, "arguments": fresh, "supersedes": "H3", "expected": 5.5})
        hit = self.prior.observe("measure", fresh, {"results": [{"period": 5.48}]})
        self.assertIn("H4/O6", self.prior.advisory(hit))
        self.assertIn("within [5.4, 5.6]", self.prior.resume_advisory())
        self.assertIn("H4/O6", self.prior.evidence_review("H4"))

    def test_conflict_takes_precedence_over_a_gap_and_the_same_gap_stays_quiet(self):
        self.prior.propose(**{**self.prediction, "pointer": "/absent"})
        self.prior.propose(**self.prediction)
        receipt = self.measure(3.0)
        self.assertEqual([u["outcome"] for u in receipt["updates"]], ["gap", "contradict"])
        self.assertIn("H2/O1", self.prior.advisory(receipt))
        failed = self.prior.observe("measure", self.args, {}, ok=False)
        self.assertIn("inconclusive (tool reported failure)", self.prior.advisory(failed))
        self.assertEqual(self.prior.advisory(self.prior.observe("measure", self.args, {}, ok=False)), "")
        self.assertIn("Inconclusive", self.prior.evidence_review("H1"))

    def test_conflicting_evidence_survives_duplicates_and_revision(self):
        first = self.prior.propose(**self.prediction)
        evidence = self.measure(2.04)
        repeated = self.measure(2.04)
        self.assertEqual(repeated["updates"][0]["repeats"], evidence["id"])
        negative = self.measure(2.52)
        h = self.prior.snapshot()["hypotheses"][0]
        self.assertEqual((h["supporting"], h["contradicting"], h["status"]), ([evidence["id"]], [negative["id"]], "mixed"))
        guide = self.prior.guidance()
        self.assertIn("2.52", guide)
        self.assertIn("mixed", guide)
        revised = self.prior.propose(**{**self.prediction, "expected": 2.5, "refs": [negative["id"]],
                                       "supersedes": first["id"]})
        self.assertEqual(revised["status"], "untested")
        self.assertEqual(revised["supersedes"], "H1")
        self.assertEqual(revised["refs"], [negative["id"]])
        last = self.measure(2.52)
        self.assertEqual([(u["hypothesis"], u["outcome"]) for u in last["updates"]], [("H2", "support")])
        old = self.prior.snapshot()["hypotheses"][0]
        self.assertEqual(old["superseded_by"], "H2")
        self.assertEqual(old["contradicting"], [negative["id"]])
        self.assertIn("revises H1", self.prior.guidance())
        with self.assertRaises(ValueError):
            self.prior.propose(**self.prediction, supersedes="H1")

    def test_resume_retains_sources_and_receipts_and_rejects_other_problems(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.json"
            self.prior = ProblemPrior("p", "period", path=path, sources=[self.source])
            self.prior.propose(**self.prediction)
            self.measure(2.0)
            saved = self.prior.snapshot()
            self.assertEqual(ProblemPrior("p", "period", path=path).snapshot(), saved)
            self.assertEqual(ProblemPrior("p", "period").snapshot()["observations"], [])
            with self.assertRaises(ValueError):
                ProblemPrior("other", "period", path=path)
            with self.assertRaises(ValueError):
                ProblemPrior("p", "different", path=path)
            self.assertEqual(json.loads(path.read_text()), saved)
            self.assertIn("lab://period", self.prior.guidance())

    def test_repeating_the_forecast_retains_counterevidence_and_unique_checks(self):
        first = self.prior.propose(**self.prediction)
        self.measure(3.4)
        altered = {**self.prediction, "arguments": {"length": 2}, "supersedes": first["id"]}
        repeat = self.prior.propose(**altered)
        self.assertEqual(repeat["replicates"], first["id"])
        measurement = {"results": [{"period": 3.73}]}
        self.prior.observe("measure", altered["arguments"], measurement)
        self.assertEqual(self.prior.propose(**altered)["id"], repeat["id"])
        self.assertEqual(self.prior.propose(**{**altered, "supersedes": None})["id"], repeat["id"])
        receipt = self.prior.observe("measure", altered["arguments"], measurement)
        self.assertEqual(receipt["updates"][0]["repeats"], "O2")
        self.assertEqual([h["contradicting"] for h in self.prior.snapshot()["hypotheses"]],
                         [["O1"], ["O2"]])
        self.assertIsNone(self.prior.snapshot()["hypotheses"][0]["superseded_by"])

    def test_guidance_resumes_exploratory_values_and_latest_unresolved_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "experiment.json"
            self.prior = ProblemPrior("p", "measure period", path=path, sources=[self.source])
            observation = self.measure(2.17)
            self.prior.observe("calibrate", {"sensor": 42}, {"error": "temporary timeout"})
            failed = self.prior.observe("calibrate", {"sensor": 42},
                                        {"body": "x" * 4000, "error": "no timestamp delivered"})
            self.prior.observe("other", {}, [])
            self.prior.propose(**{**self.prediction, "refs": [observation["id"]]})
            reopened = ProblemPrior("p", "measure period", path=path)
            self.assertEqual((reopened.problem_id, reopened.objective), ("p", "measure period"))
            guide = reopened.guidance()
            self.assertIn("Exploratory observation O1", guide)
            self.assertIn('"period":2.17', guide)
            self.assertIn('"length":1', guide)
            self.assertIn("Attempt still failing O3", guide)
            self.assertIn("no timestamp delivered", guide)
            self.assertNotIn("temporary timeout", guide)
            self.assertEqual(reopened.snapshot()["hypotheses"][0]["status"], "untested")
            self.assertLessEqual(len(failed["summary"]), 400)
            reopened.observe("calibrate", {"sensor": 42}, {"enabled": True, "units": "seconds"})
            self.assertNotIn("Attempt still failing", reopened.guidance())
            self.assertIn("Exploratory observation O5", reopened.guidance())
            self.assertIn("does not prove", reopened.guidance())
            self.assertEqual(reopened.snapshot()["hypotheses"][0]["supporting"], [])

    def test_text_boolean_root_and_escaped_pointers(self):
        def run(pointer, expected, result):
            h = self.prior.propose(**{**self.prediction, "pointer": pointer, "expected": expected, "tolerance": 0})
            receipt = self.prior.observe("measure", self.args, result)
            return next(u for u in receipt["updates"] if u["hypothesis"] == h["id"])

        self.assertEqual(run("/a~1b/~0name", "blue", {"a/b": {"~name": "green"}})["outcome"], "contradict")
        self.assertEqual(run("", True, 1)["outcome"], "gap")
        self.assertEqual(run("", True, False)["outcome"], "contradict")
        self.assertEqual(run("", "serial", "only the prefix ...")["outcome"], "gap")
        self.assertEqual(run("", 2**62, 2**62 + 1)["outcome"], "contradict")
        with self.assertRaises(ValueError):
            self.prior.propose(**{**self.prediction, "pointer": "broken"})
        with self.assertRaises(ValueError):
            self.prior.propose(**{**self.prediction, "refs": ["other problem's reference"]})

    def test_brief_finding_includes_signed_delta_and_review_supports_sources_and_all(self):
        prior = ProblemPrior("p-delta", "check delta and source review", sources=[self.source])
        h1 = prior.propose(**{**self.prediction, "refs": [self.source["ref"]]})
        receipt = prior.observe("measure", self.args, {"results": [{"period": 2.52}]})
        note = prior.advisory(receipt)
        self.assertIn("2.52, outside [1.9, 2.1] (delta=+0.52)", note)
        self.assertLessEqual(len(note), 180)
        # Full source passage and overview on demand
        src_view = prior.evidence_review(self.source["ref"])
        self.assertIn(self.source["locator"], src_view)
        self.assertIn(self.source["excerpt"], src_view)
        all_view = prior.evidence_review("all")
        self.assertIn(f"Available source refs: {self.source['ref']}", all_view)
        self.assertIn(h1["id"], all_view)
        # Prospective revision and structured audit summary
        fresh = {"length": 4}
        prior.propose(**{**self.prediction, "arguments": fresh, "expected": 4.0,
                         "supersedes": h1["id"], "refs": [receipt["id"]]})
        prior.observe("measure", fresh, {"results": [{"period": 4.02}]})
        audit = prior.audit_summary()
        self.assertEqual(audit["sources_total"], 1)
        self.assertEqual(audit["sources_cited"], 1)
        self.assertEqual(audit["hypotheses_total"], 2)
        self.assertEqual(audit["prospective_hypotheses"], 2)
        self.assertEqual(audit["post_hoc_hypotheses"], 0)
        self.assertEqual(audit["prospective_revisions"], 1)
        self.assertEqual(audit["supported_prospective_revisions"], 1)
        self.assertEqual(audit["unique_tool_conditions"], 2)
        self.assertEqual(audit["repeated_tool_conditions"], 0)

        # JSON-structured evidence_review leaves no multi-line prose formatting
        all_json = prior.evidence_review("all", as_json=True)
        self.assertEqual(all_json["problem_id"], "p-delta")
        self.assertEqual([h["id"] for h in all_json["hypotheses"]], ["H1", "H2"])
        src_json = prior.evidence_review(self.source["ref"], as_json=True)
        self.assertEqual(src_json["ref"], self.source["ref"])
        h2_json = prior.evidence_review("H2", as_json=True)
        self.assertEqual([c["id"] for c in h2_json["checks"]], ["H1", "H2"])

    def test_unit_switch_notice_advisories_and_epistemic_final_check(self):
        prior = ProblemPrior("u-test", "check unit switches and final checks", sources=[self.source])
        prior.propose(**self.prediction)
        prior.observe("measure", self.args, {"results": [{"period": 2.9}], "unit": "mJ", "spec_note": "Saturates > 5"})
        prior.observe("measure", {"length": 3}, {"results": [{"period": 4.2}], "truncated": True})
        o3 = prior.observe("measure", {"length": 5}, {"results": [{"period": 6.0}], "unit": "J"})
        self.assertIn("unit switched to 'J' (earlier mJ)", prior.advisory(o3))
        notes = prior.epistemic_final_check(min_distinct_conditions=3)
        joined = "\n".join(notes)
        self.assertIn("[contradicted]", joined)
        self.assertIn("mJ vs J", joined)
        self.assertIn("truncated/saturated", joined)
        self.assertIn("Instrument notice recorded", joined)
        self.assertIn("Only 2 distinct clean", joined)


if __name__ == "__main__":
    unittest.main()
