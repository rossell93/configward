import contextlib
import io
import json
from pathlib import Path
import tempfile
import subprocess
import sys
import unittest
from unittest.mock import patch

import configward


class DispatchTests(unittest.TestCase):
    def call(self, argv):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = configward.main(argv)
        return code, output.getvalue()

    def test_list_tools_and_version(self):
        code, result = self.call(["--tools"])
        self.assertEqual(code, 0)
        self.assertIn(configward.__version__, result)
        self.assertEqual(len(configward.TOOLS), 15)
        for name in configward.TOOLS:
            self.assertIn(name, result)

    def test_tools_are_grouped_without_changing_dispatch_contract(self):
        names = [name for group in configward.TOOL_GROUPS.values() for name in group]
        self.assertEqual(list(configward.TOOL_GROUPS), ["Core", "Workflow", "Labs"])
        self.assertEqual(len(names), len(configward.TOOLS))
        self.assertEqual(len(set(names)), len(names))
        self.assertEqual(set(names), set(configward.TOOLS))
        code, result = self.call(["--tools"])
        self.assertEqual(code, 0)
        for group, members in configward.TOOL_GROUPS.items():
            self.assertEqual(result.count("  " + group + ":"), 1)
            for name in members:
                self.assertEqual(result.count("    " + f"{name:12} "), 1)
        self.assertIn("Usage: configward --tool NAME", result)

    def test_original_scanner_and_explicit_alias_agree(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "AGENTS.md"
            path.write_text("Run relevant checks.", encoding="utf-8")
            direct = self.call([str(path), "--json"])
            routed = self.call(["--tool", "scan", str(path), "--json"])
        self.assertEqual(direct, routed)
        self.assertEqual(json.loads(direct[1])["files_checked"], 1)

    def test_existing_directory_named_like_module_stays_a_path(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "risk"
            path.mkdir()
            (path / "AGENTS.md").write_text("Review the project.", encoding="utf-8")
            code, result = self.call(["--json", "--", str(path)])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(result)["files_checked"], 1)

    def test_each_tool_routes_only_to_fixed_module(self):
        for name, (module, _) in configward.TOOLS.items():
            if module is None:
                continue
            with self.subTest(name=name), patch.object(configward.importlib, "import_module") as loader:
                loader.return_value.main.return_value = 7
                self.assertEqual(configward.main(["--tool", name, "--help"]), 7)
                loader.assert_called_once_with(module)
                loader.return_value.main.assert_called_once_with(
                    ["--help"], prog=f"{Path(sys.argv[0]).name} --tool {name}"
                )

    def test_explicit_alias_usage_keeps_the_tool_prefix(self):
        root = Path(__file__).resolve().parents[1]
        for name in configward.TOOLS:
            with self.subTest(name=name):
                result = subprocess.run(
                    [sys.executable, "-S", "configward.py", "--tool", name, "--help"],
                    cwd=root, capture_output=True, text=True, check=False,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(f"usage: configward.py --tool {name}", result.stdout)

    def test_nested_usage_and_errors_keep_the_tool_prefix(self):
        root = Path(__file__).resolve().parents[1]
        for tool, rest, expected in (
            ("migrate", ["preview", "--help"], "migrate preview"),
            ("workflow", ["status", "--help"], "workflow status"),
        ):
            with self.subTest(tool=tool):
                result = subprocess.run(
                    [sys.executable, "-S", "configward.py", "--tool", tool, *rest],
                    cwd=root, capture_output=True, text=True, check=False,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(f"usage: configward.py --tool {expected}", result.stdout)
        result = subprocess.run(
            [sys.executable, "-S", "configward.py", "--tool", "risk", "--not-a-flag"],
            cwd=root, capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("usage: configward.py --tool risk", result.stderr)
        self.assertIn("unrecognized arguments: --not-a-flag", result.stderr)

    def test_unknown_module_is_not_imported(self):
        for args in (["--tool"], ["--tool", "os"], ["--tool", "../private"]):
            with self.subTest(args=args), patch.object(configward.importlib, "import_module") as loader, \
                 contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
                configward.main(args)
            self.assertEqual(exc.exception.code, 2)
            loader.assert_not_called()

    def test_doctor_and_benchmark_real_routing(self):
        code, result = self.call(["--tool", "doctor", "--rule", "SECRET", "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(result)["rules"][0]["code"], "SECRET")
        code, result = self.call(["--tool", "benchmark", "run", "--require-exact"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(result)["overall"]["exact_matches"], 52)


if __name__ == "__main__":
    unittest.main()
