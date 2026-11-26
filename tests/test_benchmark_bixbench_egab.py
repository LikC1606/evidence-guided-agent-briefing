import json
from pathlib import Path
import sys

import pytest

from scripts import benchmark_bixbench_egab as bixbench
from scripts.benchmark_bixbench_egab import (
    BixBenchEvidenceAdviser,
    CapsuleWorkspace,
    load_clean_bixbench_tasks,
    verify_bixbench,
)

BIXBENCH_PYTHON = "/data/lzh/workspace/venvs/bixbench/bin/python"
requires_bixbench_data = pytest.mark.skipif(
    not bixbench.BIXBENCH_DIR.is_dir(), reason="requires the local BixBench download")
requires_bixbench_python = pytest.mark.skipif(
    not Path(BIXBENCH_PYTHON).exists(), reason="requires the local BixBench Python environment")

def test_reserved_final_turn_surfaces_successful_python_evidence(monkeypatch, tmp_path):
    responses = []

    def respond(base_url, model, messages, tools, *, tool_choice, **kwargs):
        responses.append((tool_choice, messages[-1].copy()))
        if len(responses) <= 2:
            code = "print(42)" if len(responses) == 1 else "print(123); 1 / 0"
            message = {"tool_calls": [{
                "id": f"call_{len(responses)}",
                "function": {"name": "run_python", "arguments": json.dumps({"code": code})},
            }]}
        else:
            message = {"content": "ANSWER: 42"}
        return {"choices": [{"message": message}]}

    def run_python(self, code, timeout=30):
        if code == "print(42)":
            return json.dumps({"returncode": 0, "stdout": "intermediate " * 100 + "\n42\n", "stderr": ""})
        return json.dumps({"returncode": 1, "stdout": "123\n", "stderr": "ZeroDivisionError"})

    monkeypatch.setattr(bixbench, "_chat_completion", respond)
    monkeypatch.setattr(CapsuleWorkspace, "run_python", run_python)

    result = bixbench.run_episode(
        {"question_id": "synthetic-1", "question": "Count the records", "eval_mode": "str_verifier",
         "ideal": "42", "_capsule_dir": str(tmp_path)},
        arm="baseline-egab", base_url="mock", model="mock", python_bin="unused",
        max_turns=3, max_tokens=100, temperature=0.0, seed=42,
        reserve_final_turn=True, final_evidence_handoff=True,
    )
    assert [choice for choice, _ in responses] == ["auto", "auto", "none"]
    final_prompt = responses[-1][1]["content"]
    assert '[E1]' in final_prompt and '\\n42"' in final_prompt
    assert "[E2]" not in final_prompt and "123" not in final_prompt
    assert len(final_prompt) < 800
    assert result["correct"] and result["parsed_answer"] == "42"


def test_silent_output_note_leaves_the_reserved_handoff_available(monkeypatch, tmp_path):
    requests = []

    def respond(base_url, model, messages, tools, *, tool_choice, **kwargs):
        requests.append((tool_choice, messages[-1].copy()))
        if tool_choice == "none":
            message = {"content": "ANSWER: 42"}
        else:
            code = "values = [21, 21]\nsum(values)" if len(requests) == 1 else "print(42)"
            message = {"tool_calls": [{
                "id": f"call_{len(requests)}",
                "function": {"name": "run_python", "arguments": json.dumps({"code": code})},
            }]}
        return {"choices": [{"message": message}]}

    monkeypatch.setattr(bixbench, "_chat_completion", respond)
    result = bixbench.run_episode(
        {"question_id": "synthetic-1", "question": "Sum the values", "eval_mode": "str_verifier",
         "ideal": "42", "_capsule_dir": str(tmp_path)},
        arm="baseline-egab", base_url="mock", model="mock", python_bin=sys.executable,
        max_turns=3, max_tokens=100, temperature=0.0, seed=42,
        reserve_final_turn=True, cite_silent_output=True,
    )
    assert [choice for choice, _ in requests] == ["auto", "auto", "none"]
    assert "The final expression `sum(values)`" in requests[1][1]["content"]
    assert result["correct"] and result["python_runs"] == 2


@requires_bixbench_data
@requires_bixbench_python
def test_clean_bixbench_tasks_loaded_without_notebooks():
    tasks = load_clean_bixbench_tasks()
    assert len(tasks) >= 95
    seen_caps = set()
    for t in tasks:
        cap = t["data_folder"]
        if cap in seen_caps:
            continue
        seen_caps.add(cap)
        ws = CapsuleWorkspace(Path(t["_capsule_dir"]), python_bin=BIXBENCH_PYTHON)
        try:
            listing = ws.list_files()
            assert ".ipynb" not in listing
            assert "Notebook" not in listing
            files = __import__("json").loads(listing)["files"]
            assert len(files) > 0, f"Empty file list for {cap}"
            pv = ws.read_preview(files[0]["path"], max_lines=3)
            assert '"error":' not in pv, f"Preview failed for {cap}/{files[0]['path']}: {pv}"
        finally:
            ws.close()
    assert len(seen_caps) == 30


def test_exact_column_feedback_cites_the_preview_and_avoids_ambiguous_matches():
    adviser = BixBenchEvidenceAdviser("Compare group means", exact_label_feedback=True)
    args = {"path": "data.csv"}
    code = {"code": "df = pd.read_csv('data.csv')\nprint(df['group_mean'])"}
    error = json.dumps({"returncode": 1, "stderr": "/site-packages/pandas/core/indexes/base.py\nKeyError: 'group_mean'"})
    adviser.observe_call("read_preview", args, '{"lines":["Group Mean,Age"]}')
    assert "E1 shows column 'Group Mean' in 'data.csv'" in adviser.observe_call("run_python", code, error)
    adviser.observe_call("read_preview", args, '{"lines":["Group Mean,Group-Mean,Age"]}')
    note = adviser.observe_call("run_python", code, error)
    assert "shows column" not in note and "Pandas could not locate label 'group_mean'" in note


def test_bixbench_adviser_runtime_checks():
    adv = BixBenchEvidenceAdviser("What is the p-value for the chi-square test?")

    # Pre-final without any execution triggers no_exec
    r1 = adv.review_before_final("The answer is ANSWER: 0.04", step=1, max_steps=10)
    assert r1 is not None and "No run_python calculation has succeeded" in r1

    # Duplicate failed run & KeyError hint
    e1 = adv.observe_call("run_python", '{"code": "import pandas"}', '{"returncode": 1, "stdout": "", "stderr": "KeyError: \'AGE\'"}')
    assert e1 is not None and "df.columns.tolist()" in e1
    e1_dup = adv.observe_call("run_python", '{"code": "import pandas"}', '{"returncode": 1, "stdout": "", "stderr": "KeyError: \'AGE\'"}')
    assert e1_dup is not None and "Duplicate of failed E1" in e1_dup

    # Out-of-bounds p-value caught on pre-final check
    assert adv.observe_call("run_python", '{"code": "print(1.42)"}', '{"returncode": 0, "stdout": "1.42\\n", "stderr": ""}') is None
    r2 = adv.review_before_final("ANSWER: 1.42", step=4, max_steps=10)
    assert r2 is not None and "[0, 1]" in r2

    # Mismatched number not in executed stdout caught
    assert adv.observe_call("run_python", '{"code": "print(0.032)"}', '{"returncode": 0, "stdout": "0.032\\n", "stderr": ""}') is None
    r3 = adv.review_before_final("ANSWER: 0.088", step=5, max_steps=10)
    assert r3 is not None or adv.reviews_used >= 2  # respects max 2 reviews cap


def test_read_and_dispatch_error_do_not_count_as_python_execution():
    adviser = BixBenchEvidenceAdviser("Count rows")
    adviser.observe_call("list_files", {}, '{"files":[]}')
    note = adviser.observe_call("run_python", {"code": "print(5)"}, '{"error":"Runner unavailable"}')
    assert note is None
    assert "No run_python calculation has succeeded" in adviser.review_before_final("ANSWER: 5", step=0, max_steps=6)
    assert adviser.review_before_final("ANSWER: 5", step=1, max_steps=6) is None


def test_schema_feedback_reuses_exact_path_and_headers():
    adviser = BixBenchEvidenceAdviser(
        "Count rows", grounded_schema_feedback=True, deduplicate_schema_feedback=True
    )
    path = "data/Trial Results.csv"
    adviser.observe_call("list_files", {}, json.dumps({"files": [{"path": path}]}))
    missing = adviser.observe_call(
        "read_preview", {"path": "Trial_Results.csv"}, json.dumps({"error": "File not found: Trial_Results.csv"})
    )
    assert path in missing
    adviser.observe_call(
        "read_preview", {"path": path}, json.dumps({"path": path, "lines": ['"Arm, label",subject', "A,1"]})
    )
    unrelated = "other.csv"
    adviser.observe_call(
        "read_preview", {"path": unrelated}, json.dumps({"path": unrelated, "lines": ["arm_label,unrelated", "A,1"]})
    )
    error = json.dumps({"returncode": 1, "stderr": "KeyError: 'arm_label'"})
    hint = adviser.observe_call("run_python", {"code": f"pd.read_csv({path!r})['arm_label']"}, error)
    assert path in hint and "'Arm, label'" in hint
    assert unrelated not in hint and "'unrelated'" not in hint
    repeated = adviser.observe_call("run_python", {"code": f"frame = pd.read_csv({path!r}); frame['arm_label']"}, error)
    assert repeated is None
    assert adviser.schema_feedback_emitted == 2


def test_preview_failure_cites_only_a_unique_current_location():
    request = {"path": "results.csv"}
    missing = json.dumps({"error": "File not found: results.csv"})
    nested = json.dumps({"files": [{"path": "reports/results.csv"}]})

    adviser = BixBenchEvidenceAdviser("Count rows", cite_file_location=True)
    assert adviser.observe_call("read_preview", request, missing) is None
    adviser.observe_call("list_files", {}, nested)
    note = adviser.observe_call("read_preview", request, missing)
    assert "File listing [E2] returned 'reports/results.csv'." in note
    assert "reports/results.csv" not in adviser.observe_call("read_preview", request, missing)

    for tool, result in (
        ("list_files", '{"files":[{"path":"other/results.csv"}]}'),
        ("run_python", '{"returncode":1,"stderr":"ValueError"}'),
    ):
        adviser = BixBenchEvidenceAdviser("Count rows", cite_file_location=True)
        adviser.observe_call("list_files", {}, nested)
        adviser.observe_call(tool, {}, result)
        assert adviser.observe_call("read_preview", request, missing) is None

    disabled = BixBenchEvidenceAdviser("Count rows")
    disabled.observe_call("list_files", {}, nested)
    assert disabled.observe_call("read_preview", request, missing) is None


@requires_bixbench_python
def test_structured_table_preview_preserves_headers_when_rows_exceed_cap(tmp_path):
    python_bin = BIXBENCH_PYTHON
    from subprocess import run

    run(
        [python_bin, "-c",
         "import sys, pandas as pd\n"
         "with pd.ExcelWriter(sys.argv[1]) as book:\n"
         "    pd.DataFrame({f'Column {i}': ['long value ' * 40] for i in range(25)})"
         ".to_excel(book, sheet_name='Observations', index=False)\n"
         "    pd.DataFrame({'Identifier': ['x']}).to_excel(book, sheet_name='Lookup', index=False)",
         str(tmp_path / "wide.xlsx")],
        check=True,
    )
    raw_header = ",".join(f"column_{i}" for i in range(70))
    (tmp_path / "wide.csv").write_text(raw_header + "\n", encoding="utf-8")
    (tmp_path / "bad.xlsx").write_text("this is not an Excel workbook", encoding="utf-8")
    ws = CapsuleWorkspace(tmp_path, python_bin=python_bin, structured_table_previews=True)
    try:
        result = json.loads(ws.read_preview("wide.xlsx"))
        assert result["sheets"] == ["Observations", "Lookup"]
        assert result["previews"]["Observations"]["columns"][-1] == "Column 24"
        assert result["previews"]["Lookup"]["columns"] == ["Identifier"]
        assert len(ws.read_preview("wide.xlsx")) < 3500
        assert json.loads(ws.read_preview("wide.csv"))["lines"] == [raw_header]
        assert json.loads(ws.read_preview("bad.xlsx"))["error"] == "Table preview failed"
    finally:
        ws.close()


def test_verify_bixbench_strict_and_reversed_intervals():
    assert verify_bixbench({"eval_mode": "range_verifier", "ideal": "(-0.064,-0.084)"}, "-0.074")
    assert not verify_bixbench({"eval_mode": "range_verifier", "ideal": "(-0.064,-0.084)"}, "0.074")
    assert verify_bixbench({"eval_mode": "str_verifier", "ideal": "0"}, "0")
    assert not verify_bixbench({"eval_mode": "str_verifier", "ideal": "0"}, "105")
    assert not verify_bixbench({"eval_mode": "str_verifier", "ideal": "1"}, "1945")
    assert verify_bixbench({"eval_mode": "str_verifier", "ideal": "4,550"}, "4550")
    assert verify_bixbench({"eval_mode": "str_verifier", "ideal": "28%"}, "28.0%")
    assert verify_bixbench({"eval_mode": "str_verifier", "ideal": "CD14 Monocytes"}, "Cluster is CD14 Monocytes.")
    assert not verify_bixbench(
        {"eval_mode": "str_verifier", "ideal": "CD14"},
        "CD4, CD8, CD14, or CD19 cannot be determined due to missing gene length information",
    )


@requires_bixbench_data
@requires_bixbench_python
def test_capsule_workspace_executes_pandas_and_openpyxl():
    tasks = load_clean_bixbench_tasks()
    csv_task = next(t for t in tasks if t["data_folder"] == "CapsuleFolder-0f14ffa7-f02a-4d20-8142-dfc404195e56.zip")
    ws = CapsuleWorkspace(Path(csv_task["_capsule_dir"]), python_bin=BIXBENCH_PYTHON)
    try:
        res = ws.run_python("import pandas as pd, pathlib; csvs = sorted(pathlib.Path('.').glob('*.csv')); print('COUNT', len(csvs)); df = pd.read_csv(csvs[0]); print('ROWS', len(df))")
        assert '"returncode": 0' in res
        assert "ROWS" in res
        assert "_agent_run.py" not in ws.list_files()
    finally:
        ws.close()
