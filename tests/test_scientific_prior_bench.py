"""Unit tests for the 12-task Scientific Problem Prior Benchmark suite."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from scripts.agent_model import ModelReply
from scripts.problem_prior import ProblemPrior
from scripts.scientific_prior_bench import (
    DEFAULT_MANUALS_DIR,
    build_tasks,
    build_tasks_v1,
    format_opening_excerpts,
    grade_episode,
    parse_scientific_answer,
    render_markdown_report,
    retrieve_task_sources,
    run_episode,
    summarize_benchmark,
)


class _ScriptedModel:
    def __init__(self, *replies):
        self._replies = [json.dumps(r) if isinstance(r, dict) else r for r in replies]
        self.requests = []
        self.model = "scripted-test"

    def generate(self, messages, *, timeout=None):
        self.requests.append(messages)
        if not self._replies:
            raise AssertionError("ScriptedModel ran out of replies")
        return ModelReply(
            text=self._replies.pop(0),
            usage={"prompt_tokens": 100, "completion_tokens": 40, "total_tokens": 140},
            model=self.model,
        )


class ScientificPriorBenchTests(unittest.TestCase):
    def setUp(self):
        self.tasks = build_tasks()
        self.by_id = {t.task_id: t for t in self.tasks}

    def test_twelve_tasks_across_six_plus_domains_and_deterministic(self):
        self.assertEqual(len(self.tasks), 12)
        self.assertEqual(len(self.by_id), 12)
        self.assertGreaterEqual(len({t.domain for t in self.tasks}), 6)
        # Held-out targets must never be directly measurable
        heldout_probes = {
            "num_quadrature_order": {"panels": 1024},
            "num_ode_stability": {"dt": 0.005},
            "phys_spring_calibration": {"force_n": 12.0},
            "phys_pendulum_damping": {"cycle": 10},
            "therm_cooling_law": {"time_min": 24.0},
            "elec_rc_filter": {"freq_hz": 1000.0},
            "chem_reaction_order": {"time_s": 20.0},
            "bio_enzyme_kinetics": {"substrate_mm": 160.0},
            "opt_photodiode_saturation": {"distance_m": 12.0},
            "fluid_drag_regime": {"speed_ms": 20.0},
            "bio_growth_model": {"time_h": 14.0},
            "data_calorimetry_units": {"mass_g": 200.0, "delta_t_k": 25.0},
        }
        for tid, probe in heldout_probes.items():
            res = self.by_id[tid].tool_fn(probe)
            self.assertIn("error", res, f"Held-out probe should be blocked on {tid}: {res}")

    def test_oracle_passes_all_and_nominal_fails_all(self):
        for t in self.tasks:
            oracle = f"MECHANISM: {t.true_mechanism}\nPREDICTION: {t.true_prediction}\nREASONING: exact"
            nominal = f"MECHANISM: {t.nominal_mechanism}\nPREDICTION: {t.nominal_prediction}\nREASONING: nominal"
            self.assertTrue(grade_episode(t, oracle)["strict_pass"], t.task_id)
            self.assertFalse(grade_episode(t, nominal)["strict_pass"], t.task_id)
            self.assertFalse(grade_episode(t, nominal)["prediction_correct"], t.task_id)

    def test_special_physical_traps_and_problem_prior_incomplete_detection(self):
        # ODE divergence trap
        div = self.by_id["num_ode_stability"].tool_fn({"dt": 0.4})
        self.assertTrue(div.get("diverged") and "error" in div)

        # Photodiode saturation triggers ProblemPrior incomplete/gap detection
        sat = self.by_id["opt_photodiode_saturation"].tool_fn({"distance_m": 1.5})
        self.assertTrue(sat.get("truncated"))
        prior = ProblemPrior("opt-test", "Test photodiode saturation")
        prior.propose(
            claim="Ideal inverse square",
            check="Measure at 1.5 m",
            tool="measure_photodiode",
            arguments={"distance_m": 1.5},
            pointer="/counts",
            expected=8533.3,
            tolerance=50.0,
        )
        receipt = prior.observe("measure_photodiode", {"distance_m": 1.5}, sat, ok=True)
        self.assertTrue(receipt["incomplete"])
        self.assertEqual(receipt["updates"][0]["outcome"], "gap")

        # Calorimetry mJ unit & tare check
        cal = self.by_id["data_calorimetry_units"].tool_fn({"mass_g": 50.0, "delta_t_k": 5.0})
        self.assertEqual(cal["unit"], "mJ")
        self.assertAlmostEqual(cal["raw_energy"], 1946000.0, places=2)

    def test_manuals_retrieve_expected_handbook_without_truncation_or_leakage(self):
        for t in self.tasks:
            sources = retrieve_task_sources(t, manuals_dir=DEFAULT_MANUALS_DIR)
            self.assertGreaterEqual(len(sources), 1, t.task_id)
            self.assertTrue(
                any(t.expected_manual in s["locator"] for s in sources),
                f"{t.task_id} missed {t.expected_manual}: {[s['locator'] for s in sources]}",
            )
            block = format_opening_excerpts(sources)
            self.assertNotIn("[excerpt shortened]", block, f"Manual excerpt truncated on {t.task_id}")
            # Neutrality sanity check: manual should not say 'the active mechanism is'
            for s in sources:
                low = s["excerpt"].lower()
                self.assertNotIn("active mechanism is", low)
                self.assertNotIn("ground truth", low)

    def test_answer_parser_handles_scientific_notation_and_formatting(self):
        cands = ("first_order", "second_order", "fourth_order")
        p1 = parse_scientific_answer(
            "**MECHANISM:** `first_order`\n**PREDICTION:** 4.8828e-5\nREASONING: ok", cands
        )
        self.assertTrue(p1["parse_ok"])
        self.assertEqual(p1["mechanism"], "first_order")
        self.assertAlmostEqual(p1["prediction"], 4.8828e-5, places=10)

        p2 = parse_scientific_answer(
            "MECHANISM: first_order\nPREDICTION: 4.88 × 10^-5 (error)\nREASONING: ok", cands
        )
        self.assertTrue(p2["parse_ok"])
        self.assertAlmostEqual(p2["prediction"], 4.88e-5, places=10)

        p3 = parse_scientific_answer("I think it is first_order.", cands)
        self.assertFalse(p3["parse_ok"])

        fractional = parse_scientific_answer("MECHANISM: first_order\nPREDICTION: -.5", cands)
        self.assertEqual(fractional["prediction"], -0.5)
        out_of_range = parse_scientific_answer("MECHANISM: first_order\nPREDICTION: 1e309", cands)
        self.assertIsNone(out_of_range["prediction"])
        self.assertFalse(out_of_range["parse_ok"])

    def test_offline_three_arm_smoke_run_and_summary(self):
        task = self.by_id["phys_spring_calibration"]
        sources = retrieve_task_sources(task)
        src_ref = sources[0]["ref"]

        # plain fails by anchoring on nominal
        plain_model = _ScriptedModel(
            {"tool": "measure_spring", "arguments": {"force_n": 2.0}},
            {"final": "MECHANISM: hooke_ideal\nPREDICTION: 6.0\nREASONING: matched at 2 N."},
        )
        ep_plain = run_episode(task, "plain", plain_model)
        self.assertFalse(ep_plain["grade"]["strict_pass"])
        self.assertEqual(ep_plain["bench_calls"], 1)

        # manual_only checks two points and succeeds
        manual_model = _ScriptedModel(
            {"tool": "measure_spring", "arguments": {"force_n": 2.0}},
            {"tool": "measure_spring", "arguments": {"force_n": 8.0}},
            {"final": "MECHANISM: hooke_zero_offset\nPREDICTION: 4.20\nREASONING: linear with offset 0.36."},
        )
        ep_manual = run_episode(task, "manual_only", manual_model)
        self.assertTrue(ep_manual["grade"]["strict_pass"])
        self.assertIn("Background excerpts:", manual_model.requests[0][1]["content"])

        # egab_prior registers prediction -> contradiction with delta -> prospective revision -> review
        egab_model = _ScriptedModel(
            {
                "tool": "measure_spring",
                "arguments": {"force_n": 5.0},
                "prediction": {
                    "claim": "Ideal Hooke k=2.0 gives x=2.5 cm at 5 N",
                    "check": "Test 5 N",
                    "pointer": "/extension_cm",
                    "expected": 2.5,
                    "tolerance": 0.05,
                    "refs": [src_ref],
                },
            },
            {
                "tool": "measure_spring",
                "arguments": {"force_n": 8.0},
                "prediction": {
                    "claim": "Zero-offset Hooke x=0.36+0.32F gives 2.92 cm at 8 N",
                    "check": "Test 8 N",
                    "pointer": "/extension_cm",
                    "expected": 2.92,
                    "tolerance": 0.05,
                    "supersedes": "H1",
                    "refs": [src_ref, "O1"],
                },
            },
            {"tool": "review_problem_evidence", "arguments": {"hypothesis_id": "all"}},
            {"final": "MECHANISM: hooke_zero_offset\nPREDICTION: 4.20\nREASONING: H2 supported at 8 N."},
        )
        ep_egab = run_episode(task, "egab_prior", egab_model)
        self.assertTrue(ep_egab["grade"]["strict_pass"])
        self.assertEqual(ep_egab["bench_calls"], 2)
        self.assertEqual(ep_egab["evidence_calls"], 1)
        self.assertIn("delta=-0.54", ep_egab["measurements"][0]["advisory"])
        audit = ep_egab["prior_audit"]
        self.assertEqual(audit["prospective_hypotheses"], 2)
        self.assertEqual(audit["supported_prospective_revisions"], 1)
        self.assertEqual(audit["sources_cited"], 1)

        summary = summarize_benchmark([ep_plain, ep_manual, ep_egab])
        self.assertEqual(summary["arms"]["plain"]["strict_pass"], 0)
        self.assertEqual(summary["arms"]["egab_prior"]["strict_pass"], 1)
        self.assertEqual(summary["paired"]["egab_prior_vs_plain"]["wins"], 1)
        report = render_markdown_report(
            summary,
            [ep_plain, ep_manual, ep_egab],
            {"model": "scripted-test", "temperature": 0.0, "seed": 42, "max_tokens": 2048,
             "extra_body": {}, "max_steps": 10, "max_model_calls": 14},
        )
        self.assertIn("EGAB Epistemic Ledger Audit", report)


class ScientificPriorBenchV2Tests(unittest.TestCase):
    def setUp(self):
        self.manuals = DEFAULT_MANUALS_DIR.parent / "manuals_v2"

    def test_v2_oracle_nominal_manuals_and_unreachable_heldout(self):
        tasks = build_tasks("v2")
        self.assertEqual(len(tasks), 12)
        for t in tasks:
            oracle = f"MECHANISM: {t.true_mechanism}\nPREDICTION: {t.true_prediction}\nREASONING: x"
            nominal = f"MECHANISM: {t.nominal_mechanism}\nPREDICTION: {t.nominal_prediction}\nREASONING: x"
            self.assertTrue(grade_episode(t, oracle)["strict_pass"], t.task_id)
            self.assertFalse(grade_episode(t, nominal)["strict_pass"], t.task_id)
            self.assertEqual(len(t.candidate_mechanisms), len(set(t.candidate_mechanisms)))
            self.assertIn(t.true_mechanism, t.candidate_mechanisms)
            sources = retrieve_task_sources(t, manuals_dir=self.manuals)
            self.assertTrue(any(t.expected_manual in s["locator"] for s in sources), t.task_id)
            self.assertNotIn("[excerpt shortened]", format_opening_excerpts(sources), t.task_id)
            self.assertIn("at most 6 bench measurements", t.prompt)

    def test_v2_noise_is_deterministic_bounded_and_budget_is_enforced(self):
        a = {t.task_id: t for t in build_tasks("v2")}
        b = {t.task_id: t for t in build_tasks("v2")}
        t1, t2 = a["v2_enzyme_noisy"], b["v2_enzyme_noisy"]
        r1 = t1.tool_fn({"substrate_mm": 10.0})
        self.assertEqual(r1, t2.tool_fn({"substrate_mm": 10.0}))
        self.assertLessEqual(abs(r1["rate_umol_min"] / (1200.0 / 22.5) - 1.0), 0.0151)  # true v(10) = 53.33
        # repeating the same condition draws different noise; budget then runs out
        self.assertNotEqual(r1, t1.tool_fn({"substrate_mm": 10.0}))
        for s in (1.0, 2.0, 3.0, 4.0):
            self.assertNotIn("error", t1.tool_fn({"substrate_mm": s}))
        self.assertIn("exhausted", t1.tool_fn({"substrate_mm": 5.0})["error"])
        # out-of-range probes do not consume budget
        fresh = {t.task_id: t for t in build_tasks("v2")}["v2_enzyme_noisy"]
        self.assertIn("outside", fresh.tool_fn({"substrate_mm": 160.0})["error"])
        for s in (1, 2, 3, 4, 5, 6):
            self.assertNotIn("error", fresh.tool_fn({"substrate_mm": float(s)}))

    def test_v2_hidden_effects_are_only_in_edges_or_notes(self):
        t = {x.task_id: x for x in build_tasks("v2")}
        self.assertIn("6.5 cm", t["v2_spring_coil_bind"].tool_fn({"force_n": 2.0})["spec_note"])
        self.assertIn("0.00316", t["v2_filter_feedthrough"].tool_fn({"freq_hz": 100.0})["spec_note"])
        self.assertIn("halved", t["v2_drag_crisis"].tool_fn({"speed_ms": 2.0})["spec_note"])
        self.assertEqual(t["v2_calorimeter_autorange"].tool_fn({"mass_g": 30.0, "delta_t_k": 5.0})["unit"], "mJ")
        self.assertEqual(t["v2_calorimeter_autorange"].tool_fn({"mass_g": 100.0, "delta_t_k": 5.0})["unit"], "J")
        self.assertTrue(t["v2_photodiode_noisy"].tool_fn({"distance_m": 1.0})["truncated"])
        self.assertTrue(t["v2_ode_floor"].tool_fn({"dt": 0.3}).get("diverged"))

    def test_v1_default_suite_is_unchanged(self):
        self.assertEqual([x.task_id for x in build_tasks()], [x.task_id for x in build_tasks_v1()])
        self.assertEqual(len(build_tasks_v1()), 12)

    def test_controlled_json_evidence_and_non_retaining_runner(self):
        task = {x.task_id: x for x in build_tasks("v2")}["v2_spring_coil_bind"]
        model = _ScriptedModel(
            {"tool": "review_problem_evidence", "arguments": {"hypothesis_id": "all"}},
            'LEAKED_CALCULATION {"final":"MECHANISM: hooke_zero_offset_coil_bind\\nPREDICTION: 6.5\\nREASONING: ok"}',
            {"final": "MECHANISM: hooke_zero_offset_coil_bind\nPREDICTION: 6.5\nREASONING: ok"},
        )
        ep = run_episode(
            task,
            "egab_prior",
            model,
            manuals_dir=self.manuals,
            evidence_format="json",
            retain_invalid_response=False,
        )
        self.assertTrue(ep["grade"]["strict_pass"])
        obs = json.loads(model.requests[1][-1]["content"])["observation"]
        self.assertIsInstance(obs["result"], dict)
        self.assertNotIn("LEAKED_CALCULATION", json.dumps(model.requests[2]))


class ScientificPriorBenchV3Tests(unittest.TestCase):
    def setUp(self):
        self.manuals = DEFAULT_MANUALS_DIR.parent / "manuals_v3"

    def test_v3_24_tasks_oracle_nominal_budgets_and_manuals(self):
        from scripts.scientific_prior_bench import build_task_bundles

        bundles = build_task_bundles("v3")
        self.assertEqual(len(bundles), 24)
        self.assertEqual(len({b["task"].task_id for b in bundles}), 24)
        self.assertEqual(len([b for b in bundles if b["archetype"] == "resumed_handoff_notebook"]), 6)
        for b in bundles:
            t = b["task"]
            oracle = f"MECHANISM: {t.true_mechanism}\nPREDICTION: {t.true_prediction}\nREASONING: exact"
            nominal = f"MECHANISM: {t.nominal_mechanism}\nPREDICTION: {t.nominal_prediction}\nREASONING: nominal"
            self.assertTrue(grade_episode(t, oracle)["strict_pass"], t.task_id)
            self.assertFalse(grade_episode(t, nominal)["strict_pass"], t.task_id)
            srcs = retrieve_task_sources(t, manuals_dir=self.manuals, limit=4)
            self.assertTrue(any(t.expected_manual in s["locator"] for s in srcs), t.task_id)
            self.assertNotIn("[excerpt shortened]", format_opening_excerpts(srcs, limit=4), t.task_id)

    def test_v3_runner_equips_calc_tool_to_all_arms_and_isolates_epistemic_review(self):
        from scripts.scientific_prior_bench import build_task_bundles

        bundle = next(b for b in build_task_bundles("v3") if b["task"].task_id == "v3_mfc_autorange")
        task = bundle["task"]
        m_plain = _ScriptedModel(
            {"tool": "python_calc", "arguments": {"expression": "140*7 + 35"}},
            {"final": "MECHANISM: autorange_sccm_slpm_tare\nPREDICTION: 1015\nREASONING: ok"},
        )
        ep_plain = run_episode(
            task, "plain", m_plain, manuals_dir=self.manuals,
            calc_tool=True, retain_invalid_response=False, source_limit=4,
        )
        self.assertTrue(ep_plain["grade"]["strict_pass"])
        self.assertEqual(ep_plain["calc_calls"], 1)

        m_egab = _ScriptedModel(
            {"tool": "python_calc", "arguments": {"expression": "140*1 + 35"}},
            {"tool": "cal_flow", "arguments": {"setpoint_v": 1.0}},
            {"tool": "cal_flow", "arguments": {"setpoint_v": 4.0}},
            {"final": "MECHANISM: sccm_zero_intercept\nPREDICTION: 1225\nREASONING: guess"},
            {"final": "MECHANISM: autorange_sccm_slpm_tare\nPREDICTION: 1015\nREASONING: fixed after unit switch check"},
        )
        ep_egab = run_episode(
            task, "egab_prior", m_egab, manuals_dir=self.manuals,
            calc_tool=True, epistemic_review=True, screen_sources=True,
            evidence_format="json", retain_invalid_response=False, source_limit=4,
        )
        self.assertTrue(ep_egab["grade"]["strict_pass"])
        self.assertEqual(ep_egab["calc_calls"], 1)
        self.assertEqual(ep_egab["epistemic_reviews"], 1)
        # python_calc was NOT counted in ProblemPrior observations
        self.assertEqual(ep_egab["prior_audit"]["observations_total"], 2)


if __name__ == "__main__":
    unittest.main()
