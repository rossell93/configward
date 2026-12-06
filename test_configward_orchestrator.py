"""Orchestration contracts using local artifacts and synthetic agent responses."""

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

import configward as core
import configward_context as context
import configward_memory as memory
import configward_orchestrator as orchestrator
import configward_router as router
import configward_runtime as runtime
import configward_runtime_batch as sequential
import configward_runtime_parallel as parallel
import configward_token_pack as tokens
import configward_workflow as workflow


def response(argv, *_):
    if argv[1] == "exec":
        return (json.dumps({"type": "item.completed", "item": {
            "type": "agent_message", "text": "Synthetic Codex."}})
            + "\n" + json.dumps({"type": "turn.completed"}) + "\n").encode()
    return json.dumps({"type": "result", "subtype": "success", "is_error": False,
                       "num_turns": 1, "permission_denials": [],
                       "stop_reason": "end_turn", "result": "Synthetic Claude."}).encode()


class CharacterTokenizer:
    """Synthetic count; not a provider tokenizer."""
    def encode(self, text, *, add_special_tokens):
        if add_special_tokens:
            raise AssertionError("Unexpected special tokens")
        return type("Encoding", (), {"ids": range(len(text))})()


class OrchestratorTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.plan = workflow.new_plan("Synthetic task", profile="standard",
                                      acceptance=["PRIVATE_CRITERION"])
        self.policy = {"format": router.POLICY_FORMAT, "objective": "min-cost",
                       "max_estimated_cost_usd_micros": 1000, "max_total_timeout_seconds": 600,
                       "profiles": [
                           {"provider": "codex", "phases": ["plan", "review", "verify"],
                            "max_risk": "high", "max_complexity": "high", "max_context_bytes": 16000,
                            "estimated_cost_usd_micros": 300, "estimated_latency_ms": 100,
                            "timeout_seconds": 120},
                           {"provider": "claude", "phases": ["plan", "review", "verify"],
                            "max_risk": "medium", "max_complexity": "medium", "max_context_bytes": 8,
                            "estimated_cost_usd_micros": 100, "estimated_latency_ms": 200,
                            "timeout_seconds": 120},
                       ]}
        exe = str(Path(sys.executable).resolve())
        self.spec = {"format": orchestrator.SPEC_FORMAT, "workers": 1,
                     "executables": {"codex": exe, "claude": exe},
                     "tasks": [self.task("task-1")]}

    @staticmethod
    def task(identifier, **kwargs):
        return {"task": identifier, "risk": "low", "complexity": "low",
                "allow_external_model": True, "context": None, **kwargs}

    def add_review_task(self):
        self.plan["tasks"].append({"id": "task-2", "title": "Synthetic review",
                                   "profile": "standard", "depends_on": [],
                                   "acceptance": ["Review result."]})
        for phase in ("plan", "implement", "check"):
            self.plan = workflow.record(self.plan, "task-2", phase, "Synthetic evidence.")
        self.spec["tasks"].append(self.task("task-2"))

    def select_context(self, text, task=0):
        path = self.root / ("context-" + str(task) + ".txt")
        path.write_bytes(text.encode("utf-8"))
        self.spec["tasks"][task]["context"] = {"file": str(path), "report": None, "tokenizer": None}
        return path

    def preview(self):
        return orchestrator.preview(self.plan, self.policy, self.spec)

    def run_batch(self, approval=None):
        if approval is None:
            approval = self.preview()["approval_sha256"]
        return orchestrator.run(self.plan, self.policy, self.spec, approval=approval)

    def test_no_context_uses_one_route_and_only_selected_executable(self):
        self.spec["executables"]["codex"] = str(self.root / "not-installed")
        with patch.object(router, "route", wraps=router.route) as route, \
             patch.object(memory, "_select", side_effect=AssertionError("Memory accessed")), \
             patch("subprocess.Popen", side_effect=AssertionError("Agent launched")):
            result = self.preview()
        self.assertEqual(route.call_count, 1)
        self.assertEqual(result["status"], "ready-for-review")
        self.assertEqual(result["contexts"][0]["mode"], "none")
        self.assertEqual(result["batch"]["jobs"][0]["provider"], "claude")
        self.assertEqual(result["runtime_preview"]["format"], sequential.PREVIEW_FORMAT)
        self.assertEqual(result, self.preview())

    def test_measured_utf8_bytes_change_provider_selection(self):
        path = self.select_context("é" * 5)
        result = self.preview()
        self.assertEqual(result["contexts"][0]["context_bytes"], 10)
        self.assertEqual(result["batch"]["jobs"][0]["provider"], "codex")
        self.assertEqual(result["contexts"][0]["context_sha256"],
                         orchestrator._digest(path.read_text(encoding="utf-8")))
        self.assertEqual(result["contexts"][0]["prompt_sha256"],
                         orchestrator._digest(result["runtime_preview"]["requests"][0]["prompt"]))

    def test_consent_denied_blocks_entire_batch_before_context_reads(self):
        self.add_review_task()
        path = self.select_context("PRIVATE_TEXT")
        path.unlink()
        self.spec["tasks"][1]["allow_external_model"] = False
        with patch.object(orchestrator, "_measure", side_effect=AssertionError("Context read")), \
             patch.object(sequential, "preview", side_effect=AssertionError("Runtime preview")):
            result = self.preview()
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["routing_basis"], "zero-byte-lower-bound")
        self.assertEqual(result["routing"]["tasks"][1]["reasons"], ["external-model-not-permitted"])
        self.assertIsNone(result["approval_sha256"])
        self.assertNotIn("PRIVATE_", json.dumps(result))
        self.assertEqual(result["contexts"], [])

    def test_manual_phase_and_insufficient_budget_skip_context_reads(self):
        self.select_context("PRIVATE_TEXT").unlink()
        with patch.object(orchestrator, "_measure", side_effect=AssertionError("Context read")):
            self.policy["max_estimated_cost_usd_micros"] = 0
            self.assertEqual(self.preview()["status"], "blocked")
            self.policy["max_estimated_cost_usd_micros"] = 1000
            self.plan = workflow.record(self.plan, "task-1", "plan", "Reviewed.")
            result = self.preview()
        self.assertEqual(result["routing"]["tasks"][0]["reasons"], ["manual-phase-required"])
        self.assertIsNone(result["batch"])

    def test_context_limit_blocks_without_runtime_preview(self):
        self.select_context("x" * 12)
        self.policy["profiles"][0]["max_context_bytes"] = 10
        with patch.object(sequential, "preview", side_effect=AssertionError("Runtime preview")):
            result = self.preview()
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["routing_basis"], "measured-context")
        self.assertEqual(result["contexts"][0]["context_bytes"], 12)
        self.assertIsNone(result["runtime_preview"])
        with patch.object(runtime, "_capture", side_effect=AssertionError("Agent launched")):
            with self.assertRaises(orchestrator.OrchestratorError):
                self.run_batch("wrong")

    def test_actual_context_can_make_combined_cost_infeasible(self):
        self.add_review_task()
        self.select_context("x" * 12)
        self.select_context("x" * 12, 1)
        self.policy["max_estimated_cost_usd_micros"] = 400
        result = self.preview()
        self.assertEqual(result["routing"]["status"], "partial")
        self.assertEqual(result["status"], "blocked")
        self.assertIsNone(result["approval_sha256"])
        self.assertIsNone(result["batch"])

    def test_context_change_between_measurement_and_runtime_is_refused(self):
        self.select_context("original")
        with patch.object(runtime, "_read_context", return_value="changed"), \
             self.assertRaisesRegex(orchestrator.OrchestratorError, "differs"):
            self.preview()

    def test_approval_binds_plan_policy_context_and_worker_count(self):
        self.add_review_task()
        path = self.select_context("original")
        digest = self.preview()["approval_sha256"]
        with patch.object(runtime, "_capture", side_effect=AssertionError("Agent launched")):
            for field in ("policy", "plan", "context", "workers"):
                plan, policy, spec = copy.deepcopy(self.plan), copy.deepcopy(self.policy), copy.deepcopy(self.spec)
                if field == "policy":
                    policy["max_estimated_cost_usd_micros"] += 1
                elif field == "plan":
                    # Start a new valid definition, with fresh attestations
                    # tied to it. Stale attestations are rejected separately.
                    plan["tasks"][0]["acceptance"].append("Changed.")
                    plan["events"] = []
                    for phase in ("plan", "implement", "check"):
                        plan = workflow.record(plan, "task-2", phase, "Fresh synthetic evidence.")
                elif field == "context":
                    path.write_bytes(b"changed")
                else:
                    spec["workers"] = 2
                with self.assertRaises(orchestrator.OrchestratorError):
                    orchestrator.run(plan, policy, spec, approval=digest)
                path.write_bytes(b"original")

    def test_sequential_runtime_preserves_results_and_workflow(self):
        self.add_review_task()
        before = copy.deepcopy(self.plan)
        with patch.object(runtime, "_capture", side_effect=response) as capture:
            result = self.run_batch()
        self.assertEqual(capture.call_count, 2)
        self.assertEqual(result["status"], "needs-human-review")
        self.assertEqual(result["runtime_result"]["format"], sequential.RESULT_FORMAT)
        self.assertEqual([x["task"] for x in result["runtime_result"]["results"]], ["task-1", "task-2"])
        self.assertEqual(self.plan, before)

    def test_parallel_runtime_uses_approved_workers(self):
        self.add_review_task()
        self.spec["workers"] = 2
        reviewed = self.preview()
        self.assertEqual(reviewed["runtime_preview"]["format"], parallel.PREVIEW_FORMAT)
        self.assertEqual(reviewed["runtime_preview"]["waves"], [[1, 2]])
        barrier = threading.Barrier(2)
        def capture(argv, *args):
            barrier.wait(timeout=10)
            return response(argv, *args)
        with patch.object(runtime, "_capture", side_effect=capture):
            result = self.run_batch(reviewed["approval_sha256"])
        self.assertEqual(result["status"], "needs-human-review")
        self.assertEqual(result["runtime_result"]["workers"], 2)

    def test_failure_does_not_retry_or_advance_workflow(self):
        self.add_review_task()
        before = copy.deepcopy(self.plan)
        with patch.object(runtime, "_capture", side_effect=OSError("PRIVATE_ERROR")) as capture:
            result = self.run_batch()
        self.assertEqual(capture.call_count, 1)
        self.assertEqual(result["status"], "stopped")
        self.assertEqual([row["status"] for row in result["runtime_result"]["results"]],
                         ["failed", "not-started"])
        self.assertNotIn("PRIVATE_ERROR", json.dumps(result))
        self.assertEqual(self.plan, before)

    def prepared(self, tokenizer):
        with patch.object(memory, "_select", return_value=[]):
            report = context.prepare(self.plan, "task-1", self.root, "example", tokenizer,
                                     prompt_budget=20000)
        text = context.extract(self.plan, "task-1", report, tokenizer)
        path = self.select_context(text)
        report_path = self.root / "report.json"
        report_path.write_bytes(workflow._encode(report).encode("ascii"))
        self.spec["tasks"][0]["context"].update(report=str(report_path), tokenizer=str(tokenizer))
        return report, path, report_path

    def test_prepared_report_revalidation_and_tampering(self):
        with patch.object(tokens, "_load_tokenizer",
                          return_value=(CharacterTokenizer(), "a" * 64)):
            report, path, report_path = self.prepared(self.root / "tokenizer.json")
            result = self.preview()
            self.assertEqual(result["contexts"][0]["mode"], "prepared-verified")
            self.assertEqual(result["contexts"][0]["prompt_tokens"], report["prompt_tokens"])
            self.assertEqual(result["contexts"][0]["prompt_sha256"], report["prompt_sha256"])
            original = path.read_bytes()
            path.write_bytes(original + b" ")
            with self.assertRaisesRegex(orchestrator.OrchestratorError, "differs"):
                self.preview()
            path.write_bytes(original)
            report["prompt_tokens"] += 1
            report_path.write_bytes(workflow._encode(report).encode("ascii"))
            with self.assertRaises(memory.StoreError):
                self.preview()

    def test_actual_local_tokenizer_prepared_context(self):
        try:
            from tokenizers import Tokenizer
            from tokenizers.models import BPE
            from tokenizers.pre_tokenizers import ByteLevel
            from tokenizers.trainers import BpeTrainer
        except ImportError:
            self.skipTest("Optional tokenizer dependency not installed.")
        tokenizer = Tokenizer(BPE(unk_token="[UNK]"))
        tokenizer.pre_tokenizer = ByteLevel(add_prefix_space=False)
        tokenizer.train_from_iterator(["Synthetic context test.", "Other instructions."],
                                      trainer=BpeTrainer(vocab_size=300,
                                                         initial_alphabet=ByteLevel.alphabet(),
                                                         special_tokens=["[UNK]"], show_progress=False))
        path = self.root / "tokenizer.json"
        tokenizer.save(str(path))
        report, _, _ = self.prepared(path)
        result = self.preview()
        prompt = result["runtime_preview"]["requests"][0]["prompt"]
        self.assertEqual(result["contexts"][0]["prompt_tokens"],
                         len(tokenizer.encode(prompt, add_special_tokens=False).ids))
        self.assertEqual(result["contexts"][0]["tokenizer_sha256"], report["tokenizer_sha256"])

    def test_invalid_spec_paths_and_stale_prepared_handoff(self):
        for change in (
            lambda s: s.update(workers=True),
            lambda s: s.update(workers=2),
            lambda s: s["executables"].pop("claude"),
            lambda s: s["executables"].update(codex="relative"),
            lambda s: s["tasks"].append(s["tasks"][0]),
            lambda s: s["tasks"][0].update(context_bytes=0),
            lambda s: s["tasks"][0].update(context={"file": str(self.root / "file"),
                                                  "report": None, "tokenizer": str(self.root / "tok")}),
        ):
            spec = copy.deepcopy(self.spec)
            change(spec)
            with self.assertRaises((orchestrator.OrchestratorError, router.RouterError,
                                    workflow.WorkflowError)):
                orchestrator.preview(self.plan, self.policy, spec)
        with patch.object(tokens, "_load_tokenizer",
                          return_value=(CharacterTokenizer(), "a" * 64)):
            self.prepared(self.root / "tokenizer.json")
            self.plan["tasks"][0]["acceptance"].append("Changed.")
            with self.assertRaisesRegex(memory.StoreError, "stale"):
                self.preview()

    def test_cli_preview_blocked_and_approval_without_provider_calls(self):
        files = []
        for name, value in (("plan", self.plan), ("policy", self.policy), ("spec", self.spec)):
            path = self.root / (name + ".json")
            path.write_bytes(workflow._encode(value).encode("ascii"))
            files.append(str(path))
        def cli(action, *extra):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = core.main(["--tool", "orchestrate", action, *files, *extra])
            return code, out.getvalue(), err.getvalue()

        before = [Path(p).read_bytes() for p in files]
        with patch("subprocess.Popen", side_effect=AssertionError("Agent launched")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("Network requested")):
            code, out, err = cli("preview")
            self.assertEqual((code, err), (0, ""))
            self.assertEqual(json.loads(out)["status"], "ready-for-review")
            code, out, _ = cli("run", "--approve", "wrong")
            self.assertEqual((code, out), (2, ""))
            self.assertEqual([Path(p).read_bytes() for p in files], before)
            self.spec["tasks"][0]["allow_external_model"] = False
            Path(files[-1]).write_bytes(workflow._encode(self.spec).encode("ascii"))
            code, out, err = cli("preview")
            self.assertEqual((code, err), (1, ""))
            self.assertEqual(json.loads(out)["status"], "blocked")


if __name__ == "__main__":
    unittest.main()
