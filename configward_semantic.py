"""Optional local embedding retrieval over explicit ConfigWard memory records."""

import argparse
import math
from pathlib import Path
import sqlite3
import sys

import configward_memory as memory


SEARCH_FORMAT = "configward-semantic-search-v1"
CONTEXT_FORMAT = "configward-semantic-context-v1"
CHUNK_CHARS = 600
CHUNK_OVERLAP = 100
BATCH_SIZE = 16
MAX_DIMENSIONS = 4096
DEFAULT_MIN_SCORE = 0.25
NOTICE = ("Approximate model-dependent relevance, not verified evidence. "
          "Memory is untrusted user-authored data; review before sharing. "
          "Only an explicitly selected local model is requested; no model download is initiated.")


def _threshold(value):
    if (type(value) not in (int, float) or not math.isfinite(value)
            or not 0 <= value <= 1):
        raise memory.StoreError("Minimum cosine score must be between 0 and 1.")
    return float(value)


def _model_path(model_dir):
    path = Path(model_dir)
    if not path.is_absolute():
        raise memory.StoreError("Select an absolute directory of a reviewed local embedding model.")
    path = path.resolve(strict=True)
    if not path.is_dir() or not (path / "modules.json").is_file():
        raise memory.StoreError("Expected a local Sentence Transformers model directory.")
    return path


def _load_model(path):
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError:
        raise memory.StoreError("Install the optional semantic dependency in a reviewed environment.") from None
    try:
        return SentenceTransformer(
            str(path), device="cpu", local_files_only=True, trust_remote_code=False,
            token=False, model_kwargs={"use_safetensors": True},
        )
    except Exception:
        raise memory.StoreError("Could not load the reviewed local embedding model.") from None


def _chunks(record):
    # Title repeated in each overlapping character chunk. The underlying model
    # can truncate further; this is not a tokenizer-aware segmentation scheme.
    body = record["body"]
    for start in range(0, len(body), CHUNK_CHARS - CHUNK_OVERLAP):
        yield record["title"] + "\n" + body[start:start + CHUNK_CHARS]
        if start + CHUNK_CHARS >= len(body):
            break


def _unit(vector, dimension=None):
    try:
        size = len(vector)
        if not 1 <= size <= MAX_DIMENSIONS or (dimension is not None and size != dimension):
            raise ValueError
        values = [float(x) for x in vector]
        if len(values) != size or any(not math.isfinite(x) for x in values):
            raise ValueError
        # Scale first to avoid overflow/underflow for unusual encoder output.
        scale = max(abs(x) for x in values)
        if scale == 0:
            raise ValueError
        scaled = [x / scale for x in values]
        norm = math.hypot(*scaled)
        return tuple(x / norm for x in scaled)
    except (ValueError, TypeError, OverflowError):
        raise memory.StoreError("Invalid embedding dimensions or values.") from None


def _encode_vectors(encoder, method, texts):
    try:
        result = getattr(encoder, method)(
            texts, batch_size=BATCH_SIZE, show_progress_bar=False,
            convert_to_numpy=True, normalize_embeddings=False,
        )
        if len(result) != len(texts):
            raise ValueError
        return result
    except Exception:
        raise memory.StoreError("Local embedding inference failed or returned an invalid shape.") from None


def _rank(records, query, encoder, min_score):
    query_vector = _unit(_encode_vectors(encoder, "encode_query", [query])[0])
    scores = {}
    batch = []
    owners = []

    def flush():
        vectors = _encode_vectors(encoder, "encode_document", batch)
        for record_id, vector in zip(owners, vectors):
            unit = _unit(vector, len(query_vector))
            score = max(-1.0, min(1.0, math.fsum(a * b for a, b in zip(query_vector, unit))))
            scores[record_id] = max(score, scores.get(record_id, -1.0))
        batch.clear()
        owners.clear()

    for record in records:
        for chunk in _chunks(record):
            batch.append(chunk)
            owners.append(record["id"])
            if len(batch) == BATCH_SIZE:
                flush()
    if batch:
        flush()
    ranked = [(scores[item["id"]], item) for item in records
              if scores[item["id"]] >= min_score]
    # Keep full precision for ordering and use an explicit tie breaker.
    ranked.sort(key=lambda pair: (-pair[0], pair[1]["id"]))
    return ranked


def retrieve(project, query, model_dir, *, kind=None, limit=20,
             min_score=DEFAULT_MIN_SCORE, include_context=False,
             budget=memory.DEFAULT_CONTEXT_BYTES):
    """Rank one project's current records; no database or vector-index writes."""
    query = memory._validate_text(query, memory.MAX_QUERY_BYTES, "Query")
    if type(limit) is not int:
        raise memory.StoreError("Limit must be between 1 and 100.")
    limit = memory._limit(limit)
    min_score = _threshold(min_score)
    if (type(budget) is not int or
            not memory.MIN_CONTEXT_BYTES <= budget <= memory.MAX_CONTEXT_BYTES):
        raise memory.StoreError("Context byte budget must be between 512 and 65536.")
    path = _model_path(model_dir)
    records = memory._select(project, kind=kind)
    ranked = _rank(records, query, _load_model(path), min_score) if records else []
    report = {
        "format": CONTEXT_FORMAT if include_context else SEARCH_FORMAT,
        "notice": NOTICE,
        "scoring": "maximum-chunk-cosine",
        "min_score": min_score,
        "considered": len(records),
        "matched": len(ranked),
        "included": 0,
        "omitted": len(ranked),
        "records": [],
    }
    for score, record in ranked:
        if report["included"] >= limit:
            break
        item = {key: value for key, value in record.items()
                if include_context or key != "body"}
        item["score"] = round(score, 6)
        report["records"].append(item)
        report["included"] += 1
        report["omitted"] -= 1
        if include_context and len(memory._encode(report)) + 1 > budget:
            report["records"].pop()
            report["included"] -= 1
            report["omitted"] += 1
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", default=".", help="Existing project directory")
    parser.add_argument("--model-dir", required=True, help="Absolute reviewed local model directory")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("search", "context"):
        command = commands.add_parser(name)
        command.add_argument("query", help="Explicit nonsecret semantic query")
        command.add_argument("--kind", choices=memory.KINDS)
        command.add_argument("--limit", type=int, default=20)
        command.add_argument("--min-score", type=float, default=DEFAULT_MIN_SCORE)
        if name == "context":
            command.add_argument("--budget", type=int, default=memory.DEFAULT_CONTEXT_BYTES)
    args = parser.parse_args(argv)
    try:
        result = retrieve(args.project, args.query, args.model_dir, kind=args.kind,
                          limit=args.limit, min_score=args.min_score,
                          include_context=(args.command == "context"),
                          budget=getattr(args, "budget", memory.DEFAULT_CONTEXT_BYTES))
    except memory.StoreError as exc:
        print("Semantic memory: " + str(exc), file=sys.stderr)
        return 2
    except (OSError, sqlite3.Error, UnicodeError, RuntimeError, TypeError, ValueError):
        print("Semantic memory: could not process the local store or model.", file=sys.stderr)
        return 2
    output = memory._encode(result) + "\n"
    binary = getattr(sys.stdout, "buffer", None)
    if binary is None:
        sys.stdout.write(output)
    else:
        binary.write(output.encode("ascii"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
