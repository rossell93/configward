"""Verified portable migration regressions; no external model or MCP server."""

import contextlib
import hashlib
import io
import json
import subprocess
import sys
from pathlib import Path
import tempfile
import tomllib
import unittest
from unittest.mock import patch

import configward as core
import configward_compare as compare
import configward_convert as convert
import configward_heal as heal
import configward_migrate as migration


REFERENCE = json.dumps({"mcpServers": {
    "local": {"command": "demo-server", "args": ["--example"]},
    "local-demo": {"type": "stdio", "command": "demo-server",
                   "args": ["", "café", 'a"b', "C:\\demo\\path", "🚀"]},
    "remote": {"type": "http", "url": "https://example.invalid/mcp"},
}})
TARGET = ('model_reasoning_effort = "medium"\n\n'
          '# Preserve this unrelated server.\n'
          '[mcp_servers.editor-index]\ncommand = "demo-index"\n'
          'args = ["--workspace", "Editorial archive"]\nenabled = false\n\n'
          '[mcp_servers.remote]\nurl = "https://old.example.invalid/mcp"\n\n'
          '# Preserve this boundary comment.\n[tui]\nanimations = false\n')


class MigrationTests(unittest.TestCase):
    def test_help_distinguishes_preview_export_and_read_only_verification(self):
        expected = {
            "preview": "Read-only preview; writes no files.",
            "export": "Create a new copy only after explicit approval.",
            "verify": "Read-only verification of the approved copy.",
        }
        for action in (None, *expected):
            with self.subTest(action=action):
                out = io.StringIO()
                argv = ([action] if action else []) + ["--help"]
                with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as exc:
                    migration.main(argv)
                self.assertEqual(exc.exception.code, 0)
                help_text = " ".join(out.getvalue().split())
                for label in ([action] if action else expected):
                    self.assertIn(expected[label], help_text)
                if action == "preview":
                    self.assertNotIn("--approve", help_text)
                elif action:
                    self.assertIn("--approve", help_text)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        self.reference = root / ".mcp.json"
        self.target = root / "config.toml"
        review = root / "review"
        review.mkdir()
        self.copy = review / self.target.name
        self.reference.write_bytes(REFERENCE.encode())
        self.target.write_bytes(TARGET.encode())
        self.paths = (self.reference, self.target, self.copy)

    def preview(self):
        return migration.preview(*self.paths)

    def test_cyclic_parent_is_a_redacted_error_for_all_migration_actions(self):
        link = self.reference.parent / "synthetic-cycle"
        try:
            link.symlink_to(link.name, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Directory symlinks unavailable")
        before = self.reference.read_bytes(), self.target.read_bytes()
        source = Path(__file__).resolve().parents[1]
        for position in range(3):
            paths = list(self.paths)
            paths[position] = link / paths[position].name
            for action in ("preview", "export", "verify"):
                with self.subTest(position=position, action=action):
                    args = [sys.executable, "-S", "configward.py",
                            "--tool", "migrate", action, *map(str, paths)]
                    if action != "preview":
                        args += ["--approve", "0" * 64]
                    result = subprocess.run(args, cwd=source, capture_output=True,
                                            text=True, check=False)
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertEqual(result.stdout, "")
                    self.assertIn("ConfigWard migrate:", result.stderr)
                    self.assertNotIn("Traceback", result.stderr)
                    self.assertNotIn(str(link), result.stderr)
        self.assertEqual((self.reference.read_bytes(), self.target.read_bytes()), before)
        self.assertFalse(self.copy.exists())

    def test_fresh_codex_settings_only_preview_export_preserve_original(self):
        original = b'\xef\xbb\xbf# preserve me\r\nmodel = "example"\r\n[features]\r\nexample = true'
        self.target.write_bytes(original)
        before_ref = self.reference.read_bytes()
        report = self.preview()
        self.assertEqual(report["status"], "ready-for-review")
        self.assertEqual([row["action"] for row in report["changes"]], ["add"] * 3)
        self.assertEqual(report["preserved_target_settings"], 2)
        self.assertEqual(report["preserved_target_only_servers"], 0)
        self.assertFalse(self.copy.exists())
        approval = report["approval_sha256"]
        migration.export(*self.paths, approval=approval)
        migration.verify(*self.paths, approval=approval)
        copy = self.copy.read_bytes()
        self.assertTrue(copy.startswith(original + b"\r\n\r\n"))
        self.assertEqual(hashlib.sha256(copy).hexdigest(), report["candidate_sha256"])
        new = tomllib.loads(copy.decode("utf-8-sig"))
        self.assertEqual(new["model"], "example")
        self.assertEqual(new["features"], {"example": True})
        self.assertEqual(set(new["mcp_servers"]), {"local", "local-demo", "remote"})
        self.assertEqual(self.reference.read_bytes(), before_ref)
        self.assertEqual(self.target.read_bytes(), original)

    def test_fresh_codex_missing_mapping_does_not_accept_wrong_root_or_type(self):
        for target in ('[mcpServers]\n', '[servers]\n', 'mcp_servers = 12\n',
                       'mcp_servers = []\n', 'model = "x"\nmodel = "y"\n'):
            with self.subTest(target=target):
                self.target.write_text(target, encoding="utf-8")
                with self.assertRaises((migration.MigrationError, compare.CompareError)):
                    self.preview()
                self.assertFalse(self.copy.exists())
                self.assertEqual(self.target.read_text(encoding="utf-8"), target)

    def test_fresh_codex_keeps_comparer_and_credential_guard_strict(self):
        target = 'model = "example"\n'
        with self.assertRaises(compare.CompareError):
            compare.compare(REFERENCE, target, "claude", "codex")
        for marker in ('ghp_' + 'Z' * 30, r'\u0067hp_' + 'Z' * 30):
            with self.subTest():
                self.target.write_text('note = "' + marker + '"\n', encoding="utf-8")
                with self.assertRaises(compare.CompareError):
                    self.preview()
                self.assertFalse(self.copy.exists())

    def test_pilot_shape_detects_two_additions_and_one_replacement(self):
        report, candidate = migration.candidate_text(REFERENCE, TARGET)
        self.assertEqual(report["status"], "ready-for-review")
        self.assertEqual(report["changes"], [
            {"server": "local", "action": "add", "fields": []},
            {"server": "local-demo", "action": "add", "fields": []},
            {"server": "remote", "action": "replace", "fields": ["url"]},
        ])
        self.assertEqual(report["preserved_target_only_servers"], 1)
        self.assertEqual(report["preserved_target_settings"], 2)
        old, new = tomllib.loads(TARGET), tomllib.loads(candidate)
        self.assertEqual(new["mcp_servers"]["editor-index"], old["mcp_servers"]["editor-index"])
        self.assertEqual(new["tui"], old["tui"])
        self.assertEqual(new["model_reasoning_effort"], old["model_reasoning_effort"])
        self.assertIn('# Preserve this boundary comment.\n[tui]\nanimations = false\n', candidate)
        self.assertEqual(compare.compare(REFERENCE, candidate, "claude", "codex",
                                         allow_target_extra=True)["status"], "match")
        self.assertNotIn("old.example.invalid", json.dumps(report))
        self.assertNotIn("Editorial archive", json.dumps(report))

    def test_migration_reuses_validated_conversion_without_reparsing_fragments(self):
        with patch.object(convert, "convert_config", wraps=convert.convert_config) as convert_call, \
             patch.object(compare, "_load", wraps=compare._load) as loads:
            report, candidate = migration.candidate_text(REFERENCE, TARGET)
        self.assertEqual(report["verification"], {
            "reference_matches": 3,
            "full_toml_values_preserved_except_changes": True,
            "configuration_findings": 0,
        })
        self.assertEqual(hashlib.sha256(candidate.encode()).hexdigest(),
                         "6d30f4682f6a7eceb0e71c7c15de823d71ef419f2565b19d2b914adf89b2a820")
        self.assertEqual(convert_call.call_count, 1)
        self.assertEqual(loads.call_count, 4)  # initial and final comparison pairs

    def test_many_added_servers_require_only_one_full_conversion(self):
        reference = json.dumps({"mcpServers": {
            f"synthetic-{index:02d}": {"command": "demo-server", "args": [str(index)]}
            for index in range(64)
        }})
        target = '[mcp_servers]\n'
        with patch.object(convert, "convert_config", wraps=convert.convert_config) as convert_call:
            report, candidate = migration.candidate_text(reference, target)
        self.assertEqual(len(report["changes"]), 64)
        self.assertEqual(report["verification"]["reference_matches"], 64)
        self.assertEqual(len(tomllib.loads(candidate)["mcp_servers"]), 64)
        self.assertEqual(compare.compare(reference, candidate, "claude", "codex")["status"], "match")
        self.assertEqual(convert_call.call_count, 1)

    def test_exact_unicode_arguments_preserved(self):
        _, candidate = migration.candidate_text(REFERENCE, TARGET)
        args = tomllib.loads(candidate)["mcp_servers"]["local-demo"]["args"]
        self.assertEqual(args, ["", "café", 'a"b', "C:\\demo\\path", "🚀"])

    def test_no_change_keeps_original_bytes_and_has_no_approval(self):
        _, candidate = migration.candidate_text(REFERENCE, TARGET)
        self.target.write_bytes(candidate.encode())
        report = self.preview()
        self.assertEqual(report["status"], "no-change")
        self.assertIsNone(report["approval_sha256"])
        with self.assertRaises(migration.MigrationError):
            migration.export(*self.paths, approval=None)
        self.assertFalse(self.copy.exists())

    def test_export_and_verify_preserve_originals_bom_and_crlf(self):
        original = heal.BOM + TARGET.replace("\n", "\r\n").encode()
        self.target.write_bytes(original)
        before = self.reference.read_bytes(), self.target.read_bytes()
        report = self.preview()
        self.assertEqual(report, self.preview())
        self.assertFalse(self.copy.exists())
        result = migration.export(*self.paths, approval=report["approval_sha256"])
        self.assertEqual(result["status"], "verified-copy")
        raw = self.copy.read_bytes()
        self.assertTrue(raw.startswith(heal.BOM))
        self.assertNotIn(b"\n", raw.replace(b"\r\n", b""))
        self.assertEqual(result["candidate_sha256"], migration._digest(raw))
        self.assertEqual(migration.verify(*self.paths, approval=report["approval_sha256"])["status"],
                         "verified-copy")
        self.assertEqual((self.reference.read_bytes(), self.target.read_bytes()), before)

    def test_approval_binds_both_inputs_and_destination(self):
        digest = self.preview()["approval_sha256"]
        self.reference.write_bytes(REFERENCE.encode() + b"\n")
        with self.assertRaises(migration.MigrationError):
            migration.export(*self.paths, approval=digest)
        self.reference.write_bytes(REFERENCE.encode())
        self.target.write_bytes(TARGET.encode() + b"\n")
        with self.assertRaises(migration.MigrationError):
            migration.export(*self.paths, approval=digest)
        self.target.write_bytes(TARGET.encode())
        other = self.copy.parent / "other"
        other.mkdir()
        with self.assertRaises(migration.MigrationError):
            migration.export(self.reference, self.target, other / self.target.name, approval=digest)
        self.assertFalse(self.copy.exists())

    def test_no_overwrites_or_inplace_publication(self):
        digest = self.preview()["approval_sha256"]
        self.copy.write_bytes(b"existing private output")
        with self.assertRaises(heal.RepairError):
            migration.export(*self.paths, approval=digest)
        self.assertEqual(self.copy.read_bytes(), b"existing private output")
        with self.assertRaises(migration.MigrationError):
            migration.preview(self.reference, self.target, self.target)
        with self.assertRaises(migration.MigrationError):
            migration.preview(self.reference, self.target, self.copy.with_name("wrong.toml"))

    def test_preview_observes_occupied_destination_without_changing_approval(self):
        before = self.reference.read_bytes(), self.target.read_bytes()
        first = self.preview()
        self.assertEqual(first.get("destination_check"), "not-present")
        self.copy.write_bytes(b"existing private output")
        occupied = self.preview()
        self.assertEqual(occupied.get("destination_check"), "occupied")
        self.assertEqual(occupied["approval_sha256"], first["approval_sha256"])
        with self.assertRaises(heal.RepairError):
            migration.export(*self.paths, approval=first["approval_sha256"])
        self.assertEqual(self.copy.read_bytes(), b"existing private output")
        self.copy.unlink()
        migration.export(*self.paths, approval=first["approval_sha256"])
        self.assertEqual(self.preview().get("destination_check"), "occupied")
        self.assertEqual(migration.verify(*self.paths, approval=first["approval_sha256"])["status"],
                         "verified-copy")
        self.assertEqual((self.reference.read_bytes(), self.target.read_bytes()), before)

    def test_preview_observes_directory_and_dangling_symlink_as_occupied(self):
        self.copy.mkdir()
        self.assertEqual(self.preview().get("destination_check"), "occupied")
        self.copy.rmdir()
        try:
            self.copy.symlink_to(self.copy.with_name("missing"))
        except (OSError, NotImplementedError):
            self.skipTest("Symlinks unavailable")
        self.assertEqual(self.preview().get("destination_check"), "occupied")
        self.assertTrue(self.copy.is_symlink())
        self.assertFalse(self.copy.exists())

    def test_preview_reports_unknown_if_destination_metadata_unavailable(self):
        original_lstat = Path.lstat

        def lstat(path, *args, **kwargs):
            if path == self.copy:
                raise PermissionError("private path")
            return original_lstat(path, *args, **kwargs)

        with patch.object(Path, "lstat", lstat):
            report = self.preview()
        self.assertEqual(report.get("destination_check"), "unknown")
        self.assertNotIn("private path", json.dumps(report))
        self.assertFalse(self.copy.exists())

    def test_verify_rejects_tampered_copy(self):
        digest = self.preview()["approval_sha256"]
        migration.export(*self.paths, approval=digest)
        self.copy.write_bytes(self.copy.read_bytes() + b"\n")
        with self.assertRaises(heal.RepairError):
            migration.verify(*self.paths, approval=digest)

    def test_matching_entry_with_unusual_layout_is_left_unchanged(self):
        source = json.dumps({"mcpServers": {"demo": {"command": "demo"},
                                            "other": {"command": "other"}}})
        target = 'mcp_servers.demo.command = "demo"\n'
        _, candidate = migration.candidate_text(source, target)
        self.assertTrue(candidate.startswith(target))
        self.assertEqual(tomllib.loads(candidate)["mcp_servers"]["demo"], {"command": "demo"})

    def test_changed_nonflat_or_quoted_layout_is_refused(self):
        source = json.dumps({"mcpServers": {"demo": {"command": "new"}}})
        for target in (
            'mcp_servers.demo.command = "old"\n',
            'mcp_servers = {demo = {command = "old"}}\n',
            '[mcp_servers."demo"]\ncommand = "old"\n',
            '[mcp_servers.demo]\ncommand = "old"\n[mcp_servers.demo.env]\n',
            '[mcp_servers.demo]\ncommand = "old"\nargs = [\n["unsupported"]\n]\n',
        ):
            with self.subTest(target=target), self.assertRaises(
                    (migration.MigrationError, convert.ConversionError, compare.CompareError)):
                migration.candidate_text(source, target)

    def test_multiline_strings_cannot_be_mistaken_for_real_headers(self):
        source = json.dumps({"mcpServers": {"demo": {"command": "new"}}})
        target = ('notes = """\n[mcp_servers.demo]\ncommand = "old"\n"""\n'
                  '[mcp_servers.demo]\ncommand = "old"\n')
        with self.assertRaises(migration.MigrationError):
            migration.candidate_text(source, target)

    def test_nonportable_options_and_literal_maps_cannot_be_removed(self):
        for source_entry, target in (
            ({"command": "demo", "env": {"TOKEN": "PRIVATE_VALUE"}},
             '[mcp_servers.demo]\ncommand = "old"\n'),
            ({"command": "demo"},
             '[mcp_servers.demo]\ncommand = "old"\nenabled = false\n'),
            ({"command": "demo"},
             '[mcp_servers.demo]\ncommand = "old"\n[mcp_servers.demo.env]\nTOKEN = "PRIVATE_VALUE"\n'),
            ({"type": "http", "url": "https://example.invalid/mcp", "headers": {"X-Key": "private"}},
             '[mcp_servers.demo]\nurl = "https://old.example.invalid/mcp"\n'),
        ):
            source = json.dumps({"mcpServers": {"demo": source_entry}})
            with self.assertRaises((migration.MigrationError, convert.ConversionError)) as error:
                migration.candidate_text(source, target)
            self.assertNotIn("PRIVATE_VALUE", str(error.exception))

    def test_additions_to_empty_map_and_transport_change(self):
        source = json.dumps({"mcpServers": {"demo": {"command": "demo"}}})
        _, added = migration.candidate_text(source, "[mcp_servers]\n")
        self.assertEqual(tomllib.loads(added)["mcp_servers"]["demo"]["command"], "demo")
        _, changed = migration.candidate_text(
            source, '[mcp_servers.demo]\nurl = "https://example.invalid/mcp"\n')
        self.assertNotIn("url", tomllib.loads(changed)["mcp_servers"]["demo"])

    def test_migration_preserves_unrelated_nan_values(self):
        source = json.dumps({"mcpServers": {"demo": {"command": "new"}}})
        for literal in ("nan", "+nan", "-nan"):
            with self.subTest(literal=literal):
                unrelated = f"calibration = {{samples = [2.5, {literal}]}} # Keep this setting.\n"
                target = unrelated + '[mcp_servers.demo]\ncommand = "old"\n'
                report, candidate = migration.candidate_text(source, target)
                self.assertEqual(report["status"], "ready-for-review")
                self.assertTrue(candidate.startswith(unrelated))
                self.assertEqual(tomllib.loads(candidate)["mcp_servers"]["demo"]["command"], "new")

    def test_unrelated_values_must_preserve_types(self):
        self.assertFalse(migration._same({"a": False}, {"a": 0}))
        self.assertFalse(migration._same([1], [1.0]))
        self.assertTrue(migration._same({"a": [True, "x"]}, {"a": [True, "x"]}))
        source = json.dumps({"mcpServers": {"demo": {"command": "new"}}})
        target = 'unrelated = false\n[mcp_servers.demo]\ncommand = "old"\n'
        # Candidate-only full-document check catches accidental collateral edits.
        original = migration._block
        def damaged(*args, **kwargs):
            start, end, replacement = original(*args, **kwargs)
            return 0, end, "unrelated = 0\n" + replacement
        with patch.object(migration, "_block", side_effect=damaged), \
             self.assertRaisesRegex(migration.MigrationError, "unrelated TOML"):
            migration.candidate_text(source, target)

    def test_cli_dispatch_preview_export_verify_and_no_execution(self):
        args = [str(path) for path in self.paths]
        def call(command, *extra):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = core.main(["--tool", "migrate", command, *args, *extra])
            return code, out.getvalue(), err.getvalue()

        with patch("subprocess.Popen", side_effect=AssertionError("Process launched")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("Network requested")):
            code, out, err = call("preview")
            self.assertEqual((code, err), (0, ""))
            digest = json.loads(out)["approval_sha256"]
            code, out, _ = call("export", "--approve", "wrong")
            self.assertEqual((code, out), (2, ""))
            for action in ("export", "verify"):
                code, out, err = call(action, "--approve", digest)
                self.assertEqual((code, err), (0, ""))
                self.assertEqual(json.loads(out)["status"], "verified-copy")
        self.assertEqual(self.target.read_bytes(), TARGET.encode())

    def test_invalid_syntax_and_recognized_credentials_block(self):
        for source in ('{"mcpServers":{},"mcpServers":{}}',
                       json.dumps({"mcpServers": {"demo": {"command": "ghp_" + "Z" * 30}}})):
            with self.assertRaises(compare.CompareError):
                migration.candidate_text(source, TARGET)


if __name__ == "__main__":
    unittest.main()
