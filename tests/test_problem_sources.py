import re
import tempfile
import unittest
from pathlib import Path

from scripts.problem_sources import select_problem_sources


class ProblemSourcesTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)

    def test_passage_matches_english_question_and_points_to_verbatim_lines(self):
        manual = self.directory / "instrument.md"
        manual.write_bytes(
            b"# Oven manual\r\nHeating time controls the ramp.\r\n\r\n"
            b"## Calibration\r\nSubtract the detector dark current.\r\n"
            b"Measure the dark frame at the same exposure.\r\n"
        )
        other = self.directory / "fluid.txt"
        other.write_text("Estimate density by dividing mass by volume.", encoding="utf-8")
        question = "How should I measure and subtract the detector dark current?"
        matches = select_problem_sources(question, [other, manual, manual], limit=1)
        self.assertEqual(len(matches), 1)
        found = matches[0]
        self.assertEqual(set(found), {"ref", "title", "locator", "excerpt"})
        self.assertEqual(found["title"], "Calibration")
        self.assertEqual(found["locator"], f"{manual}#L5-L6")
        raw_lines = manual.read_bytes().decode().splitlines(keepends=True)
        self.assertEqual(found["excerpt"], "".join(raw_lines[4:6]).rstrip("\r\n"))
        self.assertEqual(select_problem_sources(question, [manual, other]), matches)
        manual.write_bytes(manual.read_bytes().replace(b"same exposure", b"calibrated exposure"))
        new = select_problem_sources(question, [manual])[0]
        self.assertEqual(new["locator"], found["locator"])
        self.assertNotEqual(new["ref"], found["ref"])

    def test_chinese_query_can_match_a_tail_of_a_long_undelimited_line(self):
        text = self.directory / "光学.txt"
        line = "背景" * 1000 + "光谱峰值的计算须先验证谱线分辨率。"
        text.write_text(line, encoding="utf-8")
        [found] = select_problem_sources("如何确定光谱分辨率？", [text])
        self.assertEqual(found["locator"], f"{text}#L1")
        self.assertIn("谱线分辨率", found["excerpt"])
        self.assertIn(found["excerpt"], line)
        self.assertLessEqual(len(found["excerpt"]), 900)

    def test_section_name_retrieves_a_formula_and_single_han_terms_match_prose(self):
        manual = self.directory / "notes.md"
        manual.write_text("## Beer–Lambert law\nA = εlc.\n\n## 热力学\n记录系统的熵变化。", encoding="utf-8")
        [formula] = select_problem_sources("What is the Beer–Lambert law?", [manual], limit=1)
        self.assertEqual(formula["excerpt"], "A = εlc.")
        self.assertEqual(formula["locator"], f"{manual}#L2")
        [thermo] = select_problem_sources("熵", [manual])
        self.assertEqual(thermo["excerpt"], "记录系统的熵变化。")

    def test_empty_or_unrelated_sources_produce_no_facts(self):
        available = self.directory / "notes.md"
        available.write_text("# Pendulum\nPeriod depends on length.", encoding="utf-8")
        self.assertEqual(select_problem_sources("Pendulum period", []), [])
        self.assertEqual(select_problem_sources("diffraction lattice", [available]), [])
        self.assertEqual(select_problem_sources("how should it be", [available]), [])
        self.assertEqual(select_problem_sources("period", [available], limit=0), [])
        with self.assertRaises(FileNotFoundError):
            select_problem_sources("period", [self.directory / "missing.txt"])
        with self.assertRaisesRegex(ValueError, "Markdown or plain-text"):
            select_problem_sources("period", [self.directory / "raw.pdf"])

    def test_limit_and_path_order_do_not_change_tied_choices(self):
        files = [self.directory / name for name in ("a.md", "c.md", "b.md")]
        for file in files:
            file.write_text("# Method\nMeasure the optical bandwidth.", encoding="utf-8")
        expected = select_problem_sources("optical bandwidth", files, limit=2)
        self.assertEqual(expected, select_problem_sources("optical bandwidth", reversed(files), limit=2))
        self.assertEqual([Path(row["locator"].split("#L")[0]).name for row in expected], ["a.md", "b.md"])
        self.assertTrue(all(re.fullmatch(r"SRC-[0-9a-f]{20}", row["ref"]) for row in expected))

    def test_compile_evidence_brief_separates_constraints_models_and_legacy_cautions(self):
        from scripts.problem_sources import classify_source_role, compile_evidence_brief

        srcs = [
            {"ref": "SRC-1", "title": "Legacy Batch A Calibration (Deprecated)", "locator": "a.md#L1",
             "excerpt": "Old rig followed y = 5*x."},
            {"ref": "SRC-2", "title": "Safety Ceiling and Unit Rule", "locator": "b.md#L1",
             "excerpt": "Valid only below cutoff 400 C; unit switches to mJ below 1 J."},
            {"ref": "SRC-3", "title": "Reaction Decay Model", "locator": "c.md#L1",
             "excerpt": "Reversible decay follows Ceq + (C0 - Ceq)*exp(-k*t)."},
        ]
        self.assertEqual(classify_source_role(srcs[0]), "LEGACY_OR_CAUTION")
        self.assertEqual(classify_source_role(srcs[1]), "LOCAL_CONSTRAINT")
        self.assertEqual(classify_source_role(srcs[2]), "MODEL_OR_METHOD")
        brief = compile_evidence_brief(srcs)
        self.assertIn("[Validated Constraints & Telemetry Rules]", brief)
        self.assertIn("[Candidate Mechanisms & Diagnostic Equations]", brief)
        self.assertIn("[Legacy / Scope Cautions", brief)
        self.assertLess(brief.index("SRC-2"), brief.index("SRC-3"))
        self.assertLess(brief.index("SRC-3"), brief.index("SRC-1"))
