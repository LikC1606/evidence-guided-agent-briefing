#!/usr/bin/env python3
"""Build the EGAB wheel, install it into a clean venv, and run CLI smoke checks."""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
import subprocess
import sys
import tempfile
import threading
import venv
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def isolated_python_env() -> dict[str, str]:
    env = dict(os.environ)
    for key in ("PIP_USER", "PYTHONPATH", "PYTHONUSERBASE"):
        env.pop(key, None)
    return env


def run_command(command: list[str], cwd: Path | None = None, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def build_wheel(dist_dir: Path) -> subprocess.CompletedProcess[str]:
    return run_command(
        [sys.executable, "-m", "pip", "wheel", "--no-build-isolation", "--no-deps", "-w", str(dist_dir), str(ROOT)],
        cwd=ROOT,
        env=isolated_python_env(),
    )


def run_cli_check(name: str, command: list[str], env: dict[str, str] | None = None) -> dict[str, object]:
    result = run_command(command, env=env)
    payload: dict[str, object] = {
        "name": name,
        "command": command,
        "returncode": result.returncode,
        "status": "ok" if result.returncode == 0 else "failed",
    }
    if result.stdout.strip():
        payload["stdout"] = result.stdout.strip()
    if result.stderr.strip():
        payload["stderr"] = result.stderr.strip()[-4000:]
    return payload


def standalone_agent_checks(python: Path, egab: Path, tmp_path: Path, env: dict[str, str]) -> list[dict[str, object]]:
    """Check the installed API and console using an offline synthetic endpoint."""
    fresh = tmp_path / "standalone-agent"
    workspace = fresh / "work"
    workspace.mkdir(parents=True)
    (workspace / "input.txt").write_text("21\n", encoding="utf-8")
    clean_env = {key: value for key, value in env.items()
                 if not key.startswith("EGAB_") and key != "OPENAI_API_KEY"}
    # Never route the local fixture through a machine-configured HTTP proxy.
    clean_env["NO_PROXY"] = clean_env["no_proxy"] = "127.0.0.1,localhost"

    def summary(name: str, command: list[str]) -> dict[str, object]:
        result = run_command(command, cwd=fresh, env=clean_env)
        check: dict[str, object] = {
            "name": name, "returncode": result.returncode,
            "status": "ok" if result.returncode == 0 else "failed",
        }
        if result.returncode:
            check["stderr"] = result.stderr[-2000:]
            check["stdout"] = result.stdout[-2000:]
        return check

    api_script = "\n".join([
        "from egab import Agent, AgentConfig, OpenAICompatibleModel, Tool",
        "model = OpenAICompatibleModel('http://127.0.0.1:9/v1', 'synthetic-api-only', api_key='')",
        "tool = Tool('double', 'Synthetic API smoke', {'type':'object','properties':{'value':{'type':'integer'}},'required':['value']}, lambda args: args['value'] * 2)",
        "assert tool.execute({'value': 21}) == 42",
        "agent = Agent(model, workspace='work', tools=[tool], config=AgentConfig(max_steps=3))",
        "assert agent.tools['double'] is tool",
    ])
    checks = [
        summary("standalone_agent_help", [str(egab), "run", "--help"]),
        summary("standalone_agent_api", [str(python), "-I", "-c", api_script]),
    ]
    requests: list[dict[str, object]] = []
    fixture_errors: list[str] = []
    fixture_model = "synthetic-wheel-install-fixture"

    class ScriptedModel(BaseHTTPRequestHandler):
        def log_message(self, *_args) -> None:
            pass

        def do_POST(self) -> None:
            try:
                if self.path != "/v1/chat/completions" or self.headers.get("Authorization"):
                    raise ValueError("fixture expected a local request without credentials")
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 1024 * 1024:
                    raise ValueError("fixture request length is invalid")
                request = json.loads(self.rfile.read(length))
                if request.get("model") != fixture_model:
                    raise ValueError("fixture model differs from the configured synthetic model")
                step = len(requests)
                requests.append(request)
                if step == 0:
                    action = {"tool": "read_file", "arguments": {"path": "input.txt"}}
                elif step == 1:
                    observed = json.loads(request["messages"][-1]["content"])
                    if observed["tool"] != "read_file" or not observed["observation"]["ok"]:
                        raise ValueError("fixture did not receive the read_file observation")
                    number = int(observed["observation"]["result"]["content"].strip())
                    if number != 21:
                        raise ValueError("fixture read_file observation must contain 21")
                    action = {"tool": "write_file", "arguments": {"path": "answer.txt", "content": f"{number * 2}\n"}}
                elif step == 2:
                    observed = json.loads(request["messages"][-1]["content"])
                    if observed["tool"] != "write_file" or not observed["observation"]["ok"]:
                        raise ValueError("fixture did not receive the write_file observation")
                    if (workspace / "answer.txt").read_text(encoding="utf-8") != "42\n":
                        raise ValueError("fixture write_file did not create the expected file")
                    action = {"final": "42"}
                else:
                    raise ValueError("fixture received more than three model calls")
                body = json.dumps({
                    "model": fixture_model,
                    "choices": [{"message": {"role": "assistant", "content": json.dumps(action)}}],
                    "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
                }).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            except (ValueError, KeyError, TypeError, IndexError, OSError) as error:
                fixture_errors.append(f"{type(error).__name__}: {error}")
                self.send_error(500, "Synthetic fixture contract failed")

    server = ThreadingHTTPServer(("127.0.0.1", 0), ScriptedModel)
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    clean_env["EGAB_BASE_URL"] = f"http://127.0.0.1:{server.server_port}/v1"
    clean_env["EGAB_MODEL"] = fixture_model
    check: dict[str, object] = {"name": "standalone_agent_synthetic_loop", "synthetic": True, "status": "failed"}
    try:
        result = subprocess.run(
            [str(egab), "run", "Double the number in input.txt, write answer.txt, and report the result.",
             "--workspace", "work", "--out", "run", "--max-steps", "3", "--max-model-calls", "3",
             "--timeout", "10", "--request-timeout", "3", "--json"],
            cwd=fresh, env=clean_env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=15,
        )
        check["returncode"] = result.returncode
        if result.returncode:
            raise ValueError(f"installed egab run exited {result.returncode}: {result.stderr[-1500:]}")
        payload = json.loads(result.stdout)
        saved = json.loads((fresh / "run" / "result.json").read_text(encoding="utf-8"))
        if payload != saved:
            raise ValueError("stdout result differs from the saved result JSON")
        expected = {"status": "completed", "answer": "42", "model_calls": 3, "actor_calls": 3, "tool_calls": 2}
        if any(payload.get(key) != value for key, value in expected.items()):
            raise ValueError("synthetic run result or call counts differ from the fixture contract")
        if len(requests) != 3 or fixture_errors:
            raise ValueError("synthetic endpoint request contract failed")
        if (workspace / "input.txt").read_text(encoding="utf-8") != "21\n" or (workspace / "answer.txt").read_text(encoding="utf-8") != "42\n":
            raise ValueError("synthetic run files differ from the expected input/output")
        check.update(status="ok", model_calls=3, tool_calls=2, answer="42", files_verified=True, result_json_verified=True)
    except (ValueError, OSError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
        check["error"] = f"{type(error).__name__}: {error}"[-2000:]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
    if thread.is_alive():
        check.update(status="failed", error="Synthetic fixture server did not stop")
    if fixture_errors:
        check["fixture_errors"] = fixture_errors[:3]
    checks.append(check)
    return checks


def collaboration_agent_checks(python: Path, egab: Path, tmp_path: Path, env: dict[str, str]) -> list[dict[str, object]]:
    """Verify the installed collaboration interface with a synthetic local peer."""
    fresh = tmp_path / "collaboration-agent"
    knowledge = fresh / "knowledge"
    knowledge.mkdir(parents=True)
    guide = "Synthetic supporting material; the main agent controls environment actions.\n"
    (knowledge / "guide.md").write_text(guide, encoding="utf-8")
    clean_env = {key: value for key, value in env.items()
                 if not key.startswith("EGAB_") and key != "OPENAI_API_KEY"}
    clean_env["NO_PROXY"] = clean_env["no_proxy"] = "127.0.0.1,localhost"

    def summary(name: str, command: list[str]) -> dict[str, object]:
        result = run_command(command, cwd=fresh, env=clean_env)
        check: dict[str, object] = {"name": name, "returncode": result.returncode,
                                   "status": "ok" if result.returncode == 0 else "failed"}
        if result.returncode:
            check["stderr"] = result.stderr[-2000:]
            check["stdout"] = result.stdout[-2000:]
        return check

    api_script = "\n".join([
        "import json",
        "from egab import EGAB, CollaborationConfig, ModelReply, OpenAICompatibleModel",
        "model = OpenAICompatibleModel('http://127.0.0.1:9/v1', 'synthetic-api-only', api_key='')",
        "egab = EGAB(model, knowledge='knowledge', config=CollaborationConfig(max_model_calls=2))",
        "session = egab.start('Support the main agent', task_id='synthetic-api-session')",
        "assert session.as_tool().name == 'ask_egab'",
        "session.observe(action='main agent looked', observation='visible evidence')",
        "assert session.report()['model_calls'] == 0",
        "assert session.close()['closed'] is True",
        "class LocalPeer:",
        "    def generate(self, messages, *, timeout):",
        "        return ModelReply(json.dumps({'tool': 'respond_to_main_agent', 'arguments': {'message': 'No additional finding.', 'sources': []}}))",
        "peer = EGAB(LocalPeer(), experience=True, config=CollaborationConfig(max_model_calls=2))",
        "with peer.start('Support a non-database task', environment_id='synthetic-generic') as chat:",
        "    tool = chat.as_tool()",
        "    assert set(tool.parameters['properties']) == {'question', 'candidate', 'context'}",
        "    chat.observe(action={'inspect': 'cabinet'}, observation={'visible': ['cabinet 1']})",
        "    source = chat.tools['read_public_evidence'].execute({'evidence_id': 'O1'})['source']",
        "    assert source['observation'] == {'visible': ['cabinet 1']}",
        "    assert chat.report()['model_calls'] == 0",
        "    assert chat.report()['automatic_extraction_supported'] is False",
        "    reply = tool.execute({'question': 'What should I consider?', 'candidate': {'action': 'QUERY', 'content': 'SELECT 1'}})",
        "    assert set(reply) == {'reply_id', 'status', 'message', 'sources', 'delivered_evidence'}",
        "    assert reply['status'] == 'ok' and reply['message'] == 'No additional finding.'",
        "    assert chat.chat('Help with another question.').sources == []",
        "    assert chat.report()['model_calls'] == 2",
        "assert chat.closed",
        "with peer.start('Next independent task', environment_id='synthetic-generic') as next_task:",
        "    assert not next_task.source_registry and next_task.report()['model_calls'] == 0",
    ])
    checks = [
        summary("collaboration_agent_help", [str(egab), "collaborate", "--help"]),
        summary("collaboration_agent_api", [str(python), "-I", "-c", api_script]),
    ]
    requests: list[dict[str, object]] = []
    fixture_errors: list[str] = []
    fixture_model = "synthetic-installed-collaboration-fixture"

    class ScriptedCollaborator(BaseHTTPRequestHandler):
        def log_message(self, *_args) -> None:
            pass

        def do_POST(self) -> None:
            try:
                if self.path != "/v1/chat/completions" or self.headers.get("Authorization"):
                    raise ValueError("fixture expected a local request without credentials")
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 1024 * 1024:
                    raise ValueError("fixture request length is invalid")
                request = json.loads(self.rfile.read(length))
                if request.get("model") != fixture_model:
                    raise ValueError("fixture requires the configured synthetic model")
                step = len(requests)
                requests.append(request)
                visible = json.dumps(request["messages"], ensure_ascii=False)
                if "main-action-picked-item" not in visible or "main-observation-marker-21" not in visible:
                    raise ValueError("main-agent action and observation did not reach the collaborator")
                if step == 0:
                    kind, message = "question", "Which cabinet is the target?"
                elif step == 1:
                    if "cabinet 1" not in visible or "reply-000001" not in visible:
                        raise ValueError("main-agent answer is missing its pending-question identity")
                    kind, message = "suggestion", "The main agent can place the item in cabinet 1."
                else:
                    raise ValueError("fixture received more than two model calls")
                action = {"tool": "respond_to_main_agent", "arguments": {"kind": kind, "message": message}}
                body = json.dumps({"model": fixture_model,
                    "choices": [{"message": {"role": "assistant", "content": json.dumps(action)}}],
                    "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
                }).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            except (ValueError, KeyError, TypeError, IndexError, OSError) as error:
                fixture_errors.append(f"{type(error).__name__}: {error}")
                self.send_error(500, "Synthetic collaboration fixture contract failed")

    commands = [
        {"op": "start", "task": "Support the main agent in placing an item", "task_id": "synthetic-main-task"},
        {"op": "observe", "action": "main-action-picked-item", "observation": "main-observation-marker-21"},
        {"op": "ask", "question": "What evidence is missing?"},
        {"op": "ask", "question": "The target is cabinet 1", "reply_to": "reply-000001"},
        {"op": "close"},
    ]
    server = ThreadingHTTPServer(("127.0.0.1", 0), ScriptedCollaborator)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    clean_env["EGAB_BASE_URL"] = f"http://127.0.0.1:{server.server_port}/v1"
    clean_env["EGAB_MODEL"] = fixture_model
    check: dict[str, object] = {"name": "collaboration_agent_synthetic_loop", "synthetic": True, "status": "failed"}
    try:
        result = subprocess.run(
            [str(egab), "collaborate", "--knowledge", "knowledge", "--out", "run",
             "--max-model-calls", "2", "--timeout", "5", "--request-timeout", "3"],
            input="\n".join(json.dumps(command) for command in commands) + "\n",
            cwd=fresh, env=clean_env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=15,
        )
        check["returncode"] = result.returncode
        if result.returncode:
            raise ValueError(f"installed egab collaborate exited {result.returncode}: {result.stderr[-1500:]}")
        replies = [json.loads(line) for line in result.stdout.splitlines()]
        if len(replies) != len(commands) or any(not reply.get("ok") for reply in replies):
            raise ValueError("synthetic JSONL commands did not each receive a successful response")
        if [reply.get("op") for reply in replies] != [command["op"] for command in commands]:
            raise ValueError("synthetic JSONL response order differs from command order")
        first, second = replies[2]["result"], replies[3]["result"]
        if first["kind"] != "question" or first["reply_id"] != "reply-000001":
            raise ValueError("the collaborator did not ask its first question")
        if second["kind"] != "suggestion" or second["in_reply_to"] != first["reply_id"]:
            raise ValueError("the collaborator did not continue from the main-agent answer")
        saved = json.loads((fresh / "run" / "report.json").read_text(encoding="utf-8"))
        if saved != replies[-1]["result"] or saved["model_calls"] != 2 or not saved["closed"]:
            raise ValueError("saved collaboration report differs from the closed two-call session")
        events = [json.loads(line) for line in (fresh / "run" / "events.jsonl").read_text(encoding="utf-8").splitlines()]
        if not any(event.get("event") == "main_observation" for event in events):
            raise ValueError("main-agent observation was not recorded")
        if len(requests) != 2 or fixture_errors:
            raise ValueError("the synthetic collaboration endpoint request contract failed")
        if (knowledge / "guide.md").read_text(encoding="utf-8") != guide:
            raise ValueError("the collaborator changed its supporting material")
        check.update(status="ok", model_calls=2, reply_kinds=["question", "suggestion"],
                     report_json_verified=True, knowledge_unchanged=True)
    except (ValueError, OSError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
        check["error"] = f"{type(error).__name__}: {error}"[-2000:]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
    if thread.is_alive():
        check.update(status="failed", error="Synthetic collaboration fixture server did not stop")
    if fixture_errors:
        check["fixture_errors"] = fixture_errors[:3]
    checks.append(check)
    return checks


def check_wheel_install() -> dict[str, object]:
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        dist_dir = tmp_path / "dist"
        env_dir = tmp_path / "venv"
        dist_dir.mkdir(parents=True, exist_ok=True)
        build = build_wheel(dist_dir)
        wheels = sorted(dist_dir.glob("*.whl"))
        payload: dict[str, object] = {
            "build_returncode": build.returncode,
            "wheel_count": len(wheels),
            "checks": [],
        }
        if build.returncode != 0 or len(wheels) != 1:
            payload.update(
                {
                    "status": "failed",
                    "stdout": build.stdout[-4000:],
                    "stderr": build.stderr[-4000:],
                }
            )
            return payload

        # Match the POSIX venv CLI default, including relocatable Python runtimes.
        venv.EnvBuilder(with_pip=True, symlinks=os.name != "nt").create(env_dir)
        python = env_dir / "bin" / "python"
        egab = env_dir / "bin" / "egab"
        isolated_env = isolated_python_env()
        isolated_env["PATH"] = f"{env_dir / 'bin'}{os.pathsep}{isolated_env.get('PATH', '')}"
        install = run_cli_check("pip_install_wheel", [str(python), "-m", "pip", "install", "--no-deps", str(wheels[0])], env=isolated_env)
        checks = [
            install,
            run_cli_check("egab_version", [str(egab), "--version"], env=isolated_env),
            run_cli_check("egab_doctor", [str(egab), "doctor"], env=isolated_env),
            run_cli_check("database_benchmark_help", [str(egab), "benchmark-database", "--help"], env=isolated_env),
            run_cli_check("database_benchmark_imports", [str(python), "-I", "-c",
                "from scripts.benchmark_database import DatabaseSession; "
                "from scripts.experience_memory import ExperienceBank; "
                "from scripts.database_evidence import annotate_receipt; "
                "assert annotate_receipt({'action': 'QUERY', 'content': 'SELECT missing FROM items'}, "
                "'Query result (1/15):\\nERROR: no such column: missing')['error_kind'] == 'missing_column'"], env=isolated_env),
            run_cli_check(
                "operation_memory_help",
                [str(egab), "operation-memory", "--help"],
                env=isolated_env,
            ),
            run_cli_check(
                "operation_memory_demo",
                [str(egab), "operation-memory", "demo", "--out", str(tmp_path / "operation-memory-demo")],
                env=isolated_env,
            ),
            run_cli_check(
                "operation_study_help",
                [str(egab), "operation-study", "--help"],
                env=isolated_env,
            ),
            run_cli_check(
                "operation_study_demo",
                [str(egab), "operation-study", "demo", "--out", str(tmp_path / "operation-study-demo")],
                env=isolated_env,
            ),
            run_cli_check(
                "coverage_contract_help",
                [str(egab), "coverage-contract", "--help"],
                env=isolated_env,
            ),
            run_cli_check(
                "coverage_contract_demo",
                [str(egab), "coverage-contract", "demo", "--out", str(tmp_path / "coverage-contract-demo")],
                env=isolated_env,
            ),
            run_cli_check(
                "coverage_contract_sdk",
                [
                    str(python),
                    "-I",
                    "-c",
                    "from egab import EpistemicCoverageContract; "
                    "ecc = EpistemicCoverageContract(); "
                    "ecc.start_episode('Count rows in items'); "
                    "ecc.observe_query('SELECT name FROM sqlite_master WHERE type=\\'table\\'', 'name\\n---\\nitems\\n'); "
                    "assert ecc.check_pre_query('SELECT * FROM missing_tbl').code == 'F2b_CONTRADICTED_MISSING_TABLE'",
                ],
                env=isolated_env,
            ),
            run_cli_check(
                "appworld_episode_help",
                [str(egab), "appworld-episode", "--help"],
                env=isolated_env,
            ),
            run_cli_check(
                "appworld_study_help",
                [str(egab), "appworld-study", "--help"],
                env=isolated_env,
            ),
            run_cli_check(
                "vectorization_assets",
                [str(egab), "prior-task-vectorization", "--check-only"],
                env=isolated_env,
            ),
            run_cli_check(
                "vectorization_study_smoke_help",
                [str(egab), "prior-study-vectorization-smoke", "--help"],
                env=isolated_env,
            ),
            run_cli_check(
                "vectorization_autoresearch_help",
                [str(egab), "prior-vectorization-autoresearch", "--help"],
                env=isolated_env,
            ),
            run_cli_check(
                "vectorization_endpoint_scoring_help",
                [str(egab), "prior-vectorization-autoresearch-score", "--help"],
                env=isolated_env,
            ),
            run_cli_check(
                "cifar10_assets",
                [str(egab), "prior-task-cifar10", "--check-only"],
                env=isolated_env,
            ),
            run_cli_check(
                "whoandwhen_assets",
                [str(egab), "prior-task-whoandwhen", "--check-only"],
                env=isolated_env,
            ),
            run_cli_check(
                "yelp_assets",
                [str(egab), "prior-task-yelp", "--check-only"],
                env=isolated_env,
            ),
            run_cli_check("egab_self_test", [str(egab), "self-test"], env=isolated_env),
        ]
        checks.extend(standalone_agent_checks(python, egab, tmp_path, isolated_env))
        checks.extend(collaboration_agent_checks(python, egab, tmp_path, isolated_env))
        payload["wheel"] = str(wheels[0])
        payload["checks"] = checks
        payload["status"] = "ok" if all(check["status"] == "ok" for check in checks) else "failed"
        return payload


def main() -> int:
    payload = check_wheel_install()
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if payload["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
