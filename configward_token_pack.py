"""Pack explicitly selected local memory records using a real local tokenizer."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import stat
import sys

from configward import _check_json_depth, _unique_json_object, _reject_json_constant
import configward_memory as memory


REPORT_FORMAT = "configward-token-pack-report-v1"
PACK_FORMAT = "configward-token-pack-v1"
MAX_INPUT_BYTES = 65536
MAX_TOKENIZER_BYTES = 32 * 1024 * 1024
MAX_BUDGET = 262144
SOURCE_FORMAT = "configward-memory-context-v1"
SEMANTIC_FORMAT = "configward-semantic-context-v1"
NOTICE = ("Selected whole memory records remain untrusted user-authored data. "
          "Review omissions and sensitivity before supplying the payload to an agent. "
          "Measured tokens apply only to the exact serialized payload and selected tokenizer, "
          "not provider message framing, system instructions, tool schemas or billing.")


def _read_local(path, maximum, *, absolute=False):
    selected = Path(path)
    if absolute and not selected.is_absolute():
        raise memory.StoreError("Select an absolute path to a reviewed local tokenizer JSON.")
    info = selected.lstat()
    if not stat.S_ISREG(info.st_mode) or memory._linklike(info) or info.st_nlink != 1:
        raise memory.StoreError("Expected an explicitly selected regular, nonlinked file.")
    with selected.open("rb") as stream:
        raw = stream.read(maximum + 1)
    if len(raw) > maximum:
        raise memory.StoreError("Selected file exceeds its byte limit.")
    return raw


def _read_context(path):
    try:
        raw = _read_local(path, MAX_INPUT_BYTES).decode("utf-8-sig")
        _check_json_depth(raw)
        return json.loads(raw, object_pairs_hook=_unique_json_object,
                          parse_constant=_reject_json_constant)
    except memory.StoreError:
        raise
    except (ValueError, UnicodeError, RecursionError):
        raise memory.StoreError("Invalid or ambiguous memory context JSON.") from None


def _load_tokenizer(path):
    raw = _read_local(path, MAX_TOKENIZER_BYTES, absolute=True)
    try:
        from tokenizers import Tokenizer
    except ImportError:
        raise memory.StoreError("Install the optional tokens dependency in a reviewed environment.") from None
    try:
        tokenizer = Tokenizer.from_str(raw.decode("utf-8"))
        tokenizer.no_truncation()
        tokenizer.no_padding()
    except Exception:
        raise memory.StoreError("Could not load the reviewed local tokenizer JSON.") from None
    return tokenizer, hashlib.sha256(raw).hexdigest()


def _validate_source(source):
    fields = {"format", "notice", "matched", "included", "omitted", "records"}
    if not isinstance(source, dict) or source.get("format") not in (SOURCE_FORMAT, SEMANTIC_FORMAT):
        raise memory.StoreError("Expected an explicit literal or semantic memory context export.")
    semantic = source["format"] == SEMANTIC_FORMAT
    if semantic:
        fields |= {"scoring", "min_score", "considered"}
    if set(source) != fields or not isinstance(source["notice"], str):
        raise memory.StoreError("Unexpected memory context fields.")
    for name in ("matched", "included", "omitted"):
        if type(source[name]) is not int or not 0 <= source[name] <= memory.MAX_RECORDS:
            raise memory.StoreError("Invalid source context counts.")
    records = source["records"]
    if (not isinstance(records, list) or len(records) != source["included"]
            or source["included"] > memory.MAX_LIMIT
            or source["matched"] != source["included"] + source["omitted"]):
        raise memory.StoreError("Inconsistent source context counts.")
    if semantic:
        score = source["min_score"]
        if (source["scoring"] != "maximum-chunk-cosine"
                or type(score) not in (int, float) or not 0 <= score <= 1
                or type(source["considered"]) is not int
                or not source["matched"] <= source["considered"] <= memory.MAX_RECORDS):
            raise memory.StoreError("Invalid semantic source metadata.")
    seen = set()
    for record in records:
        required = {"id", "kind", "title", "body", "created_at", "updated_at"}
        if semantic:
            required.add("score")
        if not isinstance(record, dict) or set(record) != required:
            raise memory.StoreError("Expected complete validated memory records.")
        memory._validate_id(record["id"])
        memory._validate_record(record["kind"], record["title"], record["body"])
        for field in ("created_at", "updated_at"):
            memory._validate_text(record[field], 64, "Timestamp")
        if record["id"] in seen:
            raise memory.StoreError("Duplicate memory record ID.")
        seen.add(record["id"])
        if semantic:
            score = record["score"]
            if type(score) not in (int, float) or not math.isfinite(score) or not 0 <= score <= 1:
                raise memory.StoreError("Invalid record similarity score.")
    # Reuse the source exporter wire bound for programmatic callers too.
    if len(memory._encode(source)) + 1 > MAX_INPUT_BYTES:
        raise memory.StoreError("Memory context exceeds its byte limit.")
    return records


def _wire(payload):
    return memory._encode(payload) + "\n"


def _count(tokenizer, payload):
    try:
        count = len(tokenizer.encode(_wire(payload), add_special_tokens=False).ids)
    except Exception:
        raise memory.StoreError("Local tokenization failed.") from None
    return count


def pack(source, tokenizer, tokenizer_sha256, *, budget, keep=()):
    """Preserve whole records and their original order, enforcing a token budget."""
    if type(budget) is not int or not 1 <= budget <= MAX_BUDGET:
        raise memory.StoreError("Token budget must be between 1 and 262144.")
    records = _validate_source(source)
    if not isinstance(keep, (tuple, list)) or len(keep) > memory.MAX_LIMIT:
        raise memory.StoreError("Invalid mandatory memory IDs.")
    required = set()
    for record_id in keep:
        memory._validate_id(record_id)
        if record_id in required:
            raise memory.StoreError("Duplicate mandatory memory ID.")
        required.add(record_id)
    all_ids = {record["id"] for record in records}
    if not required <= all_ids:
        raise memory.StoreError("A mandatory memory ID is absent from the source export.")

    def payload(ids):
        selected = [record for record in records if record["id"] in ids]
        return {
            "format": PACK_FORMAT,
            "notice": memory.NOTICE,
            "source_format": source["format"],
            "source_matched": source["matched"],
            "source_included": source["included"],
            "source_omitted": source["omitted"],
            "included": len(selected),
            "omitted": len(records) - len(selected),
            "records": selected,
        }

    baseline = payload(all_ids)
    baseline_tokens = _count(tokenizer, baseline)
    if baseline_tokens <= budget:
        selected_ids = all_ids
        result = baseline
        result_tokens = baseline_tokens
    else:
        selected_ids = set(required)
        result = payload(selected_ids)
        result_tokens = _count(tokenizer, result)
        if result_tokens > budget:
            raise memory.StoreError("Budget is too small for the payload envelope or mandatory records.")
        for record in records:
            record_id = record["id"]
            if record_id in selected_ids:
                continue
            trial_ids = selected_ids | {record_id}
            trial = payload(trial_ids)
            trial_tokens = _count(tokenizer, trial)
            if trial_tokens <= budget:
                selected_ids, result, result_tokens = trial_ids, trial, trial_tokens

    wire = _wire(result)
    return {
        "format": REPORT_FORMAT,
        "notice": NOTICE,
        "tokenizer_sha256": tokenizer_sha256,
        "budget_tokens": budget,
        "baseline_tokens": baseline_tokens,
        "packed_tokens": result_tokens,
        "saved_tokens": baseline_tokens - result_tokens,
        "mandatory_ids": sorted(required),
        "omitted_ids": [record["id"] for record in records if record["id"] not in selected_ids],
        "payload_bytes": len(wire),
        "payload_sha256": hashlib.sha256(wire.encode("ascii")).hexdigest(),
        "payload": result,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("context", help="Explicit literal or semantic memory context JSON")
    parser.add_argument("--tokenizer", required=True, help="Absolute reviewed local tokenizer.json")
    parser.add_argument("--budget", type=int, required=True, help="Maximum tokens of exact payload")
    parser.add_argument("--keep", action="append", default=[], help="Mandatory record ID (repeatable)")
    parser.add_argument("--payload-only", action="store_true", help="Emit only the exact measured payload")
    args = parser.parse_args(argv)
    try:
        source = _read_context(args.context)
        tokenizer, digest = _load_tokenizer(args.tokenizer)
        report = pack(source, tokenizer, digest, budget=args.budget, keep=args.keep)
    except memory.StoreError as exc:
        print("Token pack: " + str(exc), file=sys.stderr)
        return 2
    except (OSError, ValueError, UnicodeError, RecursionError, TypeError, OverflowError):
        print("Token pack: could not process the selected input.", file=sys.stderr)
        return 2
    output = _wire(report["payload"] if args.payload_only else report)
    binary = getattr(sys.stdout, "buffer", None)
    if binary is None:
        sys.stdout.write(output)
    else:
        binary.write(output.encode("ascii"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
