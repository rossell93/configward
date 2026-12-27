"""Synthetic coverage cases; never follow file links or contact MCP servers."""
import contextlib
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import configward as core
import configward_doctor as doctor
import configward_risk as risk


class CoverageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def cli(self, *args, tool=core.main):
        output, error = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(error):
            try:
                code = tool(list(args))
            except SystemExit as exc:
                self.fail(f"Unexpected argument failure {exc.code}: {error.getvalue()}")
        return code, output.getvalue()

    def covered(self, *args):
        code, raw = self.cli(str(self.root), "--require-coverage", "--json", *args)
        return code, json.loads(raw)

    def test_escaped_nonprinting_paths_in_human_output(self):
        paths = ["ordinary/AGENTS.md", "café/AGENTS.md", "line\nbreak/AGENTS.md",
                 "tab\tname/AGENTS.md", "direction\u202econtrol/AGENTS.md",
                 "bad-\udcff/AGENTS.md"]
        findings = [core.Finding(path, "EMPTY", "error", "Configuration is empty.")
                    for path in paths]
        with patch.object(core, "audit", return_value=(len(paths), findings)):
            code, raw = self.cli(str(self.root))
            self.assertEqual(code, 1)
            self.assertEqual(len(raw.splitlines()), len(paths) + 1)
            for path in paths:
                display = path if path.isprintable() else json.dumps(path)
                self.assertIn(f"ERROR EMPTY {display}:0: Configuration is empty.", raw)
            code, raw = self.cli(str(self.root), "--json")
            self.assertEqual([x["path"] for x in json.loads(raw)["findings"]], paths)

    def test_human_report_survives_legacy_console_encoding(self):
        names = ["café/AGENTS.md", "中文/AGENTS.md", "rocket-🚀/AGENTS.md"]
        for name in names:
            self.write(name, "")
        script = Path(core.__file__).resolve()
        for encoding in ("utf-8", "cp1252", "ascii"):
            with self.subTest(encoding=encoding):
                env = {**os.environ, "PYTHONIOENCODING": encoding}
                proc = subprocess.run(
                    [sys.executable, "-S", str(script), str(self.root), "--require-coverage"],
                    env=env, capture_output=True, check=False, timeout=30)
                self.assertEqual(proc.returncode, 1)
                self.assertEqual(proc.stderr, b"")
                out = proc.stdout.decode(encoding)
                for name in names:
                    try:
                        name.encode(encoding)
                        display = name
                    except UnicodeError:
                        display = json.dumps(name)
                    self.assertIn("ERROR EMPTY " + display, out)
                self.assertIn("Coverage complete: 3/3 attempted file(s) read.", out)

    def test_sarif_paths_preserve_normal_uris_and_escape_invalid_bytes(self):
        paths = ["ordinary/AGENTS.md", "café/AGENTS.md", "line\nbreak/AGENTS.md",
                 "bad-\udcff/AGENTS.md", "bad-\ud800/AGENTS.md"]
        findings = [core.Finding(path, "EMPTY", "error", "Configuration is empty.")
                    for path in paths]
        with patch.object(core, "audit", return_value=(len(paths), findings)):
            code, raw = self.cli(str(self.root), "--sarif")
        self.assertEqual(code, 1)
        uris = [x["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
                for x in json.loads(raw)["runs"][0]["results"]]
        self.assertEqual(uris, ["ordinary/AGENTS.md", "caf%C3%A9/AGENTS.md",
                               "line%0Abreak/AGENTS.md", "bad-%FF/AGENTS.md",
                               "bad-%ED%A0%80/AGENTS.md"])

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux byte filename fixture")
    def test_real_invalid_utf8_filename_produces_sarif(self):
        raw_path = os.fsencode(self.root) + b"/byte-\xff"
        os.makedirs(raw_path)
        with open(raw_path + b"/AGENTS.md", "wb") as stream:
            stream.write(b"")
        code, raw = self.cli(str(self.root), "--sarif", "--require-coverage")
        self.assertEqual(code, 1)
        run = json.loads(raw)["runs"][0]
        self.assertTrue(run["properties"]["coverage_complete"])
        self.assertEqual(run["results"][0]["locations"][0]["physicalLocation"]
                         ["artifactLocation"]["uri"], "byte-%FF/AGENTS.md")

    def test_empty_legacy_unchanged_but_required_coverage_fails(self):
        code, raw = self.cli(str(self.root), "--strict", "--json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(raw), {"version": core.__version__, "files_checked": 0, "findings": []})
        code, report = self.covered()
        self.assertEqual(code, 2)
        self.assertFalse(report["coverage_complete"])
        self.assertEqual(report["incomplete"], [{"path": ".", "reason": "no_supported_files"}])

    def test_zero_file_text_warns_without_changing_stdout_or_exit(self):
        for unsupported in (False, True):
            if unsupported:
                self.write("custom.json", '{"mcpServers":{}}')
            for args in ([], ["--strict"], ["--tool", "scan"]):
                with self.subTest(unsupported=unsupported, args=args):
                    output, error = io.StringIO(), io.StringIO()
                    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(error):
                        call = args + [str(self.root)]
                        code = core.main(call)
                    self.assertEqual(code, 0)
                    self.assertEqual(output.getvalue(), "0 file(s) checked; 0 finding(s).\n")
                    self.assertIn("No supported files checked", error.getvalue())
                    self.assertIn("--require-coverage", error.getvalue())

    def test_zero_file_warning_does_not_change_structured_or_coverage_reports(self):
        for args in (["--json"], ["--sarif"], ["--require-coverage"]):
            with self.subTest(args=args):
                output, error = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(output), contextlib.redirect_stderr(error):
                    code = core.main([str(self.root)] + args)
                self.assertEqual(code, 2 if "--require-coverage" in args else 0)
                self.assertEqual(error.getvalue(), "")
        self.write("mcp.json", '{"mcpServers":{}}')
        output, error = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(error):
            code = core.main([str(self.root)])
        self.assertEqual(code, 0)
        self.assertEqual(error.getvalue(), "")

    def test_supported_scope_and_ignored_dependencies_preserve_success(self):
        self.write("AGENTS.md", "synthetic instructions")
        self.write("not-supported.cfg", "anything")
        self.write("node_modules/demo/mcp.json", "invalid")
        code, report = self.covered("--strict")
        self.assertEqual(code, 0)
        self.assertTrue(report["coverage_complete"])
        self.assertEqual(report["files_checked"], 1)
        self.assertEqual(report["coverage"], {"files_checked": 1, "files_read": 1})
        self.assertEqual(report["incomplete"], [])

    def test_cyclic_ancestor_is_a_safe_cli_argument_error(self):
        link = self.root / "synthetic-root-cycle"
        try:
            link.symlink_to(link.name, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Directory symlinks unavailable")
        path = link / "mcp.json"
        source = Path(__file__).resolve().parents[1]
        for args in ([], ["--require-coverage", "--json"],
                     ["--tool", "scan", "--sarif"],
                     ["--tool", "risk", "--json"],
                     ["--tool", "doctor", "--json"]):
            with self.subTest(args=args):
                result = subprocess.run(
                    [sys.executable, "-S", "configward.py", *args, str(path)],
                    cwd=source, capture_output=True, text=True, check=False,
                )
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertEqual(result.stdout, "")
                self.assertIn("error:", result.stderr)
                self.assertNotIn("Traceback", result.stderr)
                self.assertNotIn(str(path), result.stderr)

    def test_root_resolution_oserror_is_redacted_in_legacy_scanner(self):
        path = self.write("mcp.json", "{}")
        output, error = io.StringIO(), io.StringIO()
        with patch.object(Path, "resolve", side_effect=OSError("private synthetic detail")):
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(error):
                with self.assertRaises(SystemExit) as exc:
                    core.main([str(path)])
        self.assertEqual(exc.exception.code, 2)
        self.assertEqual(output.getvalue(), "")
        self.assertIn("error:", error.getvalue())
        self.assertNotIn("private synthetic detail", error.getvalue())

    def test_linked_supported_file_not_silently_green(self):
        self.write("AGENTS.md", "synthetic instructions")
        target = self.write("private-fixture.txt", "do not read linked bytes")
        try:
            (self.root / "mcp.json").symlink_to(target)
        except (OSError, NotImplementedError):
            self.skipTest("Symlinks unavailable")
        code, report = self.covered()
        self.assertEqual(code, 2)
        self.assertFalse(report["coverage_complete"])
        self.assertEqual(report["incomplete"], [{"path": "mcp.json", "reason": "linked_or_nonregular_file"}])
        self.assertNotIn("do not read linked bytes", json.dumps(report))
        self.assertEqual(self.cli(str(self.root), "--strict", "--json")[0], 0)

    def test_risk_existing_gate_detects_omitted_supported_file(self):
        self.write("AGENTS.md", "synthetic instructions")
        target = self.write("source.txt", "{}")
        try:
            (self.root / "mcp.json").symlink_to(target)
        except (OSError, NotImplementedError):
            self.skipTest("Symlinks unavailable")
        report = risk.review(self.root)
        self.assertFalse(report["coverage_complete"])
        self.assertEqual(report["incomplete"], [{"path": "mcp.json", "reason": "linked_or_nonregular_file"}])
        self.assertEqual(self.cli(str(self.root), "--json", "--fail-on", "none", tool=risk.main)[0], 2)

    def test_linked_directory_not_followed_and_reported(self):
        self.write("AGENTS.md", "synthetic instructions")
        with tempfile.TemporaryDirectory() as external:
            (Path(external) / "mcp.json").write_text("not JSON", encoding="utf-8")
            try:
                (self.root / "linked").symlink_to(external, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("Directory symlinks unavailable")
            code, report = self.covered()
            self.assertEqual(code, 2)
            self.assertEqual(report["files_checked"], 1)
            self.assertEqual(report["incomplete"], [{"path": "linked", "reason": "linked_directory"}])
            self.assertEqual(report["findings"], [])
            self.assertFalse(risk.review(self.root)["coverage_complete"])

    def test_reparse_directory_is_omitted_in_every_discovery_mode(self):
        self.write("AGENTS.md", "synthetic instructions")
        self.write("normal/mcp.json", '{"mcpServers":{"demo":{"command":"demo-server"}}}')
        self.write("junction/mcp.json", "synthetic invalid JSON")
        junction = self.root / "junction"
        real_lstat = Path.lstat
        reparse = 0x400

        def lstat(path, *args, **kwargs):
            info = real_lstat(path, *args, **kwargs)
            if path == junction:
                # A local directory fixture stands in for Windows junction
                # metadata. It is not a real link or network location.
                return SimpleNamespace(st_mode=info.st_mode,
                                       st_file_attributes=reparse)
            return info

        with patch.object(stat, "FILE_ATTRIBUTE_REPARSE_POINT", reparse, create=True), patch.object(
                Path, "lstat", new=lstat):
            code, raw = self.cli(str(self.root), "--strict", "--json")
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(raw), {
                "version": core.__version__, "files_checked": 2, "findings": [],
            })
            legacy = doctor.diagnose(self.root)
            self.assertEqual(legacy["files_checked"], 2)
            self.assertEqual(legacy["diagnostics"], [])
            self.assertNotIn("coverage_complete", legacy)

            expected = [{"path": "junction", "reason": "linked_directory"}]
            code, covered = self.covered()
            self.assertEqual(code, 2)
            self.assertFalse(covered["coverage_complete"])
            self.assertEqual(covered["coverage"], {"files_checked": 2, "files_read": 2})
            self.assertEqual(covered["findings"], [])
            self.assertEqual(covered["incomplete"], expected)
            diagnosed = doctor.diagnose(self.root, require_coverage=True)
            self.assertFalse(diagnosed["coverage_complete"])
            self.assertEqual(diagnosed["coverage"], covered["coverage"])
            self.assertEqual(diagnosed["diagnostics"], [])
            self.assertEqual(diagnosed["incomplete"], expected)
            reviewed = risk.review(self.root)
            self.assertFalse(reviewed["coverage_complete"])
            self.assertEqual(reviewed["coverage"]["files_checked"], 2)
            self.assertEqual(reviewed["incomplete"], expected)

    def test_explicit_reparse_root_rejected_before_resolution_or_reads(self):
        directory = self.write("junction-root/mcp.json", "{}").parent
        file_path = self.write("mcp.json", "{}")
        real_lstat = Path.lstat
        reparse = 0x400

        def lstat(path, *args, **kwargs):
            info = real_lstat(path, *args, **kwargs)
            if path in (directory, file_path):
                return SimpleNamespace(st_mode=info.st_mode,
                                       st_file_attributes=reparse)
            return info

        checks = (
            core.audit,
            core._audit_with_coverage,
            doctor.diagnose,
            lambda path: doctor.diagnose(path, require_coverage=True),
            risk.review,
        )
        with patch.object(stat, "FILE_ATTRIBUTE_REPARSE_POINT", reparse, create=True), patch.object(
                Path, "lstat", new=lstat), patch.object(
                Path, "resolve", side_effect=AssertionError("Root resolution attempted")) as resolve, patch.object(
                core, "_walk_files") as walk, patch.object(core, "_read_snapshot") as read:
            for path in (directory, file_path):
                for check in checks:
                    with self.subTest(path=path.name, check=check.__name__):
                        with self.assertRaises(ValueError) as error:
                            check(path)
                        self.assertNotIn(str(path), str(error.exception))
            resolve.assert_not_called()
            walk.assert_not_called()
            read.assert_not_called()

    def test_directory_walk_error_visible_without_absolute_path(self):
        self.write("AGENTS.md", "synthetic instructions")
        real_walk = os.walk
        def walk_with_error(root, *args, **kwargs):
            yield from real_walk(root, *args, **kwargs)
            callback = kwargs.get("onerror")
            if callback:
                callback(PermissionError(13, "synthetic inaccessible directory", str(self.root / "unreadable")))
        with patch("configward.os.walk", side_effect=walk_with_error):
            code, report = self.covered()
            risk_report = risk.review(self.root)
        self.assertEqual(code, 2)
        self.assertEqual(report["incomplete"], [{"path": "unreadable", "reason": "directory_read_error"}])
        self.assertFalse(risk_report["coverage_complete"])
        self.assertNotIn(str(self.root), json.dumps(report))
        self.assertNotIn("synthetic inaccessible directory", json.dumps(report))

    def test_unreadable_or_oversized_is_incomplete_not_green(self):
        self.write("AGENTS.md", "ok")
        self.write("CLAUDE.md", "x" * (core.LIMIT + 1))
        (self.root / "mcp.json").write_bytes(b"\xff")
        code, report = self.covered()
        self.assertEqual(code, 2)
        self.assertEqual(report["coverage"], {"files_checked": 3, "files_read": 1})
        self.assertEqual(report["incomplete"], [
            {"path": "CLAUDE.md", "reason": "size_limit"},
            {"path": "mcp.json", "reason": "unreadable_file"},
        ])
        self.assertEqual([f["code"] for f in report["findings"]], ["SIZE", "READ"])

    def test_syntax_error_is_finding_not_coverage_failure(self):
        self.write("mcp.json", "{")
        code, report = self.covered()
        self.assertEqual(code, 1)
        self.assertTrue(report["coverage_complete"])
        self.assertEqual(report["findings"][0]["code"], "SYNTAX")

    def test_sarif_and_text_report_coverage_only_when_requested(self):
        code, raw = self.cli(str(self.root), "--sarif", "--require-coverage")
        self.assertEqual(code, 2)
        props = json.loads(raw)["runs"][0]["properties"]
        self.assertFalse(props["coverage_complete"])
        self.assertEqual(props["incomplete"], [{"path": ".", "reason": "no_supported_files"}])
        code, raw = self.cli(str(self.root), "--require-coverage")
        self.assertEqual(code, 2)
        self.assertIn("Coverage incomplete", raw)
        self.assertNotIn("properties", json.loads(self.cli(str(self.root), "--sarif")[1])["runs"][0])

    def test_alias_and_direct_file_remain_compatible(self):
        path = self.write("mcp.json", '{"mcpServers":{}}')
        args = [str(path), "--require-coverage", "--json", "--strict"]
        direct = self.cli(*args)
        routed = self.cli("--tool", "scan", *args)
        self.assertEqual(direct, routed)
        self.assertEqual(direct[0], 0)

    def test_supported_filename_used_as_directory_is_not_silently_green(self):
        self.write("AGENTS.md", "synthetic instructions")
        (self.root / "mcp.json").mkdir()
        code, report = self.covered()
        self.assertEqual(code, 2)
        self.assertEqual(report["incomplete"], [{"path": "mcp.json", "reason": "linked_or_nonregular_file"}])
        self.assertFalse(risk.review(self.root)["coverage_complete"])

    @unittest.skipUnless(hasattr(os, "mkfifo"), "FIFO unavailable")
    def test_nonregular_supported_leaf_never_opened(self):
        self.write("AGENTS.md", "synthetic instructions")
        path = self.root / "mcp.json"
        os.mkfifo(path)
        real_open = os.open
        def guard(file, *args, **kwargs):
            if Path(file) == path:
                self.fail("FIFO must not be opened")
            return real_open(file, *args, **kwargs)
        with patch("configward.os.open", side_effect=guard):
            code, report = self.covered()
        self.assertEqual(code, 2)
        self.assertEqual(report["incomplete"], [{"path": "mcp.json", "reason": "linked_or_nonregular_file"}])


if __name__ == "__main__":
    unittest.main()
