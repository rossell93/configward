"""Read-only comparisons against a selected ConfigWard core payload."""

import base64
import contextlib
import csv
import hashlib
import io
import json
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import tomllib
import unittest
import warnings
import zipfile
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
[project.scripts]
configward = "configward:main"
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

    def wheel(self, *, payload=None, extras=(), metadata=True, alter=None,
              alter_record=None):
        path = self.root / "rossellforge_configward-0.5.0-py3-none-any.whl"
        prefix = "rossellforge_configward-0.5.0.dist-info/"
        contents = dict(self.payload if payload is None else payload)
        if metadata:
            contents.update({prefix + "METADATA": b"Metadata-Version: 2.4\nName: rossellforge-configward\nVersion: 0.5.0\n\n",
                             prefix + "WHEEL": b"Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n\n",
                             prefix + "entry_points.txt": b"[console_scripts]\nconfigward = configward:main\n"})
            if alter:
                alter(contents, prefix)
            record = io.StringIO(newline="")
            writer = csv.writer(record, lineterminator="\n")
            for name, data in contents.items():
                digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode("ascii").rstrip("=")
                writer.writerow((name, "sha256=" + digest, str(len(data))))
            writer.writerow((prefix + "RECORD", "", ""))
            data = record.getvalue()
            if alter_record:
                data = alter_record(data, prefix)
            contents[prefix + "RECORD"] = data.encode("utf-8")
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, data in contents.items():
                archive.writestr(name, data)
            for name, data in extras:
                archive.writestr(name, data)
        return path, hashlib.sha256(path.read_bytes()).hexdigest()

    def compare_wheel(self, path, digest):
        return check_engine.compare_wheel(path, sha256=digest, source=self.source)

    def test_wheel_exact_no_extraction_or_execution(self):
        path, digest = self.wheel()
        original = path.read_bytes(), path.stat().st_mtime_ns
        with patch.object(zipfile.ZipFile, "extract", side_effect=AssertionError("extract")), \
             patch.object(zipfile.ZipFile, "extractall", side_effect=AssertionError("extractall")), \
             patch.object(Path, "mkdir", side_effect=AssertionError("mkdir")), \
             patch("subprocess.Popen", side_effect=AssertionError("process")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("network")):
            report = self.compare_wheel(path, digest.upper())
        self.assertEqual(report["status"], "exact")
        self.assertEqual(report["mode"], "wheel")
        self.assertEqual(report["archive_sha256"], digest)
        self.assertEqual(report["actual_sha256"], self.compare()["actual_sha256"])
        self.assertNotIn("PRIVATE_CODE", json.dumps(report))
        self.assertEqual((path.read_bytes(), path.stat().st_mtime_ns), original)

    def test_exact_wheel_requires_matching_entry_points_and_identity(self):
        for member, old, new in (
                ("entry_points.txt", b"configward:main", b"configward_benchmark:main"),
                ("entry_points.txt", b"[console_scripts]", b"[other]"),
                ("METADATA", b"Name: rossellforge-configward", b"Name: unrelated"),
                ("METADATA", b"Version: 0.5.0", b"Version: 0.4.0"),
                ("WHEEL", b"Root-Is-Purelib: true", b"Root-Is-Purelib: false"),
                ("WHEEL", b"Tag: py3-none-any", b"Tag: py3-none-linux_x86_64")):
            with self.subTest(member=member, new=new):
                def alter(contents, prefix):
                    contents[prefix + member] = contents[prefix + member].replace(old, new)
                path, digest = self.wheel(alter=alter)
                with self.assertRaises(check_engine.CheckError):
                    self.compare_wheel(path, digest)
        path, digest = self.wheel()
        report = self.compare_wheel(path, digest)
        self.assertTrue(report["record_verified"])
        self.assertTrue(report["entry_points_verified"])

    def test_exact_wheel_requires_complete_record_with_hashes_and_sizes(self):
        def change_hash(data, prefix):
            lines = data.splitlines(keepends=True)
            fields = lines[0].rstrip("\n").split(",")
            fields[1] = "sha256=" + "A" * 43
            lines[0] = ",".join(fields) + "\n"
            return "".join(lines)
        def change_size(data, prefix):
            lines = data.splitlines(keepends=True)
            fields = lines[0].rstrip("\n").split(",")
            fields[2] = "0"
            lines[0] = ",".join(fields) + "\n"
            return "".join(lines)
        for change in (change_hash, change_size,
                       lambda data, _: "".join(data.splitlines(keepends=True)[1:]),
                       lambda data, _: data + data.splitlines(keepends=True)[0],
                       lambda data, _: data + "private.py,sha256=" + "A" * 43 + ",1\n",
                       lambda data, prefix: data.replace(prefix + "RECORD,,", prefix + "RECORD,,1")):
            with self.subTest(change=change):
                path, digest = self.wheel(alter_record=change)
                with self.assertRaises(check_engine.CheckError):
                    self.compare_wheel(path, digest)

    def test_wheel_digest_rejected_before_zip_parsing(self):
        path, _ = self.wheel()
        with patch.object(zipfile, "ZipFile", side_effect=AssertionError("parsed before approval")):
            for digest in ("0" * 64, "invalid", None):
                with self.subTest(digest=digest), self.assertRaises(check_engine.CheckError):
                    self.compare_wheel(path, digest)

    def test_wheel_same_version_drift_and_unexpected_payload(self):
        payload = dict(self.payload)
        payload["configward.py"] = payload["configward.py"].replace(b"= 1", b"= 2")
        del payload["configward_benchmark.py"]
        extra = "rossellforge_configward-0.5.0.data/purelib/configward.py"
        path, digest = self.wheel(payload=payload, extras=((extra, b"PRIVATE_EXTRA"),
                                                          ("unsafe.pth", b"PRIVATE_EXTRA")))
        opened = []
        original_open = zipfile.ZipFile.open
        def expected_only(archive, member, *args, **kwargs):
            name = member.filename if isinstance(member, zipfile.ZipInfo) else member
            self.assertIn(name, self.payload)
            opened.append(name)
            return original_open(archive, member, *args, **kwargs)
        with patch.object(zipfile.ZipFile, "open", expected_only):
            report = self.compare_wheel(path, digest)
        self.assertEqual(report["status"], "drift")
        self.assertEqual(report["extras"], [extra, "unsafe.pth"])
        self.assertEqual({row["path"]: row["status"] for row in report["files"]},
                         {name: "changed" if name == "configward.py" else
                          "missing" if name == "configward_benchmark.py" else "exact"
                          for name in self.payload})
        self.assertIsNone(report["actual_sha256"])
        self.assertEqual(set(opened), set(payload))
        self.assertNotIn("PRIVATE_EXTRA", json.dumps(report))
        path, digest = self.wheel(extras=(("unexpected.pth", b"PRIVATE_EXTRA"),))
        report = self.compare_wheel(path, digest)
        self.assertEqual(report["status"], "drift")
        self.assertEqual(report["expected_sha256"], report["actual_sha256"])
        self.assertEqual(report["extras"], ["unexpected.pth"])

    def test_wheel_refuses_ambiguous_or_unsafe_member_names(self):
        for name in ("configward.py", "CONFIGWARD.PY", "../private.py",
                     "/absolute.py", "data\\private.py", "a/../private.py"):
            with self.subTest(name=name), warnings.catch_warnings():
                warnings.simplefilter("ignore", UserWarning)
                # ZIP writers normalize Windows path separators. Construct a
                # portable fixture, then introduce the malformed raw name in
                # both ZIP headers without changing the filename length.
                stored_name = name.replace("\\", "/")
                path, digest = self.wheel(extras=((stored_name, b"fixture"),))
                if stored_name != name:
                    data = path.read_bytes()
                    self.assertEqual(data.count(stored_name.encode("ascii")), 2)
                    data = data.replace(stored_name.encode("ascii"), name.encode("ascii"))
                    path.write_bytes(data)
                    digest = hashlib.sha256(data).hexdigest()
                with self.assertRaises(check_engine.CheckError):
                    self.compare_wheel(path, digest)

    def test_wheel_refuses_links_bounds_and_incomplete_layout(self):
        link = zipfile.ZipInfo("configward_link.py")
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        path, digest = self.wheel(extras=((link, b"configward.py"),))
        with self.assertRaises(check_engine.CheckError):
            self.compare_wheel(path, digest)
        path, digest = self.wheel(metadata=False)
        with self.assertRaises(check_engine.CheckError):
            self.compare_wheel(path, digest)
        path, digest = self.wheel()
        for bound in ("MAX_WHEEL_BYTES", "MAX_WHEEL_ENTRIES"):
            with self.subTest(bound=bound), patch.object(check_engine, bound, 1):
                with self.assertRaises(check_engine.CheckError):
                    self.compare_wheel(path, digest)
        payload = dict(self.payload)
        payload["configward.py"] = b"x" * (check_engine.MAX_FILE_BYTES + 1)
        path, digest = self.wheel(payload=payload)
        with self.assertRaises(check_engine.CheckError):
            self.compare_wheel(path, digest)
        path.write_bytes(b"not a ZIP file")
        with self.assertRaises(check_engine.CheckError):
            self.compare_wheel(path, hashlib.sha256(path.read_bytes()).hexdigest())
        # A corrupt UTF-8 central-directory filename must not escape as a traceback.
        path, _ = self.wheel()
        corrupt = bytearray(path.read_bytes())
        central = corrupt.index(b"PK\x01\x02")
        corrupt[central + 9] |= 8  # UTF-8 filename flag (bit 11).
        corrupt[central + 46] = 255
        path.write_bytes(corrupt)
        with self.assertRaises(check_engine.CheckError):
            self.compare_wheel(path, hashlib.sha256(corrupt).hexdigest())

    def test_wheel_cli_requires_digest_and_exclusive_target(self):
        path, digest = self.wheel()
        args = ["--wheel", str(path), "--sha256", digest]
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(check_engine.main(args, source=self.source), 0)
        self.assertEqual(json.loads(output.getvalue())["status"], "exact")
        for bad in (["--wheel", str(path)], args + ["--site-packages", str(self.target)],
                    ["--site-packages", str(self.target), "--sha256", digest]):
            with self.subTest(bad=bad), contextlib.redirect_stderr(io.StringIO()), \
                 self.assertRaises(SystemExit) as exc:
                check_engine.main(bad, source=self.source)
            self.assertEqual(exc.exception.code, 2)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(check_engine.main(["--wheel", str(path), "--sha256", "0" * 64],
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
