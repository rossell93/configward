"""Quality gate regression tests with synthetic JUnit and local artifacts."""
import contextlib
import copy
import hashlib
import io
import json
import os
import stat
from types import SimpleNamespace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import configward_quality_gate as gate
import configward_workflow as workflow


PASS = b'<testsuite tests="2" failures="0" errors="0" skipped="0"><testcase name="a"/><testcase name="b"/></testsuite>'
FAIL = b'<testsuite tests="3" failures="1" errors="1" skipped="1"><testcase name="a"><failure>PRIVATE_FAILURE</failure></testcase><testcase name="b"><error>PRIVATE_ERROR</error></testcase><testcase name="c"><skipped/></testcase></testsuite>'


class QualityGateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.revision = "a" * 40
        self.policy = {"format": gate.POLICY_FORMAT, "require_workflow_complete": False,
                       "checks": [{"id": "unit", "min_passed": 2, "max_skipped": 0}]}
        self.report = self.write("unit.xml", PASS)
        self.paths = {"unit": self.report}

    def write(self, name, raw):
        path = self.root / name
        path.write_bytes(raw)
        return path

    def raw(self):
        return json.dumps(self.policy, ensure_ascii=True).encode("ascii")

    def seal(self, **kwargs):
        return gate.seal(self.raw(), self.revision, self.paths, **kwargs)

    def check(self, manifest=None, **kwargs):
        return gate.check(self.raw(), manifest if manifest is not None else self.seal(),
                          self.revision, self.paths, **kwargs)

    def cli(self, args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = gate.main(args)
        return code, out.getvalue(), err.getvalue()

    def test_required_input_binding_blocks_same_revision_with_changed_bytes(self):
        self.policy["format"] = "configward-quality-policy-v3"
        self.policy["required_inputs"] = ["config"]
        self.policy["checks"][0]["required_passed_cases"] = []
        cfg = self.write("private-path.json", b'{"command":"demo"}')
        policy_path = self.write("policy.json", self.raw())
        args = [str(policy_path), "--revision", self.revision,
                "--report", "unit=" + str(self.report), "--input", "config=" + str(cfg)]
        try:
            code, output, error = self.cli(["seal", *args])
        except SystemExit as exc:
            self.fail(f"Input-bound policy not supported: exit {exc.code}")
        self.assertEqual(code, 0, error)
        evidence = self.write("evidence.json", output.encode())
        check_args = ["check", str(policy_path), str(evidence), *args[1:]]
        code, output, error = self.cli(check_args)
        self.assertEqual(code, 0, error)
        self.assertEqual(json.loads(output)["status"], "passed")
        cfg.write_bytes(b'{"command":"SYNTHETIC_PRIVATE_INPUT_MARKER"}')
        code, output, error = self.cli(check_args)
        self.assertEqual(code, 1, error)
        result = json.loads(output)
        self.assertEqual(result["status"], "blocked")
        self.assertIn("input-digest-mismatch", result["reasons"])
        self.assertNotIn("private-path.json", output)
        self.assertNotIn("SYNTHETIC_PRIVATE_INPUT_MARKER", output)

    def _input_policy(self):
        self.policy["format"] = "configward-quality-policy-v3"
        self.policy["required_inputs"] = ["config", "lock"]
        self.policy["checks"][0]["required_passed_cases"] = []
        return {"config": self.write("secret-config.json", b"synthetic-private"),
                "lock": self.write("lock.json", b"lock")}

    def test_input_policy_requires_all_bindings_and_rejects_unknown_ids(self):
        paths = self._input_policy()
        with self.assertRaises(gate.GateError):
            self.seal(inputs={"config": paths["config"]})
        with self.assertRaises(gate.GateError):
            self.seal(inputs={**paths, "unexpected": self.report})
        evidence = self.seal(inputs=paths)
        self.assertEqual(evidence["format"], "configward-quality-evidence-v2")
        self.assertEqual(self.check(evidence, inputs=paths)["status"], "passed")
        self.assertEqual(self.check(evidence, inputs={"config": paths["config"]})["reasons"], ["input-missing"])
        self.assertEqual(self.check(evidence)["status"], "blocked")
        for malformed in ([], [evidence["inputs"][0]] * 2):
            altered = dict(evidence, inputs=malformed)
            with self.assertRaises(gate.GateError):
                self.check(altered, inputs=paths)
        with self.assertRaises(gate.GateError):
            self.check(dict(evidence, format=gate.EVIDENCE_FORMAT), inputs=paths)

    def test_input_policy_refuses_unsafe_or_oversized_inputs(self):
        paths = self._input_policy()
        evidence = self.seal(inputs=paths)
        paths["config"].write_bytes(b"x" * (gate.MAX_INPUT_BYTES + 1))
        result = self.check(evidence, inputs=paths)
        self.assertEqual(result["reasons"], ["input-invalid"])
        self.assertNotIn("secret-config.json", json.dumps(result))
        with self.assertRaises(gate.GateError):
            self.seal(inputs=paths)
        paths["config"].unlink()
        self.assertEqual(self.check(evidence, inputs=paths)["reasons"], ["input-invalid"])
        paths["config"].mkdir()
        self.assertEqual(self.check(evidence, inputs=paths)["reasons"], ["input-invalid"])

    def test_legacy_policy_cannot_silently_ignore_selected_inputs(self):
        with self.assertRaises(gate.GateError):
            self.seal(inputs={"config": self.report})
        evidence = self.seal()
        self.assertNotIn("inputs", evidence)
        with self.assertRaises(gate.GateError):
            self.check(evidence, inputs={"config": self.report})

    def test_input_binding_diagnosis_is_fail_closed(self):
        paths = self._input_policy()
        evidence = self.seal(inputs=paths)
        paths["config"].write_bytes(b"different-value")
        result = gate.diagnose(self.raw(), evidence, self.revision, self.paths, inputs=paths)
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["actions"][0]["reason"], "input-digest-mismatch")
        self.assertEqual(result["quality_gate"]["checks"][0]["counts"], None)
        self.assertNotIn("different-value", json.dumps(result))

    def test_junit_recounts_all_supported_outcomes(self):
        raw = b'''<testsuites tests="4" failures="1" errors="1" skipped="1">
          <testsuite name="first" tests="2" failures="1">
            <testcase name="a" classname="example" time="0.1"/>
            <testcase name="b"><failure>failure text</failure></testcase>
          </testsuite>
          <testsuite name="second" tests="2" errors="1" skipped="1">
            <properties><property name="key" value="value"/></properties>
            <testcase name="a"><error/></testcase>
            <testcase name="b"><skipped/></testcase>
            <system-out>output</system-out>
          </testsuite>
        </testsuites>'''
        self.assertEqual(gate.junit_counts(raw),
                         {"tests": 4, "passed": 1, "failures": 1, "errors": 1, "skipped": 1})
        self.assertEqual(gate.junit_counts(PASS)["passed"], 2)

    def test_junit_rejects_ambiguous_or_malformed_outcomes(self):
        for raw in (
            b'<testsuite tests="2"><testcase name="a"/></testsuite>',
            b'<testsuite failures="0"><testcase name="a"><failure/></testcase></testsuite>',
            b'<testsuite><testcase name="a"/><testcase name="a"/></testsuite>',
            b'<testsuite><testcase name=""/></testsuite>',
            b'<testsuite><testcase name="a"><failure/><skipped/></testcase></testsuite>',
            b'<testsuite><testcase name="a"><rerunFailure/></testcase></testsuite>',
            b'<testsuite><testcase name="a" status="notrun"/></testsuite>',
            b'<testsuite><testcase name="a"><system-out><failure/></system-out></testcase></testsuite>',
            b'<testsuite><testcase name="a"><failure><skipped/></failure></testcase></testsuite>',
            b'<testsuite><testsuite><testcase name="a"/></testsuite></testsuite>',
            b'<testsuite disabled="1"><testcase name="a"/></testsuite>',
            b'<!DOCTYPE testsuite [<!ENTITY x "x">]><testsuite><testcase name="&x;"/></testsuite>',
            b'<testsuites/>', b'<other/>', b'<testsuite>', b'\xff',
        ):
            # pytest 9 may count successful unittest subtests without emitting
            # a separate JUnit testcase. Preserve each assertion without relying
            # on ambiguous aggregate counts in the integration report.
            with self.assertRaises(gate.GateError, msg=repr(raw[:80])):
                gate.junit_counts(raw)

    def _assert_sealed_literal_log_equivalence(self, tag):
        text = '<!DOCTYPE html>\n<!ENTITY example "PRIVATE_LOG_MARKER">\n&example;'
        escaped = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        attributes = 'tests="2" failures="0" errors="0" skipped="0"'
        # Avoid unittest subTest: successful subtests can inflate pytest 9's
        # JUnit aggregate counters without adding separate testcase elements.
        for placement in ("testcase", "testsuite", "testsuites"):
            results = []
            for content in (escaped, "<![CDATA[" + text + "]]>"):
                log = "<" + tag + ">" + content + "</" + tag + ">"
                case = ('<testcase name="a">' + (log if placement == "testcase" else "")
                        + '</testcase><testcase name="b"/>')
                suite = ("<testsuite " + attributes + ">" + case
                         + (log if placement == "testsuite" else "") + "</testsuite>")
                raw = (("<testsuites " + attributes + ">" + suite + log + "</testsuites>")
                       if placement == "testsuites" else suite).encode("utf-8")
                self.assertEqual(ET.fromstring(raw).find(".//" + tag).text, text)
                self.report.write_bytes(raw)
                evidence = self.seal()
                self.assertEqual(evidence["reports"][0]["sha256"], hashlib.sha256(raw).hexdigest())
                results.append(self.check(evidence))
            self.assertEqual(results[0]["status"], "passed", placement)
            self.assertEqual(results[0]["checks"][0]["counts"],
                             {"tests": 2, "passed": 2, "failures": 0, "errors": 0, "skipped": 0})
            self.assertEqual(results[1], results[0], placement)
            self.assertNotIn("PRIVATE_LOG_MARKER", json.dumps(results))

    def test_sealed_cdata_stdout_and_stderr_match_equivalent_escaped_logs(self):
        for tag in ("system-out", "system-err"):
            self._assert_sealed_literal_log_equivalence(tag)

    def test_sealed_declaration_text_in_comments_does_not_change_results(self):
        expected = self.check()
        comment = b'<!-- <!DOCTYPE testsuite [<!ENTITY example "PRIVATE_COMMENT_MARKER">]> -->'
        raw = comment + b"\n" + PASS.replace(b'<testcase name="a"/>',
                                              b'<testcase name="a"/>' + comment)
        self.report.write_bytes(raw)
        result = self.check(self.seal())
        self.assertEqual(expected["status"], "passed")
        self.assertEqual(result, expected)
        self.assertNotIn("PRIVATE_COMMENT_MARKER", json.dumps(result))

    def test_sealed_failure_cdata_stays_a_test_failure_not_an_invalid_report(self):
        self.policy["checks"][0]["min_passed"] = 1
        text = '<!DOCTYPE html>\n<!ENTITY example "PRIVATE_FAILURE_MARKER">'
        escaped = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        results = []
        for content in (escaped, "<![CDATA[" + text + "]]>"):
            raw = ('<testsuite tests="2" failures="1" errors="0" skipped="0">'
                   '<testcase name="a"><failure>' + content + '</failure></testcase>'
                   '<testcase name="b"/></testsuite>').encode("utf-8")
            self.report.write_bytes(raw)
            results.append(self.check(self.seal()))
        self.assertEqual(results[0]["status"], "blocked")
        self.assertEqual(results[0]["checks"][0]["reasons"], ["test-failure-or-error"])
        self.assertEqual(results[0]["checks"][0]["counts"],
                         {"tests": 2, "passed": 1, "failures": 1, "errors": 0, "skipped": 0})
        self.assertEqual(results[1], results[0])
        self.assertNotIn("PRIVATE_FAILURE_MARKER", json.dumps(results))

    def test_sealed_real_internal_and_external_dtds_remain_invalid(self):
        marker = b"PRIVATE_ENTITY_EXPANSION_MARKER"
        internal = (b'<!DOCTYPE testsuite [<!ENTITY expanded "' + marker + b'">]>'
                    + PASS.replace(b'name="a"', b'name="&expanded;"'))
        reports = (
            b'<!DOCTYPE testsuite>' + PASS,
            internal,
            internal.decode("ascii").encode("utf-16-le"),
            internal.decode("ascii").encode("utf-16-be"),
            b'<!DOCTYPE testsuite SYSTEM "https://example.invalid/configward.dtd">' + PASS,
            b'<!DOCTYPE testsuite PUBLIC "ConfigWard synthetic DTD" '
            b'"https://example.invalid/configward.dtd">' + PASS,
            b'<!DOCTYPE testsuite [<!ENTITY external SYSTEM '
            b'"https://example.invalid/configward.txt">]>'
            + PASS.replace(b'<testcase name="a"/>',
                           b'<testcase name="a"><system-out>&external;</system-out></testcase>'),
        )
        with patch("socket.getaddrinfo", side_effect=AssertionError("DNS requested")), \
             patch("socket.socket", side_effect=AssertionError("Network requested")):
            for raw in reports:
                self.report.write_bytes(raw)
                evidence = self.seal()
                self.assertEqual(evidence["reports"][0]["sha256"], hashlib.sha256(raw).hexdigest())
                result = self.check(evidence)
                self.assertEqual(result["status"], "blocked")
                self.assertEqual(result["checks"][0]["reasons"], ["report-invalid"])
                self.assertIsNone(result["checks"][0]["counts"])
                self.assertNotIn(marker.decode("ascii"), json.dumps(result))

    def test_empty_suite_cannot_pass_minimum_threshold(self):
        self.report.write_bytes(b'<testsuite tests="0"/>')
        row = self.check()["checks"][0]
        self.assertEqual(row["status"], "blocked")
        self.assertEqual(row["reasons"], ["insufficient-passed"])
        self.assertEqual(row["counts"]["tests"], 0)

    def test_policy_requires_unique_checks_and_positive_test_minimum(self):
        for modify in (
            lambda p: p.update(require_workflow_complete=1),
            lambda p: p.update(checks=[]),
            lambda p: p["checks"].append(p["checks"][0]),
            lambda p: p["checks"][0].update(min_passed=0),
            lambda p: p["checks"][0].update(max_skipped=True),
            lambda p: p["checks"][0].update(id="../outside"),
        ):
            candidate = copy.deepcopy(self.policy)
            modify(candidate)
            with self.assertRaises(gate.GateError):
                gate.validate_policy(candidate)

    def test_seal_and_check_pass_and_bind_exact_bytes(self):
        manifest = self.seal()
        self.assertEqual(manifest["policy_sha256"], hashlib.sha256(self.raw()).hexdigest())
        self.assertEqual(manifest["reports"][0]["sha256"], hashlib.sha256(PASS).hexdigest())
        result = self.check(manifest)
        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["workflow"], "not-requested")
        self.assertEqual(result["checks"][0]["counts"]["passed"], 2)
        self.assertEqual(self.report.read_bytes(), PASS)

    def require_cases(self, *cases):
        self.policy["format"] = gate.REQUIRED_CASE_POLICY_FORMAT
        self.policy["checks"][0]["required_passed_cases"] = list(cases)

    def test_required_passing_testcase_blocks_substitution_despite_equal_totals(self):
        required = {"suite": "", "classname": "", "name": "a"}
        self.require_cases(required)
        self.assertEqual(self.check()["status"], "passed")
        self.report.write_bytes(PASS.replace(b'name="a"', b'name="replacement"'))
        result = self.check()
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["checks"][0]["counts"]["passed"], 2)
        self.assertEqual(result["checks"][0]["reasons"], ["required-case-missing"])

    def test_required_testcase_must_pass_even_when_skip_threshold_allows_it(self):
        self.require_cases({"suite": "", "classname": "", "name": "PRIVATE_REQUIRED"})
        self.policy["checks"][0].update(min_passed=2, max_skipped=1)
        self.report.write_bytes(b'<testsuite><testcase name="a"/><testcase name="b"/>'
                                b'<testcase name="PRIVATE_REQUIRED"><skipped/></testcase></testsuite>')
        result = self.check()
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["checks"][0]["reasons"], ["required-case-not-passed"])
        self.assertNotIn("PRIVATE_REQUIRED", json.dumps(result))

    def test_required_identity_distinguishes_suite_and_classname(self):
        required = {"suite": "critical", "classname": "Example", "name": "a"}
        self.require_cases(required)
        self.report.write_bytes(b'<testsuites><testsuite name="other">'
                                b'<testcase name="a" classname="Example"/></testsuite>'
                                b'<testsuite name="critical">'
                                b'<testcase name="a" classname="Different"/></testsuite></testsuites>')
        self.assertEqual(self.check()["checks"][0]["reasons"], ["required-case-missing"])
        self.report.write_bytes(self.report.read_bytes().replace(b'classname="Different"',
                                                                 b'classname="Example"'))
        self.assertEqual(self.check()["status"], "passed")

    def test_required_policy_validation_and_v1_compatibility(self):
        valid = {"suite": "", "classname": "", "name": "a"}
        self.require_cases(valid)
        original = copy.deepcopy(self.policy)
        for cases in (None, {}, [valid, valid], [valid] * 129,
                      [{**valid, "name": ""}], [{**valid, "suite": 1}],
                      [{**valid, "classname": "x" * 513}],
                      [{**valid, "name": "a\n"}],
                      [{**valid, "extra": "value"}]):
            candidate = copy.deepcopy(original)
            candidate["checks"][0]["required_passed_cases"] = cases
            with self.assertRaises(gate.GateError):
                gate.validate_policy(candidate)
        self.policy["checks"][0]["required_passed_cases"] = []
        self.assertEqual(self.check()["status"], "passed")
        self.policy["format"] = gate.POLICY_FORMAT
        with self.assertRaises(gate.GateError):
            gate.validate_policy(self.policy)
        del self.policy["checks"][0]["required_passed_cases"]
        self.assertEqual(self.check()["status"], "passed")
        self.policy["format"] = gate.REQUIRED_CASE_POLICY_FORMAT
        with self.assertRaises(gate.GateError):
            gate.validate_policy(self.policy)

    def test_required_policy_is_bound_to_original_evidence(self):
        self.require_cases({"suite": "", "classname": "", "name": "a"})
        evidence = self.seal()
        self.policy["checks"][0]["required_passed_cases"][0]["name"] = "b"
        with patch.object(gate, "_read", side_effect=AssertionError("Unexpected read")):
            result = self.check(evidence)
        self.assertEqual(result["reasons"], ["policy-digest-mismatch"])

    def test_revision_and_policy_mismatch_block_before_reading_reports(self):
        manifest = self.seal()
        raw = self.raw() + b"\n"
        with patch.object(gate, "_read", side_effect=AssertionError("Unexpected read")):
            result = gate.check(raw, manifest, "b" * 40, self.paths)
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["reasons"], ["revision-mismatch", "policy-digest-mismatch"])
        self.assertEqual(result["checks"][0]["reasons"], ["binding-mismatch"])

    def test_modified_missing_and_invalid_artifacts_block(self):
        manifest = self.seal()
        self.report.write_bytes(PASS + b"\n")
        self.assertEqual(self.check(manifest)["checks"][0]["reasons"], ["report-digest-mismatch"])
        result = gate.check(self.raw(), manifest, self.revision, {})
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["checks"][0]["reasons"], ["report-missing"])
        self.report.write_bytes(b'<testsuite>')
        self.assertEqual(self.check()["checks"][0]["reasons"], ["report-invalid"])
        manifest = gate.seal(self.raw(), self.revision, {})
        self.assertEqual(self.check(manifest)["checks"][0]["reasons"], ["report-missing"])

    def test_failure_error_skip_and_minimum_gate_without_log_disclosure(self):
        self.report.write_bytes(FAIL)
        result = self.check()
        row = result["checks"][0]
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(row["reasons"], ["test-failure-or-error", "insufficient-passed",
                                           "skip-limit-exceeded"])
        self.assertEqual(row["counts"]["failures"], 1)
        self.assertEqual(row["counts"]["errors"], 1)
        self.assertNotIn("PRIVATE_", json.dumps(result))

    def test_all_required_checks_must_pass(self):
        self.policy["checks"].append({"id": "integration", "min_passed": 1, "max_skipped": 0})
        second = self.write("integration.xml", FAIL)
        self.paths["integration"] = second
        result = self.check()
        self.assertEqual(result["status"], "blocked")
        self.assertEqual([x["status"] for x in result["checks"]], ["passed", "blocked"])
        second.write_bytes(PASS)
        self.assertEqual(self.check()["status"], "passed")

    def test_workflow_requires_complete_recorded_plan_and_current_bytes(self):
        self.policy["require_workflow_complete"] = True
        plan = workflow.new_plan("Synthetic task", profile="standard",
                                 acceptance=["Check the result."])
        path = self.write("workflow.json", workflow._encode(plan).encode("ascii"))
        manifest = self.seal(plan_path=path)
        result = self.check(manifest, plan_path=path)
        self.assertEqual(result["reasons"], ["workflow-incomplete"])
        self.assertEqual(self.check(manifest)["reasons"], ["workflow-missing"])
        for phase in workflow.PHASES["standard"]:
            plan = workflow.record(plan, "task-1", phase, "PRIVATE_EVIDENCE")
        path.write_bytes(workflow._encode(plan).encode("ascii"))
        self.assertEqual(self.check(manifest, plan_path=path)["reasons"],
                         ["workflow-digest-mismatch"])
        manifest = self.seal(plan_path=path)
        result = self.check(manifest, plan_path=path)
        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["workflow"], "recorded-complete")
        self.assertNotIn("PRIVATE_EVIDENCE", json.dumps(result))

    def test_invalid_manifest_and_report_selection_refused(self):
        original = self.seal()
        for modify in (
            lambda m: m.update(revision="short"),
            lambda m: m["reports"].append(m["reports"][0]),
            lambda m: m["reports"][0].update(id="unknown"),
            lambda m: m.update(workflow_sha256="b" * 64),
            lambda m: m["reports"][0].update(sha256=None),
        ):
            candidate = copy.deepcopy(original)
            modify(candidate)
            with self.assertRaises(gate.GateError):
                self.check(candidate)
        with self.assertRaises(gate.GateError):
            gate.check(self.raw(), original, self.revision, {"unexpected": self.report})

    def test_windows_path_metadata_can_lag_but_identity_must_match(self):
        def info(**changes):
            fields = {"st_mode": stat.S_IFREG | 0o600, "st_nlink": 1,
                      "st_file_attributes": 0, "st_dev": 3, "st_ino": 10,
                      "st_size": 30, "st_mtime_ns": 10, "st_ctime_ns": 20}
            fields.update(changes)
            return SimpleNamespace(**fields)

        before = info(st_size=20, st_mtime_ns=8, st_ctime_ns=9)
        opened = info()
        self.assertTrue(gate._same_leaf(before, opened, windows=True))
        self.assertFalse(gate._same_leaf(before, opened, windows=False))
        self.assertNotEqual(gate._snapshot(before), gate._snapshot(opened))
        for changed in (info(st_ino=0), info(st_ino=11), info(st_dev=4),
                        info(st_nlink=2), info(st_mode=stat.S_IFDIR)):
            self.assertFalse(gate._same_leaf(changed, opened, windows=True))

    def test_pytest_subtest_counter_without_testcase_elements_is_refused(self):
        raw = (b'<testsuites name="pytest tests"><testsuite name="pytest" '
               b'errors="0" failures="0" skipped="0" tests="5">'
               b'<testcase classname="sample.Test" name="test_one"/>'
               b'<testcase classname="sample.Test" name="test_two"/>'
               b'</testsuite></testsuites>')
        with self.assertRaisesRegex(gate.GateError, "declared counts"):
            gate.junit_counts(raw)

    def test_bounded_reader_and_nonregular_or_hardlinked_leaves(self):
        with self.assertRaises(gate.GateError):
            gate._read(self.report, 1)
        with self.assertRaises(gate.GateError):
            gate._read(self.root, gate.MAX_REPORT_BYTES)
        link = self.root / "hardlink.xml"
        try:
            os.link(self.report, link)
        except (OSError, NotImplementedError):
            return  # The regular-file checks above still run on this platform.
        with self.assertRaises(gate.GateError):
            gate._read(link, gate.MAX_REPORT_BYTES)

    def test_diagnose_passes_without_actions_and_preserves_original_gate(self):
        manifest = self.seal()
        result = gate.diagnose(self.raw(), manifest, self.revision, self.paths)
        self.assertEqual(result["format"], gate.DIAGNOSIS_FORMAT)
        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["quality_gate"], self.check(manifest))
        self.assertEqual(result["actions"], [])
        self.assertEqual(self.report.read_bytes(), PASS)

    def test_diagnose_prioritizes_evidence_and_does_not_expose_failure_logs(self):
        self.policy["checks"].append({"id": "integration", "min_passed": 1, "max_skipped": 0})
        self.report.write_bytes(FAIL)
        manifest = self.seal()
        result = gate.diagnose(self.raw(), manifest, self.revision, self.paths)
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["quality_gate"], self.check(manifest))
        self.assertEqual([(a["check_id"], a["reason"], a["category"]) for a in result["actions"]],
                         [("integration", "report-missing", "evidence"),
                          ("unit", "test-failure-or-error", "test-outcome"),
                          ("unit", "insufficient-passed", "coverage"),
                          ("unit", "skip-limit-exceeded", "coverage")])
        self.assertNotIn("PRIVATE_", json.dumps(result))
        self.assertNotIn(str(self.report), json.dumps(result))

    def test_diagnose_binding_mismatch_does_not_read_reports(self):
        manifest = self.seal()
        with patch.object(gate, "_read", side_effect=AssertionError("Unexpected read")):
            result = gate.diagnose(self.raw() + b"\n", manifest, "b" * 40, self.paths)
        self.assertEqual(result["status"], "blocked")
        self.assertEqual([a["reason"] for a in result["actions"]],
                         ["revision-mismatch", "policy-digest-mismatch", "binding-mismatch"])
        self.assertTrue(all(a["category"] == "binding" for a in result["actions"]))

    def test_diagnose_required_cases_distinguishes_missing_and_not_passing(self):
        self.policy["format"] = gate.REQUIRED_CASE_POLICY_FORMAT
        self.policy["checks"][0].update(min_passed=1, max_skipped=1, required_passed_cases=[
            {"suite": "", "classname": "", "name": "PRIVATE_MISSING"},
            {"suite": "", "classname": "", "name": "PRIVATE_SKIPPED"}])
        self.report.write_bytes(b'<testsuite><testcase name="a"/>'
                                b'<testcase name="PRIVATE_SKIPPED"><skipped/></testcase></testsuite>')
        result = gate.diagnose(self.raw(), self.seal(), self.revision, self.paths)
        self.assertEqual(result["status"], "blocked")
        self.assertEqual([a["reason"] for a in result["actions"]],
                         ["required-case-not-passed", "required-case-missing"])
        self.assertNotIn("PRIVATE_", json.dumps(result))

    def test_diagnose_invalid_report_is_not_a_test_failure(self):
        self.report.write_bytes(b"<testsuite>")
        result = gate.diagnose(self.raw(), self.seal(), self.revision, self.paths)
        self.assertEqual(result["status"], "blocked")
        self.assertEqual([a["reason"] for a in result["actions"]], ["report-invalid"])
        self.assertEqual(result["actions"][0]["category"], "evidence")
        self.assertIsNone(result["quality_gate"]["checks"][0]["counts"])

    def test_diagnose_workflow_incomplete_after_report_validation(self):
        self.policy["require_workflow_complete"] = True
        plan = workflow.new_plan("Synthetic task", acceptance=["Review changes."])
        path = self.write("workflow.json", workflow._encode(plan).encode("ascii"))
        manifest = self.seal(plan_path=path)
        result = gate.diagnose(self.raw(), manifest, self.revision, self.paths, plan_path=path)
        self.assertEqual(result["status"], "blocked")
        self.assertEqual([a["reason"] for a in result["actions"]], ["workflow-incomplete"])
        self.assertEqual(result["actions"][0]["category"], "workflow")
        self.assertEqual(result["quality_gate"]["checks"][0]["status"], "passed")

    def test_diagnose_cli_is_read_only_and_preserves_exit_codes(self):
        policy = str(self.write("policy.json", self.raw()))
        evidence = str(self.write("evidence.json", workflow._encode(self.seal()).encode("ascii")))
        args = ["diagnose", policy, evidence, "--revision", self.revision,
                "--report", "unit=" + str(self.report)]
        paths = [Path(policy), Path(evidence), self.report]
        before = [p.read_bytes() for p in paths]
        with patch("subprocess.Popen", side_effect=AssertionError("Process launched")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("Network requested")):
            code, out, err = self.cli(args)
            self.assertEqual((code, err), (0, ""))
            self.assertEqual(json.loads(out)["actions"], [])
            code, out, err = self.cli(args[:-2])
            self.assertEqual((code, err), (1, ""))
            self.assertEqual(json.loads(out)["actions"][0]["reason"], "report-missing")
            code, out, _ = self.cli(args + ["--report", "unit=" + str(self.report)])
            self.assertEqual((code, out), (2, ""))
        self.assertEqual([p.read_bytes() for p in paths], before)

    def test_cli_exit_codes_and_no_commands_or_network(self):
        policy = str(self.write("policy.json", self.raw()))
        args = ["--revision", self.revision, "--report", "unit=" + str(self.report)]
        with patch("subprocess.Popen", side_effect=AssertionError("Process launched")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("Network requested")):
            code, out, err = self.cli(["seal", policy, *args])
            self.assertEqual((code, err), (0, ""))
            manifest = str(self.write("evidence.json", out.encode("ascii")))
            code, out, err = self.cli(["check", policy, manifest, *args])
            self.assertEqual((code, err), (0, ""))
            self.assertEqual(json.loads(out)["status"], "passed")
            code, out, err = self.cli(["check", policy, manifest, "--revision", self.revision])
            self.assertEqual((code, err), (1, ""))
            self.assertEqual(json.loads(out)["status"], "blocked")
            code, out, _ = self.cli(["check", policy, manifest, *args,
                                      "--report", "unit=" + str(self.report)])
            self.assertEqual((code, out), (2, ""))
            self.write("evidence.json", b'{"format":1,"format":2}')
            code, out, _ = self.cli(["check", policy, manifest, *args])
            self.assertEqual((code, out), (2, ""))


if __name__ == "__main__":
    unittest.main()
