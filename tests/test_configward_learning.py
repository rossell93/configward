"""Project-scoped repair evidence, using real previews and verified fixture copies."""

from concurrent.futures import ThreadPoolExecutor
import contextlib
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import configward_heal as heal
import configward_learning as learning
import configward_memory as memory


RAW = b'{"mcpServers":{"fixture":{"command":"private-fixture-command",}},}'


class LearningTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        self.home = root / "home"
        self.project = root / "private-project"
        self.other = root / "private-project-other"
        self.review = root / "review"
        for directory in (self.home, self.project, self.other, self.review):
            directory.mkdir()
        home = patch.object(Path, "home", return_value=self.home)
        home.start()
        self.addCleanup(home.stop)
        self.source = self.project / ".mcp.json"
        self.copy = self.review / self.source.name
        self.source.write_bytes(RAW)

    def export(self, source, target):
        approval = heal.preview(source, target)["approval_sha256"]
        heal.export(source, target, approval=approval)
        return approval

    def cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = learning.main(["--project", str(self.project), *map(str, args)])
        return code, out.getvalue(), err.getvalue()

    def test_history_and_recommend_without_creating_store_or_copy(self):
        self.assertEqual(learning.history(self.project)["by_kind"], {"json": 0, "gemini": 0})
        report = learning.recommend(self.project, self.source, self.copy)
        self.assertEqual(report["preview_status"], "ready-for-review")
        self.assertEqual((report["status"], report["verified_examples"]), ("no-history", 0))
        self.assertFalse(self.copy.exists())
        self.assertEqual(self.source.read_bytes(), RAW)
        self.assertFalse((self.home / ".configward").exists())

    def test_cli_counts_verified_examples_and_redacts_values_paths_and_digests(self):
        digest = self.export(self.source, self.copy)
        for args, key, expected in (
            (("record", self.source, self.copy, "--approve", digest), "status", "recorded"),
            (("history",), "total", 1),
            (("recommend", self.source, self.copy), "status", "previously-verified"),
        ):
            with self.subTest(command=args[0]):
                code, out, err = self.cli(*args)
                self.assertEqual((code, err), (0, ""))
                self.assertEqual(json.loads(out)[key], expected)
                self.assertNotIn("private-fixture-command", out)
                self.assertNotIn("private-project", out)
                self.assertNotRegex(out, r"[a-f0-9]{64}")

    def test_distinct_content_not_path_or_number_of_verifications_counts_as_recurrence(self):
        digest = self.export(self.source, self.copy)
        learning.record(self.project, self.source, self.copy, approval=digest)
        second_source = self.project / "nested" / self.source.name
        second_copy = self.review / "nested" / self.copy.name
        second_source.parent.mkdir()
        second_copy.parent.mkdir()
        second_source.write_bytes(RAW)
        digest = self.export(second_source, second_copy)
        retry = learning.record(self.project, second_source, second_copy, approval=digest)
        self.assertEqual((retry["status"], retry["verified_examples"]), ("already-recorded", 1))
        second_source.write_bytes(RAW + b"\n")
        second_copy.unlink()
        digest = self.export(second_source, second_copy)
        learning.record(self.project, second_source, second_copy, approval=digest)
        report = learning.recommend(self.project, self.source, self.copy)
        self.assertEqual((report["status"], report["verified_examples"]), ("recurring", 2))

    def test_recurrence_is_scoped_to_project_and_configuration_kind(self):
        digest = self.export(self.source, self.copy)
        learning.record(self.project, self.source, self.copy, approval=digest)
        other_source = self.other / self.source.name
        other_source.write_bytes(RAW)
        other = learning.recommend(self.other, other_source, self.copy)
        self.assertEqual(other["status"], "no-history")
        for parent in (self.project, self.review):
            (parent / ".gemini").mkdir()
        source = self.project / ".gemini/settings.json"
        target = self.review / ".gemini/settings.json"
        # The very same input bytes are a different repair population in Gemini.
        source.write_bytes(RAW)
        self.assertEqual(learning.recommend(self.project, source, target)["status"], "no-history")
        digest = self.export(source, target)
        learning.record(self.project, source, target, approval=digest)
        self.assertEqual(learning.history(self.project)["by_kind"], {"json": 1, "gemini": 1})
        self.assertEqual(learning.history(self.other)["total"], 0)

    def test_stale_source_changed_copy_and_wrong_approval_cannot_seed_history(self):
        digest = self.export(self.source, self.copy)
        candidate = self.copy.read_bytes()
        for source, copy, approval in (
            (RAW + b" ", candidate, digest),
            (RAW, candidate + b" ", digest),
            (RAW, candidate, "invalid-approval"),
        ):
            self.source.write_bytes(source)
            self.copy.write_bytes(copy)
            code, out, err = self.cli("record", self.source, self.copy, "--approve", approval)
            self.assertEqual((code, out), (2, ""))
            self.assertNotIn("private-fixture-command", err)
            self.assertNotIn("private-project", err)
        self.assertFalse((self.home / ".configward").exists())

    def test_outside_project_sources_cannot_supply_or_query_evidence(self):
        source = self.other / self.source.name
        source.write_bytes(RAW)
        digest = self.export(source, self.copy)
        for args in (("record", source, self.copy, "--approve", digest),
                     ("recommend", source, self.copy)):
            with self.subTest(command=args[0]):
                self.assertEqual(self.cli(*args)[:2], (2, ""))
        self.assertFalse((self.home / ".configward").exists())

    def test_source_directory_link_cannot_import_another_projects_evidence(self):
        source = self.other / self.source.name
        source.write_bytes(RAW)
        link = self.project / "nested"
        try:
            link.symlink_to(self.other, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Directory symlinks unavailable.")
        linked_source = link / self.source.name
        digest = self.export(source, self.copy)
        self.assertEqual(self.cli("record", linked_source, self.copy, "--approve", digest)[:2], (2, ""))
        self.assertEqual(self.cli("recommend", linked_source, self.copy)[:2], (2, ""))
        self.assertFalse((self.home / ".configward").exists())

    def test_current_blocked_or_clean_preview_overrides_prior_evidence(self):
        digest = self.export(self.source, self.copy)
        learning.record(self.project, self.source, self.copy, approval=digest)
        self.copy.unlink()
        for raw, status in (
            (b'{"mcpServers":{"fixture":{"url":"http://example.invalid",}},}', "blocked"),
            (b'{"mcpServers":{}}', "no-repair-needed"),
        ):
            with self.subTest(status=status):
                self.source.write_bytes(raw)
                report = learning.recommend(self.project, self.source, self.copy)
                self.assertEqual(report["preview_status"], status)
                self.assertEqual((report["status"], report["verified_examples"]), ("no-match", 0))
                self.assertFalse(self.copy.exists())
                self.assertEqual(self.source.read_bytes(), raw)

    def test_legacy_project_notes_and_repair_history_remain_independent(self):
        memory.add(self.project, "fact", "Fixture", "Existing project note")
        with memory._connect(self.project) as connection:
            schema = list(connection.execute("SELECT name FROM sqlite_schema ORDER BY name"))
        self.assertEqual(learning.history(self.project)["total"], 0)
        with memory._connect(self.project) as connection:
            self.assertEqual(list(connection.execute("SELECT name FROM sqlite_schema ORDER BY name")), schema)
        digest = self.export(self.source, self.copy)
        learning.record(self.project, self.source, self.copy, approval=digest)
        notes = memory.context(self.project)
        self.assertEqual(notes["matched"], 1)
        self.assertEqual(notes["records"][0]["body"], "Existing project note")
        with memory._connect(self.project) as connection:
            row = connection.execute("SELECT * FROM learning_repairs_v1").fetchone()
            self.assertEqual(set(row.keys()), {"id", "kind", "source_sha256"})
            self.assertIsInstance(row["id"], int)
            self.assertEqual(row["source_sha256"], heal.preview(self.source, self.copy)["source_sha256"])

    def test_rolling_capacity_a_retry_does_not_refresh_insertion_order(self):
        examples = []
        for i in range(3):
            source = self.project / str(i) / self.source.name
            target = self.review / str(i) / self.copy.name
            source.parent.mkdir()
            target.parent.mkdir()
            source.write_bytes(RAW + b" " * i)
            examples.append((source, target, self.export(source, target)))

        def record(i):
            source, target, digest = examples[i]
            return learning.record(self.project, source, target, approval=digest)["status"]

        with patch.object(learning, "MAX_EXAMPLES", 2):
            self.assertEqual([record(0), record(1), record(0)], [
                "recorded", "recorded", "already-recorded",
            ])
            self.assertEqual(record(2), "recorded")
            self.assertEqual(record(1), "already-recorded")
            self.assertEqual(record(0), "recorded")
            self.assertEqual(learning.history(self.project)["total"], 2)

    def test_concurrent_recordings_of_the_same_verified_copy_count_once(self):
        digest = self.export(self.source, self.copy)
        barrier = threading.Barrier(2)

        def record():
            barrier.wait(timeout=10)
            return learning.record(self.project, self.source, self.copy, approval=digest)["status"]

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = [pool.submit(record) for _ in range(2)]
            self.assertCountEqual([task.result() for task in results], ["recorded", "already-recorded"])
        self.assertEqual(learning.history(self.project)["total"], 1)


if __name__ == "__main__":
    unittest.main()
