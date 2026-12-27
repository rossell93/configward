import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from configward_risk import RULES, main, review


CASES = json.loads((Path(__file__).resolve().parent / "risk-cases.json").read_text(encoding="utf-8"))


class RiskTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write(self, name, raw):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(raw, encoding="utf-8")
        return path

    def json_entry(self, entry):
        return self.write(".mcp.json", json.dumps({"mcpServers": {"demo": entry}}))

    def cli(self, args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = main(args)
        return code, output.getvalue()

    def explicit_cli(self, args):
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            try:
                return self.cli(args)
            except SystemExit as exc:
                self.fail(f"Explicit review rejected with exit {exc.code}: {errors.getvalue()}")

    def test_explicit_selected_codex_fragment_reuses_structured_risk_rules(self):
        path = self.write("codex-mcp-preview.toml",
                          '[mcp_servers.private-server]\ncommand = "demo"\n'
                          'env_vars = [{name="SYNTHETIC_*",source="remote"}]\n')
        before = path.read_bytes()
        code, raw = self.explicit_cli([str(path), "--input-kind", "codex-toml", "--fail-on", "medium", "--json"])
        report = json.loads(raw)
        self.assertEqual(code, 1)
        self.assertTrue(report["coverage_complete"])
        self.assertEqual(report["coverage"]["servers_analyzed"], 1)
        self.assertEqual([row["code"] for row in report["findings"]], ["MCP_WILDCARD_ENV"])
        self.assertNotIn("private-server", raw)
        self.assertNotIn("SYNTHETIC_", raw)
        self.assertEqual(path.read_bytes(), before)

    def test_explicit_selected_jsonc_and_optional_mappings_preserve_risk_semantics(self):
        cases = (
            ("vscode-jsonc", '{// comment\n"servers":{"demo":{"url":"http://example.invalid",},},}',
             True, 1, ["MCP_HTTP_REMOTE"], 1),
            ("gemini-json", '{"general":{}}', True, 0, [], 0),
            ("codex-toml", 'model = "example"\n', True, 0, [], 0),
            ("mcp-json", '{"general":{}}', False, 0, [], 2),
            ("vscode-jsonc", '{"general":{},}', False, 0, [], 2),
        )
        for kind, raw, complete, count, codes, expected_exit in cases:
            with self.subTest(kind=kind):
                path = self.write("local-review-fragment", raw)
                before = path.read_bytes()
                code, output = self.explicit_cli([str(path), "--input-kind", kind, "--fail-on", "medium", "--json"])
                report = json.loads(output)
                self.assertEqual(code, expected_exit)
                self.assertEqual(report["coverage_complete"], complete)
                self.assertEqual(report["coverage"]["servers_analyzed"], count)
                self.assertEqual([row["code"] for row in report["findings"]], codes)
                self.assertNotIn("example.invalid", output)
                self.assertEqual(path.read_bytes(), before)

    def test_input_kind_cannot_be_combined_with_rule_listing(self):
        output, error = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(error):
            with self.assertRaises(SystemExit) as exc:
                main(["--input-kind", "mcp-json", "--list-rules", "--json"])
        self.assertEqual(exc.exception.code, 2)
        self.assertEqual(output.getvalue(), "")
        self.assertIn("cannot be combined with --input-kind", error.getvalue())

    def test_labeled_risk_corpus(self):
        for case in CASES:
            with self.subTest(case=case["name"]):
                report = review(self.json_entry(case["entry"]))
                self.assertTrue(report["coverage_complete"])
                self.assertEqual(sorted(f["code"] for f in report["findings"]), case["expected"])

    def test_privileged_container_after_literal_name_is_reviewed(self):
        cases = (
            ("docker", ["run", "--name", "synthetic-demo", "--privileged", "example.invalid/demo"], True),
            ("podman", ["create", "--name=synthetic-demo", "--privileged=true", "example.invalid/demo"], True),
            ("docker", ["container", "run", "--name=synthetic-demo", "--privileged", "example.invalid/demo"], True),
            ("docker", ["container", "create", "--privileged", "example.invalid/demo"], True),
            ("docker", ["run", "--name", "synthetic-demo", "example.invalid/demo", "--privileged"], False),
            ("docker", ["run", "--name=--privileged", "example.invalid/demo"], False),
            ("docker", ["run", "--name", "--privileged", "example.invalid/demo"], False),
            ("docker", ["run", "--name", "synthetic-demo", "--", "example.invalid/demo", "--privileged"], False),
            ("docker", ["run", "--unknown", "value", "--privileged", "example.invalid/demo"], False),
            ("podman", ["run", "--name", "synthetic-demo", "--privileged=false", "example.invalid/demo"], False),
            ("docker", ["run", "--rm", "--privileged", "example.invalid/demo"], True),
            ("docker", ["container", "exec", "--privileged", "example.invalid/demo"], False),
        )
        for command, args, expected in cases:
            with self.subTest(command=command, args=args):
                path = self.json_entry({"command": command, "args": args})
                before = path.read_bytes()
                code, raw = self.cli([str(path), "--json"])
                report = json.loads(raw)
                self.assertTrue(report["coverage_complete"])
                self.assertEqual(code, int(expected))
                self.assertEqual([f["code"] for f in report["findings"]],
                                 ["MCP_PRIVILEGED_CONTAINER"] if expected else [])
                self.assertNotIn("synthetic-demo", raw)
                self.assertNotIn("example.invalid/demo", raw)
                self.assertEqual(path.read_bytes(), before)

    def test_dynamic_endpoint_suffix_does_not_hide_literal_userinfo(self):
        cases = (
            ("https://demo:synthetic-value@example.invalid/${ROUTE}", True),
            ("https://demo:synthetic-value@example.invalid/mcp?route=%ROUTE%", True),
            ("https://demo:synthetic-value@example.invalid/mcp#${FRAGMENT}", True),
            ("https://${TOKEN}@example.invalid/mcp", False),
            ("https://demo:${TOKEN}@${HOST}/mcp", False),
            ("https://demo:synthetic-value@${HOST}/mcp", False),
            ("https://example.invalid/${ROUTE}", False),
            ("https://demo:synthetic-value@example.invalid:bad/${ROUTE}", False),
        )
        for url, expected in cases:
            with self.subTest(case=url):
                path = self.json_entry({"url": url})
                original = path.read_bytes()
                code, raw = self.cli([str(path), "--json"])
                report = json.loads(raw)
                self.assertTrue(report["coverage_complete"])
                self.assertEqual(code, int(expected))
                self.assertEqual([f["code"] for f in report["findings"]],
                    ["MCP_ENDPOINT_REVIEW", "MCP_URL_USERINFO"] if expected
                    else ["MCP_ENDPOINT_REVIEW"])
                self.assertNotIn(url, raw)
                self.assertNotIn("synthetic-value", raw)
                self.assertEqual(path.read_bytes(), original)

    def test_dynamic_suffix_does_not_hide_literal_remote_http(self):
        cases = (
            ("http://example.invalid/${ROUTE}", ["MCP_ENDPOINT_REVIEW", "MCP_HTTP_REMOTE"], 1),
            ("http://192.0.2.1/mcp?route=%ROUTE%", ["MCP_ENDPOINT_REVIEW", "MCP_HTTP_REMOTE"], 1),
            ("http://[2001:db8::1]/mcp#${FRAGMENT}", ["MCP_ENDPOINT_REVIEW", "MCP_HTTP_REMOTE"], 1),
            ("http://demo:synthetic-value@example.invalid/${ROUTE}",
             ["MCP_ENDPOINT_REVIEW", "MCP_HTTP_REMOTE", "MCP_URL_USERINFO"], 1),
            ("http://localhost/${ROUTE}", ["MCP_ENDPOINT_REVIEW"], 0),
            ("http://127.0.0.1/${ROUTE}", ["MCP_ENDPOINT_REVIEW"], 0),
            ("http://[::1]/${ROUTE}", ["MCP_ENDPOINT_REVIEW"], 0),
            ("https://example.invalid/${ROUTE}", ["MCP_ENDPOINT_REVIEW"], 0),
            ("http://${HOST}/mcp", ["MCP_ENDPOINT_REVIEW"], 0),
            ("http://example.invalid:bad/${ROUTE}", ["MCP_ENDPOINT_REVIEW"], 0),
            ("http://example.invalid/mcp", ["MCP_HTTP_REMOTE"], 1),
        )
        for url, expected, exit_code in cases:
            with self.subTest(case=url):
                path = self.json_entry({"url": url})
                original = path.read_bytes()
                code, raw = self.cli([str(path), "--fail-on", "medium", "--json"])
                report = json.loads(raw)
                self.assertTrue(report["coverage_complete"])
                self.assertEqual(code, exit_code)
                self.assertEqual([f["code"] for f in report["findings"]], expected)
                self.assertNotIn(url, raw)
                self.assertNotIn("synthetic-value", raw)
                self.assertEqual(path.read_bytes(), original)

    def test_codex_structured_environment_wildcard_review(self):
        import configward as core

        # The existing Scanner checks names/source, not extra fields.
        # Wildcard-like text is a review indicator, not an expansion claim.
        cases = (
            ('["SYNTHETIC_*"]', True, True),
            ('[{ name = "SYNTHETIC_*" }]', True, True),
            ('[{ name = "SYNTHETIC_*", source = "local" }]', True, True),
            ('[{ name = "SYNTHETIC_*", source = "remote" }]', True, True),
            ('[{ name = "SYNTHETIC_*", extra = false }]', True, True),
            ('["SYNTHETIC_MODE", { name = "SYNTHETIC_*" }]', True, True),
            ('["SYNTHETIC_*", { name = "SYNTHETIC_*" }]', True, True),
            ('[{ name = "SYNTHETIC_MODE", source = "remote" }]', False, True),
            ('[{ name = "SYNTHETIC_MODE", extra = "SYNTHETIC_*" }]', False, True),
            ('[{ name = "SYNTHETIC_*", source = "unexpected" }]', False, False),
            ('[{ name = "SYNTHETIC_*", source = 3 }]', False, False),
            ('[{ name = 3, extra = "SYNTHETIC_*" }]', False, False),
            ('[{ source = "local", extra = "SYNTHETIC_*" }]', False, False),
            ('["SYNTHETIC_*", { name = 3 }]', True, False),
            ('{ name = "SYNTHETIC_*" }', False, False),
            ('[]', False, True),
        )
        for inherited, expected_risk, valid_shape in cases:
            with self.subTest(inherited=inherited):
                path = self.write(".codex/config.toml",
                    '[mcp_servers.synthetic-private-server]\ncommand = "demo"\nenv_vars = '
                    + inherited + "\n")
                before = path.read_bytes()
                checked, diagnostics = core.audit(path)
                self.assertEqual(checked, 1)
                self.assertEqual([f.code for f in diagnostics],
                                 [] if valid_shape else ["CODEX_CONNECTION_TYPE"])
                code, raw = self.cli([str(path), "--fail-on", "medium", "--json"])
                report = json.loads(raw)
                self.assertTrue(report["coverage_complete"])
                self.assertEqual(code, int(expected_risk))
                self.assertEqual([f["code"] for f in report["findings"]],
                                 ["MCP_WILDCARD_ENV"] if expected_risk else [])
                self.assertEqual(report["summary"]["medium"], int(expected_risk))
                self.assertNotIn("SYNTHETIC_", raw)
                self.assertNotIn("synthetic-private-server", raw)
                self.assertEqual(path.read_bytes(), before)

    def test_structured_environment_review_remains_codex_only(self):
        cases = (
            ([{"name": "SYNTHETIC_*", "source": "remote"}], False),
            (["SYNTHETIC_*", {"name": "SYNTHETIC_MODE"}], True),
            (["SYNTHETIC_MODE", {"name": "SYNTHETIC_*"}], False),
        )
        for inherited, expected in cases:
            with self.subTest(inherited=inherited):
                path = self.json_entry({"command": "demo", "env_vars": inherited})
                code, raw = self.cli([str(path), "--fail-on", "medium", "--json"])
                report = json.loads(raw)
                self.assertTrue(report["coverage_complete"])
                self.assertEqual(code, int(expected))
                self.assertEqual([f["code"] for f in report["findings"]],
                                 ["MCP_WILDCARD_ENV"] if expected else [])
                self.assertNotIn("SYNTHETIC_", raw)

    def test_jsonc_and_toml_and_optional_gemini(self):
        self.write(".vscode/mcp.json", '{// editor\n"servers":{"x":{"url":"http://example.invalid",},},}')
        self.write(".codex/config.toml", '[mcp_servers.demo]\ncommand = "npx"\nargs = ["demo"]')
        self.write(".gemini/settings.json", '{"general":{}}')
        result = review(self.root)
        self.assertTrue(result["coverage_complete"])
        self.assertEqual(result["coverage"]["mcp_files_analyzed"], 3)
        self.assertEqual(result["coverage"]["servers_analyzed"], 2)
        self.assertEqual(sorted(f["code"] for f in result["findings"]),
                         ["MCP_HTTP_REMOTE", "MCP_UNPINNED_PACKAGE"])

    def test_never_echo_source_values_or_server_names(self):
        name = "private-server-name"
        secret = "synthetic-private-value"
        endpoint = "https://demo:" + secret + "@example.invalid"
        path = self.write(".mcp.json", json.dumps({"mcpServers": {
            name: {"url": endpoint, "headers": {"Authorization": secret}},
        }}))
        code, raw = self.cli([str(path), "--json"])
        self.assertEqual(code, 1)
        for value in (name, secret, endpoint):
            self.assertNotIn(value, raw)
        self.assertEqual(json.loads(raw)["findings"][0]["server_ordinal"], 1)

    def test_no_server_execution_network_or_file_writes(self):
        path = self.json_entry({"command": "bash", "args": ["-c", "echo demo"]})
        before = path.read_bytes()
        with patch("subprocess.Popen", side_effect=AssertionError("process launched")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("DNS queried")), \
             patch("socket.create_connection", side_effect=AssertionError("network connection")):
            report = review(path)
        self.assertEqual(report["findings"][0]["code"], "MCP_SHELL_COMMAND")
        self.assertEqual(path.read_bytes(), before)

    def test_risk_reuses_strict_parser_for_json_and_normalized_jsonc(self):
        import configward as core
        import configward_risk as risk

        cases = (
            ("json", '{"mcpServers":{"demo":{"command":"demo"}}}',
             {"demo": {"command": "demo"}}),
            ("jsonc", '{// comment\n"servers":{"demo":{"command":"demo",},},}',
             {"demo": {"command": "demo"}}),
            ("gemini", '{"mcpServers":{"demo":{"command":"demo"}}}',
             {"demo": {"command": "demo"}}),
            ("json", '{"mcpServers":{},"mcpServers":{}}', None),
            ("json", '{"mcpServers":{"demo":{"value":NaN}}}', None),
            ("json", '{"mcpServers":' + '[' * 130 + '0' + ']' * 130 + '}', None),
        )
        for kind, raw, expected in cases:
            with self.subTest(kind=kind, raw=raw[:64]):
                snapshot = core._Inspection("synthetic", kind, (), raw)
                with patch.object(risk, "_parse_strict_json", create=True,
                                  wraps=core._parse_strict_json) as parser:
                    self.assertEqual(risk._server_map(snapshot), expected)
                    normalized = core._normalize_jsonc(raw) if kind == "jsonc" else raw
                    parser.assert_called_once_with(normalized)

    def test_incomplete_inputs_do_not_pass(self):
        for raw in ('{', '{"mcpServers":{},"mcpServers":{}}', '{"mcpServers":null}', '{}'):
            with self.subTest(raw=raw):
                path = self.write(".mcp.json", raw)
                code, output = self.cli([str(path), "--fail-on", "none", "--json"])
                self.assertEqual(code, 2)
                self.assertFalse(json.loads(output)["coverage_complete"])

    def test_invalid_entry_is_reported_as_incomplete(self):
        path = self.write(".mcp.json", '{"mcpServers":{"bad":false,"good":{"command":"demo"}}}')
        report = review(path)
        self.assertFalse(report["coverage_complete"])
        self.assertEqual(report["coverage"]["invalid_entries"], 1)
        self.assertEqual(report["coverage"]["servers_analyzed"], 1)

    def test_read_coverage_does_not_imply_risk_mapping_coverage(self):
        from configward import main as core_main
        from configward_doctor import main as doctor_main

        path = self.json_entry(False)
        before = path.read_bytes()
        for entrypoint in (core_main, doctor_main):
            with self.subTest(entrypoint=entrypoint.__module__):
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    code = entrypoint([str(path), "--require-coverage", "--json"])
                report = json.loads(output.getvalue())
                self.assertEqual(code, 1)  # structure is invalid, but the file was read
                self.assertTrue(report["coverage_complete"])
                self.assertEqual(report["coverage"], {"files_checked": 1, "files_read": 1})
        code, output = self.cli([str(path), "--fail-on", "none", "--json"])
        risk = json.loads(output)
        self.assertEqual(code, 2)  # disabling severity gates cannot bypass coverage
        self.assertFalse(risk["coverage_complete"])
        self.assertEqual(risk["coverage"]["invalid_entries"], 1)
        self.assertEqual(risk["coverage"]["servers_analyzed"], 0)
        self.assertEqual(path.read_bytes(), before)

    def test_read_and_size_failures(self):
        self.write("AGENTS.md", "x" * 1000001)
        (self.root / ".mcp.json").write_bytes(b"\xff")
        report = review(self.root)
        self.assertFalse(report["coverage_complete"])
        self.assertEqual(len(report["incomplete"]), 2)

    def test_empty_directory_is_incomplete(self):
        self.assertEqual(self.cli([str(self.root), "--json"])[0], 2)

    def test_credential_patterns_in_markdown(self):
        fake = "ghp_" + "Z" * 30
        path = self.write("AGENTS.md", "Instructions\n" + fake)
        code, output = self.cli([str(path), "--json"])
        self.assertEqual(code, 1)
        report = json.loads(output)
        self.assertEqual(report["findings"][0]["code"], "CREDENTIAL_PATTERN")
        self.assertEqual(report["findings"][0]["line"], 2)
        self.assertNotIn(fake, output)

    def test_thresholds(self):
        path = self.json_entry({"url": "http://example.invalid/mcp"})
        self.assertEqual(self.cli([str(path)])[0], 0)
        self.assertEqual(self.cli([str(path), "--fail-on", "medium"])[0], 1)
        self.assertEqual(self.cli([str(path), "--fail-on", "low"])[0], 1)
        self.assertEqual(self.cli([str(path), "--fail-on", "none"])[0], 0)

    def test_rule_registry_and_corpus_coverage(self):
        code, raw = self.cli(["--list-rules", "--json"])
        self.assertEqual(code, 0)
        self.assertEqual({r["code"] for r in json.loads(raw)["rules"]}, set(RULES))
        self.assertEqual({code for case in CASES for code in case["expected"]} | {"CREDENTIAL_PATTERN"}, set(RULES))


if __name__ == "__main__":
    unittest.main()
