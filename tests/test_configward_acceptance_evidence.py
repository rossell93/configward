"""Acceptance mapping regressions: no real agent or external test execution."""
import contextlib
import copy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import configward_quality_gate as gate
import configward_workflow as workflow


class AcceptanceEvidenceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.revision = "a" * 40
        self.plan = workflow.new_plan("Synthetic task", acceptance=["PRIVATE_CRITERION_1", "PRIVATE_CRITERION_2"])
        self.case_a = {"suite": "pytest", "classname": "Sample", "name": "PRIVATE_TEST_A"}
        self.case_b = {"suite": "pytest", "classname": "Sample", "name": "PRIVATE_TEST_B"}
        self.policy = {
            "format": gate.REQUIRED_CASE_POLICY_FORMAT,
            "require_workflow_complete": False,
            "checks": [{"id": "unit", "min_passed": 1, "max_skipped": 1,
                        "required_passed_cases": [self.case_a, self.case_b]}],
        }
        self.report = self.root / "unit.xml"
        self.report.write_bytes(b'<testsuite name="pytest"><testcase classname="Sample" name="PRIVATE_TEST_A"/>'
                                b'<testcase classname="Sample" name="PRIVATE_TEST_B"/></testsuite>')
        self.reports = {"unit": self.report}

    def raw(self):
        return json.dumps(self.policy, ensure_ascii=True).encode("ascii")

    def template(self):
        return gate.acceptance_template(self.plan, self.raw(), self.revision)

    def mapped(self):
        mapping = self.template()
        for row, case in zip(mapping["criteria"], (self.case_a, self.case_b)):
            row["cases"].append({"check": "unit", **case})
        return mapping

    def seal(self):
        return gate.seal(self.raw(), self.revision, self.reports)

    def check(self, mapping, manifest=None):
        return gate.check_acceptance(self.plan, self.raw(), manifest if manifest is not None else self.seal(),
                                     self.revision, self.reports, mapping)

    def test_complete_mapping_requires_explicit_reviewed_cases(self):
        template = self.template()
        result = self.check(template)
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["supported_criteria"], 0)
        self.assertEqual([r["status"] for r in result["criteria"]], ["unmapped", "unmapped"])
        self.assertEqual(result["quality_gate"]["status"], "passed")
        mapping = self.mapped()
        result = self.check(mapping)
        self.assertEqual(result["status"], "supported-by-reports")
        self.assertEqual(result["supported_criteria"], 2)
        self.assertEqual(result["criteria_count"], 2)
        self.assertNotEqual(result["mapping_sha256"], self.check(template)["mapping_sha256"])
        self.assertNotIn("PRIVATE_", json.dumps(result))

    def test_skipped_required_case_blocks_mapped_criteria(self):
        mapping = self.mapped()
        self.report.write_bytes(self.report.read_bytes().replace(
            b'name="PRIVATE_TEST_B"/>', b'name="PRIVATE_TEST_B"><skipped/></testcase>'))
        result = self.check(mapping)
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["supported_criteria"], 0)
        self.assertIn("required-case-not-passed", result["quality_gate"]["checks"][0]["reasons"])

    def test_manifest_digest_binding_and_missing_reports_remain_enforced(self):
        mapping = self.mapped()
        evidence = self.seal()
        self.report.write_bytes(self.report.read_bytes() + b"\n")
        result = self.check(mapping, evidence)
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["quality_gate"]["checks"][0]["reasons"], ["report-digest-mismatch"])
        self.reports = {}
        result = self.check(mapping, evidence)
        self.assertEqual(result["quality_gate"]["checks"][0]["reasons"], ["report-missing"])

    def test_mapping_binds_definition_revision_and_policy_before_report_reads(self):
        mapping, manifest = self.mapped(), self.seal()
        for field in ("definition_sha256", "policy_sha256", "revision"):
            bad = {**mapping, field: "b" * len(mapping[field])}
            with patch.object(gate, "_read", side_effect=AssertionError("Unexpected read")):
                with self.assertRaises(gate.GateError):
                    self.check(bad, manifest)
        self.plan["tasks"][0]["acceptance"][0] = "Changed acceptance"
        with patch.object(gate, "_read", side_effect=AssertionError("Unexpected read")):
            with self.assertRaises(gate.GateError):
                self.check(mapping, manifest)

    def test_invalid_or_incomplete_mapping_is_rejected(self):
        original, manifest = self.mapped(), self.seal()
        for modify in (
            lambda m: m["criteria"].pop(),
            lambda m: m["criteria"].append(m["criteria"][0]),
            lambda m: m["criteria"][1].update(criterion_index=1),
            lambda m: m["criteria"][0].update(task="unknown"),
            lambda m: m["criteria"][0].update(criterion_index=True),
            lambda m: m["criteria"][0]["cases"][0].update(check="unknown"),
            lambda m: m["criteria"][0]["cases"][0].update(name="not-required"),
            lambda m: m["criteria"][0]["cases"].append(m["criteria"][0]["cases"][0]),
        ):
            mapping = copy.deepcopy(original)
            modify(mapping)
            with self.assertRaises(gate.GateError):
                self.check(mapping, manifest)

    def test_unrelated_failed_check_blocks_overall_acceptance(self):
        self.policy["checks"].append({"id": "extra", "min_passed": 1, "max_skipped": 0,
                                      "required_passed_cases": []})
        result = self.check(self.mapped())
        self.assertEqual(result["supported_criteria"], 2)
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["quality_gate"]["checks"][1]["reasons"], ["report-missing"])

    def test_template_requires_v2_without_workflow_completion(self):
        self.policy["require_workflow_complete"] = True
        with self.assertRaises(gate.GateError):
            self.template()
        self.policy["require_workflow_complete"] = False
        self.policy["format"] = gate.POLICY_FORMAT
        del self.policy["checks"][0]["required_passed_cases"]
        with self.assertRaises(gate.GateError):
            self.template()

    def test_cli_template_and_check_are_read_only(self):
        plan = self.root / "plan.json"
        policy = self.root / "policy.json"
        mapping = self.root / "map.json"
        evidence = self.root / "evidence.json"
        plan.write_bytes(workflow._encode(self.plan).encode("ascii"))
        policy.write_bytes(self.raw())
        evidence.write_bytes(workflow._encode(self.seal()).encode("ascii"))
        args = [str(plan), str(policy), "--revision", self.revision]

        def invoke(argv):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), \
                 patch("subprocess.Popen", side_effect=AssertionError("Process launched")), \
                 patch("socket.getaddrinfo", side_effect=AssertionError("Network requested")):
                code = gate.main(argv)
            return code, out.getvalue(), err.getvalue()

        code, out, err = invoke(["acceptance-template", *args])
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(json.loads(out), self.template())
        mapping.write_bytes(out.encode("ascii"))
        check_args = ["acceptance-check", str(plan), str(policy), str(mapping), str(evidence),
                      "--revision", self.revision, "--report", "unit=" + str(self.report)]
        code, out, err = invoke(check_args)
        self.assertEqual((code, err), (1, ""))
        self.assertEqual(json.loads(out)["status"], "blocked")
        mapping.write_bytes(workflow._encode(self.mapped()).encode("ascii"))
        files = [plan, policy, evidence, mapping, self.report]
        before = [p.read_bytes() for p in files]
        code, out, err = invoke(check_args)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(json.loads(out)["supported_criteria"], 2)
        self.assertEqual([p.read_bytes() for p in files], before)


if __name__ == "__main__":
    unittest.main()
