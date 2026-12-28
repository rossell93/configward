import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from configward import audit, main, to_sarif


CASES = json.loads((Path(__file__).resolve().parent / "jsonc-cases.json").read_text(encoding="utf-8"))
ENTRY_LINE_CASES = json.loads((Path(__file__).resolve().parent / "json-entry-lines-cases.json").read_text(encoding="utf-8"))


class JsoncAndSingleFileTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def test_shared_parser_cases(self):
        for case in CASES:
            with self.subTest(case=case["name"]):
                name = ".vscode/mcp.json" if case["jsonc"] else ".mcp.json"
                path = self.write(name, case["raw"])
                count, findings = audit(path)
                self.assertEqual(count, 1)
                self.assertEqual([f.code for f in findings], case["codes"])

    def test_shared_entry_line_parity(self):
        from configward_doctor import diagnose
        self.assertEqual(len(ENTRY_LINE_CASES), 2)
        for case in ENTRY_LINE_CASES:
            with self.subTest(case=case["name"]):
                name = ".vscode/mcp.json" if case["jsonc"] else ".mcp.json"
                path = self.root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                data = case["raw"].encode("utf-8")
                path.write_bytes(data)
                expected = list(zip(case["codes"], case["lines"], case["levels"]))
                count, findings = audit(path)
                self.assertEqual(count, 1)
                self.assertEqual([(f.code, f.line, f.severity) for f in findings], expected)
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    self.assertEqual(main([str(path), "--json", "--require-coverage"]), 1)
                scanner = json.loads(output.getvalue())
                self.assertTrue(scanner["coverage_complete"])
                doctor = diagnose(path, require_coverage=True)
                self.assertTrue(doctor["coverage_complete"])
                self.assertEqual(doctor["repair_plans"], [])
                expected_details = [(f.code, f.line, f.severity, f.message) for f in findings]
                for report in (scanner["findings"], doctor["diagnostics"]):
                    self.assertEqual([(f["code"], f["line"], f["severity"], f["message"])
                                      for f in report], expected_details)
                sarif = to_sarif(findings)
                locations = [row["locations"][0]["physicalLocation"]
                             for row in sarif["runs"][0]["results"]]
                self.assertEqual([x.get("region", {}).get("startLine", 0) for x in locations],
                                 case["lines"])
                self.assertEqual(["region" in x for x in locations],
                                 [line != 0 for line in case["lines"]])
                serialized = json.dumps([scanner, doctor, sarif])
                self.assertNotIn("PRIVATE_", serialized)
                self.assertNotIn("__proto__", serialized)
                self.assertEqual(path.read_bytes(), data)

    def test_numeric_and_escaped_key_entry_lines_keep_existing_order(self):
        synthetic = "ghp_" + "Z" * 30
        raw = ('{"mcpServers":{\r"20":{"command":"demo","args":[42]},\r'
               '"3":{"command":false},\r"\\u0067hp_' + "Z" * 30 +
               '":{"command":null}\r}}')
        path = self.root / "review.json"
        path.write_bytes(raw.encode("utf-8"))
        count, findings = audit(path, input_kind="mcp-json")
        self.assertEqual(count, 1)
        self.assertEqual([(f.code, f.line) for f in findings],
                         [("SECRET", 4), ("ARGS", 2), ("TRANSPORT_VALUE", 3),
                          ("TRANSPORT_VALUE", 4)])
        self.assertNotIn(synthetic, repr(findings))

    def test_gemini_entry_lines_preserve_optional_mapping(self):
        path = self.root / ".gemini" / "settings.json"
        path.parent.mkdir()
        path.write_bytes(b'{\r\n"general":{},\r\n"mcpServers":{\r\n"demo":{"args":false}\r\n}}')
        self.assertEqual([(f.code, f.line) for f in audit(path)[1]],
                         [("TRANSPORT", 4), ("ARGS", 4)])
        path.write_bytes(b'{"general":{}}')
        self.assertEqual(audit(path), (1, []))

    def test_entry_locations_do_not_guess_for_ambiguous_or_toml_inputs(self):
        cases = (
            (".mcp.json", '{"mcpServers":{}}', []),
            (".mcp.json", '{"mcpServers":[]}', [("SERVERS", 0)]),
            (".mcp.json", '[]', [("OBJECT", 0)]),
            (".mcp.json", '{"other":{}}', [("SERVERS", 0)]),
            (".mcp.json", '', [("EMPTY", 0)]),
            (".mcp.json", '{"mcpServers":{},\n"servers":{"demo":{"args":false}}}',
             [("SERVER_MAP_CONFLICT", 0)]),
            (".mcp.json", '{"mcpServers":{"demo":{},\n"\\u0064emo":{"args":false}}}',
             [("JSON_DUPLICATE_KEY", 0)]),
            (".mcp.json", '{"mcpServers":null}', [("SERVERS", 0)]),
            (".mcp.json", '{"mcpServers":{"demo":{"args":false}}\n',
             [("SYNTAX", 2)]),
            (".codex/config.toml", '[mcp_servers.demo]\ncommand = "demo"\nargs = false\n',
             [("ARGS", 0)]),
        )
        for name, raw, expected in cases:
            with self.subTest(name=name, expected=expected):
                path = self.root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw.encode("utf-8"))
                self.assertEqual([(f.code, f.line) for f in audit(path)[1]], expected)

    def test_entry_and_credential_lines_share_index_and_decode_once(self):
        from unittest.mock import patch
        import configward as core
        marker_a = "ghp_" + "Z" * 30
        marker_b = "ghp_" + "Y" * 30
        cases = (
            ('{\r\n"\\u006dcpServers":{\r\n"\\u0064emo":{"command":"demo",'
             '"args":[false,"\\u0067hp_' + "Z" * 30 + '"]},\r\n'
             '"ordinary":{"command":"demo"}\r\n},\r\n"other":"\\u0067hp_' +
             "Y" * 30 + '"\r\n}',
             5, [("SECRET", 3), ("SECRET", 6), ("ARGS", 3)]),
            ('{"mcpServers":{\n"plain":{"args":false}\n}}',
             1, [("TRANSPORT", 2), ("ARGS", 2)]),
            ('{"mcpServers":{},\n"servers":{},\n"other":"\\u0067hp_' + "Z" * 30 + '"}',
             2, [("SECRET", 3), ("SERVER_MAP_CONFLICT", 0)]),
        )
        path = self.root / ".mcp.json"
        for raw, expected_loads, expected in cases:
            with self.subTest(expected=expected):
                data = raw.encode("utf-8")
                path.write_bytes(data)
                with patch.object(core, "_physical_line_starts", wraps=core._physical_line_starts) as index, \
                        patch.object(core.json, "loads", wraps=core.json.loads) as loads:
                    count, findings = audit(path)
                self.assertEqual(count, 1)
                self.assertEqual(index.call_count, 1)
                self.assertEqual(loads.call_count, expected_loads)
                self.assertEqual([(f.code, f.line) for f in findings], expected)
                self.assertNotIn(marker_a, repr(findings))
                self.assertNotIn(marker_b, repr(findings))
                self.assertEqual(path.read_bytes(), data)

    def test_entry_line_index_large_mapping_within_byte_limit(self):
        from configward import LIMIT
        entries = ['  "' + str(i) + '":{"command":"demo","args":[42]}'
                   for i in range(18000)]
        raw = ('{"mcpServers":{\n' + ",\n".join(entries) + "\n}}").encode("utf-8")
        self.assertGreater(len(raw), 700000)
        self.assertLess(len(raw), LIMIT)
        path = self.root / ".mcp.json"
        path.write_bytes(raw)
        count, findings = audit(path)
        self.assertEqual(count, 1)
        self.assertEqual(len(findings), len(entries))
        self.assertTrue(all(f.code == "ARGS" and f.line == i + 2 and f.severity == "error"
                            for i, f in enumerate(findings)),
                        "Each finding must retain its entry's physical line.")
        path.write_bytes(raw + b" " * (LIMIT + 1 - len(raw)))
        self.assertEqual([(f.code, f.line) for f in audit(path)[1]], [("SIZE", 0)])

    def test_shared_editor_sandbox_cases(self):
        cases = json.loads((Path(__file__).resolve().parent / "vscode-sandbox-cases.json").read_text())
        for case in cases:
            with self.subTest(case=case["name"]):
                name = ".vscode/mcp.json" if case["jsonc"] else ".mcp.json"
                path = self.write(name, case["raw"])
                count, findings = audit(path)
                self.assertEqual(count, 1)
                self.assertEqual([f.code for f in findings], case["codes"])
                self.assertTrue(all(f.severity == "error" for f in findings))
                self.assertNotIn("PRIVATE-SYNTHETIC", repr(findings))

    def test_single_file_does_not_scan_siblings(self):
        selected = self.write(".mcp.json", '{"mcpServers":{}}')
        self.write("AGENTS.md", "")
        self.assertEqual(audit(selected), (1, []))
        self.assertEqual(audit(self.root)[0], 2)

    def test_single_file_cli_and_sarif_line(self):
        path = self.write(".vscode/mcp.json", '{\n // comment\n "servers": false trailing\n}')
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(main([str(path), "--json"]), 1)
        result = json.loads(output.getvalue())
        self.assertEqual(result["files_checked"], 1)
        self.assertEqual(result["findings"][0]["line"], 3)
        findings = audit(path)[1]
        location = to_sarif(findings)["runs"][0]["results"][0]["locations"][0]["physicalLocation"]
        self.assertEqual(location["region"]["startLine"], 3)

    def test_unterminated_comment_reports_start_line(self):
        path = self.write(".vscode/mcp.json", "{\n  /* never closed\n")
        self.assertEqual(audit(path)[1][0].line, 2)

    def test_unsupported_file_rejected(self):
        path = self.write("package.json", "{}")
        with self.assertRaises(ValueError):
            audit(path)

    def test_direct_toml_and_gemini_paths(self):
        codex = self.write(".codex/config.toml", '[mcp_servers.demo]\ncommand = "demo"')
        gemini = self.write(".gemini/settings.json", '{"general":{}}')
        self.assertEqual(audit(codex), (1, []))
        self.assertEqual(audit(gemini), (1, []))

    def test_cursor_remains_strict(self):
        path = self.write(".cursor/mcp.json", '{"mcpServers":{},}')
        self.assertEqual(audit(path)[1][0].code, "SYNTAX")

    def test_explicit_symlink_rejected(self):
        target = self.write("target/AGENTS.md", "Example")
        link = self.root / "AGENTS.md"
        try:
            link.symlink_to(target)
        except (OSError, NotImplementedError):
            self.skipTest("Symlinks unavailable")
        with self.assertRaises(ValueError):
            audit(link)
        self.assertEqual(audit(self.root), (1, []))


if __name__ == "__main__":
    unittest.main()
