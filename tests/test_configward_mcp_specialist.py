"""Contract checks for an optional MCP-specific ConfigWard skill.

These are static routing/metadata checks. They do not prove an assistant
loaded the skill or outperformed another workflow.
"""

import re
import unittest
import importlib.util
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "reviewing-mcp-configurations" / "SKILL.md"


class McpSpecialistTests(unittest.TestCase):
    def text(self, data=None):
        self.assertTrue(SKILL.is_file(), "The separate MCP specialist Skill is missing")
        data = SKILL.read_bytes() if data is None else data
        self.assertLess(len(data), 16_000)
        return data.decode("utf-8").replace("\r\n", "\n")

    def test_metadata_gives_narrow_mcp_triggers(self):
        text = self.text()
        crlf = SKILL.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        self.assertEqual(text, self.text(crlf))
        parts = text.split("---\n", 2)
        self.assertEqual(len(parts), 3)
        self.assertEqual(parts[0], "")
        self.assertRegex(parts[1], r"(?m)^name: reviewing-mcp-configurations$")
        description = re.search(r"(?m)^description: (.+)$", parts[1])
        self.assertIsNotNone(description)
        value = description.group(1)
        self.assertTrue(value.startswith("Use when "))
        self.assertLess(len(value), 500)
        self.assertTrue(all(word in value.lower() for word in
                            ("mcp", "claude", "codex", "json", "toml")))
        self.assertNotIn("all conversations", value.lower())

    def test_scope_and_safety_are_explicit(self):
        text = self.text().lower()
        for required in ("synthetic", "private", "incomplete", "authorization",
                         "never execute", "read-only", "comparison",
                         "reviewed copy", "not installed automatically"):
            with self.subTest(required=required):
                self.assertIn(required, text)
        self.assertNotIn("always run the remote engine", text)

    def test_does_not_duplicate_general_configward_skill(self):
        text = self.text()
        self.assertLess(len(text.split()), 460)
        self.assertIn("Use the general `configward` Skill", text)
        self.assertIn("Not for general coding, writing, design, or project continuity", text)
        self.assertNotIn("Run every check for every task", text)

    @unittest.skipUnless(importlib.util.find_spec("configward_skills") and
                         importlib.util.find_spec("yaml"),
                         "Requires ConfigWard source and optional YAML validator")
    def test_existing_validator_accepts_specialist_and_recommends_it_narrowly(self):
        from configward_skills import review, recommend
        result = review(SKILL)
        self.assertEqual(result["skills_checked"], 1)
        self.assertTrue(result["coverage_complete"])
        self.assertEqual(result["findings"], [])

        candidates = ["configward/SKILL.md", "reviewing-mcp-configurations/SKILL.md"]
        chosen = recommend(ROOT / "skills", candidates,
                           "Compare Claude Code Codex MCP JSON TOML configuration drift",
                           limit=1, byte_budget=16_000)
        self.assertEqual(chosen["selected"],
                         ["reviewing-mcp-configurations/SKILL.md"])
        unrelated = recommend(ROOT / "skills", candidates,
                              "Design a social media presentation", limit=1,
                              byte_budget=16_000)
        self.assertEqual(unrelated["selected"], ["configward/SKILL.md"])
        # Lexical selection is not evidence that any ChatGPT host invokes it.


if __name__ == "__main__":
    unittest.main()
