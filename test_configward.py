import json
import tempfile
import unittest
from pathlib import Path
from configward import audit, main


class ConfigWardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def test_valid(self):
        self.write("AGENTS.md", "Run the tests.")
        self.write("GEMINI.md", "Use synthetic fixtures.")
        self.write("skills/demo/SKILL.md", "---\nname: demo\ndescription: A demo\n---\nInstructions")
        self.write(".mcp.json", json.dumps({"mcpServers": {"demo": {"command": "demo"}}}))
        self.write(".codex/config.toml", '[mcp_servers.demo]\nurl = "https://example.invalid"')
        self.assertEqual(audit(self.root), (5, []))

    def test_bad_json(self):
        self.write(".mcp.json", "{")
        self.assertEqual(audit(self.root)[1][0].code, "SYNTAX")

    def test_bad_toml(self):
        self.write(".codex/config.toml", "[")
        self.assertEqual(audit(self.root)[1][0].code, "SYNTAX")

    def test_empty(self):
        self.write("CLAUDE.md", "")
        self.assertEqual(audit(self.root)[1][0].code, "EMPTY")

    def test_missing_skill_field(self):
        self.write("SKILL.md", "---\nname: demo\n---")
        self.assertEqual(audit(self.root)[1][0].code, "SKILL_FIELD")

    def test_blank_or_whitespace_skill_fields(self):
        for field in ("name", "description"):
            for value in ("", "   ", "\t"):
                with self.subTest(field=field, value=repr(value)):
                    header = {
                        "name": "demo",
                        "description": "A demo",
                    }
                    header[field] = value
                    content = "---\nname: " + header["name"] + "\ndescription: " + header["description"] + "\n---\nInstructions"
                    self.write("SKILL.md", content)
                    findings = audit(self.root)[1]
                    self.assertEqual(
                        [(finding.code, finding.message) for finding in findings],
                        [("SKILL_FIELD", "Expected nonempty " + field + " field.")],
                    )

    def test_secret_redaction(self):
        fake = "ghp_" + "Z" * 30
        self.write("AGENTS.md", fake)
        finding = audit(self.root)[1][0]
        self.assertEqual(finding.code, "SECRET")
        self.assertNotIn(fake, repr(finding))

    def test_ignored_dependencies(self):
        self.write("node_modules/demo/AGENTS.md", "")
        self.assertEqual(audit(self.root), (0, []))

    def test_size_limit(self):
        self.write("AGENTS.md", "x" * 1000001)
        self.assertEqual(audit(self.root)[1][0].code, "SIZE")

    def test_strict_warnings(self):
        self.write(".mcp.json", "{}")
        self.assertEqual(main([str(self.root)]), 0)
        self.assertEqual(main([str(self.root), "--strict"]), 1)

    def test_invalid_entry(self):
        self.write("mcp.json", '{"servers":{"demo":false}}')
        self.assertEqual(audit(self.root)[1][0].code, "ENTRY")


if __name__ == "__main__":
    unittest.main()
