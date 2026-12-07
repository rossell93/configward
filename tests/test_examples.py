import json
import tomllib
import unittest
from pathlib import Path

from configward import audit
from configward_convert import convert_config


EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "portable"


class PublishedExampleTests(unittest.TestCase):
    def test_examples_are_clean(self):
        self.assertEqual(audit(EXAMPLE), (2, []))

    def test_examples_convert_both_ways(self):
        claude = (EXAMPLE / ".mcp.json").read_text(encoding="utf-8")
        codex = (EXAMPLE / ".codex" / "config.toml").read_text(encoding="utf-8")
        self.assertEqual(tomllib.loads(convert_config(claude, "claude", "codex")),
                         tomllib.loads(codex))
        self.assertEqual(json.loads(convert_config(codex, "codex", "claude")),
                         json.loads(claude))


if __name__ == "__main__":
    unittest.main()
