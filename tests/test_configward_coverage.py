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

    def test_toml_read_coverage_and_risk_assessment_have_distinct_exit_contracts(self):
        path = self.write(".codex/config.toml", "")
        valid = b'[mcp_servers.demo]\ncommand="placeholder"\nargs=["ordinary"]\n'
        malformed = b'[mcp_servers.demo]\ncommand="placeholder"\nargs=["ordinary",,]\n'
        cases = (
            ("valid", valid, 0, True, 1, [], 0, True, 1),
            ("malformed", malformed, 1, True, 1, ["SYNTAX"], 2, False, 0),
            ("unreadable-utf8", b"\xff", 2, False, 0, ["READ"], 2, False, 0),
        )
        for (label, data, read_exit, read_complete, files_read, codes,
             risk_exit, risk_complete, analyzed) in cases:
            path.write_bytes(data)
            for entrypoint, field in ((core.main, "findings"), (doctor.main, "diagnostics")):
                with self.subTest(case=label, tool=entrypoint.__module__):
                    code, raw = self.cli(str(self.root), "--require-coverage", "--json",
                                         tool=entrypoint)
                    report = json.loads(raw)
                    self.assertEqual(code, read_exit)
                    self.assertIs(report["coverage_complete"], read_complete)
                    self.assertEqual(report["coverage"], {"files_checked": 1, "files_read": files_read})
                    self.assertEqual([row["code"] for row in report[field]], codes)
                    self.assertEqual(report["incomplete"], [] if read_complete else [
                        {"path": ".codex/config.toml", "reason": "unreadable_file"}])
            # Risk assesses whether the server mapping can be reviewed, not
            # just whether the bytes were read. Disabling severity gates must
            # not convert an unassessed mapping into a successful review.
            for options in ([], ["--fail-on", "none"]):
                with self.subTest(case=label, tool="risk", options=options):
                    code, raw = self.cli(str(self.root), "--json", *options, tool=risk.main)
                    report = json.loads(raw)
                    self.assertEqual(code, risk_exit)
                    self.assertIs(report["coverage_complete"], risk_complete)
                    self.assertEqual(report["coverage"], {
                        "files_checked": 1, "mcp_files": 1, "mcp_files_analyzed": analyzed,
                        "servers_analyzed": analyzed, "invalid_entries": 0,
                    })
                    self.assertEqual(report["findings"], [])
                    self.assertEqual(report["incomplete"], [] if risk_complete else [
                        {"path": ".codex/config.toml", "reason": "no_reliable_server_mapping"}])
            self.assertEqual(path.read_bytes(), data)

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


class ExplicitInputKindTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
        return path

    def cli(self, tool, *args):
        output, error = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(error):
            try:
                code = tool(list(map(str, args)))
            except SystemExit as exc:
                code = exc.code
        return code, output.getvalue(), error.getvalue()

    def test_explicit_kind_review_one_arbitrary_filename_without_discovery(self):
        cases = (
            ("claude-mcp-preview.json", "mcp-json",
             '{"mcpServers":{"private-server":{"command":"demo","args":true}}}', ["ARGS"]),
            ("codex-mcp-preview.toml", "codex-toml",
             '[mcp_servers.private-server]\ncommand = "demo"\nenabled = "synthetic-private"\n',
             ["CODEX_OPTION_TYPE"]),
            ("editor-preview.jsonc", "vscode-jsonc",
             '{// comment\n"servers":{"private-server":{"command":"demo","args":true,},},}',
             ["ARGS"]),
            ("gemini-preview.json", "gemini-json", '{"general":{}}', []),
        )
        self.write(".mcp.json", "malformed unrelated configuration")
        for name, kind, raw, codes in cases:
            with self.subTest(kind=kind):
                path = self.write(name, raw)
                before = path.read_bytes()
                legacy, legacy_out, legacy_error = self.cli(core.main, path, "--json")
                self.assertEqual((legacy, legacy_out), (2, ""))
                self.assertIn("Unsupported configuration filename", legacy_error)
                with patch.object(core, "_walk_files", side_effect=AssertionError("unexpected discovery")), \
                        patch.object(core, "_read_snapshot", wraps=core._read_snapshot) as read:
                    code, output, error = self.cli(core.main, path, "--input-kind", kind,
                                                  "--require-coverage", "--strict", "--json")
                self.assertEqual((code, error), (int(bool(codes)), ""))
                read.assert_called_once_with(path, core.LIMIT)
                report = json.loads(output)
                self.assertTrue(report["coverage_complete"])
                self.assertEqual(report["coverage"], {"files_checked": 1, "files_read": 1})
                self.assertEqual([row["code"] for row in report["findings"]], codes)
                self.assertEqual({row["path"] for row in report["findings"]}, {name} if codes else set())
                self.assertNotIn("private-server", output)
                self.assertNotIn("synthetic-private", output)
                self.assertEqual(path.read_bytes(), before)
                self.assertEqual(self.cli(core.main, "--tool", "scan", path, "--input-kind", kind,
                                          "--require-coverage", "--strict", "--json"),
                                 (code, output, error))
        # Ordinary directory discovery still ignores all four custom filenames.
        code, output, _ = self.cli(core.main, self.root, "--require-coverage", "--json")
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(output)["coverage"], {"files_checked": 1, "files_read": 1})

    def test_same_supported_kind_preserves_exact_existing_reports(self):
        cases = (
            (".mcp.json", "mcp-json", '{"mcpServers":{"demo":{"command":"demo",},},}'),
            (".codex/config.toml", "codex-toml",
             '[mcp_servers.demo]\ncommand = "demo"\nenv_vars = [{name="DEMO_*"}]\n'),
            (".vscode/mcp.json", "vscode-jsonc",
             '{// comment\n"servers":{"demo":{"url":"http://example.invalid",},},}'),
            (".gemini/settings.json", "gemini-json", '{"general":{}}'),
        )
        variants = (
            (core.main, ("--require-coverage", "--strict", "--json")),
            (core.main, ("--require-coverage", "--sarif")),
            (core.main, ("--require-coverage",)),
            (doctor.main, ("--require-coverage", "--json")),
            (doctor.main, ("--require-coverage",)),
            (risk.main, ("--fail-on", "medium", "--json")),
            (risk.main, ("--fail-on", "medium")),
        )
        for name, kind, raw in cases:
            path = self.write(name, raw)
            before = path.read_bytes()
            for tool, flags in variants:
                with self.subTest(kind=kind, tool=tool.__module__, flags=flags):
                    legacy = self.cli(tool, path, *flags)
                    explicit = self.cli(tool, path, "--input-kind", kind, *flags)
                    self.assertEqual(explicit, legacy)
                    self.assertEqual(path.read_bytes(), before)

    def test_explicit_conflict_and_namespace_rejected_before_selected_metadata(self):
        known = self.write("mcp.json", '{"mcpServers":{}}')
        other = self.write("SKILL.md", "synthetic instructions")
        namespace_check = core._explicit_windows_namespace
        namespaces = (r"\\example.invalid\share\review.json", r"\\?\C:\review.json",
                      r"\\.\C:\review.json", r"\??\C:\review.json")
        for tool in (core.main, doctor.main, risk.main):
            for path, kind in ((known, "vscode-jsonc"), (other, "mcp-json")):
                with self.subTest(tool=tool.__module__, kind=kind), \
                        patch.object(Path, "lstat", side_effect=AssertionError("metadata accessed")), \
                        patch.object(core, "_read_snapshot", side_effect=AssertionError("file read")), \
                        patch.object(core, "_walk_files", side_effect=AssertionError("directory walked")):
                    code, output, error = self.cli(tool, path, "--input-kind", kind, "--json")
                    self.assertEqual((code, output), (2, ""))
                    self.assertIn("conflicts with the supported filename", error)
                    self.assertNotIn(str(path), error)
            for path in namespaces:
                with self.subTest(tool=tool.__module__, path=path), \
                        patch.object(core, "_explicit_windows_namespace",
                                     side_effect=lambda value: namespace_check(value, windows=True)), \
                        patch.object(Path, "lstat", side_effect=AssertionError("namespace metadata accessed")), \
                        patch.object(core, "_read_snapshot", side_effect=AssertionError("namespace read")):
                    code, output, error = self.cli(tool, path, "--input-kind", "mcp-json", "--json")
                    self.assertEqual((code, output), (2, ""))
                    self.assertIn("Select one local configuration file", error)
                    self.assertNotIn(path, error)
                    self.assertNotIn("example.invalid", error)

    def test_explicit_directory_refused_before_resolution_or_walk(self):
        self.write("custom/preview.json", '{"mcpServers":{}}')
        for tool in (core.main, doctor.main, risk.main):
            with self.subTest(tool=tool.__module__), \
                    patch.object(Path, "resolve", side_effect=AssertionError("directory resolved")), \
                    patch.object(core, "_walk_files", side_effect=AssertionError("directory walked")), \
                    patch.object(core, "_read_snapshot", side_effect=AssertionError("file read")):
                code, output, error = self.cli(tool, self.root / "custom",
                                               "--input-kind", "mcp-json", "--json")
                self.assertEqual((code, output), (2, ""))
                self.assertIn("one regular file", error)
                self.assertNotIn(str(self.root), error)

    def test_explicit_file_reparse_refused_before_resolution_or_read(self):
        path = self.write("preview.json", '{"mcpServers":{}}')
        actual_lstat = Path.lstat
        def reparse(item, *args, **kwargs):
            info = actual_lstat(item, *args, **kwargs)
            if item == path:
                return SimpleNamespace(st_mode=info.st_mode, st_file_attributes=1024)
            return info
        for tool in (core.main, doctor.main, risk.main):
            with self.subTest(tool=tool.__module__), \
                    patch.object(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 1024, create=True), \
                    patch.object(Path, "lstat", reparse), \
                    patch.object(Path, "resolve", side_effect=AssertionError("reparse resolved")), \
                    patch.object(core, "_read_snapshot", side_effect=AssertionError("file read")):
                code, output, error = self.cli(tool, path, "--input-kind", "mcp-json", "--json")
                self.assertEqual((code, output), (2, ""))
                self.assertIn("error:", error)
                self.assertNotIn(str(path), error)

    def test_explicit_symlink_refused_before_resolution_or_read(self):
        original = self.write("private.json", '{"mcpServers":{}}')
        path = self.root / "review.json"
        try:
            path.symlink_to(original)
        except (OSError, NotImplementedError):
            self.skipTest("local symlinks unavailable")
        for tool in (core.main, doctor.main, risk.main):
            with self.subTest(tool=tool.__module__), \
                    patch.object(Path, "resolve", side_effect=AssertionError("link resolved")), \
                    patch.object(core, "_read_snapshot", side_effect=AssertionError("file read")):
                code, output, error = self.cli(tool, path, "--input-kind", "mcp-json", "--json")
                self.assertEqual((code, output), (2, ""))
                self.assertIn("error:", error)
                self.assertNotIn(str(path), error)

    def assert_unreadable_explicit(self, path, finding, reason):
        for tool, flags in ((core.main, ("--require-coverage",)), (doctor.main, ("--require-coverage",)),
                            (risk.main, ("--fail-on", "none"))):
            with self.subTest(tool=tool.__module__), \
                    patch.object(core.os, "open", side_effect=AssertionError("unsafe leaf opened")):
                code, output, error = self.cli(tool, path, "--input-kind", "mcp-json", "--json", *flags)
            self.assertEqual((code, error), (2, ""))
            report = json.loads(output)
            self.assertFalse(report["coverage_complete"])
            if tool is risk.main:
                self.assertEqual(report["coverage"]["mcp_files_analyzed"], 0)
                self.assertEqual(report["incomplete"][0]["reason"], "no_reliable_server_mapping")
            else:
                self.assertEqual(report["coverage"], {"files_checked": 1, "files_read": 0})
                rows = report["findings"] if tool is core.main else report["diagnostics"]
                self.assertEqual([row["code"] for row in rows], [finding])
                self.assertEqual(report["incomplete"][0]["reason"], reason)
            self.assertNotIn(str(self.root), output)

    def test_explicit_oversized_leaf_still_not_opened(self):
        path = self.write("oversized-preview.json", b"x" * (core.LIMIT + 1))
        self.assert_unreadable_explicit(path, "SIZE", "size_limit")
        self.assertEqual(path.stat().st_size, core.LIMIT + 1)

    def test_explicit_hardlink_still_not_opened(self):
        original = self.write("private.json", '{"mcpServers":{}}')
        path = self.root / "hardlink-preview.json"
        try:
            os.link(original, path)
        except (OSError, NotImplementedError):
            self.skipTest("hard links unavailable")
        before = original.read_bytes()
        self.assert_unreadable_explicit(path, "READ", "unreadable_file")
        self.assertEqual(original.read_bytes(), before)
        self.assertEqual(path.read_bytes(), before)

    def test_resolved_known_filename_conflict_before_snapshot(self):
        actual = self.write(".codex/config.toml", '[mcp_servers.demo]\ncommand = "demo"\n')
        alias = self.root / "custom-review"
        try:
            alias.symlink_to(actual.parent, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("directory symlinks unavailable")
        before = actual.read_bytes()
        for tool in (core.main, doctor.main, risk.main):
            with self.subTest(tool=tool.__module__), \
                    patch.object(core, "_read_snapshot", side_effect=AssertionError("conflicting file read")):
                code, output, error = self.cli(tool, alias / "config.toml",
                                               "--input-kind", "mcp-json", "--json")
                self.assertEqual((code, output), (2, ""))
                self.assertIn("conflicts with the supported filename", error)
                self.assertNotIn(str(self.root), error)
        self.assertEqual(actual.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
