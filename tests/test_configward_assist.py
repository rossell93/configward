"""Unified task selection regressions, without network or agent invocations."""

import contextlib
import copy
import io
import json
from pathlib import Path, PureWindowsPath
import sys
import tempfile
from types import SimpleNamespace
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

    def test_explicit_review_kind_matches_both_native_tools_with_one_guarded_read(self):
        cases = (
            ("mcp-json", '{"mcpServers":{"demo":{"command":"placeholder"}}}'),
            ("vscode-jsonc", '{// local fixture\n"servers":{"demo":{"command":"placeholder",},},}'),
            ("codex-toml", '[mcp_servers.demo]\ncommand="placeholder"\n'
             'env_vars=[{name="SYNTHETIC_*",source="remote"}]\n'),
            ("gemini-json", '{"general":{}}'),
        )
        path = self.root / "review-fragment"
        for kind, raw in cases:
            path.write_bytes(raw.encode("utf-8"))
            before = path.read_bytes()
            expected_diagnosis = doctor.diagnose(path, input_kind=kind)
            expected_risk = risk.review(path, input_kind=kind)
            for checks in ("diagnosis", "risk", "both"):
                with self.subTest(kind=kind, checks=checks):
                    request = self.request("review", file=str(path), checks=checks, input_kind=kind)
                    with patch.object(core, "_walk_files", side_effect=AssertionError("Directory discovery")), \
                         patch.object(core, "_read_snapshot", wraps=core._read_snapshot) as read, \
                         patch.object(core, "_inspect_content", wraps=core._inspect_content) as scan, \
                         patch.object(heal, "preview", side_effect=AssertionError("Repair selected")), \
                         patch.object(migrate, "preview", side_effect=AssertionError("Migration selected")), \
                         patch("subprocess.Popen", side_effect=AssertionError("Process launched")), \
                         patch("socket.getaddrinfo", side_effect=AssertionError("Network requested")):
                        report = assist.assist(request)
                    self.assertEqual(read.call_count, 1)
                    self.assertEqual(scan.call_count, 1)
                    self.assertEqual(report["tools"], {"diagnosis": ["doctor"], "risk": ["risk"],
                                                       "both": ["doctor", "risk"]}[checks])
                    if checks in ("diagnosis", "both"):
                        self.assertEqual(report["result"]["diagnosis"], expected_diagnosis)
                    else:
                        self.assertNotIn("diagnosis", report["result"])
                        self.assertEqual(report["result"]["prerequisite_codes"],
                                         sorted({row["code"] for row in expected_diagnosis["diagnostics"]}))
                    if checks in ("risk", "both"):
                        self.assertEqual(report["result"]["risk"], expected_risk)
                    else:
                        self.assertNotIn("risk", report["result"])
                    expected_status = ("findings" if checks != "diagnosis" and kind == "codex-toml"
                                       else "clear-within-scope")
                    self.assertEqual(report["status"], expected_status)
                    self.assertNotIn("SYNTHETIC_*", json.dumps(report))
                    self.assertEqual(path.read_bytes(), before)

    def test_matching_explicit_review_kind_preserves_the_legacy_report(self):
        cases = (
            (".mcp.json", "mcp-json", '{"mcpServers":{"demo":{"command":"placeholder"}}}'),
            (".vscode/mcp.json", "vscode-jsonc", '{"servers":{"demo":{"command":"placeholder",},},}'),
            (".codex/config.toml", "codex-toml", '[mcp_servers.demo]\ncommand="placeholder"\n'),
            (".gemini/settings.json", "gemini-json", '{"general":{}}'),
        )
        for name, kind, raw in cases:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw.encode("utf-8"))
            for checks in ("diagnosis", "risk", "both"):
                with self.subTest(kind=kind, checks=checks):
                    request = self.request("review", file=str(path), checks=checks)
                    legacy = workflow._encode(assist.assist(request))
                    explicit = workflow._encode(assist.assist({**request, "input_kind": kind}))
                    self.assertEqual(explicit, legacy)

    def test_explicit_review_kind_preserves_incomplete_malformed_toml_status(self):
        path = self.root / "broken-fragment"
        before = b'[mcp_servers.demo]\ncommand="placeholder"\nargs=["ordinary",,]\n'
        path.write_bytes(before)
        for checks in ("diagnosis", "risk", "both"):
            with self.subTest(checks=checks):
                report = assist.assist(self.request("review", file=str(path), checks=checks,
                                                    input_kind="codex-toml"))
                self.assertEqual(report["status"], "findings" if checks == "diagnosis" else "incomplete")
                if checks != "diagnosis":
                    self.assertFalse(report["result"]["risk"]["coverage_complete"])
                if checks == "risk":
                    self.assertEqual(report["result"]["prerequisite_codes"], ["SYNTAX"])
                self.assertEqual(path.read_bytes(), before)

    def test_explicit_review_kind_round_trips_from_local_request_json(self):
        path = self.root / "preview-fragment"
        source = b'[mcp_servers.demo]\ncommand="placeholder"\n'
        path.write_bytes(source)
        request = self.request("review", file=str(path), checks="both", input_kind="codex-toml")
        request_path = self.root / "request.json"
        request_bytes = workflow._encode(request).encode("ascii")
        request_path.write_bytes(request_bytes)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), \
             patch("subprocess.Popen", side_effect=AssertionError("Process launched")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("Network requested")):
            code = core.main(["--tool", "assist", str(request_path)])
        self.assertEqual((code, err.getvalue()), (0, ""))
        self.assertEqual(json.loads(out.getvalue()), {
            "format": assist.REPORT_FORMAT, "goal": "review", "tools": ["doctor", "risk"],
            "reason": "one-selected-file-snapshot", "status": "clear-within-scope",
            "result": {"diagnosis": doctor.diagnose(path, input_kind="codex-toml"),
                       "risk": risk.review(path, input_kind="codex-toml")},
            "notice": assist.NOTICE,
        })
        self.assertEqual(path.read_bytes(), source)
        self.assertEqual(request_path.read_bytes(), request_bytes)

    def test_explicit_review_kind_rejects_bad_schema_without_selecting_any_file(self):
        request = self.request("review", file=str(self.reference), checks="both")
        other = self.request("repair", file=str(self.reference), copy=str(self.review / ".mcp.json"))
        cases = (
            *[{**request, "input_kind": kind} for kind in (None, [], 1, "", "toml", "unknown")],
            {**request, "input_kind": "mcp-json", "extra": True},
            {**other, "input_kind": "mcp-json"},
            {**self.reconcile(), "input_kind": "mcp-json"},
            {**self.request("advisory", plan=str(self.reference), policy=str(self.reference),
                            spec=str(self.reference)), "input_kind": "mcp-json"},
            {**self.request("quality", policy=str(self.reference), evidence=str(self.reference),
                            revision="a" * 40, reports={}, workflow=None), "input_kind": "mcp-json"},
        )
        with patch.object(core, "_inspect_files", side_effect=AssertionError("Selected input I/O")) as inspect, \
             patch.object(gate, "_read", side_effect=AssertionError("Input I/O")) as read:
            for case in cases:
                with self.subTest(goal=case["goal"], input_kind=case["input_kind"]):
                    with self.assertRaises((assist.AssistError, workflow.WorkflowError)):
                        assist.assist(case)
            inspect.assert_not_called()
            read.assert_not_called()

    def test_explicit_review_kind_never_discovers_directories_or_reads_conflicting_names(self):
        cases = ((self.root, "mcp-json"), (self.reference, "codex-toml"),
                 (self.target, "mcp-json"))
        with patch.object(core, "_walk_files", side_effect=AssertionError("Directory discovery")) as walk, \
             patch.object(core, "_read_snapshot", side_effect=AssertionError("Input read")) as read:
            for path, kind in cases:
                with self.subTest(kind=kind, name=path.name):
                    with self.assertRaises(assist.AssistError):
                        assist.assist(self.request("review", file=str(path), checks="both", input_kind=kind))
            walk.assert_not_called()
            read.assert_not_called()

    def test_explicit_review_kind_checks_both_lexical_and_resolved_names(self):
        gemini = self.root / ".gemini"
        gemini.mkdir()
        (gemini / "settings.json").write_text('{"general":{}}', encoding="utf-8")
        alias = self.root / "ordinary-alias"
        try:
            alias.symlink_to(gemini, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Directory symlinks unavailable")
        path = alias / "settings.json"
        with patch.object(core, "_read_snapshot", side_effect=AssertionError("Input read")) as read:
            with self.assertRaises(assist.AssistError):
                assist.assist(self.request("review", file=str(path), checks="both", input_kind="mcp-json"))
            read.assert_not_called()
        report = assist.assist(self.request("review", file=str(path), checks="both", input_kind="gemini-json"))
        self.assertEqual(report["status"], "clear-within-scope")

    def test_explicit_review_kind_keeps_guarded_snapshot_failure_closed(self):
        path = self.root / "review-fragment"
        path.write_bytes(b"x" * (core.LIMIT + 1))
        request = self.request("review", file=str(path), checks="both", input_kind="mcp-json")
        with patch.object(core.os, "open", side_effect=AssertionError("Oversized input opened")) as opened:
            with self.assertRaises(assist.AssistError):
                assist.assist(request)
            opened.assert_not_called()
        path.write_bytes(b"\xff")
        with self.assertRaises(assist.AssistError):
            assist.assist(request)
        self.assertEqual(path.read_bytes(), b"\xff")

    def test_explicit_review_kind_refuses_linked_leaf_before_opening(self):
        path = self.root / "linked-fragment"
        try:
            path.symlink_to(self.reference)
        except (OSError, NotImplementedError):
            self.skipTest("File symlinks unavailable")
        with patch.object(core, "_read_snapshot", side_effect=AssertionError("Linked input read")) as read:
            with self.assertRaises(assist.AssistError):
                assist.assist(self.request("review", file=str(path), checks="both", input_kind="mcp-json"))
            read.assert_not_called()

    def test_explicit_review_kind_refuses_hardlinked_leaf_before_opening(self):
        path = self.root / "hardlinked-fragment"
        try:
            path.hardlink_to(self.reference)
        except (OSError, NotImplementedError):
            self.skipTest("Hard links unavailable")
        with patch.object(core.os, "open", side_effect=AssertionError("Hardlinked input opened")) as opened:
            with self.assertRaises(assist.AssistError):
                assist.assist(self.request("review", file=str(path), checks="both", input_kind="mcp-json"))
            opened.assert_not_called()

    def test_explicit_review_kind_refuses_mocked_reparse_leaf(self):
        path = self.root / "reparse-fragment"
        path.write_bytes(b'{"mcpServers":{}}')
        original_lstat = Path.lstat
        reparse = 0x400

        def lstat(selected, *args, **kwargs):
            result = original_lstat(selected, *args, **kwargs)
            if selected == path:
                return SimpleNamespace(st_mode=result.st_mode, st_file_attributes=reparse)
            return result

        with patch.object(core.stat, "FILE_ATTRIBUTE_REPARSE_POINT", reparse, create=True), \
             patch.object(Path, "lstat", new=lstat), \
             patch.object(core, "_read_snapshot", side_effect=AssertionError("Reparse input read")) as read:
            with self.assertRaises(assist.AssistError):
                assist.assist(self.request("review", file=str(path), checks="both", input_kind="mcp-json"))
            read.assert_not_called()

    def test_explicit_review_kind_refuses_windows_namespace_before_input_selection(self):
        paths = (r"\\example.invalid\share\review.json", r"\\?\C:\review\fragment.json")
        with patch.object(core, "sys", SimpleNamespace(platform="win32")), \
             patch.object(assist, "Path", PureWindowsPath), \
             patch.object(core, "_inspect_files", side_effect=AssertionError("Selected input I/O")) as inspect:
            for path in paths:
                with self.subTest(path=path):
                    with self.assertRaises(assist.AssistError):
                        assist.assist(self.request("review", file=path, checks="both", input_kind="mcp-json"))
            inspect.assert_not_called()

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

    def test_review_flags_structured_codex_environment_wildcard(self):
        self.target.write_bytes(b'[mcp_servers.synthetic-private-server]\ncommand = "demo"\n'
                                b'env_vars = [{ name = "SYNTHETIC_*", source = "remote" }]\n')
        before = self.target.read_bytes()
        for checks in ("risk", "both"):
            with self.subTest(checks=checks):
                report = assist.assist(self.request("review", file=str(self.target), checks=checks))
                self.assertEqual(report["status"], "findings")
                self.assertEqual(report["result"]["risk"], risk.review(self.target))
                self.assertTrue(report["result"]["risk"]["coverage_complete"])
                self.assertEqual([f["code"] for f in report["result"]["risk"]["findings"]],
                                 ["MCP_WILDCARD_ENV"])
                self.assertNotIn("SYNTHETIC_", json.dumps(report))
                self.assertNotIn("synthetic-private-server", json.dumps(report))
                self.assertEqual(self.target.read_bytes(), before)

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

    def test_windows_request_namespaces_rejected_before_read(self):
        rejected = (
            r"\\example.invalid\share\request.json",
            "//example.invalid/share/request.json",
            r"\/example.invalid\share\request.json",
            r"\\?\UNC\example.invalid\share\request.json",
            r"\\.\pipe\synthetic",
            r"\\?\C:\review\request.json",
            r"\\?\GLOBALROOT\Device\synthetic",
            r"\??\C:\review\request.json",
        )
        with patch.object(core, "sys", SimpleNamespace(platform="win32")), \
             patch.object(gate, "_read", side_effect=AssertionError("Request I/O")) as read:
            for path in rejected:
                with self.subTest(path=path):
                    out, err = io.StringIO(), io.StringIO()
                    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                        code = assist.main([path])
                    self.assertEqual((code, out.getvalue()), (2, ""))
                    self.assertIn("ConfigWard assist:", err.getvalue())
                    self.assertNotIn(path, err.getvalue())
            read.assert_not_called()

    def test_windows_selected_namespaces_are_rejected_during_validation(self):
        normal = r"C:\review\.mcp.json"
        unsafe = r"\\example.invalid\share\.mcp.json"
        cases = [
            (self.request("review", file=normal, checks="both"), "file"),
            *[(self.request("reconcile", reference=normal,
                            target=r"C:\review\.codex\config.toml",
                            copy=r"C:\new\.codex\config.toml",
                            allow_target_extra=True,
                            **{"from": "claude", "to": "codex"}), key)
              for key in ("reference", "target", "copy")],
            *[(self.request("repair", file=normal, copy=r"C:\new\.mcp.json"), key)
              for key in ("file", "copy")],
            *[(self.request("advisory", plan=normal, policy=normal, spec=normal), key)
              for key in ("plan", "policy", "spec")],
            *[(self.request("quality", policy=normal, evidence=normal, revision="a"*40,
                            reports={"unit": normal}, workflow=normal), key)
              for key in ("policy", "evidence", "reports", "workflow")],
        ]
        with patch.object(core, "sys", SimpleNamespace(platform="win32")), \
             patch.object(assist, "Path", PureWindowsPath), \
             patch.object(migrate, "preview", side_effect=AssertionError("Migration I/O")), \
             patch.object(heal, "preview", side_effect=AssertionError("Repair I/O")), \
             patch.object(gate, "_read", side_effect=AssertionError("Input I/O")) as read:
            for request, key in cases:
                with self.subTest(goal=request["goal"], field=key):
                    self.assertEqual(assist.validate(request), request["goal"])
                    request[key] = {"unit": unsafe} if key == "reports" else unsafe
                    with self.assertRaises(assist.AssistError):
                        assist.validate(request)
                    with self.assertRaises(assist.AssistError):
                        assist.assist(request)
            read.assert_not_called()

    def test_windows_advisory_nested_namespaces_block_before_routing(self):
        request = self.advisory_request()
        spec_path = Path(request["spec"])
        base = json.loads(spec_path.read_text(encoding="utf-8"))
        base["executables"]["codex"] = r"C:\review\agent.exe"
        base["tasks"][0]["context"] = {
            "file": r"C:\review\context.txt",
            "report": r"C:\review\context.json",
            "tokenizer": r"C:\review\tokenizer.json",
        }
        selected = {request[key] for key in ("plan", "policy", "spec")}
        original = gate._read
        unsafe = r"\\example.invalid\share\synthetic"
        for key in ("executable", "file", "report", "tokenizer"):
            with self.subTest(field=key):
                spec = copy.deepcopy(base)
                if key == "executable":
                    spec["executables"]["codex"] = unsafe
                else:
                    spec["tasks"][0]["context"][key] = unsafe
                spec_path.write_text(json.dumps(spec), encoding="utf-8")
                observed = []
                def read(path, limit):
                    self.assertIn(str(path), selected)
                    observed.append(str(path))
                    return original(path, limit)
                with patch.object(core, "sys", SimpleNamespace(platform="win32")), \
                     patch.object(orchestrator, "Path", PureWindowsPath), \
                     patch.object(gate, "_read", side_effect=read), \
                     patch.object(router, "route", side_effect=AssertionError("Routing started")), \
                     patch.object(orchestrator, "_measure", side_effect=AssertionError("Context I/O")), \
                     patch.object(runtime, "_executable", side_effect=AssertionError("Executable I/O")):
                    with self.assertRaises(orchestrator.OrchestratorError):
                        assist.assist(request)
                self.assertEqual(observed, [request[key] for key in ("plan", "policy", "spec")])

    def test_explicit_windows_namespace_lexical_boundary(self):
        self.assertTrue(PureWindowsPath(r"\\example.invalid\share\file.json").is_absolute())
        for path in (r"\\example.invalid\share\file.json", "//example.invalid/share/file.json",
                     r"\/example.invalid\share\file.json", r"\\?\UNC\example.invalid\share\file.json",
                     r"\\.\pipe\synthetic", r"\\?\C:\work\file.json",
                     r"\\?\GLOBALROOT\Device\synthetic", r"\??\C:\work\file.json"):
            with self.subTest(path=path):
                self.assertTrue(core._explicit_windows_namespace(path, windows=True))
                self.assertFalse(core._explicit_windows_namespace(path, windows=False))
        for path in (r"C:\review space\.mcp.json", "C:/review/file.json",
                     "request.json", r".\request.json", "/tmp/file.json"):
            self.assertFalse(core._explicit_windows_namespace(path, windows=True))

    def test_relative_request_path_still_works(self):
        # The request argument itself may stay relative; its selected input is absolute.
        request = self.root / "request.json"
        request.write_text(json.dumps(self.request("review", file=str(self.reference),
                                                 checks="diagnosis")), encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.chdir(self.root), contextlib.redirect_stdout(out), \
             contextlib.redirect_stderr(err):
            code = assist.main(["request.json"])
        self.assertEqual((code, err.getvalue()), (0, ""))
        self.assertEqual(json.loads(out.getvalue())["status"], "clear-within-scope")

    def test_standalone_advisory_validation_retains_its_existing_scope(self):
        # Validate spelling/schema only, with routing and all I/O unavailable.
        request = self.advisory_request()
        policy = json.loads(Path(request["policy"]).read_text(encoding="utf-8"))
        spec = json.loads(Path(request["spec"]).read_text(encoding="utf-8"))
        spec["executables"]["codex"] = r"\\example.invalid\share\agent.exe"
        with patch.object(core, "sys", SimpleNamespace(platform="win32")), \
             patch.object(orchestrator, "Path", PureWindowsPath), \
             patch.object(gate, "_read", side_effect=AssertionError("Input I/O")), \
             patch.object(router, "route", side_effect=AssertionError("Routing started")):
            self.assertEqual(orchestrator._validate(policy, spec)["tasks"][0]["context_bytes"], 0)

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
