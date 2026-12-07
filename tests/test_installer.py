"""Regression tests for the standalone cross-platform CLI installer."""

import contextlib
import hashlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from scripts import install


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "install.py"


class InstallerTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.dest = self.root / "environment with spaces"
        self.wheel = self.root / "rossellforge_configward-0.4.0-py3-none-any.whl"

    def make_wheel(self, *, project="rossellforge-configward", version="0.4.0"):
        info = "rossellforge_configward-0.4.0.dist-info/"
        with zipfile.ZipFile(self.wheel, "w") as archive:
            archive.writestr(info + "METADATA",
                             f"Metadata-Version: 2.1\nName: {project}\nVersion: {version}\n")
            archive.writestr(info + "WHEEL",
                             "Wheel-Version: 1.0\nGenerator: fixture\n"
                             "Root-Is-Purelib: true\nTag: py3-none-any\n")
            archive.writestr(info + "RECORD", "")
        return hashlib.sha256(self.wheel.read_bytes()).hexdigest()

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, "-I", str(SCRIPT), *map(str, args)], cwd=self.root,
            capture_output=True, text=True, timeout=15,
        )

    def test_default_preview_uses_script_checkout_from_another_working_directory(self):
        unrelated = self.root / "pyproject.toml"
        unrelated.write_text("not toml!", encoding="utf-8")
        result = self.cli("--dry-run")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(str(self.root / ".venv"), result.stdout)
        self.assertEqual(list(self.root.iterdir()), [unrelated])

    def test_wheel_preview_validates_bytes_and_leaves_destination_absent(self):
        digest = self.make_wheel()
        result = self.cli("--dry-run", "--dest", self.dest, "--wheel", self.wheel,
                          "--sha256", digest)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(str(self.dest), result.stdout)
        self.assertEqual(list(self.root.iterdir()), [self.wheel])
        with self.wheel.open("ab") as stream:
            stream.write(b"changed")
        result = self.cli("--wheel", self.wheel, "--sha256", digest, "--dest", self.dest)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertFalse(os.path.lexists(self.dest))

    def test_incomplete_or_unrelated_wheel_is_refused_before_creating_destination(self):
        def rejected():
            result = self.cli("--dry-run", "--wheel", self.wheel, "--dest", self.dest)
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertFalse(os.path.lexists(self.dest))

        rejected()  # Missing file.
        self.wheel.write_bytes(b"unreadable wheel")
        rejected()
        self.make_wheel(project="unrelated-project")
        rejected()
        self.make_wheel(version="1.0.0")
        rejected()

    def test_digest_requires_wheel_and_complete_hex_fingerprint(self):
        self.make_wheel()
        for args in (("--sha256", "0" * 64),
                     ("--wheel", self.wheel, "--sha256", "xyz")):
            with self.subTest(args=args):
                self.assertEqual(self.cli("--dry-run", "--dest", self.dest, *args).returncode, 2)
                self.assertFalse(self.dest.exists())

    def test_existing_destinations_are_preserved(self):
        empty = self.root / "empty"
        empty.mkdir()
        occupied = self.root / "occupied"
        occupied.mkdir()
        marker = occupied / "user-data.txt"
        marker.write_bytes(b"keep")
        file = self.root / "existing-file"
        file.write_bytes(b"keep")
        for dest in (empty, occupied, file):
            with self.subTest(dest=dest):
                self.assertEqual(self.cli("--dest", dest).returncode, 2)
        self.assertEqual(list(empty.iterdir()), [])
        self.assertEqual(list(occupied.iterdir()), [marker])
        self.assertEqual(marker.read_bytes(), b"keep")
        self.assertEqual(file.read_bytes(), b"keep")

    def test_destination_symlink_is_preserved_including_dangling_link(self):
        outside = self.root / "outside"
        outside.mkdir()
        missing = self.root / "missing"
        for target in (outside, missing):
            with self.subTest(target=target):
                try:
                    self.dest.symlink_to(target, target_is_directory=True)
                except (NotImplementedError, OSError):
                    self.skipTest("Directory symlinks unavailable")
                self.assertEqual(self.cli("--dest", self.dest).returncode, 2)
                self.assertTrue(self.dest.is_symlink())
                self.dest.unlink()
        self.assertFalse(missing.exists())
        self.assertEqual(list(outside.iterdir()), [])

    def test_missing_parent_is_preserved(self):
        parent = self.root / "absent"
        self.assertEqual(self.cli("--dest", parent / ".venv").returncode, 2)
        self.assertFalse(parent.exists())

    def test_another_installer_reserving_the_destination_wins(self):
        mkdir = os.mkdir
        marker = self.dest / "owner"

        def reserve_first(path, *args, **kwargs):
            if Path(path) == self.dest and not self.dest.exists():
                mkdir(path)
                marker.write_bytes(b"first installer")
            return mkdir(path, *args, **kwargs)

        with patch.object(os, "mkdir", side_effect=reserve_first):
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(install.main(["--dest", str(self.dest)]), 2)
        self.assertEqual(list(self.dest.iterdir()), [marker])
        self.assertEqual(marker.read_bytes(), b"first installer")

    def test_pip_receives_checked_wheel_even_if_original_changes_after_validation(self):
        digest = self.make_wheel()
        pip_calls = []

        def inspect(*argv, cwd, env, capture=False):
            if "venv" in argv:
                self.wheel.write_bytes(b"selected file changed")
                return
            self.assertIn("pip", argv)
            self.assertIn("--no-index", argv)
            self.assertIn("--no-deps", argv)
            self.assertNotIn("PIP_TARGET", env)
            self.assertEqual(env.get("PIP_CONFIG_FILE"), os.devnull)
            artifact = Path(argv[-1])
            self.assertNotEqual(artifact, self.wheel)
            self.assertEqual(hashlib.sha256(artifact.read_bytes()).hexdigest(), digest)
            pip_calls.append(artifact)
            raise subprocess.CalledProcessError(1, ["mock pip"])

        redirects = {"PIP_TARGET": str(self.root / "unintended"), "PIP_CONFIG_FILE": "custom-pip.ini"}
        with patch.dict(os.environ, redirects), patch.object(install, "_run", side_effect=inspect):
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                result = install.main(["--dest", str(self.dest), "--wheel", str(self.wheel),
                                       "--sha256", digest])
        self.assertEqual(result, 2)
        self.assertEqual(len(pip_calls), 1)
        self.assertFalse(pip_calls[0].exists())
        self.assertFalse(self.dest.exists())

    def test_failed_subprocess_cleans_partial_environment_and_permits_retry(self):
        self.make_wheel()
        args = ["--wheel", str(self.wheel), "--dest", str(self.dest)]
        marker = self.root / "unrelated"
        marker.write_bytes(b"keep")

        def fail(*args, **kwargs):
            self.assertTrue(self.dest.is_dir())
            (self.dest / "unfinished").write_bytes(b"partial")
            raise subprocess.CalledProcessError(1, ["installation-subprocess"])

        for attempt in range(2):
            with self.subTest(attempt=attempt), patch.object(install, "_run", side_effect=fail) as run:
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(install.main(args), 2)
                run.assert_called_once()
                self.assertFalse(self.dest.exists())
                self.assertEqual(marker.read_bytes(), b"keep")


if __name__ == "__main__":
    unittest.main()
