"""Token-pack contracts, with a tiny real tokenizer when the extra is installed."""

import contextlib
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import configward_memory as memory
import configward_token_pack as pack


class CharacterTokenizer:
    """Synthetic count for budget mechanics, not a model tokenization claim."""

    def encode(self, text, *, add_special_tokens):
        if add_special_tokens:
            raise AssertionError("Unexpected special tokens")
        return type("Encoding", (), {"ids": range(len(text))})()


def record(n, body, title=None):
    return {"id": f"{n:032x}", "kind": "decision", "title": title or f"Decision {n}",
            "body": body, "created_at": "2026-01-01T00:00:00+00:00",
            "updated_at": "2026-01-01T00:00:00+00:00"}


def source(records, *, omitted=0):
    return {"format": pack.SOURCE_FORMAT, "notice": memory.NOTICE,
            "matched": len(records) + omitted, "included": len(records),
            "omitted": omitted, "records": records}


class TokenPackTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.records = [record(1, "x" * 2500), record(2, "Keep important settings."),
                        record(3, "Preserve test evidence.")]
        self.source = source(self.records, omitted=2)
        self.tokenizer = CharacterTokenizer()
        self.digest = "a" * 64

    def pack(self, budget=262144, keep=(), data=None):
        return pack.pack(self.source if data is None else data, self.tokenizer,
                         self.digest, budget=budget, keep=keep)

    def test_all_records_fit_and_source_is_not_modified(self):
        original = copy.deepcopy(self.source)
        result = self.pack()
        self.assertEqual(self.source, original)
        self.assertEqual(result["payload"]["records"], self.records)
        self.assertEqual(result["packed_tokens"], result["baseline_tokens"])
        self.assertEqual(result["saved_tokens"], 0)
        self.assertEqual(result["omitted_ids"], [])
        self.assertEqual(result["payload"]["source_omitted"], 2)

    def test_budget_skips_large_record_and_preserves_whole_records(self):
        result = self.pack(1200)
        self.assertEqual(result["payload"]["records"], self.records[1:])
        self.assertEqual(result["omitted_ids"], [self.records[0]["id"]])
        self.assertEqual(result["payload"]["omitted"], 1)
        wire = pack._wire(result["payload"]).encode("ascii")
        self.assertLessEqual(result["packed_tokens"], 1200)
        self.assertEqual(result["packed_tokens"], len(wire))
        self.assertEqual(result["payload_bytes"], len(wire))
        self.assertEqual(result["payload_sha256"], hashlib.sha256(wire).hexdigest())
        self.assertEqual(result["saved_tokens"], result["baseline_tokens"] - len(wire))

    def test_mandatory_records_are_selected_first_but_original_order_kept(self):
        data = source([record(1, "x" * 400), record(2, "y" * 400), record(3, "Short.")])
        all_report = self.pack(data=data)
        one_report = self.pack(data=source(data["records"][1:2]))
        result = self.pack(budget=one_report["packed_tokens"] + 30,
                           keep=[data["records"][1]["id"]], data=data)
        self.assertEqual(result["payload"]["records"], data["records"][1:2])
        self.assertLess(result["packed_tokens"], all_report["packed_tokens"])
        result = self.pack(keep=[data["records"][2]["id"], data["records"][0]["id"]], data=data)
        self.assertEqual(result["payload"]["records"], data["records"])
        self.assertEqual(result["mandatory_ids"], [data["records"][0]["id"], data["records"][2]["id"]])

    def test_missing_duplicate_or_oversized_mandatory_records_fail(self):
        for ids, budget in ((["f" * 32], 1200),
                            ([self.records[1]["id"]] * 2, 1200),
                            ([self.records[0]["id"]], 1200),
                            ([], 1)):
            with self.subTest(ids=ids, budget=budget), self.assertRaises(memory.StoreError):
                self.pack(budget, keep=ids)

    def test_semantic_records_scores_are_preserved(self):
        data = source([{**r, "score": score} for r, score in zip(self.records, (0.9, 0.8, 0.6))])
        data.update(format=pack.SEMANTIC_FORMAT, scoring="maximum-chunk-cosine",
                    min_score=0.25, considered=3)
        result = self.pack(1200, data=data)
        self.assertEqual(result["payload"]["source_format"], pack.SEMANTIC_FORMAT)
        self.assertEqual(result["payload"]["records"], data["records"][1:])

    def test_rejects_invalid_counts_duplicate_ids_secrets_and_noncontext_inputs(self):
        cases = [
            {"format": "configward-semantic-search-v1"},
            {**self.source, "included": 99},
            {**self.source, "matched": True},
            source([self.records[0], self.records[0]]),
            source([record(1, "ghp_" + "Z" * 30)]),
            source([{**self.records[1], "unexpected": "field"}]),
        ]
        for data in cases:
            with self.subTest(data=data.get("format")), self.assertRaises(memory.StoreError):
                self.pack(data=data)
        for budget in (True, 0, pack.MAX_BUDGET + 1):
            with self.assertRaises(memory.StoreError):
                self.pack(budget)

    def test_empty_source_can_be_packed_without_inventing_records(self):
        result = self.pack(data=source([], omitted=3))
        self.assertEqual(result["payload"]["records"], [])
        self.assertEqual(result["payload"]["source_omitted"], 3)
        self.assertEqual(result["saved_tokens"], 0)

    def test_duplicate_json_keys_and_oversized_input_are_refused(self):
        context = self.root / "context.json"
        context.write_text('{"format":"x","format":"y"}', encoding="utf-8")
        with self.assertRaises(memory.StoreError):
            pack._read_context(context)
        context.write_bytes(b"x" * (pack.MAX_INPUT_BYTES + 1))
        with self.assertRaises(memory.StoreError):
            pack._read_context(context)

    def test_context_replaced_before_open_is_refused(self):
        selected = self.root / "context.json"
        replacement = self.root / "replacement.json"
        selected.write_text('{"fixture":"original"}', encoding="utf-8")
        replacement.write_text('{"fixture":"substituted"}', encoding="utf-8")
        self.assertEqual(pack._read_context(selected), {"fixture": "original"})
        original_path_open, original_os_open = Path.open, os.open

        def replace_before_open(path):
            if isinstance(path, (str, os.PathLike)) and Path(path) == selected and replacement.exists():
                os.replace(replacement, selected)

        def path_open(path, *args, **kwargs):
            replace_before_open(path)
            return original_path_open(path, *args, **kwargs)

        def os_open(path, *args, **kwargs):
            replace_before_open(path)
            return original_os_open(path, *args, **kwargs)

        # Replace real bytes at the open boundary; do not mock the reader.
        with patch.object(Path, "open", path_open), patch("os.open", os_open):
            with self.assertRaises(memory.StoreError):
                pack._read_context(selected)
        self.assertEqual(selected.read_text(), '{"fixture":"substituted"}')

    def test_local_read_preserves_exact_limit_and_absolute_path_requirement(self):
        selected = self.root / "tokenizer.json"
        selected.write_bytes(b"abc")
        self.assertEqual(pack._read_local(selected, 3, absolute=True), b"abc")
        with self.assertRaises(memory.StoreError):
            pack._read_local(selected, 2, absolute=True)
        with self.assertRaises(memory.StoreError):
            pack._read_local("tokenizer.json", 3, absolute=True)
        self.assertEqual(selected.read_bytes(), b"abc")

    def test_cli_measured_payload_matches_report_and_leaves_source_unchanged(self):
        context = self.root / "context.json"
        context.write_text(memory._encode(self.source), encoding="utf-8")
        before = context.read_bytes()
        args = [str(context), "--tokenizer", str(self.root / "tokenizer.json"), "--budget", "1200"]
        output = io.StringIO()
        with patch.object(pack, "_load_tokenizer", return_value=(self.tokenizer, self.digest)), \
                contextlib.redirect_stdout(output):
            self.assertEqual(pack.main(args), 0)
        report = json.loads(output.getvalue())
        payload_output = io.StringIO()
        with patch.object(pack, "_load_tokenizer", return_value=(self.tokenizer, self.digest)), \
                contextlib.redirect_stdout(payload_output):
            self.assertEqual(pack.main(args + ["--payload-only"]), 0)
        raw = payload_output.getvalue().encode("ascii")
        self.assertEqual(hashlib.sha256(raw).hexdigest(), report["payload_sha256"])
        self.assertEqual(len(raw), report["packed_tokens"])
        self.assertEqual(json.loads(raw), report["payload"])
        self.assertEqual(context.read_bytes(), before)

    def test_real_local_tokenizer_ignores_saved_truncation_and_padding(self):
        try:
            from tokenizers import Tokenizer
            from tokenizers.models import BPE
            from tokenizers.pre_tokenizers import ByteLevel
            from tokenizers.trainers import BpeTrainer
        except ImportError:
            self.skipTest("Install the optional tokens extra for the real tokenizer contract.")
        trained = Tokenizer(BPE(unk_token="[UNK]"))
        trained.pre_tokenizer = ByteLevel(add_prefix_space=False)
        trained.train_from_iterator(
            [memory._encode(self.source), "Short synthetic instruction.", "Other text."],
            trainer=BpeTrainer(vocab_size=300, initial_alphabet=ByteLevel.alphabet(),
                               special_tokens=["[UNK]"], show_progress=False),
        )
        trained.enable_truncation(max_length=8)
        trained.enable_padding(length=16)
        model = self.root / "tokenizer.json"
        trained.save(str(model))
        raw = model.read_bytes()
        loaded, digest = pack._load_tokenizer(model)
        self.assertEqual(digest, hashlib.sha256(raw).hexdigest())
        report = pack.pack(self.source, loaded, digest, budget=20000)
        wire = pack._wire(report["payload"])
        trained.no_truncation()
        trained.no_padding()
        measured = len(trained.encode(wire, add_special_tokens=False).ids)
        self.assertGreater(measured, 16)
        self.assertEqual(report["packed_tokens"], measured)
        reduced = pack.pack(self.source, loaded, digest, budget=measured - 1)
        self.assertLess(reduced["packed_tokens"], measured)
        self.assertEqual(reduced["packed_tokens"],
                         len(trained.encode(pack._wire(reduced["payload"]), add_special_tokens=False).ids))
        self.assertEqual(model.read_bytes(), raw)


if __name__ == "__main__":
    unittest.main()
