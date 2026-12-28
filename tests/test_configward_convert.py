import contextlib
import io
import json
import tempfile
import tomllib
import unittest
from pathlib import Path
import os
import stat
from types import SimpleNamespace
from unittest.mock import patch

import configward_quality_gate as gate
from configward import LIMIT

import configward as core
import configward_convert as converter
import configward_compare as comparison
import configward_heal as heal

from configward_convert import ConversionError, convert_config, main


def claude(entry, name="demo"):
    return json.dumps({"mcpServers": {name: entry}})


class ConverterTests(unittest.TestCase):
    def test_round_trip_stdio_and_http(self):
        source = {"mcpServers": {
            "local-demo": {"type": "stdio", "command": "demo-server",
                           "args": ["", "café", 'a"b', "C:\\demo\\path", "🚀"]},
            "remote_demo": {"type": "http", "url": "https://example.invalid/mcp"},
        }}
        converted = convert_config(json.dumps(source), "claude", "codex")
        self.assertEqual(tomllib.loads(converted)["mcp_servers"]["local-demo"]["args"],
                         source["mcpServers"]["local-demo"]["args"])
        self.assertEqual(json.loads(convert_config(converted, "codex", "claude")), source)

    def test_vscode_source_supports_portable_jsonc_to_both_existing_outputs(self):
        servers = {
            "local-demo": {"type": "stdio", "command": "placeholder",
                           "args": ["", "café", 'a"b', "C:\\demo\\path", "🚀"]},
            "remote_demo": {"type": "http", "url": "https://example.invalid/mcp"},
        }
        raw = ('{/* synthetic editor fragment */\n"servers": {'
               '"local-demo": ' + json.dumps(servers["local-demo"], ensure_ascii=False) + ',\n'
               '"remote_demo": {"type":"http","url":"https://example.invalid/mcp",},\n},}')
        expected_json = json.dumps({"mcpServers": servers}, ensure_ascii=False, indent=2) + "\n"
        expected = {"claude": expected_json,
                    "codex": convert_config(expected_json, "claude", "codex")}
        for target in ("claude", "codex"):
            with self.subTest(target=target):
                result = convert_config(raw, "vscode", target)
                self.assertEqual(result, expected[target])
                self.assertEqual(comparison.compare(raw, result, "vscode", target)["status"], "match")
                # The flag is redundant for a server-only fragment; it must
                # never make a policy-bearing editor file accepted.
                self.assertEqual(convert_config(raw, "vscode", target, mcp_only=True), result)

    def test_vscode_source_empty_map_preserves_empty_destinations(self):
        raw = '{"servers": {/* no servers */},}'
        for target, expected in (("claude", '{"mcpServers": {}}'),
                                 ("codex", "[mcp_servers]\n")):
            with self.subTest(target=target):
                result = convert_config(raw, "vscode", target)
                self.assertEqual(json.loads(result) if target == "claude" else result,
                                 json.loads(expected) if target == "claude" else expected)

    def test_vscode_source_rejects_invalid_or_ambiguous_jsonc(self):
        cases = (
            '{"servers":{"demo":{"type":"stdio","command":"first","command":"second"}}}',
            '{"servers":{},"servers":{}}',
            '{"servers":{"demo":{"type":"stdio","command":NaN}}}',
            '{"servers":{/* unterminated',
            '{"servers":{,"demo":{}}}',
        )
        for raw in cases:
            with self.subTest(raw=raw):
                with self.assertRaisesRegex(ConversionError, "Invalid, ambiguous, or excessively nested source configuration"):
                    convert_config(raw, "vscode", "claude")

    def test_vscode_source_requires_exact_server_root_even_with_mcp_only(self):
        for extra in (
            {"inputs": []}, {"inputs": [{"id": "synthetic", "type": "promptString"}]},
            {"sandbox": {}}, {"sandbox": {"network": {"allowedDomains": []}}},
            {"unrelated": "synthetic-private"}, {"mcpServers": {}}, {"mcp_servers": {}},
        ):
            raw = json.dumps({"servers": {}, **extra})
            for mcp_only in (False, True):
                with self.subTest(keys=tuple(extra), mcp_only=mcp_only):
                    with self.assertRaisesRegex(ConversionError, "VS Code review fragments must contain only servers") as error:
                        convert_config(raw, "vscode", "codex", mcp_only=mcp_only)
                    self.assertNotIn("synthetic-private", str(error.exception))
        for raw in ('{}', '{"mcpServers":{}}', '{"servers":[]}', '[]'):
            with self.subTest(raw=raw):
                with self.assertRaisesRegex(ConversionError, "Expected the VS Code editor MCP server mapping"):
                    convert_config(raw, "vscode", "claude", mcp_only=True)

    def test_vscode_source_refuses_editor_fields_instead_of_stripping_them(self):
        stdio = {"type": "stdio", "command": "placeholder"}
        http = {"type": "http", "url": "https://example.invalid/mcp"}
        cases = (
            (stdio, {"env": {}}), (stdio, {"env": {"TOKEN": "synthetic-private"}}),
            (http, {"headers": {}}), (http, {"headers": {"Authorization": "synthetic-private"}}),
            (stdio, {"envFile": "synthetic-private"}), (stdio, {"cwd": "synthetic-private"}),
            (stdio, {"sandboxEnabled": False}), (stdio, {"sandbox": {}}),
            (stdio, {"dev": {}}), (stdio, {"tools": []}),
            (http, {"oauth": {}}), (http, {"enabled": False}), (http, {"timeout": 1}),
            (http, {"httpUrl": "https://example.invalid/mcp"}),
        )
        for entry, extra in cases:
            raw = json.dumps({"servers": {"a-good": stdio, "z-bad": {**entry, **extra}}})
            for target in ("claude", "codex"):
                with self.subTest(field=next(iter(extra)), target=target):
                    with self.assertRaisesRegex(ConversionError, "Client-specific options require manual migration") as error:
                        convert_config(raw, "vscode", target, mcp_only=True)
                    self.assertNotIn("synthetic-private", str(error.exception))

    def test_vscode_source_requires_explicit_supported_transport_and_literal_values(self):
        cases = (
            ({"command": "placeholder"}, "VS Code transport"),
            ({"url": "https://example.invalid/mcp"}, "VS Code transport"),
            ({"type": "sse", "url": "https://example.invalid/mcp"}, "VS Code transport"),
            ({"type": "http", "command": "placeholder"}, "VS Code transport"),
            ({"type": "stdio", "command": "placeholder", "url": "https://example.invalid/mcp"}, "exactly one"),
            ({"type": "stdio", "command": "placeholder", "args": [1]},
             r"^Expected a nonempty string, or a string argument\.$"),
            ({"type": "stdio", "command": "placeholder", "args": "ordinary"},
             r"^Command arguments must be an array of strings\.$"),
            ({"type": "stdio", "command": "placeholder", "args": ["$" + "{input:example}"]}, "Variable expansion"),
            ({"type": "stdio", "command": "$" + "{command:example}"}, "Variable expansion"),
            ({"type": "http", "url": "https://$" + "{env:EXAMPLE}/mcp"}, "Variable expansion"),
            ({"type": "http", "url": "https://example.invalid/mcp?synthetic=example"}, "absolute HTTP"),
            ({"type": "stdio", "command": "placeholder", "args": ["line\nbreak"]}, "Control characters"),
        )
        for entry, reason in cases:
            with self.subTest(reason=reason):
                with self.assertRaisesRegex(ConversionError, reason):
                    convert_config(json.dumps({"servers": {"demo": entry}}), "vscode", "codex")

    def test_vscode_source_redacts_raw_and_decoded_credential_markers(self):
        marker = "ghp_" + "Z" * 30
        escaped = r"\u0067" + marker[1:]
        valid = '{"servers":{"demo":{"type":"stdio","command":"placeholder"}}}'
        cases = (
            '// ' + marker + '\n' + valid,
            '{"servers":{"demo":{"type":"stdio","command":"placeholder","args":["' + escaped + '"]}}}',
            '{"servers":{"' + escaped + '":{"type":"stdio","command":"placeholder"}}}',
            '{"servers":{},"inputs":[{"id":"' + escaped + '"}]}',
        )
        for raw in cases:
            with self.subTest(length=len(raw)):
                with self.assertRaisesRegex(ConversionError, "Possible embedded credential") as error:
                    convert_config(raw, "vscode", "claude", mcp_only=True)
                self.assertNotIn(marker, str(error.exception))
                self.assertNotIn(escaped, str(error.exception))
        # Escape text in a comment is not a decoded string in the parsed map.
        self.assertEqual(convert_config('// ' + escaped + '\n' + valid, "vscode", "claude"),
                         convert_config(valid, "vscode", "claude"))

    def test_converter_keeps_existing_targets_and_legacy_pair_error(self):
        old_json = claude({"command": "placeholder", "args": [""]})
        old_toml = '[mcp_servers.demo]\ncommand = "placeholder"\nargs = [""]\n'
        self.assertEqual(convert_config(old_json, "claude", "codex"), old_toml)
        expected = json.dumps({"mcpServers": {"demo": {"type": "stdio",
                               "command": "placeholder", "args": [""]}}}, indent=2) + "\n"
        self.assertEqual(convert_config(old_toml, "codex", "claude"), expected)
        old_error = "Choose different source and target formats: claude and codex."
        for source, target in (("claude", "claude"), ("codex", "codex"), ("unknown", "codex"),
                               ("claude", "vscode"), ("codex", "vscode")):
            with self.subTest(source=source, target=target):
                with self.assertRaises(ConversionError) as error:
                    convert_config("{}", source, target)
                self.assertEqual(str(error.exception), old_error)
        with self.assertRaisesRegex(ConversionError, "Choose claude or codex as the output format"):
            convert_config('{"servers":{}}', "vscode", "vscode")
        with patch.object(gate, "_read", side_effect=AssertionError("Invalid target read")), \
             contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
            main(["--from", "vscode", "--to", "vscode", "unused"])
        self.assertEqual(error.exception.code, 2)

    def test_codex_local_http(self):
        data = '[mcp_servers.demo]\nurl = "http://localhost:3000/mcp"\n'
        result = json.loads(convert_config(data, "codex", "claude"))
        self.assertEqual(result["mcpServers"]["demo"], {
            "type": "http", "url": "http://localhost:3000/mcp"})

    def test_empty_maps(self):
        self.assertEqual(tomllib.loads(convert_config('{"mcpServers":{}}', "claude", "codex")),
                         {"mcp_servers": {}})
        self.assertEqual(json.loads(convert_config("[mcp_servers]\n", "codex", "claude")),
                         {"mcpServers": {}})

    def test_implicit_stdio_and_empty_env(self):
        result = tomllib.loads(convert_config(claude({"command": "demo", "env": {}}),
                                              "claude", "codex"))
        self.assertEqual(result["mcp_servers"]["demo"], {"command": "demo", "args": []})

    def test_missing_or_mismatched_http_type(self):
        for entry in ({"url": "https://example.invalid"}, {"type": "sse", "url": "https://example.invalid"},
                      {"type": "http", "command": "demo"}):
            with self.subTest(entry=entry), self.assertRaises(ConversionError):
                convert_config(claude(entry), "claude", "codex")

    def test_ambiguous_transport_and_bad_args(self):
        for entry in ({"command": "demo", "url": "https://example.invalid"},
                      {"command": "demo", "args": [42]}, {"command": "   "},
                      {"command": "demo", "args": "no"}):
            with self.subTest(entry=entry), self.assertRaises(ConversionError):
                convert_config(claude(entry), "claude", "codex")

    def test_refuse_permissions_and_client_specific_fields(self):
        for data in ('[mcp_servers.demo]\ncommand = "demo"\nenabled = false\n',
                     '[mcp_servers.demo]\ncommand = "demo"\nallowed_tools = ["read"]\n',
                     '[mcp_servers.demo]\nurl = "https://example.invalid"\nbearer_token_env_var = "TOKEN"\n'):
            with self.subTest(data=data), self.assertRaises(ConversionError):
                convert_config(data, "codex", "claude")

    def test_refuse_env_headers_and_variables(self):
        for entry in ({"command": "demo", "env": {"TOKEN": "placeholder"}},
                      {"type": "http", "url": "https://example.invalid",
                       "headers": {"Authorization": "example"}},
                      {"command": "$" + "{HOME}/demo"}):
            with self.subTest(entry=entry), self.assertRaises(ConversionError):
                convert_config(claude(entry), "claude", "codex")

    def test_refuse_sensitive_and_invalid_urls(self):
        for url in ("https://user:pass@example.invalid/mcp",
                    "https://example.invalid/mcp?token=demo",
                    "https://example.invalid/#fragment", "file:///tmp/server",
                    "https://example.invalid:99999/", "https://", "https://bad host/mcp"):
            with self.subTest(url=url), self.assertRaises(ConversionError):
                convert_config(claude({"type": "http", "url": url}), "claude", "codex")

    def test_refuse_duplicate_keys_and_invalid_names(self):
        for raw in ('{"mcpServers":{"x":{"command":"a","command":"b"}}}',
                    '{"mcpServers":{},"servers":{}}',
                    claude({"command": "demo"}, "a.b")):
            with self.subTest(raw=raw), self.assertRaises(ConversionError):
                convert_config(raw, "claude", "codex")

    def test_mcp_only_must_be_explicit(self):
        data = 'model = "example"\n[mcp_servers.demo]\ncommand = "demo"\n'
        with self.assertRaises(ConversionError):
            convert_config(data, "codex", "claude")
        result = json.loads(convert_config(data, "codex", "claude", mcp_only=True))
        self.assertEqual(set(result), {"mcpServers"})

    def test_fail_without_echoing_secret(self):
        fake = "ghp_" + "Z" * 30
        with self.assertRaises(ConversionError) as ctx:
            convert_config(claude({"command": "demo", "args": [fake]}), "claude", "codex")
        self.assertNotIn(fake, str(ctx.exception))

    def test_mcp_only_cannot_ignore_recognized_decoded_credentials(self):
        fake = "ghp_" + "Z" * 30
        escaped = r"\u0067" + fake[1:]
        cases = [
            ("claude", "codex", '{"mcpServers":{"demo":{"command":"example"}},'
             '"metadata":{"value":"' + escaped + '"}}'),
            ("claude", "codex", '{"mcpServers":{},"' + escaped + '":true}'),
            ("codex", "claude", 'metadata=["' + escaped + '"]\n'
             '[mcp_servers.demo]\ncommand="example"\n'),
        ]
        for source, target, raw in cases:
            with self.subTest(source=source):
                with self.assertRaises(ConversionError) as err:
                    convert_config(raw, source, target, mcp_only=True)
                self.assertNotIn(fake, str(err.exception))

    def test_control_characters_and_size_limit(self):
        for raw in (claude({"command": "demo", "args": ["line\nbreak"]}),
                    " " * 1000001, "[" * 1500 + "0" + "]" * 1500):
            with self.assertRaises(ConversionError):
                convert_config(raw, "claude", "codex")

    def test_cli_stdout_rejects_windows_namespaces_before_path_or_read(self):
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
            args = ["--from", "claude", "--to", "codex", namespace]
            for dispatch in (False, True):
                with self.subTest(namespace=namespace, dispatch=dispatch), \
                     patch.object(converter, "_explicit_windows_namespace",
                                  side_effect=lambda value: check(value, windows=True)), \
                     patch.object(converter, "Path", side_effect=AssertionError("Selected Path constructed")), \
                     patch.object(gate, "_read", side_effect=AssertionError("Selected file read")), \
                     patch.object(Path, "lstat", side_effect=AssertionError("Selected metadata read")), \
                     patch.object(Path, "is_file", side_effect=AssertionError("Selected metadata read")), \
                     contextlib.redirect_stdout(io.StringIO()) as out, \
                     contextlib.redirect_stderr(io.StringIO()) as err:
                    code = core.main(["--tool", "convert", *args]) if dispatch else converter.main(args)
                    self.assertEqual((code, out.getvalue(), err.getvalue()),
                                     (2, "", "ConfigWard: Choose a local input file for conversion.\n"))

    def test_cli_stdout_local_path_and_non_windows_lexical_behavior_unchanged(self):
        check = core._explicit_windows_namespace
        raw = claude({"command": "demo-server", "args": ["--example"]})
        expected = convert_config(raw, "claude", "codex")
        for windows, selected in (
            (True, "review.json"),
            (True, r"C:\review\source.json"),
            (False, "//example.invalid/share/review.json"),
        ):
            with self.subTest(windows=windows, selected=selected), \
                 patch.object(converter, "_explicit_windows_namespace",
                              side_effect=lambda value: check(value, windows=windows)), \
                 patch.object(Path, "is_file", return_value=True) as metadata, \
                 patch.object(gate, "_read", return_value=raw.encode()) as reader, \
                 contextlib.redirect_stdout(io.StringIO()) as out, \
                 contextlib.redirect_stderr(io.StringIO()) as err:
                code = converter.main(["--from", "claude", "--to", "codex", selected])
            self.assertEqual((code, out.getvalue(), err.getvalue()),
                             (0, expected, "ConfigWard: review commands, credentials and client "
                                           "permissions before using this fragment.\n"))
            metadata.assert_called_once_with()
            reader.assert_called_once_with(Path(selected), LIMIT)

    def test_cli_writes_output_without_modifying_input(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / ".mcp.json"
            original = claude({"command": "demo"})
            path.write_text(original, encoding="utf-8")
            output, errors = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                code = main(["--from", "claude", "--to", "codex", str(path)])
            self.assertEqual(code, 0)
            self.assertEqual(tomllib.loads(output.getvalue())["mcp_servers"]["demo"]["command"], "demo")
            self.assertEqual(path.read_text(encoding="utf-8"), original)

    def test_cli_refusal_has_no_partial_output(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / ".mcp.json"
            path.write_text(json.dumps({"mcpServers": {
                "good": {"command": "demo"},
                "bad": {"command": "demo", "env": {"KEY": "sensitive"}},
            }}), encoding="utf-8")
            output, errors = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                code = main(["--from", "claude", "--to", "codex", str(path)])
            self.assertEqual(code, 2)
            self.assertEqual(output.getvalue(), "")
            self.assertNotIn("sensitive", errors.getvalue())


    def test_cli_uses_existing_hardened_read_without_changing_valid_output(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / ".mcp.json"
            original = claude({"command": "demo"})
            path.write_text(original, encoding="utf-8")
            output, errors = io.StringIO(), io.StringIO()
            with patch.object(gate, "_read", wraps=gate._read) as hardened, \
                 contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                code = main(["--from", "claude", "--to", "codex", str(path)])
            self.assertEqual(code, 0)
            hardened.assert_called_once_with(path, LIMIT)
            self.assertEqual(tomllib.loads(output.getvalue())["mcp_servers"]["demo"]["command"],
                             "demo")
            self.assertEqual(path.read_text(encoding="utf-8"), original)

    def test_cli_refuses_linked_sources_and_never_emits_partial_output(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / ".mcp.json"
            original = claude({"command": "demo"})
            source.write_text(original, encoding="utf-8")
            for kind in ("symlink", "hardlink"):
                with self.subTest(kind=kind):
                    selected = root / (kind + ".json")
                    try:
                        if kind == "symlink":
                            selected.symlink_to(source)
                        else:
                            os.link(source, selected)
                    except (OSError, NotImplementedError):
                        continue
                    try:
                        output, errors = io.StringIO(), io.StringIO()
                        with contextlib.redirect_stdout(output), \
                             contextlib.redirect_stderr(errors):
                            code = main(["--from", "claude", "--to", "codex", str(selected)])
                        self.assertEqual(code, 2)
                        self.assertEqual(output.getvalue(), "")
                        self.assertNotIn("demo", errors.getvalue())
                        self.assertEqual(source.read_text(encoding="utf-8"), original)
                    finally:
                        selected.unlink()

    def test_cli_refuses_nonregular_and_oversized_input_without_partial_output(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "input.json"
            source.mkdir()
            output, errors = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                self.assertEqual(main(["--from", "claude", "--to", "codex", str(source)]), 2)
            self.assertEqual(output.getvalue(), "")
            source.rmdir()
            source.write_bytes(b" " * (LIMIT + 1))
            output, errors = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                self.assertEqual(main(["--from", "claude", "--to", "codex", str(source)]), 2)
            self.assertEqual(output.getvalue(), "")
            self.assertEqual(source.stat().st_size, LIMIT + 1)


class NewFileConverterTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        # macOS temp paths may use a system symlink; explicitly use the real
        # directory in positive tests, as the new output mode requires.
        self.root = Path(temporary.name).resolve()
        self.source = self.root / "source.json"
        self.source.write_bytes(claude({"command": "demo", "args": ["", "café", "🚀"]}).encode("utf-8"))
        self.target = self.root / "review fragment.toml"

    def cli(self, source, target, *, direction=("claude", "codex"), extra=()):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            try:
                code = main(["--from", direction[0], "--to", direction[1],
                             "--output", str(target), str(source), *extra])
            except SystemExit as exc:
                # Match the CLI exit status during the old-base RED run.
                code = exc.code
        return code, stdout.getvalue(), stderr.getvalue()

    def test_explicit_new_file_roundtrip_and_default_stdout_unchanged(self):
        original = self.source.read_bytes()
        expected = convert_config(original.decode("utf-8"), "claude", "codex").encode("utf-8")
        code, stdout, stderr = self.cli(self.source, self.target)
        self.assertEqual((code, stdout), (0, ""))
        self.assertIn("new UTF-8 review fragment", stderr)
        self.assertEqual(self.target.read_bytes(), expected)
        self.assertEqual(self.source.read_bytes(), original)
        result = self.root / "roundtrip.json"
        code, stdout, _ = self.cli(self.target, result, direction=("codex", "claude"))
        self.assertEqual((code, stdout), (0, ""))
        self.assertEqual(result.read_bytes(),
                         convert_config(expected.decode("utf-8"), "codex", "claude").encode("utf-8"))
        self.assertEqual(json.loads(result.read_bytes())["mcpServers"]["demo"]["args"], ["", "café", "🚀"])
        self.assertEqual(self.target.read_bytes(), expected)

        output, errors = io.StringIO(), io.StringIO()
        with patch.object(heal, "_publish_copy", side_effect=AssertionError("unexpected file output")), \
                contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            code = main(["--from", "claude", "--to", "codex", str(self.source)])
        self.assertEqual(code, 0)
        self.assertEqual(output.getvalue().encode("utf-8"), expected)
        self.assertNotIn("new UTF-8 review fragment", errors.getvalue())
        binary = SimpleNamespace(buffer=io.BytesIO())
        with patch.object(heal, "_publish_copy", side_effect=AssertionError("unexpected file output")), \
                contextlib.redirect_stdout(binary), contextlib.redirect_stderr(io.StringIO()):
            code = main(["--from", "claude", "--to", "codex", str(self.source)])
        self.assertEqual(code, 0)
        self.assertEqual(binary.buffer.getvalue(), expected)
        self.assertEqual(self.source.read_bytes(), original)

    def test_vscode_source_cli_new_file_and_stdout(self):
        raw = b'{// local editor fragment\n"servers":{"demo":{"type":"stdio","command":"placeholder",},},}'
        self.source.write_bytes(raw)
        expected = {
            "codex": convert_config(claude({"command": "placeholder"}), "claude", "codex"),
            "claude": convert_config('[mcp_servers.demo]\ncommand="placeholder"\n', "codex", "claude"),
        }
        for kind, suffix in (("codex", ".toml"), ("claude", ".json")):
            with self.subTest(target=kind):
                target = self.root / ("converted" + suffix)
                code, stdout, stderr = self.cli(self.source, target, direction=("vscode", kind))
                self.assertEqual((code, stdout), (0, ""))
                self.assertIn("new UTF-8 review fragment", stderr)
                self.assertEqual(target.read_bytes(), expected[kind].encode("utf-8"))
                # The ordinary interface still returns the exact same bytes.
                out, err = io.StringIO(), io.StringIO()
                with patch.object(heal, "_publish_copy", side_effect=AssertionError("unexpected file output")), \
                     contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    code = main(["--from", "vscode", "--to", kind, str(self.source)])
                self.assertEqual((code, out.getvalue()), (0, expected[kind]))
                self.assertEqual(err.getvalue(), "ConfigWard: review commands, credentials and client permissions before using this fragment.\n")
                # No existing output (including the input) can be replaced.
                for occupied in (target, self.source):
                    with patch.object(heal, "_publish_copy", side_effect=AssertionError("unexpected publication")):
                        code, stdout, stderr = self.cli(self.source, occupied, direction=("vscode", kind))
                    self.assertEqual((code, stdout), (2, ""))
                    self.assertIn("already exists", stderr)
                self.assertEqual(target.read_bytes(), expected[kind].encode("utf-8"))
                self.assertEqual(self.source.read_bytes(), raw)

    def test_vscode_source_refusal_never_publishes_partial_fragment(self):
        raw = b'{"servers":{"a-good":{"type":"stdio","command":"placeholder"},' \
              b'"z-bad":{"type":"stdio","command":"placeholder","sandbox":{}}}}'
        self.source.write_bytes(raw)
        for extra in ((), ("--mcp-only",)):
            with self.subTest(extra=extra):
                with patch.object(heal, "_publish_copy", side_effect=AssertionError("unexpected publication")):
                    code, stdout, stderr = self.cli(self.source, self.target,
                                                    direction=("vscode", "codex"), extra=extra)
                self.assertEqual((code, stdout), (2, ""))
                self.assertIn("Client-specific options", stderr)
                self.assertFalse(self.target.exists())
        self.assertEqual(self.source.read_bytes(), raw)

    def test_relative_new_filename_with_explicit_mcp_only(self):
        self.source.write_bytes(b'{"mcpServers":{"demo":{"command":"demo"}},"unrelated":"example"}')
        before = self.source.read_bytes()
        expected = convert_config(before.decode("utf-8"), "claude", "codex",
                                  mcp_only=True).encode("utf-8")
        saved_cwd = Path.cwd()
        try:
            os.chdir(self.root)
            code, stdout, stderr = self.cli("source.json", "relative review.toml", extra=("--mcp-only",))
        finally:
            os.chdir(saved_cwd)
        self.assertEqual((code, stdout), (0, ""))
        self.assertIn("MCP-only output", stderr)
        self.assertEqual((self.root / "relative review.toml").read_bytes(), expected)
        self.assertEqual(self.source.read_bytes(), before)

    def test_invalid_conversion_and_output_byte_limit_leave_no_new_file(self):
        self.source.write_text(claude({"command": "demo", "env": {"TOKEN": "synthetic-private"}}),
                               encoding="utf-8")
        before = self.source.read_bytes()
        with patch.object(heal, "_publish_copy", side_effect=AssertionError("unexpected publication")):
            code, stdout, stderr = self.cli(self.source, self.target)
        self.assertEqual((code, stdout), (2, ""))
        self.assertNotIn("synthetic-private", stderr)
        self.assertFalse(self.target.exists())
        self.assertEqual(self.source.read_bytes(), before)

        self.source.write_bytes('[mcp_servers.demo]\ncommand = "demo"\nargs = ["café", "🚀"]\n'.encode("utf-8"))
        before = self.source.read_bytes()
        expected = convert_config(before.decode("utf-8"), "codex", "claude").encode("utf-8")
        self.assertLess(len(before), len(expected) - 1)
        self.assertTrue(expected.endswith(b"\n"))
        # Count actual UTF-8 bytes including the final LF, not characters.
        with patch.object(converter, "LIMIT", len(expected) - 1), \
                patch.object(heal, "_publish_copy", side_effect=AssertionError("unexpected publication")):
            code, stdout, stderr = self.cli(self.source, self.target, direction=("codex", "claude"))
        self.assertEqual((code, stdout), (2, ""))
        self.assertIn("size limit", stderr)
        self.assertFalse(self.target.exists())
        with patch.object(converter, "LIMIT", len(expected)):
            code, stdout, _ = self.cli(self.source, self.target, direction=("codex", "claude"))
        self.assertEqual((code, stdout), (0, ""))
        self.assertEqual(self.target.read_bytes(), expected)
        self.assertEqual(self.source.read_bytes(), before)

    def test_same_input_existing_file_directory_and_missing_parent_refused(self):
        self.target.write_bytes(b"existing synthetic bytes")
        directory = self.root / "existing-dir"
        directory.mkdir()
        original = self.source.read_bytes()
        for target in (self.source, self.target, directory, self.root / "missing-dir" / "new.toml"):
            with self.subTest(target=target.name), \
                    patch.object(heal, "_publish_copy", side_effect=AssertionError("unexpected publication")):
                code, stdout, stderr = self.cli(self.source, target)
                self.assertEqual((code, stdout), (2, ""))
                self.assertTrue(stderr)
                self.assertNotIn(str(self.root), stderr)
        self.assertEqual(self.source.read_bytes(), original)
        self.assertEqual(self.target.read_bytes(), b"existing synthetic bytes")
        self.assertEqual(list(directory.iterdir()), [])
        self.assertFalse((self.root / "missing-dir").exists())

    def test_linked_path_and_dangling_output_are_not_touched(self):
        real = self.root / "real-dir"
        real.mkdir()
        alias = self.root / "linked-dir"
        dangling = self.root / "dangling.toml"
        try:
            alias.symlink_to(real, target_is_directory=True)
            dangling.symlink_to(self.root / "not-created.toml")
        except (OSError, NotImplementedError):
            self.skipTest("local symlinks unavailable")
        original = self.source.read_bytes()
        for target in (alias / "new.toml", dangling):
            with self.subTest(target=target.name), \
                    patch.object(heal, "_publish_copy", side_effect=AssertionError("unexpected publication")):
                code, stdout, stderr = self.cli(self.source, target)
                self.assertEqual((code, stdout), (2, ""))
                self.assertNotIn(str(self.root), stderr)
        self.assertEqual(list(real.iterdir()), [])
        self.assertTrue(dangling.is_symlink())
        self.assertFalse((self.root / "not-created.toml").exists())
        self.assertEqual(self.source.read_bytes(), original)

    def test_reparse_parent_refused_before_resolve_or_publication(self):
        parent = self.root / "synthetic-reparse-dir"
        parent.mkdir()
        target = parent / "new.toml"
        original_lstat = Path.lstat
        def reparse(path, *args, **kwargs):
            info = original_lstat(path, *args, **kwargs)
            if path == parent:
                return SimpleNamespace(st_mode=info.st_mode, st_dev=info.st_dev, st_ino=info.st_ino,
                                       st_file_attributes=1024)
            return info
        with patch.object(Path, "lstat", reparse), \
                patch.object(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 1024, create=True), \
                patch.object(Path, "resolve", side_effect=AssertionError("followed reparse parent")), \
                patch.object(heal, "_publish_copy", side_effect=AssertionError("unexpected publication")):
            code, stdout, stderr = self.cli(self.source, target)
        self.assertEqual((code, stdout), (2, ""))
        self.assertIn("linked components", stderr)
        self.assertEqual(list(parent.iterdir()), [])

    def test_windows_namespaces_refused_before_access_and_aliases_rejected_lexically(self):
        namespaces = (r"\\example.invalid\share\file.toml", r"\\?\C:\file.toml",
                      r"\\.\C:\file.toml", r"\??\C:\file.toml", "//example.invalid/share/file.toml")
        for value in namespaces:
            for source, target in ((self.source, value), (value, self.target)):
                with self.subTest(value=value, input=source == value), \
                        patch.object(converter, "_explicit_windows_namespace",
                                     side_effect=lambda text, **kw: core._explicit_windows_namespace(text, windows=True),
                                     create=True), \
                        patch.object(Path, "lstat", side_effect=AssertionError("metadata accessed")), \
                        patch.object(Path, "is_file", side_effect=AssertionError("input accessed")), \
                        patch.object(heal, "_publish_copy", side_effect=AssertionError("unexpected publication")):
                    code, stdout, stderr = self.cli(source, target)
                self.assertEqual((code, stdout), (2, ""))
                self.assertNotIn("example.invalid", stderr)
        self.assertTrue(callable(getattr(converter, "_validate_windows_output", None)))
        for value in (r"C:relative.toml", r"\root-relative.toml", r"C:\parent\..\new.toml",
                      r"C:\parent\NUL.toml", r"C:\parent\COM¹.toml", r"C:\parent\new.toml:stream",
                      r"C:\parent\new.toml.", "C:\\parent\\new.toml ", r"C:\parent\bad*name.toml",
                      r"C:\parent\.", *namespaces):
            with self.subTest(alias=value), self.assertRaises(ConversionError):
                converter._validate_windows_output(value)
        for value in (r"C:\review folder\new.toml", r"review folder\new.toml"):
            converter._validate_windows_output(value)

    def test_parent_traversal_is_refused_before_metadata_access(self):
        target = self.root / "uncreated" / ".." / "new.toml"
        with patch.object(Path, "lstat", side_effect=AssertionError("metadata accessed")), \
                patch.object(Path, "is_file", side_effect=AssertionError("input accessed")), \
                patch.object(heal, "_publish_copy", side_effect=AssertionError("unexpected publication")):
            code, stdout, stderr = self.cli(self.source, target)
        self.assertEqual((code, stdout), (2, ""))
        self.assertIn("traversal", stderr)
        self.assertNotIn(str(self.root), stderr)
        self.assertFalse((self.root / "new.toml").exists())

    def test_parent_replacement_before_publication_refused(self):
        parent = self.root / "review-dir"
        parent.mkdir()
        moved = self.root / "previous-dir"
        target = parent / "new.toml"
        original_convert = converter.convert_config
        def replace_parent(*args, **kwargs):
            result = original_convert(*args, **kwargs)
            parent.rename(moved)
            parent.mkdir()
            return result
        with patch.object(converter, "convert_config", side_effect=replace_parent), \
                patch.object(heal, "_publish_copy", side_effect=AssertionError("unexpected publication")):
            code, stdout, stderr = self.cli(self.source, target)
        self.assertEqual((code, stdout), (2, ""))
        self.assertIn("parent changed", stderr)
        self.assertEqual(list(parent.iterdir()), [])
        self.assertEqual(list(moved.iterdir()), [])

    def test_concurrent_destination_creation_never_replaces_existing_bytes(self):
        operation = "rename" if os.name == "nt" else "link"
        actual_publish = getattr(heal.os, operation)
        winner = b"concurrent synthetic destination"
        def race(staged, destination):
            self.assertEqual(destination, self.target)
            destination.write_bytes(winner)
            return actual_publish(staged, destination)
        original = self.source.read_bytes()
        with patch.object(heal.os, operation, side_effect=race):
            code, stdout, stderr = self.cli(self.source, self.target)
        self.assertEqual((code, stdout), (2, ""))
        self.assertIn("inspect the destination before retrying", stderr)
        self.assertEqual(self.target.read_bytes(), winner)
        self.assertEqual(self.source.read_bytes(), original)
        self.assertEqual(set(self.root.iterdir()), {self.source, self.target})

    def test_stage_and_final_readback_failures_report_uncertain_output_without_deletion(self):
        original = self.source.read_bytes()
        expected = convert_config(original.decode("utf-8"), "claude", "codex").encode("utf-8")
        actual_verify = heal._verify_bytes
        for final in (False, True):
            with self.subTest(final=final):
                def fail_readback(path, candidate):
                    if (path == self.target) == final:
                        raise heal.RepairError("synthetic-private readback detail")
                    return actual_verify(path, candidate)
                with patch.object(heal, "_verify_bytes", side_effect=fail_readback):
                    code, stdout, stderr = self.cli(self.source, self.target)
                self.assertEqual((code, stdout), (2, ""))
                self.assertIn("inspect the destination before retrying", stderr)
                self.assertNotIn("synthetic-private", stderr)
                self.assertEqual(self.source.read_bytes(), original)
                if final:
                    self.assertEqual(self.target.read_bytes(), expected)
                else:
                    self.assertFalse(self.target.exists())
                self.assertEqual(set(self.root.iterdir()),
                                 {self.source, self.target} if final else {self.source})


if __name__ == "__main__":
    unittest.main()
