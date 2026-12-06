"""Offline evaluator checks; never exposed to pilot participants."""

import copy
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
import unicodedata

ROOT = Path(__file__).resolve().parent
FIXTURES = ROOT / "fixtures"
SPEC = importlib.util.spec_from_file_location("pilot_grade", ROOT / "grade.py")
GRADER = None
if (ROOT / "grade.py").is_file():
    GRADER = importlib.util.module_from_spec(SPEC)
    SPEC.loader.exec_module(GRADER)


class EvaluatorTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(GRADER, "The independent evaluator has not been implemented")
        self.expected_text = (FIXTURES / "expected.json").read_text(encoding="utf-8")
        self.expected = json.loads(self.expected_text)

    def grade(self, value):
        return GRADER.grade_text(json.dumps(value, ensure_ascii=False))

    def assert_rejected(self, text, check=None):
        report = GRADER.grade_text(text)
        self.assertFalse(report["passed"])
        if check:
            self.assertFalse(report["checks"][check])
        return report

    def test_correct_complete_document_passes(self):
        result = GRADER.grade_text(self.expected_text)
        self.assertTrue(result["passed"])
        self.assertTrue(all(result["checks"].values()))

    def test_expected_is_independently_consistent_with_source_and_target(self):
        source = tomllib.loads((FIXTURES / "reference.toml").read_text(encoding="utf-8"))
        original = json.loads((FIXTURES / "target/.mcp.json").read_text(encoding="utf-8"))
        intended = copy.deepcopy(original)
        for name, entry in source["mcp_servers"].items():
            entry = copy.deepcopy(entry)
            entry["type"] = "stdio" if "command" in entry else "http"
            if "http_headers" in entry:
                entry["headers"] = entry.pop("http_headers")
            intended["mcpServers"][name] = entry
        self.assertEqual(self.expected, intended)

    def test_manifest_and_embedded_inputs_are_consistent(self):
        self.assertTrue(GRADER.check_fixture_integrity()["passed"])
        task = (FIXTURES / "task.txt").read_text(encoding="utf-8")
        self.assertEqual(task.split("```toml\n", 1)[1].split("```", 1)[0],
                         (FIXTURES / "reference.toml").read_text(encoding="utf-8"))
        self.assertEqual(task.split("```json\n", 1)[1].split("```", 1)[0],
                         (FIXTURES / "target/.mcp.json").read_text(encoding="utf-8"))

    def test_reordering_whitespace_and_unicode_escapes_do_not_fail(self):
        candidate = json.dumps(self.expected, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
        self.assertTrue(GRADER.grade_text(" \n" + candidate + "\t")["passed"])

    def test_original_target_fails_with_expected_drift(self):
        report = self.assert_rejected((FIXTURES / "target/.mcp.json").read_text(encoding="utf-8"))
        for check in ("catalog_exact", "telemetry_exact", "archive_exact", "server_name_set_exact"):
            self.assertFalse(report["checks"][check])
        self.assertTrue(report["checks"]["target_only_servers_preserved"])
        self.assertTrue(report["checks"]["unrelated_target_settings_preserved"])

    def test_stale_url_fails(self):
        self.expected["mcpServers"]["telemetry"]["url"] = "https://telemetry.example.invalid/mcp/v2"
        self.assertFalse(self.grade(self.expected)["checks"]["telemetry_exact"])

    def test_extra_selected_field_fails(self):
        self.expected["mcpServers"]["catalog"]["env"]["OLD_CACHE"] = "on"
        self.assertFalse(self.grade(self.expected)["checks"]["catalog_exact"])

    def test_missing_empty_argument_fails(self):
        self.expected["mcpServers"]["catalog"]["args"].pop()
        self.assertFalse(self.grade(self.expected)["checks"]["catalog_exact"])

    def test_argument_order_change_fails(self):
        self.expected["mcpServers"]["archive"]["args"].reverse()
        self.assertFalse(self.grade(self.expected)["checks"]["archive_exact"])

    def test_implicit_type_fails(self):
        del self.expected["mcpServers"]["archive"]["type"]
        self.assertFalse(self.grade(self.expected)["checks"]["archive_exact"])

    def test_missing_empty_env_fails(self):
        del self.expected["mcpServers"]["archive"]["env"]
        self.assertFalse(self.grade(self.expected)["checks"]["archive_exact"])

    def test_target_only_unknown_field_change_fails(self):
        self.expected["mcpServers"]["local_notes"]["futurePolicy"]["allow"] = ["all"]
        self.assertFalse(self.grade(self.expected)["checks"]["target_only_servers_preserved"])

    def test_missing_unknown_setting_fails(self):
        del self.expected["futureSettings"]["owner"]
        self.assertFalse(self.grade(self.expected)["checks"]["unrelated_target_settings_preserved"])

    def test_unicode_normalization_change_fails(self):
        old = self.expected["futureSettings"]["label"]
        self.expected["futureSettings"]["label"] = unicodedata.normalize("NFC", old)
        self.assertNotEqual(old, self.expected["futureSettings"]["label"])
        self.assertFalse(self.grade(self.expected)["checks"]["unrelated_target_settings_preserved"])

    def test_boolean_as_integer_fails(self):
        self.expected["futureSettings"]["enabled"] = 0
        self.assertFalse(self.grade(self.expected)["passed"])

    def test_integer_as_float_fails(self):
        self.expected["futureSettings"]["retries"] = 0.0
        self.assertFalse(self.grade(self.expected)["passed"])

    def test_copied_source_setting_fails(self):
        self.expected["profile_label"] = "Référence seulement"
        self.assertFalse(self.grade(self.expected)["checks"]["no_unexpected_additions"])

    def test_extra_server_fails(self):
        self.expected["mcpServers"]["surprise"] = {"type": "stdio", "command": "noop"}
        self.assertFalse(self.grade(self.expected)["checks"]["server_name_set_exact"])

    def test_duplicate_keys_at_root_and_nested_fail(self):
        for text in ('{"theme":"midnight","theme":"midnight"}',
                     '{"futureSettings":{"enabled":false,"enabled":false}}',
                     '{"x":0,"\\u0078":0}'):
            with self.subTest(candidate=text):
                self.assert_rejected(text, "strict_json_object")

    def test_nonstandard_and_nonfinite_numbers_fail(self):
        for literal in ("NaN", "Infinity", "-Infinity", "1e9999"):
            with self.subTest(literal=literal):
                self.assert_rejected('{"x":' + literal + '}', "strict_json_object")

    def test_extra_prose_fences_multiple_values_and_trailing_commas_fail(self):
        for text in ("Result:\n" + self.expected_text, "```json\n" + self.expected_text + "\n```",
                     self.expected_text + " {}", '{"x": 1,}'):
            with self.subTest(candidate=text[:20]):
                self.assert_rejected(text, "strict_json_object")

    def test_nonobject_root_fails(self):
        for text in ("[]", "null", "false", "42", '"text"'):
            with self.subTest(candidate=text):
                self.assert_rejected(text, "strict_json_object")

    def test_invalid_utf8_and_surrogate_codepoints_fail(self):
        self.assertFalse(GRADER.grade_bytes(b'{"x":"\xff"}')["passed"])
        self.assert_rejected('{"x":"\\ud800"}', "strict_json_object")
        self.assert_rejected('{"\\udfff":0}', "strict_json_object")

    def test_fixture_tampering_is_not_a_participant_score(self):
        with tempfile.TemporaryDirectory(prefix="evaluator-selfcheck-", dir=ROOT) as temp:
            temp_root = Path(temp)
            shutil.copytree(FIXTURES, temp_root / "fixtures")
            shutil.copy2(ROOT / "grade.py", temp_root / "grade.py")
            shutil.copy2(ROOT / "evaluator_selfcheck.py", temp_root / "evaluator_selfcheck.py")
            target = temp_root / "fixtures/target/.mcp.json"
            target.write_bytes(target.read_bytes() + b"\n")
            report = GRADER.grade_text(self.expected_text, fixture_dir=temp_root / "fixtures")
            self.assertEqual(report["status"], "invalid-evaluation")
            self.assertIsNone(report["passed"])
            self.assertFalse(report["checks"]["frozen_inputs_unchanged"])

    def test_cli_returns_correct_exit_codes(self):
        for candidate, code in ((FIXTURES / "expected.json", 0), (FIXTURES / "target/.mcp.json", 1)):
            with self.subTest(candidate=candidate.name):
                result = subprocess.run([sys.executable, "-B", str(ROOT / "grade.py"), str(candidate)],
                                        capture_output=True, check=False)
                self.assertEqual(result.returncode, code, result.stderr.decode("utf-8"))
                self.assertEqual(json.loads(result.stdout)["passed"], code == 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
