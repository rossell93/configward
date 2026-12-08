"""Prepare explicit task-bound memory context using the exact Runtime prompt."""

import argparse
from fractions import Fraction
import hashlib
import json
import re
import sqlite3
import sys
import unicodedata

from configward import _check_json_depth, _unique_json_object, _reject_json_constant
import configward_agents as agents
import configward_memory as memory
import configward_runtime as runtime
import configward_semantic as semantic
import configward_token_pack as token_pack
import configward_workflow as workflow


REPORT_FORMAT = "configward-task-context-report-v1"
MAX_REPORT_BYTES = 512_000
RRF_OFFSET = 60
NOTICE = ("Prepared context contains user-authored memory, not trusted instructions. "
          "Review sensitivity, relevance and omissions before any external model invocation. "
          "Token counts measure the exact ConfigWard advisory prompt with the selected local "
          "tokenizer, not provider framing, hidden instructions, tool schemas or billing. "
          "No model provider call, agent invocation or memory modification occurs.")


def _integer(value, low, high, label):
    if type(value) is not int or not low <= value <= high:
        raise memory.StoreError(label + " is outside its integer range.")
    return value


def _digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _hex_digest(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{64}", value):
        raise memory.StoreError("Expected a complete lowercase SHA-256 digest.")
    return value


def _handoff(plan, task):
    packet = agents.handoff(plan, task)
    if packet["phase"] not in runtime.PHASES:
        raise memory.StoreError("Context preparation supports ready advisory phases only.")
    return packet


def _words(text):
    # Match canonically equivalent spellings without rewriting stored text,
    # stripping accents, or folding compatibility characters.
    folded = unicodedata.normalize("NFC", unicodedata.normalize("NFC", text).casefold())
    return re.findall(r"[^\W_]+", folded, flags=re.UNICODE)


def _terms(text):
    return set(_words(text))


def _lexical(records, query, *, matched_terms=None):
    """Rank exact Unicode matches and optionally retain per-record query terms."""
    words = _words(query)
    terms = set(words)
    phrase_text = " " + " ".join(words) + " "
    matches = []
    for record in records:
        title, body = _words(record["title"]), _words(record["body"])
        title_terms = terms.intersection(title)
        overlap_terms = title_terms | terms.intersection(body)
        if matched_terms is not None:
            matched_terms[record["id"]] = overlap_terms
        if overlap_terms:
            phrase = any(phrase_text in (" " + " ".join(part) + " ")
                         for part in (title, body))
            matches.append(((-int(phrase), -len(overlap_terms), -len(title_terms),
                             record["id"]), record["id"]))
    return [identifier for _, identifier in sorted(matches)]


def _rank(records, query, *, encoder, min_score, matched_terms=None):
    lexical = {identifier: index for index, identifier in
               enumerate(_lexical(records, query, matched_terms=matched_terms), 1)}
    ranked = semantic._rank(records, query, encoder, min_score) if encoder is not None and records else []
    meaning = {record["id"]: index for index, (_, record) in enumerate(ranked, 1)}
    # With one ranking, reciprocal rank is strictly decreasing with rank.
    # Preserve its existing order without a redundant fraction/sort pass.
    if not meaning:
        return list(lexical), lexical, meaning
    if not lexical:
        return list(meaning), lexical, meaning
    scores = {}
    for identifier in lexical.keys() | meaning.keys():
        # Reciprocal rank fusion avoids equating a cosine score with a word
        # overlap count. Fractions make exact ties deterministic.
        scores[identifier] = sum(
            (Fraction(1, RRF_OFFSET + ranks[identifier]) for ranks in (lexical, meaning)
             if identifier in ranks), Fraction(0)
        )
    return sorted(scores, key=lambda identifier: (-scores[identifier], identifier)), lexical, meaning


def _payload(packet, records):
    return {"format": runtime.TASK_CONTEXT_FORMAT,
            "task": packet["task"], "phase": packet["phase"],
            "snapshot": packet["snapshot"], "ticket": packet["ticket"],
            "notice": memory.NOTICE, "records": records}


def _wire(payload):
    return memory._encode(payload) + "\n"


def _count(tokenizer, text):
    try:
        return len(tokenizer.encode(text, add_special_tokens=False).ids)
    except Exception:
        raise memory.StoreError("Local tokenization failed.") from None


def _measure_wire(packet, wire, tokenizer):
    prompt = runtime._build_prompt(packet, wire)
    return prompt, _count(tokenizer, prompt)


def _measure(packet, payload, tokenizer):
    wire = _wire(payload)
    prompt, measured = _measure_wire(packet, wire, tokenizer)
    return wire, prompt, measured


def _signature(record):
    # Do not equate notes of different kinds, titles or bodies. Metadata may
    # differ; deduplication is explicit and never removes pinned records.
    return record["kind"], record["title"], record["body"]


def _validate_records(records):
    # Reuse the memory export contract, including bounded fields, IDs,
    # credential checks and rejection of duplicate record IDs.
    token_pack._validate_source({
        "format": token_pack.SOURCE_FORMAT, "notice": memory.NOTICE,
        "matched": len(records), "included": len(records), "omitted": 0,
        "records": records,
    })


def _options(query, keep, limit, prompt_budget, context_budget, min_score, dedupe):
    query = memory._validate_text(query, memory.MAX_QUERY_BYTES, "Query")
    if not _terms(query):
        raise memory.StoreError("Query must contain at least one word or number.")
    _integer(limit, 1, memory.MAX_LIMIT, "Record limit")
    _integer(prompt_budget, 1, token_pack.MAX_BUDGET, "Prompt token budget")
    _integer(context_budget, 1, runtime.MAX_CONTEXT, "Context byte budget")
    semantic._threshold(min_score)
    if type(dedupe) is not bool:
        raise memory.StoreError("Deduplication option must be a boolean.")
    if not isinstance(keep, (list, tuple)) or len(keep) > limit:
        raise memory.StoreError("Mandatory records exceed the selected record limit.")
    seen = set()
    for identifier in keep:
        memory._validate_id(identifier)
        if identifier in seen:
            raise memory.StoreError("Duplicate mandatory record ID.")
        seen.add(identifier)
    return query, seen


def prepare(plan, task, project, query, tokenizer_path, *, prompt_budget,
            context_budget=runtime.MAX_CONTEXT, keep=(), limit=20, kind=None,
            model_dir=None, min_score=semantic.DEFAULT_MIN_SCORE, dedupe=False,
            prefer_coverage=False):
    """Read one explicitly selected memory snapshot; return a local review artifact."""
    if type(prefer_coverage) is not bool:
        raise memory.StoreError("Query coverage option must be a boolean.")
    packet = _handoff(plan, task)
    query, mandatory = _options(query, keep, limit, prompt_budget, context_budget,
                                min_score, dedupe)
    records = memory._select(project, kind=kind)
    by_id = {record["id"]: record for record in records}
    if not mandatory <= by_id.keys():
        raise memory.StoreError("A mandatory record is absent from the selected project or kind.")
    tokenizer, tokenizer_digest = token_pack._load_tokenizer(tokenizer_path)
    encoder = None
    if model_dir is not None:
        path = semantic._model_path(model_dir)
        if records:
            encoder = semantic._load_model(path)
    matched = {} if prefer_coverage else None
    ranked, lexical, meaning = _rank(records, query, encoder=encoder, min_score=min_score,
                                     matched_terms=matched)
    # Pinned records are selected first in a deterministic order, including
    # pins outside the query results. The remaining records retain rank order.
    order = sorted(mandatory) + [identifier for identifier in ranked if identifier not in mandatory]
    selected = [by_id[identifier] for identifier in sorted(mandatory)]
    payload = _payload(packet, selected)
    wire, prompt, measured = _measure(packet, payload, tokenizer)
    if len(wire.encode("ascii")) > context_budget or measured > prompt_budget:
        raise memory.StoreError("The empty envelope or mandatory records exceed the selected budgets.")
    signatures = {_signature(record) for record in selected}
    # Reuse the lexical pass's term intersections for this snapshot only.
    # Mandatory records already contribute before optional selection.
    uncovered = _terms(query) if prefer_coverage else set()
    total_terms = len(uncovered)
    matched = matched if matched is not None else {}
    for identifier in mandatory:
        uncovered.difference_update(matched.get(identifier, ()))
    decisions = []
    pending = list(order)
    while pending:
        position = 0
        if uncovered and pending[0] not in mandatory and len(selected) < limit:
            # max retains the earliest ranked candidate on a tie. Recompute
            # after each decision; a rejected record never adds coverage.
            position = max(range(len(pending)),
                           key=lambda i: len(matched[pending[i]] & uncovered))
        identifier = pending.pop(position)
        record = by_id[identifier]
        if identifier in mandatory:
            reason = "mandatory"
        elif dedupe and _signature(record) in signatures:
            reason = "exact-duplicate"
        elif len(selected) >= limit:
            reason = "record-limit"
        else:
            trial = _payload(packet, selected + [record])
            trial_wire = _wire(trial)
            if len(trial_wire.encode("ascii")) > context_budget:
                reason = "context-byte-budget"
            else:
                # Tokenize the exact wire already checked against the byte
                # budget. Do not serialize the same candidate a second time.
                trial_prompt, trial_tokens = _measure_wire(packet, trial_wire, tokenizer)
                if trial_tokens > prompt_budget:
                    reason = "prompt-token-budget"
                else:
                    selected.append(record)
                    uncovered.difference_update(matched.get(identifier, ()))
                    signatures.add(_signature(record))
                    payload, wire, prompt, measured = trial, trial_wire, trial_prompt, trial_tokens
                    reason = "selected"
        decisions.append({"id": identifier, "lexical_rank": lexical.get(identifier),
                          "semantic_rank": meaning.get(identifier), "reason": reason})
    _validate_records(payload["records"])
    report = {
        "format": REPORT_FORMAT, "notice": NOTICE,
        "method": "hybrid" if model_dir is not None else "lexical",
        "dedupe": dedupe, "considered_records": len(records),
        "eligible_candidates": len(order), "included_records": len(selected),
        "omitted_candidates": len(order) - len(selected),
        "mandatory_ids": sorted(mandatory), "record_limit": limit,
        "prompt_token_budget": prompt_budget, "context_byte_budget": context_budget,
        "prompt_tokens_without_context": _count(tokenizer, runtime._build_prompt(packet, "")),
        "prompt_tokens": measured, "context_bytes": len(wire.encode("ascii")),
        "context_sha256": _digest(wire), "prompt_sha256": _digest(prompt),
        "tokenizer_sha256": tokenizer_digest, "decisions": decisions,
        "payload": payload,
    }
    if prefer_coverage:
        report["query_coverage"] = {
            "strategy": "prefer-uncovered-lexical-terms",
            "distinct_terms": total_terms,
            "covered_terms": total_terms - len(uncovered),
        }
    return report


def extract(plan, task, report, tokenizer_path):
    """Revalidate the selected payload, prompt budget and current handoff before export.

    This checks consistency, not authenticity or the current contents of the
    memory store. Regenerate after memory changes.
    """
    packet = _handoff(plan, task)
    if not isinstance(report, dict) or report.get("format") != REPORT_FORMAT:
        raise memory.StoreError("Expected a prepared task context report.")
    payload = report.get("payload")
    expected = {"format", "task", "phase", "snapshot", "ticket", "notice", "records"}
    if not isinstance(payload, dict) or set(payload) != expected:
        raise memory.StoreError("Invalid task context payload.")
    if (payload["format"] != runtime.TASK_CONTEXT_FORMAT or payload["notice"] != memory.NOTICE
            or any(payload[key] != packet[key] for key in ("task", "phase", "snapshot", "ticket"))):
        raise memory.StoreError("Prepared task context is stale or belongs to another task.")
    records = payload["records"]
    if not isinstance(records, list) or len(records) > memory.MAX_LIMIT:
        raise memory.StoreError("Invalid prepared record list.")
    _validate_records(records)
    limit = _integer(report.get("record_limit"), 1, memory.MAX_LIMIT, "Record limit")
    prompt_budget = _integer(report.get("prompt_token_budget"), 1,
                             token_pack.MAX_BUDGET, "Prompt token budget")
    context_budget = _integer(report.get("context_byte_budget"), 1,
                              runtime.MAX_CONTEXT, "Context byte budget")
    included = _integer(report.get("included_records"), 0, limit, "Included records")
    if len(records) != included:
        raise memory.StoreError("Inconsistent prepared record count.")
    _, required = _options("extract", report.get("mandatory_ids"), limit, prompt_budget,
                           context_budget, semantic.DEFAULT_MIN_SCORE, False)
    if not required <= {record["id"] for record in records}:
        raise memory.StoreError("Prepared payload is missing a mandatory record.")
    tokenizer, digest = token_pack._load_tokenizer(tokenizer_path)
    if _hex_digest(report.get("tokenizer_sha256")) != digest:
        raise memory.StoreError("Selected tokenizer differs from the prepared report.")
    wire, prompt, measured = _measure(packet, payload, tokenizer)
    size = len(wire.encode("ascii"))
    if (size > context_budget or measured > prompt_budget
            or size != _integer(report.get("context_bytes"), 1, runtime.MAX_CONTEXT, "Context bytes")
            or measured != _integer(report.get("prompt_tokens"), 0, token_pack.MAX_BUDGET, "Prompt tokens")
            or _digest(wire) != _hex_digest(report.get("context_sha256"))
            or _digest(prompt) != _hex_digest(report.get("prompt_sha256"))):
        raise memory.StoreError("Prepared context or prompt no longer matches the measured report.")
    return wire


def _read_report(path):
    raw = token_pack._read_local(path, MAX_REPORT_BYTES)
    try:
        text = raw.decode("utf-8-sig")
        _check_json_depth(text)
        return json.loads(text, object_pairs_hook=_unique_json_object,
                          parse_constant=_reject_json_constant)
    except (ValueError, UnicodeError, RecursionError):
        raise memory.StoreError("Invalid or ambiguous prepared context report.") from None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("prepare", "extract"):
        command = commands.add_parser(name)
        command.add_argument("plan", help="Existing validated workflow JSON")
        command.add_argument("task", help="Explicit ready advisory task ID")
        command.add_argument("--tokenizer", required=True, help="Absolute reviewed local tokenizer JSON")
        if name == "prepare":
            command.add_argument("--project", required=True, help="Existing selected memory project")
            command.add_argument("--query", required=True, help="Explicit nonsecret local retrieval query")
            command.add_argument("--prompt-budget", required=True, type=int)
            command.add_argument("--context-budget", type=int, default=runtime.MAX_CONTEXT)
            command.add_argument("--kind", choices=memory.KINDS)
            command.add_argument("--limit", type=int, default=20)
            command.add_argument("--keep", action="append", default=[], metavar="RECORD_ID")
            command.add_argument("--model-dir", help="Optional reviewed local embedding model")
            command.add_argument("--min-score", type=float, default=semantic.DEFAULT_MIN_SCORE)
            command.add_argument("--dedupe", action="store_true", help="Omit exact repeated optional records")
            command.add_argument("--prefer-coverage", action="store_true",
                                 help="Prefer records covering still-unmatched query terms")
        else:
            command.add_argument("report", help="Previously reviewed task context report JSON")
    args = parser.parse_args(argv)
    try:
        plan = workflow.read_plan(args.plan)
        if args.command == "prepare":
            report = prepare(plan, args.task, args.project, args.query, args.tokenizer,
                             prompt_budget=args.prompt_budget, context_budget=args.context_budget,
                             kind=args.kind, limit=args.limit, keep=args.keep, model_dir=args.model_dir,
                             min_score=args.min_score, dedupe=args.dedupe,
                             prefer_coverage=args.prefer_coverage)
            output = workflow._encode(report)
        else:
            output = extract(plan, args.task, _read_report(args.report), args.tokenizer)
        binary = getattr(sys.stdout, "buffer", None)
        if binary is None:
            sys.stdout.write(output)
        else:
            binary.write(output.encode("ascii"))
    except (memory.StoreError, workflow.WorkflowError, runtime.RuntimeError) as exc:
        print("Context intelligence: " + str(exc), file=sys.stderr)
        return 2
    except (OSError, sqlite3.Error, UnicodeError, RuntimeError, TypeError, ValueError, RecursionError):
        print("Context intelligence: could not process the selected input.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
