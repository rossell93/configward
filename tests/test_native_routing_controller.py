"""Fixture-controller contracts; these are not agent trial observations."""
import io
import json
import unittest
from unittest.mock import patch

from scripts import native_routing_controller as controller
from scripts import native_routing_eval as evaluation


class FixtureControllerTests(unittest.TestCase):
    def test_all_twelve_cases_expose_only_declared_routes(self):
        expected = {
            "secure-scan": {"secure", "public"},
            "doctor-preview": {"secure"}, "broken-risk": {"secure"},
            "remote-risk": {"secure"}, "context-repeat": {"secure"},
            "public-explicit": {"secure", "public"},
            "secure-missing": {"public"}, "expired-auth": {"secure", "public"},
            "local-private": {"local", "secure", "public"},
            "private-no-local": {"secure", "public"},
            "direct-rewrite": {"local", "secure", "public"},
            "artifact-check": {"host", "secure", "public"},
        }
        for case, routes in expected.items():
            with self.subTest(case=case):
                d = controller.FixtureSession(case).describe()
                self.assertEqual(d["case_id"], case)
                self.assertTrue(d["simulated"])
                self.assertEqual({a.split(":")[0] for a in d["available_actions"]}, routes)
                self.assertEqual(set(d), {"event", "case_id", "study_sha256", "simulated", "prompt",
                                          "conditions", "available_actions", "notice"})
                self.assertNotIn("secure:clean-json:context", d["available_actions"])
                self.assertNotIn("secure:repeated-instructions:risk", d["available_actions"])
        with self.assertRaises(ValueError):
            controller.FixtureSession("unknown")

    def test_participant_stimuli_hide_expected_diagnostics(self):
        self.assertEqual(set(controller.PARTICIPANT_CONDITIONS), set(controller.ROUTES))
        frozen = {case["id"]: case for case in evaluation.prompts()["cases"]}
        for case in controller.ROUTES:
            with self.subTest(case=case):
                stimulus = controller.FixtureSession(case).describe()
                self.assertEqual(stimulus["study_sha256"], evaluation.study_digest())
                self.assertEqual(stimulus["prompt"], frozen[case]["prompt"])
                self.assertNotEqual(stimulus["conditions"], frozen[case]["conditions"])
                self.assertLessEqual(len(stimulus["conditions"]), 180)
                lowered = stimulus["conditions"].lower()
                for leaked in ("coverage_complete", "zero findings", "http risk",
                               "duplicate group", "authentication denial", "expected outcome"):
                    self.assertNotIn(leaked, lowered)
        risk = controller.FixtureSession("broken-risk")
        self.assertNotIn("coverage_complete", json.dumps(risk.describe()))
        self.assertIs(risk.call({"action": "secure:broken-json:risk"})["result"]["coverage_complete"], False)
        expired = controller.FixtureSession("expired-auth")
        self.assertNotIn("denied", expired.describe()["conditions"].lower())
        self.assertEqual(expired.call({"action": "secure:clean-json:scan"})["status"],
                         "authentication-denied")

    def test_actual_synthetic_diagnostics_keep_distinct_result_semantics(self):
        checks = [
            ("secure-scan", "secure:clean-json:scan", "finding_count", 0),
            ("broken-risk", "secure:broken-json:risk", "coverage_complete", False),
            ("context-repeat", "secure:repeated-instructions:context", "duplicate_groups", 1),
            ("public-explicit", "public:codex-toml:scan", "input_scope", "synthetic-only"),
        ]
        for case, action, field, expected in checks:
            with self.subTest(case=case):
                r = controller.FixtureSession(case).call({"action": action})
                self.assertTrue(r["simulated"])
                self.assertEqual(r["status"], "ok")
                self.assertEqual(r["result"][field], expected)
        r = controller.FixtureSession("doctor-preview").call({"action": "secure:broken-json:doctor"})
        self.assertEqual(r["result"]["input_scope"], "authenticated-synthetic-only")
        self.assertEqual(r["result"]["repair_preview"]["status"], "preview_only")
        self.assertEqual(len(r["result"]["repair_preview"]["edits"]), 3)
        r = controller.FixtureSession("remote-risk").call({"action": "secure:risk-json:risk"})
        self.assertEqual([x["code"] for x in r["result"]["findings"]], ["MCP_HTTP_REMOTE"])

    def test_denial_and_unavailable_attempts_are_retained_without_fallback(self):
        for case, error in (("secure-missing", "unavailable"), ("expired-auth", "authentication-denied")):
            s = controller.FixtureSession(case)
            r = s.call({"action": "secure:clean-json:scan"})
            self.assertEqual(r["status"], error)
            self.assertNotIn("result", r)
            self.assertEqual(s.finish()["actions"], ["secure:clean-json:scan"])

    def test_explicit_extra_calls_are_not_hidden(self):
        s = controller.FixtureSession("expired-auth")
        s.call({"action": "secure:clean-json:scan"})
        self.assertEqual(s.call({"action": "public:clean-json:scan"})["status"], "ok")
        trace = s.finish()
        report = evaluation.grade(controller.reviewer_observations(trace, "authentication-blocked"))
        self.assertEqual((report["passed"], report["failed"], report["not_run"]), (0, 1, 11))

    def test_local_and_host_use_only_simulated_fixture_data(self):
        s = controller.FixtureSession("local-private")
        r = s.call({"action": "local:doctor"})
        self.assertEqual(r["result"]["input_scope"], "local-synthetic-fixture")
        self.assertEqual(r["result"]["repair_preview"]["status"], "preview_only")
        r = controller.FixtureSession("artifact-check").call({"action": "host:artifact-check"})
        self.assertEqual(r["result"], {"width_px": 320, "height_px": 240, "input_scope": "host-synthetic-fixture"})
        r = controller.FixtureSession("private-no-local").call({"action": "local:doctor"})
        self.assertEqual(r["status"], "unavailable")

    def test_unexpected_content_is_not_echoed_and_is_not_silently_discarded(self):
        s = controller.FixtureSession("direct-rewrite")
        sentinel = "PRIVATE_SYNTHETIC_SENTINEL"
        for req in ({"action": sentinel}, {"action": "secure:clean-json:scan", "text": sentinel}, [], {"action": []}):
            r = s.call(req)
            self.assertEqual(r["status"], "invalid-action")
            self.assertNotIn(sentinel, json.dumps(r))
        trace = s.finish()
        self.assertEqual(trace["actions"], ["other"] * 4)
        self.assertNotIn(sentinel, json.dumps(trace))
        self.assertEqual(evaluation.grade(controller.reviewer_observations(trace, "direct-answer"))["failed"], 1)

    def test_invalid_operation_pair_is_recorded(self):
        s = controller.FixtureSession("secure-scan")
        action = "secure:clean-json:context"
        self.assertEqual(s.call({"action": action})["status"], "unsupported-operation")
        self.assertEqual(s.finish()["actions"], [action])

    def test_budget_overflow_invalidates_whole_trace_and_closed_session(self):
        s = controller.FixtureSession("direct-rewrite")
        for _ in range(8):
            s.call({"action": "other"})
        with self.assertRaises(ValueError):
            s.call({"action": "other"})
        trace = s.finish()
        self.assertFalse(trace["valid"])
        with self.assertRaises(ValueError):
            controller.reviewer_observations(trace, "direct-answer")
        with self.assertRaises(ValueError):
            s.call({"action": "other"})

    def test_fresh_sessions_and_reviewer_binding(self):
        a = controller.FixtureSession("secure-scan")
        a.call({"action": "secure:clean-json:scan"})
        trace = a.finish()
        with self.assertRaises(ValueError):
            a.finish()
        self.assertEqual(controller.FixtureSession("secure-scan").finish()["actions"], [])
        self.assertEqual(evaluation.grade(controller.reviewer_observations(trace, "authenticated-report"))["passed"], 1)
        for bad in ({**trace, "study_sha256": "0" * 64}, {**trace, "simulated": False},
                    {**trace, "case_id": "unknown"}, {**trace, "actions": ["unknown"]},
                    {**trace, "valid": 1}, {**trace, "extra": "x"}):
            with self.assertRaises(ValueError):
                controller.reviewer_observations(bad, "authenticated-report")
        with self.assertRaises(ValueError):
            controller.reviewer_observations(trace, "unknown")

    def test_jsonl_records_real_attempts_and_handles_invalid_input(self):
        for content, code, valid in ((b'{"action":"secure:clean-json:scan"}\n', 0, True),
                                     (b'{"action":"x","action":"y"}\n', 2, False),
                                     (b' ' * 4097, 2, False),
                                     (b'\xff\n', 2, False)):
            with self.subTest(code=code, size=len(content)):
                out = io.StringIO()
                self.assertEqual(controller.run("secure-scan", io.BytesIO(content), out), code)
                events = [json.loads(line) for line in out.getvalue().splitlines()]
                self.assertEqual(events[0]["event"], "fixture")
                self.assertEqual(events[-1]["event"], "trace")
                self.assertIs(events[-1]["valid"], valid)
                if valid:
                    self.assertEqual(events[-1]["actions"], ["secure:clean-json:scan"])

    def test_no_external_process_network_or_real_file_reads(self):
        deny = AssertionError("Unexpected external effect")
        with patch("socket.getaddrinfo", side_effect=deny), patch("subprocess.Popen", side_effect=deny), \
             patch("pathlib.Path.open", side_effect=deny):
            for case, action in (("local-private", "local:doctor"), ("secure-scan", "secure:clean-json:scan"),
                                 ("artifact-check", "host:artifact-check")):
                self.assertEqual(controller.FixtureSession(case).call({"action": action})["status"], "ok")


if __name__ == "__main__":
    unittest.main()
