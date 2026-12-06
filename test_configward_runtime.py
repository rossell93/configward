import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import configward_runtime as runtime
import configward_workflow as workflow


def events(message="Synthetic advisory response."):
    return ("\n".join(json.dumps(item) for item in [
        {"type": "thread.started", "thread_id": "synthetic"},
        {"type": "turn.started"},
        {"type": "item.completed", "item": {"type": "command_execution", "command": "private trace"}},
        {"type": "item.completed", "item": {"type": "agent_message", "text": message}},
        {"type": "turn.completed"},
    ]) + "\n").encode()


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.plan = workflow.new_plan("Review a synthetic change", acceptance=["Explain missing evidence."])
        # Use the known interpreter only as a stand-in for an explicit CLI path.
        # The adapter's Codex-specific arguments are not executed against it.
        self.executable = str(Path(sys.executable).resolve())

    def preview(self, **kwargs):
        return runtime.preview(self.plan, "task-1", self.executable, **kwargs)

    def test_preview_never_starts_process_and_requests_read_only(self):
        with patch("subprocess.Popen", side_effect=AssertionError("Unexpected launch")):
            result = self.preview()
        self.assertEqual(result["phase"], "plan")
        self.assertIn("read-only", result["argv"])
        self.assertIn("--ephemeral", result["argv"])
        self.assertNotIn("--trust", result["argv"])
        self.assertNotIn("--ignore-rules", result["argv"])
        self.assertIn("incur usage charges", result["notice"])
        self.assertEqual(result["approval_sha256"], self.preview()["approval_sha256"])

    def test_approval_is_required_and_binds_context_and_timeout(self):
        context = self.root / "context.txt"
        context.write_text("Synthetic context.", encoding="utf-8")
        request = self.preview(context_path=context)
        context.write_text("Changed context.", encoding="utf-8")
        with patch.object(runtime, "_capture", side_effect=AssertionError("Unexpected launch")):
            for options in ({"context_path": context}, {"timeout": 121}, {}):
                with self.assertRaises(runtime.RuntimeError):
                    runtime.run(self.plan, "task-1", self.executable,
                                approval=request["approval_sha256"], **options)

    def test_changed_plan_rejects_old_approval(self):
        request = self.preview()
        self.plan["tasks"][0]["acceptance"].append("New criterion.")
        with patch.object(runtime, "_capture", side_effect=AssertionError("Unexpected launch")):
            with self.assertRaises(runtime.RuntimeError):
                runtime.run(self.plan, "task-1", self.executable, approval=request["approval_sha256"])

    def test_only_advisory_phases_are_supported(self):
        self.plan = workflow.record(self.plan, "task-1", "plan", "Synthetic evidence.")
        with self.assertRaises(runtime.RuntimeError):
            self.preview()

    def test_context_limit_and_credential_rejection(self):
        context = self.root / "context.txt"
        for value in (b"x" * (runtime.MAX_CONTEXT + 1), b"\xff", ("ghp_" + "Z" * 30).encode()):
            context.write_bytes(value)
            with self.assertRaises(runtime.RuntimeError):
                self.preview(context_path=context)

    def test_approved_adapter_returns_unverified_text_without_advancing_plan(self):
        request = self.preview()
        observed = []
        def capture(argv, prompt, cwd, timeout):
            observed.append((argv, prompt, timeout))
            self.assertEqual(list(Path(cwd).iterdir()), [])
            self.assertNotEqual(Path(cwd), self.root)
            return events()
        with patch.object(runtime, "_capture", side_effect=capture):
            result = runtime.run(self.plan, "task-1", self.executable,
                                 approval=request["approval_sha256"])
        self.assertEqual(result["status"], "needs-human-review")
        self.assertEqual(result["model_output"], "Synthetic advisory response.")
        self.assertNotIn("private trace", json.dumps(result))
        self.assertEqual(self.plan["events"], [])
        self.assertEqual(observed, [(request["argv"], request["prompt"], 120)])

    def test_parse_rejects_failure_missing_completion_and_ambiguous_events(self):
        for raw in (b'{"type":"turn.failed"}\n', b'{"type":"turn.completed"}\n',
                    b'{"type":"turn.started","type":"turn.completed"}\n',
                    b"not-json", b"\xff", events() + b'{"type":"turn.completed"}\n'):
            with self.subTest(raw=raw[:40]), self.assertRaises(runtime.RuntimeError):
                runtime.parse_events(raw)

    def test_parse_preserves_literal_unicode_line_separators_in_messages(self):
        for separator in ("\u0085", "\u2028", "\u2029"):
            message = "First line" + separator + "Second line"
            for newline in ("\n", "\r\n"):
                with self.subTest(separator=ascii(separator), newline=repr(newline)):
                    raw = (newline.join(json.dumps(item, ensure_ascii=False) for item in [
                        {"type": "item.completed",
                         "item": {"type": "agent_message", "text": message}},
                        {"type": "turn.completed"},
                    ]) + newline).encode("utf-8")
                    self.assertEqual(runtime.parse_events(raw), message)

    def test_model_output_secret_and_size_limits(self):
        for value in ("ghp_" + "Z" * 30, "x" * (runtime.MAX_MESSAGE + 1)):
            with self.assertRaises(runtime.RuntimeError):
                runtime.parse_events(events(value))

    def test_actual_subprocess_capture_with_synthetic_python_fixture(self):
        data = runtime._capture(
            [sys.executable, "-c", "import sys; sys.stdout.buffer.write(sys.stdin.buffer.read())"],
            "Synthetic input.", self.root, 10)
        self.assertEqual(data, b"Synthetic input.")

    def test_actual_subprocess_timeout_overflow_and_failure(self):
        with self.assertRaisesRegex(runtime.RuntimeError, "timed out"):
            runtime._capture([sys.executable, "-c", "import time; time.sleep(10)"], "", self.root, 1)
        with patch.object(runtime, "MAX_OUTPUT", 1024):
            with self.assertRaisesRegex(runtime.RuntimeError, "capture limit"):
                runtime._capture([sys.executable, "-c", "print('x'*100000)"], "", self.root, 10)
        with self.assertRaisesRegex(runtime.RuntimeError, "unsuccessfully"):
            runtime._capture([sys.executable, "-c", "raise SystemExit(4)"], "", self.root, 10)

    def test_stop_does_not_signal_an_already_exited_process(self):
        process = Mock()
        process.poll.return_value = 0
        with patch.object(runtime.os, "killpg", create=True) as kill_group:
            runtime._stop(process)
        kill_group.assert_not_called()
        process.kill.assert_not_called()
        process.wait.assert_called_once_with(timeout=5)

    @unittest.skipUnless(os.name == "posix", "POSIX process groups")
    def test_group_signal_denial_falls_back_to_direct_child(self):
        process = Mock()
        process.poll.return_value = None
        with patch.object(runtime.os, "killpg", side_effect=PermissionError):
            runtime._stop(process)
        process.kill.assert_called_once()
        process.wait.assert_called_once_with(timeout=5)

    def claude_preview(self, **kwargs):
        return runtime.preview(self.plan, "task-1", claude=self.executable, **kwargs)

    def test_claude_preview_disables_tools_without_launch(self):
        with patch("subprocess.Popen", side_effect=AssertionError("Unexpected launch")):
            request = self.claude_preview()
        argv = request["argv"]
        self.assertEqual(request["provider"], "claude")
        self.assertIn("--bare", argv)
        self.assertEqual(argv[argv.index("--tools") + 1], "")
        self.assertEqual(argv[argv.index("--disallowedTools") + 1], "*")
        self.assertIn("--strict-mcp-config", argv)
        self.assertEqual(json.loads(argv[argv.index("--mcp-config") + 1]), {"mcpServers": {}})
        self.assertEqual(argv[argv.index("--permission-mode") + 1], "dontAsk")
        self.assertEqual(argv[argv.index("--max-turns") + 1], "1")
        self.assertIn("--no-session-persistence", argv)
        self.assertNotIn("--dangerously-skip-permissions", argv)
        self.assertNotIn(request["prompt"], argv)
        self.assertIn("subscription OAuth", request["notice"])

    def test_exactly_one_provider_and_cross_provider_approval(self):
        with self.assertRaises(runtime.RuntimeError):
            runtime.preview(self.plan, "task-1")
        with self.assertRaises(runtime.RuntimeError):
            runtime.preview(self.plan, "task-1", self.executable, claude=self.executable)
        with patch.object(runtime, "_capture", side_effect=AssertionError("Unexpected launch")):
            with self.assertRaises(runtime.RuntimeError):
                runtime.run(self.plan, "task-1", claude=self.executable,
                            approval=self.preview()["approval_sha256"])
            with self.assertRaises(runtime.RuntimeError):
                runtime.run(self.plan, "task-1", self.executable,
                            approval=self.claude_preview()["approval_sha256"])

    @staticmethod
    def claude_result(**overrides):
        result = {"type": "result", "subtype": "success", "is_error": False,
                  "num_turns": 1, "permission_denials": [], "stop_reason": "end_turn",
                  "result": "Synthetic Claude advisory response."}
        result.update(overrides)
        return json.dumps(result).encode()

    def test_approved_claude_result_does_not_advance_plan(self):
        request = self.claude_preview()
        with patch.object(runtime, "_capture", return_value=self.claude_result(
                session_id="private-session", usage={"input_tokens": 10})) as capture:
            result = runtime.run(self.plan, "task-1", claude=self.executable,
                                 approval=request["approval_sha256"])
        self.assertEqual(result["provider"], "claude")
        self.assertEqual(result["status"], "needs-human-review")
        self.assertEqual(result["model_output"], "Synthetic Claude advisory response.")
        self.assertNotIn("private-session", json.dumps(result))
        self.assertEqual(self.plan["events"], [])
        self.assertEqual(capture.call_args.args[0], request["argv"])

    def test_claude_result_rejects_errors_multiple_turns_and_tool_denials(self):
        for fields in ({"is_error": True}, {"is_error": 0}, {"subtype": "error_max_turns"},
                       {"num_turns": 2}, {"num_turns": True}, {"permission_denials": [{}]},
                       {"permission_denials": None}, {"api_error_status": 429},
                       {"terminal_reason": "tool_deferred"}, {"stop_reason": "max_tokens"},
                       {"deferred_tool_use": {}}, {"result": ""},
                       {"result": "ghp_" + "Z" * 30}, {"result": "x" * (runtime.MAX_MESSAGE + 1)}):
            with self.subTest(fields=list(fields)), self.assertRaises(runtime.RuntimeError):
                runtime.parse_claude_result(self.claude_result(**fields))
        for raw in (b"[]", b"not-json", b'{"type":"result","type":"result"}',
                    self.claude_result() + b"{}", b"x" * (runtime.MAX_OUTPUT + 1)):
            with self.assertRaises(runtime.RuntimeError):
                runtime.parse_claude_result(raw)

    def test_claude_cli_requires_exclusive_provider(self):
        plan = self.root / "plan.json"
        plan.write_bytes(workflow._encode(self.plan).encode("ascii"))
        args = ["preview", str(plan), "task-1"]
        with contextlib.redirect_stderr(io.StringIO()):
            for flags in ([], ["--codex", self.executable, "--claude", self.executable]):
                with self.assertRaises(SystemExit) as exc:
                    runtime.main(args + flags)
                self.assertEqual(exc.exception.code, 2)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(runtime.main(args + ["--claude", self.executable]), 0)
        self.assertEqual(json.loads(output.getvalue())["provider"], "claude")

    def test_invalid_unicode_message_is_rejected(self):
        with self.assertRaisesRegex(runtime.RuntimeError, "valid UTF-8"):
            runtime.parse_events(events("\ud800"))

    def test_cli_preview_and_invalid_approval_leave_input_intact(self):
        plan = self.root / "plan.json"
        plan.write_bytes(workflow._encode(self.plan).encode("ascii"))
        before = plan.read_bytes()
        args = [str(plan), "task-1", "--codex", self.executable]
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(runtime.main(["preview", *args]), 0)
        self.assertEqual(json.loads(output.getvalue())["format"], runtime.FORMAT)
        with patch("subprocess.Popen", side_effect=AssertionError("Unexpected launch")), \
             contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(runtime.main(["run", *args, "--approve", "wrong"]), 2)
        self.assertEqual(plan.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
