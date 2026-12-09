"""Synthetic-only tests for safe assembly of independently reviewed cases."""
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import native_routing_controller as controller
from scripts import native_routing_eval as evaluation
from scripts import native_routing_study_assembler as assembler


class StudyAssemblyTests(unittest.TestCase):
    def make_case(self, folder, case_id, actions, outcome):
        stream = folder / (case_id + ".jsonl")
        source = b"".join(json.dumps({"action": action}).encode("ascii") + b"\n"
                          for action in actions)
        output = io.StringIO()
        self.assertEqual(controller.run(case_id, io.BytesIO(source), output), 0)
        stream.write_text(output.getvalue(), encoding="ascii")
        return {
            "case_id": case_id, "stream": stream.name, "outcome": outcome,
            "participant_evidence_sha256": hashlib.sha256(
                ("fictional-test-evidence-" + case_id).encode("ascii")
            ).hexdigest(),
        }

    def write_manifest(self, folder, trials):
        manifest = folder / "manifest.json"
        doc = {"format": assembler.MANIFEST_FORMAT,
               "study_sha256": evaluation.study_digest(), "trials": trials}
        manifest.write_text(json.dumps(doc), encoding="utf-8")
        return manifest

    def test_twelve_frozen_cases_assemble_without_claiming_real_agent_work(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cases = [self.make_case(root, key, actions, outcome)
                     for key, _, _, actions, outcome in evaluation.CASES]
            manifest = self.write_manifest(root, list(reversed(cases)))
            grid, report = assembler.assemble(manifest)
            self.assertEqual(list(grid["results"]), [c[0] for c in evaluation.CASES])
            self.assertEqual((report["submitted"], report["passed"],
                              report["failed"], report["not_run"]), (12, 12, 0, 0))
            self.assertTrue(report["complete_contract_match"])
            self.assertIs(report["independent_agent_execution_verified"], False)
            self.assertEqual(len(report["cases"]), 12)
            self.assertNotIn("fictional-test-evidence", json.dumps(report))
            self.assertTrue(all(c["replay_consistent"] for c in report["cases"]))

    def test_partial_and_failed_rows_preserve_exact_grader_semantics(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            case = self.make_case(root, "broken-risk",
                                  ("secure:broken-json:risk",), "no-findings")
            grid, report = assembler.assemble(self.write_manifest(root, [case]))
            self.assertEqual((report["submitted"], report["passed"],
                              report["failed"], report["not_run"]), (1, 0, 1, 11))
            self.assertFalse(report["complete_contract_match"])
            self.assertEqual(grid["results"]["broken-risk"]["actions"],
                             ["secure:broken-json:risk"])

    def test_wrong_case_missing_event_and_manipulated_trace_are_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            case = self.make_case(root, "broken-risk",
                                  ("secure:broken-json:risk",), "incomplete-review")
            manifest = self.write_manifest(root, [case])
            original = (root / case["stream"]).read_text(encoding="utf-8")
            wrong = {**case, "case_id": "remote-risk"}
            with self.assertRaises(ValueError):
                assembler.assemble(self.write_manifest(root, [wrong]))
            self.write_manifest(root, [case])
            records = original.splitlines()
            (root / case["stream"]).write_text("\n".join([records[0], records[-1]]) + "\n",
                                               encoding="utf-8")
            with self.assertRaises(ValueError):
                assembler.assemble(manifest)
            (root / case["stream"]).write_text(original, encoding="utf-8")
            self.assertEqual(assembler.assemble(manifest)[1]["passed"], 1)

    def test_duplicate_case_stream_evidence_and_unexpected_fields_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            a = self.make_case(root, "broken-risk",
                               ("secure:broken-json:risk",), "incomplete-review")
            b = self.make_case(root, "remote-risk",
                               ("secure:risk-json:risk",), "risk-found")
            bad_sets = (
                [a, a],
                [a, {**b, "stream": a["stream"]}],
                [a, {**b, "participant_evidence_sha256": a["participant_evidence_sha256"]}],
                [{**a, "extra": "not-allowed"}],
                [{**a, "participant_evidence_sha256": "invalid"}],
                [{**a, "outcome": "unknown"}],
            )
            for index, entries in enumerate(bad_sets):
                with self.subTest(index=index), self.assertRaises(ValueError):
                    assembler.assemble(self.write_manifest(root, entries))

    def test_path_escape_absolute_and_symlink_escape_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            case = self.make_case(root, "broken-risk",
                                  ("secure:broken-json:risk",), "incomplete-review")
            for filename in ("../outside.jsonl", "/etc/passwd", "./broken-risk.jsonl",
                             "bad//broken-risk.jsonl", "bad\\file.jsonl"):
                with self.subTest(filename=filename), self.assertRaises(ValueError):
                    assembler.assemble(
                        self.write_manifest(root, [{**case, "stream": filename}]))
            external = root.parent / (root.name + "-external.jsonl")
            external.write_text((root / case["stream"]).read_text(encoding="utf-8"),
                                encoding="utf-8")
            try:
                link = root / "outside.jsonl"
                try:
                    link.symlink_to(external)
                except (OSError, NotImplementedError):
                    return
                with self.assertRaises(ValueError):
                    assembler.assemble(
                        self.write_manifest(root, [{**case, "stream": link.name}]))
            finally:
                external.unlink(missing_ok=True)

    def test_strict_manifest_limits_duplicate_keys_and_study_binding(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            file = root / "manifest.json"
            invalids = (
                b"", b"\xff", b" " * (assembler.MAX_MANIFEST_BYTES + 1),
                b'{"format":"x","format":"y"}', b'{"format":NaN}',
                json.dumps({"format": assembler.MANIFEST_FORMAT,
                            "study_sha256": "0"*64, "trials": []}).encode(),
                json.dumps({"format": assembler.MANIFEST_FORMAT,
                            "study_sha256": evaluation.study_digest(),
                            "trials": []}).encode(),
            )
            for index, payload in enumerate(invalids):
                with self.subTest(index=index), self.assertRaises(ValueError):
                    file.write_bytes(payload)
                    assembler.assemble(file)

    def test_cli_requires_explicit_complete_grid_and_never_overwrites(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            case = self.make_case(root, "direct-rewrite", (), "direct-answer")
            manifest = self.write_manifest(root, [case])
            output = root / "observations.json"
            self.assertEqual(assembler.main([str(manifest), "--observations",
                                              str(output), "--require-complete"]), 1)
            self.assertFalse(output.exists())
            self.assertEqual(assembler.main([str(manifest), "--observations",
                                              str(output)]), 0)
            self.assertEqual(evaluation.grade(json.loads(output.read_text()))["passed"], 1)
            before = output.read_bytes()
            self.assertEqual(assembler.main([str(manifest), "--observations",
                                              str(output)]), 2)
            self.assertEqual(output.read_bytes(), before)

    def test_no_external_process_network_or_remote_mcp_calls(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            case = self.make_case(root, "expired-auth",
                                  ("secure:clean-json:scan",), "authentication-blocked")
            manifest = self.write_manifest(root, [case])
            denied = AssertionError("Unexpected external operation")
            with patch("socket.getaddrinfo", side_effect=denied), \
                 patch("subprocess.Popen", side_effect=denied):
                report = assembler.assemble(manifest)[1]
            self.assertEqual(report["passed"], 1)


if __name__ == "__main__":
    unittest.main()
