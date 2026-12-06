"""Replay published evidence without model calls or ConfigWard imports."""
import hashlib
import json
from pathlib import Path
import sys

import grade

ROOT = Path(__file__).resolve().parent
PROTOCOL_SHA256 = "d49d9bff422e5e60d3021b98e119f8bdcdbb0b382e9d862ca465447eaef978c1"
MANIFEST_SHA256 = "1c6c02076327c768d8d16cd1ac5c2e3d9be21231558e42d10313cc045c2a23ca"
ARMS = ("configward", "baseline")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(relative):
    return grade.parse_strict_object((ROOT / relative).read_text(encoding="utf-8"))


def verify():
    expected_files = set(grade.FROZEN_FILES) | {
        "fixtures/manifest.json", "protocol.json", "developer-instructions.txt",
    } | {f"runs/{arm}/{name}.json" for arm in ARMS for name in ("result", "submission", "grade")}
    manifest = read_json("evidence-manifest.json")
    require(set(manifest["files"]) == expected_files, "Unexpected evidence file set")
    for relative in sorted(expected_files):
        path = ROOT / relative
        record = manifest["files"][relative]
        require(not path.is_symlink(), f"Symlink in evidence: {relative}")
        require(digest(path) == record["sha256"] and path.stat().st_size == record["bytes"],
                f"Evidence bytes changed: {relative}")
    require(digest(ROOT / "protocol.json") == PROTOCOL_SHA256, "Protocol changed")
    require(digest(ROOT / "fixtures/manifest.json") == MANIFEST_SHA256, "Frozen manifest changed")
    protocol = read_json("protocol.json")
    require(digest(ROOT / "developer-instructions.txt") ==
            protocol["common_developer_instructions_sha256"], "Instructions changed")
    rows = {}
    for arm in ARMS:
        report = grade.grade_bytes((ROOT / f"runs/{arm}/submission.json").read_bytes())
        require(report == read_json(f"runs/{arm}/grade.json"), f"Grade mismatch: {arm}")
        require(report["passed"] is True, f"Submission failed: {arm}")
        result = read_json(f"runs/{arm}/result.json")
        require(result["arm"] == arm and result["status"] == "completed", f"Run not completed: {arm}")
        require(result["token_usage_complete"] is True, f"Incomplete usage: {arm}")
        require(result["tool_calls"] == [], f"Unexpected tool call record: {arm}")
        require(result["prompt_sha256"] == protocol["task_sha256"], f"Prompt mismatch: {arm}")
        require(result["reference_sha256"] == digest(ROOT / "fixtures/reference.toml"),
                f"Reference mismatch: {arm}")
        preflight = result["preflight"]
        require(preflight["model"] == protocol["model"] and
                preflight["reasoningEffort"] == protocol["reasoning_effort"], f"Model mismatch: {arm}")
        require(preflight["dynamic_tools"] == ["validate_json"] +
                (["configward_review"] if arm == "configward" else []), f"Tool exposure mismatch: {arm}")
        usage = result["token_usage"]
        require(all(type(value) is int and value >= 0 for value in usage.values()), f"Invalid usage: {arm}")
        require(usage["totalTokens"] == usage["inputTokens"] + usage["outputTokens"],
                f"Usage totals mismatch: {arm}")
        require(abs(result["session_elapsed_ms"] - result["startup_ms"] - result["elapsed_ms"]) < 0.001,
                f"Timing totals mismatch: {arm}")
        rows[arm] = {
            "passed": report["passed"], "tool_calls": len(result["tool_calls"]),
            "elapsed_ms": result["elapsed_ms"], "token_usage": usage,
            "cost_usd_micros": result["cost_usd_micros"],
        }
    require((ROOT / "runs/configward/submission.json").read_bytes() ==
            (ROOT / "runs/baseline/submission.json").read_bytes(), "Submissions differ")
    left, right = rows["configward"], rows["baseline"]
    return {
        "evidence_integrity": True, "observations": rows,
        "configward_minus_baseline": {
            "elapsed_ms": round(left["elapsed_ms"] - right["elapsed_ms"], 3),
            "input_tokens": left["token_usage"]["inputTokens"] - right["token_usage"]["inputTokens"],
            "output_tokens": left["token_usage"]["outputTokens"] - right["token_usage"]["outputTokens"],
        },
        "scope": "Offline integrity, regrading and arithmetic only; does not authenticate provider execution.",
    }


if __name__ == "__main__":
    try:
        print(json.dumps(verify(), indent=2))
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Evidence verification failed: {error}", file=sys.stderr)
        raise SystemExit(1)
