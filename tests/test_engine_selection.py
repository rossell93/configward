"""Explicit selection receipts must not launch or replace environments."""

import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
import sysconfig
import tempfile
import unittest
from unittest.mock import patch

from scripts import select_engine


class EngineSelectionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.source = self.root / "source"
        self.source.mkdir()
        (self.source / "pyproject.toml").write_text('''[project]
name = "rossellforge-configward"
[tool.setuptools]
py-modules = ["configward", "configward_benchmark"]
packages = ["configward_benchmark_data"]
[tool.setuptools.package-data]
configward_benchmark_data = ["corpus.json"]
''', encoding="utf-8")
        self.payload = {
            "configward.py": b'VERSION = "0.5.0"\nPRIVATE_CODE = 1\n',
            "configward_benchmark.py": b'raise RuntimeError("Not for execution")\n',
            "configward_benchmark_data/__init__.py": b"# Fixture\n",
            "configward_benchmark_data/corpus.json": b"{}\n",
        }
        for name, data in self.payload.items():
            path = self.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        self.first = self.environment("first env")
        self.second = self.environment("second env")

    def environment(self, name):
        env = self.root / name
        site = self.site(env)
        site.mkdir(parents=True)
        for filename, data in self.payload.items():
            target = site / filename
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        (env / "pyvenv.cfg").write_bytes(b"include-system-site-packages = false\n")
        launcher = self.launcher(env)
        launcher.parent.mkdir(parents=True, exist_ok=True)
        launcher.write_bytes(b"synthetic launcher " + name.encode("ascii"))
        launcher.chmod(0o700)
        return env

    @staticmethod
    def site(env):
        return Path(sysconfig.get_path("purelib", scheme="venv",
                                       vars={"base": str(env), "platbase": str(env)}))

    @staticmethod
    def launcher(env):
        return env / ("Scripts/configward.exe" if os.name == "nt" else "bin/configward")

    def preview(self, env):
        return select_engine.preview(env, source=self.source)

    def save(self, env, name):
        path = self.root / name
        receipt = self.preview(env)
        select_engine.save(env, path, approve=receipt["approval_sha256"], source=self.source)
        return path

    def resolve(self, path):
        return select_engine.resolve(path, source=self.source)

    def test_select_and_return_to_prior_receipt_without_execution(self):
        before = {p: p.read_bytes() for env in (self.first, self.second)
                  for p in env.rglob("*") if p.is_file()}
        with patch("subprocess.Popen", side_effect=AssertionError("process")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("network")):
            first = self.save(self.first, "first.json")
            second = self.save(self.second, "second.json")
            a, b = self.resolve(first), self.resolve(second)
            self.assertEqual(self.resolve(first), a)
        self.assertEqual(a["launcher"], str(self.launcher(self.first)))
        self.assertEqual(b["launcher"], str(self.launcher(self.second)))
        self.assertEqual(a["payload_sha256"], b["payload_sha256"])
        self.assertNotEqual(a["approval_sha256"], b["approval_sha256"])
        self.assertNotIn("PRIVATE_CODE", json.dumps(a))
        self.assertEqual(before, {p: p.read_bytes() for p in before})

    def test_same_version_different_payload_requires_its_own_reviewed_source(self):
        old = self.save(self.first, "old.json")
        new_source = self.root / "new-source"
        shutil.copytree(self.source, new_source)
        changed = self.payload["configward.py"].replace(b"= 1", b"= 2")
        (new_source / "configward.py").write_bytes(changed)
        (self.site(self.second) / "configward.py").write_bytes(changed)
        with self.assertRaises(ValueError):
            self.preview(self.second)
        newer = select_engine.preview(self.second, source=new_source)
        new_record = self.root / "new.json"
        select_engine.save(self.second, new_record, approve=newer["approval_sha256"], source=new_source)
        self.assertNotEqual(self.resolve(old)["payload_sha256"], newer["payload_sha256"])
        self.assertEqual(select_engine.resolve(new_record, source=new_source), newer)
        with self.assertRaises(ValueError):
            self.resolve(new_record)

    def test_stale_review_and_existing_record_refused(self):
        receipt = self.preview(self.first)
        target = self.root / "selected.json"
        self.launcher(self.first).write_bytes(b"changed launcher")
        with self.assertRaises(ValueError):
            select_engine.save(self.first, target, approve=receipt["approval_sha256"], source=self.source)
        self.assertFalse(target.exists())
        record = self.save(self.first, target.name)
        original = record.read_bytes()
        with self.assertRaises(ValueError):
            select_engine.save(self.second, record, approve=self.preview(self.second)["approval_sha256"], source=self.source)
        self.assertEqual(record.read_bytes(), original)
        with self.assertRaises(ValueError):
            select_engine.save(self.first, self.first / "selection.json", approve=self.preview(self.first)["approval_sha256"], source=self.source)
        self.assertFalse((self.first / "selection.json").exists())

    def test_drift_in_engine_launcher_or_venv_configuration_refuses_resolution(self):
        record = self.save(self.first, "first.json")
        for path in (self.site(self.first) / "configward.py", self.launcher(self.first), self.first / "pyvenv.cfg"):
            with self.subTest(path=path.name):
                original = path.read_bytes()
                path.write_bytes(original + b"\n# drift")
                try:
                    with self.assertRaises(ValueError):
                        self.resolve(record)
                finally:
                    path.write_bytes(original)
                self.assertEqual(self.resolve(record), self.preview(self.first))

    def test_malformed_records_are_rejected_without_inspecting_environment(self):
        record = self.root / "bad.json"
        for data in (b"{}", b'{"environment":"a","environment":"b"}', b"[]", b"\xff", b" " * (select_engine.MAX_RECORD_BYTES + 1)):
            record.write_bytes(data)
            with self.subTest(data=data[:30]), patch.object(select_engine, "preview", side_effect=AssertionError("invalid input used")):
                with self.assertRaises(ValueError):
                    self.resolve(record)

    def test_linked_launcher_and_records_are_refused(self):
        record = self.save(self.first, "first.json")
        link = self.root / "linked.json"
        try:
            link.symlink_to(record)
        except (OSError, NotImplementedError):
            self.skipTest("Symlinks unavailable")
        with self.assertRaises(ValueError):
            self.resolve(link)
        launcher = self.launcher(self.first)
        launcher.unlink()
        try:
            launcher.symlink_to(self.launcher(self.second))
        except (OSError, NotImplementedError):
            self.skipTest("Launcher symlinks unavailable")
        with self.assertRaises(ValueError):
            self.preview(self.first)

    def test_cli_preview_save_resolve_and_failure(self):
        def cli(*args):
            output, error = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(error):
                code = select_engine.main(["--source", str(self.source), *map(str, args)])
            return code, output.getvalue(), error.getvalue()
        code, output, error = cli("preview", self.first)
        self.assertEqual((code, error), (0, ""))
        receipt = json.loads(output)
        record = self.root / "cli.json"
        self.assertEqual(cli("save", self.first, record, "--approve", receipt["approval_sha256"])[0], 0)
        self.assertEqual(json.loads(cli("resolve", record)[1]), receipt)
        self.assertEqual(cli("resolve", self.root / "missing.json")[0], 2)


if __name__ == "__main__":
    unittest.main()
