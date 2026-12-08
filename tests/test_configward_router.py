"""Routing tests use explicit synthetic estimates, not provider performance claims."""
import contextlib
import copy
import io
from itertools import product
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import configward_agents as agents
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

    def test_three_advisory_tasks_match_reference_budget_frontier(self):
        # The fourth task is ready but requires manual implementation.
        for identifier in ("task-2", "task-3", "task-4"):
            self.add_task(identifier)
        for task, phases in (("task-2", ("plan", "implement", "check")),
                             ("task-3", ("plan", "implement", "check", "review")),
                             ("task-4", ("plan",))):
            for phase in phases:
                self.plan = workflow.record(self.plan, task, phase, "Synthetic evidence.")
        ids = ("task-1", "task-2", "task-3", "task-4")
        tickets = {task: agents.handoff(self.plan, task)["ticket"] for task in ids}
        # Costs, latencies and timeouts deliberately favor different providers.
        self.policy["profiles"][0]["timeout_seconds"] = 60
        profiles = {p["provider"]: p for p in self.policy["profiles"]}
        metrics = {name: (p["estimated_cost_usd_micros"], p["estimated_latency_ms"],
                          p["timeout_seconds"]) for name, p in profiles.items()}
        metrics[None] = (0, 0, 0)

        def reference(order, allowed, budget, timeout, objective):
            # Enumerate independently from the router's candidate filtering.
            # Retain ties stage by stage instead of using its comparison key.
            feasible = []
            for assignment in product(*[(None, *allowed[t]) for t in order]):
                totals = tuple(sum(metrics[p][i] for p in assignment) for i in range(3))
                if totals[0] <= budget and totals[2] <= timeout:
                    feasible.append((assignment, totals))
            criteria = [lambda x: -sum(p is not None for p in x[0])]
            criteria.extend(lambda x, i=i: x[0][i] is None for i in range(len(order)))
            criteria.extend(lambda x, i=i: x[1][i]
                            for i in ((0, 1, 2) if objective == "min-cost" else (1, 0, 2)))
            for criterion in criteria:
                optimum = min(map(criterion, feasible))
                feasible = [row for row in feasible if criterion(row) == optimum]
            return min(feasible, key=lambda x: tuple(p or "" for p in x[0]))

        both = ("claude", "codex")
        scenarios = (
            ({}, {t: both for t in ids[:3]}),
            ({"task-2": {"risk": "high"}},
             {"task-1": both, "task-2": ("codex",), "task-3": both}),
            ({"task-3": {"allow_external_model": False}},
             {"task-1": both, "task-2": both, "task-3": ()}),
            ({"task-1": {"context_bytes": 9000}, "task-2": {"complexity": "high"}},
             {"task-1": ("codex",), "task-2": ("codex",), "task-3": both}),
        )
        before = copy.deepcopy(self.plan)
        count = 0
        with patch("subprocess.Popen", side_effect=AssertionError("Process launched")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("Network requested")):
            for (overrides, allowed), order, objective, budget, timeout in product(
                    scenarios, (ids, ids[::-1], (ids[2], ids[0], ids[3], ids[1])),
                    ("min-cost", "min-latency"), (0, 99, 100, 300, 500, 900),
                    (59, 60, 120, 180, 360)):
                allowed = {**allowed, "task-4": ()}
                self.request["tasks"] = [self.requirement(t, **overrides.get(t, {}))
                                         for t in order]
                self.policy.update(objective=objective, max_estimated_cost_usd_micros=budget,
                                   max_total_timeout_seconds=timeout)
                with self.subTest(order=order, objective=objective, budget=budget,
                                  timeout=timeout, overrides=overrides):
                    expected, totals = reference(order, allowed, budget, timeout, objective)
                    report = self.route()
                    actual = tuple(r["selected"]["provider"] if r["selected"] else None
                                   for r in report["tasks"])
                    self.assertEqual(actual, expected)
                    self.assertEqual((report["estimated_cost_usd_micros"],
                                      report["estimated_sequential_latency_ms"],
                                      report["requested_total_timeout_seconds"]), totals)
                    self.assertEqual(report["selected_tasks"], sum(p is not None for p in expected))
                    self.assertEqual(report["status"], "partial" if any(expected) else "unrouted")
                    for row in report["tasks"]:
                        if row["selected"]:
                            self.assertEqual(row["selected"]["ticket"], tickets[row["task"]])
                        if row["task"] == "task-4":
                            self.assertEqual(row["reasons"], ["manual-phase-required"])
                    self.assertNotIn("PRIVATE_CRITERION", json.dumps(report))
                    count += 1
        self.assertEqual(count, 720)
        self.assertEqual(self.plan, before)

    def test_budget_diagnostics_explains_tradeoffs_without_changing_route(self):
        self.add_review_task()
        self.policy["profiles"][0]["timeout_seconds"] = 60
        self.policy["max_estimated_cost_usd_micros"] = 200
        self.policy["max_total_timeout_seconds"] = 120
        baseline = self.route()
        before = copy.deepcopy((self.plan, self.policy, self.request))
        with patch("subprocess.Popen", side_effect=AssertionError("Process launched")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("Network requested")):
            result = router.route(self.plan, self.policy, self.request, explain_budget=True)
        diagnostic = result.pop("budget_diagnostics")
        self.assertEqual(result, baseline)
        self.assertEqual((self.plan, self.policy, self.request), before)
        self.assertEqual(diagnostic["target_tasks"], ["task-1", "task-2"])
        self.assertEqual(diagnostic["excluded_tasks"], [])
        self.assertEqual(diagnostic["status"], "available")
        self.assertEqual([(p["min_estimated_cost_budget_usd_micros"],
                           p["min_requested_timeout_budget_seconds"],
                           p["within_current_budget"]) for p in diagnostic["frontier"]],
                         [(200, 240, False), (400, 180, False), (600, 120, False)])
        self.policy["max_total_timeout_seconds"] = 240
        result = router.route(self.plan, self.policy, self.request, explain_budget=True)
        self.assertTrue(result["budget_diagnostics"]["frontier"][0]["within_current_budget"])

    def test_budget_diagnostics_respects_permissions_and_capabilities(self):
        self.add_review_task()
        self.request["tasks"][1]["allow_external_model"] = False
        self.request["tasks"][0]["risk"] = "high"
        self.policy["max_estimated_cost_usd_micros"] = 0
        result = router.route(self.plan, self.policy, self.request, explain_budget=True)
        diagnostic = result["budget_diagnostics"]
        self.assertEqual(diagnostic["target_tasks"], ["task-1"])
        self.assertEqual(diagnostic["excluded_tasks"], ["task-2"])
        self.assertEqual(diagnostic["frontier"], [{
            "min_estimated_cost_budget_usd_micros": 300,
            "min_requested_timeout_budget_seconds": 120,
            "within_current_budget": False}])
        self.request["tasks"][0]["allow_external_model"] = False
        diagnostic = router.route(self.plan, self.policy, self.request,
                                  explain_budget=True)["budget_diagnostics"]
        self.assertEqual(diagnostic["status"], "no-compatible-tasks")
        self.assertEqual(diagnostic["frontier"], [])

    def test_budget_diagnostics_does_not_exceed_hard_router_limits(self):
        self.add_review_task()
        for profile in self.policy["profiles"]:
            profile["timeout_seconds"] = 400
        diagnostic = router.route(self.plan, self.policy, self.request,
                                  explain_budget=True)["budget_diagnostics"]
        self.assertEqual(diagnostic["status"], "unattainable-within-router-limits")
        self.assertEqual(diagnostic["frontier"], [])
        for profile in self.policy["profiles"]:
            profile["timeout_seconds"] = 120
            profile["estimated_cost_usd_micros"] = router.MAX_ESTIMATE
        diagnostic = router.route(self.plan, self.policy, self.request,
                                  explain_budget=True)["budget_diagnostics"]
        self.assertEqual(diagnostic["status"], "unattainable-within-router-limits")
        self.assertEqual(diagnostic["frontier"], [])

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
