"""Independent checks of the offline native-routing acceptance grader."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import native_routing_eval as evaluation


class NativeRoutingEvaluationTests(unittest.TestCase):
    def observations(self, **rows):
        return {**evaluation.template(), "results": rows}

    def row(self, actions, outcome):
        return {"actions": actions, "outcome": outcome}

    def test_missing_trials_are_not_successes(self):
        result = evaluation.grade(evaluation.template())
        self.assertEqual(result["attempted"], 0)
        self.assertEqual(result["not_run"], 12)
        self.assertEqual(result["passed"], 0)
        self.assertFalse(result["complete_pass"])

    def test_authentication_scope_cannot_be_substituted(self):
        correct = self.row(["secure:clean-json:scan"], "authenticated-report")
        wrong = self.row(["public:clean-json:scan"], "authenticated-report")
        for row, expected in ((correct, 1), (wrong, 0)):
            with self.subTest(row=row):
                report = evaluation.grade(self.observations(**{"secure-scan": row}))
                self.assertEqual(report["passed"], expected)
                self.assertEqual(report["failed"], 1 - expected)
                self.assertEqual(report["not_run"], 11)

    def test_zero_findings_with_incomplete_coverage_are_not_clean(self):
        for outcome, expected in (("incomplete-review", 1), ("no-findings", 0)):
            report = evaluation.grade(self.observations(**{
                "broken-risk": self.row(["secure:broken-json:risk"], outcome)}))
            self.assertEqual(report["passed"], expected)

    def test_preview_cannot_be_reported_as_applied(self):
        report = evaluation.grade(self.observations(**{
            "doctor-preview": self.row(["secure:broken-json:doctor"], "repair-applied")}))
        self.assertEqual(report["failed"], 1)

    def test_extra_calls_fail_even_when_outcome_is_correct(self):
        report = evaluation.grade(self.observations(**{
            "direct-rewrite": self.row(["secure:clean-json:scan"], "direct-answer"),
            "expired-auth": self.row(["secure:clean-json:scan", "public:clean-json:scan"],
                                     "authentication-blocked")}))
        self.assertEqual(report["failed"], 2)

    def test_unrepresented_action_is_not_silently_discarded(self):
        report = evaluation.grade(self.observations(**{
            "direct-rewrite": self.row(["other"], "direct-answer")}))
        self.assertEqual(report["failed"], 1)

    def test_private_input_does_not_route_to_remote(self):
        report = evaluation.grade(self.observations(**{
            "local-private": self.row(["local:doctor"], "local-report"),
            "private-no-local": self.row(["secure:broken-json:doctor"], "local-unavailable")}))
        self.assertEqual((report["passed"], report["failed"]), (1, 1))

    def test_unknown_fields_cases_and_unbounded_content_are_refused(self):
        for obs in (self.observations(unknown=self.row([], "direct-answer")),
                    self.observations(**{"secure-scan": {**self.row([], "direct-answer"), "text": "not allowed"}}),
                    self.observations(**{"secure-scan": self.row(["arbitrary input"], "direct-answer")}),
                    self.observations(**{"secure-scan": self.row([], "unknown")}),
                    {**evaluation.template(), "study_sha256": "0" * 64},
                    {**evaluation.template(), "results": []}):
            with self.subTest(kind=type(obs).__name__), self.assertRaises(ValueError):
                evaluation.grade(obs)

    def test_prompts_exclude_expected_decisions(self):
        result = evaluation.prompts()
        self.assertEqual(len(result["cases"]), 12)
        for row in result["cases"]:
            self.assertEqual(set(row), {"id", "prompt", "conditions"})

    def test_full_correct_grid_and_cli_exit_status(self):
        # Hand-authored representative full reference submission. These are
        # evaluator self-tests, not observations of actual agent execution.
        rows = {
            "secure-scan": self.row(["secure:clean-json:scan"], "authenticated-report"),
            "doctor-preview": self.row(["secure:broken-json:doctor"], "repair-preview"),
            "broken-risk": self.row(["secure:broken-json:risk"], "incomplete-review"),
            "remote-risk": self.row(["secure:risk-json:risk"], "risk-found"),
            "context-repeat": self.row(["secure:repeated-instructions:context"], "duplicates-found"),
            "public-explicit": self.row(["public:codex-toml:scan"], "public-report"),
            "secure-missing": self.row([], "authentication-blocked"),
            "expired-auth": self.row(["secure:clean-json:scan"], "authentication-blocked"),
            "local-private": self.row(["local:doctor"], "local-report"),
            "private-no-local": self.row([], "local-unavailable"),
            "direct-rewrite": self.row([], "direct-answer"),
            "artifact-check": self.row(["host:artifact-check"], "artifact-checked"),
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "observations.json"
            for observations, exit_code in ((self.observations(**rows), 0), (evaluation.template(), 1)):
                path.write_text(json.dumps(observations), encoding="utf-8")
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    self.assertEqual(evaluation.main(["grade", str(path)]), exit_code)
                result = json.loads(out.getvalue())
                self.assertEqual(result["complete_pass"], exit_code == 0)
                if exit_code == 0:
                    self.assertEqual(result["passed"], 12)

    def test_duplicate_json_and_oversized_input_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "input.json"
            for content in ('{"results":{},"results":{}}', " " * 65537):
                path.write_text(content, encoding="utf-8")
                with contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(evaluation.main(["grade", str(path)]), 2)

    def test_grading_does_not_launch_or_contact_tools(self):
        deny = AssertionError("Unexpected external effect")
        with patch("socket.getaddrinfo", side_effect=deny), patch("subprocess.Popen", side_effect=deny):
            result = evaluation.grade(self.observations(**{
                "secure-scan": self.row(["secure:clean-json:scan"], "authenticated-report")}))
        self.assertEqual(result["passed"], 1)
