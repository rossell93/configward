"""Offline scoring of predeclared, paired agent-development trials."""

import argparse
import hashlib
from itertools import combinations
import json
import re
import statistics
import sys

from configward import SECRET
import configward_benchmark as benchmark


STUDY_FORMAT = "configward-agent-study-v1"
OBSERVATIONS_FORMAT = "configward-agent-observations-v1"
REPORT_FORMAT = "configward-agent-comparison-v1"
STATUSES = ("passed", "failed", "timeout", "error", "not-run")
RESOURCES = ("elapsed_ms", "input_tokens", "output_tokens", "cost_usd_micros")
MAX_TOOLS = 4
MAX_TASKS = 64
MAX_TRIALS = 5
MAX_MEASURE = 10**12
NOTICE = ("Descriptive comparison of caller-supplied observations only. "
          "Study and evidence digests bind declared inputs, not authenticity or execution. "
          "No independent evaluator, provider call or external tool is run. "
          "Missing observations are not successes; missing resource metrics are not zero. "
          "Paired resource differences are not global speed, quality or cost claims.")


def _hex(value, label):
    if not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{64}", value):
        raise benchmark.BenchmarkError(label + " must be a lowercase SHA-256 digest.")
    return value


def _text(value, maximum, label):
    value = benchmark._text(value, maximum, label)
    if SECRET.search(value):
        raise benchmark.BenchmarkError(label + " contains a possible credential.")
    return value


def _integer(value, low, high, label):
    if type(value) is not int or not low <= value <= high:
        raise benchmark.BenchmarkError(label + " is outside its integer range.")
    return value


def _entries(value, count_min, count_max, fields, label):
    if not isinstance(value, list) or not count_min <= len(value) <= count_max:
        raise benchmark.BenchmarkError(label + " count is outside its limit.")
    seen = set()
    for entry in value:
        benchmark._fields(entry, fields, label)
        key = benchmark._id(entry["id"])
        if key in seen:
            raise benchmark.BenchmarkError("Repeated " + label.lower() + " ID.")
        seen.add(key)
    return value


def validate_study(study):
    """Validate a frozen trial grid and the declared shared evaluation conditions."""
    benchmark._fields(study, ("format", "name", "provenance", "model",
                              "environment", "protocol_sha256", "trials_per_task",
                              "tools", "tasks"), "Study")
    if study["format"] != STUDY_FORMAT:
        raise benchmark.BenchmarkError("Unsupported study format.")
    for field, maximum in (("name", 160), ("provenance", 800), ("model", 240),
                           ("environment", 400)):
        _text(study[field], maximum, field)
    _hex(study["protocol_sha256"], "Protocol digest")
    _integer(study["trials_per_task"], 1, MAX_TRIALS, "Trial count")
    tools = _entries(study["tools"], 2, MAX_TOOLS,
                     ("id", "revision", "configuration_sha256"), "Tool")
    for tool in tools:
        _text(tool["revision"], 240, "Tool revision")
        _hex(tool["configuration_sha256"], "Tool configuration digest")
    tasks = _entries(study["tasks"], 1, MAX_TASKS,
                     ("id", "fixture_sha256", "evaluator_sha256"), "Task")
    for task in tasks:
        _hex(task["fixture_sha256"], "Task fixture digest")
        _hex(task["evaluator_sha256"], "Task evaluator digest")
    return study


def study_digest(study):
    validate_study(study)
    canonical = json.dumps(study, ensure_ascii=True, sort_keys=True,
                           separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()


def validate_observations(study, observations):
    digest = study_digest(study)
    benchmark._fields(observations, ("format", "study_sha256", "results"),
                      "Observations")
    if observations["format"] != OBSERVATIONS_FORMAT:
        raise benchmark.BenchmarkError("Unsupported observations format.")
    if observations["study_sha256"] != digest:
        raise benchmark.BenchmarkError("Observations refer to a different study.")
    expected = {(tool["id"], task["id"], trial)
                for tool in study["tools"] for task in study["tasks"]
                for trial in range(1, study["trials_per_task"] + 1)}
    rows = observations["results"]
    if not isinstance(rows, list) or len(rows) != len(expected):
        raise benchmark.BenchmarkError("Provide every declared trial; use not-run for missing trials.")
    by_key = {}
    for row in rows:
        benchmark._fields(row, ("tool", "task", "trial", "status",
                                 "evidence_sha256", *RESOURCES), "Observation")
        key = (benchmark._id(row["tool"]), benchmark._id(row["task"]),
               _integer(row["trial"], 1, MAX_TRIALS, "Trial"))
        if key not in expected or key in by_key:
            raise benchmark.BenchmarkError("Unknown or repeated trial.")
        if row["status"] not in STATUSES:
            raise benchmark.BenchmarkError("Unknown trial status.")
        if row["status"] == "not-run":
            if any(row[k] is not None for k in ("evidence_sha256", *RESOURCES)):
                raise benchmark.BenchmarkError("Unrun trials must not include evidence or measurements.")
        else:
            _hex(row["evidence_sha256"], "Evidence digest")
            _integer(row["elapsed_ms"], 0, MAX_MEASURE, "Elapsed milliseconds")
            for resource in RESOURCES[1:]:
                if row[resource] is not None:
                    _integer(row[resource], 0, MAX_MEASURE, resource)
            if (row["input_tokens"] is None) != (row["output_tokens"] is None):
                raise benchmark.BenchmarkError("Report both token counts or neither.")
        by_key[key] = row
    return by_key


def template(study):
    digest = study_digest(study)
    return {"format": OBSERVATIONS_FORMAT, "study_sha256": digest,
            "results": [{"tool": tool["id"], "task": task["id"], "trial": trial,
                         "status": "not-run", "evidence_sha256": None,
                         **{resource: None for resource in RESOURCES}}
                        for tool in study["tools"] for task in study["tasks"]
                        for trial in range(1, study["trials_per_task"] + 1)]}


def _ratio(n, d):
    return n / d if d else None


def _resource(row, name):
    if name == "total_tokens":
        if row["input_tokens"] is None:
            return None
        return row["input_tokens"] + row["output_tokens"]
    return row[name]


def _aggregate(rows):
    counts = {status: sum(row["status"] == status for row in rows) for status in STATUSES}
    attempted = len(rows) - counts["not-run"]
    resources = {}
    for name in ("elapsed_ms", "total_tokens", "cost_usd_micros"):
        measured = [value for row in rows if (value := _resource(row, name)) is not None]
        resources[name] = {"measured_trials": len(measured),
                           "attempted_trials": attempted,
                           "total": sum(measured) if measured else None,
                           "median": statistics.median(measured) if measured else None}
    return {"scheduled_trials": len(rows), "attempted_trials": attempted,
            "status_counts": counts, "coverage": _ratio(attempted, len(rows)),
            "pass_rate_all_scheduled": _ratio(counts["passed"], len(rows)),
            "pass_rate_attempted": _ratio(counts["passed"], attempted),
            "resources": resources}


def _pair_resources(pairs):
    result = {}
    for name in ("elapsed_ms", "total_tokens", "cost_usd_micros"):
        values = [(a, b) for left, right in pairs
                  if (a := _resource(left, name)) is not None
                  and (b := _resource(right, name)) is not None]
        result[name] = {
            "eligible_pairs": len(pairs), "measured_pairs": len(values),
            "left_total": sum(a for a, _ in values) if values else None,
            "right_total": sum(b for _, b in values) if values else None,
            "median_left_minus_right": statistics.median(a - b for a, b in values)
            if values else None,
        }
    return result


def _summarize_keys(study, rows, keys):
    """Summarize already validated rows for the selected task/trial keys."""
    tools = [tool["id"] for tool in study["tools"]]
    summaries = {tool: _aggregate([rows[tool, task, trial] for task, trial in keys])
                 for tool in tools}
    pairs = []
    for left, right in combinations(tools, 2):
        all_pairs = [(rows[left, task, trial], rows[right, task, trial])
                     for task, trial in keys]
        attempted = [(a, b) for a, b in all_pairs
                     if a["status"] != "not-run" and b["status"] != "not-run"]
        both_pass = [(a, b) for a, b in attempted
                     if a["status"] == b["status"] == "passed"]
        left_only = sum(a["status"] == "passed" and b["status"] != "passed"
                        for a, b in attempted)
        right_only = sum(b["status"] == "passed" and a["status"] != "passed"
                         for a, b in attempted)
        neither = len(attempted) - len(both_pass) - left_only - right_only
        pairs.append({"left": left, "right": right,
                      "scheduled_pairs": len(keys), "both_attempted": len(attempted),
                      "unpaired_due_to_not_run": len(keys) - len(attempted),
                      "both_passed": len(both_pass), "left_only_passed": left_only,
                      "right_only_passed": right_only, "neither_passed": neither,
                      "resources_both_attempted": _pair_resources(attempted),
                      "resources_both_passed": _pair_resources(both_pass)})
    return {"tools": [{**tool, **summaries[tool["id"]]} for tool in study["tools"]],
            "pairwise": pairs}


def compare(study, observations, *, by_task=False):
    """Report quality and resources, optionally broken down by declared task."""
    rows = validate_observations(study, observations)
    keys = [(task["id"], trial) for task in study["tasks"]
            for trial in range(1, study["trials_per_task"] + 1)]
    report = {"format": REPORT_FORMAT, "study_sha256": study_digest(study),
            "study_name": study["name"], "provenance": study["provenance"],
            "model": study["model"], "environment": study["environment"],
            "protocol_sha256": study["protocol_sha256"],
            "trials_per_task": study["trials_per_task"],
            "tasks": len(study["tasks"]),
            **_summarize_keys(study, rows, keys), "notice": NOTICE}
    if by_task:
        report["by_task"] = [
            {**task, **_summarize_keys(
                study, rows, [(task["id"], trial)
                              for trial in range(1, study["trials_per_task"] + 1)])}
            for task in study["tasks"]
        ]
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("digest", "template", "score"):
        command = commands.add_parser(name)
        command.add_argument("study")
        if name == "score":
            command.add_argument("observations")
            command.add_argument("--by-task", action="store_true",
                                 help="Include separate summaries and paired metrics for each task.")
    args = parser.parse_args(argv)
    try:
        study = validate_study(benchmark._read_document(args.study))
        if args.command == "digest":
            output = {"study_sha256": study_digest(study)}
        elif args.command == "template":
            output = template(study)
        else:
            output = compare(study, benchmark._read_document(args.observations),
                             by_task=args.by_task)
        benchmark._write_json(output)
    except benchmark.BenchmarkError as exc:
        print("Agent comparison: " + str(exc), file=sys.stderr)
        return 2
    except (OSError, ValueError, UnicodeError, RecursionError, TypeError):
        print("Agent comparison: could not process the selected input.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
