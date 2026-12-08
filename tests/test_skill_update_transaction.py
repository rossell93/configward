"""Opt-in skill updates must preserve prior copies and permit safe rollback."""

import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import install_skill, update_skill


class SkillUpdateTransactionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.project = self.root / "project"
        self.project.mkdir()
        self.old = self.root / "old-reviewed"
        self.new = self.root / "new-reviewed"
        for source in (self.old, self.new):
            for name in install_skill.FILES:
                path = source / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(("Synthetic reviewed " + name + "\n").encode())
        (self.new / "SKILL.md").write_bytes(b"Updated synthetic reviewed skill\n")
        install_skill.install(self.project, "codex", source=self.old, apply=True)
        self.target = self.project / ".agents/skills/configward"
        self.name = "review-2026-12-08"
        self.backup = self.project / update_skill.BACKUPS / self.name
        self.options = dict(previous_source=self.old, next_source=self.new)

    def update_preview(self):
        return update_skill.preview_apply(
            self.project, "codex", self.name, **self.options)

    def apply(self, approval=None):
        if approval is None:
            approval = self.update_preview()["approval_sha256"]
        return update_skill.apply(self.project, "codex", self.name,
                                  approve=approval, **self.options)

    def rollback_preview(self):
        return update_skill.preview_rollback(
            self.project, "codex", self.name, **self.options)

    def rollback(self, approval=None):
        if approval is None:
            approval = self.rollback_preview()["approval_sha256"]
        return update_skill.rollback(self.project, "codex", self.name,
                                     approve=approval, **self.options)

    def snapshot(self):
        return {name: (self.target / name).read_bytes()
                for name in install_skill.FILES}

    def test_preview_requires_explicit_approval_and_never_writes(self):
        before = self.snapshot()
        with patch("subprocess.Popen", side_effect=AssertionError("process")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("network")), \
             patch.object(Path, "mkdir", side_effect=AssertionError("write")):
            report = self.update_preview()
        self.assertEqual(report["status"], "ready-for-review")
        self.assertEqual(report["operation"], "apply")
        self.assertEqual(len(report["approval_sha256"]), 64)
        self.assertFalse(self.backup.exists())
        self.assertEqual(before, self.snapshot())
        with self.assertRaises(update_skill.UpdateError):
            self.apply("0" * 64)
        self.assertEqual(before, self.snapshot())
        self.assertFalse(self.backup.exists())

    def test_backup_apply_rollback_keeps_both_revisions(self):
        original = self.snapshot()
        before = self.update_preview()
        applied = self.apply(before["approval_sha256"])
        self.assertEqual(applied["state"], "applied")
        self.assertEqual(self.snapshot()["SKILL.md"], b"Updated synthetic reviewed skill\n")
        self.assertEqual(
            {name: (self.backup / "previous" / name).read_bytes()
             for name in original}, original)
        self.assertEqual(json.loads((self.backup / "record.json").read_text())["state"],
                         "applied")
        self.assertEqual((self.backup / ".gitignore").read_bytes(), b"*\n")
        self.assertFalse((self.backup / "staged").exists())
        preview = self.rollback_preview()
        self.assertEqual(preview["status"], "ready-for-review")
        self.assertNotEqual(before["approval_sha256"], preview["approval_sha256"])
        self.assertEqual(self.rollback(preview["approval_sha256"])["state"], "rolled-back")
        self.assertEqual(self.snapshot(), original)
        self.assertEqual((self.backup / "candidate/SKILL.md").read_bytes(),
                         b"Updated synthetic reviewed skill\n")
        self.assertEqual(json.loads((self.backup / "record.json").read_text())["state"],
                         "rolled-back")
        with self.assertRaises(update_skill.UpdateError):
            self.rollback_preview()
        self.assertEqual(self.snapshot(), original)

    def test_stale_review_or_changed_installed_copy_refused(self):
        preview = self.update_preview()
        file = self.target / "SKILL.md"
        file.write_bytes(b"PRIVATE_USER_EDIT\n")
        self.assertEqual(self.update_preview()["status"], "blocked")
        with self.assertRaises(update_skill.UpdateError):
            self.apply(preview["approval_sha256"])
        self.assertEqual(file.read_bytes(), b"PRIVATE_USER_EDIT\n")
        self.assertFalse(self.backup.exists())

    def test_existing_backup_extra_and_legacy_refuse_update(self):
        extra = self.target / "references/custom.md"
        extra.write_bytes(b"local customization\n")
        self.assertEqual(self.update_preview()["status"], "blocked")
        extra.unlink()
        (self.target.parent / "configward-development").mkdir()
        self.assertEqual(self.update_preview()["status"], "blocked")
        (self.target.parent / "configward-development").rmdir()
        self.backup.parent.mkdir()
        self.backup.mkdir()
        report = self.update_preview()
        self.assertEqual(report["status"], "blocked")
        self.assertIsNone(report["approval_sha256"])
        with self.assertRaises(update_skill.UpdateError):
            self.apply()
        self.assertTrue(self.backup.is_dir())

    def test_backup_paths_and_source_paths_refused(self):
        for name in ("..", "../outside", ".hidden", "bad/name", ""):
            with self.subTest(name=name), self.assertRaises(update_skill.UpdateError):
                update_skill.preview_apply(self.project, "codex", name, **self.options)
        options = dict(previous_source=self.target, next_source=self.new)
        with self.assertRaises(update_skill.UpdateError):
            update_skill.preview_apply(self.project, "codex", self.name, **options)
        backups = self.project / update_skill.BACKUPS
        outside = self.root / "outside"
        outside.mkdir()
        try:
            backups.symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Symlinks unavailable")
        with self.assertRaises(ValueError):
            self.update_preview()
        self.assertEqual(list(outside.iterdir()), [])

    def test_modified_backup_or_new_installed_skill_blocks_rollback(self):
        self.apply()
        old_file = self.backup / "previous/SKILL.md"
        original = old_file.read_bytes()
        old_file.write_bytes(b"corrupted old copy")
        self.assertEqual(self.rollback_preview()["status"], "blocked")
        with self.assertRaises(update_skill.UpdateError):
            self.rollback("0" * 64)
        old_file.write_bytes(original)
        self.assertEqual(self.rollback_preview()["status"], "ready-for-review")
        installed = self.target / "SKILL.md"
        installed.write_bytes(b"PRIVATE_USER_EDIT")
        self.assertEqual(self.rollback_preview()["status"], "blocked")
        self.assertEqual(installed.read_bytes(), b"PRIVATE_USER_EDIT")

    def test_manifest_corruption_or_duplicate_fields_refused(self):
        self.apply()
        record = self.backup / "record.json"
        original = record.read_bytes()
        for bad in (b"{}", b'{"client":"codex","client":"codex"}', b"\xff"):
            with self.subTest(data=bad[:25]):
                record.write_bytes(bad)
                with self.assertRaises(update_skill.UpdateError):
                    self.rollback_preview()
        record.write_bytes(original)
        self.assertEqual(self.rollback_preview()["status"], "ready-for-review")

    def test_failed_stage_write_preserves_installed_skill(self):
        original = self.snapshot()
        open_file = Path.open

        def fail_entry_point(path, mode="r", *args, **kwargs):
            if mode == "xb" and path.name == "SKILL.md" and "staged" in path.parts:
                raise OSError("synthetic staged write failure")
            return open_file(path, mode, *args, **kwargs)

        with patch.object(Path, "open", fail_entry_point):
            with self.assertRaises(update_skill.UpdateError):
                self.apply()
        self.assertEqual(self.snapshot(), original)
        self.assertTrue((self.backup / "staged").is_dir())
        self.assertFalse((self.backup / "previous").exists())

    def test_failed_activation_renaming_staged_restores_old(self):
        original = self.snapshot()
        rename = Path.rename

        def fail_new(path, target):
            if path.name == "staged":
                raise OSError("synthetic activation failure")
            return rename(path, target)

        with patch.object(Path, "rename", fail_new):
            with self.assertRaises(update_skill.UpdateError):
                self.apply()
        self.assertEqual(self.snapshot(), original)
        self.assertFalse((self.backup / "previous").exists())
        self.assertTrue((self.backup / "staged").exists())

    def test_failed_rollback_restores_new_installed_skill(self):
        self.apply()
        candidate = self.snapshot()
        rename = Path.rename

        def fail_restore(path, target):
            if path.name == "previous":
                raise OSError("synthetic rollback failure")
            return rename(path, target)

        with patch.object(Path, "rename", fail_restore):
            with self.assertRaises(update_skill.UpdateError):
                self.rollback()
        self.assertEqual(self.snapshot(), candidate)
        self.assertTrue((self.backup / "previous").exists())
        self.assertFalse((self.backup / "candidate").exists())
        self.assertEqual(self.rollback_preview()["status"], "ready-for-review")

    def test_other_project_settings_and_skills_not_touched(self):
        sibling = self.project / ".agents/skills/another"
        sibling.mkdir()
        (sibling / "SKILL.md").write_bytes(b"another skill")
        config = self.project / ".agents/settings.toml"
        config.write_bytes(b"test = true")
        with patch("subprocess.Popen", side_effect=AssertionError("process")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("network")):
            self.apply()
            self.rollback()
        self.assertEqual((sibling / "SKILL.md").read_bytes(), b"another skill")
        self.assertEqual(config.read_bytes(), b"test = true")

    def test_claude_client_round_trip(self):
        install_skill.install(self.project, "claude", source=self.old, apply=True)
        candidate = update_skill.preview_apply(
            self.project, "claude", "claude-review", **self.options)
        self.assertEqual(candidate["status"], "ready-for-review")
        update_skill.apply(self.project, "claude", "claude-review",
                           approve=candidate["approval_sha256"], **self.options)
        roll = update_skill.preview_rollback(
            self.project, "claude", "claude-review", **self.options)
        self.assertEqual(roll["status"], "ready-for-review")
        update_skill.rollback(self.project, "claude", "claude-review",
                              approve=roll["approval_sha256"], **self.options)

    def test_cli_preview_apply_rollback_with_explicit_digests(self):
        base = ["--project", str(self.project), "--client", "codex",
                "--backup-name", self.name,
                "--previous-source", str(self.old), "--next-source", str(self.new)]

        def call(action, approval=None):
            stdout, stderr = io.StringIO(), io.StringIO()
            args = [action, *base] + (["--approve", approval] if approval else [])
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                code = update_skill.main(args)
            return code, json.loads(stdout.getvalue()) if stdout.getvalue() else None, stderr.getvalue()

        code, result, error = call("preview")
        self.assertEqual((code, error), (0, ""))
        self.assertEqual(call("apply", result["approval_sha256"])[0], 0)
        code, back, error = call("rollback-preview")
        self.assertEqual((code, error), (0, ""))
        self.assertEqual(call("rollback", back["approval_sha256"])[0], 0)
        self.assertEqual(call("preview")[0], 1)


if __name__ == "__main__":
    unittest.main()
