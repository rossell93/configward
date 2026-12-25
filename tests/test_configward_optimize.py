import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from configward_optimize import main, review


PARAGRAPH = "Review the proposed implementation before making any changes to the project and run all relevant tests before integration."


class OptimizeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.encode("utf-8"))
        return path

    def cli(self, args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = main(args)
        return code, output.getvalue()

    def test_inventory_uses_exact_bytes_and_explicit_proxy(self):
        path = self.write("AGENTS.md", "\ufeffInformación.\r\n第二行\r\n")
        report = review(path)
        row = report["files"][0]
        self.assertEqual(row["bytes"], len(path.read_bytes()))
        self.assertEqual(row["characters"], len("Información.\r\n第二行\r\n"))
        self.assertEqual(row["lines"], 2)
        self.assertEqual(row["token_proxy"], (row["bytes"] + 3) // 4)
        self.assertIn("not measured model tokens", report["token_proxy_method"])

    def test_duplicate_group_coordinates_and_disjoint_byte_totals(self):
        self.write("AGENTS.md", PARAGRAPH + "\n\n" + PARAGRAPH + "\n")
        self.write("CLAUDE.md", "Intro.\n\n" + PARAGRAPH + "\n")
        report = review(self.root)
        self.assertEqual(report["summary"]["duplicate_groups"], 1)
        group = report["duplicate_groups"][0]
        self.assertEqual(group["occurrences"], [
            {"path": "AGENTS.md", "line_start": 1, "line_end": 1},
            {"path": "AGENTS.md", "line_start": 3, "line_end": 3},
            {"path": "CLAUDE.md", "line_start": 3, "line_end": 3},
        ])
        size = len(PARAGRAPH.encode("utf-8"))
        self.assertEqual(group["within_file_redundant_bytes"], size)
        self.assertEqual(group["cross_file_repeated_bytes"], size)

    def test_exact_paragraphs_not_semantic_similarity(self):
        self.write("AGENTS.md", PARAGRAPH + "\n\n" + PARAGRAPH.replace("all", "some") + "\n")
        self.assertEqual(review(self.root)["duplicate_groups"], [])

    def test_fenced_code_metadata_and_structural_blocks_excluded(self):
        path = self.write("skills/demo/SKILL.md",
            "---\nname: demo\ndescription: " + PARAGRAPH + "\n---\n\n"
            + PARAGRAPH + "\n\n~~~~text\n" + PARAGRAPH + "\n~~~\n"
            + PARAGRAPH + "\n~~~~\n\n# Heading\n" + PARAGRAPH
            + "\n\n- item\n" + PARAGRAPH + "\n\n" + PARAGRAPH + "\n")
        group = review(path)["duplicate_groups"][0]
        self.assertEqual(len(group["occurrences"]), 2)
        self.assertEqual(group["occurrences"][0]["line_start"], 6)
        self.assertEqual(group["occurrences"][1]["line_start"], 20)

    def test_multiline_html_comment_does_not_count_as_repeated_prose(self):
        path = self.write("AGENTS.md", "<!--\n\n" + PARAGRAPH + "\n\n-->\n\n"
                          + PARAGRAPH + "\n\n" + PARAGRAPH + "\n")
        report = review(path)
        self.assertEqual(len(report["duplicate_groups"]), 1)
        self.assertEqual(report["duplicate_groups"][0]["occurrences"], [
            {"path": "AGENTS.md", "line_start": 7, "line_end": 7},
            {"path": "AGENTS.md", "line_start": 9, "line_end": 9},
        ])
        self.assertEqual(report["duplicate_groups"][0]["within_file_redundant_bytes"],
                         len(PARAGRAPH.encode("utf-8")))
        self.assertEqual(report["files"][0]["bytes"], len(path.read_bytes()))

    def test_comment_fences_and_unclosed_comment_are_not_prose(self):
        path = self.write("AGENTS.md", PARAGRAPH + "\n\n<!--\n\n~~~\n\n"
                          + PARAGRAPH + "\n\n-->\n\n" + PARAGRAPH
                          + "\n\n  <!--\n\n" + PARAGRAPH + "\n")
        report = review(path)
        self.assertEqual(len(report["duplicate_groups"]), 1)
        self.assertEqual([row["line_start"] for row in report["duplicate_groups"][0]["occurrences"]],
                         [1, 11])

    def test_fenced_comment_markers_and_closed_comments_keep_later_prose(self):
        path = self.write("AGENTS.md", "~~~text\n<!--\n~~~\n\n"
                          "<!-- first --> <!-- second -->\n\n"
                          + PARAGRAPH + "\n\n" + PARAGRAPH + "\n")
        report = review(path)
        self.assertEqual(len(report["duplicate_groups"]), 1)
        self.assertEqual([row["line_start"] for row in report["duplicate_groups"][0]["occurrences"]],
                         [7, 9])

    def test_indented_comment_marker_does_not_hide_later_prose(self):
        for indent in ("    ", "\t", "  \t"):
            with self.subTest(indent=indent):
                path = self.write("AGENTS.md", indent + "<!-- literal code\n\n"
                                  + PARAGRAPH + "\n\n" + PARAGRAPH + "\n")
                report = review(path)
                self.assertEqual(len(report["duplicate_groups"]), 1)
                self.assertEqual([row["line_start"] for row in
                                  report["duplicate_groups"][0]["occurrences"]], [3, 5])
                self.assertEqual(report["files"][0]["bytes"], len(path.read_bytes()))

    def test_dashboard_preserves_real_duplicate_locations_after_indented_code(self):
        import configward_dashboard as dashboard
        private = PARAGRAPH + " Private synthetic instruction marker."
        path = self.write("AGENTS.md", "    <!-- literal code\n\n"
                          + private + "\n\n" + private + "\n")
        original = path.read_bytes()
        report = dashboard.build_report(self.root)
        context = next(s for s in report["sections"] if s["title"] == "Context inventory")
        self.assertEqual(context["metrics"]["Duplicate groups"], 1)
        self.assertEqual(context["metrics"]["UTF-8 bytes"], len(original))
        self.assertEqual([row["location"] for row in context["rows"]
                          if row["code"] == "DUPLICATE_LOCATION"],
                         ["AGENTS.md:3-3", "AGENTS.md:5-5"])
        self.assertNotIn(private, json.dumps(report))
        self.assertNotIn(private, dashboard.render_html(report))
        self.assertEqual(path.read_bytes(), original)

    def test_multiline_paragraph_uses_normalized_newlines(self):
        block = PARAGRAPH.replace("project and", "project\nand")
        self.write("AGENTS.md", block.replace("\n", "\r\n") + "\r\n")
        self.write("GEMINI.md", block + "\n")
        group = review(self.root)["duplicate_groups"][0]
        self.assertEqual(group["normalized_paragraph_bytes"], len(block.encode()))
        self.assertEqual(group["occurrences"][0]["line_end"], 2)

    def test_unclosed_front_matter_and_short_text_not_candidates(self):
        self.write("skills/demo/SKILL.md", "---\n" + PARAGRAPH + "\n\n" + PARAGRAPH)
        self.write("AGENTS.md", "Short text.\n\nShort text.\n")
        self.assertEqual(review(self.root)["duplicate_groups"], [])

    def test_only_supported_files_and_no_sibling_scan_for_single_file(self):
        selected = self.write("AGENTS.md", PARAGRAPH)
        self.write("CLAUDE.md", PARAGRAPH)
        self.write("README.md", PARAGRAPH)
        self.write("node_modules/AGENTS.md", PARAGRAPH)
        self.write(".mcp.json", "{}")
        self.assertEqual(review(selected)["summary"]["files_reviewed"], 1)
        self.assertEqual(review(self.root)["summary"]["files_reviewed"], 2)

    def test_budget_thresholds_and_exit_codes(self):
        path = self.write("AGENTS.md", "abcde")
        report = review(path, file_budget=5, corpus_budget=5)
        self.assertEqual(report["findings"], [])
        report = review(path, file_budget=4, corpus_budget=4)
        self.assertEqual({f["code"] for f in report["findings"]},
                         {"CONTEXT_FILE_BUDGET", "CONTEXT_CORPUS_BUDGET"})
        self.assertEqual(self.cli([str(path), "--file-budget", "4"])[0], 0)
        self.assertEqual(self.cli([str(path), "--file-budget", "4", "--strict"])[0], 1)

    def test_incomplete_review_cannot_pass(self):
        self.assertEqual(self.cli([str(self.root)])[0], 2)
        self.write("AGENTS.md", "x" * 1000001)
        bad = self.root / "CLAUDE.md"
        bad.write_bytes(b"\xff")
        report = review(self.root)
        self.assertFalse(report["coverage_complete"])
        self.assertEqual({item["reason"] for item in report["incomplete"]},
                         {"file_size_limit", "read_error", "no_readable_instruction_files"})

    def test_resource_limits_are_visible(self):
        self.write("AGENTS.md", PARAGRAPH + "\n\n" + PARAGRAPH)
        self.write("CLAUDE.md", PARAGRAPH)
        for constant, value, reason in (
            ("MAX_FILES", 1, "file_count_limit"),
            ("MAX_TOTAL_BYTES", 1, "corpus_read_limit"),
            ("MAX_CANDIDATES", 1, "paragraph_candidate_limit"),
        ):
            with self.subTest(constant=constant), patch("configward_optimize." + constant, value):
                report = review(self.root)
                self.assertFalse(report["coverage_complete"])
                self.assertIn(reason, {item["reason"] for item in report["incomplete"]})

    def test_symlink_not_read(self):
        private = self.write("private.txt", PARAGRAPH)
        link = self.root / "AGENTS.md"
        try:
            link.symlink_to(private)
        except (OSError, NotImplementedError):
            self.skipTest("Symlinks unavailable")
        report = review(self.root)
        self.assertFalse(report["coverage_complete"])
        self.assertEqual(report["summary"]["files_reviewed"], 0)
        with self.assertRaises(ValueError):
            review(link)

    def test_replaced_instruction_is_not_counted_as_reviewed(self):
        selected = self.write("AGENTS.md", PARAGRAPH)
        stable = self.write("CLAUDE.md", "Stable instructions.\n")
        replacement = self.write("replacement.txt", "Synthetic replacement.\n")
        original_path_open, original_os_open = Path.open, os.open

        def replace_before_open(path):
            if isinstance(path, (str, os.PathLike)) and Path(path) == selected and replacement.exists():
                os.replace(replacement, selected)

        def path_open(path, *args, **kwargs):
            replace_before_open(path)
            return original_path_open(path, *args, **kwargs)

        def os_open(path, *args, **kwargs):
            replace_before_open(path)
            return original_os_open(path, *args, **kwargs)

        # Force the actual filesystem replacement between inspection and open;
        # the file reader, report generation and CLI remain real.
        with patch.object(Path, "open", path_open), patch("os.open", os_open):
            code, raw = self.cli([str(self.root), "--json"])
        report = json.loads(raw)
        self.assertEqual(code, 2)
        self.assertFalse(report["coverage_complete"])
        self.assertIn({"path": "AGENTS.md", "reason": "read_error"}, report["incomplete"])
        self.assertEqual([row["path"] for row in report["files"]], ["CLAUDE.md"])
        self.assertEqual(report["summary"]["bytes"], len(stable.read_bytes()))
        self.assertEqual(selected.read_text(), "Synthetic replacement.\n")

    def test_hardlinked_instruction_is_not_read(self):
        private = self.write("private.txt", PARAGRAPH)
        selected = self.root / "AGENTS.md"
        try:
            os.link(private, selected)
        except (OSError, NotImplementedError):
            self.skipTest("Hard links unavailable")
        before = private.read_bytes()
        code, raw = self.cli([str(self.root), "--json"])
        report = json.loads(raw)
        self.assertEqual(code, 2)
        self.assertFalse(report["coverage_complete"])
        self.assertEqual(report["summary"]["files_reviewed"], 0)
        self.assertIn({"path": "AGENTS.md", "reason": "link_or_nonregular_file"}, report["incomplete"])
        self.assertEqual(private.read_bytes(), before)

    def test_report_contains_no_instruction_content_and_no_writes(self):
        private = PARAGRAPH + " Confidential synthetic marker."
        path = self.write("AGENTS.md", private + "\n\n" + private)
        before = path.read_bytes()
        with patch("subprocess.Popen", side_effect=AssertionError("Process executed")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("DNS requested")):
            code, raw = self.cli([str(path), "--json"])
        self.assertEqual(code, 0)
        self.assertNotIn(private, raw)
        self.assertNotIn("Confidential synthetic marker", raw)
        self.assertEqual(json.loads(raw)["summary"]["duplicate_groups"], 1)
        self.assertEqual(path.read_bytes(), before)

    def test_empty_file_warns(self):
        path = self.write("AGENTS.md", " \n")
        self.assertEqual(review(path)["findings"], [
            {"code": "CONTEXT_EMPTY", "severity": "warning", "path": "AGENTS.md"}
        ])


if __name__ == "__main__":
    unittest.main()
