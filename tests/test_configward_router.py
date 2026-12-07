"""Routing tests use explicit synthetic estimates, not provider performance claims."""
import contextlib
import copy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import configward_router as router
import configward_runtime as runtime
import configward_workflow as workflow


class RouterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.plan = workflow.new_plan("Synthetic task", profile="standard",
                                      acceptance=["PRIVATE_CRITERION"])
        self.policy = {
            "format": router.POLICY_FORMAT, "objective": "min-cost",
            "max_estimated_cost_usd_micros": 1000, "max_total_timeout_seconds": 600,
            "profiles": [
                {"provider": "codex", "phases": ["plan", "review", "verify"],
                 "max_risk": "high", "max_complexity": "high",
                 "max_context_bytes": 16000, "estimated_cost_usd_micros": 300,
                 "estimated_latency_ms": 100, "timeout_seconds": 120},
                {"provider": "claude", "phases": ["plan", "review", "verify"],
                 "max_risk": "medium", "max_complexity": "medium",
                 "max_context_bytes": 8000, "estimated_cost_usd_micros": 100,
                 "estimated_latency_ms": 200, "timeout_seconds": 120},
            ],
        }
        self.request = {"format": router.REQUEST_FORMAT,
                        "tasks": [self.requirement("task-1")]}

    @staticmethod
    def requirement(identifier, **kwargs):
        return {"task": identifier, "risk": "low", "complexity": "low",
                "context_bytes": 0, "allow_external_model": True, **kwargs}

    def add_task(self, identifier, *, depends_on=()):
        self.plan["tasks"].append({"id": identifier, "title": "Synthetic second task",
                                  "profile": "standard", "depends_on": list(depends_on),
                                  "acceptance": ["Check the result."]})

    def add_review_task(self):
        self.add_task("task-2")
        for phase in ("plan", "implement", "check"):
            self.plan = workflow.record(self.plan, "task-2", phase, "PRIVATE_EVIDENCE")
        self.request["tasks"].append(self.requirement("task-2"))

    def route(self):
        return router.route(self.plan, self.policy, self.request)

    def test_cost_and_latency_objectives_select_different_eligible_providers(self):
        result = self.route()
        self.assertEqual(result["status"], "proposed")
        self.assertEqual(result["tasks"][0]["selected"]["provider"], "claude")
        self.assertEqual(result["estimated_cost_usd_micros"], 100)
        self.policy["objective"] = "min-latency"
        result = self.route()
        self.assertEqual(result["tasks"][0]["selected"]["provider"], "codex")
        self.assertEqual(result["estimated_sequential_latency_ms"], 100)

    def test_combined_budget_optimizes_coverage_before_latency(self):
        self.add_review_task()
        self.policy["objective"] = "min-latency"
        self.policy["max_estimated_cost_usd_micros"] = 400
        result = self.route()
        self.assertEqual(result["selected_tasks"], 2)
        self.assertEqual(result["estimated_cost_usd_micros"], 400)
        self.assertEqual({row["selected"]["provider"] for row in result["tasks"]},
                         {"codex", "claude"})
        self.assertEqual(result["estimated_sequential_latency_ms"], 300)
        self.assertEqual(result["requested_total_timeout_seconds"], 240)

    def test_batch_uses_cheaper_combination_instead_of_dropping_tasks(self):
        self.add_review_task()
        self.policy["objective"] = "min-latency"
        self.policy["max_estimated_cost_usd_micros"] = 200
        result = self.route()
        self.assertEqual(result["status"], "proposed")
        self.assertEqual([r["selected"]["provider"] for r in result["tasks"]],
                         ["claude", "claude"])

    def test_request_priority_breaks_equal_coverage_under_timeout_budget(self):
        self.add_review_task()
        self.policy["max_total_timeout_seconds"] = 120
        result = self.route()
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["tasks"][0]["status"], "proposed")
        self.assertEqual(result["tasks"][1]["reasons"], ["batch-budget-or-request-priority"])
        self.request["tasks"].reverse()
        self.assertEqual(self.route()["tasks"][0]["task"], "task-2")
        self.assertEqual(self.route()["tasks"][0]["status"], "proposed")

    def test_capability_filter_explains_risk_complexity_context_and_phase(self):
        self.request["tasks"][0].update(risk="high", complexity="high", context_bytes=9000)
        self.policy["profiles"][1]["phases"] = ["review"]
        result = self.route()
        claude, codex = result["tasks"][0]["candidates"]
        self.assertFalse(claude["eligible"])
        self.assertEqual(claude["reasons"], ["phase-not-supported", "risk-exceeds-profile",
                                            "complexity-exceeds-profile", "context-exceeds-profile"])
        self.assertTrue(codex["eligible"])
        self.assertEqual(result["tasks"][0]["selected"]["provider"], "codex")

    def test_no_external_permission_no_route_even_with_zero_context(self):
        self.request["tasks"][0]["allow_external_model"] = False
        result = self.route()
        self.assertEqual(result["status"], "unrouted")
        self.assertEqual(result["tasks"][0]["reasons"], ["external-model-not-permitted"])
        self.assertEqual(result["tasks"][0]["candidates"], [])
        self.assertIsNone(result["tasks"][0]["selected"])

    def test_manual_phase_is_not_routed_even_with_capable_profile(self):
        self.plan = workflow.record(self.plan, "task-1", "plan", "Reviewed.")
        row = self.route()["tasks"][0]
        self.assertEqual(row["phase"], "implement")
        self.assertEqual(row["reasons"], ["manual-phase-required"])

    def test_dependencies_and_completed_tasks_are_not_routed(self):
        self.add_task("task-2", depends_on=("task-1",))
        self.request["tasks"].append(self.requirement("task-2"))
        self.assertEqual(self.route()["tasks"][1]["reasons"],
                         ["workflow-dependency-blocked"])
        for phase in workflow.PHASES["standard"]:
            self.plan = workflow.record(self.plan, "task-1", phase, "Reviewed.")
        result = self.route()
        self.assertEqual(result["tasks"][0]["reasons"], ["already-recorded-complete"])
        self.assertEqual(result["tasks"][1]["status"], "proposed")

    def test_default_runtime_assignment_capacity_is_respected(self):
        self.add_task("task-2")
        self.request["tasks"].append(self.requirement("task-2"))
        result = self.route()
        self.assertEqual(result["tasks"][1]["reasons"], ["no-current-runtime-assignment"])
        self.assertEqual(result["selected_tasks"], 1)

    def test_no_eligible_provider_due_to_individual_budget(self):
        self.policy["max_estimated_cost_usd_micros"] = 0
        self.policy["max_total_timeout_seconds"] = 30
        result = self.route()
        self.assertEqual(result["status"], "unrouted")
        self.assertEqual(result["tasks"][0]["reasons"], ["no-eligible-profile"])
        self.assertTrue(all(c["reasons"] == ["cost-exceeds-batch-budget",
                                             "timeout-exceeds-batch-budget"]
                            for c in result["tasks"][0]["candidates"]))
        self.assertEqual(result["estimated_cost_usd_micros"], 0)

    def test_route_ticket_matches_runtime_preview_without_launch(self):
        self.add_review_task()
        result = self.route()
        with patch("subprocess.Popen", side_effect=AssertionError("Process launched")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("Network requested")):
            for row in result["tasks"]:
                provider = row["selected"]["provider"]
                preview = runtime.preview(self.plan, row["task"],
                                          **{provider: str(Path(sys.executable).resolve())},
                                          timeout=row["selected"]["timeout_seconds"])
                self.assertEqual(preview["ticket"], row["selected"]["ticket"])
                self.assertEqual(preview["snapshot"], result["workflow_schedule_snapshot"])
                self.assertEqual(preview["phase"], row["phase"])

    def test_validation_rejects_bad_profiles_requests_and_unknown_tasks(self):
        for modify in (
            lambda p: p.update(max_estimated_cost_usd_micros=True),
            lambda p: p.update(max_total_timeout_seconds=601),
            lambda p: p["profiles"][0].update(provider="unknown"),
            lambda p: p["profiles"][0].update(phases=["implement"]),
            lambda p: p["profiles"][0].update(phases=["plan", "plan"]),
            lambda p: p["profiles"].append(p["profiles"][0]),
            lambda p: p["profiles"][0].update(max_context_bytes=16001),
            lambda p: p["profiles"][0].update(estimated_latency_ms=-1),
        ):
            policy = copy.deepcopy(self.policy)
            modify(policy)
            with self.assertRaises((router.RouterError, workflow.WorkflowError)):
                router.route(self.plan, policy, self.request)
        for modify in (
            lambda r: r["tasks"].append(r["tasks"][0]),
            lambda r: r["tasks"][0].update(task="unknown"),
            lambda r: r["tasks"][0].update(allow_external_model=1),
            lambda r: r["tasks"][0].update(risk="unrated"),
            lambda r: r["tasks"][0].update(context_bytes=True),
        ):
            request = copy.deepcopy(self.request)
            modify(request)
            with self.assertRaises((router.RouterError, workflow.WorkflowError)):
                router.route(self.plan, self.policy, request)

    def test_report_is_deterministic_and_snapshot_bound(self):
        baseline = self.route()
        self.assertEqual(baseline, self.route())
        self.policy["profiles"][1]["estimated_latency_ms"] += 1
        self.assertNotEqual(baseline["snapshot_sha256"], self.route()["snapshot_sha256"])
        self.assertNotIn("PRIVATE_CRITERION", json.dumps(baseline))
        self.assertNotIn("Synthetic task", json.dumps(baseline))

    def test_cli_partial_result_and_no_execution_or_file_changes(self):
        self.add_review_task()
        self.policy["max_total_timeout_seconds"] = 120
        paths = []
        for name, value in (("plan.json", self.plan), ("policy.json", self.policy),
                            ("request.json", self.request)):
            path = self.root / name
            path.write_text(json.dumps(value), encoding="utf-8")
            paths.append(path)
        before = [p.read_bytes() for p in paths]
        output, errors = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors), \
             patch("subprocess.Popen", side_effect=AssertionError("Process launched")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("Network requested")):
            code = router.main([str(p) for p in paths])
        self.assertEqual((code, errors.getvalue()), (1, ""))
        self.assertEqual(json.loads(output.getvalue())["status"], "partial")
        self.assertNotIn("PRIVATE_EVIDENCE", output.getvalue())
        self.assertEqual([p.read_bytes() for p in paths], before)


if __name__ == "__main__":
    unittest.main()
