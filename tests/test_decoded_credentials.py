"""Synthetic escaped-marker regression; no real credentials or network."""
import json
import tempfile
import unittest
from pathlib import Path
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
                self.assertEqual([x.code for x in findings],["SECRET"])
                self.assertNotIn(fake,str(findings))

    def test_decoded_jsonc_and_toml(self):
        fake="ghp_"+"Z"*30
        raw=json.dumps({"servers":{"demo":{"command":"placeholder","env":{"EXAMPLE":fake}}}})
        cases=[(".vscode/mcp.json","// synthetic\n"+raw.replace("ghp_",r"\u0067hp_")),
               (".codex/config.toml",'[mcp_servers.demo]\ncommand="placeholder"\n[mcp_servers.demo.env]\nEXAMPLE="'+r'\u0067hp_'+'Z'*30+'"\n')]
        for name,value in cases:
            with self.subTest(name=name):
                findings=self.check(name,value)
                self.assertEqual([x.code for x in findings],["SECRET"])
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

    def test_decoded_marker_aggregate_line_contract_unchanged(self):
        marker = "ghp_" + "Z" * 30
        raw = json.dumps({"mcpServers": {"demo": {
            "command": "placeholder", "args": ["before\u2028after", marker],
        }}}, ensure_ascii=False).replace("ghp_", r"\u0067hp_")
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / ".mcp.json"
            path.write_bytes(raw.encode("utf-8"))
            _, findings = audit(path)
            self.assertEqual([(f.code, f.line) for f in findings], [("SECRET", 0)])
            self.assertNotIn(marker, str(findings))


if __name__=="__main__":unittest.main()
