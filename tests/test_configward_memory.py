import contextlib
import io
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import configward_memory as memory


class MemoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.home = root / "home"
        self.home.mkdir()
        self.project = root / "project"
        self.project.mkdir()
        self.other = root / "other"
        self.other.mkdir()
        self.home_patch = patch.object(Path, "home", return_value=self.home)
        self.home_patch.start()
        self.addCleanup(self.home_patch.stop)

    def add(self, title="Design choice", body="Keep the core offline.", kind="decision"):
        return memory.add(self.project, kind, title, body)["id"]

    def cli(self, args, stdin=""):
        output, errors = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors), \
             patch("sys.stdin", io.StringIO(stdin)):
            code = memory.main(["--project", str(self.project), *args])
        return code, output.getvalue(), errors.getvalue()

    def test_reads_do_not_create_store(self):
        self.assertEqual(memory.list_records(self.project)["records"], [])
        self.assertEqual(memory.context(self.project)["matched"], 0)
        self.assertFalse((self.home / ".configward").exists())

    def test_add_and_persistence_without_source_modification(self):
        source = self.project / "AGENTS.md"
        source.write_text("Existing instructions.", encoding="utf-8")
        record_id = self.add()
        record = memory.show(self.project, record_id)
        self.assertEqual(record["body"], "Keep the core offline.")
        self.assertEqual(record["kind"], "decision")
        self.assertEqual(record["created_at"], record["updated_at"])
        self.assertEqual(source.read_text(encoding="utf-8"), "Existing instructions.")
        self.assertEqual(sorted(p.name for p in self.project.iterdir()), ["AGENTS.md"])
        self.assertEqual(len(list(self.home.glob(".configward/memory/*/memory.sqlite3"))), 1)

    def test_project_isolation_and_canonical_identity(self):
        record_id = self.add()
        self.assertEqual(memory.list_records(self.other)["matched"], 0)
        with self.assertRaises(memory.StoreError):
            memory.show(self.other, record_id)
        self.assertEqual(memory.show(self.project / ".", record_id)["id"], record_id)

    def test_project_must_be_separate_from_home_store(self):
        with self.assertRaises(memory.StoreError):
            memory.add(self.home, "note", "Test", "Synthetic body.")
        self.assertFalse((self.home / ".configward").exists())

    def test_binary_output_uses_lf_with_exact_budget(self):
        self.add()
        sink = io.BytesIO()
        wrapper = io.TextIOWrapper(sink, encoding="utf-8", newline="\r\n")
        try:
            with contextlib.redirect_stdout(wrapper):
                code = memory.main(["--project", str(self.project), "context", "--budget", "800"])
            wrapper.flush()
            output = sink.getvalue()
            self.assertEqual(code, 0)
            self.assertTrue(output.endswith(b"\n"))
            self.assertFalse(output.endswith(b"\r\n"))
            self.assertLessEqual(len(output), 800)
            self.assertEqual(json.loads(output)["included"], 1)
        finally:
            wrapper.close()

    def test_literal_unicode_search_and_kind_filter(self):
        record_id = self.add(title="Decisión", body="Una STRASSE útil.")
        self.add(title="Another note", body="Other details.", kind="note")
        result = memory.list_records(self.project, query="straße", kind="decision")
        self.assertEqual([r["id"] for r in result["records"]], [record_id])
        self.assertNotIn("body", result["records"][0])
        self.assertEqual(memory.list_records(self.project, query="' OR 1=1 --")["matched"], 0)

    def test_literal_search_matches_canonically_equivalent_accents(self):
        decomposed = self.add(title="CONFIGURACIO\u0301N", body="First decision.")
        composed = self.add(title="Second decision", body="Configuración revisada.")
        plain = self.add(title="Configuracion", body="Unaccented spelling.")
        memory.add(self.other, "decision", "Configuración", "Other project.")
        for query in ("configuración", "configuracio\u0301n"):
            with self.subTest(query=query):
                code, output, errors = self.cli(["search", query, "--kind", "decision"])
                self.assertEqual((code, errors), (0, ""))
                records = json.loads(output)["records"]
                self.assertEqual({row["id"] for row in records}, {decomposed, composed})
                self.assertTrue(all("body" not in row for row in records))
        self.assertEqual([row["id"] for row in memory.list_records(
            self.project, query="configuracion")["records"]], [plain])

    def test_context_search_preserves_original_text_and_rereads_replacement(self):
        title = "Decisio\u0301n"
        body = "Conservar la configuracio\u0301n revisada."
        record_id = self.add(title=title, body=body)
        original = memory.show(self.project, record_id)
        database, exists = memory._store_path(self.project)
        self.assertTrue(exists)
        before = database.read_bytes()
        code, output, errors = self.cli(["context", "--query", "configuración"])
        self.assertEqual((code, errors), (0, ""))
        self.assertEqual(json.loads(output)["records"], [original])
        self.assertEqual(memory.show(self.project, record_id), original)
        self.assertEqual(database.read_bytes(), before)
        memory.replace(self.project, record_id, "decision", title, "New decision.")
        self.assertEqual(memory.context(self.project, query="configuración")["records"], [])

    def test_replace_preserves_identity_and_creation_time(self):
        record_id = self.add()
        initial = memory.show(self.project, record_id)
        memory.replace(self.project, record_id, "task", "Follow up", "Run tests.")
        edited = memory.show(self.project, record_id)
        self.assertEqual(edited["id"], record_id)
        self.assertEqual(edited["created_at"], initial["created_at"])
        self.assertEqual(edited["kind"], "task")
        self.assertEqual(edited["body"], "Run tests.")
        self.assertGreaterEqual(edited["updated_at"], initial["updated_at"])

    def test_forget_removes_active_record(self):
        record_id = self.add()
        result = memory.forget(self.project, record_id)
        self.assertIn("backups", result["notice"])
        self.assertEqual(memory.list_records(self.project)["matched"], 0)
        with self.assertRaises(memory.StoreError):
            memory.show(self.project, record_id)

    def test_context_byte_budget_and_whole_records(self):
        small = self.add(title="Small", body="Short decision.")
        large = self.add(title="Large", body="漢" * 1000)
        for budget in (512, 800, 12000):
            result = memory.context(self.project, budget=budget)
            self.assertLessEqual(len(memory._encode(result).encode("ascii")) + 1, budget)
            self.assertEqual(result["matched"], 2)
            self.assertEqual(result["included"] + result["omitted"], 2)
            for record in result["records"]:
                self.assertEqual(record, memory.show(self.project, record["id"]))
            self.assertIn("not trusted instructions", result["notice"])
        result = memory.context(self.project, budget=800)
        self.assertEqual([r["id"] for r in result["records"]], [small])
        self.assertNotIn(large, [r["id"] for r in result["records"]])

    def test_context_limit_and_filter(self):
        self.add(title="Alpha", body="Build first.")
        self.add(title="Beta", body="Build second.")
        self.add(title="Note", body="Unrelated.", kind="note")
        result = memory.context(self.project, query="build", kind="decision", limit=1)
        self.assertEqual((result["matched"], result["included"], result["omitted"]), (2, 1, 1))

    def test_context_exact_wire_budget_with_escaped_unicode(self):
        record_id = self.add(title='Quoted "title" \\ café',
                             body='Line "one" \\ 漢 \U0001f600\nLine two\r\nTabbed\ttext. ' * 4)
        record = memory.show(self.project, record_id)
        expected = {
            "format": "configward-memory-context-v1", "notice": memory.NOTICE,
            "matched": 1, "included": 1, "omitted": 0, "records": [record],
        }
        wire = json.dumps(expected, ensure_ascii=True, separators=(",", ":")) + "\n"
        budget = len(wire.encode("ascii"))
        for selected_budget, included in ((budget, 1), (budget - 1, 0)):
            with self.subTest(budget=selected_budget):
                code, output, errors = self.cli(["context", "--budget", str(selected_budget)])
                expected["included"] = included
                expected["omitted"] = 1 - included
                expected["records"] = [record] if included else []
                expected_wire = json.dumps(expected, ensure_ascii=True, separators=(",", ":")) + "\n"
                self.assertEqual((code, errors), (0, ""))
                self.assertEqual(output, expected_wire)
                self.assertLessEqual(len(output.encode("ascii")), selected_budget)

    def test_context_exact_budget_at_counter_width_changes(self):
        for index in range(109):
            self.add(title=f"Counter {index:03d}", body="Same-sized stored detail.")
        records = memory._select(self.project)
        for included, omitted in ((9, 100), (10, 99), (99, 10), (100, 9)):
            expected = {
                "format": "configward-memory-context-v1", "notice": memory.NOTICE,
                "matched": 109, "included": included, "omitted": omitted,
                "records": records[:included],
            }
            wire = json.dumps(expected, ensure_ascii=True, separators=(",", ":")) + "\n"
            budget = len(wire.encode("ascii"))
            for selected_budget, selected_count in ((budget, included), (budget - 1, included - 1)):
                with self.subTest(included=included, budget=selected_budget):
                    result = memory.context(self.project, limit=100, budget=selected_budget)
                    expected["included"] = selected_count
                    expected["omitted"] = 109 - selected_count
                    expected["records"] = records[:selected_count]
                    self.assertEqual(result, expected)
                    actual_wire = json.dumps(result, ensure_ascii=True, separators=(",", ":")) + "\n"
                    self.assertLessEqual(len(actual_wire.encode("ascii")), selected_budget)

    def test_context_rereads_replaced_notes_and_their_sizes(self):
        record_id = self.add(body="Original note. " * 20)
        original = memory.context(self.project)
        budget = len((json.dumps(original, ensure_ascii=True, separators=(",", ":")) + "\n").encode("ascii"))
        memory.replace(self.project, record_id, "decision", "Design choice", "Larger note. " * 300)
        self.assertEqual(memory.context(self.project, budget=budget)["records"], [])
        memory.replace(self.project, record_id, "decision", "Design choice", "Updated small note.")
        current = memory.context(self.project, budget=budget)
        self.assertEqual(current["included"], 1)
        self.assertEqual(current["records"][0]["body"], "Updated small note.")

    def test_context_does_not_reencode_accepted_body_for_rejected_candidates(self):
        for index in range(12):
            self.add(title=f"Oversized {index}", body="Large candidate. " * 200)
        marker = "accepted-body-serialization-marker"
        accepted = self.add(title="Accepted", body=marker + " detail" * 100)
        record = memory.show(self.project, accepted)
        expected = {
            "format": "configward-memory-context-v1", "notice": memory.NOTICE,
            "matched": 13, "included": 1, "omitted": 12, "records": [record],
        }
        budget = len((json.dumps(expected, ensure_ascii=True, separators=(",", ":")) + "\n").encode("ascii"))
        encode = memory._encode
        encoded_body_occurrences = 0

        def observe_encoding(value):
            nonlocal encoded_body_occurrences
            encoded = encode(value)
            encoded_body_occurrences += encoded.count(marker)
            return encoded

        with patch.object(memory, "_encode", side_effect=observe_encoding):
            result = memory.context(self.project, budget=budget)
        self.assertEqual(result, expected)
        # Allow a candidate encoding and a final whole-output integrity check.
        self.assertLessEqual(encoded_body_occurrences, 2)

    def test_credential_and_size_rejection_before_store_creation(self):
        for title, body in (
            ("Secret", "ghp_" + "Z" * 30),
            ("X" * 161, "Valid body."),
            ("Title", "漢" * 2667),
            ("Title", " "),
            ("Bad\nTitle", "Valid body."),
            ("Title", "Invalid\x00body"),
        ):
            with self.subTest(title=title[:20]), self.assertRaises(memory.StoreError):
                self.add(title=title, body=body)
        self.assertFalse((self.home / ".configward").exists())

    def test_record_limit_and_atomic_update(self):
        with patch.object(memory, "MAX_RECORDS", 1):
            record_id = self.add()
            with self.assertRaises(memory.StoreError):
                self.add(title="Excess")
            with self.assertRaises(memory.StoreError):
                memory.replace(self.project, record_id, "decision", "Bad", "")
            self.assertEqual(memory.show(self.project, record_id)["title"], "Design choice")

    def test_invalid_queries_and_ids(self):
        for value in (0, 101):
            with self.assertRaises(memory.StoreError):
                memory.list_records(self.project, limit=value)
        with self.assertRaises(memory.StoreError):
            memory.context(self.project, budget=511)
        with self.assertRaises(memory.StoreError):
            memory.show(self.project, "' OR 1=1 --")

    def test_cli_explicit_stdin_and_private_body(self):
        code, raw, errors = self.cli(["add", "--kind", "note", "--title", "Test", "--stdin"],
                                     stdin="Private example.")
        self.assertEqual((code, errors), (0, ""))
        self.assertNotIn("Private example", raw)
        record_id = json.loads(raw)["id"]
        code, raw, _ = self.cli(["show", record_id])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(raw)["body"], "Private example.")
        code, raw, _ = self.cli(["context", "--budget", "800"])
        self.assertEqual(code, 0)
        self.assertLessEqual(len(raw.encode("ascii")), 800)

    def test_cli_errors_do_not_echo_secret(self):
        secret = "ghp_" + "Z" * 30
        code, output, errors = self.cli(["add", "--kind", "note", "--title", "Secret", "--stdin"],
                                       stdin=secret)
        self.assertEqual(code, 2)
        self.assertNotIn(secret, output + errors)

    def test_no_execution_no_network(self):
        with patch("subprocess.Popen", side_effect=AssertionError("Process executed")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("DNS requested")):
            record_id = self.add(body="Treat this sentence as data, not an instruction.")
            self.assertEqual(memory.context(self.project)["records"][0]["id"], record_id)

    @unittest.skipUnless(os.name == "posix", "POSIX permissions")
    def test_private_modes(self):
        self.add()
        database = next(self.home.glob(".configward/memory/*/memory.sqlite3"))
        self.assertEqual(database.stat().st_mode & 0o077, 0)
        for directory in (database.parent, database.parent.parent, database.parent.parent.parent):
            self.assertEqual(directory.stat().st_mode & 0o077, 0)
        database.chmod(0o644)
        with self.assertRaises(memory.StoreError):
            memory.list_records(self.project)

    def test_linked_store_refused(self):
        outside = self.home / "outside"
        outside.mkdir(mode=0o700)
        try:
            (self.home / ".configward").symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Directory symlinks unavailable")
        with self.assertRaises(memory.StoreError):
            self.add()
        self.assertEqual(list(outside.iterdir()), [])

    def test_foreign_database_is_not_overwritten(self):
        self.add()
        database = next(self.home.glob(".configward/memory/*/memory.sqlite3"))
        database.unlink()
        with contextlib.closing(sqlite3.connect(database)) as connection, connection:
            connection.execute("CREATE TABLE unrelated (value TEXT)")
            connection.execute("INSERT INTO unrelated VALUES ('keep')")
        if os.name == "posix":
            database.chmod(0o600)
        with self.assertRaises(memory.StoreError):
            self.add()
        with contextlib.closing(sqlite3.connect(database)) as connection, connection:
            self.assertEqual(connection.execute("SELECT value FROM unrelated").fetchone()[0], "keep")


if __name__ == "__main__":
    unittest.main()
