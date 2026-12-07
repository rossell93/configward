import contextlib
import copy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import configward_benchmark as benchmark


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.corpus = {
            "format": benchmark.CORPUS_FORMAT, "name": "Synthetic metric test",
            "provenance": "Hand-labeled metric examples.",
            "cases": [
                {"id": "a", "suite": "scanner", "path": ".mcp.json",
                 "raw": "{}", "description": "First", "expected": ["ONE", "TWO"]},
                {"id": "b", "suite": "scanner", "path": ".mcp.json",
                 "raw": "{}", "description": "Second", "expected": []},
                {"id": "c", "suite": "risk", "path": ".mcp.json",
                 "raw": "{}", "description": "Third", "expected": ["THREE"]},
                {"id": "d", "suite": "risk", "path": ".mcp.json",
                 "raw": "{}", "description": "Fourth", "expected": []},
            ],
        }

    def predictions(self, results):
        return {"format": benchmark.PREDICTIONS_FORMAT, "tool": "Synthetic tool",
                "corpus_sha256": benchmark.corpus_digest(self.corpus),
                "results": [{"id": key, "status": status, "codes": codes}
                            for key, status, codes in results]}

    def write(self, name, value):
        path = self.root / name
        path.write_text(json.dumps(value), encoding="utf-8")
        return path

    def cli(self, args):
        output, errors = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            code = benchmark.main(args)
        return code, output.getvalue(), errors.getvalue()

    def test_micro_metrics_and_unassessed_positives(self):
        predictions = self.predictions([
            ("a", "assessed", ["ONE", "EXTRA"]),
            ("b", "assessed", ["EXTRA"]),
            ("c", "unassessed", []),
            ("d", "assessed", []),
        ])
        report = benchmark.score(self.corpus, predictions)
        result = report["overall"]
        self.assertEqual((result["tp"], result["fp"], result["fn"]), (1, 2, 2))
        self.assertAlmostEqual(result["precision"], 1 / 3)
        self.assertAlmostEqual(result["recall"], 1 / 3)
        self.assertAlmostEqual(result["f1"], 1 / 3)
        self.assertEqual(result["coverage"], .75)
        self.assertEqual(result["exact_match_rate"], .25)
        self.assertEqual(result["false_alarm_rate_on_assessed_negative_cases"], .5)
        self.assertEqual(result["per_rule"]["EXTRA"]["fp"], 2)
        self.assertEqual(report["suites"]["risk"]["fn"], 1)

    def test_undefined_metrics_are_null_not_perfect(self):
        predictions = self.predictions([(key, "unassessed", []) for key in "abcd"])
        result = benchmark.score(self.corpus, predictions)["overall"]
        self.assertIsNone(result["precision"])
        self.assertEqual(result["recall"], 0)
        self.assertEqual(result["f1"], 0)
        self.assertEqual(result["exact_match_rate"], 0)
        self.assertIsNone(result["false_alarm_rate_on_assessed_negative_cases"])

    def test_all_negative_corpus_does_not_invent_precision(self):
        self.corpus["cases"] = [self.corpus["cases"][1]]
        result = benchmark.score(self.corpus, self.predictions([("b", "assessed", [])]))["overall"]
        self.assertEqual(result["exact_match_rate"], 1)
        self.assertIsNone(result["precision"])
        self.assertIsNone(result["recall"])
        self.assertIsNone(result["f1"])

    def test_corpus_digest_binds_labels_and_inputs(self):
        alternate = copy.deepcopy(self.corpus)
        alternate["cases"][0]["expected"].reverse()
        self.assertEqual(benchmark.corpus_digest(alternate), benchmark.corpus_digest(self.corpus))
        alternate["cases"][0]["raw"] = "different"
        self.assertNotEqual(benchmark.corpus_digest(alternate), benchmark.corpus_digest(self.corpus))

    def test_missing_duplicate_and_stale_predictions_rejected(self):
        original = self.predictions([(key, "assessed", []) for key in "abcd"])
        for change in (
            lambda p: p["results"].pop(),
            lambda p: p["results"].__setitem__(1, p["results"][0]),
            lambda p: p["results"][0].update(id="unknown"),
            lambda p: p["results"][0].update(codes=["ONE", "ONE"]),
            lambda p: p["results"][0].update(status="unassessed", codes=["ONE"]),
            lambda p: p.update(corpus_sha256="0" * 64),
        ):
            value = copy.deepcopy(original)
            change(value)
            with self.assertRaises(benchmark.BenchmarkError):
                benchmark.score(self.corpus, value)

    def test_custom_path_traversal_and_invalid_schema_rejected(self):
        for path in ("../outside", "/absolute", "C:\\outside", ".vscode/../mcp.json"):
            corpus = copy.deepcopy(self.corpus)
            corpus["cases"][0]["path"] = path
            with self.assertRaises(benchmark.BenchmarkError):
                benchmark.validate_corpus(corpus)
        for key, value in (("raw", "x" * 16001), ("id", "../a"), ("suite", "other"),
                           ("expected", ["ONE", "ONE"])):
            corpus = copy.deepcopy(self.corpus)
            corpus["cases"][0][key] = value
            with self.assertRaises(benchmark.BenchmarkError):
                benchmark.validate_corpus(corpus)

    def test_builtin_corpus_preserves_existing_regression_labels(self):
        corpus = benchmark.load_corpus()
        root = Path(__file__).resolve().parent
        jsonc = json.loads((root / "jsonc-cases.json").read_text(encoding="utf-8"))
        risk = json.loads((root / "risk-cases.json").read_text(encoding="utf-8"))
        cases = {case["id"]: case for case in corpus["cases"]}
        for number, item in enumerate(jsonc, 1):
            case = cases[f"scanner-{number:02d}"]
            self.assertEqual(case["raw"], item["raw"])
            self.assertEqual(case["path"], ".vscode/mcp.json" if item["jsonc"] else ".mcp.json")
            self.assertEqual(case["expected"], sorted(set(item["codes"])))
        for number, item in enumerate(risk, 1):
            case = cases[f"risk-{number:02d}"]
            self.assertEqual(json.loads(case["raw"]), {"mcpServers": {"demo": item["entry"]}})
            self.assertEqual(case["expected"], sorted(set(item["expected"])))

    def test_builtin_regression_gate_and_timing(self):
        corpus = benchmark.load_corpus()
        predictions, timing = benchmark.run(corpus, repeat=2)
        report = benchmark.score(corpus, predictions)
        self.assertEqual(report["overall"]["cases"], 52)
        self.assertEqual(report["overall"]["exact_matches"], 52, report["overall"]["mismatches"])
        self.assertEqual(timing["unstable_case_ids"], [])
        self.assertEqual(sum(row["samples"] for row in timing["suites"].values()), 104)
        self.assertTrue(all(row["median_ms"] >= 0 for row in timing["suites"].values()))

    def test_unstable_results_are_marked_unassessed(self):
        self.corpus["cases"] = self.corpus["cases"][:1]
        with patch.object(benchmark, "_classify", side_effect=[("assessed", ["ONE"]), ("assessed", ["TWO"])]):
            predictions, timing = benchmark.run(self.corpus, repeat=2)
        self.assertEqual(predictions["results"], [{"id": "a", "status": "unassessed", "codes": []}])
        self.assertEqual(timing["unstable_case_ids"], ["a"])

    def test_custom_scores_do_not_execute_programs_or_echo_fixture_text(self):
        self.corpus["cases"][0]["raw"] = "Private synthetic content"
        path = self.write("corpus.json", self.corpus)
        predictions = self.write("predictions.json", self.predictions([(key, "assessed", []) for key in "abcd"]))
        with patch("subprocess.Popen", side_effect=AssertionError("Process executed")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("DNS requested")):
            code, output, errors = self.cli(["score", str(predictions), "--corpus", str(path), "--require-exact"])
        self.assertEqual((code, errors), (1, ""))
        self.assertNotIn("Private synthetic content", output)
        self.assertEqual(json.loads(output)["overall"]["fn"], 3)

    def test_local_run_no_process_network_and_no_source_writes(self):
        original = copy.deepcopy(self.corpus)
        with patch("subprocess.Popen", side_effect=AssertionError("Process executed")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("DNS requested")):
            benchmark.run(self.corpus)
        self.assertEqual(self.corpus, original)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_cli_export_and_predictions_roundtrip(self):
        code, raw, errors = self.cli(["corpus"])
        self.assertEqual((code, errors), (0, ""))
        self.assertEqual(json.loads(raw)["format"], benchmark.CORPUS_FORMAT)
        code, raw, errors = self.cli(["run", "--predictions-only", "--require-exact"])
        self.assertEqual((code, errors), (0, ""))
        path = self.write("predictions.json", json.loads(raw))
        code, raw, errors = self.cli(["score", str(path), "--require-exact"])
        self.assertEqual((code, errors), (0, ""))
        self.assertEqual(json.loads(raw)["overall"]["exact_matches"], 52)

    def test_malformed_and_ambiguous_documents(self):
        path = self.root / "bad.json"
        for raw in ('{"format":1,"format":2}', '{"value":NaN}', '[', "x" * (benchmark.MAX_DOCUMENT_BYTES + 1)):
            path.write_text(raw, encoding="utf-8")
            code, output, _ = self.cli(["corpus", "--corpus", str(path)])
            self.assertEqual((code, output), (2, ""))
        self.assertEqual(self.cli(["run", "--repeat", "0"])[0], 2)


if __name__ == "__main__":
    unittest.main()
