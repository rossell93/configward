import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from configward_skills import RULES, main, recommend, review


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

    def test_recommend_covers_new_terms_with_deterministic_order(self):
        paths = [self.write(skill(name=name, description=desc), name)
                 for name, desc in (("pdf", "Create PDF documents."),
                                    ("other-pdf", "Create PDF documents."),
                                    ("spreadsheet", "Prepare spreadsheet data."),
                                    ("irrelevant", "Review audio."))]
        candidates = [p.relative_to(self.root).as_posix() for p in paths]
        result = recommend(self.root, candidates, "pdf spreadsheet")
        self.assertEqual(result, recommend(self.root, list(reversed(candidates)), "PDF SPREADSHEET"))
        self.assertEqual(result["selected"], ["pdf/SKILL.md", "spreadsheet/SKILL.md"])
        self.assertEqual(result["covered_query_terms"], 2)
        self.assertEqual(result["selected_bytes"], paths[0].stat().st_size + paths[2].stat().st_size)
        self.assertEqual({r["path"]: r["decision"] for r in result["candidates"]},
                         {"pdf/SKILL.md": "selected", "other-pdf/SKILL.md": "no-new-query-terms",
                          "spreadsheet/SKILL.md": "selected", "irrelevant/SKILL.md": "no-query-match"})

    def test_recommend_english_common_words_do_not_select_unrelated_skill(self):
        pdf = self.write(skill(name="pdf", description="Create PDF report."), "pdf")
        video = self.write(skill(name="video", description="Use when a task involves video editing."), "video")
        candidates = [p.relative_to(self.root).as_posix() for p in (pdf, video)]
        report = recommend(self.root, candidates, "Use a PDF for the report")
        self.assertEqual(report["selected"], ["pdf/SKILL.md"])
        self.assertEqual(report["distinct_query_terms"], 2)
        self.assertEqual(report["covered_query_terms"], 2)
        decisions = {r["path"]: r["decision"] for r in report["candidates"]}
        self.assertEqual(decisions["video/SKILL.md"], "no-query-match")

    def test_recommend_spanish_common_words_do_not_select_unrelated_skill(self):
        pdf = self.write(skill(name="pdf", description="Crear PDF para informes."), "pdf")
        video = self.write(skill(name="video", description="Una opción para editar vídeo."), "video")
        candidates = [p.relative_to(self.root).as_posix() for p in (pdf, video)]
        report = recommend(self.root, candidates, "Una herramienta para PDF")
        self.assertEqual(report["selected"], ["pdf/SKILL.md"])
        self.assertEqual(report["distinct_query_terms"], 2)
        self.assertEqual(report["covered_query_terms"], 1)

    def test_recommend_only_common_words_returns_valid_no_selection(self):
        self.write(skill(description="Use when a task needs review."))
        report = recommend(self.root, ["demo/SKILL.md"], "Use when a")
        self.assertEqual(report["status"], "no-selection")
        self.assertEqual(report["selected"], [])
        self.assertEqual(report["distinct_query_terms"], 0)
        self.assertEqual(report["covered_query_terms"], 0)
        self.assertEqual(report["selected_bytes"], 0)

    def test_recommend_preserves_technical_acronyms_and_unicode_normalization(self):
        it = self.write(skill(name="it", description="IT support."), "it")
        mcp = self.write(skill(name="mcp", description="MCP café."), "mcp")
        candidates = [p.relative_to(self.root).as_posix() for p in (it, mcp)]
        report = recommend(self.root, candidates, "IT y MCP cafe\u0301")
        self.assertEqual(report["selected"], ["mcp/SKILL.md", "it/SKILL.md"])
        self.assertEqual(report["covered_query_terms"], 3)

    def test_recommend_enforces_budget_and_selection_limit(self):
        large = self.write(skill(name="large", description="needle café", body="x" * 400), "large")
        small = self.write(skill(name="small", description="needle"), "small")
        cafe = self.write(skill(name="cafe", description="café"), "cafe")
        candidates = [p.relative_to(self.root).as_posix() for p in (large, small, cafe)]
        report = recommend(self.root, candidates, "needle cafe\u0301",
                           byte_budget=small.stat().st_size + cafe.stat().st_size)
        self.assertEqual(set(report["selected"]), {"small/SKILL.md", "cafe/SKILL.md"})
        self.assertLessEqual(report["selected_bytes"], report["byte_budget"])
        report = recommend(self.root, candidates, "needle café", limit=1,
                           byte_budget=small.stat().st_size + cafe.stat().st_size)
        self.assertEqual(len(report["selected"]), 1)
        self.assertIn("selection-limit", {row["decision"] for row in report["candidates"]})
        report = recommend(self.root, candidates, "needle café", byte_budget=1)
        self.assertEqual(report["status"], "no-selection")
        self.assertEqual(report["selected_bytes"], 0)
        self.assertTrue(all(r["decision"] == "byte-budget" for r in report["candidates"]))

    def test_recommend_withholds_duplicate_names_warnings_and_credentials(self):
        secret = "ghp_" + "Z" * 30
        paths = [self.write(skill(description="needle"), "a/demo"),
                 self.write(skill(description="needle"), "b/demo"),
                 self.write(skill(name="warn", description="needle", extra="allowed-tools: Bash\n"), "warn"),
                 self.write(skill(name="bad", description="needle", body=secret), "bad"),
                 self.write(skill(name="good", description="needle PRIVATE_DESCRIPTION"), "good")]
        result = recommend(self.root, [p.relative_to(self.root).as_posix() for p in paths], "needle")
        self.assertEqual(result["selected"], ["good/SKILL.md"])
        self.assertEqual([r["decision"] for r in result["candidates"]].count("duplicate-name-review"), 2)
        self.assertEqual([r["decision"] for r in result["candidates"]].count("review-required"), 2)
        self.assertNotIn(secret, json.dumps(result))
        self.assertNotIn("PRIVATE_DESCRIPTION", json.dumps(result))

    def test_recommend_refuses_invalid_paths_and_options(self):
        path = self.write(skill(description="needle"))
        for candidates in ([], ["demo/SKILL.md"] * 2, ["../demo/SKILL.md"],
                           [str(path)], ["demo//SKILL.md"], ["demo\\SKILL.md"]):
            with self.subTest(candidates=candidates), self.assertRaises((ValueError, OSError)):
                recommend(self.root, candidates, "needle")
        for query in ("", "???", "ghp_" + "Z" * 30, "a" * 1025):
            with self.assertRaises(ValueError):
                recommend(self.root, ["demo/SKILL.md"], query)
        for options in ({"limit": True}, {"byte_budget": 0}, {"limit": 65}):
            with self.assertRaises(ValueError):
                recommend(self.root, ["demo/SKILL.md"], "needle", **options)

    def test_recommend_cli_reads_only_selected_candidate_and_never_executes(self):
        path = self.write(skill(description="needle", body="[reference](guide.md)"))
        reference = path.parent / "guide.md"
        reference.write_text("PRIVATE_REFERENCE", encoding="utf-8")
        omitted = self.write(skill(name="omitted", description="needle"), "omitted")
        before = path.read_bytes(), reference.read_bytes(), omitted.read_bytes()
        original_open = Path.open
        def guarded_open(obj, *args, **kwargs):
            if obj in (reference, omitted):
                raise AssertionError("Read of unselected content")
            return original_open(obj, *args, **kwargs)
        with patch.object(Path, "open", guarded_open), \
             patch("subprocess.Popen", side_effect=AssertionError("Process executed")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("DNS requested")):
            code, raw = self.cli([str(self.root), "--recommend", "needle", "--candidate", "demo/SKILL.md"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(raw)["selected"], ["demo/SKILL.md"])
        self.assertNotIn("PRIVATE_REFERENCE", raw)
        self.assertEqual((path.read_bytes(), reference.read_bytes(), omitted.read_bytes()), before)

    def test_recommend_rejects_linked_candidates(self):
        target = self.write(skill(description="needle"))
        link = self.root / "linked"
        try:
            link.symlink_to(target.parent, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Symlinks unavailable")
        with self.assertRaises(ValueError):
            recommend(self.root, ["linked/SKILL.md"], "needle")

    def test_recommend_distinguishes_c_family_language_markers(self):
        candidates = [
            self.write(skill(name="c-language", description="C programming."), "c-language"),
            self.write(skill(name="cpp", description="C++ programming."), "cpp"),
            self.write(skill(name="csharp", description="C# programming."), "csharp"),
        ]
        paths = [p.relative_to(self.root).as_posix() for p in candidates]
        for query, wanted in (
            ("C", {"c-language/SKILL.md"}),
            ("C++", {"cpp/SKILL.md"}),
            ("C#", {"csharp/SKILL.md"}),
            ("C++ y C#", {"cpp/SKILL.md", "csharp/SKILL.md"}),
        ):
            with self.subTest(query=query):
                result = recommend(self.root, paths, query)
                self.assertEqual(set(result["selected"]), wanted)
                self.assertEqual(result["covered_query_terms"], len(wanted))

    def test_recommend_normal_punctuation_remains_a_separator(self):
        pdf = self.write(skill(name="pdf", description="PDF documents."), "pdf")
        sheet = self.write(skill(name="spreadsheet", description="Spreadsheet data."), "spreadsheet")
        paths = [p.relative_to(self.root).as_posix() for p in (pdf, sheet)]
        for query in ("PDF, spreadsheet.", "(PDF); spreadsheet!", "PDF # spreadsheet"):
            with self.subTest(query=query):
                self.assertEqual(set(recommend(self.root, paths, query)["selected"]), set(paths))

    def test_recommend_scope_requires_explicit_term_before_ranking(self):
        path = self.write(skill(name="mcp-review", description="Compare JSON MCP settings and migration.",
                                extra='metadata:\n  configward-required-query-term: "MCP"\n'), "mcp-review")
        candidates = ["mcp-review/SKILL.md"]
        self.assertEqual(review(path)["findings"], [])
        for query in ("Compare hotel prices", "What is JSON", "Migración de aves", "MCPS JSON"):
            with self.subTest(query=query):
                result = recommend(self.root, candidates, query)
                self.assertEqual(result["selected"], [])
                self.assertEqual(result["candidates"][0]["decision"], "scope-mismatch")
        for query in ("Review MCP JSON", "Comparar configuración mcp JSON"):
            with self.subTest(query=query):
                self.assertEqual(recommend(self.root, candidates, query)["selected"], candidates)
        self.assertEqual(recommend(self.root, candidates, "MCP JSON", byte_budget=1)["selected"], [])

    def test_recommend_invalid_scope_requires_review_without_exposing_value(self):
        for value in ('""', '"MCP JSON"', '"the"', '"x-PRIVATE_SCOPE"', '"x"', '"' + 'x' * 65 + '"'):
            with self.subTest(value=value):
                path = self.write(skill(description="Review MCP JSON.",
                                        extra="metadata:\n  configward-required-query-term: " + value + "\n"))
                result = review(path)
                self.assertIn("SKILLS_QUERY_SCOPE", {f["code"] for f in result["findings"]})
                report = recommend(self.root, ["demo/SKILL.md"], "MCP JSON")
                self.assertEqual(report["selected"], [])
                self.assertEqual(report["candidates"][0]["decision"], "review-required")
                self.assertNotIn("PRIVATE_SCOPE", json.dumps(report))

    def test_recommend_scope_does_not_change_unscoped_candidate_or_bytes(self):
        general = self.write(skill(name="general", description="Compare hotel prices."), "general")
        specialist = self.write(skill(name="mcp-review", description="Compare JSON MCP settings.",
                                     extra='metadata:\n  configward-required-query-term: "MCP"\n'), "mcp-review")
        paths = ["general/SKILL.md", "mcp-review/SKILL.md"]
        before = (general.read_bytes(), specialist.read_bytes())
        result = recommend(self.root, paths, "Compare hotel prices")
        self.assertEqual(result["selected"], [paths[0]])
        self.assertEqual(result["selected_bytes"], len(before[0]))
        self.assertEqual(result, recommend(self.root, list(reversed(paths)), "Compare hotel prices"))
        self.assertEqual((general.read_bytes(), specialist.read_bytes()), before)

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
