import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import configward_dashboard as dashboard
import configward_workflow as workflow


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def cli(self, *args):
        output, errors = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            code = dashboard.main([str(self.root), *args])
        return code, output.getvalue(), errors.getvalue()

    def sections(self, result):
        return {s["title"]: s for s in result["sections"]}

    def test_clean_project_and_default_optional_sections(self):
        self.write(".mcp.json", '{"mcpServers":{"demo":{"command":"demo"}}}')
        self.write("AGENTS.md", "Run the relevant checks.")
        report = dashboard.build_report(self.root)
        items = self.sections(report)
        self.assertFalse(report["review_incomplete"])
        self.assertFalse(report["has_findings"])
        self.assertEqual(items["Diagnostics"]["metrics"]["Files checked"], 2)
        self.assertEqual(items["MCP risk review"]["metrics"]["Servers analyzed"], 1)
        self.assertEqual(items["Agent Skills"]["state"], "not-requested")
        self.assertEqual(items["Workflow and Agents"]["state"], "not-requested")
        self.assertEqual(self.cli("--strict")[0], 0)

    def test_separate_risk_and_diagnostic_counts(self):
        self.write(".mcp.json", '{"mcpServers":{"demo":{"url":"http://example.invalid"}}}')
        report = dashboard.build_report(self.root)
        items = self.sections(report)
        self.assertEqual(items["Diagnostics"]["finding_count"], 0)
        self.assertEqual(items["MCP risk review"]["metrics"]["Medium"], 1)
        self.assertEqual(items["Context inventory"]["state"], "not-applicable")
        self.assertEqual(self.cli()[0], 0)
        self.assertEqual(self.cli("--strict", "--json")[0], 1)

    def test_incomplete_is_not_success_even_with_report(self):
        self.write(".mcp.json", "{")
        code, raw, errors = self.cli("--json")
        self.assertEqual((code, errors), (2, ""))
        result = json.loads(raw)
        self.assertTrue(result["review_incomplete"])
        self.assertEqual(self.sections(result)["MCP risk review"]["state"], "incomplete")

    def test_empty_project_is_incomplete(self):
        code, raw, _ = self.cli("--json")
        self.assertEqual(code, 2)
        self.assertTrue(json.loads(raw)["review_incomplete"])

    def test_optional_skills_unavailable_explicitly(self):
        self.write("AGENTS.md", "Review changes.")
        with patch.object(dashboard.skills, "review", side_effect=RuntimeError("dependency missing")):
            report = dashboard.build_report(self.root, include_skills=True)
        self.assertTrue(report["review_incomplete"])
        self.assertEqual(self.sections(report)["Agent Skills"]["state"], "unavailable")

    def test_skills_with_valid_optional_dependency(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("Skills extra not installed")
        self.write("demo/SKILL.md", "---\nname: demo\ndescription: Synthetic example.\n---\nReview the example.\n")
        report = dashboard.build_report(self.root, include_skills=True)
        self.assertEqual(self.sections(report)["Agent Skills"]["state"], "reviewed")
        self.assertEqual(self.sections(report)["Agent Skills"]["metrics"]["Skills checked"], 1)

    def test_optional_workflow_does_not_export_evidence_or_title(self):
        self.write("AGENTS.md", "Review changes.")
        plan = workflow.new_plan("Private synthetic title.", acceptance=["Private criterion."])
        plan = workflow.record(plan, "task-1", "plan", "Private evidence.")
        file = self.write("workflow.json", json.dumps(plan))
        report = dashboard.build_report(self.root, plan_path=file)
        section = self.sections(report)["Workflow and Agents"]
        self.assertEqual(section["metrics"]["Recorded phases"], 1)
        self.assertEqual(section["metrics"]["Assignment proposals"], 1)
        raw = json.dumps(report)
        for value in ("Private synthetic title.", "Private criterion.", "Private evidence."):
            self.assertNotIn(value, raw)
        self.assertNotIn("ticket", raw)

    def test_invalid_workflow_retains_other_sections(self):
        self.write("AGENTS.md", "Review changes.")
        file = self.write("workflow.json", "{")
        result = dashboard.build_report(self.root, plan_path=file)
        self.assertTrue(result["review_incomplete"])
        self.assertEqual(self.sections(result)["Diagnostics"]["state"], "reviewed")
        self.assertEqual(self.sections(result)["Workflow and Agents"]["state"], "unavailable")

    def test_render_escapes_all_dynamic_values(self):
        sample = '<img src=x onerror="alert(1)"> & private'
        result = {"version": sample, "review_incomplete": True, "notice": sample,
                  "sections": [dashboard._section(sample, "incomplete", {sample: sample},
                              [dashboard._row(sample, sample, sample, sample, sample)], sample)]}
        html = dashboard.render_html(result)
        self.assertNotIn(sample, html)
        self.assertIn("&lt;img", html)
        self.assertIn("&quot;", html)
        self.assertNotIn("<script", html)
        self.assertIn("Content-Security-Policy", html)
        self.assertNotIn("<img", html)

    def test_row_limit_preserves_finding_count(self):
        section = dashboard._section("Example", "reviewed", {"Count": 125},
                                     [dashboard._row("warning", "EXAMPLE")] * 125,
                                     "Review.", findings=125)
        self.assertEqual(len(section["rows"]), 100)
        self.assertEqual(section["omitted_rows"], 25)
        self.assertEqual(section["finding_count"], 125)

    def test_report_does_not_read_memory_or_execute_commands(self):
        self.write("AGENTS.md", "Private synthetic instruction content.")
        original = (self.root / "AGENTS.md").read_bytes()
        with patch("configward_memory._connect", side_effect=AssertionError("Memory accessed")), \
             patch("subprocess.Popen", side_effect=AssertionError("Process executed")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("DNS requested")):
            code, raw, errors = self.cli()
        self.assertEqual((code, errors), (0, ""))
        self.assertNotIn("Private synthetic instruction content.", raw)
        self.assertEqual((self.root / "AGENTS.md").read_bytes(), original)
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), ["AGENTS.md"])

    def test_json_and_html_share_metrics_and_notice(self):
        self.write("AGENTS.md", "Review changes.")
        code, raw, _ = self.cli("--json")
        self.assertEqual(code, 0)
        report = json.loads(raw)
        self.assertEqual(report["format"], dashboard.FORMAT)
        code, html, _ = self.cli()
        self.assertEqual(code, 0)
        for section in report["sections"]:
            self.assertIn(section["title"], html)
        self.assertIn("not an atomic snapshot", html)

    def test_reject_file_as_project(self):
        path = self.write("AGENTS.md", "Review changes.")
        with self.assertRaises(ValueError):
            dashboard.build_report(path)


if __name__ == "__main__":
    unittest.main()
