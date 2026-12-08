"""Contracts and optional SDK HTTP transport tests for the synthetic MCP pilot."""

import importlib.util
import json
from pathlib import PurePosixPath
import unittest
from unittest.mock import patch

from scripts import mcp_http_demo as demo
import configward_mcp as local


class DemoTests(unittest.TestCase):
    def test_scanner_uses_original_engine_for_supported_formats(self):
        for name in ("clean-json", "codex-toml", "vscode-jsonc"):
            with self.subTest(sample=name):
                result = demo.inspect_sample(name, "scan")
                self.assertEqual(result["finding_count"], 0)
                self.assertEqual(result["input_scope"], "synthetic-only")

    def test_doctor_previews_exact_three_comma_removals(self):
        result = demo.inspect_sample("broken-json", "doctor")
        self.assertEqual(result["findings"][0]["code"], "SYNTAX")
        self.assertEqual(result["repair_preview"]["status"], "preview_only")
        self.assertEqual(len(result["repair_preview"]["edits"]), 3)
        self.assertNotIn(demo.SAMPLES["broken-json"][1], json.dumps(result))

    def test_static_risk_and_context(self):
        report = demo.inspect_sample("risk-json", "risk")
        self.assertTrue(report["coverage_complete"])
        self.assertIn("MCP_HTTP_REMOTE", {row["code"] for row in report["findings"]})
        self.assertNotIn("example.invalid", json.dumps(report))
        result = demo.inspect_sample("repeated-instructions", "context")
        self.assertEqual(result["duplicate_groups"], 1)
        self.assertGreater(result["repeated_paragraph_bytes"], 0)

    def test_only_fixed_samples_and_operations(self):
        for value in ("../../.env", "/etc/passwd", "https://example.invalid", "unknown", [], None):
            with self.subTest(value=value), self.assertRaises(local.ScopeError):
                demo.inspect_sample(value, "scan")
        with self.assertRaises(local.ScopeError):
            demo.inspect_sample("clean-json", "write")
        with self.assertRaises(local.ScopeError):
            demo.inspect_sample("clean-json", "context")
        with self.assertRaises(local.ScopeError):
            demo.SampleScope("clean-json").read("/etc/passwd")
        self.assertEqual(demo.SampleScope("clean-json").read(".mcp.json")[0], PurePosixPath(".mcp.json"))

    def test_rule_lookup_is_static_and_bounded(self):
        self.assertEqual(demo.explain_sample_rule("MCP_HTTP_REMOTE")["catalog"], "risk")
        self.assertEqual(demo.explain_sample_rule("SYNTAX")["catalog"], "doctor")
        for code in ("X" * 65, "../AGENTS.md", "UNKNOWN", None):
            with self.subTest(code=code), self.assertRaises(local.ScopeError):
                demo.explain_sample_rule(code)

    def test_no_project_files_network_or_commands(self):
        deny = AssertionError("Unexpected external effect")
        with patch("builtins.open", side_effect=deny), patch("os.open", side_effect=deny), \
             patch("pathlib.Path.open", side_effect=deny), patch("os.walk", side_effect=deny), \
             patch("socket.getaddrinfo", side_effect=deny), patch("subprocess.Popen", side_effect=deny):
            for name in demo.SAMPLES:
                for operation in ("scan", "doctor", "risk"):
                    demo.inspect_sample(name, operation)
            demo.inspect_sample("repeated-instructions", "context")
            demo.explain_sample_rule("SYNTAX")

    def test_hosting_without_explicit_hosts_refused(self):
        with patch.dict("os.environ", {}, clear=True), self.assertRaises(ValueError):
            demo.hosted_app()


@unittest.skipUnless(importlib.util.find_spec("mcp"), "Optional MCP SDK not installed")
class HttpTests(unittest.TestCase):
    def test_streamable_http_discovery_calls_and_security(self):
        from starlette.testclient import TestClient

        app = demo.create_app(("testserver",))
        headers = {"Accept": "application/json, text/event-stream"}
        with TestClient(app) as client:
            def rpc(method, params=None, request_id=1, **extra):
                body = {"jsonrpc": "2.0", "id": request_id, "method": method}
                if params is not None:
                    body["params"] = params
                return client.post("/mcp", json=body, headers={**headers, **extra})

            health = client.get("/health")
            self.assertEqual(health.json()["scope"], "synthetic-only")
            init = rpc("initialize", {"protocolVersion": "2025-11-25", "capabilities": {},
                                      "clientInfo": {"name": "configward-test", "version": "1"}})
            self.assertEqual(init.status_code, 200, init.text)
            headers["MCP-Protocol-Version"] = init.json()["result"]["protocolVersion"]
            self.assertNotIn("Mcp-Session-Id", init.headers)
            notification = client.post("/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"}, headers=headers)
            self.assertEqual(notification.status_code, 202)
            listed = rpc("tools/list").json()["result"]["tools"]
            self.assertEqual({tool["name"] for tool in listed}, set(demo.TOOL_NAMES))
            for tool in listed:
                self.assertTrue(tool["annotations"]["readOnlyHint"])
                self.assertFalse(tool["annotations"]["openWorldHint"])
                self.assertEqual(set(tool["inputSchema"]["properties"]), {"code"} if tool["name"].endswith("explain_rule") else {"sample"})
            called = rpc("tools/call", {"name": "configward_doctor_sample", "arguments": {"sample": "broken-json"}})
            result = called.json()["result"]
            self.assertFalse(result.get("isError", False))
            self.assertEqual(result["structuredContent"]["repair_preview"]["status"], "preview_only")
            bad = rpc("tools/call", {"name": "configward_scan_sample", "arguments": {"sample": "/etc/passwd"}}).json()
            self.assertTrue("error" in bad or bad.get("result", {}).get("isError"))
            self.assertEqual(rpc("tools/list", Host="evil.invalid").status_code, 421)
            self.assertEqual(rpc("tools/list", Origin="https://evil.invalid").status_code, 403)
            oversized = rpc("tools/call", {"name": "configward_explain_rule", "arguments": {"code": "X" * demo.MAX_REQUEST_BYTES}})
            self.assertGreaterEqual(oversized.status_code, 400)
