"""Regression comparison uses synthetic JUnit artifacts only."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import configward_quality_gate as gate


def report(cases):
    entries = []
    for name, outcome in cases:
        tag = "" if outcome == "passed" else "<" + outcome + "/>"
        entries.append('<testcase classname="Example" name="' + name + '">' +
                       tag + '</testcase>')
    return ('<testsuite name="synthetic">' + "".join(entries) + '</testsuite>').encode("ascii")


class QualityRegressionTests(unittest.TestCase):
    def options(self, baseline, candidate):
        return {"baseline_revision": "a" * 40, "candidate_revision": "b" * 40,
                "baseline_sha256": hashlib.sha256(baseline).hexdigest(),
                "candidate_sha256": hashlib.sha256(candidate).hexdigest()}

    def compare(self, baseline, candidate):
        return gate.compare(baseline, candidate, **self.options(baseline, candidate))

    def test_equal_totals_do_not_hide_removed_passing_case(self):
        old = report([("critical", "passed"), ("other", "passed")])
        new = report([("replacement", "passed"), ("other", "passed")])
        result = self.compare(old, new)
        self.assertEqual(result["status"], "regression-detected")
        self.assertEqual(result["baseline"]["counts"], result["candidate"]["counts"])
        self.assertEqual(result["lost_passing_cases"], 1)
        self.assertEqual(result["previously_passed"]["missing"], 1)
        self.assertEqual(result["added_cases"]["passed"], 1)
        self.assertEqual(result["removed_cases"], 1)
        self.assertNotIn("critical", json.dumps(result))
        self.assertNotIn("replacement", json.dumps(result))

    def test_all_previous_pass_outcomes_are_counted(self):
        old = report([(name, "passed") for name in ("a", "b", "c", "d", "e")])
        new = report([("a", "passed"), ("b", "skipped"), ("c", "failure"), ("d", "error")])
        result = self.compare(old, new)
        self.assertEqual(result["previously_passed"],
                         {"passed": 1, "failures": 1, "errors": 1, "skipped": 1, "missing": 1})
        self.assertEqual(result["lost_passing_cases"], 4)
        self.assertEqual(result["newly_failed_or_errored_cases"], 2)

    def test_new_failure_and_previous_skip_to_error_are_regressions(self):
        old = report([("a", "passed"), ("skip", "skipped"), ("existing", "failure")])
        new = report([("a", "passed"), ("skip", "error"), ("existing", "failure"),
                      ("new", "failure")])
        result = self.compare(old, new)
        self.assertEqual(result["status"], "regression-detected")
        self.assertEqual(result["lost_passing_cases"], 0)
        self.assertEqual(result["newly_failed_or_errored_cases"], 2)
        self.assertEqual(result["added_cases"]["failures"], 1)

    def test_no_regression_is_not_a_quality_gate_pass(self):
        old = report([("a", "passed"), ("existing", "failure")])
        new = report([("a", "passed"), ("existing", "failure"), ("new", "skipped")])
        result = self.compare(old, new)
        self.assertEqual(result["status"], "no-regression-detected")
        self.assertEqual(result["candidate"]["counts"]["failures"], 1)
        self.assertEqual(result["added_cases"]["skipped"], 1)
        self.assertEqual(result["lost_passing_cases"], 0)

    def test_literal_identity_includes_suite_and_classname(self):
        old = report([("a", "passed")])
        for new in (old.replace(b'name="synthetic"', b'name="other"'),
                    old.replace(b'classname="Example"', b'classname="Other"')):
            result = self.compare(old, new)
            self.assertEqual(result["lost_passing_cases"], 1)
            self.assertEqual(result["added_cases"]["passed"], 1)

    def test_invalid_reports_digest_mismatch_and_empty_baseline_are_refused(self):
        old = report([("a", "passed")])
        for invalid in (b"<testsuite>", b'<testsuite tests="1"/>',
                        report([("a", "passed"), ("a", "passed")])):
            with self.assertRaises(gate.GateError):
                self.compare(old, invalid)
        with self.assertRaises(gate.GateError):
            self.compare(report([("a", "skipped")]), old)
        with self.assertRaises(gate.GateError):
            self.compare(report([]), old)
        options = self.options(old, old)
        for key, value in (("baseline_revision", "short"), ("baseline_sha256", "0" * 64),
                           ("candidate_sha256", "0" * 64)):
            with self.assertRaises(gate.GateError):
                gate.compare(old, old, **{**options, key: value})

    def test_cli_exit_codes_and_read_only_comparison(self):
        old = report([("a", "passed")])
        new = report([("b", "passed")])
        with tempfile.TemporaryDirectory() as directory:
            baseline, candidate = Path(directory) / "old.xml", Path(directory) / "new.xml"
            baseline.write_bytes(old)
            candidate.write_bytes(new)

            def invoke(**kwargs):
                options = {**self.options(old, new), **kwargs}
                args = ["compare", str(baseline), str(candidate)]
                for key, value in options.items():
                    args.extend(["--" + key.replace("_", "-"), value])
                out, err = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), \
                     patch("subprocess.Popen", side_effect=AssertionError("Process launched")), \
                     patch("socket.getaddrinfo", side_effect=AssertionError("Network requested")):
                    code = gate.main(args)
                return code, out.getvalue(), err.getvalue()

            code, out, err = invoke()
            self.assertEqual((code, err), (1, ""))
            self.assertEqual(json.loads(out)["status"], "regression-detected")
            code, out, _ = invoke(candidate_sha256="0" * 64)
            self.assertEqual((code, out), (2, ""))
            self.assertEqual((baseline.read_bytes(), candidate.read_bytes()), (old, new))
            candidate.write_bytes(old)
            code, out, err = invoke(candidate_sha256=hashlib.sha256(old).hexdigest())
            self.assertEqual((code, err), (0, ""))
            self.assertEqual(json.loads(out)["status"], "no-regression-detected")


if __name__ == "__main__":
    unittest.main()
