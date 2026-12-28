import contextlib
import hashlib
import io
import os
import json
import subprocess
import sys
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import configward as core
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
        self.assertEqual(items["Diagnostics"]["metrics"].get("Files read"), 2)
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

    def test_diagnostics_reports_supported_nonregular_input_in_one_coverage_pass(self):
        valid = self.write(".mcp.json", '{"mcpServers":{"demo":{"command":"demo"}}}')
        original = valid.read_bytes()
        (self.root / "mcp.json").mkdir()
        with patch.object(dashboard.doctor, "diagnose", wraps=dashboard.doctor.diagnose) as diagnosed, \
                patch.object(core, "_read_snapshot", wraps=core._read_snapshot) as reads:
            panel = dashboard._doctor(self.root)
        self.assertEqual(panel["state"], "incomplete")
        diagnosed.assert_called_once_with(self.root, require_coverage=True)
        self.assertEqual(reads.call_count, 1)
        self.assertEqual(panel["metrics"]["Files checked"], 1)
        self.assertEqual(panel["metrics"].get("Files read"), 1)
        self.assertEqual(panel["finding_count"], 0)
        self.assertEqual(panel["rows"], [dashboard._row(
            "unassessed", "linked_or_nonregular_file", "mcp.json",
            "Input could not be fully inspected.")])
        code, raw, errors = self.cli("--strict", "--json")
        self.assertEqual((code, errors), (2, ""))
        report = json.loads(raw)
        self.assertEqual(self.sections(report)["Diagnostics"], panel)
        self.assertTrue(report["review_incomplete"])
        self.assertFalse(report["has_findings"])
        self.assertNotIn(str(self.root), json.dumps(panel))
        code, html, errors = self.cli("--strict")
        self.assertEqual((code, errors), (2, ""))
        self.assertIn("linked_or_nonregular_file", html)
        self.assertIn("Files read", html)
        self.assertEqual(valid.read_bytes(), original)

    def test_diagnostics_reports_reparse_directory_without_descending(self):
        self.write(".mcp.json", '{"mcpServers":{"demo":{"command":"demo"}}}')
        self.write("junction/mcp.json", "synthetic invalid JSON")
        junction = self.root.resolve() / "junction"
        real_lstat = Path.lstat
        reparse = 0x400

        def lstat(path, *args, **kwargs):
            info = real_lstat(path, *args, **kwargs)
            if path == junction:
                # A local fixture represents Windows junction metadata.
                # No real network location or junction is accessed.
                return SimpleNamespace(st_mode=info.st_mode,
                                       st_file_attributes=reparse)
            return info

        with patch.object(stat, "FILE_ATTRIBUTE_REPARSE_POINT", reparse, create=True), \
                patch.object(Path, "lstat", new=lstat), \
                patch.object(core, "_read_snapshot", wraps=core._read_snapshot) as reads:
            panel = dashboard._doctor(self.root)
        self.assertEqual(panel["state"], "incomplete")
        self.assertEqual(reads.call_count, 1)
        self.assertEqual(panel["metrics"].get("Files read"), 1)
        self.assertEqual(panel["finding_count"], 0)
        self.assertEqual(panel["rows"], [dashboard._row(
            "unassessed", "linked_directory", "junction",
            "Input could not be fully inspected.")])
        self.assertNotIn("synthetic invalid JSON", json.dumps(panel))

    def test_diagnostics_reports_discovery_error_without_raw_exception(self):
        self.write(".mcp.json", '{"mcpServers":{"demo":{"command":"demo"}}}')
        blocked = self.root.resolve() / "blocked"
        private = "synthetic private discovery exception"

        def walk(root, *, followlinks, onerror):
            self.assertFalse(followlinks)
            if onerror is not None:
                onerror(PermissionError(13, private, str(blocked)))
            yield str(root), [], [".mcp.json"]

        with patch.object(core.os, "walk", side_effect=walk):
            panel = dashboard._doctor(self.root)
        self.assertEqual(panel["state"], "incomplete")
        self.assertEqual(panel["metrics"].get("Files read"), 1)
        self.assertEqual(panel["finding_count"], 0)
        self.assertEqual(panel["rows"], [dashboard._row(
            "unassessed", "directory_read_error", "blocked",
            "Input could not be fully inspected.")])
        self.assertNotIn(private, json.dumps(panel))
        self.assertNotIn(str(self.root), json.dumps(panel))

    def test_diagnostics_distinguishes_read_coverage_from_findings(self):
        config = self.write(".mcp.json", "{")
        for raw, state, read, code, reason in (
                (b"{", "reviewed", 1, "SYNTAX", None),
                (b"\xff", "incomplete", 0, "READ", "unreadable_file"),
                (b"x" * (core.LIMIT + 1), "incomplete", 0, "SIZE", "size_limit")):
            with self.subTest(code=code):
                config.write_bytes(raw)
                panel = dashboard._doctor(self.root)
                self.assertEqual(panel["state"], state)
                self.assertEqual(panel["metrics"]["Files checked"], 1)
                self.assertEqual(panel["metrics"].get("Files read"), read)
                self.assertEqual(panel["finding_count"], 1)
                self.assertEqual(panel["rows"][0]["code"], code)
                self.assertEqual([r["code"] for r in panel["rows"]
                                  if r["level"] == "unassessed"], [reason] if reason else [])
                self.assertEqual(config.read_bytes(), raw)

    def test_diagnostics_omission_rows_are_bounded_without_inventing_findings(self):
        # The actual diagnostic remains first, independently of coverage rows.
        result = {
            "files_checked": 1,
            "summary": {"errors": 0, "warnings": 1, "repair_plans": 0},
            "diagnostics": [{
                "severity": "warning", "code": "SIZE", "path": "AGENTS.md",
                "message": "File exceeds inspection limit.",
                "guidance": {"action": "Review the file size."},
            }],
            "repair_plans": [],
            "coverage_complete": False,
            "coverage": {"files_checked": 1, "files_read": 0},
            "incomplete": [{"path": "AGENTS.md", "reason": "size_limit"}]
                          + [{"path": f"omitted-{i:03d}", "reason": "linked_directory"}
                             for i in range(124)],
        }
        with patch.object(dashboard.doctor, "diagnose", return_value=result):
            panel = dashboard._doctor(self.root)
        self.assertEqual(panel["state"], "incomplete")
        self.assertEqual(panel["finding_count"], 1)
        self.assertEqual(panel["rows"][0]["code"], "SIZE")
        self.assertEqual(len(panel["rows"]), dashboard.MAX_ROWS)
        self.assertEqual(panel["omitted_rows"], 26)
        self.assertEqual(panel["metrics"].get("Files read"), 0)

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

    def test_html_escapes_nonprinting_locations_and_surrogate_values(self):
        paths = ["ordinary/AGENTS.md", "café/AGENTS.md", "line\nbreak/AGENTS.md",
                 "tab\tname/AGENTS.md", "direction\u202econtrol/AGENTS.md",
                 "bad-\udcff/AGENTS.md", ""]
        report = {"version": dashboard.__version__, "review_incomplete": False, "notice": "Review only.",
                  "sections": [dashboard._section("Paths", "reviewed", {},
                     [dashboard._row("warning", "EXAMPLE", path, "Example\ud800")
                      for path in paths], "Review.")]}
        before = json.dumps(report)
        html = dashboard.render_html(report)
        html.encode("utf-8")  # actual export must be valid UTF-8
        for path in paths[:2]:
            self.assertIn(path, html)
        for path in paths[2:-1]:
            self.assertNotIn(path, html)
            self.assertIn(json.dumps(path)[1:-1], html)
        self.assertIn(r"Example\ud800", html)
        self.assertEqual(json.dumps(report), before)

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux byte filename fixture")
    def test_binary_stdout_dashboard_handles_real_invalid_utf8_path(self):
        raw_path = os.fsencode(self.root) + b"/byte-\xff"
        os.makedirs(raw_path)
        with open(raw_path + b"/AGENTS.md", "wb") as stream:
            stream.write(b"")
        command = [sys.executable, str(Path(dashboard.__file__).resolve()), str(self.root)]
        html = subprocess.run(command, capture_output=True, check=False)
        self.assertEqual((html.returncode, html.stderr), (0, b""))
        self.assertIn(r"byte-\udcff/AGENTS.md", html.stdout.decode("utf-8"))
        structured = subprocess.run(command + ["--json"], capture_output=True, check=True)
        report = json.loads(structured.stdout)
        self.assertEqual(self.sections(report)["Diagnostics"]["rows"][0]["location"],
                         "byte-\udcff/AGENTS.md")
        self.assertEqual(subprocess.run(command + ["--strict"], capture_output=True).returncode, 1)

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

    def runtime_artifact(self, task="task-1", provider="codex"):
        return {
            "format": "configward-runtime-result-v1", "task": task,
            "provider": provider, "phase": "plan", "status": "needs-human-review",
            "snapshot": "a" * 64, "ticket": "b" * 64, "approval_sha256": "c" * 64,
            "model_output": "<script>PRIVATE_MODEL_OUTPUT</script>",
            "notice": "PRIVATE_RUNTIME_NOTICE",
        }

    def token_artifact(self):
        payload = {
            "format": "configward-token-pack-v1",
            "notice": "PRIVATE_NOTICE",
            "source_format": "configward-memory-context-v1",
            "source_matched": 4, "source_included": 2, "source_omitted": 2,
            "included": 1, "omitted": 1,
            "records": [{"id": "1" * 32, "title": "PRIVATE_TITLE", "body": "PRIVATE_BODY"}],
        }
        wire = (json.dumps(payload, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
                + "\n").encode("ascii")
        return {
            "format": "configward-token-pack-report-v1", "notice": "PRIVATE_TOKEN_NOTICE",
            "tokenizer_sha256": "d" * 64, "budget_tokens": 500,
            "baseline_tokens": 600, "packed_tokens": 400, "saved_tokens": 200,
            "mandatory_ids": ["1" * 32], "omitted_ids": ["2" * 32],
            "payload_bytes": len(wire), "payload_sha256": hashlib.sha256(wire).hexdigest(),
            "payload": payload,
        }

    def test_explicit_artifacts_are_summarized_without_private_contents(self):
        self.write("AGENTS.md", "Run checks.")
        runtime = self.write("runtime.json", json.dumps(self.runtime_artifact()))
        memory = self.write("memory.json", json.dumps({
            "format": "configward-semantic-context-v1",
            "matched": 2, "included": 1, "omitted": 1, "considered": 5,
            "records": [{"id": "1" * 32, "body": "PRIVATE_MEMORY"}],
        }))
        tokens = self.write("tokens.json", json.dumps(self.token_artifact()))
        args = ("--runtime-result", str(runtime), "--memory-result", str(memory),
                "--token-report", str(tokens))
        with patch("configward_memory._connect", side_effect=AssertionError("Memory accessed")), \
             patch("subprocess.Popen", side_effect=AssertionError("Process executed")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("DNS requested")):
            code, raw, errors = self.cli(*args, "--json")
            self.assertEqual((code, errors), (0, ""))
            code, html, errors = self.cli(*args)
            self.assertEqual((code, errors), (0, ""))
        items = self.sections(json.loads(raw))
        self.assertEqual(items["Agent Runtime results"]["metrics"]["Awaiting human review"], 1)
        self.assertEqual(items["Memory retrieval"]["metrics"]["Considered"], 5)
        self.assertEqual(items["Token optimization"]["metrics"]["Reported tokens saved"], 200)
        for output in (raw, html):
            self.assertNotIn("PRIVATE_", output)
            self.assertNotIn("1" * 32, output)
            self.assertNotIn("c" * 64, output)
        self.assertIn("<details open>", html)
        self.assertNotIn("<script", html)
        self.assertIn("not recounted", raw)

    def test_stopped_batch_is_incomplete_and_keeps_other_panels(self):
        self.write("AGENTS.md", "Run checks.")
        item = self.runtime_artifact()
        batch = {
            "format": "configward-runtime-batch-result-v1",
            "approval_sha256": "d" * 64, "status": "stopped",
            "results": [
                {"task": "task-1", "provider": "codex", "ticket": "b" * 64,
                 "status": "needs-human-review", "result": item},
                {"task": "task-2", "provider": "claude", "ticket": "e" * 64,
                 "status": "failed", "error": "PRIVATE_ERROR"},
                {"task": "task-3", "provider": "codex", "ticket": "f" * 64,
                 "status": "not-started"},
            ],
        }
        path = self.write("runtime.json", json.dumps(batch))
        code, raw, _ = self.cli("--runtime-result", str(path), "--json")
        self.assertEqual(code, 2)
        report = json.loads(raw)
        items = self.sections(report)
        self.assertTrue(report["review_incomplete"])
        self.assertEqual(items["Diagnostics"]["state"], "reviewed")
        self.assertEqual(items["Agent Runtime results"]["state"], "incomplete")
        self.assertEqual(items["Agent Runtime results"]["metrics"]["Not started"], 1)
        self.assertNotIn("PRIVATE_ERROR", raw)

    def test_invalid_artifact_counts_and_payload_tampering_are_unavailable(self):
        self.write("AGENTS.md", "Run checks.")
        memory = self.write("memory.json", json.dumps({
            "format": "configward-memory-context-v1",
            "matched": True, "included": 0, "omitted": 0, "records": [],
        }))
        tokens = self.token_artifact()
        tokens["payload"]["records"][0]["body"] = "PRIVATE_TAMPERED"
        token_path = self.write("tokens.json", json.dumps(tokens))
        report = dashboard.build_report(self.root, memory_path=memory, token_path=token_path)
        self.assertTrue(report["review_incomplete"])
        items = self.sections(report)
        self.assertEqual(items["Memory retrieval"]["state"], "unavailable")
        self.assertEqual(items["Token optimization"]["state"], "unavailable")
        self.assertNotIn("PRIVATE_TAMPERED", json.dumps(report))

    def test_mismatched_runtime_job_and_duplicate_json_are_refused(self):
        self.write("AGENTS.md", "Run checks.")
        path = self.write("runtime.json", json.dumps({
            "format": "configward-runtime-batch-result-v1",
            "approval_sha256": "d" * 64, "status": "needs-human-review",
            "results": [{"task": "task-2", "provider": "codex", "ticket": "b" * 64,
                         "status": "needs-human-review", "result": self.runtime_artifact()}],
        }))
        report = dashboard.build_report(self.root, runtime_path=path)
        self.assertEqual(self.sections(report)["Agent Runtime results"]["state"], "unavailable")
        bad = self.write("duplicate.json", '{"format":"a","format":"b"}')
        report = dashboard.build_report(self.root, memory_path=bad)
        self.assertEqual(self.sections(report)["Memory retrieval"]["state"], "unavailable")

    def test_artifact_import_reuses_core_snapshot_and_json_parser(self):
        path = self.write("selected-artifact.json", '{"format":"synthetic","count":1}')
        original = path.read_bytes()
        with patch.object(dashboard.gate, "_read",
                          wraps=dashboard.gate._read) as guarded_read, \
             patch.object(dashboard, "_parse_strict_json",
                          wraps=dashboard._parse_strict_json) as strict_parser:
            value = dashboard._artifact(path)
        self.assertEqual(value, {"format": "synthetic", "count": 1})
        guarded_read.assert_called_once_with(path, dashboard.MAX_ARTIFACT_BYTES)
        strict_parser.assert_called_once_with(original.decode("utf-8"))
        self.assertEqual(path.read_bytes(), original)

    def test_artifact_import_refuses_symlink_and_hardlink_sources(self):
        original = self.write("original-artifact.json", '{"format":"synthetic"}')
        content = original.read_bytes()
        for name in ("symbolic-link", "hard-link"):
            with self.subTest(name=name):
                linked = self.root / (name + ".json")
                try:
                    if name == "symbolic-link":
                        linked.symlink_to(original)
                    else:
                        os.link(original, linked)
                except (OSError, NotImplementedError):
                    continue
                try:
                    with self.assertRaises(ValueError):
                        dashboard._artifact(linked)
                    report = dashboard.build_report(self.root, runtime_path=linked)
                    section = self.sections(report)["Agent Runtime results"]
                    self.assertEqual(section["state"], "unavailable")
                    self.assertTrue(report["review_incomplete"])
                    self.assertEqual(original.read_bytes(), content)
                finally:
                    linked.unlink()

    def test_artifact_strict_json_rejects_duplicate_values_and_nonstandard(self):
        examples = (
            '{"format":"synthetic","format":"other"}',
            '{"format":"synthetic","value":NaN}',
            "[" * 129 + "0" + "]" * 129,
        )
        for index, content in enumerate(examples):
            with self.subTest(index=index):
                path = self.write("invalid-artifact.json", content)
                with self.assertRaises(ValueError):
                    dashboard._artifact(path)
                self.assertEqual(path.read_text(encoding="utf-8"), content)

    def test_bounded_artifact_reader(self):
        self.write("AGENTS.md", "Run checks.")
        path = self.write("large.json", " " * (dashboard.MAX_ARTIFACT_BYTES + 1))
        report = dashboard.build_report(self.root, runtime_path=path)
        self.assertTrue(report["review_incomplete"])
        self.assertEqual(self.sections(report)["Agent Runtime results"]["state"], "unavailable")


    def test_reject_file_as_project(self):
        path = self.write("AGENTS.md", "Review changes.")
        with self.assertRaises(ValueError):
            dashboard.build_report(path)


if __name__ == "__main__":
    unittest.main()
