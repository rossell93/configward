import contextlib
import copy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import configward_agents as agents
import configward_workflow as workflow


class AgentsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.plan = workflow.new_plan("Synthetic task", acceptance=["Review the example."])

    def task(self, task_id, depends_on=()):
        self.plan["tasks"].append({"id": task_id, "title": "Synthetic task",
                                  "profile": "test-first", "depends_on": list(depends_on),
                                  "acceptance": ["Review the example."]})

    def roster(self, *entries):
        return {"format": agents.ROSTER_FORMAT, "agents": [
            {"id": agent_id, "roles": list(roles)} for agent_id, roles in entries
        ]}

    def batch(self, schedule, proposals=None):
        items = schedule["proposals"] if proposals is None else proposals
        return {"format": agents.RESULT_FORMAT, "snapshot": schedule["snapshot"],
                "results": [{"ticket": item["ticket"], "evidence": "Synthetic observation."}
                            for item in items]}

    def write(self, name, value):
        path = self.root / name
        path.write_text(workflow._encode(value), encoding="utf-8")
        return path

    def cli(self, args):
        output, errors = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            code = agents.main(args)
        return code, output.getvalue(), errors.getvalue()

    def test_default_role_and_phase_mapping(self):
        plan = self.plan
        for phase in workflow.PHASES["test-first"]:
            report = agents.schedule(plan)
            self.assertEqual(len(report["proposals"]), 1)
            item = report["proposals"][0]
            self.assertEqual(item["phase"], phase)
            self.assertEqual(item["role"], agents.PHASE_ROLES[phase])
            self.assertEqual(item["agent"], item["role"])
            plan = agents.accept_results(plan, self.batch(report))
        report = agents.schedule(plan)
        self.assertTrue(report["recorded_complete"])
        self.assertEqual(report["proposals"], [])

    def test_matching_avoids_greedy_specialist_conflict(self):
        self.task("second")
        self.plan = workflow.record(self.plan, "second", "plan", "Plan reviewed.")
        roster = self.roster(("a-flex", ["planner", "tester"]), ("z-planner", ["planner"]))
        report = agents.schedule(self.plan, roster)
        self.assertEqual([(p["task"], p["agent"]) for p in report["proposals"]],
                         [("task-1", "z-planner"), ("second", "a-flex")])

    def test_capacity_limit_and_one_task_per_agent(self):
        self.task("second")
        self.task("third")
        roster = self.roster(("a", ["planner"]), ("b", ["planner"]))
        report = agents.schedule(self.plan, roster, max_parallel=1)
        self.assertEqual([p["task"] for p in report["proposals"]], ["task-1"])
        self.assertEqual([p["reason"] for p in report["pending"]], ["capacity", "capacity"])
        report = agents.schedule(self.plan, roster, max_parallel=8)
        self.assertEqual(len(report["proposals"]), 2)
        self.assertEqual(len({p["agent"] for p in report["proposals"]}), 2)

    def test_blocked_and_unstaffed_are_distinct(self):
        self.task("dependent", ["task-1"])
        roster = self.roster(("tester-only", ["tester"]))
        report = agents.schedule(self.plan, roster)
        self.assertEqual(report["proposals"], [])
        self.assertEqual(report["blocked_tasks"], ["dependent"])
        self.assertEqual(report["pending"][0]["reason"], "no_compatible_role")

    def test_roster_validation(self):
        for roster in (
            self.roster(), self.roster(("a", [])), self.roster(("a", ["unknown"])),
            self.roster(("a", ["planner", "planner"])),
            self.roster(("a", ["planner"]), ("a", ["tester"])),
            self.roster(("INVALID", ["planner"])),
            self.roster(("a", [{}])),
            {"format": agents.ROSTER_FORMAT, "agents": [{"id": "a", "roles": ["planner"], "command": "ignored"}]},
        ):
            with self.subTest(roster=roster), self.assertRaises(workflow.WorkflowError):
                agents.schedule(self.plan, roster)
        for value in (0, 9, True):
            with self.assertRaises(workflow.WorkflowError):
                agents.schedule(self.plan, max_parallel=value)

    def test_schedule_is_deterministic_and_roster_order_irrelevant(self):
        roster = self.roster(("a", ["tester", "planner"]), ("b", ["planner"]))
        alternate = copy.deepcopy(roster)
        alternate["agents"].reverse()
        alternate["agents"][1]["roles"].reverse()
        self.assertEqual(agents.schedule(self.plan, roster), agents.schedule(self.plan, alternate))

    def test_batch_is_non_destructive_and_replayed_in_plan_order(self):
        self.task("second")
        roster = self.roster(("a", ["planner"]), ("b", ["planner"]))
        report = agents.schedule(self.plan, roster)
        revised = agents.accept_results(self.plan, self.batch(report, report["proposals"][::-1]), roster)
        self.assertEqual(self.plan["events"], [])
        self.assertEqual([event["task"] for event in revised["events"]], ["task-1", "second"])
        self.assertEqual([row["next_phase"] for row in workflow.status(revised)["tasks"]],
                         ["test-red", "test-red"])

    def test_partial_batch_and_stale_remaining_results(self):
        self.task("second")
        roster = self.roster(("a", ["planner"]), ("b", ["planner"]))
        report = agents.schedule(self.plan, roster)
        revised = agents.accept_results(self.plan, self.batch(report, report["proposals"][:1]), roster)
        self.assertEqual(len(revised["events"]), 1)
        with self.assertRaises(workflow.WorkflowError):
            agents.accept_results(revised, self.batch(report, report["proposals"][1:]), roster)

    def test_snapshot_rejects_plan_roster_and_limit_changes(self):
        roster = self.roster(("a", ["planner"]))
        report = agents.schedule(self.plan, roster)
        for plan, new_roster, maximum in (
            (workflow.record(self.plan, "task-1", "plan", "Other observation."), roster, 4),
            (self.plan, self.roster(("b", ["planner"])), 4),
            (self.plan, roster, 1),
        ):
            with self.assertRaises(workflow.WorkflowError):
                agents.accept_results(plan, self.batch(report), new_roster, max_parallel=maximum)

    def test_unknown_duplicate_and_empty_results_refused(self):
        report = agents.schedule(self.plan)
        result = self.batch(report)
        for items in (
            [], result["results"] * 2,
            [{"ticket": "0" * 64, "evidence": "Unknown."}],
            [{"ticket": result["results"][0]["ticket"], "evidence": ""}],
        ):
            altered = {**result, "results": items}
            with self.assertRaises(workflow.WorkflowError):
                agents.accept_results(self.plan, altered)

    def test_bad_evidence_does_not_return_partial_workflow(self):
        self.task("second")
        roster = self.roster(("a", ["planner"]), ("b", ["planner"]))
        result = self.batch(agents.schedule(self.plan, roster))
        result["results"][1]["evidence"] = "ghp_" + "Z" * 30
        with self.assertRaises(workflow.WorkflowError):
            agents.accept_results(self.plan, result, roster)
        self.assertEqual(self.plan["events"], [])

    def test_batch_preserves_unicode_evidence_and_rejects_later_control(self):
        self.task("second")
        roster = self.roster(("a", ["planner"]), ("b", ["planner"]))
        result = self.batch(agents.schedule(self.plan, roster))
        evidence = "\tReviewed Caf\u00e9 / Cafe\u0301 \U0001f331.\r\nKeep \u0085\u2028\u2029.\n"
        result["results"][0]["evidence"] = evidence
        before = workflow._encode(self.plan)
        revised = agents.accept_results(self.plan, result, roster)
        self.assertEqual(revised["events"][0]["evidence"], evidence)
        result["results"][1]["evidence"] = "Invalid\x7fobservation."
        batch_before = workflow._encode(result)
        with self.assertRaisesRegex(workflow.WorkflowError, "unsupported control characters"):
            agents.accept_results(self.plan, result, roster)
        self.assertEqual(workflow._encode(self.plan), before)
        self.assertEqual(workflow._encode(result), batch_before)

    def test_schedule_is_redacted_handoff_is_explicit_and_scoped(self):
        self.plan["tasks"][0]["title"] = "Private synthetic task title."
        self.plan["tasks"][0]["acceptance"] = ["Private synthetic criterion."]
        self.task("dependent", ["task-1"])
        report = agents.schedule(self.plan)
        self.assertNotIn("Private synthetic", json.dumps(report))
        packet = agents.handoff(self.plan, "task-1")
        self.assertEqual(packet["acceptance"], ["Private synthetic criterion."])
        self.assertNotIn("evidence", packet)
        self.assertIn("user-authored data", packet["notice"])
        with self.assertRaises(workflow.WorkflowError):
            agents.handoff(self.plan, "dependent")

    def test_cli_no_process_no_network_no_file_writes(self):
        plan = self.write("plan.json", self.plan)
        before = plan.read_bytes()
        with patch("subprocess.Popen", side_effect=AssertionError("Process executed")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("DNS requested")):
            code, raw, errors = self.cli(["schedule", str(plan)])
            self.assertEqual((code, errors), (0, ""))
            results = self.write("results.json", self.batch(json.loads(raw)))
            original_results = results.read_bytes()
            code, raw, errors = self.cli(["accept", str(plan), str(results)])
        self.assertEqual((code, errors), (0, ""))
        self.assertEqual(workflow.status(json.loads(raw))["tasks"][0]["next_phase"], "test-red")
        self.assertEqual(plan.read_bytes(), before)
        self.assertEqual(results.read_bytes(), original_results)

    def test_cli_invalid_ambiguous_and_oversized_roster(self):
        plan = self.write("plan.json", self.plan)
        roster = self.root / "roster.json"
        for raw in ("null", "[]", '{"format":1,"format":2}', "{", "x" * (agents.MAX_INPUT_BYTES + 1)):
            roster.write_text(raw, encoding="utf-8")
            code, output, _errors = self.cli(["schedule", str(plan), "--roster", str(roster)])
            self.assertEqual(code, 2)
            self.assertEqual(output, "")

    def test_standard_profile_role_coverage(self):
        self.assertEqual(set(agents.PHASE_ROLES), set(workflow.GUIDANCE))
        plan = workflow.new_plan("Docs", profile="standard", acceptance=["Check links."])
        for phase in workflow.PHASES["standard"]:
            report = agents.schedule(plan)
            self.assertEqual(report["proposals"][0]["phase"], phase)
            plan = agents.accept_results(plan, self.batch(report))
        self.assertTrue(workflow.status(plan)["recorded_complete"])


if __name__ == "__main__":
    unittest.main()
