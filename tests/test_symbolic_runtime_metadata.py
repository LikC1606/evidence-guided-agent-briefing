import json

from scripts.symbolic_runtime_metadata import extract_token_usage


def test_extracts_codex_jsonl_turn_usage() -> None:
    text = "\n".join(
        [
            json.dumps({"type": "thread.started", "thread_id": "t1"}),
            json.dumps(
                {
                    "type": "turn.completed",
                    "usage": {"input_tokens": 120, "output_tokens": 35},
                }
            ),
        ]
    )

    assert extract_token_usage(text) == {"input_tokens": 120, "output_tokens": 35}


def test_extracts_nested_deepscientist_token_usage() -> None:
    text = json.dumps(
        {
            "ok": True,
            "result": {
                "telemetry": {
                    "token_usage": {
                        "input_tokens": 90,
                        "output_tokens": 10,
                        "total_tokens": 100,
                    }
                }
            },
        }
    )

    assert extract_token_usage(text) == {"input_tokens": 90, "output_tokens": 10}


def test_missing_usage_is_explicitly_empty() -> None:
    assert extract_token_usage("not json") == {}
