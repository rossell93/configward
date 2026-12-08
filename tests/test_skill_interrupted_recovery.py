"""Detect and explicitly restore a skill after an interrupted directory swap."""

import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import install_skill, recover_skill, update_skill


class InterruptedSkillRecoveryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.project = self.root / "project"
        self.project.mkdir()
        self.old = self.root / "reviewed-old"
        self.new = self.root / "reviewed-new"
        for source in (self.old, self.new):
            for name in install_skill.FILES:
                path = source / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(("Synthetic source: " + name + "\n").encode())
        (self.new / "SKILL.md").write_bytes(b"New synthetic skill\n")
        install_skill.install(self.project, "codex", source=self.old, apply=True)
        self.options = dict(previous_source=self.old, next_source=self.new)

    def target(self, client):
        return self.project / install_skill.CLIENTS[client] / "skills/configward"

    def backup(self, name):
        return self.project / ".configward-skill-backups" / name

    def interrupt(self, client="codex", name="first"):
        before = update_skill.preview_apply(
            self.project, client, name, **self.options)
        self.assertEqual(before["status"], "ready-for-review")
        update_skill.apply(self.project, client, name,
                           approve=before["approval_sha256"], **self.options)
        backup = self.backup(name)
        self.target(client).rename(backup / "staged")
        record = backup / "record.json"
        value = json.loads(record.read_text(encoding="utf-8"))
        self.assertEqual(value["state"], "applied")
        value["state"] = "prepared"
        record.write_text(json.dumps(value), encoding="utf-8")
        self.assertFalse(self.target(client).exists())
        return backup

    def inspect(self, client="codex", name="first"):
        return recover_skill.inspect(
            self.project, client, name, **self.options)

    def restore(self, digest, client="codex", name="first"):
        return recover_skill.restore(
            self.project, client, name, approve=digest, **self.options)

    def test_missing_target_can_be_restored_with_explicit_approval(self):
        backup = self.interrupt()
        report = self.inspect()
        self.assertEqual(report["status"], "restore-available")
        self.assertEqual(report["transaction_state"], "prepared")
        self.assertEqual(report["installed"], "missing")
        self.assertEqual(report["previous"], "exact")
        self.assertEqual(report["staged"], "exact")
        self.assertEqual(len(report["approval_sha256"]), 64)
        with self.assertRaises(recover_skill.RecoveryError):
            self.restore("0" * 64)
        self.assertFalse(self.target("codex").exists())
        restored = self.restore(report["approval_sha256"])
        self.assertEqual(restored["status"], "restored")
        self.assertEqual((self.target("codex") / "SKILL.md").read_bytes(),
                         (self.old / "SKILL.md").read_bytes())
        self.assertEqual((backup / "staged/SKILL.md").read_bytes(),
                         (self.new / "SKILL.md").read_bytes())
        self.assertEqual(json.loads((backup / "record.json").read_text())["state"],
                         "recovered")
        self.assertEqual(self.inspect()["status"], "restored")
        with self.assertRaises(recover_skill.RecoveryError):
            self.restore(report["approval_sha256"])

    def test_changed_transaction_after_inspection_refuses_old_approval(self):
        backup = self.interrupt()
        report = self.inspect()
        original_inspect = recover_skill.inspect

        def inspect_then_change(*args, **kwargs):
            result = original_inspect(*args, **kwargs)
            data = b"Different reviewed skill\n"
            (self.old / "SKILL.md").write_bytes(data)
            (backup / "previous/SKILL.md").write_bytes(data)
            record_path = backup / "record.json"
            record = json.loads(record_path.read_text(encoding="utf-8"))
            bundle = recover_skill.INSTALLER["_bundle"](self.old)
            record["previous_payload_sha256"] = recover_skill.PLANNER["_fingerprint"](bundle)
            record_path.write_text(json.dumps(record), encoding="utf-8")
            return result

        with patch.object(recover_skill, "inspect", side_effect=inspect_then_change):
            with self.assertRaises(recover_skill.RecoveryError):
                self.restore(report["approval_sha256"])
        self.assertFalse(self.target("codex").exists())
        self.assertEqual((backup / "previous/SKILL.md").read_bytes(),
                         b"Different reviewed skill\n")
        self.assertEqual(self.inspect()["status"], "restore-available")
        self.assertNotEqual(self.inspect()["approval_sha256"], report["approval_sha256"])

    def test_changed_staged_copy_after_inspection_refuses_restore(self):
        backup = self.interrupt()
        report = self.inspect()
        original_inspect = recover_skill.inspect

        def inspect_then_change(*args, **kwargs):
            result = original_inspect(*args, **kwargs)
            (backup / "staged/SKILL.md").write_bytes(b"Changed after inspection\n")
            return result

        with patch.object(recover_skill, "inspect", side_effect=inspect_then_change):
            with self.assertRaises(recover_skill.RecoveryError):
                self.restore(report["approval_sha256"])
        self.assertFalse(self.target("codex").exists())
        self.assertEqual((backup / "previous/SKILL.md").read_bytes(),
                         (self.old / "SKILL.md").read_bytes())
        self.assertEqual(self.inspect()["status"], "manual-review")

    def test_inspection_is_read_only_without_process_or_network(self):
        self.interrupt()
        before = (self.backup("first") / "record.json").read_bytes()
        with patch("subprocess.Popen", side_effect=AssertionError("process")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("network")), \
             patch.object(Path, "rename", side_effect=AssertionError("write")), \
             patch.object(Path, "mkdir", side_effect=AssertionError("write")):
            report = self.inspect()
        self.assertEqual(report["status"], "restore-available")
        self.assertEqual((self.backup("first") / "record.json").read_bytes(), before)

    def test_no_recovery_when_already_applied_or_rolled_back(self):
        p = update_skill.preview_apply(self.project, "codex", "one", **self.options)
        update_skill.apply(self.project, "codex", "one",
                           approve=p["approval_sha256"], **self.options)
        self.assertEqual(self.inspect(name="one")["status"], "applied")
        rollback = update_skill.preview_rollback(
            self.project, "codex", "one", **self.options)
        update_skill.rollback(self.project, "codex", "one",
                              approve=rollback["approval_sha256"], **self.options)
        self.assertEqual(self.inspect(name="one")["status"], "rolled-back")
        self.assertIsNone(self.inspect(name="one")["approval_sha256"])

    def test_changed_backup_or_staged_copy_refuses_restoration(self):
        backup = self.interrupt()
        old = backup / "previous/SKILL.md"
        original = old.read_bytes()
        old.write_bytes(b"changed by another process")
        self.assertEqual(self.inspect()["status"], "manual-review")
        with self.assertRaises(recover_skill.RecoveryError):
            self.restore("0" * 64)
        old.write_bytes(original)
        staged = backup / "staged/SKILL.md"
        staged.write_bytes(b"PRIVATE_USER_EDIT\n")
        report = self.inspect()
        self.assertEqual(report["status"], "manual-review")
        self.assertNotIn("PRIVATE_USER_EDIT", json.dumps(report))
        self.assertFalse(self.target("codex").exists())

    def test_conflicting_target_never_overwritten(self):
        self.interrupt()
        target = self.target("codex")
        target.mkdir()
        user_file = target / "SKILL.md"
        user_file.write_bytes(b"PRIVATE_USER_EDIT\n")
        self.assertEqual(self.inspect()["status"], "manual-review")
        with self.assertRaises(recover_skill.RecoveryError):
            self.restore("0" * 64)
        self.assertEqual(user_file.read_bytes(), b"PRIVATE_USER_EDIT\n")

    def test_orphan_record_next_requires_manual_review(self):
        backup = self.interrupt()
        (backup / "record.next.json").write_bytes(b"PRIVATE_USER_EDIT")
        result = self.inspect()
        self.assertEqual(result["status"], "manual-review")
        self.assertIsNone(result["approval_sha256"])

    def test_different_reviewed_sources_and_invalid_record_rejected(self):
        backup = self.interrupt()
        other = self.root / "altered-new"
        for name in install_skill.FILES:
            path = other / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes((self.new / name).read_bytes())
        (other / "SKILL.md").write_bytes(b"different\n")
        with self.assertRaises(recover_skill.RecoveryError):
            recover_skill.inspect(self.project, "codex", "first",
                                  previous_source=self.old, next_source=other)
        record = backup / "record.json"
        original = record.read_bytes()
        for bad in (b"{}", b'{"state":"prepared","state":"applied"}', b"\xff"):
            record.write_bytes(bad)
            with self.subTest(bad=bad[:25]), self.assertRaises(ValueError):
                self.inspect()
        record.write_bytes(original)
        self.assertEqual(self.inspect()["status"], "restore-available")

    def test_interrupted_record_update_keeps_old_skill_at_live_path(self):
        self.interrupt()
        real_writer = update_skill._write_record
        # The recovery module loads the updater separately; patch its binding.
        def fail_record(path, value, *, first=False):
            if value.get("state") == "recovered":
                raise OSError("synthetic filesystem error")
            return real_writer(path, value, first=first)
        with patch.dict(recover_skill.UPDATER, {"_write_record": fail_record}):
            with self.assertRaises(recover_skill.RecoveryError):
                self.restore(self.inspect()["approval_sha256"])
        self.assertEqual((self.target("codex") / "SKILL.md").read_bytes(),
                         (self.old / "SKILL.md").read_bytes())
        self.assertEqual(self.inspect()["status"], "previous-live-manual-review")

    def test_claude_client_recovery(self):
        install_skill.install(self.project, "claude", source=self.old, apply=True)
        self.interrupt("claude", "claude-one")
        report = self.inspect("claude", "claude-one")
        self.assertEqual(report["status"], "restore-available")
        self.assertEqual(self.restore(report["approval_sha256"], "claude", "claude-one")["status"],
                         "restored")
        self.assertEqual((self.target("claude") / "SKILL.md").read_bytes(),
                         (self.old / "SKILL.md").read_bytes())

    def test_cli_inspect_and_restore(self):
        self.interrupt()
        args = ["--project", str(self.project), "--client", "codex",
                "--backup-name", "first", "--previous-source", str(self.old),
                "--next-source", str(self.new)]

        def invoke(command, digest=None):
            stdout, stderr = io.StringIO(), io.StringIO()
            argv = [command, *args] + (["--approve", digest] if digest else [])
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                code = recover_skill.main(argv)
            return code, json.loads(stdout.getvalue()) if stdout.getvalue() else None, stderr.getvalue()

        code, report, err = invoke("inspect")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(report["status"], "restore-available")
        code, restored, err = invoke("restore", report["approval_sha256"])
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(restored["status"], "restored")


if __name__ == "__main__":
    unittest.main()
