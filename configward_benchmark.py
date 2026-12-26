"""Evaluate normalized finding codes on a bounded synthetic corpus, offline."""

import argparse
from collections import Counter
import hashlib
from importlib.resources import files
import json
from pathlib import Path
import platform
import re
import stat
import statistics
import sys
import tempfile
import time

from configward import __version__, audit, _check_json_depth, _unique_json_object, _reject_json_constant
import configward_risk as risk


CORPUS_FORMAT = "configward-benchmark-corpus-v1"
PREDICTIONS_FORMAT = "configward-benchmark-predictions-v1"
REPORT_FORMAT = "configward-benchmark-report-v1"
MAX_DOCUMENT_BYTES = 2_000_000
MAX_CASES = 256
MAX_FIXTURE_BYTES = 16_000
MAX_CODES = 64
MAX_REPEAT = 5
SUITES = ("scanner", "risk")
PATHS = {".mcp.json", ".vscode/mcp.json", ".codex/config.toml",
         ".gemini/settings.json", "AGENTS.md", "demo/SKILL.md"}
ID = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
CODE = re.compile(r"[A-Z][A-Z0-9_]{0,79}")
NOTICE = ("Metrics describe only the supplied labeled cases and rule-code mapping. "
          "The built-in corpus is project-authored regression data, not an independent benchmark. "
          "External results are supplied by the caller and not independently verified. "
          "No conclusion about global tool superiority or production security follows.")


class BenchmarkError(ValueError):
    """Expected input or scoring error."""


def _fields(value, required, label):
    if not isinstance(value, dict) or set(value) != set(required):
        raise BenchmarkError(label + " has missing or unexpected fields.")


def _text(value, maximum, label):
    if not isinstance(value, str) or not value.strip():
        raise BenchmarkError(label + " must be nonempty text.")
    try:
        if len(value.encode("utf-8")) > maximum:
            raise BenchmarkError(label + " exceeds its byte limit.")
    except UnicodeError:
        raise BenchmarkError(label + " must be valid UTF-8.") from None
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        raise BenchmarkError(label + " contains control characters.")
    return value


def _id(value):
    if not isinstance(value, str) or not ID.fullmatch(value):
        raise BenchmarkError("Invalid benchmark case ID.")
    return value


def _codes(value):
    if not isinstance(value, list) or len(value) > MAX_CODES:
        raise BenchmarkError("Finding codes must be a bounded list.")
    if any(not isinstance(code, str) or not CODE.fullmatch(code) for code in value):
        raise BenchmarkError("Invalid normalized finding code.")
    if len(set(value)) != len(value):
        raise BenchmarkError("Repeated normalized finding code.")
    return sorted(value)


def _parse(raw):
    if len(raw) > MAX_DOCUMENT_BYTES:
        raise BenchmarkError("Benchmark document exceeds its input limit.")
    try:
        content = raw.decode("utf-8-sig")
        _check_json_depth(content)
        return json.loads(content, object_pairs_hook=_unique_json_object,
                          parse_constant=_reject_json_constant)
    except (ValueError, RecursionError):
        raise BenchmarkError("Invalid, ambiguous or excessively nested benchmark JSON.") from None


def _read_document(path):
    path = Path(path)
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    ):
        raise BenchmarkError("Expected a regular, nonlinked benchmark JSON file.")
    with path.open("rb") as stream:
        return _parse(stream.read(MAX_DOCUMENT_BYTES + 1))


def validate_corpus(corpus):
    _fields(corpus, ("format", "name", "provenance", "cases"), "Corpus")
    if corpus["format"] != CORPUS_FORMAT:
        raise BenchmarkError("Unsupported corpus format.")
    _text(corpus["name"], 160, "Corpus name")
    _text(corpus["provenance"], 800, "Corpus provenance")
    if not isinstance(corpus["cases"], list) or not 1 <= len(corpus["cases"]) <= MAX_CASES:
        raise BenchmarkError("Corpus requires 1–256 cases.")
    seen = set()
    normalized = []
    total_bytes = 0
    for case in corpus["cases"]:
        _fields(case, ("id", "suite", "path", "raw", "expected", "description"), "Case")
        case_id = _id(case["id"])
        if case_id in seen:
            raise BenchmarkError("Repeated benchmark case ID.")
        seen.add(case_id)
        if not isinstance(case["suite"], str) or case["suite"] not in SUITES:
            raise BenchmarkError("Unsupported benchmark suite.")
        if not isinstance(case["path"], str) or case["path"] not in PATHS:
            raise BenchmarkError("Unsupported benchmark fixture path.")
        raw = case["raw"]
        if not isinstance(raw, str):
            raise BenchmarkError("Fixture content must be text.")
        try:
            size = len(raw.encode("utf-8"))
        except UnicodeError:
            raise BenchmarkError("Fixture must be valid UTF-8.") from None
        total_bytes += size
        if size > MAX_FIXTURE_BYTES or total_bytes > MAX_DOCUMENT_BYTES:
            raise BenchmarkError("Benchmark fixture size limit exceeded.")
        _text(case["description"], 240, "Case description")
        normalized.append({**case, "expected": _codes(case["expected"])})
    return {**corpus, "cases": normalized}


def load_corpus(path=None):
    if path is None:
        raw = files("configward_benchmark_data").joinpath("corpus.json").read_bytes()
        return validate_corpus(_parse(raw))
    return validate_corpus(_read_document(path))


def corpus_digest(corpus):
    normalized = validate_corpus(corpus)
    content = json.dumps(normalized, ensure_ascii=True, sort_keys=True,
                         separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(content.encode("ascii")).hexdigest()


def validate_predictions(corpus, predictions):
    _fields(predictions, ("format", "corpus_sha256", "tool", "results"), "Predictions")
    if predictions["format"] != PREDICTIONS_FORMAT:
        raise BenchmarkError("Unsupported predictions format.")
    if predictions["corpus_sha256"] != corpus_digest(corpus):
        raise BenchmarkError("Predictions refer to a different corpus.")
    _text(predictions["tool"], 160, "Tool label")
    if not isinstance(predictions["results"], list) or len(predictions["results"]) != len(corpus["cases"]):
        raise BenchmarkError("Provide exactly one result per case; mark unsupported cases unassessed.")
    expected_ids = {case["id"] for case in corpus["cases"]}
    by_id = {}
    for item in predictions["results"]:
        _fields(item, ("id", "status", "codes"), "Prediction")
        case_id = _id(item["id"])
        if case_id not in expected_ids or case_id in by_id:
            raise BenchmarkError("Unknown or repeated prediction case ID.")
        if item["status"] not in ("assessed", "unassessed"):
            raise BenchmarkError("Prediction status must be assessed or unassessed.")
        codes = _codes(item["codes"])
        if item["status"] == "unassessed" and codes:
            raise BenchmarkError("Unassessed results must not include finding codes.")
        by_id[case_id] = {"id": case_id, "status": item["status"], "codes": codes}
    return by_id


def _ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def _metrics(cases, predictions):
    tp = fp = fn = exact = assessed = negative = negative_assessed = false_alarm = 0
    per_rule = {}
    details = []
    for case in cases:
        prediction = predictions[case["id"]]
        expected = set(case["expected"])
        observed = set(prediction["codes"])
        covered = prediction["status"] == "assessed"
        assessed += int(covered)
        negative += int(not expected)
        if not expected and covered:
            negative_assessed += 1
            false_alarm += int(bool(observed))
        true_codes = expected & observed
        extra = observed - expected
        missing = expected - observed
        tp += len(true_codes)
        fp += len(extra)
        fn += len(missing)
        match = covered and expected == observed
        exact += int(match)
        for key, codes in (("tp", true_codes), ("fp", extra), ("fn", missing)):
            for code in codes:
                per_rule.setdefault(code, {"tp": 0, "fp": 0, "fn": 0})[key] += 1
        if not match:
            details.append({"id": case["id"], "status": prediction["status"],
                            "missing_codes": sorted(missing), "extra_codes": sorted(extra)})
    return {
        "cases": len(cases), "assessed": assessed, "unassessed": len(cases) - assessed,
        "coverage": _ratio(assessed, len(cases)), "exact_matches": exact,
        "exact_match_rate": _ratio(exact, len(cases)),
        "tp": tp, "fp": fp, "fn": fn,
        "precision": _ratio(tp, tp + fp), "recall": _ratio(tp, tp + fn),
        "f1": _ratio(2 * tp, 2 * tp + fp + fn),
        "negative_cases": negative, "assessed_negative_cases": negative_assessed,
        "false_alarm_cases": false_alarm,
        "false_alarm_rate_on_assessed_negative_cases": _ratio(false_alarm, negative_assessed),
        "per_rule": dict(sorted(per_rule.items())),
        "mismatches": details,
    }


def score(corpus, predictions):
    """Score unique rule-code presence per case; no source content in results."""
    corpus = validate_corpus(corpus)
    by_id = validate_predictions(corpus, predictions)
    metrics = _metrics(corpus["cases"], by_id)
    return {
        "format": REPORT_FORMAT, "corpus_sha256": corpus_digest(corpus),
        "tool": predictions["tool"], "corpus_name": corpus["name"],
        "provenance": corpus["provenance"], "overall": metrics,
        "suites": {suite: _metrics(selected, by_id) for suite in SUITES
                   if (selected := [case for case in corpus["cases"] if case["suite"] == suite])},
        "notice": NOTICE,
    }


def _classify(case, path):
    if case["suite"] == "scanner":
        checked, findings = audit(path)
        # Parser errors are valid scanner findings; unreadable or oversized
        # files and unsupported discovery are not successful assessments.
        complete = checked == 1 and not any(f.code in {"READ", "SIZE"} for f in findings)
        codes = {f.code for f in findings}
    else:
        report = risk.review(path)
        complete = report["coverage_complete"]
        codes = {f["code"] for f in report["findings"]}
    return ("assessed", sorted(codes)) if complete else ("unassessed", [])


def run(corpus, *, repeat=1):
    """Run only ConfigWard's own analyzers against isolated synthetic files."""
    corpus = validate_corpus(corpus)
    if type(repeat) is not int or not 1 <= repeat <= MAX_REPEAT:
        raise BenchmarkError("Repeat count must be between 1 and 5.")
    predictions = {"format": PREDICTIONS_FORMAT,
                   "corpus_sha256": corpus_digest(corpus),
                   "tool": "ConfigWard " + __version__ + " (local source)",
                   "results": []}
    durations = {suite: [] for suite in SUITES}
    unstable = []
    with tempfile.TemporaryDirectory(prefix="configward-benchmark-") as directory:
        root = Path(directory)
        for case in corpus["cases"]:
            path = root / case["id"] / case["path"]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(case["raw"].encode("utf-8"))
            results = []
            for _ in range(repeat):
                start = time.perf_counter_ns()
                result = _classify(case, path)
                durations[case["suite"]].append(time.perf_counter_ns() - start)
                results.append(result)
            if any(result != results[0] for result in results[1:]):
                unstable.append(case["id"])
                status, codes = "unassessed", []
            else:
                status, codes = results[0]
            predictions["results"].append({"id": case["id"], "status": status, "codes": codes})
    timing = {
        "repeat_per_case": repeat, "python": platform.python_version(),
        "platform": platform.system(), "machine": platform.machine(),
        "scope": "Local analyzer call including file read, excluding fixture creation and report scoring.",
        "suites": {suite: {"samples": len(samples),
                          "median_ms": statistics.median(samples) / 1_000_000,
                          "total_ms": sum(samples) / 1_000_000}
                   for suite, samples in durations.items() if samples},
        "unstable_case_ids": unstable,
        "notice": "Observed timing on this machine only; not a model latency or cross-tool speed comparison.",
    }
    return predictions, timing


def _write_json(value):
    output = json.dumps(value, ensure_ascii=True, indent=2, allow_nan=False) + "\n"
    binary = getattr(sys.stdout, "buffer", None)
    if binary is None:
        sys.stdout.write(output)
    else:
        binary.write(output.encode("ascii"))


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    export = commands.add_parser("corpus", help="Export the labeled corpus (contains synthetic fixture text)")
    export.add_argument("--corpus")
    execute = commands.add_parser("run", help="Evaluate ConfigWard locally")
    execute.add_argument("--corpus")
    execute.add_argument("--repeat", type=int, default=1)
    execute.add_argument("--predictions-only", action="store_true", help="Output normalized results for later scoring")
    execute.add_argument("--require-exact", action="store_true", help="Fail unless all cases are assessed and exactly match")
    external = commands.add_parser("score", help="Score an explicit normalized predictions file without running a tool")
    external.add_argument("predictions")
    external.add_argument("--corpus")
    external.add_argument("--require-exact", action="store_true")
    args = parser.parse_args(argv)
    try:
        corpus = load_corpus(args.corpus)
        if args.command == "corpus":
            _write_json(corpus)
            return 0
        if args.command == "run":
            predictions, timing = run(corpus, repeat=args.repeat)
            report = score(corpus, predictions)
            report["timing"] = timing
            _write_json(predictions if args.predictions_only else report)
        else:
            report = score(corpus, _read_document(args.predictions))
            _write_json(report)
        return int(bool(args.require_exact and
                        report["overall"]["exact_matches"] != report["overall"]["cases"]))
    except BenchmarkError as exc:
        print("Benchmark: " + str(exc), file=sys.stderr)
        return 2
    except (OSError, ValueError, UnicodeError, RecursionError, TypeError):
        print("Benchmark: could not process the local evaluation.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
