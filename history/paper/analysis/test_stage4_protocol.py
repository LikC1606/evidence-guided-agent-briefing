"""Focused regression checks for fixed output budgets and late-failure retention."""
import json
import sys
from pathlib import Path
from unittest.mock import patch
import urllib.error

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import egab_llm_client as client
import run_ds1000_egab as runner


def response(text="", finish="length", tokens=4096):
    return {"choices": [{"message": {"content": text}, "finish_reason": finish}],
            "usage": {"prompt_tokens": 20, "completion_tokens": tokens}}


def main():
    with patch.object(client, "_post", return_value=response()) as post:
        reply = client.chat([], max_tokens=4096, retries=2, expand_on_length=False)
        assert post.call_count == 1 and reply["completion_tokens"] == 4096
        assert reply["finish_reason"] == "length" and not reply["text"]
        assert reply["calls"][0]["max_tokens"] == 4096
    with patch.object(client, "_post", side_effect=[response(), response("x=1", "stop", 3)]):
        reply = client.chat([], max_tokens=4096, retries=2)
        assert reply["completion_tokens"] == 4099 and reply["prompt_tokens"] == 40
        assert [c["max_tokens"] for c in reply["calls"]] == [4096, 8192]
    with patch.object(client, "_post", side_effect=TimeoutError("test")), patch.object(client.time, "sleep"):
        try:
            client.chat([], retries=2, expand_on_length=False)
            raise AssertionError("expected transport error")
        except client.LLMError as exc:
            assert len(exc.calls) == 2 and all(not c["usage_available"] for c in exc.calls)
    problem = {"prompt": "test", "metadata": {"library": "Pandas", "problem_id": 0, "test_case_cnt": 1}}
    matched = runner.build_prompt(problem, "prior", "stage4")
    wrong = runner.build_prompt(problem, "mismatched_prior", "stage4")
    assert matched.split("### Method")[0] == wrong.split("### Method")[0]
    assert matched.splitlines()[-1] == wrong.splitlines()[-1]
    assert "check_dtype" not in matched and "mismatched" not in wrong
    reply = {"text": "x=1", "prompt_tokens": 20, "completion_tokens": 3, "elapsed_s": 0.1,
             "finish_reason": "stop", "calls": []}
    fail = {"passed": 0, "total": 1, "all_passed": False, "errors": ["test 1: assertion failed"]}
    with patch.object(runner, "chat", side_effect=[reply, client.LLMError("late failure", [{"status": "transport_error"}])]), \
            patch.object(runner, "evaluate_solution", return_value=fail):
        row = runner.run_problem(problem, "prior", 3, "test", 4096, 0.6, protocol="stage4")
        assert row["attempts"][0]["all_passed"] is False and "error" in row["attempts"][1]
        assert row["attempts"][0]["completion_tokens"] == 3
        assert row["max_rounds"] == 3 and row["protocol"] == "stage4"
    print("Stage-4 fixed-budget, token accounting, wrapper and late-failure checks passed")

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from aggregate_stage4 import outcome, repetitions, bootstrap
    failed = {"round": 1, "all_passed": False, "code": "x=1", "errors": ["test 1: assertion failed"]}
    late = {"attempts": [failed, {"round": 2, "error": "timeout"}]}
    assert outcome(late, 1) == 0 and outcome(late, 2) is None and outcome(late, 3) is None
    early = {"attempts": [{"round": 1, "all_passed": True}]}
    assert all(outcome(early, k) == 1 for k in (1, 2, 3))
    assert outcome(None, 1) is None
    ceiling = {"attempts": [{**failed, "round": k, "code": "", "finish_reason": "length"}
                            for k in (1, 2, 3)]}
    assert outcome(ceiling, 3) == 0
    assert repetitions(ceiling)["exact_repeats"] == 0 and repetitions(ceiling)["empty_output_pairs"] == 2
    formatted = {"attempts": [failed, {**failed, "round": 2, "code": "x = 1 # comment"}]}
    assert repetitions(formatted)["ast_repeats"] == 1 and repetitions(formatted)["exact_repeats"] == 0
    assert bootstrap([("Numpy", 1, 1), ("Numpy", 1, 1)])[2] == 1
    print("Stage-4 observed-prefix, ceiling, empty-code and family checks passed")


if __name__ == "__main__":
    main()
