import contextlib
import io
import json
import tempfile
import tomllib
import unittest
from pathlib import Path
import os
from unittest.mock import patch

import configward_quality_gate as gate
from configward import LIMIT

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


if __name__ == "__main__":
    unittest.main()
