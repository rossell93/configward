"""Paired comparison regressions; all observations are synthetic."""
import contextlib
import copy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import configward_agent_benchmark as comparison
from configward_benchmark import BenchmarkError


class AgentComparisonTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.study = {
            "format": comparison.STUDY_FORMAT,
            "name": "Synthetic paired study",
            "provenance": "Test-only, not a measured agent comparison.",
            "model": "same synthetic model",
            "environment": "same synthetic environment",
            "protocol_sha256": "a" * 64,
            "trials_per_task": 2,
            "tools": [
                {"id": "candidate", "revision": "test revision",
                 "configuration_sha256": "b" * 64},
                {"id": "baseline", "revision": "test revision",
                 "configuration_sha256": "c" * 64},
            ],
            "tasks": [
                {"id": "fix", "fixture_sha256": "d" * 64,
                 "evaluator_sha256": "e" * 64},
                {"id": "refactor", "fixture_sha256": "f" * 64,
                 "evaluator_sha256": "0" * 64},
            ],
        }
        self.observations = comparison.template(self.study)

    def update(self, tool, task, trial, status, *, elapsed=100,
               tokens=None, cost=None):
        row = next(r for r in self.observations["results"]
                   if (r["tool"], r["task"], r["trial"]) == (tool, task, trial))
        row.update(status=status, evidence_sha256="1" * 64, elapsed_ms=elapsed,
                   input_tokens=tokens[0] if tokens is not None else None,
                   output_tokens=tokens[1] if tokens is not None else None,
                   cost_usd_micros=cost)

    def report(self):
        return comparison.compare(self.study, self.observations)

    def write(self, name, value):
        path = self.root / name
        path.write_text(json.dumps(value), encoding="utf-8")
        return str(path)

    def cli(self, args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = comparison.main(args)
        return code, out.getvalue(), err.getvalue()

    def test_template_covers_every_declared_trial_without_inventing_results(self):
        rows = self.observations["results"]
        self.assertEqual(len(rows), 8)
        self.assertEqual(len({(r["tool"], r["task"], r["trial"]) for r in rows}), 8)
        self.assertTrue(all(r["status"] == "not-run" for r in rows))
        self.assertTrue(all(r["evidence_sha256"] is None for r in rows))
        for tool in self.report()["tools"]:
            self.assertEqual(tool["pass_rate_all_scheduled"], 0)
            self.assertIsNone(tool["pass_rate_attempted"])
            self.assertIsNone(tool["resources"]["total_tokens"]["total"])

    def test_pairing_quality_missingness_and_resources(self):
        self.update("candidate", "fix", 1, "passed", elapsed=80, tokens=(100, 50), cost=5)
        self.update("baseline", "fix", 1, "passed", elapsed=120, tokens=(160, 90), cost=10)
        self.update("candidate", "fix", 2, "passed", elapsed=90, tokens=(50, 30))
        self.update("baseline", "fix", 2, "failed", elapsed=130)
        self.update("candidate", "refactor", 1, "timeout", elapsed=300)
        self.update("baseline", "refactor", 1, "passed", elapsed=160, tokens=(0, 0), cost=0)
        self.update("candidate", "refactor", 2, "passed", elapsed=60)
        report = self.report()
        candidate, baseline = report["tools"]
        self.assertEqual(candidate["pass_rate_all_scheduled"], .75)
        self.assertEqual(baseline["pass_rate_all_scheduled"], .5)
        self.assertAlmostEqual(baseline["pass_rate_attempted"], 2 / 3)
        self.assertEqual(baseline["coverage"], .75)
        self.assertEqual(baseline["resources"]["total_tokens"]["measured_trials"], 2)
        self.assertEqual(baseline["resources"]["total_tokens"]["total"], 250)
        pair = report["pairwise"][0]
        self.assertEqual((pair["both_attempted"], pair["unpaired_due_to_not_run"]), (3, 1))
        self.assertEqual((pair["both_passed"], pair["left_only_passed"],
                          pair["right_only_passed"], pair["neither_passed"]), (1, 1, 1, 0))
        both = pair["resources_both_attempted"]
        self.assertEqual(both["elapsed_ms"]["median_left_minus_right"], -40)
        self.assertEqual(both["total_tokens"]["measured_pairs"], 1)
        self.assertEqual(both["total_tokens"]["left_total"], 150)
        self.assertEqual(both["total_tokens"]["right_total"], 250)
        self.assertEqual(pair["resources_both_passed"]["cost_usd_micros"]["median_left_minus_right"], -5)

    def test_task_breakdown_preserves_aggregate_and_separates_results(self):
        self.update("candidate", "fix", 1, "passed", elapsed=80, tokens=(100, 50))
        self.update("baseline", "fix", 1, "failed", elapsed=120, tokens=(150, 100))
        self.update("candidate", "refactor", 1, "timeout", elapsed=300)
        self.update("baseline", "refactor", 1, "passed", elapsed=160, tokens=(0, 0), cost=0)
        report = comparison.compare(self.study, self.observations, by_task=True)
        tasks = report.pop("by_task")
        self.assertEqual(report, self.report())
        self.assertEqual([task["id"] for task in tasks], ["fix", "refactor"])
        self.assertEqual(tasks[0]["evaluator_sha256"], self.study["tasks"][0]["evaluator_sha256"])
        self.assertEqual(tasks[0]["tools"][0]["scheduled_trials"], 2)
        self.assertEqual(tasks[0]["tools"][0]["pass_rate_all_scheduled"], .5)
        self.assertEqual(tasks[0]["pairwise"][0]["left_only_passed"], 1)
        self.assertEqual(tasks[1]["pairwise"][0]["right_only_passed"], 1)
        self.assertEqual(tasks[1]["pairwise"][0]["unpaired_due_to_not_run"], 1)
        self.assertEqual(tasks[0]["pairwise"][0]["resources_both_attempted"]["total_tokens"]["left_total"], 150)
        self.assertIsNone(tasks[1]["pairwise"][0]["resources_both_attempted"]["total_tokens"]["left_total"])
        self.assertEqual(tasks[1]["tools"][1]["resources"]["total_tokens"]["total"], 0)

    def test_task_breakdown_retains_unrun_tasks_and_validates_full_grid(self):
        self.update("candidate", "fix", 1, "passed")
        report = comparison.compare(self.study, self.observations, by_task=True)
        unrun = report["by_task"][1]
        for tool in unrun["tools"]:
            self.assertEqual(tool["status_counts"]["not-run"], 2)
            self.assertIsNone(tool["pass_rate_attempted"])
            self.assertIsNone(tool["resources"]["elapsed_ms"]["total"])
        self.assertEqual(unrun["pairwise"][0]["both_attempted"], 0)
        self.observations["results"].pop()
        with self.assertRaises(BenchmarkError):
            comparison.compare(self.study, self.observations, by_task=True)

    def test_cli_task_breakdown_is_opt_in(self):
        study_path = self.write("study.json", self.study)
        observations_path = self.write("observations.json", self.observations)
        code, out, err = self.cli(["score", study_path, observations_path, "--by-task"])
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(json.loads(out),
                         comparison.compare(self.study, self.observations, by_task=True))
        code, out, err = self.cli(["score", study_path, observations_path])
        self.assertEqual((code, err), (0, ""))
        self.assertNotIn("by_task", json.loads(out))

    def test_zero_is_measured_but_missing_is_not(self):
        self.update("candidate", "fix", 1, "passed", elapsed=0, tokens=(0, 0), cost=0)
        self.update("baseline", "fix", 1, "passed", elapsed=10)
        resource = self.report()["pairwise"][0]["resources_both_passed"]
        self.assertEqual(resource["elapsed_ms"]["left_total"], 0)
        self.assertEqual(resource["total_tokens"]["measured_pairs"], 0)
        self.assertIsNone(resource["total_tokens"]["left_total"])
        self.assertIsNone(resource["cost_usd_micros"]["median_left_minus_right"])

    def test_study_digest_binds_protocol_versions_and_evaluators(self):
        original = comparison.study_digest(self.study)
        for modify in (
            lambda s: s.update(model="different model"),
            lambda s: s.update(protocol_sha256="9" * 64),
            lambda s: s["tools"][0].update(revision="different revision"),
            lambda s: s["tasks"][0].update(evaluator_sha256="8" * 64),
        ):
            changed = copy.deepcopy(self.study)
            modify(changed)
            self.assertNotEqual(comparison.study_digest(changed), original)
            with self.assertRaises(BenchmarkError):
                comparison.compare(changed, self.observations)

    def test_invalid_study_is_rejected(self):
        for modify in (
            lambda s: s.update(trials_per_task=True),
            lambda s: s.update(trials_per_task=6),
            lambda s: s["tools"].append(s["tools"][0]),
            lambda s: s["tasks"].append(s["tasks"][0]),
            lambda s: s["tasks"][0].update(fixture_sha256="../path"),
            lambda s: s["tools"][0].update(revision=""),
        ):
            changed = copy.deepcopy(self.study)
            modify(changed)
            with self.subTest(changed=changed), self.assertRaises(BenchmarkError):
                comparison.validate_study(changed)

    def test_reject_missing_duplicate_unknown_and_inconsistent_observations(self):
        for modify in (
            lambda o: o["results"].pop(),
            lambda o: o["results"].__setitem__(1, o["results"][0]),
            lambda o: o["results"][0].update(tool="unknown"),
            lambda o: o["results"][0].update(trial=True),
            lambda o: o["results"][0].update(status="passed"),
            lambda o: o["results"][0].update(elapsed_ms=0),
            lambda o: o["results"][0].update(status="unknown"),
            lambda o: o.update(study_sha256="7" * 64),
        ):
            changed = copy.deepcopy(self.observations)
            modify(changed)
            with self.assertRaises(BenchmarkError):
                comparison.compare(self.study, changed)

    def test_invalid_attempt_measurements_and_token_pairs(self):
        self.update("candidate", "fix", 1, "failed")
        for field, value in (("elapsed_ms", -1), ("elapsed_ms", False),
                             ("input_tokens", 5), ("cost_usd_micros", 1.5),
                             ("evidence_sha256", None)):
            changed = copy.deepcopy(self.observations)
            changed["results"][0][field] = value
            with self.assertRaises(BenchmarkError):
                comparison.compare(self.study, changed)

    def test_cli_roundtrip_no_execution_or_network_and_no_evidence_contents(self):
        self.update("candidate", "fix", 1, "error", elapsed=20)
        study_path = self.write("study.json", self.study)
        observations_path = self.write("observations.json", self.observations)
        original = Path(observations_path).read_bytes()
        with patch("subprocess.Popen", side_effect=AssertionError("Process launched")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("Network requested")):
            code, out, err = self.cli(["score", study_path, observations_path])
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(json.loads(out)["format"], comparison.REPORT_FORMAT)
        self.assertNotIn("1" * 64, out)
        self.assertEqual(Path(observations_path).read_bytes(), original)
        code, out, err = self.cli(["template", study_path])
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(json.loads(out), comparison.template(self.study))

    def test_ambiguous_json_rejected(self):
        path = self.root / "bad.json"
        path.write_text('{"format":1,"format":2}', encoding="utf-8")
        code, out, _ = self.cli(["digest", str(path)])
        self.assertEqual((code, out), (2, ""))


if __name__ == "__main__":
    unittest.main()
