"""Frozen acceptance checks for the competitive design. No provider calls."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib

CODE_CHECKS = {
    "inventory-fix": ("empty", "duplicate-order", "case-unicode", "single", "input-preserved"),
    "booking-feature": ("empty", "touching", "nested-chain", "negative-separated", "input-preserved"),
}
REPAIR = ('{\n  "mcpServers": {\n    "example": {\n'
          '      "command": "example-tool",\n'
          '      "args": ["--label", "café,}", "", "[x,]"]\n'
          '    }\n  },\n  "note": "keep ,} literal"\n}\n')


def _pairs(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("Duplicate key")
        out[key] = value
    return out


def _reject(_value):
    raise ValueError("Invalid constant")


def strict_json(text):
    return json.loads(text, object_pairs_hook=_pairs, parse_constant=_reject)


def same(left, right):
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(same(left[k], right[k]) for k in left)
    if isinstance(left, list):
        return len(left) == len(right) and all(same(a, b) for a, b in zip(left, right))
    return left == right


def data_checks(task, files):
    if task["id"] == "json-repair":
        return {"exact-repair": files[".mcp.json"] == REPAIR}
    reference = task["files"][".mcp.json"]
    original = tomllib.loads(task["files"][".codex/config.toml"])
    expected = original["mcp_servers"].copy()
    for name, entry in strict_json(reference)["mcpServers"].items():
        expected[name] = {key: value for key, value in entry.items() if key != "type"}
    original["mcp_servers"] = expected
    preserved = files[".mcp.json"] == reference
    try:
        actual = tomllib.loads(files[".codex/config.toml"])
        valid = same(actual, original)
    except (ValueError, RecursionError):
        valid = False
    return {"reference-preserved": preserved, "exact-target-values": valid}


def code_checks(task, files, *, execute_reviewed_code):
    if not execute_reviewed_code:
        raise ValueError("Code grading requires explicit --execute-reviewed-code in an isolated environment.")
    checks = CODE_CHECKS[task["id"]]
    name, = task["files"]
    with tempfile.TemporaryDirectory(prefix="cw-competitive-grade-") as directory:
        root = Path(directory)
        candidate = root / name
        candidate.write_bytes(files[name].encode("utf-8"))
        result = root / "result.json"
        # This is not a sandbox. Only run reviewed code in an independently
        # isolated, credential-free environment. No ambient secret env is
        # deliberately supplied. Suppress arbitrary child console output.
        env = {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR")
               if key in os.environ}
        try:
            proc = subprocess.run(
                [sys.executable, "-I", "-S", str(Path(__file__).with_name("code_grade.py").resolve()),
                 task["id"], str(candidate), str(result)], cwd=root, env=env,
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, timeout=20, check=False)
            if proc.returncode or not result.is_file() or result.is_symlink() or result.stat().st_size > 8192:
                return dict.fromkeys(checks, False)
            raw = result.read_bytes()
            observed = strict_json(raw.decode("utf-8"))
            if (not isinstance(observed, dict) or set(observed) != set(checks)
                    or any(type(v) is not bool for v in observed.values())):
                return dict.fromkeys(checks, False)
            return observed
        except (OSError, ValueError, RecursionError, subprocess.TimeoutExpired):
            return dict.fromkeys(checks, False)


def grade(task, files, *, execute_reviewed_code=False):
    if (not isinstance(files, dict) or not set(files) <= set(task["files"])
            or any(not isinstance(value, str) or len(value.encode("utf-8")) > 256000
                   for value in files.values())):
        raise ValueError("Invalid submitted snapshot.")
    if set(files) != set(task["files"]):
        return {"passed": False, "checks": {"required-files-present": False}}
    checks = (data_checks(task, files) if task["kind"] == "data"
              else code_checks(task, files, execute_reviewed_code=execute_reviewed_code))
    return {"passed": all(checks.values()), "checks": checks}
