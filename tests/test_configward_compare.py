"""Literal comparison regressions, including the first paired pilot's gap."""

import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import configward as core
import configward_compare as comparison
import configward_convert as convert
import configward_migrate as migration


def claude(servers, **other):
    return json.dumps({"mcpServers": servers, **other}, ensure_ascii=True)


def stdio(**values):
    return {"command": "demo-server", **values}


def remote(url="https://example.invalid/mcp", **values):
    return {"type": "http", "url": url, **values}


def by_name(report):
    return {row["server"]: row for row in report["servers"]}


class ComparisonTests(unittest.TestCase):
    def compare(self, left, right, source="claude", target="codex", **kwargs):
        return comparison.compare(left, right, source, target, **kwargs)

    def test_scanner_clean_but_old_url_and_missing_servers_detected(self):
        source = claude({"local": stdio(args=["--example"]),
                         "local-demo": stdio(args=["", "café", 'a"b', "C:\\demo\\path", "🚀"]),
                         "remote": remote()})
        target = ('model_reasoning_effort = "medium"\n'
                  '[mcp_servers.editor-index]\ncommand = "demo-index"\nenabled = false\n'
                  '[mcp_servers.remote]\nurl = "https://old.example.invalid/mcp"\n'
                  '[tui]\nanimations = false\n')
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / ".codex" / "config.toml"
            path.parent.mkdir()
            path.write_bytes(target.encode("utf-8"))
            count, findings = core.audit(path)
            self.assertEqual((count, findings), (1, []))
        report = self.compare(source, target, allow_target_extra=True)
        self.assertEqual(report["status"], "drift")
        self.assertTrue(report["coverage_complete"])
        self.assertEqual(report["summary"]["missing_target"], 2)
        self.assertEqual(report["summary"]["different"], 1)
        self.assertEqual(report["summary"]["ignored_extra"], 1)
        self.assertEqual(report["ignored_top_level_settings"]["target"], 2)
        self.assertEqual(by_name(report)["remote"]["fields"], ["url"])
        self.assertEqual(by_name(report)["editor-index"]["status"], "ignored-extra")
        self.assertNotIn("old.example.invalid", json.dumps(report))

    def test_portable_converter_round_trip_matches(self):
        source = claude({"stdio": stdio(args=["", "café", 'a"b', "C:\\demo\\path", "🚀"]),
                         "remote": remote()})
        codex = convert.convert_config(source, "claude", "codex")
        report = self.compare(source, codex)
        self.assertEqual(report["status"], "match")
        self.assertEqual(report["summary"]["matching"], 2)
        self.assertEqual(self.compare(codex, source, "codex", "claude")["status"], "match")

    def test_same_client_and_missing_empty_defaults_match(self):
        source = claude({"demo": stdio()})
        target = claude({"demo": stdio(type="stdio", args=[], env={})}, theme="example")
        report = self.compare(source, target, "claude", "claude")
        self.assertEqual(report["status"], "match")
        self.assertEqual(report["ignored_top_level_settings"]["target"], 1)

    def test_vscode_comments_trailing_commas_and_literal_maps_match_codex(self):
        editor = ('{\n// comments\n"servers":{"local":{"type":"stdio","command":"demo-server",'
                  '"args":["articles//draft","café",],"env":{"DEMO_MODE":"preview",},},'
                  '"remote":{"type":"http","url":"https://example.invalid/mcp",'
                  '"headers":{"Accept-Language":"fr-CA","X-Mode":"draft",},},},}\n')
        codex = ('[mcp_servers.local]\ncommand="demo-server"\nargs=["articles//draft","café"]\n'
                 '[mcp_servers.local.env]\nDEMO_MODE="preview"\n'
                 '[mcp_servers.remote]\nurl="https://example.invalid/mcp"\n'
                 '[mcp_servers.remote.http_headers]\nX-Mode="draft"\nAccept-Language="fr-CA"\n')
        report = self.compare(editor, codex, "vscode", "codex")
        self.assertEqual(report["status"], "match")
        self.assertEqual(report["summary"]["matching"], 2)
        self.assertEqual(self.compare(codex, editor, "codex", "vscode")["status"], "match")
        with self.assertRaises(comparison.CompareError):
            self.compare(editor.replace('"servers"', '"mcpServers"'), codex, "claude", "codex")

    def test_detect_all_supported_field_differences_without_exposing_values(self):
        source = claude({"local": stdio(args=["first", "second"], env={"PRIVATE_KEY_NAME": "PRIVATE_VALUE"}),
                         "remote": remote("https://reference.invalid/mcp",
                                          headers={"Private-Header": "PRIVATE_HEADER_VALUE"})})
        target = ('[mcp_servers.local]\ncommand="PRIVATE_COMMAND"\nargs=["second","first"]\n'
                  '[mcp_servers.local.env]\nPRIVATE_KEY_NAME="DIFFERENT_VALUE"\n'
                  '[mcp_servers.remote]\nurl="https://target.invalid/mcp"\n'
                  '[mcp_servers.remote.http_headers]\nPrivate-Header="DIFFERENT_HEADER"\n')
        report = self.compare(source, target)
        self.assertEqual(by_name(report)["local"]["fields"], ["command", "args", "env"])
        self.assertEqual(by_name(report)["remote"]["fields"], ["url", "headers"])
        for sensitive in ("PRIVATE_", "DIFFERENT_", "Private-Header", "reference.invalid", "target.invalid"):
            self.assertNotIn(sensitive, json.dumps(report))

    def test_literal_map_key_case_and_argument_order_are_not_normalized(self):
        source = claude({"demo": remote(headers={"X-Mode": "draft"})})
        target = '[mcp_servers.demo]\nurl="https://example.invalid/mcp"\n[mcp_servers.demo.http_headers]\nx-mode="draft"\n'
        self.assertEqual(by_name(self.compare(source, target))["demo"]["fields"], ["headers"])
        source = claude({"demo": stdio(args=["one", "two"])})
        target = '[mcp_servers.demo]\ncommand="demo-server"\nargs=["two","one"]\n'
        self.assertEqual(by_name(self.compare(source, target))["demo"]["fields"], ["args"])

    def test_transport_change_is_reported_without_incompatible_fields(self):
        report = self.compare(claude({"demo": stdio()}),
                              '[mcp_servers.demo]\nurl="https://example.invalid/mcp"\n')
        self.assertEqual(by_name(report)["demo"]["fields"], ["transport"])

    def test_target_extra_is_drift_unless_explicitly_out_of_scope(self):
        source = claude({"demo": stdio()})
        target = ('[mcp_servers.demo]\ncommand="demo-server"\n'
                  '[mcp_servers.extra]\ncommand="example"\nenabled=false\n')
        report = self.compare(source, target)
        self.assertEqual(report["status"], "drift")
        self.assertEqual(report["summary"]["extra_target"], 1)
        report = self.compare(source, target, allow_target_extra=True)
        self.assertEqual(report["status"], "match")
        self.assertEqual(report["scope"], "reference-server-subset")
        self.assertEqual(report["summary"]["ignored_extra"], 1)

    def test_shared_unsupported_fields_are_unassessed_even_when_equal(self):
        source = claude({"demo": stdio(enabled=False)})
        report = self.compare(source, source, "claude", "claude")
        self.assertEqual(report["status"], "incomplete")
        self.assertFalse(report["coverage_complete"])
        self.assertEqual(report["summary"]["matching"], 0)
        self.assertEqual(by_name(report)["demo"]["issues"], [
            {"side": "reference", "reason": "unsupported-client-specific-fields"},
            {"side": "target", "reason": "unsupported-client-specific-fields"},
        ])

    def test_literal_comparison_does_not_authorize_copying_maps(self):
        source = claude({"demo": stdio(env={"MODE": "synthetic-mode"})})
        target = ('[mcp_servers.demo]\ncommand="demo-server"\n'
                  '[mcp_servers.demo.env]\nMODE="synthetic-mode"\n')
        report = self.compare(source, target)
        self.assertEqual(report["status"], "match")
        self.assertNotIn("synthetic-mode", json.dumps(report))
        self.assertNotIn("MODE", json.dumps(report))
        with self.assertRaises(convert.ConversionError):
            convert.convert_config(source, "claude", "codex")
        with self.assertRaises((convert.ConversionError, migration.MigrationError)):
            migration.candidate_text(source, target)

    def test_empty_inheritance_is_convertible_but_not_comparison_coverage(self):
        source = claude({"demo": stdio()})
        target = '[mcp_servers.demo]\ncommand="demo-server"\nenv_vars=[]\n'
        portable = convert.convert_config(target, "codex", "claude")
        self.assertEqual(self.compare(source, portable, "claude", "claude")["status"],
                         "match")
        report = self.compare(source, target)
        self.assertEqual(report["status"], "incomplete")
        self.assertEqual(by_name(report)["demo"]["issues"],
                         [{"side": "target", "reason": "unsupported-client-specific-fields"}])
        with self.assertRaises(migration.MigrationError):
            migration.candidate_text(source, target)

    def test_extraction_and_migration_preserve_distinct_top_level_scope(self):
        source = claude({"demo": stdio()}, note="synthetic")
        target = ('setting="retain"\n[mcp_servers.demo]\ncommand="demo-server"\n'
                  '[mcp_servers.extra]\ncommand="example"\nenabled=false\n')
        with self.assertRaises(convert.ConversionError):
            convert.convert_config(source, "claude", "codex")
        self.assertEqual(self.compare(source, target)["status"], "drift")
        report = self.compare(source, target, allow_target_extra=True)
        self.assertEqual(report["status"], "match")
        self.assertEqual(report["ignored_top_level_settings"],
                         {"reference": 1, "target": 1})
        preview, candidate = migration.candidate_text(source, target)
        self.assertEqual(preview["status"], "no-change")
        self.assertEqual(preview["preserved_target_only_servers"], 1)
        self.assertEqual(preview["preserved_target_settings"], 1)
        self.assertEqual(candidate, target)

    def test_incomplete_preserves_other_confirmed_drift(self):
        source = claude({"bad": stdio(env={"TOKEN": "$" + "{TOKEN}"}),
                         "different": remote(), "missing": stdio()})
        target = ('[mcp_servers.bad]\ncommand="demo-server"\nenv_vars=["TOKEN"]\n'
                  '[mcp_servers.different]\nurl="https://old.example.invalid/mcp"\n')
        report = self.compare(source, target)
        self.assertEqual(report["status"], "incomplete")
        self.assertTrue(report["has_confirmed_drift"])
        self.assertEqual(report["summary"]["unassessed"], 1)
        self.assertEqual(report["summary"]["different"], 1)
        self.assertEqual(report["summary"]["missing_target"], 1)
        self.assertNotIn("TOKEN", json.dumps(report))

    def test_invalid_selected_entry_is_never_matching(self):
        bad = [
            42, stdio(args=[False]), stdio(args="bad"), stdio(env={"K": 123}),
            stdio(url="https://example.invalid"), stdio(type="http"),
            stdio(command=" "), remote(type="sse"),
            remote("https://user:pass@example.invalid/mcp"),
            remote("https://example.invalid/mcp?token=private"),
            remote(headers=["X-Mode: draft"]), stdio(args=["line\nbreak"]),
            stdio(args=["\ud800"]),
        ]
        for entry in bad:
            with self.subTest(entry=entry):
                source = claude({"demo": entry})
                result = self.compare(source, source, "claude", "claude")
                self.assertEqual(result["status"], "incomplete")
                self.assertEqual(result["summary"]["unassessed"], 1)

    def test_escaped_credential_in_selected_value_is_not_disclosed(self):
        fake = "ghp_" + "Z" * 30
        source = '{"mcpServers":{"demo":{"command":"demo-server","args":["\\u0067' + fake[1:] + '"]}}}'
        result = self.compare(source, source, "claude", "claude")
        self.assertEqual(result["status"], "incomplete")
        self.assertNotIn(fake, json.dumps(result))
        with self.assertRaises(comparison.CompareError) as error:
            self.compare(claude({"demo": stdio(args=[fake])}), "[mcp_servers]\n")
        self.assertNotIn(fake, str(error.exception))

    def test_decoded_credentials_cannot_hide_outside_comparison_scope(self):
        fake = "ghp_" + "Z" * 30
        escaped = r"\u0067" + fake[1:]
        valid = claude({"demo": stdio()})
        cases = [
            ("claude", valid[:-1] + ',"metadata":["' + escaped + '"]}'),
            ("claude", valid[:-1] + ',"' + escaped + '":true}'),
            ("vscode", '{"servers":{"demo":{"type":"stdio","command":"demo-server"}},'
             '/* synthetic */"metadata":{"value":"' + escaped + '"}}'),
            ("codex", 'metadata=["' + escaped + '"]\n[mcp_servers.demo]\ncommand="demo-server"\n'),
            ("claude", '{"mcpServers":{"demo":{"command":"demo-server"},'
             '"extra":{"command":"example","env":{"TOKEN":"' + escaped + '"}}}}'),
            ("codex", '[mcp_servers.demo]\ncommand="demo-server"\n'
             '[mcp_servers.extra]\ncommand="example"\n[mcp_servers.extra.env]\n'
             'TOKEN="' + escaped + '"\n'),
        ]
        for kind, raw in cases:
            for scope in (False, True):
                with self.subTest(kind=kind, scope=scope):
                    with self.assertRaises(comparison.CompareError) as err:
                        self.compare(valid, raw, "claude", kind, allow_target_extra=scope)
                    self.assertNotIn(fake, str(err.exception))
        # A no-change migration does not write or return a candidate when
        # an ignored target field contains a known decoded marker.
        with self.assertRaises(comparison.CompareError):
            migration.candidate_text(valid, cases[-1][1])

    def test_ambiguous_or_invalid_root_syntax_and_limits(self):
        invalid = [
            '{"mcpServers":{},"mcpServers":{}}',
            '{"mcpServers":{},"servers":{}}',
            '{"mcpServers":{"demo":{"command":"a","command":"b"}}}',
            '{"mcpServers":{},"n":NaN}',
            '{"mcpServers":[]}', '{"other":1}', '{"mcpServers":{},}',
            claude({"x.y": stdio()}), claude({"x" * 129: stdio()}),
            claude({f"x{i}": stdio() for i in range(257)}), " " * (core.LIMIT + 1),
        ]
        for text in invalid:
            with self.subTest(case=text[:70]), self.assertRaises(comparison.CompareError):
                self.compare(text, "[mcp_servers]\n")
        with self.assertRaises(comparison.CompareError):
            self.compare(claude({}), '[mcp_servers.demo]\ncommand="a"\ncommand="b"\n')
        with self.assertRaises(comparison.CompareError):
            self.compare(claude({}), "[mcp_servers]\n", allow_target_extra=1)

    def test_empty_maps_and_deterministic_order(self):
        self.assertEqual(self.compare(claude({}), "[mcp_servers]\n")["status"], "match")
        source = claude({"z": stdio(), "a": stdio()})
        target = '[mcp_servers.a]\ncommand="demo-server"\n[mcp_servers.z]\ncommand="demo-server"\n'
        report = self.compare(source, target)
        self.assertEqual([x["server"] for x in report["servers"]], ["a", "z"])
        self.assertEqual(report, self.compare(source, target))

    def test_cli_exit_codes_and_read_only_dispatch(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, target = root / ".mcp.json", root / "config.toml"
            source.write_bytes(claude({"demo": remote()}).encode("utf-8"))
            args = ["--from", "claude", "--to", "codex", str(source), str(target)]
            for data, expected, status in (
                ('[mcp_servers.demo]\nurl="https://example.invalid/mcp"\n', 0, "match"),
                ('[mcp_servers.demo]\nurl="https://old.example.invalid/mcp"\n', 1, "drift"),
                ('[mcp_servers.demo]\nurl="https://example.invalid/mcp"\nenabled=false\n', 2, "incomplete"),
            ):
                target.write_bytes(data.encode("utf-8"))
                before = source.read_bytes(), target.read_bytes()
                out, err = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), \
                     patch("subprocess.Popen", side_effect=AssertionError("Process launched")), \
                     patch("socket.getaddrinfo", side_effect=AssertionError("Network requested")):
                    code = core.main(["--tool", "compare", *args])
                self.assertEqual((code, err.getvalue()), (expected, ""))
                self.assertEqual(json.loads(out.getvalue())["status"], status)
                self.assertEqual((source.read_bytes(), target.read_bytes()), before)
            target.write_bytes(b"not valid TOML")
            with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(comparison.main(args), 2)
            self.assertEqual(out.getvalue(), "")

    def test_cli_rejects_both_windows_namespaces_before_path_or_read(self):
        check = core._explicit_windows_namespace
        namespaces = (
            r"\\example.invalid\share\review.json",
            "//example.invalid/share/review.json",
            r"\/example.invalid\share\review.json",
            r"\\?\UNC\example.invalid\share\review.json",
            r"\\?\C:\review.json",
            r"\\.\C:\review.json",
            r"\??\C:\review.json",
        )
        for namespace in namespaces:
            for reference, target in ((namespace, "target.toml"), ("reference.json", namespace)):
                args = ["--from", "claude", "--to", "codex", reference, target]
                for dispatch in (False, True):
                    with self.subTest(reference=reference, target=target, dispatch=dispatch), \
                         patch.object(core, "_explicit_windows_namespace",
                                      side_effect=lambda value: check(value, windows=True)), \
                         patch.object(comparison, "Path", side_effect=AssertionError("Selected Path constructed")), \
                         patch.object(comparison.gate, "_read", side_effect=AssertionError("Selected file read")), \
                         patch.object(Path, "lstat", side_effect=AssertionError("Selected metadata read")), \
                         patch.object(Path, "is_file", side_effect=AssertionError("Selected metadata read")), \
                         contextlib.redirect_stdout(io.StringIO()) as out, \
                         contextlib.redirect_stderr(io.StringIO()) as err:
                        code = core.main(["--tool", "compare", *args]) if dispatch else comparison.main(args)
                        self.assertEqual((code, out.getvalue(), err.getvalue()),
                                         (2, "", "ConfigWard compare: Choose local input files for comparison.\n"))

    def test_cli_local_path_and_non_windows_lexical_behavior_unchanged(self):
        check = core._explicit_windows_namespace
        reference_text = claude({"demo": remote()})
        target_text = '[mcp_servers.demo]\nurl="https://example.invalid/mcp"\n'
        expected = json.dumps(self.compare(reference_text, target_text), ensure_ascii=True, indent=2) + "\n"
        for windows, reference, target in (
            (True, "reference.json", r"C:\review\target.toml"),
            (True, r"D:\review\reference.json", "target.toml"),
            (False, "//example.invalid/share/reference.json", "target.toml"),
        ):
            with self.subTest(windows=windows, reference=reference, target=target), \
                 patch.object(core, "_explicit_windows_namespace",
                              side_effect=lambda value: check(value, windows=windows)), \
                 patch.object(comparison.gate, "_read",
                              side_effect=[reference_text.encode(), target_text.encode()]) as reader, \
                 contextlib.redirect_stdout(io.StringIO()) as out, \
                 contextlib.redirect_stderr(io.StringIO()) as err:
                code = comparison.main(["--from", "claude", "--to", "codex", reference, target])
            self.assertEqual((code, out.getvalue(), err.getvalue()), (0, expected, ""))
            self.assertEqual([call.args for call in reader.call_args_list],
                             [(Path(reference), core.LIMIT), (Path(target), core.LIMIT)])

    def test_cli_rejects_nonregular_or_hardlinked_leaf(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source.json"
            target = root / "target.toml"
            source.write_bytes(claude({}).encode())
            args = ["--from", "claude", "--to", "codex", str(source), str(target)]
            target.mkdir()
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(comparison.main(args), 2)
            target.rmdir()
            target.write_bytes(b"[mcp_servers]\n")
            link = root / "copy.json"
            try:
                os.link(source, link)
            except (OSError, NotImplementedError):
                return
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(comparison.main(args), 2)


if __name__ == "__main__":
    unittest.main()
