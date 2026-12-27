import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import configward_mcp as server


class StartupDiagnosticTests(unittest.TestCase):
    def test_missing_or_incompatible_sdk_reports_requirement_on_stderr(self):
        for error in (ModuleNotFoundError("missing private module"),
                      ImportError("private incompatible import")):
            with self.subTest(error=type(error).__name__), \
                    patch.object(server, "create_server", side_effect=error), \
                    patch("sys.stdout") as stdout, patch("sys.stderr") as stderr:
                self.assertEqual(server.main(["--project", "synthetic-project"]), 2)
                stdout.write.assert_not_called()
                message = "".join(str(call.args[0]) for call in stderr.write.call_args_list)
                self.assertIn("mcp>=2.2,<3", message)
                self.assertIn('python -m pip install ".[mcp]"', message)
                self.assertIn("same", message)
                self.assertNotIn("private", message)
                self.assertNotIn("synthetic-project", message)

    def test_scope_and_normal_startup_keep_existing_contract(self):
        with patch.object(server, "create_server", side_effect=server.ScopeError("safe scope error")), \
                patch("sys.stdout") as stdout, patch("sys.stderr") as stderr:
            self.assertEqual(server.main(["--project", "synthetic-project"]), 2)
            stdout.write.assert_not_called()
            self.assertIn("safe scope error", str(stderr.write.call_args_list))
        with patch.object(server, "create_server") as create, \
                patch("sys.stdout") as stdout, patch("sys.stderr") as stderr:
            self.assertEqual(server.main(["--project", "synthetic-project"]), 0)
            create.assert_called_once_with("synthetic-project")
            create.return_value.run.assert_called_once_with(transport="stdio")
            stdout.write.assert_not_called()
            stderr.write.assert_not_called()


class ScopeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.project = self.root / "project"
        self.project.mkdir()
        self.scope = server.ProjectScope(self.project)

    def write(self, name, data):
        path = self.project / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def test_scan_and_doctor_share_snapshot_and_preserve_file(self):
        path = self.write(".mcp.json", b'{"mcpServers":{},}')
        initial = path.read_bytes()
        result = server.scan(self.scope, ".mcp.json", explain=True)
        self.assertEqual(result["summary"]["errors"], 1)
        self.assertEqual(result["findings"][0]["code"], "SYNTAX")
        self.assertEqual(result["repair_preview"]["operation"], "remove_trailing_commas")
        self.assertEqual(path.read_bytes(), initial)

    def test_risk_redacts_values_and_server_names(self):
        name = "private-example-name"
        secret = "synthetic-private-value"
        data = json.dumps({"mcpServers": {name: {
            "url": "http://example.invalid", "headers": {"Authorization": secret}
        }}}).encode()
        self.write(".mcp.json", data)
        result = server.review_risk(self.scope, ".mcp.json")
        self.assertEqual({row["code"] for row in result["findings"]},
                         {"MCP_HTTP_REMOTE", "MCP_LITERAL_AUTH"})
        self.assertTrue(result["coverage_complete"])
        self.assertNotIn(secret, json.dumps(result))
        self.assertNotIn(name, json.dumps(result))
        self.assertNotIn("example.invalid", json.dumps(result))

    def test_risk_flags_structured_codex_environment_wildcard(self):
        name = ".codex/config.toml"
        path = self.write(name, b'[mcp_servers.synthetic-private-server]\ncommand = "demo"\n'
                               b'env_vars = [{ name = "SYNTHETIC_*", source = "local" }]\n')
        before = path.read_bytes()
        self.assertEqual(server.scan(self.scope, name)["finding_count"], 0)
        result = server.review_risk(self.scope, name)
        self.assertTrue(result["coverage_complete"])
        self.assertEqual([f["code"] for f in result["findings"]], ["MCP_WILDCARD_ENV"])
        self.assertEqual(result["summary"]["medium"], 1)
        self.assertNotIn("SYNTHETIC_", json.dumps(result))
        self.assertNotIn("synthetic-private-server", json.dumps(result))
        self.assertEqual(path.read_bytes(), before)
        # Structured env_vars is a Codex-specific shape.
        json_path = ".mcp.json"
        self.write(json_path, json.dumps({"mcpServers": {"demo": {
            "command": "demo", "env_vars": [{"name": "SYNTHETIC_*", "source": "local"}]
        }}}).encode())
        self.assertEqual(server.review_risk(self.scope, json_path)["findings"], [])

    def test_incomplete_risk_report_is_explicit(self):
        self.write(".mcp.json", b"{")
        self.assertFalse(server.review_risk(self.scope, ".mcp.json")["coverage_complete"])

    def test_supported_formats_and_context_metrics(self):
        self.write(".vscode/mcp.json", b'{// comment\n"servers":{},}')
        self.write(".codex/config.toml", b'[mcp_servers.demo]\ncommand = "demo"')
        self.write(".gemini/settings.json", b'{"general":{}}')
        for name in (".vscode/mcp.json", ".codex/config.toml", ".gemini/settings.json"):
            self.assertEqual(server.scan(self.scope, name)["finding_count"], 0)
        paragraph = "Review all relevant tests before changing the project and preserve existing behavior unless a change is authorized."
        self.write("AGENTS.md", (paragraph + "\n\n" + paragraph).encode())
        result = server.review_context(self.scope, "AGENTS.md")
        self.assertEqual(result["duplicate_groups"], 1)
        self.assertEqual(result["repeated_paragraph_bytes"], len(paragraph.encode()))
        self.assertNotIn(paragraph, json.dumps(result))
        with self.assertRaises(server.ScopeError):
            server.review_context(self.scope, ".vscode/mcp.json")

    def test_path_traversal_absolute_excluded_and_unsupported_paths(self):
        for name in ("../AGENTS.md", "/AGENTS.md", "C:/AGENTS.md", "C:\\AGENTS.md",
                     ".git/AGENTS.md", "node_modules/AGENTS.md", ".configward/AGENTS.md",
                     "./AGENTS.md", "nested//AGENTS.md", "nested/../AGENTS.md",
                     "NUL/AGENTS.md", "nested./AGENTS.md", "README.md", "",
                     "nested\x00/AGENTS.md", "x" * 513 + "/AGENTS.md"):
            with self.subTest(name=name), self.assertRaises(server.ScopeError):
                self.scope.read(name)

    def test_symlink_and_linked_parent_refused(self):
        outside = self.root / "outside"
        outside.mkdir()
        target = outside / "AGENTS.md"
        target.write_text("outside content", encoding="utf-8")
        try:
            (self.project / "AGENTS.md").symlink_to(target)
            (self.project / "linked").symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Symlinks unavailable")
        for path in ("AGENTS.md", "linked/AGENTS.md"):
            with self.assertRaises(server.ScopeError):
                self.scope.read(path)

    def test_hardlinked_file_refused(self):
        target = self.root / "outside.md"
        target.write_text("outside content", encoding="utf-8")
        try:
            os.link(target, self.project / "AGENTS.md")
        except (OSError, NotImplementedError):
            self.skipTest("Hardlinks unavailable")
        with self.assertRaises(server.ScopeError):
            self.scope.read("AGENTS.md")

    def test_oversize_invalid_utf8_and_directory_refused(self):
        self.write("AGENTS.md", b"x" * (server.MAX_FILE_BYTES + 1))
        self.write("CLAUDE.md", b"\xff")
        (self.project / "GEMINI.md").mkdir()
        for path in ("AGENTS.md", "CLAUDE.md", "GEMINI.md", ".mcp.json"):
            with self.subTest(path=path), self.assertRaises(server.ScopeError):
                self.scope.read(path)

    def test_root_scope_requires_specific_absolute_project(self):
        for value in (".", self.root / "missing", Path.home(), Path(self.project.anchor)):
            with self.subTest(value=value), self.assertRaises(server.ScopeError):
                server.ProjectScope(value)

    def test_root_replacement_refused(self):
        self.project.rename(self.root / "old")
        self.project.mkdir()
        self.write("AGENTS.md", b"new root")
        with self.assertRaises(server.ScopeError):
            self.scope.read("AGENTS.md")

    def test_report_rows_bounded_without_losing_counts(self):
        self.write(".mcp.json", json.dumps({"mcpServers": {
            str(i): {"command": False} for i in range(125)
        }}).encode())
        result = server.scan(self.scope, ".mcp.json", explain=True)
        self.assertEqual(result["finding_count"], 125)
        self.assertEqual(result["summary"]["errors"], 125)
        self.assertLessEqual(len(result["findings"]), server.MAX_ROWS)
        self.assertEqual(result["omitted_findings"] + len(result["findings"]), 125)
        self.assertLessEqual(len(json.dumps(result, ensure_ascii=True)), server.MAX_REPORT_BYTES)

    def test_no_execution_or_network_and_no_secret_echo(self):
        fake = "ghp_" + "Z" * 30
        path = self.write("AGENTS.md", ("Synthetic pattern: " + fake).encode())
        with patch("subprocess.Popen", side_effect=AssertionError("Process executed")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("DNS requested")):
            result = server.scan(self.scope, "AGENTS.md", explain=True)
        self.assertEqual(result["findings"][0]["code"], "SECRET")
        self.assertNotIn(fake, json.dumps(result))
        self.assertEqual(path.read_text(encoding="utf-8"), "Synthetic pattern: " + fake)

    def test_rule_lookup_is_static(self):
        self.assertEqual(server.explain_rule("SECRET")["catalog"], "doctor")
        self.assertEqual(server.explain_rule("MCP_HTTP_REMOTE")["catalog"], "risk")
        with self.assertRaises(server.ScopeError):
            server.explain_rule("UNKNOWN")


@unittest.skipUnless(importlib.util.find_spec("mcp"), "Optional MCP SDK not installed")
class ProtocolTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.project = Path(self.temp.name).resolve()
        (self.project / ".mcp.json").write_bytes(b'{"mcpServers":{},}')
        (self.project / "AGENTS.md").write_bytes(b"Review the synthetic example.")

    async def exercise(self, connection):
        tools = await connection.list_tools()
        self.assertEqual({tool.name for tool in tools.tools}, set(server.TOOL_NAMES))
        for tool in tools.tools:
            self.assertTrue(tool.annotations.read_only_hint)
            self.assertFalse(tool.annotations.open_world_hint)
        result = await connection.call_tool("configward_doctor", {"path": ".mcp.json"})
        self.assertFalse(result.is_error)
        self.assertEqual(result.structured_content["findings"][0]["code"], "SYNTAX")
        self.assertIsNotNone(result.structured_content["repair_preview"])
        result = await connection.call_tool("configward_scan", {"path": "../AGENTS.md"})
        self.assertTrue(result.is_error)
        result = await connection.call_tool("configward_context", {"path": "AGENTS.md"})
        self.assertFalse(result.is_error)
        self.assertEqual(result.structured_content["lines"], 1)
        result = await connection.call_tool("configward_explain_rule", {"code": "MCP_HTTP_REMOTE"})
        self.assertFalse(result.is_error)
        self.assertEqual(result.structured_content["catalog"], "risk")
        self.assertEqual((self.project / ".mcp.json").read_bytes(), b'{"mcpServers":{},}')

    async def test_sdk_in_memory_protocol(self):
        from mcp import Client
        async with Client(server.create_server(self.project)) as client:
            await self.exercise(client)

    async def test_real_stdio_protocol(self):
        from mcp import Client, StdioServerParameters
        import anyio
        params = StdioServerParameters(command=sys.executable,
                                       args=["-m", "configward_mcp", "--project", str(self.project)],
                                       cwd=str(Path.cwd()))
        with anyio.fail_after(30):
            async with Client(params) as client:
                await self.exercise(client)


if __name__ == "__main__":
    unittest.main()
