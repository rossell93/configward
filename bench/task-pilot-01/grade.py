"""Independent, standard-library-only evaluator for the frozen data-only pilot.

No participant-generated code is imported or executed. ConfigWard is not used
to decide task success. This module and the expected answer remain private.
"""

import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
DEFAULT_FIXTURES = ROOT / "fixtures"
MAX_BYTES = 1_000_000
SELECTED = ("catalog", "telemetry", "archive")
FROZEN_FILES = (
    "fixtures/reference.toml", "fixtures/target/.mcp.json", "fixtures/expected.json",
    "fixtures/task.txt", "fixtures/metadata.json", "grade.py", "evaluator_selfcheck.py",
)
CHECK_NAMES = (
    "frozen_inputs_unchanged", "strict_json_object", "catalog_exact", "telemetry_exact",
    "archive_exact", "server_name_set_exact", "target_only_servers_preserved",
    "unrelated_target_settings_preserved", "no_unexpected_additions", "complete_document_exact",
)


class InvalidJSON(ValueError):
    pass


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InvalidJSON("duplicate-key")
        result[key] = value
    return result


def _reject_constant(_value):
    raise InvalidJSON("nonstandard-number")


def _finite_float(value):
    number = float(value)
    if not math.isfinite(number):
        raise InvalidJSON("nonfinite-number")
    return number


def _validate_strings(value):
    if isinstance(value, str):
        value.encode("utf-8", errors="strict")
    elif isinstance(value, list):
        for item in value:
            _validate_strings(item)
    elif isinstance(value, dict):
        for key, item in value.items():
            _validate_strings(key)
            _validate_strings(item)


def parse_strict_object(text):
    """Decode one bounded JSON object, rejecting ambiguous or invalid values."""
    if not isinstance(text, str):
        raise InvalidJSON("expected-text")
    try:
        if len(text.encode("utf-8", errors="strict")) > MAX_BYTES:
            raise InvalidJSON("candidate-too-large")
        value = json.loads(text, object_pairs_hook=_unique_object,
                           parse_constant=_reject_constant, parse_float=_finite_float)
        if type(value) is not dict:
            raise InvalidJSON("root-not-object")
        _validate_strings(value)
        return value
    except InvalidJSON:
        raise
    except (ValueError, UnicodeError, RecursionError):
        raise InvalidJSON("invalid-json-or-unicode") from None


def strict_equal(actual, expected):
    """Recursive semantic equality without Python bool/int/float coercion."""
    if type(actual) is not type(expected):
        return False
    if isinstance(expected, dict):
        return actual.keys() == expected.keys() and all(
            strict_equal(actual[key], expected[key]) for key in expected)
    if isinstance(expected, list):
        return len(actual) == len(expected) and all(
            strict_equal(left, right) for left, right in zip(actual, expected))
    return actual == expected


def _no_additions(actual, expected):
    if isinstance(actual, dict):
        return isinstance(expected, dict) and not (actual.keys() - expected.keys()) and all(
            _no_additions(value, expected[key]) for key, value in actual.items())
    if isinstance(actual, list):
        return isinstance(expected, list) and len(actual) <= len(expected) and all(
            _no_additions(left, right) for left, right in zip(actual, expected))
    return True


def check_fixture_integrity(fixture_dir=None):
    fixtures = Path(fixture_dir) if fixture_dir is not None else DEFAULT_FIXTURES
    root = fixtures.parent
    mismatches = []
    manifest_hash = None
    try:
        raw = (fixtures / "manifest.json").read_bytes()
        manifest_hash = hashlib.sha256(raw).hexdigest()
        manifest = parse_strict_object(raw.decode("utf-8"))
        records = manifest["files"]
        if set(records) != set(FROZEN_FILES):
            raise ValueError("unexpected-manifest-file-set")
        for relative in FROZEN_FILES:
            path = root / relative
            data = path.read_bytes()
            if (path.is_symlink() or records[relative]["sha256"] != hashlib.sha256(data).hexdigest()
                    or records[relative]["bytes"] != len(data)):
                mismatches.append(relative)
    except (OSError, KeyError, TypeError, ValueError, UnicodeError, RecursionError):
        mismatches.append("manifest-or-file-unreadable")
    return {"passed": not mismatches, "mismatches": mismatches, "manifest_sha256": manifest_hash}


def _base_report(integrity):
    checks = dict.fromkeys(CHECK_NAMES, False)
    checks["frozen_inputs_unchanged"] = integrity["passed"]
    return {
        "schema": "configward-task-pilot-grade-v1", "fixture_id": "mcp-route-refresh",
        "status": "fail", "passed": False, "checks": checks,
        "errors": [], "fixture_integrity": integrity,
        "scoring": "Overall exact acceptance; diagnostics are not weighted quality scores.",
    }


def grade_text(text, fixture_dir=None):
    """Return a JSON-serializable report; invalid evaluator state is unscored."""
    fixtures = Path(fixture_dir) if fixture_dir is not None else DEFAULT_FIXTURES
    report = _base_report(check_fixture_integrity(fixtures))
    if not report["checks"]["frozen_inputs_unchanged"]:
        report.update(status="invalid-evaluation", passed=None)
        report["errors"].append("frozen-fixture-or-evaluator-changed")
        return report
    try:
        expected = parse_strict_object((fixtures / "expected.json").read_text(encoding="utf-8"))
        original = parse_strict_object((fixtures / "target/.mcp.json").read_text(encoding="utf-8"))
    except (OSError, InvalidJSON):
        report.update(status="invalid-evaluation", passed=None)
        report["errors"].append("invalid-frozen-grading-data")
        return report
    try:
        actual = parse_strict_object(text)
    except InvalidJSON as error:
        report["errors"].append(str(error))
        return report
    checks = report["checks"]
    checks["strict_json_object"] = True
    servers = actual.get("mcpServers")
    if isinstance(servers, dict):
        for name in SELECTED:
            checks[name + "_exact"] = name in servers and strict_equal(
                servers[name], expected["mcpServers"][name])
        checks["server_name_set_exact"] = servers.keys() == expected["mcpServers"].keys()
        extras = {name: value for name, value in original["mcpServers"].items() if name not in SELECTED}
        checks["target_only_servers_preserved"] = all(
            name in servers and strict_equal(servers[name], value) for name, value in extras.items())
    checks["unrelated_target_settings_preserved"] = strict_equal(
        {key: value for key, value in actual.items() if key != "mcpServers"},
        {key: value for key, value in original.items() if key != "mcpServers"})
    checks["no_unexpected_additions"] = _no_additions(actual, expected)
    checks["complete_document_exact"] = strict_equal(actual, expected)
    report["passed"] = all(checks.values())
    report["status"] = "pass" if report["passed"] else "fail"
    if not report["passed"]:
        report["errors"].append("candidate-does-not-match-complete-intended-document")
    return report


def grade_bytes(data, fixture_dir=None):
    try:
        text = data.decode("utf-8", errors="strict")
    except UnicodeError:
        report = grade_text("", fixture_dir=fixture_dir)
        if report["status"] != "invalid-evaluation":
            report["errors"] = ["invalid-utf8"]
        return report
    return grade_text(text, fixture_dir=fixture_dir)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", help="UTF-8 candidate file, or - for stdin")
    args = parser.parse_args(argv)
    try:
        if args.candidate == "-":
            data = sys.stdin.buffer.read(MAX_BYTES + 1)
        else:
            with Path(args.candidate).open("rb") as handle:
                data = handle.read(MAX_BYTES + 1)
        report = grade_bytes(data)
    except OSError:
        report = _base_report(check_fixture_integrity())
        report.update(status="invalid-evaluation", passed=None)
        report["errors"] = ["candidate-unreadable"]
    print(json.dumps(report, ensure_ascii=True, indent=2))
    return 2 if report["status"] == "invalid-evaluation" else (0 if report["passed"] else 1)


if __name__ == "__main__":
    raise SystemExit(main())
