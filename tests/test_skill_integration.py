import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import install_skill


class SkillIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.project = self.root / "project"
        self.project.mkdir()

    def test_preview_has_no_filesystem_side_effects(self):
        report = install_skill.install(self.project, "codex")
        self.assertEqual(report["mode"], "preview")
        self.assertEqual(report["target"], ".agents/skills/configward")
        self.assertEqual(list(self.project.iterdir()), [])
        self.assertEqual({row["path"] for row in report["files"]}, set(install_skill.FILES))

    def test_both_client_locations_and_exact_resource_copies(self):
        for client, parent in install_skill.CLIENTS.items():
            with self.subTest(client=client):
                report = install_skill.install(self.project, client, apply=True)
                target = self.project / parent / "skills" / install_skill.NAME
                self.assertEqual(report["mode"], "installed")
                self.assertEqual(report["target"], target.relative_to(self.project).as_posix())
                for item in report["files"]:
                    content = (target / item["path"]).read_bytes()
                    self.assertEqual(content, (install_skill.SOURCE / item["path"]).read_bytes())
                    self.assertEqual(hashlib.sha256(content).hexdigest(), item["sha256"])

    def test_existing_skill_not_overwritten(self):
        target = self.project / ".agents/skills" / install_skill.NAME
        target.mkdir(parents=True)
        existing = target / "SKILL.md"
        existing.write_text("Existing user skill.", encoding="utf-8")
        for apply in (False, True):
            with self.assertRaises(install_skill.InstallError):
                install_skill.install(self.project, "codex", apply=apply)
        self.assertEqual(existing.read_text(encoding="utf-8"), "Existing user skill.")
        self.assertEqual(list(target.iterdir()), [existing])

    def test_other_settings_and_skills_unchanged(self):
        parent = self.project / ".claude"
        other = parent / "skills/other"
        other.mkdir(parents=True)
        config = parent / "settings.json"
        config.write_bytes(b'{"example": true}')
        (other / "SKILL.md").write_text("Other skill.", encoding="utf-8")
        install_skill.install(self.project, "claude", apply=True)
        self.assertEqual(config.read_bytes(), b'{"example": true}')
        self.assertEqual((other / "SKILL.md").read_text(encoding="utf-8"), "Other skill.")

    def test_legacy_installation_refused_without_creating_a_second_skill(self):
        for client, parent in install_skill.CLIENTS.items():
            for kind in ("file", "directory"):
                with self.subTest(client=client, kind=kind):
                    project = self.root / (client + "-" + kind)
                    skills = project / parent / "skills"
                    skills.mkdir(parents=True)
                    legacy = skills / "configward-development"
                    if kind == "directory":
                        legacy.mkdir()
                        saved = legacy / "SKILL.md"
                    else:
                        saved = legacy
                    saved.write_bytes(b"Keep the user's existing skill.")
                    for apply in (False, True):
                        with self.assertRaises(install_skill.InstallError):
                            install_skill.install(project, client, apply=apply)
                        self.assertFalse((skills / "configward").exists())
                        self.assertEqual(saved.read_bytes(), b"Keep the user's existing skill.")

    def test_legacy_dangling_link_refused(self):
        skills = self.project / ".agents/skills"
        skills.mkdir(parents=True)
        legacy = skills / "configward-development"
        try:
            legacy.symlink_to(self.root / "absent", target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Directory symlinks unavailable")
        for apply in (False, True):
            with self.assertRaises(install_skill.InstallError):
                install_skill.install(self.project, "codex", apply=apply)
        self.assertTrue(legacy.is_symlink())
        self.assertFalse((skills / "configward").exists())

    def test_installed_bundle_contains_workflow_and_native_ui_metadata(self):
        report = install_skill.install(self.project, "codex", apply=True)
        target = self.project / report["target"]
        self.assertTrue((target / "references/development.md").is_file())
        self.assertTrue((target / "agents/openai.yaml").is_file())
        self.assertEqual(
            {p.relative_to(target).as_posix() for p in target.rglob("*") if p.is_file()},
            {item["path"] for item in report["files"]},
        )

    def test_invalid_project_and_client_refused(self):
        for root, client in ((self.root / "missing", "codex"), (self.project, "other")):
            with self.assertRaises(install_skill.InstallError):
                install_skill.install(root, client, apply=True)
        self.assertEqual(list(self.project.iterdir()), [])

    def test_linked_destination_is_not_followed(self):
        outside = self.root / "outside"
        outside.mkdir()
        try:
            (self.project / ".claude").symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Directory symlinks unavailable")
        with self.assertRaises(install_skill.InstallError):
            install_skill.install(self.project, "claude", apply=True)
        self.assertEqual(list(outside.iterdir()), [])

    def test_invalid_parent_file_is_refused(self):
        (self.project / ".agents").write_text("keep", encoding="utf-8")
        with self.assertRaises(install_skill.InstallError):
            install_skill.install(self.project, "codex", apply=True)
        self.assertEqual((self.project / ".agents").read_text(encoding="utf-8"), "keep")

    def test_missing_resource_is_refused_before_any_write(self):
        source = self.root / "incomplete"
        (source / "references").mkdir(parents=True)
        with self.assertRaises(install_skill.InstallError):
            install_skill.install(self.project, "codex", apply=True, source=source)
        self.assertEqual(list(self.project.iterdir()), [])

    def test_partial_write_failure_does_not_remove_existing_directories(self):
        existing = self.project / ".agents/skills"
        existing.mkdir(parents=True)
        original_open = Path.open
        def fail_manifest(path, mode="r", *args, **kwargs):
            if mode == "xb" and path.name == "SKILL.md":
                raise OSError("Synthetic write failure")
            return original_open(path, mode, *args, **kwargs)
        with patch.object(Path, "open", fail_manifest):
            with self.assertRaises(install_skill.InstallError):
                install_skill.install(self.project, "codex", apply=True)
        self.assertTrue(existing.is_dir())
        self.assertEqual(list(existing.iterdir()), [])

    def test_cli_preview_and_apply(self):
        for extra in ([], ["--apply"]):
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(install_skill.main(["--project", str(self.project),
                                                    "--client", "codex", *extra]), 0)
            self.assertEqual(json.loads(output.getvalue())["mode"], "installed" if extra else "preview")

    def test_no_external_process_or_network(self):
        with patch("subprocess.Popen", side_effect=AssertionError("Process launched")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("DNS requested")):
            install_skill.install(self.project, "claude", apply=True)

    @unittest.skipUnless(importlib.util.find_spec("yaml"), "Optional skills dependency not installed")
    def test_source_and_installed_skill_pass_advanced_validator(self):
        import configward_skills
        report = configward_skills.review(install_skill.SOURCE)
        self.assertTrue(report["coverage_complete"])
        self.assertEqual(report["findings"], [])
        install_skill.install(self.project, "codex", apply=True)
        report = configward_skills.review(self.project / ".agents/skills" / install_skill.NAME)
        self.assertTrue(report["coverage_complete"])
        self.assertEqual(report["findings"], [])


if __name__ == "__main__":
    unittest.main()
