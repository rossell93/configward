"""Read-only comparisons against a selected ConfigWard core payload."""

import contextlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import patch

from scripts import check_engine


class EngineCheckTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "source"
        self.target = self.root / "site-packages"
        self.source.mkdir()
        self.target.mkdir()
        self.config = self.source / "pyproject.toml"
        self.config.write_text('''[project]
name = "rossellforge-configward"
[tool.setuptools]
py-modules = ["configward", "configward_benchmark"]
packages = ["configward_benchmark_data"]
[tool.setuptools.package-data]
configward_benchmark_data = ["corpus.json"]
''', encoding="utf-8")
        self.payload = {
            "configward.py": b'__version__ = "0.5.0"\nPRIVATE_CODE = 1\n',
            "configward_benchmark.py": b'raise RuntimeError("Must not execute inspected code")\n',
            "configward_benchmark_data/__init__.py": b"# Fixture\n",
            "configward_benchmark_data/corpus.json": b"{}\n",
        }
        for root in (self.source, self.target):
            for name, data in self.payload.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)

    def compare(self):
        return check_engine.compare(self.target, source=self.source)

    def test_exact_payload_and_no_execution_or_writes(self):
        before = {p: (p.read_bytes(), p.stat().st_mtime_ns)
                  for p in self.root.rglob('*') if p.is_file()}
        original_open = Path.open
        def read_only(path, mode="r", *args, **kwargs):
            self.assertEqual(mode, "rb")
            return original_open(path, mode, *args, **kwargs)
        with patch.object(Path, "open", read_only), \
             patch.object(Path, "mkdir", side_effect=AssertionError("mkdir")), \
             patch("subprocess.Popen", side_effect=AssertionError("process")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("network")):
            report = self.compare()
        self.assertEqual(report["status"], "exact")
        self.assertEqual(report["expected_sha256"], report["actual_sha256"])
        self.assertEqual([r["path"] for r in report["files"]], sorted(self.payload))
        self.assertTrue(all(r["status"] == "exact" for r in report["files"]))
        self.assertEqual(report["extras"], [])
        self.assertNotIn("PRIVATE_CODE", json.dumps(report))
        self.assertEqual(before, {p: (p.read_bytes(), p.stat().st_mtime_ns)
                                  for p in self.root.rglob('*') if p.is_file()})

    def test_equal_version_different_code_and_data_are_drift(self):
        (self.target / "configward.py").write_bytes(self.payload["configward.py"].replace(b"= 1", b"= 2"))
        (self.target / "configward_benchmark_data/corpus.json").write_bytes(b'{"changed":true}\n')
        report = self.compare()
        self.assertEqual(report["status"], "drift")
        self.assertNotEqual(report["actual_sha256"], report["expected_sha256"])
        self.assertEqual({r["path"] for r in report["files"] if r["status"] == "changed"},
                         {"configward.py", "configward_benchmark_data/corpus.json"})

    def test_missing_modules_and_package_are_not_created(self):
        (self.target / "configward.py").unlink()
        shutil.rmtree(self.target / "configward_benchmark_data")
        report = self.compare()
        self.assertEqual(report["status"], "drift")
        self.assertIsNone(report["actual_sha256"])
        self.assertEqual(sum(r["status"] == "missing" for r in report["files"]), 3)
        self.assertEqual(list(self.target.iterdir()), [self.target / "configward_benchmark.py"])

    def test_extras_are_reported_but_unrelated_packages_ignored(self):
        for name in ("configward_old.py", "configward", "unrelated.py", "__pycache__"):
            path = self.target / name
            if name.endswith('.py'):
                path.write_bytes(b"PRIVATE_EXTRA")
            else:
                path.mkdir()
        extra = self.target / "configward_benchmark_data/extra.txt"
        extra.write_bytes(b"PRIVATE_EXTRA")
        (self.target / "configward_benchmark_data/__pycache__").mkdir()
        original_open = Path.open
        def expected_only(path, *args, **kwargs):
            self.assertNotIn(path.name, {"configward_old.py", "unrelated.py", "extra.txt"})
            return original_open(path, *args, **kwargs)
        with patch.object(Path, "open", expected_only):
            report = self.compare()
        self.assertEqual(report["status"], "drift")
        self.assertEqual(report["extras"], ["configward", "configward_benchmark_data/extra.txt", "configward_old.py"])
        self.assertEqual(report["expected_sha256"], report["actual_sha256"])
        self.assertNotIn("PRIVATE_EXTRA", json.dumps(report))

    def test_invalid_file_and_size_limit_are_incomplete(self):
        path = self.target / "configward.py"
        path.unlink()
        path.mkdir()
        report = self.compare()
        self.assertEqual(report["status"], "incomplete")
        self.assertEqual(next(r for r in report["files"] if r["path"] == "configward.py")["status"], "invalid")
        path.rmdir()
        path.write_bytes(b"x" * (check_engine.MAX_FILE_BYTES + 1))
        report = self.compare()
        self.assertEqual(report["status"], "incomplete")
        self.assertIsNone(report["actual_sha256"])

    def test_invalid_source_inventory_fails_closed(self):
        original = self.config.read_text(encoding="utf-8")
        for bad in (original.replace('"configward_benchmark"', '"../../private"'),
                    original.replace('"configward_benchmark"', '"configward"'),
                    original.replace('"corpus.json"', '"../private"'),
                    original.replace('rossellforge-configward', 'unrelated')):
            with self.subTest(bad=bad):
                self.config.write_text(bad, encoding="utf-8")
                with self.assertRaises(check_engine.CheckError):
                    self.compare()
        self.config.write_text(original, encoding="utf-8")
        (self.source / "configward.py").unlink()
        with self.assertRaises(check_engine.CheckError):
            self.compare()

    def test_links_and_directory_limits_fail_closed(self):
        with patch.object(check_engine, "MAX_DIRECTORY_ENTRIES", 1):
            with self.assertRaises(check_engine.CheckError):
                self.compare()
        path = self.target / "configward.py"
        path.unlink()
        try:
            path.symlink_to(self.source / "configward.py")
        except (OSError, NotImplementedError):
            self.skipTest("Symlinks unavailable")
        original_open = Path.open
        def no_link(path, *args, **kwargs):
            self.assertFalse(path.is_symlink())
            return original_open(path, *args, **kwargs)
        with patch.object(Path, "open", no_link):
            self.assertEqual(self.compare()["status"], "incomplete")
        folder = self.target / "configward_benchmark_data"
        shutil.rmtree(folder)
        try:
            folder.symlink_to(self.source / "configward_benchmark_data", target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Directory symlinks unavailable")
        with self.assertRaises(check_engine.CheckError):
            self.compare()

    def test_cli_statuses_and_invalid_directory(self):
        args = ["--site-packages", str(self.target)]
        for expected, status in ((0, "exact"), (1, "drift"), (2, "incomplete")):
            path = self.target / "configward.py"
            if expected == 1:
                path.unlink()
            elif expected == 2:
                path.mkdir()
            output, error = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(error):
                self.assertEqual(check_engine.main(args, source=self.source), expected)
            self.assertEqual(json.loads(output.getvalue())["status"], status)
            self.assertEqual(error.getvalue(), "")
        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(check_engine.main(["--site-packages", str(self.root / "missing")],
                                               source=self.source), 2)

    def test_real_cli_outside_checkout_compares_current_payload(self):
        source = check_engine.SOURCE
        modules = tomllib.loads((source / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["setuptools"]["py-modules"]
        target = self.root / "actual site-packages"
        target.mkdir()
        names = [name + ".py" for name in modules] + ["configward_benchmark_data/__init__.py", "configward_benchmark_data/corpus.json"]
        for name in names:
            path = target / name
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / name, path)
        command = [sys.executable, "-I", "-B", str(source / "scripts/check_engine.py"),
                   "--site-packages", str(target)]
        result = subprocess.run(command, cwd=self.root, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(len(report["files"]), len(names))
        self.assertEqual(report["status"], "exact")
        self.assertEqual(report["expected_sha256"], report["actual_sha256"])


if __name__ == "__main__":
    unittest.main()
