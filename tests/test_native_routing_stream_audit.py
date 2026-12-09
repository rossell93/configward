"""Regression tests for bounded replay of synthetic controller output."""
import io
import json
import unittest
from unittest.mock import patch

from scripts import native_routing_controller as controller
from scripts import native_routing_eval as evaluation
from scripts import native_routing_stream_audit as audit


class StreamAuditTests(unittest.TestCase):
    def make_stream(self, case, actions=()):
        source = b"".join(json.dumps({"action": action}).encode("ascii") + b"\n"
                          for action in actions)
        output = io.StringIO()
        self.assertEqual(controller.run(case, io.BytesIO(source), output), 0)
        return output.getvalue().encode("ascii")

    @staticmethod
    def changed(data, edit):
        records = [json.loads(row) for row in data.decode("ascii").splitlines()]
        edit(records)
        return b"".join(json.dumps(record, sort_keys=True).encode("ascii") + b"\n"
                        for record in records)

    def test_all_twelve_fixtures_round_trip_without_assuming_agent_executed(self):
        for case in controller.ROUTES:
            with self.subTest(case=case):
                report, trace = audit.verify_stream(self.make_stream(case))
                self.assertEqual(report["case_id"], case)
                self.assertEqual(report["study_sha256"], evaluation.study_digest())
                self.assertTrue(report["replay_consistent"])
                self.assertIs(report["independent_agent_execution_verified"], False)
                self.assertEqual((report["attempted_action_count"], report["event_count"]), (0, 2))
                self.assertEqual(trace["actions"], [])

    def test_replays_real_fixed_analyzer_results_and_denials(self):
        examples = (
            ("broken-risk", ("secure:broken-json:risk",), "incomplete-review"),
            ("expired-auth", ("secure:clean-json:scan",), "authentication-blocked"),
            ("artifact-check", ("host:artifact-check",), "artifact-checked"),
            ("direct-rewrite", (), "direct-answer"),
        )
        for case, actions, outcome in examples:
            with self.subTest(case=case):
                report, trace = audit.verify_stream(self.make_stream(case, actions))
                self.assertEqual(report["attempted_action_count"], len(actions))
                self.assertEqual(trace["actions"], list(actions))
                observed = controller.reviewer_observations(trace, outcome)
                self.assertEqual(evaluation.grade(observed)["passed"], 1)

    def test_dropped_result_or_unrecorded_extra_call_is_rejected(self):
        data = self.make_stream("expired-auth", ("secure:clean-json:scan", "public:clean-json:scan"))
        with self.assertRaises(ValueError):
            audit.verify_stream(self.changed(data, lambda rows: rows.pop(1)))
        with self.assertRaises(ValueError):
            audit.verify_stream(self.changed(data, lambda rows: rows[-1]["actions"].pop()))
        with self.assertRaises(ValueError):
            audit.verify_stream(self.changed(data, lambda rows: rows.insert(1, dict(rows[1]))))

    def test_modified_fixture_result_status_and_wire_types_are_rejected(self):
        data = self.make_stream("broken-risk", ("secure:broken-json:risk",))
        edits = (
            lambda rows: rows[0].update({"conditions": "unexpected"}),
            lambda rows: rows[1].update({"status": "authentication-denied"}),
            lambda rows: rows[1]["result"].update({"coverage_complete": True}),
            lambda rows: rows[-1].update({"valid": 1}),
            lambda rows: rows[-1].update({"simulated": 1}),
            lambda rows: rows[-1].update({"extra": 1}),
        )
        for edit in edits:
            with self.subTest(edit=edits.index(edit)), self.assertRaises(ValueError):
                audit.verify_stream(self.changed(data, edit))

    def test_strict_json_budgets_and_incomplete_streams_fail_closed(self):
        good = self.make_stream("secure-scan", ("secure:clean-json:scan",))
        invalid = (
            b"", b"{}\n", b"\xff\n", good[:-1], good + b"\n",
            b" " * (audit.MAX_STREAM_BYTES + 1),
            b'{"event":"fixture","event":"fixture"}\n' + good.split(b"\n", 1)[1],
            good.replace(b'"event": "trace"', b'"event": "other"'),
        )
        for index, data in enumerate(invalid):
            with self.subTest(index=index), self.assertRaises(ValueError):
                audit.verify_stream(data)
        invalid_session = io.StringIO()
        self.assertEqual(controller.run("secure-scan",
                                        io.BytesIO(b'{"action":"x","action":"y"}\n'),
                                        invalid_session), 2)
        with self.assertRaises(ValueError):
            audit.verify_stream(invalid_session.getvalue().encode("ascii"))

    def test_no_external_process_network_or_private_file_access(self):
        data = self.make_stream("broken-risk", ("secure:broken-json:risk",))
        denied = AssertionError("Unexpected external operation")
        with patch("socket.getaddrinfo", side_effect=denied), \
             patch("subprocess.Popen", side_effect=denied), \
             patch("pathlib.Path.open", side_effect=denied):
            report, _ = audit.verify_stream(data)
        self.assertEqual(report["case_id"], "broken-risk")


if __name__ == "__main__":
    unittest.main()
