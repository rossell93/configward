import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from configward import audit, main, to_sarif


CASES = json.loads((Path(__file__).resolve().parent / "jsonc-cases.json").read_text(encoding="utf-8"))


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
