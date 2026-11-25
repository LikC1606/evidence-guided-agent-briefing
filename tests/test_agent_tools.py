import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from scripts.agent_tools import Tool, workspace_tools


class ToolTests(unittest.TestCase):
    def test_custom_tool_validates_before_running_and_spec_is_independent(self):
        received = []
        tool = Tool("advance", "A benchmark action", {
            "type": "object", "properties": {
                "action": {"type": "string", "enum": ["wait", "move"]},
                "count": {"type": "integer", "minimum": 1},
                "options": {"type": "object", "properties": {"enabled": {"type": "boolean"}}},
            }, "required": ["action", "count"],
        }, lambda arguments: received.append(arguments) or {"observation": "ok"})
        spec = tool.spec()
        self.assertEqual(set(spec), {"name", "description", "parameters"})
        spec["parameters"]["required"].clear()
        bad_arguments = [
            [], {}, {"action": "wait", "count": True},
            {"action": "wait", "count": 0}, {"action": "jump", "count": 1},
            {"action": "wait", "count": 1, "unknown": 0},
            {"action": "wait", "count": 1, "options": {"enabled": "yes"}},
        ]
        for arguments in bad_arguments:
            with self.subTest(arguments=arguments), self.assertRaises(ValueError):
                tool.execute(arguments)
        self.assertEqual(received, [])
        self.assertEqual(tool.execute({"action": "move", "count": 2}), {"observation": "ok"})

    def test_arrays_nullable_values_and_additional_properties(self):
        tool = Tool("custom", "Custom schema", {
            "type": "object", "properties": {
                "values": {"type": "array", "items": {"type": ["number", "null"]}},
                "mapping": {"type": "object", "additionalProperties": {"type": "string"}},
            },
        }, lambda arguments: arguments)
        self.assertEqual(tool.execute({"values": [1, 2.5, None], "mapping": {"x": "y"}})["values"], [1, 2.5, None])
        for bad in (float("nan"), float("inf"), True, "1"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                tool.execute({"values": [bad]})
        with self.assertRaises(ValueError):
            tool.execute({"mapping": {"x": 1}})

    def test_non_json_results_and_handler_errors_are_visible(self):
        with self.assertRaisesRegex(ValueError, "JSON serializable"):
            Tool("bad", "bad result", {"type": "object"}, lambda _: Path("x")).execute({})

        def fails(_):
            raise OSError("benchmark stopped")

        with self.assertRaisesRegex(OSError, "benchmark stopped"):
            Tool("broken", "broken tool", {"type": "object"}, fails).execute({})


class WorkspaceToolTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.workspace = self.base / "work"
        self.workspace.mkdir()
        self.tools = {tool.name: tool for tool in workspace_tools(self.workspace)}

    def test_file_round_trip_overwrite_and_listing(self):
        self.assertEqual(set(self.tools), {"list_files", "read_file", "write_file"})
        result = self.tools["write_file"].execute({"path": "nested/note.txt", "content": "你好\n"})
        self.assertTrue(result["written"])
        self.assertEqual(result["size_bytes"], len("你好\n".encode()))
        self.assertFalse(self.tools["write_file"].execute({"path": "nested/note.txt", "content": "你好\n"})["written"])
        with self.assertRaises(FileExistsError):
            self.tools["write_file"].execute({"path": "nested/note.txt", "content": "replacement"})
        self.assertEqual(self.tools["read_file"].execute({"path": "nested/note.txt"})["content"], "你好\n")
        self.tools["write_file"].execute({"path": "nested/note.txt", "content": "replacement", "overwrite": True})
        self.assertEqual(self.tools["read_file"].execute({"path": "nested/note.txt"}), {"path": "nested/note.txt", "content": "replacement", "truncated": False})
        self.assertEqual(self.tools["list_files"].execute({})["entries"], [{"path": "nested", "type": "directory"}])

    def test_escape_and_symlink_targets_are_rejected_for_all_file_tools(self):
        (self.base / "outside.txt").write_text("private", encoding="utf-8")
        (self.workspace / "outside-link").symlink_to(self.base, target_is_directory=True)
        for name, arguments in (
            ("read_file", {"path": "../outside.txt"}),
            ("write_file", {"path": "../new.txt", "content": "bad"}),
            ("list_files", {"path": ".."}),
            ("read_file", {"path": "outside-link/outside.txt"}),
            ("write_file", {"path": "outside-link/new.txt", "content": "bad"}),
            ("list_files", {"path": "outside-link"}),
            ("read_file", {"path": str(self.base / "outside.txt")}),
        ):
            with self.subTest(name=name, arguments=arguments), self.assertRaises(ValueError):
                self.tools[name].execute(arguments)
        self.assertFalse((self.base / "new.txt").exists())
        self.assertEqual(self.tools["list_files"].execute({})["entries"], [{"path": "outside-link", "type": "symlink"}])

    def test_missing_workspace_and_invalid_limits_fail_before_execution(self):
        with self.assertRaises(FileNotFoundError):
            workspace_tools(self.base / "missing")
        (self.base / "file").touch()
        with self.assertRaises(NotADirectoryError):
            workspace_tools(self.base / "file")
        for arguments in ({"max_output_chars": 0}, {"max_output_chars": True}, {"command_timeout": float("inf")}, {"command_timeout": 0}):
            with self.subTest(arguments=arguments), self.assertRaises(ValueError):
                workspace_tools(self.workspace, **arguments)

    def test_large_reads_and_listings_are_marked_truncated(self):
        (self.workspace / "long.txt").write_text("你好" * 100, encoding="utf-8")
        tools = {tool.name: tool for tool in workspace_tools(self.workspace, max_output_chars=11)}
        result = tools["read_file"].execute({"path": "long.txt"})
        self.assertEqual(len(result["content"]), 11)
        self.assertTrue(result["truncated"])
        self.assertTrue(tools["list_files"].execute({})["truncated"])

    @unittest.skipUnless(hasattr(os, "mkfifo"), "requires POSIX named pipes")
    def test_nonregular_files_fail_without_blocking(self):
        os.mkfifo(self.workspace / "pipe")
        for name, arguments in (
            ("read_file", {"path": "pipe"}),
            ("write_file", {"path": "pipe", "content": "x", "overwrite": True}),
        ):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "regular files"):
                self.tools[name].execute(arguments)


@unittest.skipUnless(os.name == "posix", "command tool requires POSIX process groups")
class CommandToolTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.workspace = Path(temporary.name)

    def command_tool(self, **kwargs):
        return {tool.name: tool for tool in workspace_tools(self.workspace, allow_shell=True, **kwargs)}["run_command"]

    def test_argv_is_literal_cwd_is_workspace_and_secrets_are_not_inherited(self):
        code = "import json,os,sys; print(json.dumps({'cwd':os.getcwd(),'value':sys.argv[1],'secret':os.getenv('OPENAI_API_KEY'),'custom':os.getenv('EGAB_PRIVATE'),'path':bool(os.getenv('PATH'))}))"
        with patch.dict(os.environ, {"OPENAI_API_KEY": "not-for-tools", "EGAB_PRIVATE": "private"}):
            result = self.command_tool().execute({"command": [sys.executable, "-c", code, "$(touch escaped); echo nope"]})
        payload = json.loads(result["stdout"])
        self.assertEqual(payload["cwd"], str(self.workspace))
        self.assertEqual(payload["value"], "$(touch escaped); echo nope")
        self.assertIsNone(payload["secret"])
        self.assertIsNone(payload["custom"])
        self.assertTrue(payload["path"])
        self.assertEqual(result["returncode"], 0)
        self.assertFalse(result["timed_out"])
        self.assertFalse((self.workspace / "escaped").exists())

    def test_stdout_stderr_are_bounded_and_nonzero_exit_is_recorded(self):
        result = self.command_tool(max_output_chars=31).execute({"command": [sys.executable, "-c", "import sys; print('x'*100000); print('err',file=sys.stderr); sys.exit(7)"]})
        self.assertEqual(result["returncode"], 7)
        self.assertLessEqual(len(result["stdout"]) + len(result["stderr"]), 31)
        self.assertTrue(result["truncated"])
        self.assertTrue(result["stdout_truncated"])

    def test_workspace_relative_executable_uses_workspace_cwd(self):
        (self.workspace / "python").symlink_to(sys.executable)
        result = self.command_tool().execute({"command": ["./python", "-c", "print('workspace executable')"]})
        self.assertEqual(result["stdout"], "workspace executable\n")

    def test_timeout_preserves_output_and_stops_child_process_group(self):
        code = "import subprocess,sys,time; p=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)']); print(p.pid,flush=True); time.sleep(60)"
        start = time.monotonic()
        result = self.command_tool(command_timeout=0.3).execute({"command": [sys.executable, "-c", code]})
        self.assertTrue(result["timed_out"])
        self.assertLess(time.monotonic() - start, 4)
        child = int(result["stdout"].strip())
        proc = Path(f"/proc/{child}/stat")
        try:
            state = proc.read_text().split(") ", 1)[1].split()[0]
        except (FileNotFoundError, ProcessLookupError):
            # The system reaper may remove it while /proc is being read.
            pass
        else:
            # A killed grandchild can await its system reaper as dead or zombie.
            self.assertIn(state, {"X", "Z"})

    def test_timeout_after_output_pipes_close_and_shell_invocations_rejected(self):
        code = "import os,time;os.close(1);os.close(2);time.sleep(60)"
        self.assertTrue(self.command_tool(command_timeout=0.1).execute({"command": [sys.executable, "-c", code]})["timed_out"])
        for command in ("echo hello", [], ["/bin/sh", "-c", "echo hello"]):
            with self.subTest(command=command), self.assertRaises(ValueError):
                self.command_tool().execute({"command": command})
        with self.assertRaises(FileNotFoundError):
            self.command_tool().execute({"command": ["egab-nonexistent-executable"]})

    def test_per_call_timeout_can_only_reduce_factory_limit(self):
        tool = self.command_tool(command_timeout=1)
        result = tool.execute({"command": [sys.executable, "-c", "import time;time.sleep(60)"], "timeout": 0.1})
        self.assertTrue(result["timed_out"])
        for timeout in (0, -1, 2, True, float("nan")):
            with self.subTest(timeout=timeout), self.assertRaises(ValueError):
                tool.execute({"command": [sys.executable, "-c", "pass"], "timeout": timeout})

    def test_calculator_tool_fits_lines_solves_systems_and_blocks_unsafe_ast(self):
        import math
        from scripts.agent_tools import calculator_tool

        calc = calculator_tool()
        res = calc.execute({"expression": "fit_linear([1, 2, 4], [5.0, 8.0, 14.0])"})["result"]
        self.assertAlmostEqual(res["slope"], 3.0)
        self.assertAlmostEqual(res["intercept"], 2.0)
        self.assertAlmostEqual(res["r2"], 1.0)
        sol = calc.execute({"expression": "solve_linear([[2, 1], [1, 3]], [5, 10])"})["result"]
        self.assertAlmostEqual(sol[0], 1.0)
        self.assertAlmostEqual(sol[1], 3.0)
        poly = calc.execute({"expression": "fit_poly2([0, 1, 2, 3], [1, 3, 9, 19])"})["result"]
        self.assertAlmostEqual(poly["c0"], 1.0)
        self.assertAlmostEqual(poly["c2"], 2.0)
        val = calc.execute({"expression": "[exp(-0.3*x) for x in xs]", "variables": {"xs": [0, 10]}})["result"]
        self.assertAlmostEqual(val[0], 1.0)
        self.assertAlmostEqual(val[1], math.exp(-3.0), places=7)
        for bad in ("__import__('os')", "(1).__class__", "2 ** 5000"):
            with self.assertRaises(ValueError):
                calc.execute({"expression": bad})


if __name__ == "__main__":
    unittest.main()
