"""Regression tests for the sequential advisory batch; no provider credentials."""

import contextlib
import copy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import configward_runtime as runtime
import configward_runtime_batch as batch
import configward_workflow as workflow


def response(argv, *_):
    if "exec" in argv[1:2]:
        return (json.dumps({"type": "item.completed", "item": {
            "type": "agent_message", "text": "Synthetic Codex response."}})
            + "\n" + json.dumps({"type": "turn.completed"}) + "\n").encode()
    return json.dumps({"type": "result", "subtype": "success", "is_error": False,
                       "num_turns": 1, "permission_denials": [],
                       "stop_reason": "end_turn", "result": "Synthetic Claude response."}).encode()


class RuntimeBatchTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.plan = workflow.new_plan("Review a synthetic task", acceptance=["Describe risks."])
        executable = str(Path(sys.executable).resolve())
        self.spec = {"format": batch.SPEC_FORMAT, "jobs": [
            {"task": "task-1", "provider": provider, "executable": executable,
             "context": None, "timeout": 30} for provider in ("codex", "claude")]}

    def preview(self):
        return batch.preview(self.plan, self.spec)

    def test_preview_is_stable_and_does_not_launch(self):
        with patch("subprocess.Popen", side_effect=AssertionError("Unexpected launch")):
            request = self.preview()
            self.assertEqual(request, self.preview())
        self.assertEqual(request["job_count"], 2)
        self.assertEqual(request["requested_timeout_seconds"], 60)
        self.assertEqual([r["provider"] for r in request["requests"]], ["codex", "claude"])

    def test_approval_binds_order_timeout_plan_and_context(self):
        with patch.object(runtime, "_capture", side_effect=AssertionError("Unexpected launch")):
            for field in ("order", "timeout", "plan", "context"):
                with self.subTest(field=field):
                    plan, spec = copy.deepcopy(self.plan), copy.deepcopy(self.spec)
                    context = self.root / "input.txt"
                    context.write_text("Synthetic first.", encoding="utf-8")
                    spec["jobs"][0]["context"] = str(context)
                    digest = batch.preview(plan, spec)["approval_sha256"]
                    if field == "order":
                        spec["jobs"].reverse()
                    elif field == "timeout":
                        spec["jobs"][0]["timeout"] = 31
                    elif field == "plan":
                        plan["tasks"][0]["acceptance"].append("New criterion.")
                    else:
                        context.write_text("Synthetic changed.", encoding="utf-8")
                    with self.assertRaises(runtime.RuntimeError):
                        batch.run(plan, spec, approval=digest)

    def test_limits_and_duplicate_pairs(self):
        job = self.spec["jobs"][0]
        for jobs in ([], [job] * 5, [job, job],
                     [{**job, "provider": "unknown"}],
                     [{**job, "timeout": True}],
                     [{**job, "timeout": 600}, self.spec["jobs"][1]]):
            with self.subTest(jobs=len(jobs)), self.assertRaises(runtime.RuntimeError):
                batch.preview(self.plan, {"format": batch.SPEC_FORMAT, "jobs": jobs})

    def test_all_jobs_must_be_valid_before_launch(self):
        self.spec["jobs"][1]["task"] = "missing"
        with patch.object(runtime, "_capture", side_effect=AssertionError("Unexpected launch")):
            with self.assertRaises(workflow.WorkflowError):
                batch.run(self.plan, self.spec, approval="not-approved")

    def test_successful_batch_keeps_plan_and_calls_in_order(self):
        digest = self.preview()["approval_sha256"]
        before = copy.deepcopy(self.plan)
        with patch.object(runtime, "_capture", side_effect=response) as capture:
            output = batch.run(self.plan, self.spec, approval=digest)
        self.assertEqual(self.plan, before)
        self.assertEqual(output["status"], "needs-human-review")
        self.assertEqual([r["provider"] for r in output["results"]], ["codex", "claude"])
        self.assertEqual(capture.call_count, 2)
        self.assertEqual([r["result"]["model_output"] for r in output["results"]],
                         ["Synthetic Codex response.", "Synthetic Claude response."])
        self.assertNotIn("Synthetic Codex response.", capture.call_args_list[1].args[1])

    def test_distinct_ready_tasks_with_different_roles(self):
        second = {"id": "task-2", "title": "Synthetic review", "profile": "standard",
                  "depends_on": [], "acceptance": ["Review the change."]}
        self.plan["tasks"].append(second)
        for phase in ("plan", "implement", "check"):
            self.plan = workflow.record(self.plan, "task-2", phase, "Synthetic evidence.")
        self.spec["jobs"][1]["task"] = "task-2"
        request = self.preview()
        self.assertEqual([r["phase"] for r in request["requests"]], ["plan", "review"])
        with patch.object(runtime, "_capture", side_effect=response) as capture:
            output = batch.run(self.plan, self.spec, approval=request["approval_sha256"])
        self.assertEqual(capture.call_count, 2)
        self.assertEqual([r["task"] for r in output["results"]], ["task-1", "task-2"])
        self.assertEqual(len(self.plan["events"]), 3)

    def test_failure_stops_later_jobs_without_leaking_error(self):
        digest = self.preview()["approval_sha256"]
        with patch.object(runtime, "_capture", side_effect=OSError("private path")) as capture:
            output = batch.run(self.plan, self.spec, approval=digest)
        self.assertEqual(capture.call_count, 1)
        self.assertEqual(output["status"], "stopped")
        self.assertEqual([r["status"] for r in output["results"]], ["failed", "not-started"])
        self.assertNotIn("private path", json.dumps(output))

    def test_mismatched_results_stop_batch_without_exposing_output(self):
        preview = self.preview()
        request = preview["requests"][0]
        valid = {key: request[key] for key in
                 ("task", "provider", "phase", "snapshot", "ticket", "approval_sha256")}
        valid.update(format=runtime.RESULT_FORMAT, status="needs-human-review",
                     model_output="SYNTHETIC_PRIVATE_RESULT")
        cases = [(key, {**valid, key: "unexpected"}) for key in
                 ("format", "status", "task", "provider", "phase", "snapshot",
                  "ticket", "approval_sha256")]
        cases.extend([("non-object", None), ("missing-binding", {
            key: value for key, value in valid.items() if key != "ticket"})])
        for name, result in cases:
            with self.subTest(case=name), patch.object(runtime, "run", return_value=result) as invoke:
                output = batch.run(self.plan, self.spec, approval=preview["approval_sha256"])
                self.assertEqual(invoke.call_count, 1)
                self.assertEqual(output["status"], "stopped")
                self.assertEqual([row["status"] for row in output["results"]],
                                 ["failed", "not-started"])
                self.assertNotIn("result", output["results"][0])
                self.assertNotIn("SYNTHETIC_PRIVATE_RESULT", json.dumps(output))

    def test_context_change_mid_batch_stops_without_second_call(self):
        context = self.root / "input.txt"
        context.write_text("Original context.", encoding="utf-8")
        self.spec["jobs"][1]["context"] = str(context)
        digest = self.preview()["approval_sha256"]

        def first_call(*args):
            context.write_text("Changed context.", encoding="utf-8")
            return response(*args)

        with patch.object(runtime, "_capture", side_effect=first_call) as capture:
            output = batch.run(self.plan, self.spec, approval=digest)
        self.assertEqual(capture.call_count, 1)
        self.assertEqual([r["status"] for r in output["results"]],
                         ["needs-human-review", "failed"])
        self.assertEqual(output["results"][0]["result"]["model_output"], "Synthetic Codex response.")

    def stopped_after_first(self):
        second = {"id": "task-2", "title": "Synthetic review", "profile": "standard",
                  "depends_on": [], "acceptance": ["Review the change."]}
        self.plan["tasks"].append(second)
        for phase in ("plan", "implement", "check"):
            self.plan = workflow.record(self.plan, "task-2", phase, "Synthetic evidence.")
        self.spec["jobs"].append({**self.spec["jobs"][0], "task": "task-2"})
        calls = 0

        def fail_second(*args):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise OSError("PRIVATE_FAILURE")
            return response(*args)

        digest = self.preview()["approval_sha256"]
        with patch.object(runtime, "_capture", side_effect=fail_second) as capture:
            previous = batch.run(self.plan, self.spec, approval=digest)
        self.assertEqual(capture.call_count, 2)
        self.assertEqual([row["status"] for row in previous["results"]],
                         ["needs-human-review", "failed", "not-started"])
        return previous

    def test_recovery_proposes_only_unstarted_jobs_by_default(self):
        previous = self.stopped_after_first()
        before = copy.deepcopy((self.plan, self.spec, previous))
        with patch("subprocess.Popen", side_effect=AssertionError("Process launched")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("Network requested")):
            report = batch.recovery_preview(self.plan, self.spec, previous)
        self.assertEqual(report["status"], "ready-for-review")
        self.assertEqual(report["next_batch"]["jobs"], self.spec["jobs"][2:])
        self.assertEqual([row["decision"] for row in report["decisions"]],
                         ["retain-for-human-review", "inspect-failed-call", "propose-unstarted"])
        self.assertNotIn("Synthetic Codex response.", json.dumps(report))
        self.assertNotIn("PRIVATE_FAILURE", json.dumps(report))
        self.assertEqual((self.plan, self.spec, previous), before)
        self.assertNotEqual(batch.preview(self.plan, report["next_batch"])["approval_sha256"],
                            previous["approval_sha256"])

    def test_explicit_retry_includes_failed_and_unstarted_without_prior_success(self):
        previous = self.stopped_after_first()
        report = batch.recovery_preview(self.plan, self.spec, previous, retry_failed=True)
        self.assertEqual(report["next_batch"]["jobs"], self.spec["jobs"][1:])
        self.assertEqual(report["decisions"][1]["decision"], "propose-retry")
        approval = batch.preview(self.plan, report["next_batch"])["approval_sha256"]
        with patch.object(runtime, "_capture", side_effect=response) as capture:
            result = batch.run(self.plan, report["next_batch"], approval=approval)
        self.assertEqual(capture.call_count, 2)
        self.assertEqual([row["provider"] for row in result["results"]], ["claude", "codex"])
        self.assertEqual(result["status"], "needs-human-review")

    def test_successful_batch_needs_no_recovery_and_failed_last_needs_explicit_retry(self):
        digest = self.preview()["approval_sha256"]
        with patch.object(runtime, "_capture", side_effect=response):
            previous = batch.run(self.plan, self.spec, approval=digest)
        report = batch.recovery_preview(self.plan, self.spec, previous, retry_failed=True)
        self.assertEqual(report["status"], "nothing-selected")
        self.assertIsNone(report["next_batch"])
        previous["results"][1].pop("result")
        previous["results"][1].update(status="failed", reason=batch.FAILURE_REASON)
        previous["status"] = "stopped"
        report = batch.recovery_preview(self.plan, self.spec, previous)
        self.assertEqual(report["status"], "nothing-selected")
        self.assertIsNone(report["next_batch"])
        report = batch.recovery_preview(self.plan, self.spec, previous, retry_failed=True)
        self.assertEqual(report["next_batch"]["jobs"], self.spec["jobs"][1:])

    def test_recovery_rejects_stale_original_inputs(self):
        context = self.root / "input.txt"
        context.write_text("Original context.", encoding="utf-8")
        self.spec["jobs"][1]["context"] = str(context)
        previous = self.stopped_after_first()
        context.write_text("Changed context.", encoding="utf-8")
        with self.assertRaisesRegex(runtime.RuntimeError, "original inputs"):
            batch.recovery_preview(self.plan, self.spec, previous)

    def test_recovery_rejects_tampered_bindings_and_invalid_stop_order(self):
        previous = self.stopped_after_first()
        for change in (
            lambda r: r.update(approval_sha256="0" * 64),
            lambda r: r.update(status="needs-human-review"),
            lambda r: r["results"].pop(),
            lambda r: r["results"].reverse(),
            lambda r: r["results"][0]["result"].update(ticket="wrong"),
            lambda r: r["results"][0]["result"].update(model_output=None),
            lambda r: r["results"][1].update(reason="unexpected"),
            lambda r: r["results"][2].update(status="failed", reason=batch.FAILURE_REASON),
            lambda r: r["results"][2].update(result={"unexpected": True}),
        ):
            changed = copy.deepcopy(previous)
            change(changed)
            with self.assertRaises((runtime.RuntimeError, workflow.WorkflowError)):
                batch.recovery_preview(self.plan, self.spec, changed)
        with self.assertRaises(runtime.RuntimeError):
            batch.recovery_preview(self.plan, self.spec, previous, retry_failed=1)

    def test_recovery_cli_does_not_modify_inputs_or_approve_execution(self):
        previous = self.stopped_after_first()
        plan, spec, result_path = [self.root / name for name in
                                  ("plan.json", "batch.json", "result.json")]
        for path, value in zip((plan, spec, result_path), (self.plan, self.spec, previous)):
            path.write_bytes(workflow._encode(value).encode("ascii"))
        before = [path.read_bytes() for path in (plan, spec, result_path)]
        out = io.StringIO()
        with contextlib.redirect_stdout(out), \
             patch("subprocess.Popen", side_effect=AssertionError("Process launched")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("Network requested")):
            self.assertEqual(batch.main(["recovery-preview", str(plan), str(spec),
                                         str(result_path), "--retry-failed"]), 0)
        report = json.loads(out.getvalue())
        self.assertEqual(report["next_batch"]["jobs"], self.spec["jobs"][1:])
        self.assertNotIn("approval_sha256", report)
        self.assertEqual([path.read_bytes() for path in (plan, spec, result_path)], before)
        result_path.write_bytes(b'{"format":1,"format":2}')
        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(batch.main(["recovery-preview", str(plan), str(spec),
                                         str(result_path)]), 2)

    def test_cli_preview_and_invalid_approval_leave_inputs_intact(self):
        plan, spec = self.root / "plan.json", self.root / "batch.json"
        plan.write_bytes(workflow._encode(self.plan).encode("ascii"))
        spec.write_text(json.dumps(self.spec), encoding="utf-8")
        before = plan.read_bytes(), spec.read_bytes()
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            self.assertEqual(batch.main(["preview", str(plan), str(spec)]), 0)
        self.assertEqual(json.loads(stdout.getvalue())["format"], batch.PREVIEW_FORMAT)
        with patch("subprocess.Popen", side_effect=AssertionError("Unexpected launch")), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(batch.main(["run", str(plan), str(spec), "--approve", "wrong"]), 2)
        self.assertEqual((plan.read_bytes(), spec.read_bytes()), before)


if __name__ == "__main__":
    unittest.main()
