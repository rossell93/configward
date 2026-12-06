"""Offline paired measurement of one Workflow text-validation change."""

import sys

sys.dont_write_bytecode = True

import argparse
import hashlib
import inspect
import json
import os
from pathlib import Path
import statistics
import tempfile
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import configward_orchestrator as orchestrator
import configward_router as router
import configward_workflow as workflow

BASELINE_COMMIT = "0daf3f9dc8fb696acac49c972d2e9cffb195cd26"
BASELINE_MODULE_SHA256 = "3f50a9c9e534f9ed2e4247ebc2fd649c742e510e2f78e66854eb5eea0b2eab7c"
BASELINE_TEXT_SHA256 = "2b0b2850caf77da1df8f91c964e888fd4701e4059b63d69992728ae124520178"
WARMUP_ROUNDS = 3
WorkflowError = workflow.WorkflowError
SECRET = workflow.SECRET


def _baseline_text(value, maximum, label, *, multiline=False):
    if not isinstance(value, str) or not value.strip():
        raise WorkflowError(label + " must be nonempty text.")
    try:
        size = len(value.encode("utf-8"))
    except UnicodeError:
        raise WorkflowError(label + " must be valid UTF-8.") from None
    if size > maximum:
        raise WorkflowError(label + " exceeds its UTF-8 byte limit.")
    allowed = "\r\n\t" if multiline else ""
    if any((ord(char) < 32 or ord(char) == 127) and char not in allowed for char in value):
        raise WorkflowError(label + " contains unsupported control characters.")
    if SECRET.search(value):
        raise WorkflowError("Possible credential pattern rejected; do not include credentials.")
    return value


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _hash(data):
    return hashlib.sha256(data).hexdigest()


def _normalized_source(text):
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _function_hash(function):
    source = _normalized_source(inspect.getsource(function))
    source = source.replace("def _baseline_text(", "def _text(", 1)
    return _hash((source.rstrip("\n") + "\n").encode("utf-8"))


def _source_hashes():
    paths = {"bench/workflow-text-01/measure.py": Path(__file__)}
    for name, module in tuple(sys.modules.items()):
        filename = getattr(module, "__file__", None)
        if name.startswith("configward") and filename and Path(filename).suffix == ".py":
            path = Path(filename).resolve()
            _require(path.parent == ROOT, "A ConfigWard helper was not loaded from this checkout.")
            paths[name + ".py"] = path
    return {name: _hash(_normalized_source(path.read_text(encoding="utf-8")).encode("utf-8"))
            for name, path in sorted(paths.items())}


def _canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("ascii")


def _fit_utf8(seed, byte_limit):
    repeated = seed * (byte_limit // len(seed.encode("utf-8")) + 2)
    return repeated.encode("utf-8")[:byte_limit].decode("utf-8", errors="ignore")


def _fixture(directory, count, criteria, criterion_bytes, evidence_bytes, unicode_text):
    seed = ("Vérifier café 東京 🌱; preserve the reviewed result. " if unicode_text else
            "Review the local result and preserve expected behavior. ")
    criterion = _fit_utf8(seed, criterion_bytes)
    evidence = _fit_utf8(seed + "\r\nObserved check.\t", evidence_bytes)
    plan = {
        "format": workflow.FORMAT, "title": "Synthetic planning measurement", "events": [],
        "tasks": [{"id": f"item-{index}", "title": f"Synthetic independent item {index}",
                   "profile": "standard", "depends_on": [] if index < 2 else ["item-0"],
                   "acceptance": [criterion] * criteria} for index in range(count)],
    }
    definition = workflow._definition_digest(plan)
    plan["events"] = [{"task": "item-1", "phase": phase, "evidence": evidence,
                       "definition_sha256": definition}
                      for phase in ("plan", "implement", "check")]
    policy = {
        "format": router.POLICY_FORMAT, "objective": "min-cost",
        "max_estimated_cost_usd_micros": 1000, "max_total_timeout_seconds": 600,
        "profiles": [{"provider": provider, "phases": ["plan", "review", "verify"],
                      "max_risk": "high", "max_complexity": "high", "max_context_bytes": 16000,
                      "estimated_cost_usd_micros": 100, "estimated_latency_ms": 100,
                      "timeout_seconds": 30} for provider in ("codex", "claude")],
    }
    spec = {"format": orchestrator.SPEC_FORMAT, "workers": 2,
            "executables": {provider: str(Path(sys.executable).resolve())
                            for provider in ("codex", "claude")}, "tasks": []}
    contexts = []
    for index in range(2):
        path = directory / f"context-{index}.txt"
        content = (seed + "Reviewed synthetic context.\n") * 40
        path.write_bytes(content.encode("utf-8"))
        contexts.append(path)
        spec["tasks"].append({"task": f"item-{index}", "risk": "low", "complexity": "low",
                              "allow_external_model": True,
                              "context": {"file": str(path), "report": None, "tokenizer": None}})
    return plan, policy, spec, contexts


def _input_snapshot(plan, policy, spec, contexts):
    return (_canonical([plan, policy, spec]), tuple(path.read_bytes() for path in contexts))


def _approvals(result):
    if result.get("format") != orchestrator.PREVIEW_FORMAT:
        return None
    runtime = result["runtime_preview"]
    return {"orchestrator": result["approval_sha256"], "runtime": runtime["approval_sha256"],
            "requests": [item["approval_sha256"] for item in runtime["requests"]]}


def _check_bounds(operation, result, task_count):
    if operation == "workflow.status":
        _require(result["summary"] == {
            "tasks": task_count, "recorded_complete": 0, "ready": 2,
            "blocked": task_count - 2, "recorded_phases": 3, "required_phases": task_count * 5,
        }, "Unexpected workflow task or phase bounds.")
        _require(result["recorded_complete"] is False, "Unexpected completed workflow.")
    else:
        _require(result["status"] == "ready-for-review", "Orchestration preview was not ready.")
        _require(result["routing"]["status"] == "proposed", "Routing was not proposed.")
        runtime = result["runtime_preview"]
        _require(runtime["job_count"] == 2 and runtime["workers"] == 2
                 and len(runtime["requests"]) == 2 and len(result["contexts"]) == 2,
                 "Unexpected preview bounds.")
        for digest in [_approvals(result)["orchestrator"], _approvals(result)["runtime"],
                       *_approvals(result)["requests"]]:
            _require(isinstance(digest, str) and len(digest) == 64,
                     "A preview approval digest was missing.")


def _measure(operation, call, fixture, task_count, samples, methods):
    original_inputs = _input_snapshot(*fixture)
    original_validate = workflow.validate
    audits = {}
    expected_bytes = expected_approvals = None
    expected_result = None
    # Instrumented audit calls are not timed. No validation wrappers remain
    # around either implementation during warmup or measured calls.
    for name, function in methods:
        with patch.object(workflow, "_text", wraps=function) as text_calls, \
             patch.object(workflow, "validate", wraps=original_validate) as validations:
            actual = call()
        _check_bounds(operation, actual, task_count)
        actual_bytes = _canonical(actual)
        if expected_bytes is None:
            expected_bytes, expected_approvals = actual_bytes, _approvals(actual)
            expected_result = actual
        _require(actual_bytes == expected_bytes and _approvals(actual) == expected_approvals,
                 "Audit outputs or approval digests differ.")
        _require(_input_snapshot(*fixture) == original_inputs, "Audit changed an input.")
        audits[name] = {"workflow_validate_calls": validations.call_count,
                        "workflow_text_calls": text_calls.call_count}
    _require(audits["baseline"] == audits["current"], "Validation call counts differ.")

    measurements = []
    verified = {name: 1 for name, _ in methods}
    for round_index in range(WARMUP_ROUNDS + samples):
        ordered = methods if round_index % 2 == 0 else list(reversed(methods))
        row = {"round": round_index - WARMUP_ROUNDS + 1,
               "order": [name for name, _ in ordered]}
        for name, function in ordered:
            with patch.object(workflow, "_text", function):
                started = time.perf_counter_ns()
                actual = call()
                elapsed_ns = time.perf_counter_ns() - started
            # Compare the complete actual output, not merely selected fields or
            # hashes. Serialization, equality and unchanged-input checks are untimed.
            _require(_canonical(actual) == expected_bytes and _approvals(actual) == expected_approvals,
                     "An invocation changed its output or approval digests.")
            _check_bounds(operation, actual, task_count)
            _require(_input_snapshot(*fixture) == original_inputs, "An invocation changed an input.")
            verified[name] += 1
            row[name + "_ms"] = elapsed_ns / 1_000_000
        if round_index >= WARMUP_ROUNDS:
            measurements.append(row)
    summaries = {}
    for name, _ in methods:
        values = [row[name + "_ms"] for row in measurements]
        summaries[name] = {"median_ms": statistics.median(values),
                           "min_ms": min(values), "max_ms": max(values)}
    baseline = summaries["baseline"]["median_ms"]
    current = summaries["current"]["median_ms"]
    return {
        "operation": operation, "raw_samples": measurements, "timings": summaries,
        "baseline_over_current_median_ratio": baseline / current,
        "median_reduction_percent": (baseline - current) / baseline * 100,
        "output_sha256": _hash(expected_bytes), "approval_sha256": expected_approvals,
        "validation_counts_per_untimed_audit": audits,
        "verified_invocations_per_implementation": verified,
        "all_outputs_and_approvals_equal": True, "inputs_unchanged": True,
        "bounded_result": (expected_result["summary"] if operation == "workflow.status" else
                           {"status": expected_result["status"], "routing_status": "proposed",
                            "jobs": 2, "workers": 2, "contexts": 2}),
    }


def run(samples):
    current = workflow._text
    _require(_function_hash(_baseline_text) == BASELINE_TEXT_SHA256,
             "Embedded baseline differs from its reviewed source hash.")
    source_hashes = _source_hashes()
    methods = [("baseline", _baseline_text), ("current", current)]
    report = {
        "format": "configward-workflow-text-measurement-v1",
        "baseline_commit": BASELINE_COMMIT,
        "baseline_workflow_module_sha256_lf": BASELINE_MODULE_SHA256,
        "text_function_sha256_lf": {"baseline": _function_hash(_baseline_text),
                                    "current": _function_hash(current)},
        "current_source_sha256_lf": source_hashes,
        "environment": {"python": ".".join(str(value) for value in sys.version_info[:3]),
                        "implementation": sys.implementation.name,
                        "system": sys.platform,
                        "release": (".".join(str(value) for value in sys.getwindowsversion()[:3])
                                    if hasattr(sys, "getwindowsversion") else os.uname().release),
                        "machine": (os.environ.get("PROCESSOR_ARCHITECTURE", "unknown")
                                    if os.name == "nt" else os.uname().machine)},
        "method": {"samples_per_implementation": samples, "warmup_paired_rounds": WARMUP_ROUNDS,
                   "order": "baseline first in round zero, then alternate including warmups",
                   "clock": "time.perf_counter_ns", "unit": "milliseconds",
                   "timed_scope": "one public function call with normal validation and context reads",
                   "excluded": ["startup", "fixture setup", "instrumented audits", "patch setup",
                                "output comparisons", "unchanged-input checks", "final CLI serialization"],
                   "isolation": "Only workflow._text is swapped; both arms use the current helpers.",
                   "executable": "sys.executable is a regular-file placeholder for preview only; never launched",
                   "guarded_operations": ["subprocess.Popen", "socket.getaddrinfo"],
                   "full_outputs_published": False,
                   "output_hash_scope": "canonical complete actual output; local paths and executable identity remain hashed"},
        "scenarios": [],
    }
    cases = [("small-ascii", 4, 2, 80, 80, False),
             ("medium-ascii", 16, 4, 200, 400, False),
             ("large-ascii", 32, 8, 400, 800, False),
             ("large-unicode", 32, 8, 400, 800, True)]
    with patch("subprocess.Popen", side_effect=AssertionError("Provider launch forbidden")) as processes, \
         patch("socket.getaddrinfo", side_effect=AssertionError("Network lookup forbidden")) as dns, \
         tempfile.TemporaryDirectory(prefix="configward-workflow-text-") as temporary:
        for name, count, criteria, criterion_bytes, evidence_bytes, unicode_text in cases:
            directory = Path(temporary) / name
            directory.mkdir()
            fixture = _fixture(directory, count, criteria, criterion_bytes, evidence_bytes, unicode_text)
            plan, policy, spec, contexts = fixture
            scenario = {
                "name": name, "tasks": count, "criteria_per_task": criteria,
                "criterion_utf8_bytes": len(plan["tasks"][0]["acceptance"][0].encode("utf-8")),
                "evidence_utf8_bytes": len(plan["events"][0]["evidence"].encode("utf-8")),
                "evidence_entries": len(plan["events"]),
                "serialized_plan_bytes": len(workflow._encode(plan).encode("ascii")),
                "context_bytes": [len(path.read_bytes()) for path in contexts],
                "context_sha256": [_hash(path.read_bytes()) for path in contexts],
                "plan_sha256": _hash(_canonical(plan)), "policy_sha256": _hash(_canonical(policy)),
                "spec_sha256": _hash(_canonical(spec)), "operations": [],
            }
            _require(scenario["serialized_plan_bytes"] <= workflow.MAX_BYTES,
                     "Synthetic plan exceeds its normal bound.")
            for operation, call in [("workflow.status", lambda: workflow.status(plan)),
                                    ("orchestrator.preview", lambda: orchestrator.preview(plan, policy, spec))]:
                scenario["operations"].append(_measure(operation, call, fixture, count, samples, methods))
            report["scenarios"].append(scenario)
        _require(processes.call_count == 0 and dns.call_count == 0, "A guarded external operation was attempted.")
    _require(_source_hashes() == source_hashes, "Source changed during measurement.")
    _require(workflow._text is current, "The current validator was not restored.")
    report["guards"] = {"provider_process_attempts": 0, "network_lookup_attempts": 0,
                        "sources_unchanged": True}
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=15, help="Measured paired rounds (default: 15)")
    parser.add_argument("--output", type=Path, required=True, help="New JSON result file in an existing directory")
    args = parser.parse_args(argv)
    if not 1 <= args.samples <= 1000:
        parser.error("--samples must be between 1 and 1000")
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("Choose a new output file in an existing directory")
    report = run(args.samples)
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(report, stream, ensure_ascii=True, indent=2, allow_nan=False)
        stream.write("\n")
    print(json.dumps({"status": "measured", "scenarios": len(report["scenarios"]),
                      "samples_per_implementation": args.samples,
                      "all_outputs_and_approvals_equal": True}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
