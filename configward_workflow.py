"""Deterministic development workflow plans with explicitly recorded evidence."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import stat
import sys

from configward import SECRET, _check_json_depth, _unique_json_object, _reject_json_constant, __version__


FORMAT = "configward-workflow-v1"
MAX_BYTES = 256_000
MAX_TASKS = 32
MAX_CRITERIA = 8
MAX_EVIDENCE_BYTES = 1200
ID = re.compile(r"[a-z][a-z0-9-]{0,47}")
# Keep the C0/DEL policy; multiline evidence permits only TAB, LF and CR.
_SINGLE_LINE_CONTROLS = re.compile(r"[\x00-\x1f\x7f]")
_MULTILINE_CONTROLS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
PHASES = {
    "test-first": ("plan", "test-red", "implement", "test-green", "review", "verify"),
    "standard": ("plan", "implement", "check", "review", "verify"),
}
GUIDANCE = {
    "plan": "Review scope, affected files, acceptance criteria and planned checks.",
    "test-red": "Record an observed test failure demonstrating the missing behavior; do not treat unrelated failures as evidence.",
    "implement": "Record the focused implementation or change and its revision or diff reference.",
    "test-green": "Record the observed outcome of the relevant tests after implementation.",
    "check": "Record the observed outcome of the applicable validation, build or documentation checks.",
    "review": "Record the actual review performed, including disposition of unresolved findings.",
    "verify": "Review the final revision against acceptance criteria and actual check results; reopen if changes invalidate evidence.",
}
NOTICE = ("Completion means required evidence entries are recorded in dependency order. "
          "Evidence is user-attested, not independently verified. No tests, reviews, or commands were executed.")


class WorkflowError(ValueError):
    """Expected workflow validation error; messages omit source values."""


def _text(value, maximum, label, *, multiline=False):
    if not isinstance(value, str) or not value.strip():
        raise WorkflowError(label + " must be nonempty text.")
    try:
        size = len(value.encode("utf-8"))
    except UnicodeError:
        raise WorkflowError(label + " must be valid UTF-8.") from None
    if size > maximum:
        raise WorkflowError(label + " exceeds its UTF-8 byte limit.")
    controls = _MULTILINE_CONTROLS if multiline else _SINGLE_LINE_CONTROLS
    if controls.search(value):
        raise WorkflowError(label + " contains unsupported control characters.")
    if SECRET.search(value):
        raise WorkflowError("Possible credential pattern rejected; do not include credentials.")
    return value


def _id(value):
    if not isinstance(value, str) or not ID.fullmatch(value) or SECRET.search(value):
        raise WorkflowError("Task IDs must use 1–48 lowercase ASCII letters, digits or hyphens, beginning with a letter.")
    return value


def _fields(value, expected, label):
    if not isinstance(value, dict) or set(value) != set(expected):
        raise WorkflowError(label + " has missing, unexpected or invalid fields.")


def _encode(value, *, canonical=False):
    if canonical:
        return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return json.dumps(value, ensure_ascii=True, indent=2, allow_nan=False) + "\n"


def _definition_digest(plan):
    definition = {key: plan[key] for key in ("format", "title", "tasks")}
    return hashlib.sha256(_encode(definition, canonical=True).encode("ascii")).hexdigest()


def validate(plan):
    """Validate the plan and replay its evidence log; return derived task progress."""
    _fields(plan, ("format", "title", "tasks", "events"), "Workflow")
    if plan["format"] != FORMAT:
        raise WorkflowError("Unsupported workflow format.")
    _text(plan["title"], 240, "Workflow title")
    if not isinstance(plan["tasks"], list) or not 1 <= len(plan["tasks"]) <= MAX_TASKS:
        raise WorkflowError("A workflow requires 1–32 tasks.")
    if not isinstance(plan["events"], list) or len(plan["events"]) > MAX_TASKS * 6:
        raise WorkflowError("Invalid evidence log or event limit exceeded.")
    tasks = {}
    for task in plan["tasks"]:
        _fields(task, ("id", "title", "profile", "depends_on", "acceptance"), "Task")
        task_id = _id(task["id"])
        if task_id in tasks:
            raise WorkflowError("Repeated task ID.")
        _text(task["title"], 240, "Task title")
        profile = task["profile"]
        if not isinstance(profile, str) or profile not in PHASES:
            raise WorkflowError("Unknown workflow profile.")
        deps = task["depends_on"]
        if not isinstance(deps, list) or len(deps) > MAX_TASKS:
            raise WorkflowError("Task dependencies must be a bounded list.")
        for dep in deps:
            _id(dep)
        if len(set(deps)) != len(deps) or task_id in deps:
            raise WorkflowError("Repeated or self-referential dependency.")
        criteria = task["acceptance"]
        if not isinstance(criteria, list) or not 1 <= len(criteria) <= MAX_CRITERIA:
            raise WorkflowError("Each task requires 1–8 acceptance criteria.")
        for criterion in criteria:
            _text(criterion, 600, "Acceptance criterion")
        tasks[task_id] = task

    for task in tasks.values():
        if any(dep not in tasks for dep in task["depends_on"]):
            raise WorkflowError("Task refers to an unknown dependency.")

    active, visited = set(), set()

    def visit(task_id):
        if task_id in active:
            raise WorkflowError("Cyclic task dependencies.")
        if task_id in visited:
            return
        active.add(task_id)
        for dep in tasks[task_id]["depends_on"]:
            visit(dep)
        active.remove(task_id)
        visited.add(task_id)

    for task_id in tasks:
        visit(task_id)

    digest = _definition_digest(plan)
    progress = dict.fromkeys(tasks, 0)
    for event in plan["events"]:
        _fields(event, ("task", "phase", "evidence", "definition_sha256"), "Evidence event")
        task_id = _id(event["task"])
        if task_id not in tasks:
            raise WorkflowError("Evidence refers to an unknown task.")
        if event["definition_sha256"] != digest:
            raise WorkflowError("Evidence does not match the current plan definition; review and restart the affected workflow.")
        _text(event["evidence"], MAX_EVIDENCE_BYTES, "Evidence", multiline=True)
        task = tasks[task_id]
        phases = PHASES[task["profile"]]
        step = progress[task_id]
        if step >= len(phases) or event["phase"] != phases[step]:
            raise WorkflowError("Evidence is out of phase order or the task is already complete.")
        if any(progress[dep] != len(PHASES[tasks[dep]["profile"]]) for dep in task["depends_on"]):
            raise WorkflowError("Evidence recorded before required dependencies were complete.")
        progress[task_id] += 1
    if len(_encode(plan).encode("ascii")) > MAX_BYTES:
        raise WorkflowError("Serialized workflow exceeds its size limit.")
    return tasks, progress


def new_plan(title, *, task_id="task-1", profile="test-first", acceptance):
    plan = {
        "format": FORMAT,
        "title": title,
        "tasks": [{"id": task_id, "title": title, "profile": profile,
                   "depends_on": [], "acceptance": acceptance}],
        "events": [],
    }
    validate(plan)
    return plan


def read_plan(path):
    path = Path(path)
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    ):
        raise WorkflowError("Expected a regular, nonlinked workflow file.")
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise WorkflowError("Workflow exceeds its input size limit.")
    try:
        content = raw.decode("utf-8-sig")
        _check_json_depth(content)
        plan = json.loads(content, object_pairs_hook=_unique_json_object,
                          parse_constant=_reject_json_constant)
    except (ValueError, RecursionError):
        raise WorkflowError("Invalid, ambiguous or excessively nested workflow JSON.") from None
    validate(plan)
    return plan


def status(plan):
    tasks, progress = validate(plan)
    rows = []
    for task_id, task in tasks.items():
        phases = PHASES[task["profile"]]
        completed = progress[task_id]
        blocked_by = [dep for dep in task["depends_on"]
                      if progress[dep] != len(PHASES[tasks[dep]["profile"]])]
        next_phase = phases[completed] if completed < len(phases) else None
        state = "recorded-complete" if next_phase is None else "blocked" if blocked_by else "ready"
        rows.append({
            "task": task_id, "profile": task["profile"], "state": state,
            "recorded_phases": list(phases[:completed]),
            "next_phase": next_phase, "blocked_by": blocked_by,
            "next_guidance": GUIDANCE[next_phase] if next_phase is not None else None,
        })
    return {
        "version": __version__, "format": FORMAT,
        "recorded_complete": all(row["state"] == "recorded-complete" for row in rows),
        "summary": {
            "tasks": len(rows),
            "recorded_complete": sum(row["state"] == "recorded-complete" for row in rows),
            "ready": sum(row["state"] == "ready" for row in rows),
            "blocked": sum(row["state"] == "blocked" for row in rows),
            "recorded_phases": sum(progress.values()),
            "required_phases": sum(len(PHASES[task["profile"]]) for task in tasks.values()),
        },
        "tasks": rows, "notice": NOTICE,
    }


def record(plan, task_id, phase, evidence):
    """Return a new document with one recorded phase, never modify the input."""
    validate(plan)
    _id(task_id)
    _text(evidence, MAX_EVIDENCE_BYTES, "Evidence", multiline=True)
    revised = {**plan, "events": [*plan["events"], {
        "task": task_id, "phase": phase, "evidence": evidence,
        "definition_sha256": _definition_digest(plan),
    }]}
    validate(revised)
    return revised


def reopen(plan, task_id):
    """Discard recorded phases for a task and all transitive dependents in a new document."""
    tasks, _progress = validate(plan)
    _id(task_id)
    if task_id not in tasks:
        raise WorkflowError("Unknown task.")
    affected = {task_id}
    while True:
        expanded = affected | {key for key, task in tasks.items()
                               if affected.intersection(task["depends_on"])}
        if expanded == affected:
            break
        affected = expanded
    revised = {**plan, "events": [event for event in plan["events"]
                                  if event["task"] not in affected]}
    validate(revised)
    return revised


def _read_evidence(stream):
    binary = getattr(stream, "buffer", None)
    if binary is not None:
        raw = binary.read(MAX_EVIDENCE_BYTES + 1)
        if len(raw) > MAX_EVIDENCE_BYTES:
            raise WorkflowError("Evidence exceeds its UTF-8 byte limit.")
        try:
            return raw.decode("utf-8")
        except UnicodeError:
            raise WorkflowError("Evidence must be valid UTF-8.") from None
    return stream.read(MAX_EVIDENCE_BYTES + 1)


def _write_json(value):
    output = _encode(value)
    binary = getattr(sys.stdout, "buffer", None)
    if binary is None:
        sys.stdout.write(output)
    else:
        binary.write(output.encode("ascii"))


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init", help="Emit a new single-task plan as JSON")
    init.add_argument("--title", required=True)
    init.add_argument("--task-id", default="task-1")
    init.add_argument("--profile", choices=tuple(PHASES), default="test-first")
    init.add_argument("--accept", action="append", required=True, help="Repeat for each acceptance criterion")
    inspect = commands.add_parser("status", help="Validate plan and show next available phases")
    inspect.add_argument("plan")
    inspect.add_argument("--json", action="store_true")
    inspect.add_argument("--require-complete", action="store_true",
                         help="Fail unless all required evidence has been recorded (not independent verification)")
    advance = commands.add_parser("record", help="Emit a revised plan with one explicitly attested phase")
    advance.add_argument("plan")
    advance.add_argument("task")
    advance.add_argument("phase", choices=tuple(GUIDANCE))
    advance.add_argument("--stdin", action="store_true", required=True, help="Read explicit evidence from stdin")
    reset = commands.add_parser("reopen", help="Emit a revised plan without evidence for the selected task and its dependents")
    reset.add_argument("plan")
    reset.add_argument("task")
    reset.add_argument("--discard-evidence", action="store_true", required=True,
                       help="Explicitly request the revised evidence log")
    args = parser.parse_args(argv)
    try:
        if args.command == "init":
            _write_json(new_plan(args.title, task_id=args.task_id, profile=args.profile, acceptance=args.accept))
            return 0
        plan = read_plan(args.plan)
        if args.command == "record":
            _write_json(record(plan, args.task, args.phase, _read_evidence(sys.stdin)))
            return 0
        if args.command == "reopen":
            _write_json(reopen(plan, args.task))
            return 0
        report = status(plan)
        if args.json:
            _write_json(report)
        else:
            for task in report["tasks"]:
                print(task["task"] + "  " + task["state"])
                if task["blocked_by"]:
                    print("  Waiting for recorded evidence: " + ", ".join(task["blocked_by"]))
                elif task["next_phase"]:
                    print("  Next: " + task["next_phase"])
                    print("  " + task["next_guidance"])
            summary = report["summary"]
            print(str(summary["recorded_phases"]) + "/" + str(summary["required_phases"]) + " phases recorded.")
            print(report["notice"])
        return int(bool(args.require_complete and not report["recorded_complete"]))
    except WorkflowError as exc:
        print("Workflow: " + str(exc), file=sys.stderr)
        return 2
    except (OSError, UnicodeError, RecursionError, TypeError):
        print("Workflow: could not read or process the plan.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
