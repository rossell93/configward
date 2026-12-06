"""Prepare, time and grade a single hosted pilot assignment on Linux."""

import argparse
import json
import os
from pathlib import Path
import shutil
import stat
import sys
import tempfile
import time

from cw import LIMIT, capture, normalize, read_regular


HERE = Path(__file__).resolve().parent
DEADLINE_NS = 240 * 10**9
POLL_SECONDS = 0.025
TREE_LIMIT = 1024 * 1024


def materialize(files, directory):
    directory.mkdir()
    for name, content in files.items():
        path = Path(name)
        if not path.parts or path.is_absolute() or ".." in path.parts or str(path) != name:
            raise ValueError("Invalid relative path in file mapping.")
        target = directory / path
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as out:
            out.write(content.encode("utf-8"))


def fail_walk(error):
    raise error


def snapshot(directory):
    if not stat.S_ISDIR(directory.lstat().st_mode):
        raise ValueError("Project root must be a directory.")
    files = {}
    total = entries = 0
    for base, dirs, names, fd in os.fwalk(directory, onerror=fail_walk):
        entries += len(dirs) + len(names)
        if entries > 64:
            raise ValueError("Project exceeded the 64-entry limit.")
        for subdir in dirs:
            if not stat.S_ISDIR(os.stat(subdir, dir_fd=fd, follow_symlinks=False).st_mode):
                raise ValueError("Project contains a linked directory.")
        for name in names:
            data = read_regular(name, LIMIT, dir_fd=fd)
            total += len(data)
            if total > TREE_LIMIT or b"\x00" in data:
                raise ValueError("Project exceeded the size limit or contains binary data.")
            key = str((Path(base) / name).relative_to(directory))
            files[key] = data.decode("utf-8")
    return files


def prepare(args):
    root = args.root
    if not root.is_absolute() or root.resolve() != root:
        raise ValueError("Use an absolute workspace path without symlinks.")
    if args.out.resolve().is_relative_to(root) or os.path.lexists(args.out):
        raise ValueError("Use a new evidence file outside the trial workspace.")
    if not args.python.is_absolute() or not os.access(args.python, os.X_OK):
        raise ValueError("Use an absolute path to the pinned executable Python.")
    task_dir = HERE / args.task
    if not (task_dir / "grade.py").is_file():
        raise ValueError("Missing task evaluator.")
    root.mkdir(exist_ok=True)
    if any(root.iterdir()):
        raise ValueError("Trial workspace must be empty.")
    files = json.loads((task_dir / "input.json").read_bytes())
    materialize(files, root / "project")
    parts = (HERE / "shared.md", HERE / "profiles" / f"{args.arm}.md", task_dir / "task.md")
    (root / "assignment.md").write_bytes(b"\n".join(path.read_bytes() for path in parts))
    if args.arm == "configward":
        shutil.copyfile(HERE / "cw.py", root / "cw.py")
        (root / "interpreter.txt").write_text(str(args.python) + "\n", encoding="utf-8")


def marked(path):
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        return False
    if not stat.S_ISREG(mode):
        raise ValueError(f"{path.name} must be a regular marker file.")
    return True


def wait_for_submission(root, evidence):
    start = evidence["start_monotonic_ns"]
    deadline = start + DEADLINE_NS
    while True:
        if evidence["first_action_monotonic_ns"] is None and marked(root / "STARTED"):
            first = time.monotonic_ns()
            if first < deadline:
                evidence["first_action_monotonic_ns"] = first
                evidence["first_action_ms"] = (first - start) // 10**6
        submitted = marked(root / "SUBMITTED")
        end = time.monotonic_ns()
        if end >= deadline:
            return deadline, False
        if submitted:
            return end, True
        time.sleep(min(POLL_SECONDS, (deadline - end) / 10**9))


def call_log(root):
    try:
        data = read_regular(root / "calls.jsonl", 4 * TREE_LIMIT)
    except FileNotFoundError:
        return []
    rows = [json.loads(line) for line in data.decode("utf-8").splitlines()]
    for row in rows:
        if (not isinstance(row, dict) or
                row.keys() != {"argv", "returncode", "stdout", "stderr", "error"}):
            raise ValueError("Invalid CLI call record.")
    return rows


def grade(task, files):
    with tempfile.TemporaryDirectory(prefix="cw-pilot-grade-") as temp:
        project = Path(temp) / "project"
        materialize(files, project)
        proc = capture([sys.executable, "-I", str(HERE / task / "grade.py"), str(project)], temp)
        clean = lambda s: s.replace(temp, "<snapshot>").replace(str(HERE), "<study>")
        if proc["error"]:
            raise ValueError(clean(proc["error"]))
        stderr = clean(proc["stderr"])
        try:
            result = json.loads(clean(proc["stdout"]))
        except ValueError as exc:
            raise ValueError(f"Evaluator returned invalid JSON; stderr={stderr}") from exc
        if not isinstance(result, dict) or type(result.get("passed")) is not bool:
            raise ValueError("Evaluator must return an object with a passed boolean.")
        code = proc["returncode"]
        if code != (0 if result["passed"] else 1):
            raise ValueError(f"Evaluator exit {code} disagrees with its JSON result.")
        return dict(returncode=code, result=result, stderr=stderr)


def run(args):
    prepare(args)
    evidence = dict(arm=args.arm, task=args.task, repeat=args.repeat, files=None, calls=[],
                    grader=None, error=None, first_action_ms=None, first_action_monotonic_ns=None)
    evidence["start_monotonic_ns"] = time.monotonic_ns()
    print("READY", flush=True)
    end = None
    try:
        end, submitted = wait_for_submission(args.root, evidence)
        if submitted:
            evidence["files"] = snapshot(args.root / "project")
        evidence["calls"] = call_log(args.root)
        if submitted:
            evidence["grader"] = grade(args.task, evidence["files"])
            if bool(evidence["calls"]) != (args.arm == "configward"):
                raise ValueError("CLI call evidence differs from the assigned treatment.")
            if any(row["error"] for row in evidence["calls"]):
                raise ValueError("A CLI invocation exceeded its limits or failed to start.")
            status = "passed" if evidence["grader"]["result"]["passed"] else "failed"
        else:
            status = "timeout"
    except (OSError, ValueError, RecursionError) as exc:
        status = "error"
        evidence["error"] = normalize(str(exc), args.root, args.python)
    if end is None:
        end = min(time.monotonic_ns(), evidence["start_monotonic_ns"] + DEADLINE_NS)
    evidence.update(status=status, end_monotonic_ns=end,
                    elapsed_ms=(end - evidence["start_monotonic_ns"]) // 10**6)
    with args.out.open("x", encoding="utf-8", newline="\n") as out:
        json.dump(evidence, out, ensure_ascii=True, sort_keys=True, indent=2, allow_nan=False)
        out.write("\n")
    print(status, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arm", choices=("baseline", "configward"))
    parser.add_argument("task", choices=("diagnosis", "migration"))
    parser.add_argument("repeat", type=int, choices=range(1, 6))
    for option in ("--root", "--python", "--out"):
        parser.add_argument(option, required=True, type=Path)
    args = parser.parse_args()
    try:
        run(args)
    except (OSError, ValueError) as exc:
        parser.exit(2, f"Trial setup or evidence write failed: {exc}\n")


if __name__ == "__main__":
    main()
