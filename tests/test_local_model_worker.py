"""Offline protocol and generation checks using only synthetic model fakes."""
from contextlib import nullcontext
import copy
import io
import json
from types import SimpleNamespace

import pytest

from scripts import local_model_worker as worker


EOS = 0


class Tensor:
    def __init__(self, rows):
        self.rows = rows
        self.shape = (len(rows), len(rows[0]))
        self.devices = []

    def __getitem__(self, index):
        return self.rows[index]

    def to(self, device):
        self.devices.append(device)
        return self


class Tokenizer:
    pad_token_id = None
    eos_token_id = EOS

    def __init__(self, prompt_tokens=3, on_encode=None):
        self.prompt_tokens = prompt_tokens
        self.on_encode = on_encode
        self.seen = []
        self.encoded = None

    def apply_chat_template(self, messages, **kwargs):
        self.seen.append((copy.deepcopy(messages), kwargs))
        if self.on_encode is not None:
            self.on_encode()
        self.encoded = {
            "input_ids": Tensor([[9] * self.prompt_tokens]),
            "attention_mask": Tensor([[1] * self.prompt_tokens]),
        }
        return self.encoded

    def decode(self, tokens, **kwargs):
        assert kwargs == {"skip_special_tokens": True, "clean_up_tokenization_spaces": False}
        return "".join(chr(token) for token in tokens if token != EOS)


class Model:
    def __init__(self, text="reply", *, eos=True, on_generate=None, obey_stopping=True):
        self.text = text
        self.eos = eos
        self.on_generate = on_generate
        self.obey_stopping = obey_stopping
        self.config = SimpleNamespace(max_position_embeddings=1024)
        self.generation_config = SimpleNamespace(eos_token_id=[EOS, 1])
        self.calls = []
        self.device = None
        self.evaluated = False

    def to(self, device):
        self.device = device
        return self

    def eval(self):
        self.evaluated = True
        return self

    def generate(self, **kwargs):
        self.calls.append(kwargs)
        if self.on_generate is not None:
            self.on_generate()
        print("Synthetic model diagnostic.")
        prompt = kwargs["input_ids"][0]
        generated = []
        candidates = [ord(char) for char in self.text] + ([EOS] if self.eos else [])
        for token in candidates[:kwargs["max_new_tokens"]]:
            generated.append(token)
            if self.obey_stopping and any(
                criterion(Tensor([prompt + generated]), None)
                for criterion in kwargs.get("stopping_criteria", [])
            ):
                break
        return Tensor([prompt + generated])


def fake_torch():
    return SimpleNamespace(inference_mode=nullcontext, version=SimpleNamespace(cuda="synthetic"),
                           cuda=SimpleNamespace(get_device_name=lambda _index: "synthetic-gpu"))


def engine(text="reply", **model_kwargs):
    return worker.LocalModelWorker(Tokenizer(), Model(text, **model_kwargs), fake_torch(), "local-qwen")


def request(**changes):
    value = {"messages": [{"role": "user", "content": "Synthetic task."}],
             "max_tokens": 128, "timeout": 30.0}
    value.update(changes)
    return value


def exchange(instance, values):
    source = io.StringIO("".join(
        (value if isinstance(value, str) else json.dumps(value)) + "\n" for value in values
    ))
    output = io.StringIO()
    worker.serve(instance, source, output)
    return [json.loads(line) for line in output.getvalue().splitlines()]


@pytest.mark.parametrize("text,expected", [
    ('  {"a": 1} trailing', {"a": 1}),
    ('\n```json\n{"a": [1, {"b": "}"}]}\n```', {"a": [1, {"b": "}"}]}),
    (json.dumps({"quote": 'an escaped " and \\ and }', "array": [[], {}]}),
     {"quote": 'an escaped " and \\ and }', "array": [[], {}]}),
    ('{}{}', {}),
])
def test_json_object_span_ignores_braces_inside_strings_and_nested_arrays(text, expected):
    start, end = worker.json_object_span(text)
    assert json.loads(text[start:end]) == expected


@pytest.mark.parametrize("text", [
    "", "`", "```json", '{"a":', '{"a": "}', '[{"a": 1}]',
    'Preamble {"a": 1}', '{"a": [1}', '{"a": NaN}', '{"a": Infinity}',
    '{"a": 1,}', '{broken} {"valid": 1}',
])
def test_json_object_stopping_requires_a_complete_valid_leading_object(text):
    assert worker.json_object_span(text) is None


@pytest.mark.parametrize("changes", [
    {"messages": []}, {"messages": "prompt"},
    {"messages": [{"role": "user", "content": ["not text"]}]},
    {"messages": [{"role": "tool", "content": "result"}]},
    {"messages": [{"role": "user", "content": "go", "file": "/private"}]},
    {"max_tokens": True}, {"max_tokens": 0}, {"max_tokens": 1.0},
    {"timeout": 0}, {"timeout": True}, {"timeout": -1}, {"timeout": "30"},
    {"timeout": 10 ** 500},
    {"json_object": "true"}, {"tools": []}, {"model_path": "/other"},
])
def test_invalid_request_fields_are_rejected_without_generating(changes):
    instance = engine()
    result, = exchange(instance, [request(**changes)])
    assert result["status"] == "error"
    assert result["error_type"] == "ProtocolError"
    assert set(result) == {"status", "error_type", "error"}
    assert instance.model.calls == []


def test_jsonl_errors_do_not_desynchronize_the_next_request_or_echo_input():
    result = exchange(engine(), ["private malformed input", '{"timeout": NaN}', request()])
    assert [item["status"] for item in result] == ["error", "error", "ok"]
    assert "private malformed input" not in json.dumps(result)
    assert result[-1]["text"] == "reply"


def test_resident_worker_uses_only_each_requests_messages_and_reports_actual_usage():
    instance = engine("你好\nworld")
    first = request(messages=[{"role": "system", "content": "Only given messages."},
                              {"role": "user", "content": "first"}])
    second = request(messages=[{"role": "user", "content": "second"}])
    replies = exchange(instance, [first, second])
    assert [call[0] for call in instance.tokenizer.seen] == [first["messages"], second["messages"]]
    assert len(instance.model.calls) == 2
    assert replies[0]["text"] == "你好\nworld"
    assert replies[0]["usage"] == {"prompt_tokens": 3, "completion_tokens": 9, "total_tokens": 12}
    assert replies[0]["model"] == "local-qwen"
    assert replies[0]["status"] == "ok"
    assert replies[0]["finish_reason"] == "eos"
    assert isinstance(replies[0]["seconds"], (int, float))
    call = instance.model.calls[0]
    assert call["do_sample"] is False and call["num_beams"] == 1
    assert call["max_new_tokens"] == first["max_tokens"]
    assert 0 < call["max_time"] <= first["timeout"]
    assert call["pad_token_id"] == EOS
    assert "stopping_criteria" not in call
    assert instance.tokenizer.seen[0][1] == {
        "tokenize": True, "add_generation_prompt": True, "return_tensors": "pt",
        "return_dict": True, "truncation": False, "padding": False,
    }
    assert all(value.devices == ["cuda:0"] for value in instance.tokenizer.encoded.values())


def test_json_object_stopping_is_opt_in_and_strips_optional_fence():
    text = '\n```json\n{"final": "done }", "nested": [1, {}]}\n```\nUnneeded prose.'
    instance = engine(text)
    early, full = exchange(instance, [request(json_object=True), request()])
    assert json.loads(early["text"]) == {"final": "done }", "nested": [1, {}]}
    assert early["finish_reason"] == "json_object"
    assert early["usage"]["completion_tokens"] < full["usage"]["completion_tokens"]
    assert full["text"] == text and full["finish_reason"] == "eos"
    assert "stopping_criteria" in instance.model.calls[0]
    assert "stopping_criteria" not in instance.model.calls[1]


def test_json_token_spill_is_removed_but_actual_generated_usage_is_kept():
    instance = engine('{"a":1} trailing', obey_stopping=False)
    reply, = exchange(instance, [request(json_object=True)])
    assert reply["text"] == '{"a":1}'
    assert reply["usage"]["completion_tokens"] == len('{"a":1} trailing') + 1


@pytest.mark.parametrize("text,json_object", [('{"ready":true}', True), ("reply", False)])
def test_completion_after_deadline_is_timeout_even_for_valid_json_or_eos(monkeypatch, text, json_object):
    clock = SimpleNamespace(now=0.0)
    monkeypatch.setattr(worker.time, "monotonic", lambda: clock.now)
    instance = engine(text, on_generate=lambda: setattr(clock, "now", 2.0))
    reply, = exchange(instance, [request(timeout=1, json_object=json_object)])
    assert reply["status"] == reply["finish_reason"] == "timeout"
    assert reply["usage"]["completion_tokens"] > 0


def test_context_reserves_full_requested_output_and_never_truncates():
    instance = engine()
    instance.context_tokens = 10
    reply, = exchange(instance, [request(max_tokens=8)])
    assert reply["status"] == "error" and reply["error_type"] == "ContextLimitError"
    assert "prompt_tokens (3) + max_tokens (8)" in reply["error"]
    assert "nothing was truncated" in reply["error"]
    assert instance.model.calls == []
    assert all(not value.devices for value in instance.tokenizer.encoded.values())


def test_native_context_limit_also_applies():
    instance = engine()
    instance.model.config.max_position_embeddings = 10
    limited = worker.LocalModelWorker(instance.tokenizer, instance.model, fake_torch(), "local", 100)
    assert limited.context_tokens == 10
    # Exactly fitting the context reservation is allowed.
    reply, = exchange(limited, [request(max_tokens=7)])
    assert reply["status"] == "ok"


def test_token_limit_does_not_retry_or_expand_output():
    instance = engine("long response", eos=False)
    reply, = exchange(instance, [request(max_tokens=3)])
    assert reply["text"] == "lon" and reply["finish_reason"] == "length"
    assert reply["usage"]["completion_tokens"] == 3
    assert len(instance.model.calls) == 1


def test_tokenization_time_reduces_generation_budget_and_partial_timeout_is_explicit(monkeypatch):
    clock = SimpleNamespace(now=0.0)
    monkeypatch.setattr(worker.time, "monotonic", lambda: clock.now)
    tokenizer = Tokenizer(on_encode=lambda: setattr(clock, "now", 0.25))
    model = Model("partial", eos=False, on_generate=lambda: setattr(clock, "now", 1.01))
    instance = worker.LocalModelWorker(tokenizer, model, fake_torch(), "local")
    reply, = exchange(instance, [request(timeout=1)])
    assert model.calls[0]["max_time"] == pytest.approx(0.75)
    assert reply["status"] == reply["finish_reason"] == "timeout"
    assert reply["seconds"] == 1.01 and reply["text"] == "partial"
    assert len(model.calls) == 1


def test_expired_preparation_budget_never_calls_generate(monkeypatch):
    clock = SimpleNamespace(now=0.0)
    monkeypatch.setattr(worker.time, "monotonic", lambda: clock.now)
    tokenizer = Tokenizer(on_encode=lambda: setattr(clock, "now", 2.0))
    instance = worker.LocalModelWorker(tokenizer, Model(), fake_torch(), "local")
    reply, = exchange(instance, [request(timeout=1)])
    assert reply["error_type"] == "RequestTimeoutError" and reply["status"] == "error"
    assert instance.model.calls == []


def test_native_exception_messages_cannot_leak_prompts_or_environment(capsys):
    def fail():
        raise RuntimeError("PRIVATE_ENV_KEY and /private/weights and confidential prompt")
    instance = engine(on_generate=fail)
    reply, = exchange(instance, [request()])
    captured = capsys.readouterr()
    assert reply == {"status": "error", "error_type": "GenerationError",
                     "error": "Local model request failed."}
    assert "PRIVATE" not in captured.out + captured.err + json.dumps(reply)
    diagnostic = json.loads(captured.err)
    assert diagnostic["event"] == "generation_failure"
    assert diagnostic["exception_type"] == "RuntimeError"
    assert diagnostic["frames"][-1]["function"] == "fail"
    assert all(set(frame) == {"file", "line", "function"} for frame in diagnostic["frames"])
    assert "/private/weights" not in captured.err


def test_oversized_line_is_drained_before_next_request(monkeypatch):
    monkeypatch.setattr(worker, "MAX_REQUEST_CHARS", 150)
    replies = exchange(engine(), ["private" * 100, request()])
    assert len(replies) == 2
    assert replies[0]["error_type"] == "ProtocolError"
    assert replies[1]["status"] == "ok"


def test_loading_is_local_bfloat16_sdpa_cuda_zero_and_disables_cudnn_sdp(tmp_path, monkeypatch):
    seen = []
    model, tokenizer = Model(), Tokenizer()

    def load_model(path, **kwargs):
        seen.append(("model", path, kwargs))
        return model

    def load_tokenizer(path, **kwargs):
        seen.append(("tokenizer", path, kwargs))
        return tokenizer

    torch = SimpleNamespace(
        bfloat16="fake-bfloat16", cuda=SimpleNamespace(is_available=lambda: True),
        backends=SimpleNamespace(cuda=SimpleNamespace(
            enable_cudnn_sdp=lambda value: seen.append(("cudnn_sdp", value)),
        )), inference_mode=nullcontext,
    )
    monkeypatch.setenv("HF_HUB_OFFLINE", "0")
    monkeypatch.setenv("TRANSFORMERS_OFFLINE", "0")
    monkeypatch.setattr(worker, "_load_dependencies", lambda: (
        torch, SimpleNamespace(from_pretrained=load_model),
        SimpleNamespace(from_pretrained=load_tokenizer), list,
    ))
    loaded = worker.load_worker(str(tmp_path), "named-local-model", 24576)
    assert loaded.model is model and loaded.tokenizer is tokenizer
    assert seen == [
        ("cudnn_sdp", False),
        ("tokenizer", str(tmp_path), {"local_files_only": True, "trust_remote_code": False}),
        ("model", str(tmp_path), {"local_files_only": True, "trust_remote_code": False,
                                 "torch_dtype": "fake-bfloat16", "attn_implementation": "sdpa"}),
    ]
    assert model.device == "cuda:0" and model.evaluated


def test_remote_model_identifier_is_rejected_before_importing_dependencies(monkeypatch):
    def forbidden():
        pytest.fail("must not attempt to resolve or download a remote model")
    monkeypatch.setattr(worker, "_load_dependencies", forbidden)
    with pytest.raises(worker.ModelLoadError, match="existing local directory"):
        worker.load_worker("https://example.invalid/weights", "local", 24576)


def test_main_loads_once_and_keeps_loading_and_backend_progress_off_stdout(monkeypatch, capsys):
    import importlib.metadata
    monkeypatch.setattr(importlib.metadata, "version", lambda _name: "synthetic-version")
    loads = []

    def load(*args):
        loads.append(args)
        print("Synthetic loading progress.")
        return engine()

    monkeypatch.setattr(worker, "load_worker", load)
    monkeypatch.setattr(worker.sys, "stdin", io.StringIO(json.dumps(request()) + "\n" + json.dumps(request()) + "\n"))
    assert worker.main(["--model-path", "/local/model", "--model-name", "qwen"]) == 0
    captured = capsys.readouterr()
    assert len(loads) == 1 and loads[0] == ("/local/model", "qwen", 24576)
    assert [json.loads(line)["status"] for line in captured.out.splitlines()] == ["ok", "ok"]
    assert "Synthetic loading progress." in captured.err
    assert "Synthetic model diagnostic." in captured.err


def test_startup_error_is_a_safe_json_line_without_traceback(monkeypatch, capsys):
    def fail(*_args):
        raise RuntimeError("PRIVATE_ENV_KEY")
    monkeypatch.setattr(worker, "load_worker", fail)
    assert worker.main(["--model-path", "/local/model", "--model-name", "qwen"]) == 1
    captured = capsys.readouterr()
    assert json.loads(captured.out) == {
        "status": "error", "error_type": "ModelLoadError", "error": "Local model could not be loaded.",
    }
    assert "PRIVATE_ENV_KEY" not in captured.out + captured.err
    assert "Traceback" not in captured.err
