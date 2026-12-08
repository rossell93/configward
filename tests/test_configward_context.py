"""Context intelligence tests use synthetic memory and local tokenizers only."""

import contextlib
import copy
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import configward_context as context
import configward_memory as memory
import configward_runtime as runtime
import configward_semantic as semantic
import configward_token_pack as token_pack
import configward_workflow as workflow


class CharacterTokenizer:
    """Synthetic token counter; not a provider tokenizer."""
    def encode(self, text, *, add_special_tokens):
        if add_special_tokens:
            raise AssertionError("Unexpected special tokens")
        return type("Encoding", (), {"ids": range(len(text))})()


class SyntheticEncoder:
    """Hand-authored semantic scores; not measured language quality."""
    def encode_query(self, texts, **kwargs):
        return [[1.0, 0.0] for _ in texts]

    def encode_document(self, texts, **kwargs):
        return [[1.0, 0.0] if "related" in context._terms(text) else [0.0, 1.0]
                for text in texts]


class ContextTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.home = self.root / "home"
        self.project = self.root / "project"
        self.other = self.root / "other"
        self.model = self.root / "model"
        for path in (self.home, self.project, self.other, self.model):
            path.mkdir()
        (self.model / "modules.json").write_text("[]", encoding="utf-8")
        home = patch.object(Path, "home", return_value=self.home)
        home.start()
        self.addCleanup(home.stop)
        self.tokenizer = self.root / "tokenizer.json"
        self.fake_digest = "a" * 64
        self.actual_loader = token_pack._load_tokenizer
        fake = patch.object(token_pack, "_load_tokenizer",
                            return_value=(CharacterTokenizer(), self.fake_digest))
        self.load = fake.start()
        self.addCleanup(fake.stop)
        self.plan = workflow.new_plan("Review a synthetic task", acceptance=["Explain the risks."])

    def add(self, title, body, kind="decision", project=None):
        return memory.add(project or self.project, kind, title, body)["id"]

    def prepare(self, query="needle", **kwargs):
        return context.prepare(self.plan, "task-1", self.project, query, self.tokenizer,
                               prompt_budget=kwargs.pop("prompt_budget", 262144), **kwargs)

    def extract(self, report):
        return context.extract(self.plan, "task-1", report, self.tokenizer)

    @staticmethod
    def included(report):
        return [r["id"] for r in report["payload"]["records"]]

    @staticmethod
    def reasons(report):
        return {r["id"]: r["reason"] for r in report["decisions"]}

    def test_explicit_project_filter_and_literal_word_relevance(self):
        selected = self.add("Guidance", "needle and useful details")
        self.add("Other", "needles and unrelated material")
        self.add("Different project", "needle", project=self.other)
        self.add("Wrong kind", "needle", kind="note")
        report = self.prepare(kind="decision")
        self.assertEqual(self.included(report), [selected])
        self.assertEqual(report["considered_records"], 2)
        self.assertEqual(report["eligible_candidates"], 1)
        self.assertEqual(report["method"], "lexical")
        self.assertNotIn("Different project", json.dumps(report))

    def test_canonically_equivalent_query_and_record_retrieve_original_text(self):
        title = "CONFIGURACIO\u0301N"
        body = "Gestión de memoria"
        record = self.add(title, body)
        self.add("CONFIGURACION", "Unrelated plain spelling")
        for query in ("configuración", "gestio\u0301n"):
            with self.subTest(query=query):
                report = self.prepare(query=query)
                self.assertEqual(self.included(report), [record])
                self.assertEqual(report["payload"]["records"][0]["title"], title)
                self.assertEqual(report["payload"]["records"][0]["body"], body)
                payload = json.loads(self.extract(report))
                self.assertEqual(payload["records"], report["payload"]["records"])

    def test_canonical_matching_preserves_distinct_records_and_accents(self):
        first = self.add("Café", "needle")
        second = self.add("Cafe\u0301", "needle")
        plain = self.add("Cafe", "needle")
        report = self.prepare(query="CAFÉ", dedupe=True)
        self.assertEqual(set(self.included(report)), {first, second})
        self.assertEqual(report["eligible_candidates"], 2)
        self.assertEqual({row["title"] for row in report["payload"]["records"]},
                         {"Café", "Cafe\u0301"})
        self.assertEqual(self.included(self.prepare(query="cafe")), [plain])

    def test_hybrid_fuses_lexical_and_semantic_rankings(self):
        lexical = self.add("Literal", "needle")
        meaning = self.add("Meaning", "related")
        both = self.add("Combined", "needle related")
        self.add("Unrelated", "something else")
        with patch.object(semantic, "_load_model", return_value=SyntheticEncoder()) as load:
            report = self.prepare(model_dir=self.model)
        load.assert_called_once_with(self.model.resolve())
        self.assertEqual(report["method"], "hybrid")
        self.assertEqual(self.included(report)[0], both)
        self.assertEqual(set(self.included(report)), {lexical, meaning, both})
        decisions = {row["id"]: row for row in report["decisions"]}
        self.assertIsNone(decisions[meaning]["lexical_rank"])
        self.assertIsNone(decisions[lexical]["semantic_rank"])

    def test_mandatory_records_outside_query_are_preserved(self):
        required = self.add("Policy", "Never store private credentials.")
        match = self.add("Relevant", "needle")
        report = self.prepare(keep=[required])
        self.assertEqual(self.included(report), [required, match])
        self.assertEqual(self.reasons(report)[required], "mandatory")
        self.assertEqual(report["mandatory_ids"], [required])
        with self.assertRaises(memory.StoreError):
            self.prepare(keep=[required], kind="fact")
        other = self.add("Other", "needle", project=self.other)
        with self.assertRaises(memory.StoreError):
            self.prepare(keep=[other])

    def test_opt_in_exact_deduplication_preserves_all_mandatory_ids(self):
        first = self.add("Guidance", "needle")
        second = self.add("Guidance", "needle")
        duplicate = self.add("Guidance", "needle")
        different = self.add("Guidance", "needle additional detail")
        other_kind = self.add("Guidance", "needle", kind="note")
        self.assertEqual(len(self.included(self.prepare())), 5)
        report = self.prepare(keep=[first, second], dedupe=True)
        self.assertEqual(set(self.included(report)), {first, second, different, other_kind})
        self.assertEqual(self.reasons(report)[duplicate], "exact-duplicate")
        self.assertEqual(report["omitted_candidates"], 1)

    def test_query_coverage_prefers_complementary_records_under_record_limit(self):
        first = self.add("alpha beta", "alpha beta")
        repeated = self.add("Other", "alpha beta")
        complementary = self.add("Gamma", "gamma")
        query = "alpha beta gamma"
        baseline = self.prepare(query=query, limit=2)
        self.assertEqual(self.included(baseline), [first, repeated])
        self.assertNotIn("query_coverage", baseline)
        report = self.prepare(query=query, limit=2, prefer_coverage=True)
        self.assertEqual(self.included(report), [first, complementary])
        self.assertEqual(report["query_coverage"], {
            "strategy": "prefer-uncovered-lexical-terms",
            "distinct_terms": 3, "covered_terms": 3})
        self.assertEqual(self.reasons(report)[repeated], "record-limit")
        self.assertEqual(report, self.prepare(query=query, limit=2, prefer_coverage=True))
        self.assertEqual(json.loads(self.extract(report)), report["payload"])

    def test_query_coverage_preserves_pins_and_counts_only_selected_records(self):
        first = self.add("alpha beta", "alpha beta")
        pinned = self.add("Other", "alpha beta")
        complementary = self.add("Gamma", "gamma")
        query = "alpha beta gamma"
        report = self.prepare(query=query, keep=[pinned], limit=2, prefer_coverage=True)
        self.assertEqual(self.included(report), [pinned, complementary])
        self.assertEqual(self.reasons(report)[pinned], "mandatory")
        self.assertEqual(self.reasons(report)[first], "record-limit")
        self.assertEqual(report["query_coverage"]["covered_terms"], 3)
        report = self.prepare(query=query, keep=[pinned], limit=1, prefer_coverage=True)
        self.assertEqual(report["query_coverage"]["covered_terms"], 2)

    def test_query_coverage_skips_oversized_record_without_counting_its_terms(self):
        first = self.add("alpha beta", "alpha beta")
        complementary = self.add("Gamma", "gamma")
        query = "alpha beta gamma"
        baseline = self.prepare(query=query, limit=2, prefer_coverage=True)
        oversized = self.add("alpha beta gamma", "alpha beta gamma " + "x" * 5000)
        report = self.prepare(query=query, limit=2, prefer_coverage=True,
                              context_budget=baseline["context_bytes"])
        self.assertEqual(self.included(report), [first, complementary])
        self.assertEqual(self.reasons(report)[oversized], "context-byte-budget")
        self.assertEqual(report["query_coverage"]["covered_terms"], 3)
        report = self.prepare(query=query, limit=1, prefer_coverage=True,
                              context_budget=baseline["context_bytes"])
        self.assertEqual(self.included(report), [first])
        self.assertEqual(report["query_coverage"]["covered_terms"], 2)

    def test_query_coverage_retains_semantic_fallback(self):
        lexical = self.add("Literal", "needle")
        meaning = self.add("Meaning", "related")
        with patch.object(semantic, "_load_model", return_value=SyntheticEncoder()):
            report = self.prepare(model_dir=self.model, prefer_coverage=True)
        self.assertEqual(self.included(report), [lexical, meaning])
        self.assertEqual(report["query_coverage"]["covered_terms"], 1)

    def test_complete_prompt_budget_skips_large_match_and_keeps_small_one(self):
        small = self.add("Small", "needle")
        baseline = self.prepare()
        large = self.add("needle", "needle " + "x" * 5000)
        report = self.prepare(prompt_budget=baseline["prompt_tokens"])
        self.assertEqual(self.included(report), [small])
        self.assertEqual(self.reasons(report)[large], "prompt-token-budget")
        self.assertEqual(report["prompt_tokens"], baseline["prompt_tokens"])

    def test_byte_budget_measures_exact_serialization_of_unicode(self):
        small = self.add("Small", "needle café 汉字")
        baseline = self.prepare()
        large = self.add("needle", "needle " + "漢" * 1500)
        report = self.prepare(context_budget=baseline["context_bytes"])
        self.assertEqual(self.included(report), [small])
        self.assertEqual(self.reasons(report)[large], "context-byte-budget")
        wire = self.extract(report)
        self.assertEqual(len(wire.encode("ascii")), report["context_bytes"])
        self.assertLessEqual(report["context_bytes"], runtime.MAX_CONTEXT)
        self.assertEqual(hashlib.sha256(wire.encode("ascii")).hexdigest(), report["context_sha256"])

    def test_coverage_reuses_lexical_normalization_for_every_record(self):
        pinned = self.add("Required outside query", "preserve this policy")
        for i in range(10):
            self.add("Record " + str(i), "needle café record " + str(i))
        self.add("Irrelevant title", "unrelated content")
        records = memory._select(self.project)
        query = "needle café"
        with patch.object(context, "_words", wraps=context._words) as words:
            report = self.prepare(query, keep=[pinned], prefer_coverage=True)
        calls = [call.args[0] for call in words.call_args_list]
        for record in records:
            self.assertEqual(calls.count(record["title"]), 1)
            self.assertEqual(calls.count(record["body"]), 1)
        self.assertEqual(words.call_count, 27)  # 24 record fields + 3 query passes
        self.assertEqual(report["included_records"], 11)
        self.assertEqual(report["query_coverage"]["covered_terms"], 2)
        self.assertEqual(self.included(report)[0], pinned)

    def test_single_rank_preserves_order_without_fraction_fusion(self):
        records = [{"id": f"{i:032x}", "title": "needle café" if i % 2 else "other",
                    "body": "needle related"} for i in range(512)]
        expected = context._lexical(records, "needle")
        with patch.object(context, "Fraction", side_effect=AssertionError("Redundant rank fusion")):
            order, lexical, meaning = context._rank(records, "needle", encoder=None, min_score=0.25)
            self.assertEqual(order, expected)
            self.assertEqual(lexical, {identifier: rank for rank, identifier in enumerate(expected, 1)})
            self.assertEqual(meaning, {})
            # A semantic-only result is already ranked by the semantic engine.
            semantic_order = list(reversed(records[:3]))
            with patch.object(semantic, "_rank", return_value=[(0.9, record) for record in semantic_order]):
                order, lexical, meaning = context._rank(records, "absent", encoder=object(), min_score=0.25)
            self.assertEqual(order, [r["id"] for r in semantic_order])
            self.assertEqual(lexical, {})
            self.assertEqual(meaning, {r["id"]: i for i, r in enumerate(semantic_order, 1)})

    def test_candidate_serialization_work_count_and_exact_prompt_equivalence(self):
        pinned = self.add("Required policy", "Preserve the complete reviewed record.")
        for i in range(8):
            self.add("Synthetic record " + str(i), 'needle "quoted" café')
        baseline = self.prepare(keep=[pinned], prefer_coverage=True)
        large = self.add("needle", "needle " + "漢" * 1500)
        options = dict(keep=[pinned], prefer_coverage=True,
                       context_budget=baseline["context_bytes"])

        # Reference the former duplicate serialization of candidates that
        # fit the byte budget. The initial envelope already used one wire.
        original_measure_wire = context._measure_wire
        calls = 0

        def reference_measure(packet, wire, tokenizer):
            nonlocal calls
            calls += 1
            if calls > 1:
                wire = context._wire(json.loads(wire))
            return original_measure_wire(packet, wire, tokenizer)

        with patch.object(context, "_wire", wraps=context._wire) as encode, \
             patch.object(context, "_measure_wire", side_effect=reference_measure), \
             patch.object(context, "_count", wraps=context._count) as count:
            reference = self.prepare(**options)
            self.assertEqual(encode.call_count, 18)
            self.assertEqual(count.call_count, 10)
        with patch.object(context, "_wire", wraps=context._wire) as encode, \
             patch.object(context, "_count", wraps=context._count) as count, \
             patch("subprocess.Popen", side_effect=AssertionError("Process launched")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("Network requested")):
            actual = self.prepare(**options)
            self.assertEqual(encode.call_count, 10)
            self.assertEqual(count.call_count, 10)
        self.assertEqual(actual, reference)
        self.assertEqual(self.included(actual), self.included(baseline))
        self.assertEqual(self.reasons(actual)[large], "context-byte-budget")
        self.assertEqual(actual["prompt_sha256"], baseline["prompt_sha256"])
        self.assertEqual(actual["context_sha256"], baseline["context_sha256"])
        self.assertEqual(self.extract(actual), self.extract(baseline))
        print("Context serialization: 18 -> 10 calls; identical report and token counts")

    def test_token_rejected_candidate_uses_the_same_checked_wire(self):
        small = self.add("Small", "needle")
        baseline = self.prepare()
        large = self.add("needle", "needle " + "x" * 5000)
        with patch.object(context, "_wire", wraps=context._wire) as encode, \
             patch.object(context, "_count", wraps=context._count) as count:
            report = self.prepare(prompt_budget=baseline["prompt_tokens"])
            self.assertEqual(encode.call_count, 3)
            self.assertEqual(count.call_count, 4)
        self.assertEqual(self.included(report), [small])
        self.assertEqual(self.reasons(report)[large], "prompt-token-budget")
        self.assertEqual(report["prompt_sha256"], baseline["prompt_sha256"])
        self.assertEqual(self.extract(report), self.extract(baseline))

    def test_empty_envelope_and_mandatory_overflow_are_refused(self):
        with self.assertRaises(memory.StoreError):
            self.prepare(prompt_budget=1)
        with self.assertRaises(memory.StoreError):
            self.prepare(context_budget=1)
        required = self.add("Required", "x" * 5000)
        with self.assertRaises(memory.StoreError):
            self.prepare(keep=[required], context_budget=1000)
        with self.assertRaises(memory.StoreError):
            self.prepare(keep=[required], prompt_budget=1000)

    def test_record_limit_and_deterministic_selection(self):
        first = self.add("needle", "needle")
        second = self.add("Other", "needle")
        result = self.prepare(limit=1)
        self.assertEqual(self.included(result), [first])
        self.assertEqual(self.reasons(result)[second], "record-limit")
        self.assertEqual(result, self.prepare(limit=1))
        with self.assertRaises(memory.StoreError):
            self.prepare(limit=1, keep=[first, second])
        with self.assertRaises(memory.StoreError):
            self.prepare(keep=[first, first])

    def test_empty_project_does_not_initialize_store_or_load_encoder(self):
        with patch.object(semantic, "_load_model", side_effect=AssertionError("Model loaded")):
            report = self.prepare(model_dir=self.model)
        self.assertFalse((self.home / ".configward").exists())
        self.assertEqual(report["method"], "hybrid")
        self.assertEqual(self.included(report), [])
        self.assertEqual(report["eligible_candidates"], 0)

    def test_exact_prompt_matches_runtime_preview_for_both_providers(self):
        self.add("Guidance", 'needle "quoted" café')
        report = self.prepare()
        wire = self.extract(report)
        path = self.root / "context.json"
        path.write_bytes(wire.encode("ascii"))
        with patch("subprocess.Popen", side_effect=AssertionError("Process launched")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("Network requested")):
            for provider in ("codex", "claude"):
                preview = runtime.preview(self.plan, "task-1",
                                          **{provider: str(Path(sys.executable).resolve())},
                                          context_path=path)
                prompt = preview["prompt"]
                self.assertEqual(len(prompt), report["prompt_tokens"])
                self.assertEqual(hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
                                 report["prompt_sha256"])
                self.assertEqual(preview["snapshot"], report["payload"]["snapshot"])
                self.assertEqual(preview["ticket"], report["payload"]["ticket"])

    def test_stale_context_is_rejected_by_extract_and_runtime(self):
        self.add("Guidance", "needle")
        report = self.prepare()
        path = self.root / "context.json"
        path.write_bytes(self.extract(report).encode("ascii"))
        self.plan["tasks"][0]["acceptance"].append("Changed acceptance.")
        with self.assertRaisesRegex(memory.StoreError, "stale"):
            self.extract(report)
        with self.assertRaisesRegex(runtime.RuntimeError, "stale"):
            runtime.preview(self.plan, "task-1", str(Path(sys.executable).resolve()),
                            context_path=path)

    def test_extract_rejects_tampered_payload_counts_digest_and_missing_pins(self):
        required = self.add("Required", "needle")
        original = self.prepare(keep=[required])
        for change in (
            lambda r: r["payload"]["records"][0].update(body="changed"),
            lambda r: r.update(context_sha256="b" * 64),
            lambda r: r.update(prompt_sha256="b" * 64),
            lambda r: r.update(tokenizer_sha256="b" * 64),
            lambda r: r.update(context_bytes=1),
            lambda r: r.update(prompt_token_budget=1),
            lambda r: r.update(included_records=0),
            lambda r: r.update(mandatory_ids=["0" * 32]),
        ):
            report = copy.deepcopy(original)
            change(report)
            with self.assertRaises(memory.StoreError):
                self.extract(report)
        self.assertIn(required, self.included(original))

    def test_invalid_options_and_manual_phases_are_refused(self):
        for options in ({"query": "..."}, {"query": " "}, {"limit": True},
                        {"prompt_budget": True}, {"context_budget": 16001},
                        {"min_score": float("nan")}, {"dedupe": 1}, {"prefer_coverage": 1}):
            with self.assertRaises(memory.StoreError):
                self.prepare(**options)
        self.plan = workflow.record(self.plan, "task-1", "plan", "Reviewed.")
        with self.assertRaises(memory.StoreError):
            self.prepare()

    def test_cli_preparation_and_extraction_are_read_only(self):
        self.add("Guidance", "needle")
        plan_path = self.root / "plan.json"
        plan_path.write_bytes(workflow._encode(self.plan).encode("ascii"))
        before = plan_path.read_bytes()
        database = next(self.home.glob(".configward/memory/*/memory.sqlite3"))
        db_before = database.read_bytes()
        args = ["prepare", str(plan_path), "task-1", "--project", str(self.project),
                "--query", "needle", "--tokenizer", str(self.tokenizer),
                "--prompt-budget", "10000", "--prefer-coverage"]
        out = io.StringIO()
        with contextlib.redirect_stdout(out), \
             patch("subprocess.Popen", side_effect=AssertionError("Process launched")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("Network requested")):
            self.assertEqual(context.main(args), 0)
        report = json.loads(out.getvalue())
        self.assertEqual(report["query_coverage"]["covered_terms"], 1)
        report_path = self.root / "report.json"
        report_path.write_bytes(out.getvalue().encode("ascii"))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(context.main(["extract", str(plan_path), "task-1", str(report_path),
                                           "--tokenizer", str(self.tokenizer)]), 0)
        self.assertEqual(hashlib.sha256(out.getvalue().encode("ascii")).hexdigest(),
                         report["context_sha256"])
        self.assertEqual(plan_path.read_bytes(), before)
        self.assertEqual(database.read_bytes(), db_before)
        self.assertEqual(list(self.project.iterdir()), [])

    def test_actual_local_tokenizer_recounts_runtime_prompt(self):
        try:
            from tokenizers import Tokenizer
            from tokenizers.models import BPE
            from tokenizers.pre_tokenizers import ByteLevel
            from tokenizers.trainers import BpeTrainer
        except ImportError:
            self.skipTest("Optional tokenizer dependency not installed.")
        self.add("Guidance", 'needle "quoted" café')
        trained = Tokenizer(BPE(unk_token="[UNK]"))
        trained.pre_tokenizer = ByteLevel(add_prefix_space=False)
        trained.train_from_iterator(
            ["Synthetic task context needle quoted", "Other synthetic material"],
            trainer=BpeTrainer(vocab_size=300, initial_alphabet=ByteLevel.alphabet(),
                               special_tokens=["[UNK]"], show_progress=False),
        )
        trained.save(str(self.tokenizer))
        # Run the actual production loader over the locally trained model.
        with patch.object(token_pack, "_load_tokenizer", side_effect=self.actual_loader):
            report = self.prepare(prompt_budget=10000)
            wire = self.extract(report)
        path = self.root / "context.json"
        path.write_bytes(wire.encode("ascii"))
        preview = runtime.preview(self.plan, "task-1", str(Path(sys.executable).resolve()),
                                  context_path=path)
        self.assertEqual(report["prompt_tokens"],
                         len(trained.encode(preview["prompt"], add_special_tokens=False).ids))
        self.assertEqual(report["tokenizer_sha256"],
                         hashlib.sha256(self.tokenizer.read_bytes()).hexdigest())


if __name__ == "__main__":
    unittest.main()
