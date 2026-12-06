"""Deterministic work-count checks; no timing threshold or provider calls."""

import copy
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import configward_agents as agents
import configward_orchestrator as orchestrator
import configward_router as router
import configward_runtime as runtime
import configward_runtime_batch as sequential
import configward_runtime_parallel as parallel
import configward_workflow as workflow


class PlanningPerformanceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.plan = workflow.new_plan("Synthetic task", profile="standard",
                                      acceptance=["Review the result."])
        self.plan["tasks"].append({"id": "task-2", "title": "Synthetic review",
                                   "profile": "standard", "depends_on": [],
                                   "acceptance": ["Review the change."]})
        for i in range(3, 25):
            self.plan["tasks"].append({"id": f"task-{i}", "title": "Synthetic dependent",
                                       "profile": "standard", "depends_on": ["task-1"],
                                       "acceptance": ["Review the dependency."]})
        for phase in ("plan", "implement", "check"):
            self.plan = workflow.record(self.plan, "task-2", phase, "Synthetic evidence.")
        exe = str(Path(sys.executable).resolve())
        self.batch = {"format": sequential.SPEC_FORMAT, "jobs": [
            {"task": task, "provider": provider, "executable": exe,
             "context": None, "timeout": 30}
            for task in ("task-1", "task-2") for provider in ("codex", "claude")]}
        self.policy = {"format": router.POLICY_FORMAT, "objective": "min-cost",
                       "max_estimated_cost_usd_micros": 1000, "max_total_timeout_seconds": 600,
                       "profiles": [
                           {"provider": p, "phases": ["plan", "review", "verify"],
                            "max_risk": "high", "max_complexity": "high",
                            "max_context_bytes": 16000, "estimated_cost_usd_micros": 100,
                            "estimated_latency_ms": 100, "timeout_seconds": 30}
                           for p in ("codex", "claude")]}
        self.spec = {"format": orchestrator.SPEC_FORMAT, "workers": 2,
                     "executables": {"codex": exe, "claude": exe},
                     "tasks": [{"task": t, "risk": "low", "complexity": "low",
                                "allow_external_model": True, "context": None}
                               for t in ("task-1", "task-2")]}

    @staticmethod
    def individual_requests(plan, jobs):
        """Reference implementation using one independent preview per job."""
        return [runtime.preview(plan, job["task"], **sequential._options(job)) for job in jobs]

    def test_batch_and_parallel_approval_equivalence_and_validation_counts(self):
        for build in (sequential.preview, parallel.preview):
            with patch.object(workflow, "validate", wraps=workflow.validate) as validate, \
                 patch.object(sequential, "_requests", side_effect=self.individual_requests):
                expected = build(self.plan, self.batch)
                self.assertEqual(validate.call_count, 4)
            with patch.object(workflow, "validate", wraps=workflow.validate) as validate, \
                 patch.object(runtime, "_read_context", wraps=runtime._read_context) as read, \
                 patch.object(runtime, "_executable", wraps=runtime._executable) as executable, \
                 patch("subprocess.Popen", side_effect=AssertionError("Agent launched")):
                actual = build(self.plan, self.batch)
                self.assertEqual(validate.call_count, 1)
                self.assertEqual(read.call_count, 4)
                self.assertEqual(executable.call_count, 4)
            self.assertEqual(expected, actual)
            print(build.__module__ + ": validations 4 -> 1; identical preview and approval")

    def test_router_validates_current_workflow_once(self):
        request = {"format": router.REQUEST_FORMAT, "tasks": [
            {"task": t["task"], "risk": t["risk"], "complexity": t["complexity"],
             "allow_external_model": t["allow_external_model"], "context_bytes": 0}
            for t in self.spec["tasks"]]}
        with patch.object(workflow, "validate", wraps=workflow.validate) as validate:
            report = router.route(self.plan, self.policy, request)
            self.assertEqual(validate.call_count, 1)
        self.assertEqual(report["status"], "proposed")
        for row in report["tasks"]:
            self.assertEqual(row["selected"]["ticket"],
                             agents.handoff(self.plan, row["task"])["ticket"])

    def test_orchestrator_two_plain_context_tasks_validate_four_times(self):
        for i, task in enumerate(self.spec["tasks"]):
            path = self.root / f"context-{i}.txt"
            path.write_bytes(b"Synthetic reviewed text.")
            task["context"] = {"file": str(path), "report": None, "tokenizer": None}
        before = copy.deepcopy(self.plan)
        with patch.object(workflow, "validate", wraps=workflow.validate) as validate:
            result = orchestrator.preview(self.plan, self.policy, self.spec)
            self.assertEqual(validate.call_count, 4)
        self.assertEqual(result["status"], "ready-for-review")
        self.assertEqual(self.plan, before)
        self.assertEqual(result["runtime_preview"], parallel.preview(self.plan, result["batch"]))
        print("orchestrator: two nonempty plain contexts, four fresh workflow validations")

    def test_no_context_orchestrator_and_blocked_route_work_counts(self):
        with patch.object(workflow, "validate", wraps=workflow.validate) as validate:
            self.assertEqual(orchestrator.preview(self.plan, self.policy, self.spec)["status"],
                             "ready-for-review")
            self.assertEqual(validate.call_count, 3)
        self.spec["tasks"][1]["allow_external_model"] = False
        with patch.object(workflow, "validate", wraps=workflow.validate) as validate, \
             patch.object(orchestrator, "_measure", side_effect=AssertionError("Context read")):
            result = orchestrator.preview(self.plan, self.policy, self.spec)
            self.assertEqual(validate.call_count, 1)
        self.assertEqual(result["status"], "blocked")

    def test_handoff_packets_do_not_share_mutable_acceptance_lists(self):
        packets = agents._handoffs(self.plan, ("task-1", "task-1", "task-2"))
        self.assertEqual(packets[0], packets[1])
        packets[0]["acceptance"].append("Changed locally.")
        self.assertNotEqual(packets[0], packets[1])
        self.assertEqual(packets[1], agents.handoff(self.plan, "task-1"))

    def test_new_preview_cannot_reuse_stale_plan_or_context(self):
        path = self.root / "context.txt"
        path.write_bytes(b"First version.")
        self.batch["jobs"][0]["context"] = str(path)
        first = sequential.preview(self.plan, self.batch)
        path.write_bytes(b"Second version.")
        second = sequential.preview(self.plan, self.batch)
        self.assertNotEqual(first["approval_sha256"], second["approval_sha256"])
        with patch.object(runtime, "_capture", side_effect=AssertionError("Agent launched")):
            with self.assertRaises(runtime.RuntimeError):
                sequential.run(self.plan, self.batch, approval=first["approval_sha256"])
        self.plan["tasks"][0]["acceptance"].append("Invalidates recorded definition.")
        with self.assertRaises(workflow.WorkflowError):
            sequential.preview(self.plan, self.batch)

    def test_individual_preflight_remains_fresh_after_approved_batch_preview(self):
        self.batch["jobs"] = self.batch["jobs"][:2]
        path = self.root / "context.txt"
        path.write_bytes(b"Original context.")
        self.batch["jobs"][1]["context"] = str(path)
        approved = sequential.preview(self.plan, self.batch)
        def capture(*args):
            path.write_bytes(b"Changed after first invocation.")
            return (b'{"type":"item.completed","item":{"type":"agent_message","text":"Synthetic."}}\n'
                    b'{"type":"turn.completed"}\n')
        with patch.object(runtime, "_capture", side_effect=capture) as launched:
            result = sequential.run(self.plan, self.batch, approval=approved["approval_sha256"])
        self.assertEqual(launched.call_count, 1)
        self.assertEqual(result["status"], "stopped")
        self.assertEqual(result["results"][1]["status"], "failed")


if __name__ == "__main__":
    unittest.main()
