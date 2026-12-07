import json
import tempfile
import unittest
from pathlib import Path
from configward import audit, to_sarif


class ConfigWardV02Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def test_gemini_settings(self):
        self.write(".gemini/settings.json", '{"mcpServers":{"demo":{"httpUrl":"https://example.invalid"}}}')
        self.assertEqual(audit(self.root), (1, []))

    def test_gemini_without_mcp(self):
        self.write(".gemini/settings.json", '{"general":{}}')
        self.assertEqual(audit(self.root), (1, []))

    def test_copilot_config(self):
        self.write("mcp-config.json", '{"mcpServers":{"demo":{"command":"demo"}}}')
        self.assertEqual(audit(self.root), (1, []))

    def test_args(self):
        self.write(".mcp.json", '{"mcpServers":{"demo":{"command":"demo","args":[42]}}}')
        self.assertEqual(audit(self.root)[1][0].code, "ARGS")

    def test_mapping(self):
        self.write(".mcp.json", '{"mcpServers":{"demo":{"command":"demo","env":[]}}}')
        self.assertEqual(audit(self.root)[1][0].code, "MAPPING")

    def test_multiple_transports(self):
        self.write(".mcp.json", '{"mcpServers":{"demo":{"command":"demo","url":"https://example.invalid"}}}')
        finding = audit(self.root)[1][0]
        self.assertEqual((finding.code, finding.severity), ("MULTI_TRANSPORT", "warning"))

    def test_sarif(self):
        self.write("folder with spaces/AGENTS.md", "")
        report = to_sarif(audit(self.root)[1])
        self.assertEqual(report["version"], "2.1.0")
        result = report["runs"][0]["results"][0]
        self.assertEqual(result["ruleId"], "EMPTY")
        self.assertEqual(result["locations"][0]["physicalLocation"]["artifactLocation"]["uri"], "folder%20with%20spaces/AGENTS.md")

    def test_sarif_line_and_redaction(self):
        fake = "ghp_" + "Z" * 30
        self.write("AGENTS.md", "Instructions\n" + fake)
        report = to_sarif(audit(self.root)[1])
        self.assertEqual(report["runs"][0]["results"][0]["locations"][0]["physicalLocation"]["region"]["startLine"], 2)
        self.assertNotIn(fake, json.dumps(report))



if __name__ == "__main__":
    unittest.main()
