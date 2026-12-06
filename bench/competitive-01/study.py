"""Freeze, stage, grade and score the fixed competitive study; never invoke agents."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
import configward_agent_benchmark as benchmark
import configward_quality_gate as gate
import grader

ARMS = ("baseline", "configward", "superpowers", "ecc")
REPEATS = 4
DEADLINE = 900000
EVIDENCE_FORMAT = "configward-competitive-evidence-v1"
LIMIT = 1500000


def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def read(path, maximum=LIMIT):
    return gate._json(gate._read(path, maximum))


def fields(value, expected):
    if not isinstance(value, dict) or set(value) != set(expected):
        raise ValueError("Unexpected or missing fields.")


def hex_digest(value):
    benchmark._hex(value, "SHA-256")
    return value


def design():
    tasks = read(HERE / "tasks.json")
    pins = read(HERE / "profiles.json")
    if tuple(pins) != ARMS or tuple(t["id"] for t in tasks) != (
            "inventory-fix", "booking-feature", "mcp-merge", "json-repair"):
        raise ValueError("Unexpected fixed design.")
    return tasks, pins


def freeze(conditions):
    fields(conditions, ("model", "environment", "configurations"))
    configs = conditions["configurations"]
    fields(configs, ARMS)
    tasks, pins = design()
    evaluator = digest(canonical({name: digest((HERE / name).read_bytes())
                                  for name in ("grader.py", "code_grade.py", "study.py")}))
    study = {
        "format": benchmark.STUDY_FORMAT,
        "name": "Competitive paired study 01 — coding and MCP maintenance",
        "provenance": "New first-party synthetic tasks, frozen protocol, identical grading across four arms; external independent review remains required.",
        "model": conditions["model"], "environment": conditions["environment"],
        "protocol_sha256": digest((HERE / "protocol.md").read_bytes()),
        "trials_per_task": REPEATS,
        "tools": [{"id": arm, "revision": pins[arm]["revision"],
                   "configuration_sha256": hex_digest(configs[arm])} for arm in ARMS],
        "tasks": [{"id": task["id"], "fixture_sha256": digest(canonical(task)),
                   "evaluator_sha256": evaluator} for task in tasks],
    }
    benchmark.validate_study(study)
    return study


def verify_study(study):
    benchmark.validate_study(study)
    conditions = {"model": study["model"], "environment": study["environment"],
                  "configurations": {item["id"]: item["configuration_sha256"]
                                     for item in study["tools"]}}
    if canonical(study) != canonical(freeze(conditions)):
        raise ValueError("Study does not match the fixed design or evaluator bytes.")
    return study


def schedule(study):
    verify_study(study)
    orders = ((0, 1, 3, 2), (1, 2, 0, 3), (2, 3, 1, 0), (3, 0, 2, 1))
    rows = []
    for index, task in enumerate(study["tasks"]):
        for trial in range(1, REPEATS + 1):
            for position in orders[(index + trial - 1) % REPEATS]:
                rows.append({"position": len(rows) + 1, "task": task["id"],
                             "trial": trial, "tool": ARMS[position]})
    return {"study_sha256": benchmark.study_digest(study), "deadline_ms": DEADLINE, "runs": rows}


def get_task(task_id):
    tasks, _ = design()
    return next(t for t in tasks if t["id"] == task_id)


def stage(study, task_id, tool, trial, destination):
    rows = schedule(study)["runs"]
    if not any((row["task"], row["tool"], row["trial"]) == (task_id, tool, trial) for row in rows):
        raise ValueError("Unknown study cell.")
    task = get_task(task_id)
    root = Path(destination)
    root.mkdir(exist_ok=False)
    work = root / "work"
    work.mkdir()
    # Only fixed, repository-authored fixture paths are written. No
    # evaluator, sample solution, profile or other trial is staged.
    for name, content in task["files"].items():
        path = work / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.encode("utf-8"))
    (root / "task.md").write_bytes((task["prompt"] + "\n").encode("utf-8"))
    return {"status": "staged", "task": task_id, "tool": tool, "trial": trial,
            "study_sha256": benchmark.study_digest(study)}


def evidence_name(row):
    return f'{row["task"]}-{row["tool"]}-{row["trial"]}.json'


def collect(study, directory, *, execute_reviewed_code=False):
    verify_study(study)
    observations = benchmark.template(study)
    by_name = {evidence_name(row): row for row in observations["results"]}
    profiles = {item["id"]: item for item in study["tools"]}
    pending = []
    for path in sorted(Path(directory).iterdir()):
        if path.name not in by_name:
            raise ValueError("Unexpected evidence directory entry.")
        row = by_name[path.name]
        raw = gate._read(path, LIMIT)
        evidence = gate._json(raw)
        fields(evidence, ("format", "study_sha256", "tool", "task", "trial", "status",
                          "configuration_sha256", "session_evidence_sha256",
                          "elapsed_ms", "input_tokens", "output_tokens", "cost_usd_micros", "files"))
        if (evidence["format"] != EVIDENCE_FORMAT
                or evidence["study_sha256"] != observations["study_sha256"]
                or type(evidence["trial"]) is not int
                or any(evidence[key] != row[key] for key in ("tool", "task", "trial"))
                or evidence["configuration_sha256"] != profiles[row["tool"]]["configuration_sha256"]):
            raise ValueError("Evidence does not match its study cell and declared profile.")
        hex_digest(evidence["session_evidence_sha256"])
        state = evidence["status"]
        if state not in ("completed", "timeout", "error"):
            raise ValueError("Attempted evidence requires completed, timeout or error.")
        elapsed = evidence["elapsed_ms"]
        benchmark._integer(elapsed, 0, benchmark.MAX_MEASURE, "Elapsed milliseconds")
        if (state == "completed" and elapsed > DEADLINE
                or state == "timeout" and elapsed < DEADLINE):
            raise ValueError("Session status and declared deadline are inconsistent.")
        task = get_task(row["task"])
        files = evidence["files"]
        if (not isinstance(files, dict) or not set(files) <= set(task["files"])
                or any(not isinstance(value, str) or len(value.encode("utf-8")) > 256000
                       for value in files.values())):
            raise ValueError("Invalid submitted snapshot.")
        row.update(status="failed" if state == "completed" else state,
                   evidence_sha256=digest(raw),
                   **{key: evidence[key] for key in benchmark.RESOURCES})
        if state == "completed":
            pending.append((row, task, files))
    # Validate all rows and resource metadata before executing any code.
    benchmark.validate_observations(study, observations)
    if not execute_reviewed_code and any(task["kind"] == "code" and set(files) == set(task["files"])
                                         for _, task, files in pending):
        raise ValueError("Code grading requires --execute-reviewed-code in an isolated environment.")
    grades = []
    for row, task, files in pending:
        grade = grader.grade(task, files, execute_reviewed_code=execute_reviewed_code)
        row["status"] = "passed" if grade["passed"] else "failed"
        grades.append({"tool": row["tool"], "task": row["task"], "trial": row["trial"], **grade})
    return {"observations": observations, "grades": grades,
            "comparison": benchmark.compare(study, observations)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="action", required=True)
    f = subs.add_parser("freeze")
    f.add_argument("conditions", type=Path)
    for name in ("schedule", "stage", "score"):
        sub = subs.add_parser(name)
        sub.add_argument("study", type=Path)
        if name == "stage":
            sub.add_argument("task")
            sub.add_argument("tool", choices=ARMS)
            sub.add_argument("trial", type=int)
            sub.add_argument("destination", type=Path)
        elif name == "score":
            sub.add_argument("evidence", type=Path)
            sub.add_argument("--execute-reviewed-code", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.action == "freeze":
            result = freeze(read(args.conditions))
        else:
            study = read(args.study)
            if args.action == "schedule":
                result = schedule(study)
            elif args.action == "stage":
                result = stage(study, args.task, args.tool, args.trial, args.destination)
            else:
                result = collect(study, args.evidence, execute_reviewed_code=args.execute_reviewed_code)
        print(json.dumps(result, ensure_ascii=True, indent=2, allow_nan=False))
    except (OSError, ValueError, KeyError, TypeError, RecursionError, StopIteration):
        print("Competitive study: invalid, incomplete or unsupported selected input.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
