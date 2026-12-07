import contextlib
import copy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import configward_workflow as workflow


class WorkflowTextTests(unittest.TestCase):
    def assert_rejected(self, value, maximum, message, *, multiline=False):
        with self.assertRaises(workflow.WorkflowError) as caught:
            workflow._text(value, maximum, "Selected text", multiline=multiline)
        self.assertEqual(str(caught.exception), message)

    def test_control_character_contract_in_both_modes(self):
        for multiline in (False, True):
            allowed_controls = {9, 10, 13} if multiline else set()
            for codepoint in range(256):
                value = "before" + chr(codepoint) + "after"
                with self.subTest(multiline=multiline, codepoint=codepoint):
                    if codepoint in (set(range(32)) | {127}) - allowed_controls:
                        self.assert_rejected(value, 1200,
                            "Selected text contains unsupported control characters.",
                            multiline=multiline)
                    else:
                        self.assertIs(workflow._text(value, 1200, "Selected text",
                                                    multiline=multiline), value)

    def test_empty_and_whitespace_rejection_precedes_other_checks(self):
        for value in (None, False, 7, [], {}, "", " \t\r\n", "\v\f", "\u00a0\u2003"):
            for multiline in (False, True):
                with self.subTest(value=repr(value), multiline=multiline):
                    self.assert_rejected(value, 0, "Selected text must be nonempty text.",
                                         multiline=multiline)

    def test_utf8_byte_boundaries_and_original_text_preserved(self):
        for maximum in (240, 600, 1200):
            value = "\u00e9" * (maximum // 2)
            with self.subTest(maximum=maximum):
                self.assertIs(workflow._text(value, maximum, "Selected text"), value)
                self.assert_rejected(value + "x", maximum,
                                     "Selected text exceeds its UTF-8 byte limit.")
        value = "  Caf\u00e9 Cafe\u0301 \U0001f331 \u0085\u2028\u2029  "
        for multiline in (False, True):
            self.assertIs(workflow._text(value, 1200, "Selected text", multiline=multiline), value)
        evidence = "\t" + value + "\r\nSecond line.\t\n"
        self.assertIs(workflow._text(evidence, 1200, "Selected text", multiline=True), evidence)

    def test_invalid_unicode_size_controls_and_credentials_keep_error_order(self):
        credential = "ghp_" + "Z" * 30
        cases = [
            ("before\ud800\x00after", 1, "Selected text must be valid UTF-8."),
            ("before\udfffafter", 1200, "Selected text must be valid UTF-8."),
            ("\x00" + credential, 1, "Selected text exceeds its UTF-8 byte limit."),
            ("\x00" + credential, 1200, "Selected text contains unsupported control characters."),
            (credential, 1200, "Possible credential pattern rejected; do not include credentials."),
        ]
        for value, maximum, message in cases:
            for multiline in (False, True):
                with self.subTest(maximum=maximum, message=message, multiline=multiline):
                    self.assert_rejected(value, maximum, message, multiline=multiline)

    def test_public_workflow_preserves_multiline_unicode_evidence(self):
        title = "  Revisi\u00f3n \U0001f331  "
        criterion = "Keep Caf\u00e9 / Cafe\u0301 and \u0085\u2028\u2029."
        evidence = "\tReviewed \U0001f331.\r\nKeep exact spacing.\t\n"
        plan = workflow.new_plan(title, acceptance=[criterion])
        actual = workflow.record(plan, "task-1", "plan", evidence)
        self.assertEqual(actual["title"], title)
        self.assertEqual(actual["tasks"][0]["acceptance"], [criterion])
        self.assertEqual(actual["events"][0]["evidence"], evidence)
        self.assertEqual(plan["events"], [])
        self.assertEqual(workflow.status(actual)["tasks"][0]["next_phase"], "test-red")


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.plan = workflow.new_plan("Add a synthetic check", acceptance=["Expected behavior is tested."])

    def save(self, plan=None, name="workflow.json"):
        path = self.root / name
        path.write_text(workflow._encode(self.plan if plan is None else plan), encoding="utf-8")
        return path

    def cli(self, args, stdin=""):
        output, errors = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors), \
             patch("sys.stdin", io.StringIO(stdin)):
            code = workflow.main(args)
        return code, output.getvalue(), errors.getvalue()

    def add_task(self, task_id, depends_on=(), profile="standard"):
        self.plan["tasks"].append({"id": task_id, "title": "Synthetic task", "profile": profile,
                                   "depends_on": list(depends_on), "acceptance": ["Review output."]})

    def finish(self, plan, task_id):
        task = next(item for item in plan["tasks"] if item["id"] == task_id)
        for phase in workflow.PHASES[task["profile"]]:
            plan = workflow.record(plan, task_id, phase, "Synthetic evidence for " + phase)
        return plan

    def test_init_and_ready_status(self):
        code, raw, errors = self.cli(["init", "--title", "Add check", "--accept", "Test the check."])
        self.assertEqual((code, errors), (0, ""))
        result = workflow.status(json.loads(raw))
        self.assertEqual(result["summary"]["required_phases"], 6)
        self.assertEqual(result["tasks"][0]["next_phase"], "plan")
        self.assertFalse(result["recorded_complete"])

    def test_test_first_phase_sequence(self):
        plan = self.plan
        for phase in workflow.PHASES["test-first"]:
            self.assertEqual(workflow.status(plan)["tasks"][0]["next_phase"], phase)
            plan = workflow.record(plan, "task-1", phase, "Reviewed synthetic evidence.")
        self.assertTrue(workflow.status(plan)["recorded_complete"])
        self.assertEqual(self.plan["events"], [])

    def test_standard_profile(self):
        plan = workflow.new_plan("Documentation", profile="standard", acceptance=["Review links."])
        self.assertEqual(workflow.status(plan)["summary"]["required_phases"], 5)
        self.assertTrue(workflow.status(self.finish(plan, "task-1"))["recorded_complete"])

    def test_cannot_skip_repeat_or_invent_phase(self):
        for phase in ("implement", "test-green", "unknown", "verify"):
            with self.subTest(phase=phase), self.assertRaises(workflow.WorkflowError):
                workflow.record(self.plan, "task-1", phase, "Synthetic note.")
        plan = workflow.record(self.plan, "task-1", "plan", "Synthetic plan.")
        with self.assertRaises(workflow.WorkflowError):
            workflow.record(plan, "task-1", "plan", "Repeat.")
        with self.assertRaises(workflow.WorkflowError):
            workflow.record(self.finish(self.plan, "task-1"), "task-1", "verify", "Repeat.")

    def test_dependency_gate_and_parallel_tasks(self):
        self.add_task("second", ["task-1"])
        self.add_task("independent")
        report = workflow.status(self.plan)
        self.assertEqual((report["summary"]["ready"], report["summary"]["blocked"]), (2, 1))
        self.assertEqual(report["tasks"][1]["blocked_by"], ["task-1"])
        with self.assertRaises(workflow.WorkflowError):
            workflow.record(self.plan, "second", "plan", "Premature.")
        plan = self.finish(self.plan, "independent")
        plan = self.finish(plan, "task-1")
        self.assertEqual(workflow.status(plan)["tasks"][1]["state"], "ready")
        self.assertTrue(workflow.status(self.finish(plan, "second"))["recorded_complete"])

    def test_cycle_missing_duplicate_and_self_dependencies(self):
        for deps in (["unknown"], ["task-1"], ["second", "second"]):
            plan = copy.deepcopy(self.plan)
            plan["tasks"][0]["depends_on"] = deps
            with self.subTest(deps=deps), self.assertRaises(workflow.WorkflowError):
                workflow.status(plan)
        self.add_task("second", ["task-1"])
        self.plan["tasks"][0]["depends_on"] = ["second"]
        with self.assertRaises(workflow.WorkflowError):
            workflow.status(self.plan)

    def test_reopen_invalidates_transitive_dependents_only(self):
        self.add_task("second", ["task-1"])
        self.add_task("third", ["second"])
        self.add_task("unrelated")
        plan = self.plan
        for task_id in ("task-1", "second", "third", "unrelated"):
            plan = self.finish(plan, task_id)
        revised = workflow.reopen(plan, "task-1")
        self.assertEqual({event["task"] for event in revised["events"]}, {"unrelated"})
        report = workflow.status(revised)
        self.assertEqual([row["state"] for row in report["tasks"]],
                         ["ready", "blocked", "blocked", "recorded-complete"])
        self.assertTrue(workflow.status(plan)["recorded_complete"])

    def test_definition_change_invalidates_evidence(self):
        plan = workflow.record(self.plan, "task-1", "plan", "Reviewed plan.")
        plan["tasks"][0]["acceptance"].append("Changed requirement.")
        with self.assertRaises(workflow.WorkflowError):
            workflow.status(plan)

    def test_event_replay_rejects_bad_order(self):
        plan = self.finish(self.plan, "task-1")
        plan["events"][0], plan["events"][1] = plan["events"][1], plan["events"][0]
        with self.assertRaises(workflow.WorkflowError):
            workflow.status(plan)

    def test_schema_refuses_invalid_task_types_and_fields(self):
        for key, value in (("id", "UPPER"), ("profile", []), ("depends_on", [[]]),
                           ("acceptance", []), ("title", ""), ("extra", True)):
            plan = copy.deepcopy(self.plan)
            plan["tasks"][0][key] = value
            with self.subTest(key=key), self.assertRaises(workflow.WorkflowError):
                workflow.status(plan)
        self.plan["tasks"].append(copy.deepcopy(self.plan["tasks"][0]))
        with self.assertRaises(workflow.WorkflowError):
            workflow.status(self.plan)

    def test_reject_ambiguous_malformed_and_oversized_json(self):
        path = self.root / "bad.json"
        for raw in ('{"format": 1, "format": 2}', '{"title":NaN}', '[', '[' * 130 + '0' + ']' * 130,
                    "x" * (workflow.MAX_BYTES + 1)):
            path.write_text(raw, encoding="utf-8")
            self.assertEqual(self.cli(["status", str(path)])[0], 2)

    def test_status_reports_no_evidence_or_titles(self):
        self.plan["title"] = "Private synthetic title."
        plan = workflow.record(self.plan, "task-1", "plan", "Private synthetic evidence.")
        path = self.save(plan)
        code, raw, errors = self.cli(["status", str(path), "--json"])
        self.assertEqual((code, errors), (0, ""))
        self.assertNotIn("Private synthetic", raw)
        self.assertIn("not independently verified", json.loads(raw)["notice"])

    def test_record_stdout_does_not_modify_source(self):
        path = self.save()
        original = path.read_bytes()
        with patch("subprocess.Popen", side_effect=AssertionError("Process executed")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("DNS requested")):
            code, raw, errors = self.cli(["record", str(path), "task-1", "plan", "--stdin"],
                                         stdin="Explicit test evidence.")
        self.assertEqual((code, errors), (0, ""))
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(workflow.status(json.loads(raw))["tasks"][0]["next_phase"], "test-red")

    def test_secret_and_size_rejection(self):
        path = self.save()
        for value in ("ghp_" + "Z" * 30, "x" * 1201, " ", "bad\x00value"):
            code, raw, errors = self.cli(["record", str(path), "task-1", "plan", "--stdin"], stdin=value)
            self.assertEqual(code, 2)
            self.assertEqual(raw, "")
            self.assertNotIn("ghp_" + "Z" * 30, errors)
        self.assertEqual(workflow.read_plan(path), self.plan)

    def test_complete_gate_exit_codes(self):
        path = self.save()
        self.assertEqual(self.cli(["status", str(path)])[0], 0)
        self.assertEqual(self.cli(["status", str(path), "--require-complete"])[0], 1)
        complete = self.save(self.finish(self.plan, "task-1"), "complete.json")
        self.assertEqual(self.cli(["status", str(complete), "--require-complete"])[0], 0)

    def test_reopen_cli_is_explicit_and_non_destructive(self):
        plan = self.finish(self.plan, "task-1")
        path = self.save(plan)
        code, raw, errors = self.cli(["reopen", str(path), "task-1", "--discard-evidence"])
        self.assertEqual((code, errors), (0, ""))
        self.assertEqual(json.loads(raw)["events"], [])
        self.assertEqual(workflow.read_plan(path), plan)

    def test_linked_plan_refused(self):
        path = self.save()
        link = self.root / "linked.json"
        try:
            link.symlink_to(path)
        except (OSError, NotImplementedError):
            self.skipTest("Symlinks unavailable")
        self.assertEqual(self.cli(["status", str(link)])[0], 2)

    def test_binary_output_is_ascii_with_lf(self):
        sink = io.BytesIO()
        wrapper = io.TextIOWrapper(sink, encoding="utf-8", newline="\r\n")
        try:
            with contextlib.redirect_stdout(wrapper):
                self.assertEqual(workflow.main(["init", "--title", "Revisión", "--accept", "Validar."]), 0)
            wrapper.flush()
            raw = sink.getvalue()
            self.assertNotIn(b"\r\n", raw)
            self.assertEqual(json.loads(raw)["title"], "Revisión")
        finally:
            wrapper.close()


if __name__ == "__main__":
    unittest.main()
