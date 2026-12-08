"""Local-only in-memory review contracts; never contact an MCP endpoint."""
import io
import json
import unittest
from contextlib import redirect_stdout, redirect_stderr
from unittest.mock import patch

from scripts import mcp_content_review as review
import configward_mcp as local


class ContentReviewTests(unittest.TestCase):
    def test_supported_formats(self):
        for kind, content in (
            ("mcp-json", '{"mcpServers":{}}'),
            ("codex-toml", '[mcp_servers.demo]\ncommand="demo"'),
            ("vscode-jsonc", '{// comment\n"servers":{},}'),
        ):
            with self.subTest(kind=kind):
                result = review.inspect_content(kind, content, "scan")
                self.assertEqual(result["finding_count"], 0)
                self.assertEqual(result["input_scope"], "local-content-only")
                self.assertEqual(result["bytes"], len(content.encode()))

    def test_doctor_reports_coordinates_not_source(self):
        content = '{"mcpServers":{"private-name":{"command":"private-command",},},}'
        result = review.inspect_content("mcp-json", content, "doctor")
        self.assertEqual(result["findings"], [{"code": "SYNTAX", "severity": "error", "line": 1}])
        plan = result["repair_preview"]
        self.assertEqual(plan["status"], "preview_only")
        self.assertEqual(len(plan["edits"]), 3)
        self.assertEqual(plan["remaining_codes"], [])
        self.assertTrue(all(set(e) == {"line", "column"} and content[e["column"]-1] == "," for e in plan["edits"]))
        self.assertNotIn("private-", json.dumps(result))

    def test_risk_redacts_and_preserves_coverage(self):
        content = '{"mcpServers":{"private-name":{"url":"http://example.invalid","headers":{"Authorization":"private-value"}}}}'
        result = review.inspect_content("mcp-json", content, "risk")
        self.assertTrue(result["coverage_complete"])
        self.assertEqual({r["code"] for r in result["findings"]}, {"MCP_HTTP_REMOTE", "MCP_LITERAL_AUTH"})
        for value in ("private-name", "private-value", "example.invalid"):
            self.assertNotIn(value, json.dumps(result))
        self.assertFalse(review.inspect_content("mcp-json", "{", "risk")["coverage_complete"])

    def test_context_never_echoes_paragraphs(self):
        paragraph = "Review every final exported result and confirm the requested properties before reporting completion of this private synthetic task."
        result = review.inspect_content("instructions", paragraph + "\n\n" + paragraph, "context")
        self.assertEqual(result["duplicate_groups"], 1)
        self.assertEqual(result["repeated_paragraph_bytes"], len(paragraph.encode()))
        self.assertNotIn(paragraph, json.dumps(result))

    def test_input_limits_and_invalid_selectors(self):
        for kind, content, op in (
            ("../../.env", "{}", "scan"), ("https://example.invalid", "{}", "risk"),
            ([], "{}", "scan"), ("mcp-json", b"{}", "scan"),
            ("mcp-json", "\ud800", "scan"), ("mcp-json", "x" * (review.MAX_CONTENT_BYTES + 1), "scan"),
            ("instructions", "é" * (review.MAX_CONTENT_BYTES // 2 + 1), "context"),
            ("mcp-json", "{}", "context"), ("instructions", "text", "risk"),
            ("mcp-json", "{}", "execute"), ("mcp-json", "{}", []),
        ):
            with self.subTest(kind=kind, op=op), self.assertRaises(local.ScopeError):
                review.inspect_content(kind, content, op)
        self.assertEqual(review.inspect_content("instructions", "x" * review.MAX_CONTENT_BYTES, "context")["bytes"], review.MAX_CONTENT_BYTES)

    def test_no_external_effects(self):
        deny = AssertionError("Unexpected external effect")
        with patch("builtins.open", side_effect=deny), patch("os.open", side_effect=deny), \
             patch("pathlib.Path.open", side_effect=deny), patch("os.walk", side_effect=deny), \
             patch("socket.getaddrinfo", side_effect=deny), patch("subprocess.Popen", side_effect=deny):
            for op in ("scan", "doctor", "risk"):
                review.inspect_content("mcp-json", '{"mcpServers":{"demo":{"command":"demo"}}}', op)
            review.inspect_content("instructions", "Synthetic content.", "context")

    def test_cli_uses_bounded_stdin_and_static_errors(self):
        class Input:
            def __init__(self, value):
                self.buffer = io.BytesIO(value)
        for data, expected in ((b'{"mcpServers":{}}', 0), (b'\xff', 2), (b'x' * (review.MAX_CONTENT_BYTES + 1), 2)):
            with self.subTest(expected=expected), patch("sys.stdin", Input(data)):
                out, err = io.StringIO(), io.StringIO()
                with redirect_stdout(out), redirect_stderr(err):
                    status = review.main(["mcp-json", "scan"])
                self.assertEqual(status, expected)
                if expected == 0:
                    self.assertEqual(json.loads(out.getvalue())["finding_count"], 0)
                    self.assertEqual(err.getvalue(), "")
                else:
                    self.assertEqual(out.getvalue(), "")
                    self.assertIn("Invalid or oversized local input.", err.getvalue())

    def test_public_pilot_still_has_only_sample_tools(self):
        from scripts import mcp_http_demo as demo
        self.assertEqual(len(demo.TOOL_NAMES), 5)
        self.assertNotIn("content", " ".join(demo.TOOL_NAMES))
        with self.assertRaises(local.ScopeError):
            demo.inspect_sample('{"mcpServers":{}}', "scan")
