import ast
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import configward
from configward import audit
from configward_doctor import RULES, diagnose, main


class DoctorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write(self, name, raw):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw.encode("utf-8"))
        return path

    def cli(self, args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = main(args)
        return code, output.getvalue()

    def test_opt_in_coverage_matches_scanner_without_repeated_reads(self):
        path = self.write(".mcp.json", '{"mcpServers":{}}')
        import unittest.mock as mock
        before = path.read_bytes()
        with mock.patch.object(configward, "_read_snapshot", wraps=configward._read_snapshot) as reads:
            code, raw = self.cli([str(self.root), "--require-coverage", "--json"])
            self.assertEqual(reads.call_count, 1)
        self.assertEqual(code, 0)
        report = json.loads(raw)
        _, _, coverage = configward._audit_with_coverage(self.root)
        for key in coverage:
            self.assertEqual(report[key], coverage[key])
        legacy = diagnose(self.root)
        self.assertEqual({key: report[key] for key in legacy}, legacy)
        self.assertEqual(path.read_bytes(), before)

    def test_opt_in_incomplete_coverage_refuses_empty_or_unreadable_scope(self):
        for scenario in ("empty", "unreadable"):
            with self.subTest(scenario=scenario):
                if scenario == "unreadable":
                    self.write(".mcp.json", "x" * (configward.LIMIT + 1))
                code, raw = self.cli([str(self.root), "--require-coverage", "--json"])
                self.assertEqual(code, 2)
                report = json.loads(raw)
                _, _, coverage = configward._audit_with_coverage(self.root)
                self.assertFalse(report["coverage_complete"])
                for key in coverage:
                    self.assertEqual(report[key], coverage[key])

    def test_opt_in_linked_directory_is_incomplete_not_a_clean_diagnosis(self):
        path = self.write("scope/.mcp.json", '{"mcpServers":{}}')
        outside = self.write("outside/.mcp.json", '{"mcpServers":{}}').parent
        try:
            (path.parent / "linked").symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("directory symlinks are unavailable")
        code, raw = self.cli([str(path.parent), "--require-coverage", "--json"])
        self.assertEqual(code, 2)
        report = json.loads(raw)
        self.assertEqual(report["summary"]["errors"], 0)
        self.assertEqual(report["incomplete"], [{"path": "linked", "reason": "linked_directory"}])
        self.assertFalse(report["coverage_complete"])
        code, text = self.cli([str(path.parent), "--require-coverage"])
        self.assertEqual(code, 2)
        self.assertIn("Coverage incomplete: 1/1 attempted file(s) read.", text)
        self.assertIn('UNASSESSED "linked": linked_directory', text)

    def test_opt_in_complete_coverage_preserves_error_and_strict_exit(self):
        self.write(".mcp.json", '{"mcpServers":{"bad":{}}}')
        code, raw = self.cli([str(self.root), "--require-coverage", "--json"])
        self.assertEqual(code, 0)  # missing transport is a warning
        self.assertTrue(json.loads(raw)["coverage_complete"])
        code, raw = self.cli([str(self.root), "--require-coverage", "--strict", "--json"])
        self.assertEqual(code, 1)
        self.assertTrue(json.loads(raw)["coverage_complete"])
        self.write(".mcp.json", '{"mcpServers":')
        code, raw = self.cli([str(self.root), "--require-coverage", "--json"])
        self.assertEqual(code, 1)  # invalid syntax is an error, but read was complete
        self.assertTrue(json.loads(raw)["coverage_complete"])
        with self.assertRaises(SystemExit) as exc:
            self.cli(["--rule", "SECRET", "--require-coverage"])
        self.assertEqual(exc.exception.code, 2)

    def test_explicit_unknown_json_manual_preview_without_heal_export_hint(self):
        from unittest.mock import patch

        path = self.write("review-fragment.json", '{"mcpServers":{"demo":{"command":"demo",},},}')
        before = path.read_bytes()
        args = [str(path), "--input-kind", "mcp-json", "--require-coverage"]
        with patch.object(configward, "_read_snapshot", wraps=configward._read_snapshot) as read:
            errors = io.StringIO()
            with contextlib.redirect_stderr(errors):
                try:
                    code, raw = self.cli(args + ["--json"])
                except SystemExit as exc:
                    self.fail(f"Explicit review rejected with exit {exc.code}: {errors.getvalue()}")
        self.assertEqual(read.call_count, 1)
        self.assertEqual(code, 1)
        report = json.loads(raw)
        self.assertTrue(report["coverage_complete"])
        self.assertEqual(report["coverage"], {"files_checked": 1, "files_read": 1})
        self.assertEqual([item["code"] for item in report["diagnostics"]], ["SYNTAX"])
        self.assertEqual(report["repair_plans"][0]["status"], "preview_only")
        self.assertEqual(report["repair_plans"][0]["path"], "review-fragment.json")
        self.assertEqual(path.read_bytes(), before)
        code, text = self.cli(args)
        self.assertEqual(code, 1)
        self.assertIn("PREVIEW ONLY", text)
        self.assertNotIn("configward_heal", text)
        self.assertIn("No files modified.", text)
        known = self.write("mcp.json", before.decode("utf-8"))
        self.assertEqual(self.cli([str(known), "--input-kind", "mcp-json"]),
                         self.cli([str(known)]))
        self.assertIn("configward_heal", self.cli([str(known)])[1])

    def test_explicit_heal_hint_follows_resolved_name_without_extra_probe(self):
        from unittest.mock import patch

        raw = '{"mcpServers":{"demo":{"command":"demo",},},}'
        unsupported = self.write("ordinary-review/settings.json", raw)
        supported = self.write("profile/.gemini/settings.json", raw)
        lexical_known = self.root / ".gemini"
        lexical_unknown = self.root / "review-alias"
        try:
            lexical_known.symlink_to(unsupported.parent.resolve(), target_is_directory=True)
            lexical_unknown.symlink_to(supported.parent.resolve(), target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("directory symlinks unavailable")
        actual_resolve = Path.resolve
        for alias, actual, expected_hint in ((lexical_known, unsupported, False),
                                             (lexical_unknown, supported, True)):
            with self.subTest(expected_hint=expected_hint):
                before = actual.read_bytes()
                args = [str(alias / "settings.json"), "--input-kind", "gemini-json", "--require-coverage"]
                with patch.object(Path, "resolve", autospec=True, side_effect=actual_resolve) as resolve, \
                        patch.object(configward, "_read_snapshot", wraps=configward._read_snapshot) as read:
                    errors = io.StringIO()
                    with contextlib.redirect_stderr(errors):
                        try:
                            code, text = self.cli(args)
                        except SystemExit as exc:
                            self.fail(f"Explicit review rejected with exit {exc.code}: {errors.getvalue()}")
                self.assertEqual(code, 1)
                self.assertIn("PREVIEW ONLY", text)
                self.assertEqual("configward_heal" in text, expected_hint)
                self.assertEqual(resolve.call_count, 1)  # only the selected parent
                self.assertEqual(read.call_count, 1)
                self.assertEqual(actual.read_bytes(), before)
                _, raw_report = self.cli(args + ["--json"])
                report = json.loads(raw_report)
                self.assertNotIn("filename_kind", raw_report)
                self.assertNotIn("heal_hints", raw_report)
                self.assertEqual(report["repair_plans"][0]["status"], "preview_only")

    def test_input_kind_cannot_be_combined_with_rule_lookup(self):
        for flags in (["--rule", "SECRET"], ["--list-rules"]):
            with self.subTest(flags=flags):
                output, error = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(output), contextlib.redirect_stderr(error):
                    with self.assertRaises(SystemExit) as exc:
                        main(flags + ["--input-kind", "mcp-json", "--json"])
                self.assertEqual(exc.exception.code, 2)
                self.assertEqual(output.getvalue(), "")
                self.assertIn("cannot be combined with --input-kind", error.getvalue())

    def test_zero_file_text_warns_without_changing_stdout_or_exit(self):
        for unsupported in (False, True):
            if unsupported:
                self.write("custom.json", '{"mcpServers":{}}')
            for flags in ([], ["--strict"]):
                with self.subTest(unsupported=unsupported, flags=flags):
                    stdout, stderr = io.StringIO(), io.StringIO()
                    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                        code = main([str(self.root)] + flags)
                    self.assertEqual(code, 0)
                    self.assertEqual(stdout.getvalue(), "0 file(s); 0 error(s), 0 warning(s), 0 repair plan(s). No files modified.\n")
                    self.assertIn("No supported files checked", stderr.getvalue())
                    self.assertIn("--require-coverage", stderr.getvalue())

    def test_zero_file_json_and_rule_lookup_unchanged(self):
        for flags in ([str(self.root), "--json"], ["--list-rules", "--json"], ["--rule", "SECRET"]):
            with self.subTest(flags=flags):
                stdout, stderr = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                    code = main(flags)
                self.assertEqual(code, 0)
                self.assertEqual(stderr.getvalue(), "")
                if flags[0] == str(self.root):
                    self.assertEqual(json.loads(stdout.getvalue()), diagnose(self.root))

    def test_supported_file_does_not_warn_zero_files(self):
        self.write(".mcp.json", '{"mcpServers":{}}')
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main([str(self.root)])
        self.assertEqual(code, 0)
        self.assertIn("1 file(s)", stdout.getvalue())
        self.assertEqual(stderr.getvalue(), "")

    def test_rule_registry_covers_core_literal_codes(self):
        tree = ast.parse(Path(configward.__file__).read_text(encoding="utf-8"))
        codes = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                index = {"add": 0, "Finding": 1}.get(node.func.id)
                if index is not None and len(node.args) > index and isinstance(node.args[index], ast.Constant):
                    codes.add(node.args[index].value)
        self.assertEqual(codes, set(RULES))

    def test_explain_and_list_rules_without_scanning(self):
        code, raw = self.cli(["--rule", "SECRET", "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(raw)["rules"][0]["code"], "SECRET")
        self.assertIn("rotate", raw)
        code, raw = self.cli(["--list-rules", "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(len(json.loads(raw)["rules"]), len(RULES))

    def test_rule_lookup_survives_ascii_console_encoding(self):
        script = Path(configward.__file__).resolve()
        for encoding, delimiter in (("utf-8", " — "), ("ascii", " - ")):
            with self.subTest(encoding=encoding):
                proc = subprocess.run(
                    [sys.executable, "-S", str(script), "--tool", "doctor", "--rule", "SECRET"],
                    env={**os.environ, "PYTHONIOENCODING": encoding}, capture_output=True,
                    check=False, timeout=30)
                self.assertEqual(proc.returncode, 0)
                self.assertEqual(proc.stderr, b"")
                self.assertIn("SECRET" + delimiter + RULES["SECRET"].title, proc.stdout.decode(encoding))
                self.assertIn("Review:", proc.stdout.decode(encoding))

    def test_plan_coordinates_and_no_write(self):
        raw = '{\r\n  "mcpServers": {"demo":{"command":"demo",},},\r\n}'
        path = self.write(".mcp.json", raw)
        before = path.read_bytes()
        report = diagnose(path)
        self.assertEqual(report["files_checked"], 1)
        self.assertEqual(report["summary"], {"errors": 1, "warnings": 0, "repair_plans": 1})
        plan = report["repair_plans"][0]
        self.assertEqual(plan["status"], "preview_only")
        self.assertEqual(len(plan["edits"]), 3)
        lines = raw.splitlines(keepends=True)
        for edit in reversed(plan["edits"]):
            line = edit["line"] - 1
            column = edit["column"] - 1
            self.assertEqual(lines[line][column], ",")
            lines[line] = lines[line][:column] + lines[line][column + 1:]
        self.assertEqual(json.loads("".join(lines)), {"mcpServers": {"demo": {"command": "demo"}}})
        self.assertEqual(plan["remaining_codes"], [])
        self.assertEqual(path.read_bytes(), before)

    def test_plan_coordinates_follow_physical_lines_and_unicode_columns(self):
        lines = [
            "{",
            ' "mcpServers": {',
            '  "demo": {"command": "demo", "args": ["\U0001f680",],},',
            " },",
            "}",
        ]
        fixed = [
            "{",
            ' "mcpServers": {',
            '  "demo": {"command": "demo", "args": ["\U0001f680"]}',
            " }",
            "}",
        ]
        for endings in (("\n",) * 4, ("\r\n",) * 4, ("\r",) * 4,
                        ("\r", "\n", "\r\n", "\r")):
            with self.subTest(endings=endings):
                raw = "".join(line + end for line, end in zip(lines, endings)) + lines[-1]
                expected = "".join(line + end for line, end in zip(fixed, endings)) + fixed[-1]
                path = self.write(".mcp.json", "\ufeff" + raw)
                before = path.read_bytes()
                report = diagnose(path)
                self.assertEqual([(d["code"], d["line"]) for d in report["diagnostics"]],
                                 [("SYNTAX", 3)])
                plan = report["repair_plans"][0]
                self.assertEqual([edit["line"] for edit in plan["edits"]], [3, 3, 3, 4])
                self.assertEqual(plan["remaining_codes"], [])
                physical = raw.splitlines(keepends=True)
                for edit in reversed(plan["edits"]):
                    line = edit["line"] - 1
                    column = edit["column"] - 1
                    self.assertEqual(physical[line][column], ",")
                    physical[line] = physical[line][:column] + physical[line][column + 1:]
                self.assertEqual("".join(physical), expected)
                self.assertEqual(path.read_bytes(), before)

    def test_strings_are_not_changed(self):
        path = self.write(".mcp.json", '{"mcpServers":{"x":{"command":"demo","args":["a,}","/*literal*/","a\\"b",],},},}')
        plan = diagnose(path)["repair_plans"][0]
        self.assertEqual(len(plan["edits"]), 4)
        self.assertEqual(plan["remaining_codes"], [])

    def test_plan_does_not_hide_remaining_errors(self):
        path = self.write(".mcp.json", '{"mcpServers":{"demo":{"command":42,},},}')
        report = diagnose(path)
        self.assertEqual(report["repair_plans"][0]["remaining_codes"], ["TRANSPORT_VALUE"])

    def test_refuse_ambiguous_or_unrepairable_inputs(self):
        for raw in (
            '{"mcpServers":{},"mcpServers":{},}',
            '{"mcpServers":{,}}',
            '{"mcpServers":{},,}',
            '{"mcpServers":{} /* comment */,}',
            '{"mcpServers":{}, "broken": NaN,}',
            '{"mcpServers":{},"missing":,}',
            '{"mcpServers":{},"unterminated":"x,}',
            '[1,]',
        ):
            with self.subTest(raw=raw):
                path = self.write(".mcp.json", raw)
                self.assertEqual(diagnose(path)["repair_plans"], [])

    def test_secrets_and_config_values_are_not_echoed(self):
        fake = "ghp_" + "Z" * 30
        path = self.write(".mcp.json", '{"mcpServers":{},"note":"' + fake + '",}')
        code, output = self.cli([str(path), "--json"])
        self.assertEqual(code, 1)
        report = json.loads(output)
        self.assertEqual(report["repair_plans"], [])
        self.assertNotIn(fake, output)
        self.assertIn("SECRET", output)
        private = "private-command-value"
        path = self.write(".mcp.json", '{"mcpServers":{"x":{"command":"' + private + '",},},}')
        self.assertNotIn(private, json.dumps(diagnose(path)))

    def test_editor_jsonc_needs_no_trailing_comma_repair(self):
        path = self.write(".vscode/mcp.json", '{// editor\n"servers":{},}')
        report = diagnose(path)
        self.assertEqual(report["diagnostics"], [])
        self.assertEqual(report["repair_plans"], [])

    def test_maximum_repair_size(self):
        raw = '{"mcpServers":{},"items":[' + ",".join('{"x":1,}' for _ in range(101)) + ']}'
        path = self.write(".mcp.json", raw)
        self.assertEqual(diagnose(path)["repair_plans"], [])

    def test_existing_audit_and_doctor_agree(self):
        self.write("AGENTS.md", "")
        self.write(".mcp.json", "{}")
        self.write(".codex/config.toml", '[mcp_servers.demo]\ncommand = "demo"')
        checked, findings = audit(self.root)
        report = diagnose(self.root)
        self.assertEqual(checked, report["files_checked"])
        self.assertEqual([(f.path, f.code, f.line) for f in findings],
                         [(d["path"], d["code"], d["line"]) for d in report["diagnostics"]])

    def test_copy_review_hint_for_candidate_without_remaining_checks(self):
        command = "python -m configward_heal preview SOURCE DESTINATION"
        for raw in ('{"mcpServers":{"x":{"command":"demo",},},}',
                    '{"mcpServers":{"x":{"url":"http://example.invalid",},},}'):
            with self.subTest(raw=raw):
                path = self.write(".mcp.json", raw)
                original = path.read_bytes()
                code, text = self.cli([str(path)])
                self.assertEqual(code, 1)
                self.assertEqual(text.count(command), 1)
                self.assertIn("matching filename", text)
                self.assertIn("may refuse", text)
                self.assertIn("not approval", text)
                self.assertIn("No files modified", text)
                code, serialized = self.cli([str(path), "--json"])
                self.assertEqual(code, 1)
                self.assertEqual(json.loads(serialized), diagnose(path))
                self.assertNotIn(command, serialized)
                self.assertEqual(path.read_bytes(), original)
                self.assertEqual(list(self.root.iterdir()), [path])

    def test_copy_review_hint_omitted_when_no_viable_plan_or_coverage_incomplete(self):
        command = "python -m configward_heal preview SOURCE DESTINATION"
        for raw in ('{"mcpServers":{"x":{},},}', '{"mcpServers":{"x":{"command":"demo"}}}',
                    '{"mcpServers":'):
            path = self.write(".mcp.json", raw)
            _, text = self.cli([str(path)])
            self.assertNotIn(command, text)
        path = self.write(".mcp.json", '{"mcpServers":{"x":{"command":"demo",},},}')
        self.write("AGENTS.md", "x" * (configward.LIMIT + 1))
        code, text = self.cli([str(self.root), "--require-coverage"])
        self.assertEqual(code, 2)
        self.assertNotIn(command, text)
        self.assertEqual(path.read_text(encoding="utf-8"), '{"mcpServers":{"x":{"command":"demo",},},}')

    def test_warning_exit_codes_and_text(self):
        path = self.write(".mcp.json", "{}")
        code, output = self.cli([str(path)])
        self.assertEqual(code, 0)
        self.assertIn("No files modified", output)
        self.assertIn("Review:", output)
        code, _ = self.cli([str(path), "--strict"])
        self.assertEqual(code, 1)

    def test_read_and_size_findings_have_guidance(self):
        broken = self.root / ".mcp.json"
        broken.write_bytes(b"\xff")
        self.assertEqual(diagnose(broken)["diagnostics"][0]["code"], "READ")
        self.write("AGENTS.md", "x" * 1000001)
        report = diagnose(self.root)
        self.assertIn("SIZE", [d["code"] for d in report["diagnostics"]])
        self.assertTrue(all(d["guidance"]["action"] for d in report["diagnostics"]))


if __name__ == "__main__":
    unittest.main()
