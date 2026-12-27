"""Copy-only repair regressions; no configured commands or model calls."""

import contextlib
from bisect import bisect_right
import hashlib
import io
import json
import os
import subprocess
import sys
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import configward as core
import configward_doctor as doctor
import configward_heal as heal
import configward_quality_gate as gate
import configward_risk as risk


RAW = ('{\r\n  "mcpServers": {"demo": {"command": "private-demo", '
       '"args": ["a,}", "café",],},},\r\n}\r\n')
FIXED = ('{\r\n  "mcpServers": {"demo": {"command": "private-demo", '
         '"args": ["a,}", "café"]}}\r\n}\r\n')


class SelfHealingTests(unittest.TestCase):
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
                    heal.main(argv)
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
        self.root = Path(temp.name).resolve()
        self.project = self.root / "project"
        self.review = self.root / "review"
        self.project.mkdir()
        self.review.mkdir()
        self.source = self.project / ".mcp.json"
        self.target = self.review / ".mcp.json"
        self.source.write_bytes(RAW.encode("utf-8"))

    def preview(self):
        return heal.preview(self.source, self.target)

    def cli(self, args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = heal.main(args)
        return code, out.getvalue(), err.getvalue()

    def test_doctor_and_heal_agree_on_exact_crlf_unicode_coordinates(self):
        raw = heal.BOM + RAW.encode("utf-8")
        self.source.write_bytes(raw)
        plan = doctor.diagnose(self.source)["repair_plans"][0]
        preview = self.preview()
        self.assertEqual(preview["edits"], [
            {"line": edit["line"], "column": edit["column"]}
            for edit in plan["edits"]
        ])
        self.assertEqual(preview["candidate_sha256"],
                         hashlib.sha256(heal.BOM + FIXED.encode("utf-8")).hexdigest())
        self.assertTrue(all(edit["remove"] == "," and edit["replacement"] == ""
                            for edit in plan["edits"]))
        self.assertEqual(self.source.read_bytes(), raw)
        self.assertFalse(self.target.exists())

    def test_physical_coordinates_preserve_legacy_approvals_or_require_new_preview(self):
        current_apply = doctor._apply_comma_offsets

        def former_coordinates(raw, offsets):
            repaired, _ = current_apply(raw, offsets)
            # Exact former LF-only coordinate calculation, while retaining the
            # same comma-only candidate bytes and all other review controls.
            newlines = [-1] + [i for i, char in enumerate(raw) if char == "\n"]
            coordinates = []
            for offset in offsets:
                line = bisect_right(newlines, offset)
                coordinates.append((line, offset - newlines[line - 1]))
            return repaired, coordinates

        def with_endings(text, endings):
            lines = text.split("\r\n")
            return "".join(line + end for line, end in zip(lines, endings)) + lines[-1]

        for endings, same_approval in (
                (("\n",) * 3, True), (("\r\n",) * 3, True),
                (("\r",) * 3, False), (("\r", "\r\n", "\n"), False)):
            with self.subTest(endings=endings):
                raw = with_endings(RAW.replace("café", "café\U0001f680"), endings)
                repaired = with_endings(FIXED.replace("café", "café\U0001f680"), endings)
                before = heal.BOM + raw.encode("utf-8")
                expected = heal.BOM + repaired.encode("utf-8")
                self.source.write_bytes(before)
                with patch.object(doctor, "_apply_comma_offsets", side_effect=former_coordinates):
                    old = self.preview()
                preview = self.preview()
                self.assertEqual(preview["status"], "ready-for-review")
                self.assertEqual(old["status"], "ready-for-review")
                self.assertEqual(preview["candidate_sha256"], hashlib.sha256(expected).hexdigest())
                self.assertEqual(old["candidate_sha256"], preview["candidate_sha256"])
                self.assertEqual(
                    {key: value for key, value in old.items()
                     if key not in {"edits", "approval_sha256"}},
                    {key: value for key, value in preview.items()
                     if key not in {"edits", "approval_sha256"}},
                )
                plan = doctor.diagnose(self.source)["repair_plans"][0]
                self.assertEqual(preview["edits"], [
                    {"line": item["line"], "column": item["column"]} for item in plan["edits"]
                ])
                self.assertTrue(all(item["line"] == 2 for item in preview["edits"]))
                if same_approval:
                    self.assertEqual(old, preview)
                else:
                    self.assertNotEqual(old["edits"], preview["edits"])
                    self.assertNotEqual(old["approval_sha256"], preview["approval_sha256"])
                    with self.assertRaises(heal.RepairError):
                        heal.export(self.source, self.target, approval=old["approval_sha256"])
                    self.assertFalse(self.target.exists())
                result = heal.export(self.source, self.target, approval=preview["approval_sha256"])
                self.assertEqual(result["status"], "verified-copy")
                self.assertEqual(self.target.read_bytes(), expected)
                self.assertEqual(heal.verify(self.source, self.target,
                                             approval=preview["approval_sha256"])["status"],
                                 "verified-copy")
                if not same_approval:
                    with self.assertRaises(heal.RepairError):
                        heal.verify(self.source, self.target, approval=old["approval_sha256"])
                    self.assertEqual(self.target.read_bytes(), expected)
                self.assertEqual(self.source.read_bytes(), before)
                self.target.unlink()

    def test_duplicate_detected_coordinates_fail_closed_in_both_previews(self):
        offsets = doctor._trailing_comma_offsets(RAW)
        duplicate = (offsets[0],) + offsets
        with patch.object(doctor, "_trailing_comma_offsets", return_value=duplicate):
            self.assertEqual(doctor.diagnose(self.source)["repair_plans"], [])
            with self.assertRaises(heal.RepairError):
                self.preview()
        self.assertEqual(self.source.read_bytes(), RAW.encode("utf-8"))
        self.assertFalse(self.target.exists())

    def test_invalid_detected_coordinates_fail_closed_in_both_previews(self):
        offsets = doctor._trailing_comma_offsets(RAW)
        for invalid in ((-1,) + offsets, (len(RAW),), tuple(reversed(offsets))):
            with self.subTest(invalid=invalid), patch.object(
                    doctor, "_trailing_comma_offsets", return_value=invalid):
                self.assertEqual(doctor.diagnose(self.source)["repair_plans"], [])
                with self.assertRaises(heal.RepairError):
                    self.preview()
        self.assertEqual(self.source.read_bytes(), RAW.encode("utf-8"))
        self.assertFalse(self.target.exists())

    def test_preview_is_stable_and_discloses_no_configuration_values(self):
        before = self.source.read_bytes()
        first = self.preview()
        self.assertEqual(first, self.preview())
        self.assertEqual(first["status"], "ready-for-review")
        self.assertEqual(first["source_codes"], ["SYNTAX"])
        self.assertEqual(first["candidate_codes"], [])
        self.assertEqual(first["risk_review"], {"coverage_complete": True, "codes": []})
        self.assertEqual(len(first["edits"]), 4)
        self.assertEqual(first["source_bytes"] - first["candidate_bytes"], 4)
        self.assertEqual(first["source_sha256"], hashlib.sha256(before).hexdigest())
        self.assertNotIn("private-demo", json.dumps(first))
        self.assertNotIn("café", json.dumps(first, ensure_ascii=False))
        self.assertEqual(self.source.read_bytes(), before)
        self.assertFalse(self.target.exists())

    def test_export_preserves_bom_crlf_unicode_and_all_noncomma_bytes(self):
        raw = heal.BOM + RAW.encode("utf-8")
        self.source.write_bytes(raw)
        preview = self.preview()
        result = heal.export(self.source, self.target, approval=preview["approval_sha256"])
        candidate = self.target.read_bytes()
        expected = heal.BOM + FIXED.encode("utf-8")
        self.assertEqual(candidate, expected)
        self.assertEqual(self.source.read_bytes(), raw)
        self.assertEqual(result["status"], "verified-copy")
        self.assertEqual(result["candidate_sha256"], hashlib.sha256(expected).hexdigest())
        self.assertEqual(result["removed_commas"], 4)
        self.assertEqual(json.loads(candidate.decode("utf-8-sig"))["mcpServers"]["demo"]["args"],
                         ["a,}", "café"])
        self.assertEqual(heal.verify(self.source, self.target,
                                     approval=preview["approval_sha256"])["status"], "verified-copy")
        if os.name == "posix":
            self.assertEqual(self.target.stat().st_mode & 0o077, 0)

    def test_wrong_approval_changed_source_and_changed_destination_fail(self):
        digest = self.preview()["approval_sha256"]
        with self.assertRaises(heal.RepairError):
            heal.export(self.source, self.target, approval="wrong")
        self.source.write_bytes(RAW.replace("private-demo", "changed-demo").encode("utf-8"))
        with self.assertRaises(heal.RepairError):
            heal.export(self.source, self.target, approval=digest)
        self.source.write_bytes(RAW.encode("utf-8"))
        other_dir = self.root / "another"
        other_dir.mkdir()
        other = other_dir / self.target.name
        with self.assertRaises(heal.RepairError):
            heal.export(self.source, other, approval=digest)
        self.assertFalse(other.exists())
        self.assertFalse(self.target.exists())

    def test_never_overwrite_existing_destination_or_source(self):
        digest = self.preview()["approval_sha256"]
        self.target.write_bytes(b"existing private output")
        with self.assertRaises(heal.RepairError):
            heal.export(self.source, self.target, approval=digest)
        self.assertEqual(self.target.read_bytes(), b"existing private output")
        with self.assertRaises(heal.RepairError):
            heal.preview(self.source, self.source)
        self.assertEqual(self.source.read_bytes(), RAW.encode("utf-8"))

    def test_destination_check_observes_occupied_without_changing_approval(self):
        before = self.source.read_bytes()
        first = self.preview()
        self.assertEqual(first.get("destination_check"), "not-present")
        self.target.write_bytes(b"existing private output")
        occupied = self.preview()
        self.assertEqual(occupied.get("destination_check"), "occupied")
        self.assertEqual(occupied["approval_sha256"], first["approval_sha256"])
        with self.assertRaises(heal.RepairError):
            heal.export(self.source, self.target, approval=first["approval_sha256"])
        self.assertEqual(self.target.read_bytes(), b"existing private output")
        self.target.unlink()
        heal.export(self.source, self.target, approval=first["approval_sha256"])
        self.assertEqual(self.preview().get("destination_check"), "occupied")
        self.assertEqual(heal.verify(self.source, self.target,
                                     approval=first["approval_sha256"])["status"], "verified-copy")
        self.assertEqual(self.source.read_bytes(), before)

    def test_destination_check_directory_and_dangling_symlink(self):
        self.target.mkdir()
        self.assertEqual(self.preview().get("destination_check"), "occupied")
        self.target.rmdir()
        try:
            self.target.symlink_to(self.target.with_name("missing"))
        except (OSError, NotImplementedError):
            self.skipTest("Symlinks unavailable")
        self.assertEqual(self.preview().get("destination_check"), "occupied")
        self.assertTrue(self.target.is_symlink())
        self.assertFalse(self.target.exists())

    def test_destination_check_unknown_is_redacted_and_preserves_no_repair(self):
        self.source.write_bytes(FIXED.encode("utf-8"))
        original_lstat = Path.lstat

        def lstat(path, *args, **kwargs):
            if path == self.target:
                raise PermissionError("private path")
            return original_lstat(path, *args, **kwargs)

        with patch.object(Path, "lstat", lstat):
            report = self.preview()
        self.assertEqual(report.get("destination_check"), "unknown")
        self.assertEqual(report["status"], "no-repair-needed")
        self.assertIsNone(report["approval_sha256"])
        self.assertNotIn("private path", json.dumps(report))
        self.assertFalse(self.target.exists())

    def test_interrupted_staging_leaves_destination_available_for_retry(self):
        digest = self.preview()["approval_sha256"]

        def fail_sync(fd):
            os.ftruncate(fd, 1)
            self.assertFalse(os.path.lexists(self.target))
            raise OSError("simulated staging failure")

        with patch.object(heal.os, "fsync", side_effect=fail_sync):
            with self.assertRaises(OSError):
                heal.export(self.source, self.target, approval=digest)
        self.assertEqual(list(self.review.iterdir()), [])
        heal.export(self.source, self.target, approval=digest)
        self.assertEqual(self.target.read_bytes(), FIXED.encode("utf-8"))

    def test_incomplete_staged_bytes_cannot_be_published(self):
        digest = self.preview()["approval_sha256"]
        with patch.object(heal.os, "fsync", side_effect=lambda fd: os.ftruncate(fd, 1)):
            with self.assertRaises(heal.RepairError):
                heal.export(self.source, self.target, approval=digest)
        self.assertEqual(list(self.review.iterdir()), [])

    def test_destination_created_during_export_wins_publication(self):
        digest = self.preview()["approval_sha256"]
        fsync = os.fsync

        def create_competing_copy(fd):
            fsync(fd)
            with self.target.open("xb") as new_file:
                new_file.write(b"competing writer")

        with patch.object(heal.os, "fsync", side_effect=create_competing_copy):
            with self.assertRaises(heal.RepairError):
                heal.export(self.source, self.target, approval=digest)
        self.assertEqual(list(self.review.iterdir()), [self.target])
        self.assertEqual(self.target.read_bytes(), b"competing writer")

    def test_cyclic_parent_is_redacted_across_repair_and_assist_cli(self):
        link = self.source.parent / "synthetic-cycle"
        try:
            link.symlink_to(link.name, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Directory symlinks unavailable")
        original = self.source.read_bytes()
        source_root = Path(__file__).resolve().parents[1]
        request = self.source.parent / "request.json"
        for position in range(2):
            paths = [self.source, self.target]
            paths[position] = link / paths[position].name
            for action in ("preview", "export", "verify", "assist"):
                with self.subTest(position=position, action=action):
                    if action == "assist":
                        request.write_text(json.dumps({
                            "format": "configward-assist-request-v1",
                            "goal": "repair", "file": str(paths[0].absolute()),
                            "copy": str(paths[1].absolute()),
                        }), encoding="utf-8")
                        args = ["configward.py", "--tool", "assist", str(request)]
                        prefix = "ConfigWard assist:"
                    else:
                        args = ["configward_heal.py", action, *map(str, paths)]
                        if action != "preview":
                            args += ["--approve", "0" * 64]
                        prefix = "Self-healing:"
                    result = subprocess.run([sys.executable, "-S", *args],
                                            cwd=source_root, capture_output=True,
                                            text=True, check=False)
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertEqual(result.stdout, "")
                    self.assertIn(prefix, result.stderr)
                    self.assertNotIn("Traceback", result.stderr)
                    self.assertNotIn(str(link), result.stderr)
        self.assertEqual(self.source.read_bytes(), original)
        self.assertFalse(self.target.exists())

    def test_refuse_dangling_symlink_destination(self):
        digest = self.preview()["approval_sha256"]
        missing = self.review / "missing"
        try:
            self.target.symlink_to(missing)
        except (NotImplementedError, OSError):
            self.skipTest("Cannot create symbolic links on this system.")
        with self.assertRaises(heal.RepairError):
            heal.export(self.source, self.target, approval=digest)
        self.assertTrue(self.target.is_symlink())
        self.assertFalse(missing.exists())

    def test_tampered_copy_and_stale_original_cannot_verify(self):
        digest = self.preview()["approval_sha256"]
        heal.export(self.source, self.target, approval=digest)
        candidate = self.target.read_bytes()
        self.target.write_bytes(candidate + b"\n")
        with self.assertRaises(heal.RepairError):
            heal.verify(self.source, self.target, approval=digest)
        self.target.write_bytes(candidate)
        self.source.write_bytes(RAW.replace("private-demo", "changed-demo").encode("utf-8"))
        with self.assertRaises(heal.RepairError):
            heal.verify(self.source, self.target, approval=digest)

    def test_refuse_unrepairable_or_ambiguous_syntax(self):
        for raw in ('{"mcpServers":{},"mcpServers":{},}',
                    '{"mcpServers":{,}}', '{"mcpServers":{},,}',
                    '{"mcpServers":{} /* comment */,}',
                    '{"mcpServers":{}, "broken": NaN,}',
                    '{"mcpServers":{},"missing":,}', '[1,]'):
            self.source.write_text(raw, encoding="utf-8")
            report = self.preview()
            self.assertEqual(report["status"], "blocked", msg=raw)
            self.assertIsNone(report["approval_sha256"])
            self.assertFalse(self.target.exists())

    def test_configuration_findings_after_repair_block_export(self):
        for raw, code in (
            ('{"mcpServers":{"demo":{"command":42,},},}', "TRANSPORT_VALUE"),
            ('{"other":1,}', "SERVERS"),
            ('{"mcpServers":{},"servers":{},}', "SERVER_MAP_CONFLICT"),
        ):
            self.source.write_text(raw, encoding="utf-8")
            report = self.preview()
            self.assertEqual(report["status"], "blocked")
            self.assertIn(code, report["candidate_codes"])
            self.assertIn("candidate-has-configuration-findings", report["reasons"])
            self.assertIsNone(report["approval_sha256"])

    def test_credential_and_static_risk_findings_are_never_copied(self):
        credential = "ghp_" + "Z" * 30
        self.source.write_text('{"mcpServers":{},"note":"' + credential + '",}', encoding="utf-8")
        report = self.preview()
        self.assertEqual(report["reasons"], ["possible-credential"])
        self.assertNotIn(credential, json.dumps(report))
        for raw, code in (
            ('{"mcpServers":{"demo":{"url":"http://example.invalid",},},}', "MCP_HTTP_REMOTE"),
            ('{"mcpServers":{"demo":{"command":"demo","env":{"API_KEY":"PRIVATE_VALUE",},},},}',
             "MCP_LITERAL_ENV"),
            ('{"mcpServers":{"demo":{"command":"docker","args":["container","run",'
             '"--name","synthetic-demo","--privileged","example.invalid/demo"],},},}',
             "MCP_PRIVILEGED_CONTAINER"),
        ):
            self.source.write_text(raw, encoding="utf-8")
            report = self.preview()
            self.assertEqual(report["status"], "blocked")
            self.assertIn(code, report["risk_review"]["codes"])
            self.assertNotIn("PRIVATE_VALUE", json.dumps(report))
            self.assertIsNone(report["approval_sha256"])
            with self.assertRaises(heal.RepairError):
                heal.export(self.source, self.target, approval="wrong")
            self.assertFalse(self.target.exists())

    def test_risk_projection_reuses_fresh_snapshot_without_changing_copy_policy(self):
        credential = "ghp_" + "Z" * 30
        cases = (
            ("json", '{"mcpServers":{"a":{"command":"demo"}}}', True, []),
            ("json", '{"mcpServers":{"a":{"url":"http://example.invalid"}}}',
             True, ["MCP_HTTP_REMOTE"]),
            ("json", '{"mcpServers":{"a":{"command":"podman","args":["run","--name=synthetic-demo",'
             '"--privileged","example.invalid/demo"]}}}', True, ["MCP_PRIVILEGED_CONTAINER"]),
            ("json", '{"mcpServers":{"a":{"url":"http://example.invalid"},"b":3}}', False, []),
            ("json", '{"mcpServers":[]}', False, []),
            ("json", '{"mcpServers":{"a":{"command":"demo",},},}', False, []),
            ("json", '{"mcpServers":{},"note":"' + credential + '"}',
             True, ["CREDENTIAL_PATTERN"]),
            ("gemini", '{"theme":"dark"}', True, []),
            ("json", '{"mcpServers":{"a":{"url":"http://example.invalid"},"b":3},"note":"'
             + credential + '"}', False, ["CREDENTIAL_PATTERN"]),
        )
        for kind, raw, complete, codes in cases:
            with self.subTest(kind=kind, complete=complete, codes=codes):
                snapshot = heal._inspection(self.source, kind, raw)
                full = risk._review_inspections([snapshot])
                self.assertEqual(full["coverage_complete"], complete)
                full_codes = {finding["code"] for finding in full["findings"]}
                self.assertEqual(codes, sorted(full_codes if complete else
                                               full_codes & {"CREDENTIAL_PATTERN"}))
                with patch.object(risk, "_review_inspections", wraps=risk._review_inspections) as review:
                    self.assertEqual(heal._risk(snapshot),
                                     {"coverage_complete": complete, "codes": codes})
                    review.assert_called_once()
                    self.assertIs(review.call_args.args[0][0], snapshot)
                self.assertFalse(self.target.exists())

    def test_compact_risk_projection_does_not_render_each_finding(self):
        raw = json.dumps({"mcpServers": {str(i): {"url": "http://example.invalid"}
                                         for i in range(500)}})
        snapshot = heal._inspection(self.source, "json", raw)
        with patch.object(risk, "asdict", side_effect=AssertionError("detailed finding built")):
            self.assertEqual(heal._risk(snapshot),
                             {"coverage_complete": True, "codes": ["MCP_HTTP_REMOTE"]})

    def test_clean_or_already_risky_valid_configuration_needs_no_automatic_edit(self):
        self.source.write_text('{"mcpServers":{"demo":{"command":"demo"}}}', encoding="utf-8")
        report = self.preview()
        self.assertEqual(report["status"], "no-repair-needed")
        self.assertIsNone(report["approval_sha256"])
        self.source.write_text('{"mcpServers":{"demo":{"url":"http://example.invalid"}}}', encoding="utf-8")
        report = self.preview()
        self.assertEqual(report["status"], "blocked")
        self.assertIn("MCP_HTTP_REMOTE", report["risk_review"]["codes"])

    def test_gemini_strict_json_supported_and_editor_jsonc_refused(self):
        for directory in (self.project / ".gemini", self.review / ".gemini",
                          self.project / ".vscode", self.review / ".vscode"):
            directory.mkdir()
        source = self.project / ".gemini/settings.json"
        target = self.review / ".gemini/settings.json"
        source.write_bytes(b'{"theme":"dark",}')
        report = heal.preview(source, target)
        self.assertEqual(report["status"], "ready-for-review")
        heal.export(source, target, approval=report["approval_sha256"])
        self.assertEqual(target.read_bytes(), b'{"theme":"dark"}')
        editor = self.project / ".vscode/mcp.json"
        editor.write_bytes(b'{"servers":{},}')
        with self.assertRaises(heal.RepairError):
            heal.preview(editor, self.review / ".vscode/mcp.json")
        with self.assertRaises(heal.RepairError):
            heal.preview(source, self.review / ".mcp.json")

    def test_bounded_utf8_and_nonregular_inputs(self):
        self.source.write_bytes(b"\xff")
        with self.assertRaises(heal.RepairError):
            self.preview()
        self.source.write_bytes(b"x" * (core.LIMIT + 1))
        with self.assertRaises(gate.GateError):
            self.preview()
        self.source.unlink()
        self.source.mkdir()
        with self.assertRaises(gate.GateError):
            self.preview()

    def test_hardlinked_inputs_and_existing_link_destinations_refused(self):
        digest = self.preview()["approval_sha256"]
        try:
            os.link(self.source, self.target)
        except (OSError, NotImplementedError):
            self.skipTest("Hard links unavailable.")
        with self.assertRaises(gate.GateError):
            self.preview()
        self.target.unlink()
        external = self.root / "external"
        external.write_bytes(b"unrelated private file")
        os.link(external, self.target)
        with self.assertRaises(heal.RepairError):
            heal.export(self.source, self.target, approval=digest)
        self.assertEqual(external.read_bytes(), b"unrelated private file")

    def test_cli_preview_export_verify_without_process_network_or_source_writes(self):
        args = [str(self.source), str(self.target)]
        original = self.source.read_bytes()
        with patch("subprocess.Popen", side_effect=AssertionError("Process launched")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("Network requested")):
            code, out, err = self.cli(["preview", *args])
            self.assertEqual((code, err), (0, ""))
            digest = json.loads(out)["approval_sha256"]
            code, out, _ = self.cli(["export", *args, "--approve", "wrong"])
            self.assertEqual((code, out), (2, ""))
            self.assertFalse(self.target.exists())
            for command in ("export", "verify"):
                code, out, err = self.cli([command, *args, "--approve", digest])
                self.assertEqual((code, err), (0, ""))
                self.assertEqual(json.loads(out)["status"], "verified-copy")
                self.assertNotIn("private-demo", out)
        self.assertEqual(self.source.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
