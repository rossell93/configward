"""Read-only, version-aware ConfigWard skill update planning."""

import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import install_skill, plan_skill_update


class SkillUpdatePreviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.project = self.root / "project"
        self.project.mkdir()
        self.previous = self.root / "previous"
        self.next = self.root / "next"
        for source in (self.previous, self.next):
            for name in install_skill.FILES:
                path = source / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(("Synthetic reviewed " + name + "\n").encode("utf-8"))
        (self.next / "SKILL.md").write_bytes(b"New reviewed synthetic skill\n")
        report = install_skill.install(self.project, "codex", apply=True,
                                       source=self.previous)
        self.target = self.project / report["target"]

    def preview(self):
        return plan_skill_update.preview(
            self.project, "codex", previous_source=self.previous,
            next_source=self.next)

    def test_exact_old_copy_and_changed_candidate_ready(self):
        before = {name: (self.target / name).read_bytes()
                  for name in install_skill.FILES}
        result = self.preview()
        self.assertEqual(result["status"], "ready-for-review")
        self.assertEqual(result["installed_status"], "exact")
        self.assertEqual(result["target"], ".agents/skills/configward")
        self.assertNotEqual(result["previous_payload_sha256"],
                            result["next_payload_sha256"])
        self.assertEqual([x["path"] for x in result["files"] if x["status"] == "changed"],
                         ["SKILL.md"])
        self.assertEqual({name: (self.target / name).read_bytes()
                          for name in before}, before)
        self.assertEqual(set(self.project.iterdir()), {self.project / ".agents"})

    def test_unchanged_sources_are_not_an_upgrade(self):
        result = plan_skill_update.preview(
            self.project, "codex", previous_source=self.previous,
            next_source=self.previous)
        self.assertEqual(result["status"], "unchanged")
        self.assertEqual(result["previous_payload_sha256"],
                         result["next_payload_sha256"])
        self.assertEqual({x["status"] for x in result["files"]}, {"same"})

    def test_local_modifications_and_crlf_only_block(self):
        file = self.target / "SKILL.md"
        original = file.read_bytes()
        for changed, expected in ((b"PRIVATE_MARKER\n", "drift"),
                                  (original.replace(b"\n", b"\r\n"), "line-endings-only"),
                                  (b"\xff", "incomplete")):
            with self.subTest(expected=expected):
                file.write_bytes(changed)
                report = self.preview()
                self.assertEqual(report["status"], "blocked")
                self.assertEqual(report["installed_status"], expected)
                self.assertNotIn("PRIVATE_MARKER", json.dumps(report))
                self.assertEqual(file.read_bytes(), changed)
        file.write_bytes(original)
        self.assertEqual(self.preview()["status"], "ready-for-review")

    def test_missing_extra_or_legacy_entry_blocks(self):
        extra = self.target / "references/private.md"
        extra.write_bytes(b"PRIVATE_MARKER")
        result = self.preview()
        self.assertEqual(result["status"], "blocked")
        self.assertIn("references/private.md", result["extras"])
        self.assertNotIn("PRIVATE_MARKER", json.dumps(result))
        extra.unlink()
        (self.target / "agents/openai.yaml").unlink()
        self.assertEqual(self.preview()["status"], "blocked")
        legacy = self.target.parent / "configward-development"
        legacy.mkdir()
        result = self.preview()
        self.assertTrue(result["legacy_present"])
        self.assertEqual(result["status"], "blocked")

    def test_invalid_candidate_rejected_before_installation(self):
        missing = self.next / "SKILL.md"
        missing.unlink()
        before = list(self.project.rglob("*"))
        with self.assertRaises((ValueError, OSError)):
            self.preview()
        self.assertEqual(before, list(self.project.rglob("*")))

    def test_linked_installed_resource_is_not_opened(self):
        link = self.target / "SKILL.md"
        link.unlink()
        external = self.root / "external"
        external.write_bytes(b"PRIVATE_MARKER")
        try:
            link.symlink_to(external)
        except (OSError, NotImplementedError):
            self.skipTest("Links unavailable")
        result = self.preview()
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["installed_status"], "incomplete")
        self.assertNotIn("PRIVATE_MARKER", json.dumps(result))
        self.assertEqual(external.read_bytes(), b"PRIVATE_MARKER")

    def test_both_supported_clients_and_invalid_client(self):
        install_skill.install(self.project, "claude", apply=True,
                              source=self.previous)
        report = plan_skill_update.preview(
            self.project, "claude", previous_source=self.previous,
            next_source=self.next)
        self.assertEqual(report["target"], ".claude/skills/configward")
        self.assertEqual(report["status"], "ready-for-review")
        with self.assertRaises(plan_skill_update.PreviewError):
            plan_skill_update.preview(self.project, "other",
                                      previous_source=self.previous,
                                      next_source=self.next)

    def test_cli_status_codes_and_no_external_execution(self):
        args = ["--project", str(self.project), "--client", "codex",
                "--previous-source", str(self.previous),
                "--next-source", str(self.next)]

        def invoke():
            output, error = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(error):
                code = plan_skill_update.main(args)
            return code, output.getvalue(), error.getvalue()

        with patch("socket.getaddrinfo", side_effect=AssertionError("network")), \
             patch("subprocess.Popen", side_effect=AssertionError("process")), \
             patch.object(Path, "mkdir", side_effect=AssertionError("write")):
            code, out, err = invoke()
            self.assertEqual((code, err), (0, ""))
            self.assertEqual(json.loads(out)["status"], "ready-for-review")
            (self.target / "SKILL.md").write_bytes(b"local edit")
            code, out, err = invoke()
            self.assertEqual((code, err), (1, ""))
            self.assertEqual(json.loads(out)["status"], "blocked")


if __name__ == "__main__":
    unittest.main()
