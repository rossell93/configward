"""Synthetic escaped-marker regression; no real credentials or network."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import configward as core
from configward import audit, to_sarif
from configward_doctor import diagnose
from configward_risk import review

class DecodedCredentialTests(unittest.TestCase):
    def check(self, name, raw):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/name
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text(raw,encoding="utf-8")
            self.assertEqual(audit(Path(temp))[0],1)
            findings=audit(Path(temp))[1]
            self.assertEqual(path.read_text(encoding="utf-8"),raw)
            return findings

    def test_decoded_json_value_and_key(self):
        fake="ghp_"+"Z"*30
        for env in ({"EXAMPLE":fake},{fake:"placeholder"}):
            raw=json.dumps({"mcpServers":{"demo":{"command":"placeholder","env":env}}})
            escaped=raw.replace("ghp_",r"\u0067hp_")
            with self.subTest(env_type=len(next(iter(env)))):
                findings=self.check(".mcp.json",escaped)
                self.assertEqual([(x.code, x.line) for x in findings], [("SECRET", 1)])
                self.assertNotIn(fake,str(findings))

    def test_decoded_jsonc_and_toml(self):
        fake="ghp_"+"Z"*30
        raw=json.dumps({"servers":{"demo":{"command":"placeholder","env":{"EXAMPLE":fake}}}})
        cases=[(".vscode/mcp.json","// synthetic\n"+raw.replace("ghp_",r"\u0067hp_")),
               (".codex/config.toml",'[mcp_servers.demo]\ncommand="placeholder"\n[mcp_servers.demo.env]\nEXAMPLE="'+r'\u0067hp_'+'Z'*30+'"\n')]
        for name,value in cases:
            with self.subTest(name=name):
                findings=self.check(name,value)
                expected_line = 2 if name.endswith(".json") else 0
                self.assertEqual([(x.code, x.line) for x in findings], [("SECRET", expected_line)])
                self.assertNotIn(fake,str(findings))

    def test_raw_detection_does_not_duplicate_and_literal_escape_does_not_match(self):
        fake="ghp_"+"Z"*30
        raw=json.dumps({"mcpServers":{"demo":{"command":"placeholder","env":{"A":fake}}}})
        self.assertEqual([x.code for x in self.check(".mcp.json",raw)],["SECRET"])
        literal=json.dumps({"mcpServers":{"demo":{"command":"placeholder","env":{"A":r"\u0067hp_"+"Z"*30}}}})
        self.assertEqual(self.check(".mcp.json",literal),[])


class RawCredentialPhysicalLineTests(unittest.TestCase):
    def assert_physical_lines(self, name, raw, expected, markers):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            data = raw.encode("utf-8")
            # Preserve exact LF, CRLF and CR on every platform.
            path.write_bytes(data)
            checked, findings = audit(path)
            self.assertEqual(checked, 1)
            self.assertEqual([(f.code, f.severity, f.line) for f in findings],
                             [("SECRET", "error", line) for line in expected])
            doctor = diagnose(path, require_coverage=True)
            self.assertTrue(doctor["coverage_complete"])
            self.assertEqual([(f["code"], f["severity"], f["line"]) for f in doctor["diagnostics"]],
                             [("SECRET", "error", line) for line in expected])
            risk = review(path)
            self.assertTrue(risk["coverage_complete"])
            self.assertEqual([(f["code"], f["severity"], f["line"]) for f in risk["findings"]],
                             [("CREDENTIAL_PATTERN", "high", line) for line in expected])
            sarif = to_sarif(findings)
            results = sarif["runs"][0]["results"]
            self.assertEqual([row["locations"][0]["physicalLocation"]["region"]["startLine"]
                              for row in results], expected)
            output = str(findings) + json.dumps((doctor, risk, sarif))
            for match in markers:
                self.assertNotIn(match, output)
            self.assertEqual(path.read_bytes(), data)

    def test_raw_json_unicode_separators_are_physical_line_text(self):
        first, second, third = ("ghp_" + char * 30 for char in "ZYX")
        markers = (first, second, third)
        for separator in (" ", "\u0085", "\u2028", "\u2029"):
            for newline in ("\n", "\r\n", "\r", ""):
                with self.subTest(separator=ascii(separator), newline=ascii(newline)):
                    servers = {"demo": {"command": "placeholder", "args": [
                        "before" + separator + "after", first, separator, second,
                    ]}}
                    raw = ('{"mcpServers":' + json.dumps(servers, ensure_ascii=False)
                           + "," + newline + '"metadata":' + json.dumps(third) + "}")
                    # The JSON is valid even when these Unicode separators
                    # occur literally inside strings; they do not add CR/LF.
                    self.assertEqual(json.loads(raw)["mcpServers"], servers)
                    self.assert_physical_lines(".mcp.json", raw,
                                               [1, 2] if newline else [1], markers)

    def test_raw_instruction_unicode_separators_do_not_duplicate_lines(self):
        first, second, third = ("ghp_" + char * 30 for char in "ZYX")
        markers = (first, second, third)
        # Python splitlines also splits these non-CR/LF characters. They
        # remain ordinary text for physical source coordinates.
        for separator in (" ", "\v", "\f", "\x1c", "\x1d", "\x1e", "\u0085", "\u2028", "\u2029"):
            for newline in ("\n", "\r\n", "\r"):
                with self.subTest(separator=ascii(separator), newline=ascii(newline)):
                    raw = "before" + separator + first + separator + second + newline + "after " + third
                    self.assert_physical_lines("AGENTS.md", raw, [1, 2], markers)

    def test_decoded_json_marker_uses_physical_line_not_unicode_separator(self):
        marker = "ghp_" + "Z" * 30
        raw = json.dumps({"mcpServers": {"demo": {
            "command": "placeholder", "args": ["before\u2028after", marker],
        }}}, ensure_ascii=False).replace("ghp_", r"\u0067hp_")
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / ".mcp.json"
            path.write_bytes(raw.encode("utf-8"))
            _, findings = audit(path)
            self.assertEqual([(f.code, f.line) for f in findings], [("SECRET", 1)])
            self.assertNotIn(marker, str(findings))


    @staticmethod
    def escaped(marker):
        return json.dumps(marker).replace("ghp_", r"\u0067hp_")

    def test_valid_json_raw_and_escaped_keys_values_report_distinct_lines(self):
        markers = tuple("ghp_" + char * 30 for char in "ZYXWV")
        first, second, third, fourth, key = markers
        lines = [
            "{",
            '"mcpServers":{"demo":{"command":"placeholder","args":[',
            json.dumps(first) + ",",
            self.escaped(second) + "," + self.escaped(third) + ",",
            json.dumps(first) + "," + self.escaped(third) + ",",
            json.dumps(r"\u0067hp_" + "L" * 30) + ",",  # literal escape text
            json.dumps("before\u2028after", ensure_ascii=False) + "," + self.escaped(fourth) + "]}},",
            self.escaped(key) + ":true",
            "}",
        ]
        for name in (".mcp.json", ".gemini/settings.json"):
            for ending in ("\n", "\r\n", "\r", "mixed"):
                with self.subTest(name=name, ending=ascii(ending)):
                    if ending == "mixed":
                        boundaries = ("\r", "\r\n", "\n")
                        raw = "".join(line + boundaries[i % 3] for i, line in enumerate(lines[:-1])) + lines[-1]
                    else:
                        raw = ending.join(lines)
                    json.loads(raw)  # The source has valid syntax; only markers are findings.
                    # Raw findings stay first, then decoded-only physical
                    # lines in source order. Two tokens on one line dedup.
                    self.assert_physical_lines(name, raw, [3, 5, 4, 7, 8], markers)

    def test_valid_jsonc_masks_escaped_comments_and_preserves_physical_offsets(self):
        markers = tuple("ghp_" + char * 30 for char in "ZYXWV")
        literal, second, third, fourth, ignored = markers
        lines = [
            "{",
            "// escaped marker " + self.escaped(ignored),
            "/* literal " + literal + " */",
            '"servers":{"demo":{"command":"placeholder","args":[',
            self.escaped(second) + ",",
            self.escaped(third) + "," + self.escaped(fourth) + ",",
            "],},},",
            "}",
        ]
        for ending in ("\n", "\r\n", "\r"):
            with self.subTest(ending=ascii(ending)):
                raw = ending.join(lines)
                self.assert_physical_lines(".vscode/mcp.json", raw, [3, 5, 6], markers)

    def test_invalid_full_json_never_emits_decoded_findings(self):
        raw_marker = "ghp_" + "Z" * 30
        decoded_marker = "ghp_" + "Y" * 30
        for name, mapping in ((".mcp.json", "mcpServers"), (".vscode/mcp.json", "servers")):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as temp:
                path = Path(temp) / name
                path.parent.mkdir(parents=True, exist_ok=True)
                raw = '\n'.join((
                    "{",
                    '"' + mapping + '":{"demo":{"command":"placeholder","args":[',
                    json.dumps(raw_marker) + ",",
                    self.escaped(decoded_marker) + ",,",
                    "]}}}",
                ))
                path.write_bytes(raw.encode("utf-8"))
                _, findings = audit(path)
                self.assertEqual([f.code for f in findings], ["SECRET", "SYNTAX"])
                self.assertEqual(findings[0].line, 3)
                for marker in (raw_marker, decoded_marker):
                    self.assertNotIn(marker, str(findings))

    def test_toml_aggregate_decoded_policy_unchanged_with_and_without_raw_marker(self):
        raw_marker = "ghp_" + "Z" * 30
        decoded_marker = "ghp_" + "Y" * 30
        cases = (
            ('[mcp_servers.demo]\ncommand="placeholder"\nargs=[' + self.escaped(decoded_marker) + ']\n',
             [0]),
            ('[mcp_servers.demo]\ncommand="placeholder"\nargs=[\n' + json.dumps(raw_marker) + ',\n'
             + self.escaped(decoded_marker) + '\n]\n', [4]),
        )
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / ".codex/config.toml"
            path.parent.mkdir()
            for raw, expected in cases:
                with self.subTest(lines=expected):
                    path.write_bytes(raw.encode("utf-8"))
                    _, findings = audit(path)
                    self.assertEqual([(f.code, f.line) for f in findings],
                                     [("SECRET", line) for line in expected])
                    for marker in (raw_marker, decoded_marker):
                        self.assertNotIn(marker, str(findings))

    def test_bounded_json_uses_one_physical_index_and_decodes_only_escaped_tokens(self):
        marker = "ghp_" + "Z" * 30
        count = 256
        # The large unescaped string and ordinary tokens should not cause
        # repeated full parses or extra string decoding. No elapsed-time
        # threshold: verify the actual work counts near the byte limit.
        raw = ('{"mcpServers":{"demo":{"command":"placeholder","args":[\n'
               + ",\n".join([self.escaped(marker)] * count)
               + ',\n"' + "x" * 970000 + '"\n]}}}')
        data = raw.encode("utf-8")
        self.assertGreater(len(data), core.LIMIT * 0.9)
        self.assertLessEqual(len(data), core.LIMIT)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / ".mcp.json"
            path.write_bytes(data)
            with patch.object(core, "_physical_line_starts", wraps=core._physical_line_starts) as index, \
                    patch.object(core.json, "loads", wraps=core.json.loads) as loads:
                _, findings = audit(path)
            self.assertEqual(index.call_count, 1)
            self.assertEqual(loads.call_count, count + 1)  # one full parse plus escaped tokens
            self.assertEqual([(f.code, f.line) for f in findings],
                             [("SECRET", line) for line in range(2, count + 2)])
            self.assertNotIn(marker, str(findings))
            self.assertEqual(path.read_bytes(), data)


if __name__=="__main__":unittest.main()
