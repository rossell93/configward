import json
import os
from types import SimpleNamespace
from unittest.mock import patch
import tempfile
import unittest
from pathlib import Path
from configward import LIMIT, audit, main
from configward_doctor import diagnose
from configward_risk import review
import configward_quality_gate as gate


class ConfigWardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def test_valid(self):
        self.write("AGENTS.md", "Run the tests.")
        self.write("GEMINI.md", "Use synthetic fixtures.")
        self.write("skills/demo/SKILL.md", "---\nname: demo\ndescription: A demo\n---\nInstructions")
        self.write(".mcp.json", json.dumps({"mcpServers": {"demo": {"command": "demo"}}}))
        self.write(".codex/config.toml", '[mcp_servers.demo]\nurl = "https://example.invalid"')
        self.assertEqual(audit(self.root), (5, []))

    def test_bad_json(self):
        self.write(".mcp.json", "{")
        self.assertEqual(audit(self.root)[1][0].code, "SYNTAX")

    def test_bad_toml(self):
        self.write(".codex/config.toml", "[")
        self.assertEqual(audit(self.root)[1][0].code, "SYNTAX")

    def test_empty(self):
        self.write("CLAUDE.md", "")
        self.assertEqual(audit(self.root)[1][0].code, "EMPTY")

    def test_missing_skill_field(self):
        self.write("SKILL.md", "---\nname: demo\n---")
        self.assertEqual(audit(self.root)[1][0].code, "SKILL_FIELD")

    def test_blank_or_whitespace_skill_fields(self):
        for field in ("name", "description"):
            for value in ("", "   ", "\t"):
                with self.subTest(field=field, value=repr(value)):
                    header = {
                        "name": "demo",
                        "description": "A demo",
                    }
                    header[field] = value
                    content = "---\nname: " + header["name"] + "\ndescription: " + header["description"] + "\n---\nInstructions"
                    self.write("SKILL.md", content)
                    findings = audit(self.root)[1]
                    self.assertEqual(
                        [(finding.code, finding.message) for finding in findings],
                        [("SKILL_FIELD", "Expected nonempty " + field + " field.")],
                    )

    def test_secret_redaction(self):
        fake = "ghp_" + "Z" * 30
        self.write("AGENTS.md", fake)
        finding = audit(self.root)[1][0]
        self.assertEqual(finding.code, "SECRET")
        self.assertNotIn(fake, repr(finding))

    def test_ignored_dependencies(self):
        self.write("node_modules/demo/AGENTS.md", "")
        self.assertEqual(audit(self.root), (0, []))

    def test_size_limit(self):
        self.write("AGENTS.md", "x" * 1000001)
        self.assertEqual(audit(self.root)[1][0].code, "SIZE")

    def test_strict_warnings(self):
        self.write(".mcp.json", "{}")
        self.assertEqual(main([str(self.root)]), 0)
        self.assertEqual(main([str(self.root), "--strict"]), 1)

    def test_invalid_entry(self):
        self.write("mcp.json", '{"servers":{"demo":false}}')
        self.assertEqual(audit(self.root)[1][0].code, "ENTRY")


    def test_guarded_hardlink_rejected_by_scanner_doctor_and_risk(self):
        self.write("source.json", '{"mcpServers":{"demo":{"command":"demo"}}}')
        source = self.root / "source.json"
        selected = self.root / "mcp.json"
        try:
            os.link(source, selected)
        except (OSError, NotImplementedError):
            self.skipTest("Hardlinks unavailable on this filesystem")
        before = source.read_bytes()
        checked, findings = audit(selected)
        self.assertEqual(checked, 1)
        self.assertEqual([f.code for f in findings], ["READ"])
        self.assertEqual(main([str(selected), "--strict"]), 1)
        self.assertEqual(diagnose(selected)["diagnostics"][0]["code"], "READ")
        self.assertFalse(review(selected)["coverage_complete"])
        self.assertEqual(review(selected)["coverage"]["servers_analyzed"], 0)
        with self.assertRaises(gate.GateError):
            gate._read(selected, LIMIT)
        self.assertEqual(source.read_bytes(), before)

    def test_guarded_path_replaced_before_open_is_refused(self):
        self.write("mcp.json", '{"mcpServers":{}}')
        self.write("replacement.json", '{"mcpServers":{"demo":{"command":"demo"}}}')
        path = (self.root / "mcp.json").resolve()
        replacement = self.root / "replacement.json"
        original_open = os.open
        def replace_then_open(file, flags, *args, **kwargs):
            if Path(file) == path:
                os.replace(replacement, path)
            return original_open(file, flags, *args, **kwargs)
        with patch("configward.os.open", side_effect=replace_then_open):
            checked, findings = audit(path)
        self.assertEqual(checked, 1)
        self.assertEqual([f.code for f in findings], ["READ"])

    def test_guarded_changed_open_handle_metadata_is_refused(self):
        self.write("mcp.json", '{"mcpServers":{}}')
        original_fstat = os.fstat
        calls = 0
        def changed_metadata(fd):
            nonlocal calls
            observed = original_fstat(fd)
            calls += 1
            if calls == 2:
                # Simulate the OS reporting a write between the before/after
                # observations; deterministic even on coarse timestamp filesystems.
                fields = {key: getattr(observed, key) for key in (
                    "st_mode", "st_nlink", "st_dev", "st_ino", "st_size",
                    "st_mtime_ns", "st_ctime_ns")}
                fields["st_mtime_ns"] += 1_000_000_000
                fields["st_file_attributes"] = getattr(observed, "st_file_attributes", 0)
                return SimpleNamespace(**fields)
            return observed
        with patch("configward.os.fstat", side_effect=changed_metadata):
            checked, findings = audit(self.root / "mcp.json")
        self.assertEqual(checked, 1)
        self.assertEqual([f.code for f in findings], ["READ"])

    def test_guarded_regular_size_boundary_preserved(self):
        self.write("AGENTS.md", "x" * LIMIT)
        selected = self.root / "AGENTS.md"
        self.assertEqual(audit(selected), (1, []))
        self.assertEqual(len(gate._read(selected, LIMIT)), LIMIT)
        selected.write_text("x" * (LIMIT + 1), encoding="utf-8")
        self.assertEqual([f.code for f in audit(selected)[1]], ["SIZE"])
        with self.assertRaises(gate.GateError):
            gate._read(selected, LIMIT)

    def test_guarded_invalid_utf8_remains_read_failure(self):
        selected = self.root / "mcp.json"
        selected.write_bytes(b"\xff")
        self.assertEqual([f.code for f in audit(selected)[1]], ["READ"])
        self.assertEqual(diagnose(selected)["diagnostics"][0]["code"], "READ")
        self.assertFalse(review(selected)["coverage_complete"])


if __name__ == "__main__":
    unittest.main()
