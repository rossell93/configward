"""Parallel Runtime regression tests; no provider credentials or model calls."""

import contextlib
import copy
import io
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

import configward_dashboard as dashboard
import configward_runtime as runtime
import configward_runtime_batch as sequential
import configward_runtime_parallel as parallel
import configward_workflow as workflow


def provider_of(argv):
    return "codex" if argv[1] == "exec" else "claude"


def response(provider, message="Synthetic advisory response."):
    if provider == "codex":
        return (json.dumps({"type": "item.completed", "item": {
            "type": "agent_message", "text": message}})
            + "\n" + json.dumps({"type": "turn.completed"}) + "\n").encode()
    return json.dumps({"type": "result", "subtype": "success", "is_error": False,
                       "num_turns": 1, "permission_denials": [],
                       "stop_reason": "end_turn", "result": message}).encode()


class ParallelRuntimeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.plan = workflow.new_plan("Review a synthetic task", acceptance=["Describe risks."])
        self.plan["tasks"].append({"id": "task-2", "title": "Synthetic review",
                                   "profile": "standard", "depends_on": [],
                                   "acceptance": ["Review the change."]})
        for phase in ("plan", "implement", "check"):
            self.plan = workflow.record(self.plan, "task-2", phase, "Synthetic evidence.")
        executable = str(Path(sys.executable).resolve())
        self.spec = {"format": sequential.SPEC_FORMAT, "jobs": [
            {"task": task, "provider": provider, "executable": executable,
             "context": None, "timeout": 30}
            for task in ("task-1", "task-2") for provider in ("codex", "claude")]}

    def preview(self, workers=2):
        return parallel.preview(self.plan, self.spec, workers=workers)

    def run_batch(self, approval=None, workers=2):
        if approval is None:
            approval = self.preview(workers)["approval_sha256"]
        return parallel.run(self.plan, self.spec, approval=approval, workers=workers)

    def test_preview_has_stable_waves_and_binds_worker_count_without_launch(self):
        with patch("subprocess.Popen", side_effect=AssertionError("Unexpected launch")):
            first = self.preview()
            self.assertEqual(first, self.preview())
            self.assertEqual(first["waves"], [[1, 2], [3, 4]])
            self.assertEqual(first["requested_timeout_seconds"], 120)
            second = self.preview(3)
            self.assertEqual(second["waves"], [[1, 2, 3], [4]])
            self.assertNotEqual(first["approval_sha256"], second["approval_sha256"])
            self.assertNotEqual(first["approval_sha256"],
                                sequential.preview(self.plan, self.spec)["approval_sha256"])

    def test_invalid_worker_counts_or_batch_constraints_never_launch(self):
        with patch("subprocess.Popen", side_effect=AssertionError("Unexpected launch")):
            for workers in (True, 1, 0, 5, "2"):
                with self.assertRaises(runtime.RuntimeError):
                    self.preview(workers)
            for jobs in ([self.spec["jobs"][0]],
                         [self.spec["jobs"][0]] * 2,
                         [{**self.spec["jobs"][0], "timeout": 600}, self.spec["jobs"][1]]):
                spec = {"format": sequential.SPEC_FORMAT, "jobs": jobs}
                with self.assertRaises(runtime.RuntimeError):
                    parallel.preview(self.plan, spec)

    def test_approval_is_bound_to_context_order_and_concurrency(self):
        context = self.root / "context.txt"
        context.write_text("Synthetic first.", encoding="utf-8")
        self.spec["jobs"][0]["context"] = str(context)
        digest = self.preview()["approval_sha256"]
        with patch.object(runtime, "_capture", side_effect=AssertionError("Unexpected launch")) as capture:
            with self.assertRaises(runtime.RuntimeError):
                self.run_batch(digest, workers=3)
            context.write_text("Synthetic changed.", encoding="utf-8")
            with self.assertRaises(runtime.RuntimeError):
                self.run_batch(digest)
            context.write_text("Synthetic first.", encoding="utf-8")
            self.spec["jobs"].reverse()
            with self.assertRaises(runtime.RuntimeError):
                self.run_batch(digest)
            capture.assert_not_called()

    def test_two_actual_subprocesses_rendezvous_in_separate_working_directories(self):
        self.spec["jobs"] = self.spec["jobs"][:2]
        paths = []
        for provider in ("codex", "claude"):
            path = self.root / (provider + ".txt")
            path.write_text("Synthetic context for " + provider, encoding="utf-8")
            paths.append(path)
        for job, path in zip(self.spec["jobs"], paths):
            job["context"] = str(path)
        original_capture = runtime._capture
        observed = {}
        lock = threading.Lock()
        # The test-only marker rendezvous requires both actual children to
        # start before either can finish. No real agents are launched.
        script = """
import json
from pathlib import Path
import sys
import time
root = Path(sys.argv[1])
provider = sys.argv[2]
other = "claude" if provider == "codex" else "codex"
assert not list(Path.cwd().iterdir())
text = sys.stdin.read()
assert "Synthetic context for " + provider in text
assert "Synthetic context for " + other not in text
(root / (provider + ".started")).write_text("started", encoding="utf-8")
deadline = time.monotonic() + 15
while not (root / (other + ".started")).exists():
    if time.monotonic() > deadline:
        raise SystemExit(3)
    time.sleep(0.02)
if provider == "codex":
    print(json.dumps({"type":"item.completed","item":{"type":"agent_message","text":"Synthetic Codex."}}))
    print(json.dumps({"type":"turn.completed"}))
else:
    print(json.dumps({"type":"result","subtype":"success","is_error":False,"num_turns":1,
                      "permission_denials":[],"stop_reason":"end_turn","result":"Synthetic Claude."}))
"""
        def capture(argv, prompt, cwd, timeout):
            provider = provider_of(argv)
            with lock:
                observed[provider] = Path(cwd)
            return original_capture([sys.executable, "-c", script, str(self.root), provider],
                                    prompt, cwd, timeout)

        with patch.object(runtime, "_capture", side_effect=capture):
            result = self.run_batch()
        self.assertEqual(result["status"], "needs-human-review")
        self.assertEqual([r["result"]["model_output"] for r in result["results"]],
                         ["Synthetic Codex.", "Synthetic Claude."])
        self.assertEqual(set(observed), {"codex", "claude"})
        self.assertNotEqual(observed["codex"], observed["claude"])
        self.assertTrue(all(not path.exists() for path in observed.values()))

    def test_wave_barrier_and_ordered_results(self):
        completed = []
        lock = threading.Lock()
        first_wave = threading.Barrier(2)

        def capture(argv, prompt, cwd, timeout):
            provider = provider_of(argv)
            task = json.loads(prompt[len(runtime.PROMPT):])["task"]
            if task == "task-1":
                first_wave.wait(timeout=10)
            with lock:
                if task == "task-2" and len([t for t, _ in completed if t == "task-1"]) != 2:
                    raise RuntimeError("Second wave started before the first finished.")
                completed.append((task, provider))
            return response(provider, task + " " + provider)

        before = copy.deepcopy(self.plan)
        with patch.object(runtime, "_capture", side_effect=capture):
            result = self.run_batch()
        self.assertEqual(result["status"], "needs-human-review")
        self.assertEqual([r["job"] for r in result["results"]], [1, 2, 3, 4])
        self.assertEqual([r["wave"] for r in result["results"]], [1, 1, 2, 2])
        self.assertEqual([r["result"]["model_output"] for r in result["results"]],
                         ["task-1 codex", "task-1 claude", "task-2 codex", "task-2 claude"])
        self.assertEqual(before, self.plan)

    def test_invocation_failure_finishes_current_wave_and_stops_later_wave(self):
        called = []
        lock = threading.Lock()

        def capture(argv, prompt, cwd, timeout):
            provider = provider_of(argv)
            task = json.loads(prompt[len(runtime.PROMPT):])["task"]
            with lock:
                called.append((task, provider))
            if provider == "codex":
                raise OSError("PRIVATE_LOCAL_PATH")
            return response(provider)

        with patch.object(runtime, "_capture", side_effect=capture):
            result = self.run_batch()
        self.assertEqual(result["status"], "stopped")
        self.assertEqual([r["status"] for r in result["results"]],
                         ["failed", "needs-human-review", "not-started", "not-started"])
        self.assertEqual(set(called), {("task-1", "codex"), ("task-1", "claude")})
        self.assertNotIn("PRIVATE_LOCAL_PATH", json.dumps(result))
        self.assertEqual(result["results"][2]["reason"], "previous-wave-failed")

    def test_changed_context_blocks_entire_next_wave_before_any_launch(self):
        context = self.root / "context.txt"
        context.write_text("Original context.", encoding="utf-8")
        self.spec["jobs"][2]["context"] = str(context)
        digest = self.preview()["approval_sha256"]
        called = []
        lock = threading.Lock()

        def capture(argv, prompt, cwd, timeout):
            provider = provider_of(argv)
            task = json.loads(prompt[len(runtime.PROMPT):])["task"]
            with lock:
                called.append((task, provider))
                if provider == "codex" and task == "task-1":
                    context.write_text("Changed context.", encoding="utf-8")
            return response(provider)

        with patch.object(runtime, "_capture", side_effect=capture):
            result = self.run_batch(digest)
        self.assertEqual(set(called), {("task-1", "codex"), ("task-1", "claude")})
        self.assertEqual([r["status"] for r in result["results"]],
                         ["needs-human-review", "needs-human-review", "failed", "not-started"])
        self.assertEqual(result["results"][2]["reason"], "wave-preflight-failed")
        self.assertEqual(result["results"][3]["reason"], "wave-preflight-failed")

    def test_mismatched_runtime_result_does_not_count_as_success(self):
        digest = self.preview()["approval_sha256"]
        with patch.object(runtime, "run", return_value={"format": runtime.RESULT_FORMAT,
                         "status": "needs-human-review", "ticket": "wrong"}):
            result = self.run_batch(digest)
        self.assertEqual([r["status"] for r in result["results"]],
                         ["failed", "failed", "not-started", "not-started"])
        self.assertEqual(result["results"][0]["reason"], "result-binding-mismatch")

    def test_dashboard_summarizes_stopped_parallel_wave_without_private_results(self):
        def capture(argv, prompt, cwd, timeout):
            if provider_of(argv) == "codex":
                raise OSError("PRIVATE_LOCAL_PATH")
            return response("claude", "PRIVATE_MODEL_OUTPUT")

        with patch.object(runtime, "_capture", side_effect=capture):
            result = self.run_batch()
        path = self.root / "result.json"
        path.write_text(json.dumps(result), encoding="utf-8")
        (self.root / "AGENTS.md").write_text("Run checks.", encoding="utf-8")
        report = dashboard.build_report(self.root, runtime_path=path)
        panel = next(s for s in report["sections"] if s["title"] == "Agent Runtime results")
        self.assertEqual(panel["state"], "incomplete")
        self.assertEqual(panel["metrics"]["Concurrent workers"], 2)
        self.assertEqual(panel["metrics"]["Waves"], 2)
        self.assertEqual(panel["metrics"]["Awaiting human review"], 1)
        self.assertEqual(panel["metrics"]["Failed"], 1)
        self.assertEqual(panel["metrics"]["Not started"], 2)
        self.assertNotIn("PRIVATE_", json.dumps(report))
        self.assertNotIn("PRIVATE_", dashboard.render_html(report))

    def test_dashboard_rejects_inconsistent_parallel_artifact(self):
        def capture(argv, prompt, cwd, timeout):
            return response(provider_of(argv))

        with patch.object(runtime, "_capture", side_effect=capture):
            original = self.run_batch()
        path = self.root / "result.json"
        path.write_text(json.dumps(original), encoding="utf-8")
        self.assertEqual(dashboard._runtime_result(path)["state"], "reviewed")
        for change in (
            lambda r: r["waves"][0].__setitem__(0, True),
            lambda r: r["results"][0].update(wave=2),
            lambda r: r.update(status="stopped"),
            lambda r: r["results"][0].update(status="not-started"),
            lambda r: r["results"][1]["result"].update(ticket="f" * 64),
        ):
            result = copy.deepcopy(original)
            change(result)
            path.write_text(json.dumps(result), encoding="utf-8")
            with self.assertRaises(ValueError):
                dashboard._runtime_result(path)

    def stopped_parallel(self, workers=2):
        def capture(argv, prompt, cwd, timeout):
            provider = provider_of(argv)
            if provider == "codex":
                raise OSError("PRIVATE_LOCAL_FAILURE")
            return response(provider, "PRIVATE_PRIOR_RESPONSE")

        with patch.object(runtime, "_capture", side_effect=capture):
            return self.run_batch(workers=workers)

    def test_recovery_retains_same_wave_success_and_proposes_unstarted(self):
        previous = self.stopped_parallel()
        before = copy.deepcopy((self.plan, self.spec, previous))
        with patch("subprocess.Popen", side_effect=AssertionError("Process launched")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("Network requested")):
            result = parallel.recovery_preview(self.plan, self.spec, previous)
        self.assertEqual(result["next_batch"]["jobs"], self.spec["jobs"][2:])
        self.assertEqual(result["next_workers"], 2)
        self.assertEqual(result["next_execution"], "parallel")
        self.assertEqual([r["decision"] for r in result["decisions"]],
                         ["inspect-failed-call", "retain-for-human-review",
                          "propose-unstarted", "propose-unstarted"])
        self.assertNotIn("PRIVATE_", json.dumps(result))
        self.assertEqual((self.plan, self.spec, previous), before)

    def test_recovery_explicit_retry_uses_fresh_preview_and_preserves_order(self):
        previous = self.stopped_parallel()
        result = parallel.recovery_preview(self.plan, self.spec, previous, retry_failed=True)
        spec, workers = result["next_batch"], result["next_workers"]
        self.assertEqual(spec["jobs"], [self.spec["jobs"][i] for i in (0, 2, 3)])
        preview = parallel.preview(self.plan, spec, workers=workers)
        self.assertNotEqual(preview["approval_sha256"], previous["approval_sha256"])
        with patch.object(runtime, "_capture", side_effect=lambda argv, *_: response(provider_of(argv))) as capture:
            recovered = parallel.run(self.plan, spec, approval=preview["approval_sha256"],
                                     workers=workers)
        self.assertEqual(recovered["status"], "needs-human-review")
        self.assertEqual(capture.call_count, 3)
        self.assertEqual([(r["task"], r["provider"]) for r in recovered["results"]],
                         [("task-1", "codex"), ("task-2", "codex"), ("task-2", "claude")])

    def test_single_remaining_job_uses_sequential_runtime(self):
        previous = self.stopped_parallel(workers=3)
        result = parallel.recovery_preview(self.plan, self.spec, previous)
        self.assertEqual(result["next_batch"]["jobs"], self.spec["jobs"][3:])
        self.assertEqual(result["next_workers"], 1)
        self.assertEqual(result["next_execution"], "sequential")
        spec = result["next_batch"]
        approval = sequential.preview(self.plan, spec)["approval_sha256"]
        with patch.object(runtime, "_capture", side_effect=lambda argv, *_: response(provider_of(argv))) as capture:
            recovered = sequential.run(self.plan, spec, approval=approval)
        self.assertEqual(capture.call_count, 1)
        self.assertEqual(recovered["status"], "needs-human-review")

    def test_recovery_validates_preflight_failure_and_does_not_repeat_failed_call(self):
        with patch.object(parallel, "_preflight", side_effect=[True, True, False, True]), \
             patch.object(runtime, "_capture", side_effect=lambda argv, *_: response(provider_of(argv))) as capture:
            previous = self.run_batch()
        self.assertEqual(capture.call_count, 2)
        self.assertEqual([r["status"] for r in previous["results"]],
                         ["needs-human-review", "needs-human-review", "failed", "not-started"])
        result = parallel.recovery_preview(self.plan, self.spec, previous)
        self.assertEqual(result["next_batch"]["jobs"], self.spec["jobs"][3:])
        self.assertEqual(result["next_execution"], "sequential")
        result = parallel.recovery_preview(self.plan, self.spec, previous, retry_failed=True)
        self.assertEqual(result["next_batch"]["jobs"], self.spec["jobs"][2:])
        self.assertEqual(result["next_execution"], "parallel")
        changed = copy.deepcopy(previous)
        changed["results"][3]["reason"] = "previous-wave-failed"
        with self.assertRaises(runtime.RuntimeError):
            parallel.recovery_preview(self.plan, self.spec, changed)

    def test_recovery_all_success_returns_no_new_batch(self):
        with patch.object(runtime, "_capture", side_effect=lambda argv, *_: response(provider_of(argv))):
            previous = self.run_batch()
        result = parallel.recovery_preview(self.plan, self.spec, previous, retry_failed=True)
        self.assertEqual(result["status"], "nothing-selected")
        for key in ("next_batch", "next_workers", "next_execution"):
            self.assertIsNone(result[key])

    def test_recovery_refuses_stale_inputs_and_inconsistent_rows(self):
        context = self.root / "context.txt"
        context.write_text("Original context.", encoding="utf-8")
        self.spec["jobs"][0]["context"] = str(context)
        previous = self.stopped_parallel()
        for modify in (
            lambda r: r.update(workers=True),
            lambda r: r.update(waves=[[True, 2], [3, 4]]),
            lambda r: r.update(status="needs-human-review"),
            lambda r: r["results"].reverse(),
            lambda r: r["results"][0].update(job=True),
            lambda r: r["results"][0].update(status="not-started"),
            lambda r: r["results"][1]["result"].update(ticket="wrong"),
            lambda r: r["results"][2].update(reason="wave-preflight-failed"),
            lambda r: r["results"][2].update(result={"unexpected": True}),
        ):
            changed = copy.deepcopy(previous)
            modify(changed)
            with self.assertRaises((runtime.RuntimeError, workflow.WorkflowError)):
                parallel.recovery_preview(self.plan, self.spec, changed)
        with self.assertRaises(runtime.RuntimeError):
            parallel.recovery_preview(self.plan, self.spec, previous, retry_failed=1)
        context.write_text("Changed context.", encoding="utf-8")
        with self.assertRaisesRegex(runtime.RuntimeError, "original inputs"):
            parallel.recovery_preview(self.plan, self.spec, previous)

    def test_recovery_cli_is_read_only_and_refuses_duplicate_json_keys(self):
        previous = self.stopped_parallel()
        plan, spec, result_path = [self.root / name for name in
                                  ("plan.json", "batch.json", "result.json")]
        for path, value in zip((plan, spec, result_path), (self.plan, self.spec, previous)):
            path.write_bytes(workflow._encode(value).encode("ascii"))
        before = [path.read_bytes() for path in (plan, spec, result_path)]
        out = io.StringIO()
        args = ["recovery-preview", str(plan), str(spec), str(result_path)]
        with contextlib.redirect_stdout(out), \
             patch("subprocess.Popen", side_effect=AssertionError("Process launched")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("Network requested")):
            self.assertEqual(parallel.main(args), 0)
        result = json.loads(out.getvalue())
        self.assertEqual(result["next_batch"]["jobs"], self.spec["jobs"][2:])
        self.assertNotIn("approval_sha256", result)
        self.assertEqual([path.read_bytes() for path in (plan, spec, result_path)], before)
        result_path.write_bytes(b'{"format":1,"format":2}')
        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(parallel.main(args), 2)

    def test_cli_preview_and_invalid_approval_leave_input_files_unchanged(self):
        plan = self.root / "plan.json"
        spec = self.root / "batch.json"
        plan.write_bytes(workflow._encode(self.plan).encode("ascii"))
        spec.write_text(json.dumps(self.spec), encoding="utf-8")
        before = (plan.read_bytes(), spec.read_bytes())
        out = io.StringIO()
        with contextlib.redirect_stdout(out), \
             patch("subprocess.Popen", side_effect=AssertionError("Unexpected launch")):
            self.assertEqual(parallel.main(["preview", str(plan), str(spec), "--workers", "2"]), 0)
        self.assertEqual(json.loads(out.getvalue())["format"], parallel.PREVIEW_FORMAT)
        with contextlib.redirect_stderr(io.StringIO()), \
             patch("subprocess.Popen", side_effect=AssertionError("Unexpected launch")):
            self.assertEqual(parallel.main(["run", str(plan), str(spec), "--workers", "2",
                                            "--approve", "wrong"]), 2)
        self.assertEqual((plan.read_bytes(), spec.read_bytes()), before)


if __name__ == "__main__":
    unittest.main()
