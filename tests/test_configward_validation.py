import json
import tempfile
import unittest
from pathlib import Path

from configward import audit
import configward as core
import configward_compare as comparison
import configward_convert as conversion
import configward_quality_gate as quality


class StrictValidationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def inspect(self, data, path=".mcp.json"):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(data, encoding="utf-8")
        count, findings = audit(self.root)
        self.assertEqual(count, 1)
        return findings

    def test_json_and_jsonc_syntax_physical_lines(self):
        for first, second in (("\n", "\n"), ("\r\n", "\r\n"),
                              ("\r", "\r"), ("\r", "\n"), ("\n", "\r"),
                              ("\r", "\r\n")):
            cases = (
                (".mcp.json",
                 "{" + first + '"mcpServers":{}, "note":"\U0001f680",' +
                 second + '"bad":}', "Invalid JSON configuration."),
                (".vscode/mcp.json",
                 "{" + first + "  // synthetic comment" + second +
                 '  "servers":{},"bad":}', "Invalid JSON configuration."),
                (".vscode/mcp.json",
                 "{" + first + '  "servers":{},' + second +
                 "  /* synthetic comment", "Unterminated JSONC block comment."),
                (".mcp.json",
                 "{" + first + '"mcpServers":{}' + second,
                 "Invalid JSON configuration."),
            )
            for name, raw, message in cases:
                with self.subTest(first=first, second=second, file=name, message=message):
                    path = self.root / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    data = b"\xef\xbb\xbf" + raw.encode("utf-8")
                    path.write_bytes(data)
                    count, findings = audit(path)
                    self.assertEqual(count, 1)
                    self.assertEqual([(f.code, f.severity, f.line, f.message)
                                      for f in findings],
                                     [("SYNTAX", "error", 3, message)])
                    self.assertEqual(path.read_bytes(), data)

    def test_duplicate_root_key(self):
        findings = self.inspect('{"mcpServers":{},"mcpServers":{}}')
        self.assertEqual([f.code for f in findings], ["JSON_DUPLICATE_KEY"])

    def test_nested_duplicate_key_and_redaction(self):
        synthetic = "private-name-that-must-not-be-echoed"
        raw = '{"mcpServers":{"demo":{"' + synthetic + '":1,"' + synthetic + '":2}}}'
        findings = self.inspect(raw)
        self.assertEqual([f.code for f in findings], ["JSON_DUPLICATE_KEY"])
        self.assertNotIn(synthetic, repr(findings))

    def test_nonstandard_json_constants(self):
        for value in ("NaN", "Infinity", "-Infinity"):
            with self.subTest(value=value):
                findings = self.inspect('{"mcpServers":{},"extra":' + value + '}')
                self.assertEqual([f.code for f in findings], ["SYNTAX"])

    def test_excessive_nesting_returns_finding(self):
        findings = self.inspect("[" * 1500 + "0" + "]" * 1500)
        self.assertEqual([f.code for f in findings], ["SYNTAX"])

    def test_depth_limit_ignores_brackets_in_strings(self):
        raw = json.dumps({"mcpServers": {}, "comment": "[{\\\"" * 300})
        self.assertEqual(self.inspect(raw), [])

    def test_ambiguous_mcp_mapping(self):
        findings = self.inspect('{"mcpServers":{},"servers":{}}')
        self.assertEqual([f.code for f in findings], ["SERVER_MAP_CONFLICT"])
        self.assertEqual(findings[0].severity, "error")

    def test_bad_transport_values(self):
        for value in (None, 42, False, [], " \t"):
            with self.subTest(value=value):
                findings = self.inspect(json.dumps({"mcpServers": {"demo": {"command": value}}}))
                self.assertEqual([f.code for f in findings], ["TRANSPORT_VALUE"])

    def test_invalid_secondary_transport_detected(self):
        findings = self.inspect('{"servers":{"demo":{"command":"demo","url":false}}}')
        self.assertEqual([f.code for f in findings], ["TRANSPORT_VALUE"])

    def test_gemini_explicit_null_mapping_is_not_absent(self):
        findings = self.inspect('{"mcpServers":null}', ".gemini/settings.json")
        self.assertEqual([f.code for f in findings], ["SERVERS"])

    def test_gemini_without_optional_mapping(self):
        self.assertEqual(self.inspect('{"general":{}}', ".gemini/settings.json"), [])

    def test_valid_codex_and_string_variable(self):
        self.assertEqual(self.inspect('[mcp_servers.demo]\ncommand = "demo"\nargs = ["${TOKEN}"]\n', ".codex/config.toml"), [])

    def test_vscode_sandbox_policy_types_are_checked_without_echo(self):
        from configward_doctor import diagnose
        cases = [
            ({"sandboxEnabled": "PRIVATE-SYNTHETIC"}, {}),
            ({"sandboxEnabled": 1}, {}),
            ({"sandbox": []}, {}),
            ({"sandbox": {"filesystem": False}}, {}),
            ({"sandbox": {"filesystem": {"denyRead": "PRIVATE-SYNTHETIC"}}}, {}),
            ({"sandbox": {"network": {"deniedDomains": [3]}}}, {}),
            ({}, {"sandbox": {"filesystem": {"denyWrite": [True]}}}),
            ({}, {"sandbox": {"network": "PRIVATE-SYNTHETIC"}}),
        ]
        for entry, root in cases:
            with self.subTest(entry=entry, root=root):
                content = json.dumps({"servers": {"demo": {"type": "stdio",
                                                           "command": "demo", **entry}}, **root})
                findings = self.inspect(content, ".vscode/mcp.json")
                self.assertEqual([(f.code, f.severity) for f in findings],
                                 [("VSCODE_SANDBOX_TYPE", "error")])
                report = diagnose(self.root)
                self.assertEqual(report["diagnostics"][0]["code"], "VSCODE_SANDBOX_TYPE")
                self.assertNotIn("Unclassified", str(report["diagnostics"][0]["guidance"]))
                self.assertNotIn("PRIVATE-SYNTHETIC", repr(findings) + json.dumps(report))
                self.assertEqual(report["repair_plans"], [])

    def test_vscode_sandbox_valid_shapes_and_other_clients_unchanged(self):
        server = {"type": "stdio", "command": "demo", "sandboxEnabled": True,
                  "sandbox": {"filesystem": {"allowWrite": ["${workspaceFolder}"],
                                            "denyRead": [], "denyWrite": ["PRIVATE-SYNTHETIC"]},
                              "network": {"allowedDomains": ["example.invalid"]}}}
        root = {"servers": {"demo": server}, "sandbox": {"network": {"deniedDomains": []}}}
        self.assertEqual(self.inspect(json.dumps(root), ".vscode/mcp.json"), [])
        (self.root / ".vscode/mcp.json").unlink()
        self.assertEqual(self.inspect(json.dumps({"mcpServers": {"demo":
                         {"command": "demo", "sandboxEnabled": "custom", "sandbox": []}}})), [])

    def test_codex_policy_option_types(self):
        from configward_doctor import diagnose
        cases = (
            ("enabled", '"private-value"'), ("required", "1"),
            ("supports_parallel_tool_calls", '"false"'),
            ("enabled_tools", '"private-value"'),
            ("disabled_tools", '["private-value", 3]'),
        )
        for field, raw in cases:
            with self.subTest(field=field):
                content = '[mcp_servers.demo]\ncommand = "demo"\n' + field + " = " + raw + "\n"
                findings = self.inspect(content, ".codex/config.toml")
                self.assertEqual([(f.code, f.severity) for f in findings], [("CODEX_OPTION_TYPE", "error")])
                self.assertIn(field, findings[0].message)
                self.assertNotIn("private-value", repr(findings))
                report = diagnose(self.root)
                self.assertEqual(report["diagnostics"][0]["code"], "CODEX_OPTION_TYPE")
                self.assertNotIn("Unclassified", str(report["diagnostics"][0]["guidance"]))
                self.assertNotIn("private-value", json.dumps(report))
                self.assertEqual(report["repair_plans"], [])

    def test_valid_codex_policy_options_not_rejected(self):
        content = ('[mcp_servers.demo]\ncommand = "demo"\n'
                   'enabled = false\nrequired = true\nsupports_parallel_tool_calls = false\n'
                   'enabled_tools = ["read"]\ndisabled_tools = []\n')
        self.assertEqual(self.inspect(content, ".codex/config.toml"), [])

    def test_codex_policy_type_rules_do_not_apply_to_other_clients(self):
        self.assertEqual(self.inspect('{"mcpServers":{"demo":{"command":"demo","enabled":"custom"}}}'), [])

    def test_codex_connection_option_types_without_echo(self):
        from configward_doctor import diagnose
        cases = (
            ("env", '{ "PRIVATE-NAME" = 3 }'),
            ("http_headers", '{ "PRIVATE-NAME" = false }'),
            ("env_http_headers", '"private-value"'),
            ("env_http_headers", '{ "PRIVATE-NAME" = ["private-value"] }'),
            ("bearer_token_env_var", '["private-value"]'),
            ("http_headers_helper", '{ "PRIVATE-NAME" = "private-value" }'),
        )
        for field, raw in cases:
            with self.subTest(field=field, shape=raw):
                content = '[mcp_servers.demo]\nurl = "https://example.invalid"\n' + field + " = " + raw + "\n"
                findings = self.inspect(content, ".codex/config.toml")
                self.assertEqual([(f.code, f.severity) for f in findings], [("CODEX_CONNECTION_TYPE", "error")])
                self.assertIn(field, findings[0].message)
                report = diagnose(self.root)
                self.assertEqual(report["diagnostics"][0]["code"], "CODEX_CONNECTION_TYPE")
                self.assertNotIn("Unclassified", str(report["diagnostics"][0]["guidance"]))
                self.assertNotIn("private-value", json.dumps(report))
                self.assertNotIn("PRIVATE-NAME", repr(findings) + json.dumps(report))
                self.assertEqual(report["repair_plans"], [])

    def test_valid_codex_connection_options_not_rejected(self):
        content = ('[mcp_servers.demo]\ncommand = "demo"\nenv = { MODE = "local" }\n'
                   '[mcp_servers.http]\nurl = "https://example.invalid"\n'
                   'http_headers = { Accept = "application/json" }\n'
                   'env_http_headers = { Authorization = "EXAMPLE_TOKEN" }\n'
                   'bearer_token_env_var = "EXAMPLE_TOKEN"\nhttp_headers_helper = "example-helper"\n')
        self.assertEqual(self.inspect(content, ".codex/config.toml"), [])

    def test_codex_connection_types_keep_generic_mapping_behavior(self):
        self.assertEqual([f.code for f in self.inspect('[mcp_servers.demo]\ncommand = "demo"\nenv = false\n', ".codex/config.toml")], ["MAPPING"])

    def test_codex_connection_rules_do_not_apply_to_other_clients(self):
        self.assertEqual(self.inspect('{"mcpServers":{"demo":{"command":"demo","env":{"custom":3},"env_http_headers":false,"bearer_token_env_var":3}}}'), [])

    def test_codex_environment_inheritance_shapes_without_echo(self):
        from configward_doctor import diagnose
        cases = ('"PRIVATE-SYNTHETIC"', '[123]', '[true]',
                 '[{ name = 3, source = "local" }]',
                 '[{ name = "PRIVATE-NAME", source = "unexpected" }]',
                 '[{ source = "local" }]')
        for raw in cases:
            with self.subTest(shape=raw):
                content = '[mcp_servers.demo]\ncommand = "demo"\nenv_vars = ' + raw + "\n"
                findings = self.inspect(content, ".codex/config.toml")
                self.assertEqual([(f.code, f.severity) for f in findings],
                                 [("CODEX_CONNECTION_TYPE", "error")])
                self.assertIn("env_vars", findings[0].message)
                report = diagnose(self.root)
                self.assertEqual(report["diagnostics"][0]["code"], "CODEX_CONNECTION_TYPE")
                self.assertEqual(report["repair_plans"], [])
                self.assertNotIn("PRIVATE-", json.dumps(report))

    def test_codex_environment_inheritance_supported_shapes(self):
        cases = ('[]', '["DEMO_MODE"]',
                 '[{ name = "DEMO_MODE", source = "local" }]',
                 '[{ name = "DEMO_MODE", source = "remote" }]',
                 '["DEMO_MODE", { name = "OTHER_MODE", source = "local" }]',
                 '[{ name = "DEMO_MODE" }]')
        for raw in cases:
            with self.subTest(shape=raw):
                content = '[mcp_servers.demo]\ncommand = "demo"\nenv_vars = ' + raw + "\n"
                self.assertEqual(self.inspect(content, ".codex/config.toml"), [])

    def test_codex_environment_inheritance_check_is_not_applied_to_json_clients(self):
        self.assertEqual(self.inspect('{"mcpServers":{"demo":{"command":"demo","env_vars":false}}}'), [])

    def test_strict_json_boundaries_agree_across_four_existing_consumers(self):
        cases = (
            ("duplicate", '{"mcpServers":{"demo":{"command":"one","command":"two"}}}',
             "JSON_DUPLICATE_KEY"),
            ("nonstandard", '{"mcpServers":{},"extra":NaN}', "SYNTAX"),
            ("too-deep", "[" * 129 + "0" + "]" * 129, "SYNTAX"),
        )
        for name, source, expected_code in cases:
            with self.subTest(case=name):
                self.assertEqual([item.code for item in self.inspect(source)], [expected_code])
                with self.assertRaises(ValueError):
                    core._parse_strict_json(source)
                with self.assertRaises(conversion.ConversionError):
                    conversion.convert_config(source, "claude", "codex")
                with self.assertRaises(comparison.CompareError):
                    comparison._load(source, "claude")
                with self.assertRaises(quality.GateError):
                    quality._json(source.encode("utf-8"))

    def test_shared_parser_retains_valid_json_and_vscode_jsonc_boundary(self):
        strict = '{"mcpServers":{"demo":{"command":"demo"}}}'
        expected = json.loads(strict)
        self.assertEqual(core._parse_strict_json(strict), expected)
        self.assertEqual(quality._json(strict.encode("utf-8")), expected)
        self.assertEqual(comparison._load(strict, "claude")[0], expected["mcpServers"])
        self.assertIn("demo", conversion.convert_config(strict, "claude", "codex"))
        jsonc = '{// editor example\n"servers":{"demo":{"type":"stdio","command":"demo",},},}'
        self.assertEqual(comparison._load(jsonc, "vscode")[0]["demo"]["command"], "demo")
        with self.assertRaises(ValueError):
            core._parse_strict_json(jsonc)
        with self.assertRaises(comparison.CompareError):
            comparison._load(jsonc, "claude")


if __name__ == "__main__":
    unittest.main()
