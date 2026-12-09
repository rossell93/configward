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
