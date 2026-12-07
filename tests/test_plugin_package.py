import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from scripts import install_skill, package_plugin


def manifest():
    return {
        "$schema": "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json",
        "name": "configward",
        "version": "0.1.0",
        "extensions": {"com.openai": {"interface": {
            "displayName": "ConfigWard", "capabilities": [],
            "composerIcon": "./docs/logo.svg", "logo": "./docs/logo.svg",
        }}},
    }


class PluginPackageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.source = self.root / "source"
        self.source.mkdir()
        for name, data in install_skill._bundle(install_skill.SOURCE).items():
            path = self.source / "skills/configward" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data.replace(b"\r\n", b"\n"))
        (self.source / "docs").mkdir()
        (self.source / "docs/logo.svg").write_bytes(
            b'<svg xmlns="http://www.w3.org/2000/svg" width="160" height="160"/>\n')
        self.write_manifest(manifest())
        self.output = self.root / "configward.zip"

    def write_manifest(self, value):
        (self.source / "plugin.json").write_text(
            json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    def package(self, **kwargs):
        return package_plugin.package(self.output, root=self.source, **kwargs)

    def test_preview_has_no_writes_and_predicts_exact_archive(self):
        before = {p.relative_to(self.root).as_posix(): p.read_bytes()
                  for p in self.root.rglob("*") if p.is_file()}
        preview = self.package()
        self.assertEqual(preview["status"], "preview")
        self.assertFalse(self.output.exists())
        self.assertEqual(before, {p.relative_to(self.root).as_posix(): p.read_bytes()
                                  for p in self.root.rglob("*") if p.is_file()})
        actual = self.package(apply=True)
        self.assertEqual(actual["status"], "packaged")
        self.assertEqual(preview["files"], actual["files"])
        self.assertEqual(preview["sha256"], hashlib.sha256(self.output.read_bytes()).hexdigest())
        self.assertEqual(preview["bytes"], self.output.stat().st_size)

    def test_exact_whitelist_payload_references_and_zip_metadata(self):
        (self.source / "private.env").write_bytes(b"not part of the package")
        (self.source / "skills/configward/extra.txt").write_bytes(b"not selected")
        report = self.package(apply=True)
        expected = {"plugin.json", "docs/logo.svg",
                    *("skills/configward/" + name for name in install_skill.FILES)}
        with zipfile.ZipFile(self.output) as archive:
            self.assertEqual(archive.namelist(), sorted(expected))
            self.assertEqual(archive.comment, b"")
            self.assertEqual(len(archive.infolist()), 7)
            for entry in archive.infolist():
                self.assertEqual(entry.compress_type, zipfile.ZIP_STORED)
                self.assertEqual(entry.date_time, (1980, 1, 1, 0, 0, 0))
                self.assertEqual(entry.create_system, 3)
                self.assertEqual(entry.external_attr >> 16, stat.S_IFREG | 0o644)
                self.assertEqual(entry.extra, b"")
                self.assertEqual(entry.comment, b"")
                expected_bytes = (self.source / entry.filename).read_bytes().replace(b"\r\n", b"\n")
                self.assertEqual(archive.read(entry), expected_bytes)
            data = json.loads(archive.read("plugin.json"))
            interface = data["extensions"]["com.openai"]["interface"]
            for key in ("composerIcon", "logo"):
                self.assertIn(interface[key].removeprefix("./"), expected)
            for row in report["files"]:
                content = archive.read(row["path"])
                self.assertEqual(row["bytes"], len(content))
                self.assertEqual(row["sha256"], hashlib.sha256(content).hexdigest())

    def test_archive_ignores_mtime_output_name_and_crlf_checkout(self):
        self.package(apply=True)
        first = self.output.read_bytes()
        for path in self.source.rglob("*"):
            if path.is_file():
                path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
                os.utime(path, (1_000_000_000, 1_000_000_000))
        second = self.root / "second.zip"
        package_plugin.package(second, apply=True, root=self.source)
        self.assertEqual(second.read_bytes(), first)

    def test_normalization_preserves_lone_cr_and_unicode(self):
        path = self.source / "skills/configward/references/commands.md"
        path.write_bytes("one\r\ntwo\rthree\u2028four\n".encode("utf-8"))
        self.package(apply=True)
        with zipfile.ZipFile(self.output) as archive:
            self.assertEqual(archive.read("skills/configward/references/commands.md"),
                             "one\ntwo\rthree\u2028four\n".encode("utf-8"))

    def test_manifest_contract_rejects_bad_identity_or_broken_capabilities(self):
        candidates = []
        for key, value in (("name", "other"), ("version", None), ("$schema", "https://invalid.example/schema")):
            data = manifest()
            data[key] = value
            candidates.append(data)
        for key, value in (("logo", "../outside.svg"), ("composerIcon", "https://example.test/icon.svg"),
                           ("capabilities", ["mcp"])):
            data = manifest()
            data["extensions"]["com.openai"]["interface"][key] = value
            candidates.append(data)
        data = manifest()
        data["hooks"] = {"SessionStart": "outside.sh"}
        candidates.append(data)
        data = manifest()
        data["mcpServers"] = "./.mcp.json"
        candidates.append(data)
        for value in candidates:
            with self.subTest(value=value):
                self.write_manifest(value)
                with self.assertRaises(package_plugin.PackageError):
                    self.package(apply=True)
                self.assertFalse(self.output.exists())

    def test_optional_manifest_metadata_is_preserved(self):
        data = manifest()
        data["description"] = "Synthetic metadata."
        data["extensions"]["com.openai"]["interface"]["defaultPrompt"] = ["Use ConfigWard."]
        self.write_manifest(data)
        self.package(apply=True)
        with zipfile.ZipFile(self.output) as archive:
            self.assertEqual(json.loads(archive.read("plugin.json")), data)

    def test_malformed_or_duplicate_manifest_rejected(self):
        for value in (b'{', b'[]', b'{"name":"configward","name":"other"}',
                      b'{"number":NaN}'):
            with self.subTest(value=value):
                (self.source / "plugin.json").write_bytes(value)
                with self.assertRaises(package_plugin.PackageError):
                    self.package(apply=True)
                self.assertFalse(self.output.exists())

    def test_missing_empty_invalid_and_oversized_resources_fail_before_write(self):
        for relative in ("plugin.json", "docs/logo.svg", "skills/configward/SKILL.md"):
            path = self.source / relative
            original = path.read_bytes()
            for value in (None, b"", b"\xff", b"x" * (install_skill.MAX_FILE_BYTES + 1)):
                with self.subTest(relative=relative, value_type=type(value).__name__, size=len(value or b"")):
                    if value is None:
                        path.unlink()
                    else:
                        path.write_bytes(value)
                    with self.assertRaises(package_plugin.PackageError):
                        self.package(apply=True)
                    self.assertFalse(self.output.exists())
                    path.write_bytes(original)

    def test_existing_destination_file_or_directory_never_changed(self):
        for kind in ("file", "directory"):
            output = self.root / kind
            if kind == "file":
                output.write_bytes(b"keep")
            else:
                output.mkdir()
            for apply in (False, True):
                with self.subTest(kind=kind, apply=apply):
                    with self.assertRaises(package_plugin.PackageError):
                        package_plugin.package(output, apply=apply, root=self.source)
            if kind == "file":
                self.assertEqual(output.read_bytes(), b"keep")
            else:
                self.assertEqual(list(output.iterdir()), [])

    def test_missing_or_file_output_parent_is_refused(self):
        (self.root / "file-parent").write_bytes(b"keep")
        for name in ("missing", "file-parent"):
            with self.assertRaises(package_plugin.PackageError):
                package_plugin.package(self.root / name / "out.zip", apply=True, root=self.source)
        self.assertFalse((self.root / "missing").exists())
        self.assertEqual((self.root / "file-parent").read_bytes(), b"keep")

    def test_linked_sources_and_destinations_are_refused(self):
        probe = self.root / "link-probe"
        try:
            probe.symlink_to(self.source, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Directory symlinks unavailable")
        with self.assertRaises(package_plugin.PackageError):
            package_plugin.package(self.output, apply=True, root=probe)
        destination_parent = self.root / "destination-link"
        destination_parent.symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(package_plugin.PackageError):
            package_plugin.package(destination_parent / "out.zip", apply=True, root=self.source)
        self.output.symlink_to(self.root / "absent")
        with self.assertRaises(package_plugin.PackageError):
            self.package(apply=True)
        self.assertTrue(self.output.is_symlink())
        self.output.unlink()
        for relative in ("plugin.json", "docs/logo.svg", "skills/configward/SKILL.md"):
            path = self.source / relative
            saved = path.read_bytes()
            outside = self.root / "external-resource"
            outside.write_bytes(saved)
            path.unlink()
            path.symlink_to(outside)
            with self.assertRaises(package_plugin.PackageError):
                self.package(apply=True)
            path.unlink()
            path.write_bytes(saved)
        self.assertFalse(self.output.exists())

    def test_exclusive_create_race_keeps_other_file(self):
        original_open = Path.open
        def collide(path, mode="r", *args, **kwargs):
            if path == self.output and mode == "xb":
                path.write_bytes(b"created by another writer")
            return original_open(path, mode, *args, **kwargs)
        with patch.object(Path, "open", collide):
            with self.assertRaises(package_plugin.PackageError):
                self.package(apply=True)
        self.assertEqual(self.output.read_bytes(), b"created by another writer")

    def test_partial_write_failure_removes_only_created_artifact(self):
        marker = self.root / "keep.txt"
        marker.write_bytes(b"keep")
        original_open = Path.open
        class FailingWriter:
            def __init__(self, stream):
                self.stream = stream
            def __enter__(self):
                return self
            def __exit__(self, *exc):
                self.stream.close()
            def write(self, data):
                self.stream.write(data[:20])
                raise OSError("Synthetic partial write")
        def fail(path, mode="r", *args, **kwargs):
            stream = original_open(path, mode, *args, **kwargs)
            return FailingWriter(stream) if path == self.output and mode == "xb" else stream
        with patch.object(Path, "open", fail):
            with self.assertRaises(package_plugin.PackageError):
                self.package(apply=True)
        self.assertFalse(self.output.exists())
        self.assertEqual(marker.read_bytes(), b"keep")
        self.assertTrue(self.source.is_dir())

    def test_package_uses_no_external_process_or_network(self):
        with patch("subprocess.Popen", side_effect=AssertionError("Process launched")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("DNS requested")), \
             patch("socket.socket", side_effect=AssertionError("Network requested")):
            self.package(apply=True)

    def test_cli_preview_apply_and_conflict(self):
        for apply in (False, True):
            output = io.StringIO()
            with patch.object(package_plugin, "ROOT", self.source), contextlib.redirect_stdout(output):
                code = package_plugin.main(["--output", str(self.output), *(["--apply"] if apply else [])])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(output.getvalue())["status"], "packaged" if apply else "preview")
        error = io.StringIO()
        with patch.object(package_plugin, "ROOT", self.source), contextlib.redirect_stderr(error):
            self.assertEqual(package_plugin.main(["--output", str(self.output), "--apply"]), 2)
        self.assertIn("already exists", error.getvalue())

    def verify(self, path=None):
        return package_plugin.verify(self.output if path is None else path, root=self.source)

    def test_verify_exact_archive_read_only(self):
        built = self.package(apply=True)
        before = self.output.read_bytes()
        original_open = Path.open

        def read_only(path, mode="r", *args, **kwargs):
            self.assertEqual(mode, "rb")
            return original_open(path, mode, *args, **kwargs)

        with patch.object(Path, "open", read_only), \
             patch("zipfile.ZipFile.extractall", side_effect=AssertionError("extract")), \
             patch("zipfile.ZipFile.extract", side_effect=AssertionError("extract")), \
             patch("subprocess.Popen", side_effect=AssertionError("process")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("DNS")):
            report = self.verify()
        self.assertEqual(report["status"], "exact")
        self.assertEqual(report["actual_sha256"], built["sha256"])
        self.assertEqual(report["expected_sha256"], built["sha256"])
        self.assertEqual(report["actual_bytes"], len(before))
        self.assertEqual(report["expected_bytes"], len(before))
        self.assertEqual(self.output.read_bytes(), before)

    def test_verify_normalizes_source_crlf_and_detects_source_change(self):
        self.package(apply=True)
        path = self.source / "skills/configward/SKILL.md"
        original = path.read_bytes()
        path.write_bytes(original.replace(b"\n", b"\r\n"))
        self.assertEqual(self.verify()["status"], "exact")
        path.write_bytes(original + b"\nnew content\n")
        self.assertEqual(self.verify()["status"], "mismatch")

    def test_verify_rejects_modified_and_extra_archive_bytes(self):
        self.package(apply=True)
        original = self.output.read_bytes()
        for value in (b"", b"not a ZIP PRIVATE_MARKER", original + b"trailing bytes",
                      original[:-1], bytes([original[0] ^ 1]) + original[1:]):
            self.output.write_bytes(value)
            report = self.verify()
            self.assertEqual(report["status"], "mismatch")
            self.assertEqual(report["actual_sha256"], hashlib.sha256(value).hexdigest())
            self.assertNotIn("PRIVATE_MARKER", json.dumps(report))
            self.assertEqual(self.output.read_bytes(), value)
        self.output.write_bytes(original)
        outside = self.root.parent / (self.root.name + "-outside.txt")
        with zipfile.ZipFile(self.output, "a") as archive:
            archive.writestr("../" + outside.name, b"PRIVATE_MARKER")
        with patch("zipfile.ZipFile.read", side_effect=AssertionError("read untrusted ZIP")):
            self.assertEqual(self.verify()["status"], "mismatch")
        self.assertFalse(outside.exists())

    def test_verify_refuses_missing_directory_and_oversized_input(self):
        with self.assertRaises(package_plugin.PackageError):
            self.verify()
        self.output.mkdir()
        with self.assertRaises(package_plugin.PackageError):
            self.verify()
        self.output.rmdir()
        self.output.write_bytes(b"x" * (package_plugin.MAX_ARCHIVE_BYTES + 1))
        with self.assertRaises(package_plugin.PackageError):
            self.verify()
        self.assertEqual(self.output.stat().st_size, package_plugin.MAX_ARCHIVE_BYTES + 1)

    def test_verify_refuses_symlink_inputs(self):
        self.package(apply=True)
        linked = self.root / "linked.zip"
        try:
            linked.symlink_to(self.output)
        except (OSError, NotImplementedError):
            self.skipTest("File symlinks unavailable")
        with self.assertRaises(package_plugin.PackageError):
            self.verify(linked)
        directory = self.root / "linked-directory"
        try:
            directory.symlink_to(self.root, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Directory symlinks unavailable")
        with self.assertRaises(package_plugin.PackageError):
            self.verify(directory / self.output.name)

    def test_verify_cli_exit_codes_and_incompatible_arguments(self):
        args = ["--check", str(self.output)]
        with patch.object(package_plugin, "ROOT", self.source):
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(package_plugin.main(args), 2)
            self.package(apply=True)
            for code, status in ((0, "exact"), (1, "mismatch")):
                if code == 1:
                    self.output.write_bytes(b"changed")
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    self.assertEqual(package_plugin.main(args), code)
                self.assertEqual(json.loads(output.getvalue())["status"], status)
            for extra in (["--apply"], ["--output", str(self.output)]):
                with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
                    package_plugin.main(args + extra)
                self.assertEqual(exc.exception.code, 2)

    def test_real_cli_build_and_check_from_outside_checkout(self):
        """Use the real bundle and CLI, not an in-process mocked checkout."""
        script = Path(package_plugin.__file__).resolve()
        candidate = self.root / "real bundle.zip"

        def run(*args):
            return subprocess.run([sys.executable, "-B", str(script), *args],
                                  cwd=self.root, capture_output=True, text=True, timeout=15)

        built = run("--output", candidate.name, "--apply")
        self.assertEqual(built.returncode, 0, built.stderr)
        original = candidate.read_bytes()
        before = candidate.stat().st_mtime_ns
        digest = hashlib.sha256(original).hexdigest()
        self.assertEqual(json.loads(built.stdout)["sha256"], digest)
        checked = run("--check", candidate.name)
        self.assertEqual(checked.returncode, 0, checked.stderr)
        report = json.loads(checked.stdout)
        self.assertEqual(report["status"], "exact")
        self.assertEqual(report["expected_sha256"], digest)
        self.assertEqual(report["actual_sha256"], digest)
        self.assertEqual(candidate.read_bytes(), original)
        self.assertEqual(candidate.stat().st_mtime_ns, before)

        modified = original + b"unexpected trailing data"
        candidate.write_bytes(modified)
        checked = run("--check", candidate.name)
        self.assertEqual(checked.returncode, 1, checked.stderr)
        report = json.loads(checked.stdout)
        self.assertEqual(report["status"], "mismatch")
        self.assertEqual(report["expected_sha256"], digest)
        self.assertEqual(report["actual_sha256"], hashlib.sha256(modified).hexdigest())
        self.assertEqual(candidate.read_bytes(), modified)
        candidate.unlink()
        checked = run("--check", candidate.name)
        self.assertEqual(checked.returncode, 2, checked.stderr)
        self.assertFalse(candidate.exists())

    def test_script_import_from_outside_checkout(self):
        script = Path(package_plugin.__file__).resolve()
        result = subprocess.run([sys.executable, "-B", str(script), "--help"],
                                cwd=self.root, capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--output", result.stdout)


if __name__ == "__main__":
    unittest.main()
