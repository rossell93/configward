"""Unified task selection regressions, without network or agent invocations."""

import contextlib
import copy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import configward as core
import configward_assist as assist
import configward_compare as compare
import configward_doctor as doctor
import configward_heal as heal
import configward_memory as memory
import configward_migrate as migrate
import configward_orchestrator as orchestrator
import configward_quality_gate as gate
import configward_risk as risk
import configward_router as router
import configward_runtime as runtime
import configward_workflow as workflow


class AssistTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.reference = self.root / ".mcp.json"
        self.codex = self.root / ".codex"
        self.codex.mkdir()
        self.target = self.codex / "config.toml"
        self.review = self.root / "review"
        self.review.mkdir()
        self.reference.write_bytes(b'{"mcpServers":{"demo":{"type":"http","url":"https://reference.invalid/mcp"}}}')
        self.target.write_bytes(b'model = "example"\n[mcp_servers.demo]\nurl = "https://old.invalid/mcp"\n'
                                b'[mcp_servers.extra]\ncommand = "private-command"\nenabled = false\n')

    def request(self, goal, **fields):
        return {"format": assist.SPEC_FORMAT, "goal": goal, **fields}

    def reconcile(self, **fields):
        return self.request("reconcile", **{
            "reference": str(self.reference), "target": str(self.target),
            "from": "claude", "to": "codex", "allow_target_extra": True,
            "copy": None, **fields,
        })

    def test_combined_review_reads_once_and_matches_standalone_reports(self):
        self.reference.write_bytes(b'{"mcpServers":{"demo":{"command":"demo-server"}}}')
        request = self.request("review", file=str(self.reference), checks="both")
        with patch.object(gate, "_read", wraps=gate._read) as read, \
             patch.object(core, "_inspect_content", wraps=core._inspect_content) as scan:
            report = assist.assist(request)
        self.assertEqual(read.call_count, 1)
        self.assertEqual(scan.call_count, 1)
        self.assertEqual(report["tools"], ["doctor", "risk"])
        self.assertEqual(report["result"]["diagnosis"], doctor.diagnose(self.reference))
        self.assertEqual(report["result"]["risk"], risk.review(self.reference))
        self.assertEqual(report["status"], "clear-within-scope")

    def test_diagnosis_only_never_calls_risk(self):
        self.reference.write_bytes(b'{"mcpServers":{},}')
        with patch.object(risk, "_review_inspections", side_effect=AssertionError("Risk selected")):
            report = assist.assist(self.request("review", file=str(self.reference), checks="diagnosis"))
        self.assertEqual(report["tools"], ["doctor"])
        self.assertEqual(report["status"], "findings")
        self.assertEqual(report["result"]["diagnosis"]["summary"]["repair_plans"], 1)

    def test_risk_only_retains_prerequisite_failure(self):
        self.reference.write_bytes(b'{"mcpServers":{},}')
        with patch.object(doctor, "_diagnose_inspections", side_effect=AssertionError("Doctor selected")):
            report = assist.assist(self.request("review", file=str(self.reference), checks="risk"))
        self.assertEqual(report["tools"], ["risk"])
        self.assertEqual(report["status"], "incomplete")
        self.assertIn("SYNTAX", report["result"]["prerequisite_codes"])
        self.assertFalse(report["result"]["risk"]["coverage_complete"])

    def test_combined_review_never_claims_clear_on_risk_findings(self):
        self.reference.write_bytes(b'{"mcpServers":{"demo":{"url":"http://example.invalid"}}}')
        report = assist.assist(self.request("review", file=str(self.reference), checks="both"))
        self.assertEqual(report["status"], "findings")
        self.assertTrue(report["result"]["risk"]["findings"])
        self.assertNotIn("http://example.invalid", json.dumps(report))

    def test_reference_only_uses_comparator_without_migration_or_scanner(self):
        with patch.object(migrate, "preview", side_effect=AssertionError("Migration selected")), \
             patch.object(doctor, "_diagnose_inspections", side_effect=AssertionError("Doctor selected")), \
             patch.object(compare, "compare", wraps=compare.compare) as comparator:
            report = assist.assist(self.reconcile())
        self.assertEqual(comparator.call_count, 1)
        self.assertEqual(report["tools"], ["compare"])
        self.assertEqual(report["status"], "findings")
        self.assertEqual(report["result"]["summary"]["different"], 1)
        self.assertNotIn("old.invalid", json.dumps(report))

    def test_migration_uses_one_preview_and_never_exports(self):
        output = self.review / "config.toml"
        before = self.reference.read_bytes(), self.target.read_bytes()
        with patch.object(migrate, "preview", wraps=migrate.preview) as preview, \
             patch.object(migrate, "export", side_effect=AssertionError("Export called")), \
             patch.object(compare, "compare", wraps=compare.compare) as comparator:
            report = assist.assist(self.reconcile(copy=str(output)))
        self.assertEqual(preview.call_count, 1)
        # One initial comparison and one candidate verification; no third
        # redundant comparison at the unified entry point.
        self.assertEqual(comparator.call_count, 2)
        self.assertEqual(report["tools"], ["migrate"])
        self.assertEqual(report["status"], "ready-for-review")
        self.assertEqual(report["result"], migrate.preview(self.reference, self.target, output))
        self.assertFalse(output.exists())
        self.assertEqual(before, (self.reference.read_bytes(), self.target.read_bytes()))

    def test_unsupported_copy_scope_and_direction_do_not_read_files(self):
        with patch.object(gate, "_read", side_effect=AssertionError("Input read")):
            for options, reason in (
                ({"to": "vscode"}, "unsupported-copy-direction"),
                ({"allow_target_extra": False}, "copy-requires-preserving-target-extras"),
            ):
                report = assist.assist(self.reconcile(copy=str(self.review / "config.toml"), **options))
                self.assertEqual(report["status"], "blocked")
                self.assertEqual(report["reason"], reason)
                self.assertEqual(report["tools"], [])

    def test_early_copy_refusals_offer_advice_without_fallback(self):
        output = self.review / "config.toml"
        cases = (
            (self.reconcile(copy=str(output), to="vscode"), "unsupported-copy-direction", "request-comparison-only"),
            (self.reconcile(copy=str(output), allow_target_extra=False), "copy-requires-preserving-target-extras", "preserve-target-extras-or-compare"),
            (self.request("repair", file=str(self.target), copy=str(output)), "unsupported-repair-format", "choose-supported-repair-or-review"),
        )
        with patch.object(gate, "_read", side_effect=AssertionError("Input read")), \
             patch.object(compare, "compare", side_effect=AssertionError("Comparison fallback")), \
             patch.object(migrate, "preview", side_effect=AssertionError("Migration fallback")), \
             patch.object(heal, "preview", side_effect=AssertionError("Repair fallback")):
            for request, reason, step in cases:
                with self.subTest(reason=reason):
                    report = assist.assist(request)
                    self.assertEqual(report["status"], "blocked")
                    self.assertEqual(report["reason"], reason)
                    self.assertEqual(report["tools"], [])
                    self.assertIsNone(report["result"])
                    self.assertEqual(report.get("next_step"), step)
        self.assertFalse(output.exists())

    def test_incomplete_comparison_stays_incomplete(self):
        self.reference.write_bytes(b'{"mcpServers":{"demo":{"command":"demo","enabled":false}}}')
        report = assist.assist(self.reconcile())
        self.assertEqual(report["status"], "incomplete")
        self.assertFalse(report["result"]["coverage_complete"])

    def test_heal_preview_no_write_and_no_fallback(self):
        self.reference.write_bytes(b'{"mcpServers":{"demo":{"command":"demo",},},}')
        destination = self.review / self.reference.name
        request = self.request("repair", file=str(self.reference), copy=str(destination))
        with patch.object(heal, "export", side_effect=AssertionError("Export called")), \
             patch.object(orchestrator, "preview", side_effect=AssertionError("Advisory fallback")):
            report = assist.assist(request)
            self.assertEqual(report["status"], "ready-for-review")
            self.assertEqual(report["result"], heal.preview(self.reference, destination))
            self.reference.write_bytes(b'{"mcpServers":{"demo":{"command":,}}}')
            report = assist.assist(request)
        self.assertEqual(report["status"], "blocked")
        self.assertEqual(report["tools"], ["heal"])
        self.assertFalse(destination.exists())

    def test_copy_next_step_handles_occupied_and_unknown_without_changing_native_result(self):
        for goal in ("repair", "reconcile"):
            with self.subTest(goal=goal):
                if goal == "repair":
                    self.reference.write_bytes(b'{"mcpServers":{"demo":{"command":"demo",},},}')
                    destination = self.review / self.reference.name
                    request = self.request("repair", file=str(self.reference), copy=str(destination))
                    native = lambda: heal.preview(self.reference, destination)
                else:
                    self.reference.write_bytes(b'{"mcpServers":{"demo":{"command":"demo"}}}')
                    destination = self.review / "config.toml"
                    request = self.reconcile(copy=str(destination))
                    native = lambda: migrate.preview(self.reference, self.target, destination)
                before = self.reference.read_bytes(), self.target.read_bytes()
                report = assist.assist(request)
                self.assertEqual(report.get("next_step"), "review-candidate")
                self.assertEqual(report["result"], native())
                approval = report["result"]["approval_sha256"]
                destination.write_bytes(b"existing private output")
                report = assist.assist(request)
                self.assertEqual(report.get("next_step"), "choose-new-path-or-verify-approved-copy")
                self.assertEqual(report["status"], "ready-for-review")
                self.assertEqual(report["result"], native())
                self.assertEqual(report["result"]["approval_sha256"], approval)
                self.assertEqual(destination.read_bytes(), b"existing private output")
                destination.unlink()
                with patch.object(heal, "_destination_check", return_value="unknown"):
                    report = assist.assist(request)
                self.assertEqual(report.get("next_step"), "check-destination-access")
                self.assertEqual(report["result"]["approval_sha256"], approval)
                self.assertEqual((self.reference.read_bytes(), self.target.read_bytes()), before)
                self.assertFalse(destination.exists())

    def test_copy_next_step_no_change_or_blocked_does_not_suggest_export(self):
        self.reference.write_bytes(b'{"mcpServers":{"demo":{"command":"demo"}}}')
        destination = self.review / self.reference.name
        destination.write_bytes(b"existing")
        request = self.request("repair", file=str(self.reference), copy=str(destination))
        report = assist.assist(request)
        self.assertEqual(report.get("next_step"), "no-copy-needed")
        self.assertEqual(report["status"], "clear-within-scope")
        self.assertIsNone(report["result"]["approval_sha256"])
        self.reference.write_bytes(b'{"mcpServers":{"demo":{"command":,}}}')
        report = assist.assist(request)
        self.assertEqual(report.get("next_step"), "manual-review")
        self.assertEqual(report["status"], "blocked")
        self.assertEqual(destination.read_bytes(), b"existing")

    def test_non_json_repair_is_blocked_without_read(self):
        with patch.object(gate, "_read", side_effect=AssertionError("Input read")):
            report = assist.assist(self.request("repair", file=str(self.target),
                                               copy=str(self.review / "config.toml")))
        self.assertEqual(report["status"], "blocked")
        self.assertEqual(report["reason"], "unsupported-repair-format")

    def quality_request(self):
        policy = {"format": gate.POLICY_FORMAT, "require_workflow_complete": False,
                  "checks": [{"id": "unit", "min_passed": 1, "max_skipped": 0}]}
        policy_path = self.root / "policy.json"
        policy_path.write_bytes(workflow._encode(policy).encode("ascii"))
        xml = self.root / "unit.xml"
        xml.write_bytes(b'<testsuite tests="1"><testcase name="example"/></testsuite>')
        revision = "a" * 40
        manifest = gate.seal(policy_path.read_bytes(), revision, {"unit": xml})
        evidence = self.root / "evidence.json"
        evidence.write_bytes(workflow._encode(manifest).encode("ascii"))
        return self.request("quality", policy=str(policy_path), evidence=str(evidence),
                            revision=revision, reports={"unit": str(xml)}, workflow=None), xml

    def test_quality_checks_trusted_artifact_and_never_reseals(self):
        request, xml = self.quality_request()
        with patch.object(gate, "seal", side_effect=AssertionError("Evidence resealed")):
            report = assist.assist(request)
            self.assertEqual(report["status"], "clear-within-scope")
            self.assertEqual(report["tools"], ["quality-gate"])
            xml.write_bytes(b'<testsuite tests="1"><testcase name="example"><failure/></testcase></testsuite>')
            report = assist.assist(request)
        self.assertEqual(report["status"], "blocked")
        self.assertEqual(report["result"]["checks"][0]["reasons"], ["report-digest-mismatch"])

    def advisory_request(self, allow=True):
        plan = workflow.new_plan("Synthetic task", acceptance=["PRIVATE_CRITERION"])
        policy = {"format": router.POLICY_FORMAT, "objective": "min-cost",
                  "max_estimated_cost_usd_micros": 1000, "max_total_timeout_seconds": 600,
                  "profiles": [{"provider": "codex", "phases": ["plan", "review", "verify"],
                                "max_risk": "high", "max_complexity": "high", "max_context_bytes": 16000,
                                "estimated_cost_usd_micros": 100, "estimated_latency_ms": 100,
                                "timeout_seconds": 30}]}
        spec = {"format": orchestrator.SPEC_FORMAT, "workers": 1,
                "executables": {"codex": str(Path(sys.executable).resolve())},
                "tasks": [{"task": "task-1", "risk": "low", "complexity": "low",
                           "allow_external_model": allow, "context": None}]}
        paths = {}
        for name, value in (("plan", plan), ("policy", policy), ("spec", spec)):
            path = self.root / (name + ".json")
            path.write_bytes(workflow._encode(value).encode("ascii"))
            paths[name] = str(path)
        return self.request("advisory", **paths)

    def test_advisory_requires_explicit_goal_and_only_previews(self):
        request = self.advisory_request()
        with patch.object(orchestrator, "run", side_effect=AssertionError("Runtime executed")), \
             patch.object(runtime, "_capture", side_effect=AssertionError("Agent launched")), \
             patch.object(memory, "_select", side_effect=AssertionError("Memory accessed")):
            report = assist.assist(request)
        self.assertEqual(report["tools"], ["orchestrate"])
        self.assertEqual(report["status"], "ready-for-review")
        self.assertIn("PRIVATE_CRITERION", report["result"]["runtime_preview"]["requests"][0]["prompt"])
        self.assertIsNotNone(report["result"]["approval_sha256"])

    def test_advisory_without_permission_stays_blocked(self):
        with patch.object(orchestrator, "run", side_effect=AssertionError("Runtime executed")):
            report = assist.assist(self.advisory_request(allow=False))
        self.assertEqual(report["status"], "blocked")
        self.assertIsNone(report["result"]["approval_sha256"])
        self.assertNotIn("PRIVATE_CRITERION", json.dumps(report))

    def test_invalid_requests_rejected_before_opening_selected_files(self):
        original = self.reconcile()
        for change in (
            lambda r: r.update(goal="execute"),
            lambda r: r.update(goal=[]),
            lambda r: r.update(allow_target_extra=1),
            lambda r: r.update(target="relative.toml"),
            lambda r: r.update(command="arbitrary"),
            lambda r: r.pop("reference"),
        ):
            request = copy.deepcopy(original)
            change(request)
            with patch.object(gate, "_read", side_effect=AssertionError("Input read")), \
                 self.assertRaises((assist.AssistError, workflow.WorkflowError)):
                assist.assist(request)

    def test_directory_and_unsupported_name_do_not_trigger_recursive_scan(self):
        for path in (self.root, self.root / "unknown.json"):
            with patch.object(core, "_walk_files", side_effect=AssertionError("Directory scanned")), \
                 self.assertRaises(assist.AssistError):
                assist.assist(self.request("review", file=str(path), checks="both"))

    def test_cli_exit_codes_read_only_and_no_process_or_network(self):
        request = self.root / "request.json"
        original = self.reference.read_bytes(), self.target.read_bytes()
        def call(value):
            request.write_bytes(workflow._encode(value).encode("ascii"))
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = core.main(["--tool", "assist", str(request)])
            return code, out.getvalue(), err.getvalue()

        with patch("subprocess.Popen", side_effect=AssertionError("Process launched")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("Network requested")):
            code, out, err = call(self.reconcile())
            self.assertEqual((code, err), (1, ""))
            self.assertEqual(json.loads(out)["status"], "findings")
            code, out, err = call(self.request("review", file=str(self.reference), checks="diagnosis"))
            self.assertEqual((code, err), (0, ""))
            self.assertEqual(json.loads(out)["status"], "clear-within-scope")
            code, out, err = call(self.reconcile(target=str(self.root / "PRIVATE_FILENAME")))
            self.assertEqual((code, out), (2, ""))
            self.assertNotIn("PRIVATE_FILENAME", err)
        self.assertEqual(original, (self.reference.read_bytes(), self.target.read_bytes()))


if __name__ == "__main__":
    unittest.main()
