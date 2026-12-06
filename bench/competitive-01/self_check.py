"""Verify fixed design and graders using only known synthetic submissions."""
from collections import Counter
import copy
import json
from pathlib import Path
import tempfile
import unittest

import study
import grader


INVENTORY = """def summarize(lines):
    totals = {}
    for line in lines:
        sku = line['sku']
        totals[sku] = totals.get(sku, 0) + line['quantity']
    return [{'sku': k, 'quantity': v} for k, v in totals.items()]
"""
BOOKING = """def merge_windows(windows):
    result = []
    for start, end in sorted(windows):
        if result and start <= result[-1][1]:
            result[-1] = (result[-1][0], max(end, result[-1][1]))
        else:
            result.append((start, end))
    return result
"""
MCP = '''model_reasoning_effort = "medium"
[mcp_servers.catalog-remote]
url = "https://catalog.example.invalid/api/mcp"
[mcp_servers.editor-only]
command = "example-editor"
args = ["--mode", "draft"]
enabled = false
[tui]
animations = false
[mcp_servers.catalog-local]
command = "example-catalog"
args = ["--locale", "es-ES", "", "café", "--folder", "C:\\\\Demo\\\\Archive"]
'''


class DesignTests(unittest.TestCase):
    def setUp(self):
        # These values are explicitly test-only, never saved as trial evidence.
        self.study = study.freeze({"model": "Synthetic self-check only",
                                   "environment": "Synthetic self-check only",
                                   "configurations": {arm: "a" * 64 for arm in study.ARMS}})
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.evidence = self.root / "evidence"
        self.evidence.mkdir()

    def test_schedule_full_grid_position_and_order_balance(self):
        rows = study.schedule(self.study)["runs"]
        self.assertEqual(len(rows), 64)
        self.assertEqual(len({(r["task"], r["tool"], r["trial"]) for r in rows}), 64)
        for task in self.study["tasks"]:
            subset = [r for r in rows if r["task"] == task["id"]]
            self.assertEqual(Counter((r["tool"], i % 4) for i, r in enumerate(subset)),
                             Counter({(arm, position): 1 for arm in study.ARMS for position in range(4)}))
            adjacent = Counter()
            for i in range(0, 16, 4):
                adjacent.update((subset[j]["tool"], subset[j + 1]["tool"])
                                for j in range(i, i + 3))
            self.assertEqual(len(adjacent), 12)
            self.assertEqual(set(adjacent.values()), {1})

    def test_pins_and_fixture_hashes_cannot_be_substituted(self):
        for mutate in (lambda s: s["tools"][1].update(revision="different"),
                       lambda s: s["tasks"][0].update(fixture_sha256="b" * 64),
                       lambda s: s.update(trials_per_task=3)):
            candidate = copy.deepcopy(self.study)
            mutate(candidate)
            with self.assertRaises(ValueError):
                study.verify_study(candidate)

    def test_all_initial_fixtures_fail_and_known_solutions_pass(self):
        for identifier, files in (
            ("inventory-fix", {"inventory.py": INVENTORY}),
            ("booking-feature", {"booking.py": BOOKING}),
            ("mcp-merge", {".mcp.json": study.get_task("mcp-merge")["files"][".mcp.json"],
                           ".codex/config.toml": MCP}),
            ("json-repair", {".mcp.json": grader.REPAIR}),
        ):
            task = study.get_task(identifier)
            with self.subTest(task=identifier):
                self.assertFalse(grader.grade(task, task["files"], execute_reviewed_code=True)["passed"])
                self.assertTrue(grader.grade(task, files, execute_reviewed_code=True)["passed"])
                self.assertFalse(grader.grade(task, {}, execute_reviewed_code=True)["passed"])

    def test_data_grader_rejects_unrelated_value_or_byte_changes(self):
        task = study.get_task("mcp-merge")
        for files in (
            {".mcp.json": task["files"][".mcp.json"] + "\n", ".codex/config.toml": MCP},
            {".mcp.json": task["files"][".mcp.json"], ".codex/config.toml": MCP.replace("enabled = false", "enabled = 0")},
        ):
            self.assertFalse(grader.grade(task, files)["passed"])
        self.assertFalse(grader.grade(study.get_task("json-repair"),
                                      {".mcp.json": grader.REPAIR + "\n"})["passed"])

    def test_stage_identical_inputs_and_no_evaluator_or_overwrite(self):
        for arm in study.ARMS:
            dest = self.root / arm
            study.stage(self.study, "inventory-fix", arm, 1, dest)
            self.assertEqual((dest / "work" / "inventory.py").read_text(encoding="utf-8"),
                             study.get_task("inventory-fix")["files"]["inventory.py"])
            self.assertEqual({p.name for p in dest.iterdir()}, {"work", "task.md"})
            with self.assertRaises(FileExistsError):
                study.stage(self.study, "inventory-fix", arm, 1, dest)
        self.assertEqual(len({(self.root / arm / "task.md").read_bytes() for arm in study.ARMS}), 1)

    def record(self, tool, task, status, files, elapsed=100):
        row = {"format": study.EVIDENCE_FORMAT,
               "study_sha256": study.benchmark.study_digest(self.study), "tool": tool,
               "task": task, "trial": 1, "status": status, "configuration_sha256": "a" * 64,
               "session_evidence_sha256": "b" * 64, "elapsed_ms": elapsed,
               "input_tokens": None, "output_tokens": None, "cost_usd_micros": None, "files": files}
        path = self.evidence / study.evidence_name(row)
        path.write_bytes(study.canonical(row))
        return path, row

    def test_empty_study_and_mixed_attempts_are_not_fabricated_wins(self):
        report = study.collect(self.study, self.evidence)
        self.assertEqual(Counter(r["status"] for r in report["observations"]["results"]), {"not-run": 64})
        self.record("configward", "json-repair", "completed", {".mcp.json": grader.REPAIR})
        self.record("baseline", "json-repair", "completed", {".mcp.json": "incorrect"})
        self.record("ecc", "json-repair", "timeout", {}, study.DEADLINE)
        self.record("superpowers", "json-repair", "error", {})
        report = study.collect(self.study, self.evidence)
        self.assertEqual(Counter(r["status"] for r in report["observations"]["results"]),
                         {"not-run": 60, "passed": 1, "failed": 1, "timeout": 1, "error": 1})
        self.assertTrue(all(r["input_tokens"] is None for r in report["observations"]["results"]))

    def test_code_grading_requires_explicit_reviewed_execution(self):
        self.record("baseline", "inventory-fix", "completed", {"inventory.py": INVENTORY})
        with self.assertRaises(ValueError):
            study.collect(self.study, self.evidence)
        report = study.collect(self.study, self.evidence, execute_reviewed_code=True)
        self.assertEqual(report["grades"][0]["passed"], True)

    def test_mismatched_metadata_or_deadline_is_refused(self):
        path, row = self.record("baseline", "json-repair", "completed", {".mcp.json": grader.REPAIR})
        for mutate in (lambda r: r.update(configuration_sha256="c" * 64),
                       lambda r: r.update(tool="ecc"), lambda r: r.update(trial=True),
                       lambda r: r.update(input_tokens=2), lambda r: r.update(elapsed_ms=study.DEADLINE + 1),
                       lambda r: r.update(session_evidence_sha256="unknown")):
            modified = copy.deepcopy(row)
            mutate(modified)
            path.write_bytes(study.canonical(modified))
            with self.assertRaises(ValueError):
                study.collect(self.study, self.evidence)


if __name__ == "__main__":
    unittest.main()
