import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from action_runner import run_action


class ActionRunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()
        (self.root / "outside").mkdir()

    def invoke(self, path=".", strict="false"):
        output = io.StringIO()
        errors = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            code = run_action(str(self.workspace), path, strict)
        return code, output.getvalue(), errors.getvalue()

    def test_valid_config_in_subdirectory(self):
        project = self.workspace / "project with spaces"
        project.mkdir()
        (project / ".mcp.json").write_text(
            '{"mcpServers":{"demo":{"command":"demo-server"}}}', encoding="utf-8"
        )
        code, output, _ = self.invoke(project.name)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output)["files_checked"], 1)

    def test_invalid_config_fails(self):
        (self.workspace / ".mcp.json").write_text("{", encoding="utf-8")
        code, output, _ = self.invoke()
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(output)["findings"][0]["code"], "SYNTAX")

    def test_strict_warnings(self):
        (self.workspace / ".mcp.json").write_text("{}", encoding="utf-8")
        self.assertEqual(self.invoke()[0], 0)
        self.assertEqual(self.invoke(strict="true")[0], 1)

    def test_invalid_strict_input(self):
        code, _, errors = self.invoke(strict="yes")
        self.assertEqual(code, 2)
        self.assertIn("strict must be true or false", errors)

    def test_reject_outside_workspace(self):
        for path in ("../outside", str(self.root / "outside"), "missing"):
            with self.subTest(path=path):
                self.assertEqual(self.invoke(path)[0], 2)


if __name__ == "__main__":
    unittest.main()
