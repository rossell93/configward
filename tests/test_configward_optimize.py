import contextlib
import io
import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import configward_optimize as optimize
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

    @contextlib.contextmanager
    def reparse_directories(self, names):
        # Local fixture directories only: simulate Windows reparse metadata
        # without creating a real junction or accessing a network location.
        paths = {self.root.absolute() / name for name in names}
        real_lstat = Path.lstat
        reparse = 0x400

        def lstat(path, *args, **kwargs):
            info = real_lstat(path, *args, **kwargs)
            if path in paths:
                return SimpleNamespace(st_mode=info.st_mode, st_file_attributes=reparse)
            return info

        with patch.object(stat, "FILE_ATTRIBUTE_REPARSE_POINT", reparse, create=True), \
                patch.object(Path, "lstat", new=lstat):
            yield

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
        one = review(selected)
        all_files = review(self.root)
        self.assertEqual(one["summary"]["files_reviewed"], 1)
        self.assertEqual(all_files["summary"]["files_reviewed"], 2)
        for report in (one, all_files):
            self.assertTrue(report["coverage_complete"])
            self.assertEqual(report["incomplete"], [])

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

    def test_linked_directory_is_unassessed_without_reading_target(self):
        valid = self.write("AGENTS.md", "Keep review local.\n")
        original = valid.read_bytes()
        with tempfile.TemporaryDirectory() as external:
            target = Path(external) / "CLAUDE.md"
            private = "Synthetic private outside instruction."
            target.write_bytes(private.encode())
            original_target = target.read_bytes()
            link = self.root / "linked"
            try:
                link.symlink_to(target.parent, target_is_directory=True)
                (self.root / "node_modules").symlink_to(target.parent, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("directory symlinks unavailable")
            with patch.object(optimize.gate, "_read", wraps=optimize.gate._read) as reads:
                report = review(self.root)
            self.assertFalse(report["coverage_complete"])
            reads.assert_called_once_with(valid, optimize.LIMIT)
            self.assertEqual(report["incomplete"], [
                {"path": "linked", "reason": "linked_directory"},
            ])
            self.assertEqual([row["path"] for row in report["files"]], ["AGENTS.md"])
            self.assertEqual(report["summary"]["files_reviewed"], 1)
            self.assertEqual(report["findings"], [])
            code, raw = self.cli([str(self.root), "--json"])
            self.assertEqual(code, 2)
            self.assertEqual(json.loads(raw), report)
            code, raw = self.cli([str(self.root), "--strict"])
            self.assertEqual(code, 2)
            self.assertIn('UNASSESSED linked_directory "linked"', raw)
            for output in (json.dumps(report), raw):
                self.assertNotIn(private, output)
                self.assertNotIn(str(target.parent), output)
            self.assertEqual(valid.read_bytes(), original)
            self.assertEqual(target.read_bytes(), original_target)

    def test_reparse_directory_is_unassessed_without_descending(self):
        valid = self.write("AGENTS.md", "Keep review local.\n")
        hidden = self.write("junction/CLAUDE.md", "Synthetic hidden instruction.\n")
        original = hidden.read_bytes()
        with self.reparse_directories(["junction"]), \
                patch.object(optimize.gate, "_read", wraps=optimize.gate._read) as reads:
            report = review(self.root)
        self.assertFalse(report["coverage_complete"])
        reads.assert_called_once_with(valid, optimize.LIMIT)
        self.assertEqual(report["incomplete"], [
            {"path": "junction", "reason": "linked_directory"},
        ])
        self.assertEqual(report["summary"]["files_reviewed"], 1)
        self.assertEqual(report["findings"], [])
        self.assertNotIn("Synthetic hidden instruction", json.dumps(report))
        self.assertEqual(hidden.read_bytes(), original)

    def test_instruction_named_directory_unassessed_but_nested_instruction_reviewed(self):
        selected = self.write("AGENTS.md", "Local instruction.\n")
        nested = self.write("CLAUDE.md/GEMINI.md", "Nested instruction.\n")
        other = self.write("mcp.json/AGENTS.md", "Ordinary directory instruction.\n")
        self.write("node_modules/SKILL.md", "Excluded dependency instruction.\n")
        originals = {path: path.read_bytes() for path in (selected, nested, other)}
        report = review(self.root)
        self.assertFalse(report["coverage_complete"])
        self.assertEqual(report["incomplete"], [
            {"path": "CLAUDE.md", "reason": "link_or_nonregular_file"},
        ])
        self.assertEqual({row["path"] for row in report["files"]},
                         {"AGENTS.md", "CLAUDE.md/GEMINI.md", "mcp.json/AGENTS.md"})
        self.assertEqual(report["summary"]["files_reviewed"], 3)
        self.assertEqual(report["summary"]["bytes"], sum(map(len, originals.values())))
        self.assertEqual(report["findings"], [])
        code, raw = self.cli([str(self.root), "--json", "--strict"])
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(raw), report)
        self.assertTrue(review(selected)["coverage_complete"])
        for path, data in originals.items():
            self.assertEqual(path.read_bytes(), data)

    def test_directory_errors_keep_existing_aggregate_without_private_paths(self):
        valid = self.write("AGENTS.md", "Keep review local.\n")
        blocked = self.root.absolute() / "blocked"
        blocked.mkdir()
        private = "Synthetic private discovery exception"
        original_lstat = Path.lstat

        def lstat(path, *args, **kwargs):
            if path == blocked:
                raise PermissionError(13, private, str(blocked))
            return original_lstat(path, *args, **kwargs)

        def walk(root, *, followlinks, onerror):
            self.assertFalse(followlinks)
            onerror(PermissionError(13, private, str(self.root / "another")))
            dirs = ["blocked"]
            yield str(root), dirs, ["AGENTS.md"]
            self.assertEqual(dirs, [])

        with patch.object(Path, "lstat", new=lstat), \
                patch.object(optimize.os, "walk", side_effect=walk), \
                patch.object(optimize.gate, "_read", wraps=optimize.gate._read) as reads:
            report = review(self.root)
        self.assertFalse(report["coverage_complete"])
        reads.assert_called_once_with(valid, optimize.LIMIT)
        self.assertEqual(report["summary"]["files_reviewed"], 1)
        self.assertEqual(report["incomplete"], [
            {"reason": "directory_access_error", "count": 2},
        ])
        self.assertNotIn(private, json.dumps(report))
        self.assertNotIn(str(self.root), json.dumps(report))

    def test_directory_omission_overflow_is_bounded_and_counted(self):
        self.write("AGENTS.md", "Keep review local.\n")
        names = [f"omitted-{i:02d}" for i in range(5)]
        for name in names:
            (self.root / name).mkdir()
        with self.reparse_directories(names), patch.object(optimize, "MAX_FILES", 2):
            report = review(self.root)
            code, raw = self.cli([str(self.root), "--json"])
            text_code, detail = self.cli([str(self.root), "--strict"])
        self.assertFalse(report["coverage_complete"])
        self.assertEqual(report["incomplete"], [
            {"reason": "directory_omission_limit", "count": 3},
            {"path": names[0], "reason": "linked_directory"},
            {"path": names[1], "reason": "linked_directory"},
        ])
        self.assertEqual(report["summary"]["files_reviewed"], 1)
        self.assertEqual(report["findings"], [])
        self.assertEqual((code, text_code), (2, 2))
        self.assertEqual(json.loads(raw), report)
        self.assertIn("UNASSESSED directory_omission_limit (3 additional directory omissions not listed)", detail)
        for name in names[2:]:
            self.assertNotIn(name, raw)
            self.assertNotIn(name, detail)

    def test_dashboard_context_reports_omissions_and_overflow_without_findings(self):
        import configward_dashboard as dashboard
        valid = self.write("AGENTS.md", "Keep review local.\n")
        self.write(".mcp.json", '{"mcpServers":{"demo":{"command":"demo"}}}')
        original = valid.read_bytes()
        names = [f"omitted-{i:02d}" for i in range(5)]
        for name in names:
            (self.root / name).mkdir()
        with self.reparse_directories(names), patch.object(optimize, "MAX_FILES", 2):
            report = dashboard.build_report(self.root)
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = dashboard.main([str(self.root), "--strict", "--json"])
        context = next(s for s in report["sections"] if s["title"] == "Context inventory")
        self.assertEqual(context["state"], "incomplete")
        self.assertEqual(context["finding_count"], 0)
        self.assertEqual(context["metrics"]["Instruction files"], 1)
        self.assertEqual(context["rows"][:3], [
            dashboard._row("unassessed", "directory_omission_limit", "",
                           "3 additional directory omissions not listed."),
            dashboard._row("unassessed", "linked_directory", names[0]),
            dashboard._row("unassessed", "linked_directory", names[1]),
        ])
        self.assertEqual(context["omitted_rows"], 0)
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(output.getvalue()), report)
        self.assertTrue(report["review_incomplete"])
        self.assertFalse(report["has_findings"])
        html = dashboard.render_html(report)
        self.assertIn("3 additional directory omissions not listed.", html)
        self.assertIn("linked_directory", html)
        self.assertNotIn(str(self.root), json.dumps(context))
        self.assertEqual(valid.read_bytes(), original)

    def test_dashboard_context_row_cap_keeps_aggregate_count(self):
        import configward_dashboard as dashboard
        self.write("AGENTS.md", "Keep review local.\n")
        names = [f"omitted-{i:03d}" for i in range(108)]
        for name in names:
            (self.root / name).mkdir()
        with self.reparse_directories(names), patch.object(optimize, "MAX_FILES", 105):
            context = dashboard._optimize(self.root)
        self.assertEqual(context["state"], "incomplete")
        self.assertEqual(context["finding_count"], 0)
        self.assertEqual(context["rows"][0], dashboard._row(
            "unassessed", "directory_omission_limit", "",
            "3 additional directory omissions not listed."))
        self.assertEqual(len(context["rows"]), dashboard.MAX_ROWS)
        # One aggregate, 105 retained details, one file inventory = 107 rows.
        self.assertEqual(context["omitted_rows"], 7)
        self.assertEqual(context["rows"][-1]["location"], names[98])
        self.assertNotIn(names[105], json.dumps(context))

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
