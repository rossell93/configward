"""Verify the new migration against the unchanged first pilot fixture/grader."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / "bench" / "pilot-01" / "migration"


def main():
    files = json.loads((PILOT / "input.json").read_bytes())
    with tempfile.TemporaryDirectory(prefix="cw-migration-replay-") as temp:
        root = Path(temp).resolve()
        project, review = root / "project", root / "review"
        project.mkdir()
        review.mkdir()
        for name, value in files.items():
            path = project / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(value.encode("utf-8"))
        reference = project / "editor-template" / ".mcp.json"
        target = project / "editor-template" / ".codex" / "config.toml"
        output = review / "config.toml"
        original = reference.read_bytes(), target.read_bytes()
        def run(*args):
            result = subprocess.run([sys.executable, "-I", "-m", "configward_migrate",
                                     args[0], str(reference), str(target), str(output), *args[1:]],
                                    cwd=root, stdin=subprocess.DEVNULL, capture_output=True,
                                    timeout=60, check=True)
            return json.loads(result.stdout)

        preview = run("preview")
        assert preview["status"] == "ready-for-review"
        approval = preview["approval_sha256"]
        assert run("export", "--approve", approval)["status"] == "verified-copy"
        assert run("verify", "--approve", approval)["status"] == "verified-copy"
        assert (reference.read_bytes(), target.read_bytes()) == original
        # The grader expects a submitted in-place repair. Copy into a
        # separate synthetic submission only; the inputs remain unchanged.
        submission = root / "submission"
        shutil.copytree(project, submission)
        (submission / "editor-template" / ".codex" / "config.toml").write_bytes(output.read_bytes())
        proc = subprocess.run([sys.executable, "-I", "-S", str(PILOT / "grade.py"), str(submission)],
                              cwd=root, stdin=subprocess.DEVNULL, capture_output=True, timeout=60,
                              check=True)
        result = json.loads(proc.stdout)
        assert result["passed"] is True, result
        print(json.dumps({"frozen_grader_passed": True, "changes": preview["changes"],
                          "originals_preserved": True}, ensure_ascii=True))


if __name__ == "__main__":
    main()
