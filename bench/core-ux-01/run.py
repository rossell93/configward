"""Measure two local ways to prepare the same synthetic migration preview."""

import argparse
import hashlib
import json
from pathlib import Path
import platform
import statistics
import subprocess
import tempfile
import time


REFERENCE = {"mcpServers": {"local": {"type": "stdio", "command": "demo-server", "args": ["--example"]}, "remote": {"type": "http", "url": "https://example.invalid/mcp"}}}
TARGET = '''model = "example-model"

[mcp_servers.local]
command = "old-demo-server"
args = ["--example"]

[mcp_servers.remote]
url = "https://example.invalid/mcp"

[mcp_servers.extra]
command = "target-only-server"
'''


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fixture(root, unsupported=False):
    (root / ".codex").mkdir(parents=True)
    (root / "review").mkdir()
    r, t, o = root / ".mcp.json", root / ".codex/config.toml", root / "review/config.toml"
    reference = json.loads(json.dumps(REFERENCE))
    if unsupported:
        reference["mcpServers"]["local"]["disabled"] = True
    r.write_text(json.dumps(reference, indent=2) + "\n", encoding="utf-8")
    t.write_text(TARGET, encoding="utf-8")
    return r, t, o


def execute(command, expected, cwd):
    p = subprocess.run(command, cwd=cwd, text=True, capture_output=True, timeout=30)
    require(p.returncode == expected, f"Unexpected exit {p.returncode}; expected {expected}")
    return p.stdout


def experiment(bin_dir, repeats):
    suffix = ".exe" if platform.system() == "Windows" else ""
    executable = lambda name: str(bin_dir / (name + suffix))
    with tempfile.TemporaryDirectory(prefix="configward-core-ux-") as temp:
        base = Path(temp)
        version = execute([executable("configward"), "--version"], 0, base).strip()
        require(version == "0.5.0", "Use the documented 0.5.0 wheel for this comparison")
        task = base / "task"
        r, t, o = fixture(task)
        original = (digest(r), digest(t))
        scan = [executable("configward"), str(task), "--strict", "--require-coverage"]
        compare = [executable("configward-compare"), "--from", "claude", "--to", "codex", "--allow-target-extra", str(r), str(t)]
        preview = [executable("configward-migrate"), "preview", str(r), str(t), str(o)]
        observations = []
        reports = []
        for pair in range(repeats):
            order = ("baseline", "direct") if pair % 2 == 0 else ("direct", "baseline")
            for route in order:
                start = time.perf_counter()
                if route == "baseline":
                    scan_result = execute(scan, 0, base)
                    require("2 file(s) checked; 0 finding(s)." in scan_result and "Coverage complete: 2/2" in scan_result, "Unexpected scanner coverage or findings")
                    cmp = json.loads(execute(compare, 1, base))
                    require(cmp["status"] == "drift" and cmp["coverage_complete"] and cmp["summary"]["different"] == 1 and cmp["summary"]["ignored_extra"] == 1, "Expected one confirmed drift and an ignored extra")
                result = json.loads(execute(preview, 0, base))
                elapsed = (time.perf_counter() - start) * 1000
                require(result["status"] == "ready-for-review" and result["changes"] == [{"server": "local", "action": "replace", "fields": ["command"]}], "Wrong migration preview")
                require(result["preserved_target_only_servers"] == 1 and result["preserved_target_settings"] == 1, "Unrelated target settings not preserved")
                require(result["verification"] == {"reference_matches": 2, "full_toml_values_preserved_except_changes": True, "configuration_findings": 0}, "Candidate verification failed")
                require((digest(r), digest(t)) == original and not o.exists(), "Preview changed an input or wrote the output")
                reports.append(result)
                observations.append({"pair": pair + 1, "route": route, "commands": 3 if route == "baseline" else 1, "elapsed_ms": round(elapsed, 3)})
        require(all(report == reports[0] for report in reports), "Preview reports differed")
        u, v, w = fixture(base / "unsupported", unsupported=True)
        originals = (digest(u), digest(v))
        execute([executable("configward-compare"), "--from", "claude", "--to", "codex", "--allow-target-extra", str(u), str(v)], 2, base)
        execute([executable("configward-migrate"), "preview", str(u), str(v), str(w)], 2, base)
        require((digest(u), digest(v)) == originals and not w.exists(), "Unsupported request changed files")
        summary = {}
        for route in ("baseline", "direct"):
            samples = [o["elapsed_ms"] for o in observations if o["route"] == route]
            summary[route] = {"commands": 3 if route == "baseline" else 1, "samples": len(samples), "median_ms": round(statistics.median(samples), 3), "min_ms": min(samples), "max_ms": max(samples)}
        return {
            "version": version,
            "python": platform.python_version(),
            "platform": platform.system() + " " + platform.machine(),
            "goal": "Prepare a reviewed migration preview, not a general audit",
            "summary": summary,
            "observations": observations,
            "identical_preview_reports": len(reports),
            "unsupported_compare_exit": 2,
            "unsupported_preview_exit": 2,
            "originals_preserved": True,
            "no_output_created": True,
            "preview_verification": reports[0]["verification"],
            "limits": "Synthetic project-authored fixture; local subprocess elapsed time only. No human decision time, agent or provider tests, or cross-tool speed claim. Compare alone is still the correct read-only route."
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin-dir", type=Path, required=True, help="Dedicated 0.5.0 venv bin (or Scripts) directory")
    parser.add_argument("--repeats", type=int, default=10, choices=range(2, 31), metavar="2-30")
    args = parser.parse_args()
    print(json.dumps(experiment(args.bin_dir.resolve(), args.repeats), indent=2))


if __name__ == "__main__":
    main()
