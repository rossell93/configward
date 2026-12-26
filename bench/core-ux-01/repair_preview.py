"""Synthetic, preview-only comparison; never launch a configured MCP command."""

import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = {
    "repairable": '{ "mcpServers": { "local": {"command":"example-tool", "args":["--version",],},},}',
    "valid": '{"mcpServers":{"local":{"command":"example-tool","args":["--version"]}}}',
    "risk-shell": '{"mcpServers":{"local":{"command":"sh","args":["-c","echo synthetic"],},},}',
    "unsupported-value": '{"mcpServers":{"local":{"command":42,},},}',
    "duplicate": '{"mcpServers":{"local":{"command":"tool-a","command":"tool-b",},},}',
    "comment": '{"mcpServers":{/* comment */ "local":{"command":"example-tool"},},}',
    "missing": '{"mcpServers":{"local":{"command":,},},}',
    "empty": '{"mcpServers":{},}',
    "bom-crlf": '\ufeff{\r\n"mcpServers": {"local":{"command":"example-tool","args":["café",],},},\r\n}',
}
EXPECTED = {
    "repairable": (0, "ready-for-review"), "valid": (0, "no-repair-needed"),
    "risk-shell": (1, "blocked"), "unsupported-value": (1, "blocked"),
    "duplicate": (1, "blocked"), "comment": (1, "blocked"), "missing": (1, "blocked"),
    "empty": (0, "ready-for-review"), "bom-crlf": (0, "ready-for-review"),
}


def invoke(argv, work):
    env = {**os.environ, "PYTHONPATH": str(ROOT), "PYTHONDONTWRITEBYTECODE": "1"}
    start = time.perf_counter()
    result = subprocess.run([sys.executable, *argv], cwd=work, env=env,
                            capture_output=True, encoding="utf-8", timeout=10)
    elapsed = (time.perf_counter() - start) * 1000
    return result.returncode, json.loads(result.stdout), elapsed


def main():
    observations = []
    with tempfile.TemporaryDirectory(prefix="configward-preview-") as temp:
        work = Path(temp).resolve()
        (work / "project").mkdir()
        (work / "review").mkdir()
        source = work / "project" / ".mcp.json"
        target = work / "review" / ".mcp.json"
        doctor = ["-m", "configward_doctor", str(source), "--json"]
        heal = ["-m", "configward_heal", "preview", str(source), str(target)]
        for name, text in FIXTURES.items():
            raw = text.encode("utf-8")
            source.write_bytes(raw)
            digest = hashlib.sha256(raw).digest()
            paired_ms, direct_ms = [], []
            previous = None
            for i in range(3):
                if i % 2:
                    direct = invoke(heal, work)
                diagnosis = invoke(doctor, work)
                paired = invoke(heal, work)
                if not i % 2:
                    direct = invoke(heal, work)
                code, report, elapsed = paired
                if (code, report) != direct[:2] or (previous is not None and report != previous):
                    raise RuntimeError(f"Preview reports differ for synthetic case {name}")
                if (code, report["status"]) != EXPECTED[name]:
                    raise RuntimeError(f"Unexpected preview status for synthetic case {name}")
                if hashlib.sha256(source.read_bytes()).digest() != digest or target.exists():
                    raise RuntimeError(f"Unexpected file change in synthetic case {name}")
                previous = report
                paired_ms.append(diagnosis[2] + elapsed)
                direct_ms.append(direct[2])
            if name in ("risk-shell", "unsupported-value"):
                expected = ("candidate-has-risk-findings" if name == "risk-shell"
                            else "candidate-has-configuration-findings")
                if not diagnosis[1]["repair_plans"] or expected not in report["reasons"]:
                    raise RuntimeError("Doctor/Heal policy boundary was not observed")
            observations.append({
                "case": name, "doctor_exit": diagnosis[0],
                "doctor_plans": len(diagnosis[1]["repair_plans"]),
                "heal_exit": code, "heal_status": report["status"],
                "heal_reasons": report["reasons"],
                "original_unchanged": True, "destination_absent": True,
                "identical_pairs": 3,
                "paired_median_ms": round(statistics.median(paired_ms), 3),
                "direct_median_ms": round(statistics.median(direct_ms), 3),
            })
    print(json.dumps({"scope": "synthetic preview only", "paired_invocations": 2,
                      "direct_invocations": 1, "observations": observations}, indent=2))


if __name__ == "__main__":
    main()
