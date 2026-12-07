"""Local semantic memory contracts with synthetic encoders; no model downloads."""

import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

import configward_memory as memory
import configward_semantic as semantic


class SyntheticEncoder:
    """Hand-authored vectors test ranking mechanics, not real NLP quality."""

    def encode_query(self, texts, **kwargs):
        return [[1.0, 0.0] for _ in texts]

    def encode_document(self, texts, **kwargs):
        return [[1.0, 0.0] if "avoid repeated instructions" in text
                else [0.6, 0.8] if "compact" in text
                else [0.0, 1.0] for text in texts]


class SemanticTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        self.home = root / "home"
        self.project = root / "project"
        self.other = root / "other"
        self.model = root / "model"
        for path in (self.home, self.project, self.other, self.model):
            path.mkdir()
        (self.model / "modules.json").write_text("[]", encoding="utf-8")
        home = patch.object(Path, "home", return_value=self.home)
        home.start()
        self.addCleanup(home.stop)

    def add(self, title, body, kind="decision", project=None):
        return memory.add(project or self.project, kind, title, body)["id"]

    def retrieve(self, **kwargs):
        project = kwargs.pop("project", self.project)
        query = kwargs.pop("query", "lower token usage")
        with patch.object(semantic, "_load_model", return_value=SyntheticEncoder()):
            return semantic.retrieve(project, query, self.model, **kwargs)

    def test_rank_semantic_fixture_without_literal_match_and_hide_body(self):
        first = self.add("Guidance", "avoid repeated instructions")
        second = self.add("Short context", "compact")
        self.add("Unrelated", "Choose blue.")
        self.assertEqual(memory.list_records(self.project, query="lower token usage")["matched"], 0)
        result = self.retrieve()
        self.assertEqual([r["id"] for r in result["records"]], [first, second])
        self.assertEqual([r["score"] for r in result["records"]], [1.0, 0.6])
        self.assertEqual((result["considered"], result["matched"], result["included"]), (3, 2, 2))
        self.assertNotIn("avoid repeated instructions", json.dumps(result))
        self.assertNotIn("lower token usage", json.dumps(result))

    def test_long_record_chunks_and_exact_tie_order(self):
        first = self.add("Long", "x" * 1700 + " avoid repeated instructions")
        second = self.add("Short", "avoid repeated instructions")
        self.assertEqual([r["id"] for r in self.retrieve()["records"]], sorted([first, second]))
        record = memory.show(self.project, first)
        chunks = list(semantic._chunks(record))
        self.assertGreater(len(chunks), 1)
        self.assertIn("avoid repeated instructions", chunks[-1])

    def test_project_kind_filter_and_no_store_initialization(self):
        self.add("Relevant", "avoid repeated instructions", project=self.other)
        with patch.object(semantic, "_load_model", side_effect=AssertionError("Unexpected load")):
            result = semantic.retrieve(self.project, "tokens", self.model)
        self.assertEqual(result["considered"], 0)
        self.assertEqual(len(list(self.home.glob(".configward/memory/*/memory.sqlite3"))), 1)
        wanted = self.add("Decision", "avoid repeated instructions")
        self.add("Note", "avoid repeated instructions", kind="note")
        self.assertEqual([r["id"] for r in self.retrieve(kind="decision")["records"]], [wanted])

    def test_empty_store_does_not_create_directory_or_load_model(self):
        with patch.object(semantic, "_load_model", side_effect=AssertionError("Unexpected load")):
            report = semantic.retrieve(self.project, "tokens", self.model)
        self.assertEqual(report["records"], [])
        self.assertFalse((self.home / ".configward").exists())

    def test_context_budget_whole_records_and_omissions(self):
        self.add("Large", "avoid repeated instructions " + "漢" * 1700)
        small = self.add("Small", "compact")
        for budget in (512, 800, 12000):
            report = self.retrieve(include_context=True, budget=budget)
            self.assertLessEqual(len(memory._encode(report)) + 1, budget)
            self.assertEqual(report["included"] + report["omitted"], 2)
            for item in report["records"]:
                self.assertEqual({k: v for k, v in item.items() if k != "score"},
                                 memory.show(self.project, item["id"]))
        self.assertEqual([r["id"] for r in self.retrieve(include_context=True, budget=800)["records"]], [small])
        self.assertEqual(self.retrieve(min_score=0.8)["matched"], 1)
        self.assertEqual(self.retrieve(limit=1)["omitted"], 1)

    def test_replace_and_forget_take_effect_without_stale_index(self):
        record = self.add("Original", "avoid repeated instructions")
        self.assertEqual(self.retrieve()["matched"], 1)
        memory.replace(self.project, record, "decision", "Revised", "Unrelated.")
        self.assertEqual(self.retrieve()["matched"], 0)
        memory.replace(self.project, record, "decision", "Revised again", "compact")
        self.assertEqual(self.retrieve()["matched"], 1)
        memory.forget(self.project, record)
        self.assertEqual(self.retrieve()["matched"], 0)

    def test_invalid_queries_limits_thresholds_and_model_paths(self):
        for options in ({"query": "ghp_" + "Z" * 30}, {"query": " "},
                        {"limit": True}, {"limit": 101}, {"budget": 511},
                        {"min_score": float("nan")}, {"min_score": -0.1},
                        {"min_score": True}):
            with self.subTest(options=list(options)), self.assertRaises(memory.StoreError):
                self.retrieve(**options)
        with self.assertRaises(memory.StoreError):
            semantic.retrieve(self.project, "tokens", "remote/model")
        with self.assertRaises(memory.StoreError):
            semantic.retrieve(self.project, "tokens", self.other)

    def test_invalid_vector_shapes_values_and_provider_errors_are_refused(self):
        self.add("Relevant", "avoid repeated instructions")
        for vector in ([0, 0], [1, 0, 0], [float("inf"), 1], ["invalid", 1], []):
            fake = Mock()
            fake.encode_query.return_value = [[1, 0]]
            fake.encode_document.return_value = [vector]
            with patch.object(semantic, "_load_model", return_value=fake):
                with self.assertRaises(memory.StoreError):
                    semantic.retrieve(self.project, "tokens", self.model)
        fake = Mock()
        fake.encode_query.side_effect = ValueError("private query")
        with patch.object(semantic, "_load_model", return_value=fake):
            with self.assertRaisesRegex(memory.StoreError, "inference failed") as error:
                semantic.retrieve(self.project, "tokens", self.model)
            self.assertNotIn("private query", str(error.exception))

    def test_local_model_loader_flags_and_lazy_dependency(self):
        constructor = Mock(return_value=SyntheticEncoder())
        module = types.SimpleNamespace(SentenceTransformer=constructor)
        with patch.dict(sys.modules, {"sentence_transformers": module}):
            self.assertIsInstance(semantic._load_model(self.model), SyntheticEncoder)
        constructor.assert_called_once_with(str(self.model), device="cpu",
                                            local_files_only=True, trust_remote_code=False,
                                            token=False, model_kwargs={"use_safetensors": True})
        with patch.dict(sys.modules, {"sentence_transformers": None}):
            with self.assertRaisesRegex(memory.StoreError, "optional semantic dependency"):
                semantic._load_model(self.model)

    def test_cli_budget_and_no_database_mutation(self):
        self.add("Decision", "avoid repeated instructions")
        path = next(self.home.glob(".configward/memory/*/memory.sqlite3"))
        before = path.read_bytes()
        output = io.StringIO()
        with patch.object(semantic, "_load_model", return_value=SyntheticEncoder()), \
                contextlib.redirect_stdout(output):
            code = semantic.main(["--project", str(self.project), "--model-dir", str(self.model),
                                  "context", "lower token usage", "--budget", "800"])
        self.assertEqual(code, 0)
        self.assertLessEqual(len(output.getvalue().encode("ascii")), 800)
        self.assertEqual(json.loads(output.getvalue())["format"], semantic.CONTEXT_FORMAT)
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(list(self.project.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
