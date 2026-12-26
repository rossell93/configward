"""Synthetic escaped-marker regression; no real credentials or network."""
import json
import tempfile
import unittest
from pathlib import Path
from configward import audit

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

if __name__=="__main__":unittest.main()
