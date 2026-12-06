"""Verify this checkout's pilot evidence offline with Python 3.11+."""

from collections import Counter
import hashlib
import json
from pathlib import Path, PurePosixPath, PureWindowsPath
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from configward import _reject_json_constant, _unique_json_object
from configward_agent_benchmark import compare


def parse(data):
    return json.loads(data, object_pairs_hook=_unique_json_object, parse_constant=_reject_json_constant)


def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False)


def match(actual, expected, label):
    if canonical(actual) != canonical(expected):
        raise ValueError(f"Mismatch: {label}")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def verify_inputs(study):
    match(digest((HERE / "protocol.md").read_bytes()), study["protocol_sha256"], "protocol")
    match(sorted(t["id"] for t in study["tools"]), ["baseline", "configward"], "pilot profiles")
    match(sorted(t["id"] for t in study["tasks"]), ["diagnosis", "migration"], "pilot tasks")
    match(study["trials_per_task"], 2, "pilot repetitions")
    for tool in study["tools"]:
        profile = HERE / "profiles" / (tool["id"] + ".md")
        match(digest(profile.read_bytes()), tool["configuration_sha256"], profile.name)
    for task in study["tasks"]:
        directory = HERE / task["id"]
        files = parse((directory / "input.json").read_bytes())
        manifest = {name: digest(content.encode("utf-8")) for name, content in files.items()}
        match(digest(canonical(manifest).encode("ascii")), task["fixture_sha256"], f"{directory.name} fixture")
        match(digest((directory / "grade.py").read_bytes()), task["evaluator_sha256"], f"{directory.name} grader")


def replay(task, files):
    with tempfile.TemporaryDirectory(prefix="cw-pilot-replay-") as temp:
        project = Path(temp) / "project"
        project.mkdir()
        for name, content in files.items():
            path = PurePosixPath(name)
            if (not path.parts or path.is_absolute() or ".." in path.parts or path.as_posix() != name
                    or "\\" in name or ":" in name
                    or any(p.endswith((".", " ")) or PureWindowsPath(p).is_reserved() for p in path.parts)):
                raise ValueError(f"Unsafe submission path: {name!r}")
            target = project.joinpath(*path.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as handle:
                handle.write(content.encode("utf-8"))
        # Only the repository's digest-checked grader is executed. The snapshot
        # is a data argument and isolated Python ignores its modules and hooks.
        proc = subprocess.run([sys.executable, "-I", "-S", str(HERE / task / "grade.py"), str(project)],
                              cwd=temp, stdin=subprocess.DEVNULL, capture_output=True, timeout=60, check=False)
        stdout = proc.stdout.decode().replace(temp, "<snapshot>").replace(str(HERE), "<study>")
        return proc.returncode, parse(stdout)


def verify():
    study = parse((HERE / "study.json").read_bytes())
    observations = parse((HERE / "observations.json").read_bytes())
    comparison = compare(study, observations)  # Also validates the study binding and complete grid.
    verify_inputs(study)
    directory = HERE / "evidence"
    expected_files = []
    counts = Counter()
    for row in observations["results"]:
        task, arm, trial, status = (row[k] for k in ("task", "tool", "trial", "status"))
        counts[status] += 1
        if status == "not-run":
            continue
        filename = f"{task}-{arm}-{trial}.json"
        expected_files.append(filename)
        raw = (directory / filename).read_bytes()
        match(digest(raw), row["evidence_sha256"], f"{filename} bytes")
        ev = parse(raw)
        match([ev[k] for k in ("task", "arm", "repeat", "status", "elapsed_ms")],
              [task, arm, trial, status, row["elapsed_ms"]], f"{filename} observation")
        match((ev["end_monotonic_ns"] - ev["start_monotonic_ns"]) // 10**6, row["elapsed_ms"],
              f"{filename} elapsed time")
        if status in ("passed", "failed"):
            code, result = replay(task, ev["files"])
            match(result, ev["grader"]["result"], f"{filename} grader output")
            match(result["passed"], status == "passed", f"{filename} outcome")
            match(code, ev["grader"]["returncode"], f"{filename} grader exit")
            match(code, 0 if status == "passed" else 1, f"{filename} exit for status")
            match(bool(ev["calls"]), arm == "configward", f"{filename} CLI call evidence")
            match(ev["error"], None, f"{filename} completion")
    match(sorted(p.name for p in directory.glob("*.json")), sorted(expected_files), "evidence inventory")
    match(parse((HERE / "comparison.json").read_bytes()), comparison, "saved comparison")
    return {"verified_rows": sum(counts.values()), "evidence_files": len(expected_files),
            "replayed_graders": counts["passed"] + counts["failed"], "status_counts": dict(counts)}


if __name__ == "__main__":
    try:
        print(json.dumps(verify(), sort_keys=True))
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError, subprocess.TimeoutExpired) as exc:
        sys.exit(f"Pilot verification failed: {exc}")
