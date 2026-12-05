import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from configward_skills import RULES, main, review


def skill(name="demo", description="Use for synthetic tests.", extra="", body="Review the example."):
    return "---\nname: " + name + "\ndescription: " + description + "\n" + extra + "---\n" + body + "\n"


@unittest.skipUnless(importlib.util.find_spec("yaml"), "Optional skills dependency not installed")
class SkillsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write(self, text, folder="demo"):
        path = self.root / folder / "SKILL.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def report(self, text):
        return review(self.write(text))

    def codes(self, text):
        return {f["code"] for f in self.report(text)["findings"]}

    def cli(self, args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = main(args)
        return code, output.getvalue()

    def test_valid_multiline_yaml_and_metadata(self):
        raw = skill(description=">\n  Review examples.\n  Use for safe tests.",
                    extra='metadata:\n  version: "1.0"\nlicense: MIT\ncompatibility: Python 3\n')
        result = self.report(raw)
        self.assertTrue(result["coverage_complete"])
        self.assertEqual(result["findings"], [])

    def test_name_constraints_and_directory_match(self):
        for name in ("Demo", "-demo", "demo-", "demo--name", "x" * 65, '""'):
            with self.subTest(name=name):
                self.assertIn("SKILLS_NAME", self.codes(skill(name=name)))
        self.assertIn("SKILLS_DIRECTORY", self.codes(skill(name="other")))
        self.assertEqual(self.codes(skill()), set())

    def test_description_and_optional_field_types(self):
        for value in ('""', "x" * 1025, "false", "[one, two]"):
            with self.subTest(value=value[:15]):
                self.assertIn("SKILLS_DESCRIPTION", self.codes(skill(description=value)))
        self.assertEqual(self.codes(skill(extra="compatibility: " + "x" * 501 + "\nmetadata:\n  version: 1\nallowed-tools: [Read]\n")),
                         {"SKILLS_COMPATIBILITY", "SKILLS_METADATA", "SKILLS_TOOLS"})

    def test_unknown_fields_and_broad_tools_are_warnings(self):
        result = self.report(skill(extra="vendor-option: true\nallowed-tools: Bash Read\n"))
        self.assertTrue(result["coverage_complete"])
        self.assertEqual(result["summary"], {"error": 0, "warning": 2})
        self.assertEqual({f["code"] for f in result["findings"]},
                         {"SKILLS_EXTENSION_FIELD", "SKILLS_BROAD_TOOLS"})

    def test_duplicate_keys_at_root_and_nested(self):
        for extra in ("name: demo\n", "metadata:\n  key: one\n  key: two\n"):
            result = self.report(skill(extra=extra))
            self.assertFalse(result["coverage_complete"])
            self.assertIn("SKILLS_DUPLICATE_KEY", {f["code"] for f in result["findings"]})

    def test_refuse_anchors_aliases_and_explicit_tags(self):
        for extra in ("metadata: &anchor {a: b}\n", "metadata: *missing\n",
                      "metadata: !!map {a: b}\n"):
            result = self.report(skill(extra=extra))
            self.assertFalse(result["coverage_complete"])
            self.assertIn("SKILLS_YAML_UNSUPPORTED", {f["code"] for f in result["findings"]})

    def test_refuse_yaml_limits_and_invalid_headers(self):
        for raw, code in (("Instructions only.", "SKILLS_HEADER"),
                          (skill(extra="metadata: [\n"), "SKILLS_YAML"),
                          (skill(extra="vendor: " + "[" * 25 + "0" + "]" * 25 + "\n"), "SKILLS_LIMIT"),
                          (skill(extra="vendor: " + "a" * 65536 + "\n"), "SKILLS_LIMIT")):
            result = self.report(raw)
            self.assertFalse(result["coverage_complete"])
            self.assertIn(code, {f["code"] for f in result["findings"]})

    def test_recommendation_limits(self):
        self.assertIn("SKILLS_EMPTY_BODY", self.codes(skill(body="")))
        self.assertIn("SKILLS_LENGTH", self.codes(skill(body="Example\n" * 501)))

    def test_simple_local_links_only(self):
        path = self.write(skill(body="[exists](references/guide.md) [missing](assets/no.txt)\n"
                                     "[outside](../private.txt) [external](https://example.invalid/x)\n"
                                     "[anchor](#example)\n"
                                     "[encoded](references/guide%20two.md)\n"
                                     "~~~sh\n[ignored](missing-in-fence.md)\n~~~"))
        (path.parent / "references").mkdir()
        (path.parent / "references" / "guide.md").touch()
        (path.parent / "references" / "guide two.md").touch()
        result = review(path)
        self.assertEqual({f["code"] for f in result["findings"]},
                         {"SKILLS_REFERENCE_MISSING", "SKILLS_REFERENCE_SCOPE"})
        self.assertFalse(result["coverage_complete"])

    def test_reference_path_traversal_and_link_refusal(self):
        path = self.write(skill(body="[escape](%2e%2e/secret.txt)\n[link](references/private.txt)"))
        target = self.root / "private.txt"
        target.write_text("private content", encoding="utf-8")
        try:
            (path.parent / "references").symlink_to(self.root, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Symlinks unavailable")
        result = review(path)
        self.assertEqual({f["code"] for f in result["findings"]},
                         {"SKILLS_REFERENCE_SCOPE", "SKILLS_REFERENCE_LINK"})
        self.assertNotIn("private content", json.dumps(result))

    def test_duplicate_skill_names_are_review_warnings(self):
        self.write(skill(), "claude/demo")
        self.write(skill(), "codex/demo")
        result = review(self.root)
        self.assertEqual(result["skills_checked"], 2)
        self.assertEqual([f["code"] for f in result["findings"]], ["SKILLS_DUPLICATE_NAME"] * 2)

    def test_no_read_of_references_no_network_no_execution(self):
        path = self.write(skill(body="[script](scripts/example.py)"))
        (path.parent / "scripts").mkdir()
        script = path.parent / "scripts" / "example.py"
        script.write_text("raise RuntimeError('must never run')", encoding="utf-8")
        original_open = Path.open
        def guarded_open(obj, *args, **kwargs):
            if obj == script:
                raise AssertionError("Read of linked content")
            return original_open(obj, *args, **kwargs)
        with patch.object(Path, "open", guarded_open), \
             patch("subprocess.Popen", side_effect=AssertionError("Process executed")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("DNS requested")):
            self.assertEqual(review(path)["findings"], [])

    def test_redaction_and_exit_codes(self):
        synthetic = "ghp_" + "Z" * 30
        path = self.write(skill(body=synthetic))
        code, raw = self.cli([str(path), "--json"])
        self.assertEqual(code, 1)
        self.assertIn("SKILLS_SECRET", raw)
        self.assertNotIn(synthetic, raw)
        path = self.write(skill(extra="vendor-field: true\n"))
        self.assertEqual(self.cli([str(path)])[0], 0)
        self.assertEqual(self.cli([str(path), "--strict"])[0], 1)
        path = self.write("invalid")
        self.assertEqual(self.cli([str(path)])[0], 2)

    def test_empty_directory_and_oversized_input(self):
        self.assertEqual(self.cli([str(self.root)])[0], 2)
        self.assertIn("SKILLS_LIMIT", self.codes("x" * 1000001))


class RuleTests(unittest.TestCase):
    def test_catalog_available_without_yaml(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(main(["--list-rules", "--json"]), 0)
        self.assertEqual({rule["code"] for rule in json.loads(output.getvalue())["rules"]}, set(RULES))


if __name__ == "__main__":
    unittest.main()
