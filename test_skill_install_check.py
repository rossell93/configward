"""Read-only installer verification against synthetic reviewed resources."""

import contextlib
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import install_skill


class SkillInstallCheckTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.project = self.root / "project"
        self.project.mkdir()
        self.source = self.root / "source"
        for name in install_skill.FILES:
            path = self.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes((name + "\nsynthetic content\n").encode("utf-8"))

    def install(self, client="codex"):
        report = install_skill.install(self.project, client, apply=True, source=self.source)
        return self.project / report["target"]

    def check(self, client="codex"):
        return install_skill.check_installation(self.project, client, source=self.source)

    def test_exact_copies_in_both_clients_no_write_or_network(self):
        for client in install_skill.CLIENTS:
            target = self.install(client)
            original_open = Path.open

            def read_only(path, mode="r", *args, **kwargs):
                self.assertEqual(mode, "rb")
                return original_open(path, mode, *args, **kwargs)

            with patch.object(Path, "open", read_only), \
                 patch.object(Path, "mkdir", side_effect=AssertionError("mkdir")), \
                 patch("subprocess.Popen", side_effect=AssertionError("process")), \
                 patch("socket.getaddrinfo", side_effect=AssertionError("DNS")):
                report = self.check(client)
            self.assertEqual(report["status"], "exact")
            self.assertEqual(report["target"], target.relative_to(self.project).as_posix())
            self.assertEqual(len(report["files"]), 5)
            for row in report["files"]:
                digest = hashlib.sha256((target / row["path"]).read_bytes()).hexdigest()
                self.assertEqual(row["status"], "exact")
                self.assertEqual(row["expected_sha256"], digest)
                self.assertEqual(row["actual_sha256"], digest)
            self.assertEqual(report["extras"], [])
            self.assertFalse(report["legacy_present"])

    def test_missing_installation_and_missing_directory(self):
        report = self.check()
        self.assertEqual(report["status"], "drift")
        self.assertEqual({row["status"] for row in report["files"]}, {"missing"})
        self.assertEqual(list(self.project.iterdir()), [])
        target = self.install()
        (target / "agents/openai.yaml").unlink()
        (target / "agents").rmdir()
        report = self.check()
        self.assertEqual(report["status"], "drift")
        self.assertEqual([row["path"] for row in report["files"] if row["status"] == "missing"],
                         ["agents/openai.yaml"])
        self.assertFalse((target / "agents").exists())

    def test_crlf_only_and_content_changes_distinguished(self):
        target = self.install()
        path = target / "SKILL.md"
        original = path.read_bytes()
        path.write_bytes(original.replace(b"\n", b"\r\n"))
        report = self.check()
        self.assertEqual(report["status"], "line-endings-only")
        row = next(row for row in report["files"] if row["path"] == "SKILL.md")
        self.assertEqual(row["status"], "line-endings-only")
        self.assertNotEqual(row["actual_sha256"], row["expected_sha256"])
        self.assertIn(b"\r\n", path.read_bytes())
        path.write_bytes(b"PRIVATE_MARKER\r\n")
        report = self.check()
        self.assertEqual(report["status"], "drift")
        self.assertEqual(report["files"][-1]["status"], "changed")
        self.assertNotIn("PRIVATE_MARKER", json.dumps(report))

    def test_legacy_and_extras_reported_without_reading_them(self):
        target = self.install()
        legacy = target.parent / install_skill.LEGACY_NAME
        legacy.mkdir()
        (legacy / "SKILL.md").write_bytes(b"legacy")
        (target / "other").mkdir()
        (target / "other/private.txt").write_bytes(b"PRIVATE_MARKER")
        (target / "references/additional.md").write_bytes(b"PRIVATE_MARKER")
        original_open = Path.open
        def expected_only(path, *args, **kwargs):
            self.assertNotIn("other", path.parts)
            self.assertNotIn(install_skill.LEGACY_NAME, path.parts)
            self.assertNotEqual(path.name, "additional.md")
            return original_open(path, *args, **kwargs)
        with patch.object(Path, "open", expected_only):
            report = self.check()
        self.assertEqual(report["status"], "drift")
        self.assertTrue(report["legacy_present"])
        self.assertEqual(report["extras"], ["other", "references/additional.md"])
        self.assertNotIn("PRIVATE_MARKER", json.dumps(report))
        self.assertTrue((target / "other/private.txt").exists())

    def test_invalid_resource_and_bounded_reads(self):
        target = self.install()
        path = target / "SKILL.md"
        for data in (b"", b"\xff", b"x" * (install_skill.MAX_FILE_BYTES + 1)):
            path.write_bytes(data)
            report = self.check()
            self.assertEqual(report["status"], "incomplete")
            self.assertEqual(report["files"][-1]["status"], "invalid")
            self.assertIsNone(report["files"][-1]["actual_sha256"])
        path.unlink()
        path.mkdir()
        self.assertEqual(self.check()["files"][-1]["status"], "invalid")

    def test_symlink_resource_and_directory_not_followed(self):
        target = self.install()
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "SKILL.md").write_bytes(b"PRIVATE_MARKER")
        path = target / "SKILL.md"
        path.unlink()
        try:
            path.symlink_to(outside / "SKILL.md")
        except (OSError, NotImplementedError):
            self.skipTest("Symlinks unavailable")
        original_open = Path.open
        def no_link(path, *args, **kwargs):
            self.assertFalse(path.is_symlink())
            return original_open(path, *args, **kwargs)
        with patch.object(Path, "open", no_link):
            report = self.check()
        self.assertEqual(report["status"], "incomplete")
        self.assertEqual(report["files"][-1]["status"], "invalid")
        (target / "agents/openai.yaml").unlink()
        (target / "agents").rmdir()
        try:
            (target / "agents").symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Directory symlinks unavailable")
        with self.assertRaises(install_skill.InstallError):
            self.check()

    def test_inventory_limit_fails_closed(self):
        target = self.install()
        for i in range(install_skill.MAX_DIRECTORY_ENTRIES + 1):
            (target / ("extra-%03d" % i)).touch()
        with self.assertRaises(install_skill.InstallError):
            self.check()

    def test_cli_statuses_and_mutual_exclusion(self):
        original = install_skill.check_installation
        args = ["--project", str(self.project), "--client", "codex", "--check"]
        with patch.object(install_skill, "check_installation",
                          side_effect=lambda project, client: original(project, client, source=self.source)):
            for expected, status in ((1, "drift"), (0, "exact"), (2, "incomplete")):
                if expected == 0:
                    target = self.install()
                elif expected == 2:
                    (target / "SKILL.md").write_bytes(b"\xff")
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    self.assertEqual(install_skill.main(args), expected)
                self.assertEqual(json.loads(output.getvalue())["status"], status)
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
            install_skill.main(args + ["--apply"])
        self.assertEqual(exc.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
