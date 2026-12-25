"""Release smoke test for the installed ConfigWard distribution.

Run with a clean interpreter/environment containing the installed wheel and
the optional skills dependency. All commands are fixed and use synthetic data.
"""
import argparse
import importlib.metadata
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tomllib


TOOLS = ("scan", "doctor", "convert", "compare", "migrate", "risk", "skills", "optimize",
         "memory", "workflow", "agents", "orchestrate", "assist", "dashboard", "benchmark")


def coverage_smoke(run, root):
    """Distinguish a complete review, an omitted scope, and syntax findings."""
    valid = root / "valid"
    empty = root / "empty"
    invalid = root / "invalid"
    omitted = root / "omitted"
    for folder in (valid, empty, invalid, omitted):
        folder.mkdir(parents=True)
    (valid / ".mcp.json").write_bytes(b'{"mcpServers":{"demo":{"command":"demo-server"}}}')
    (invalid / ".mcp.json").write_bytes(b"{")
    (omitted / "AGENTS.md").write_bytes(b"Synthetic instructions.")
    (omitted / "mcp.json").mkdir()

    def scan(folder, code, *flags):
        return json.loads(run(folder, "--json", *flags, expected_code=code))

    legacy = scan(empty, 0, "--strict")
    assert set(legacy) == {"version", "files_checked", "findings"} and legacy["files_checked"] == 0
    complete = scan(valid, 0, "--require-coverage", "--strict")
    assert complete["coverage_complete"] is True and complete["findings"] == []
    assert complete["coverage"] == {"files_checked": 1, "files_read": 1}
    assert complete["incomplete"] == []
    incomplete = scan(empty, 2, "--require-coverage")
    assert incomplete["coverage_complete"] is False
    assert incomplete["coverage"] == {"files_checked": 0, "files_read": 0}
    assert incomplete["incomplete"] == [{"path": ".", "reason": "no_supported_files"}]
    skipped = scan(omitted, 2, "--require-coverage")
    assert skipped["coverage_complete"] is False and skipped["findings"] == []
    assert skipped["coverage"] == {"files_checked": 1, "files_read": 1}
    assert skipped["incomplete"] == [{"path": "mcp.json", "reason": "linked_or_nonregular_file"}]
    syntax = scan(invalid, 1, "--require-coverage")
    assert syntax["coverage_complete"] is True and syntax["coverage"] == {"files_checked": 1, "files_read": 1}
    assert [finding["code"] for finding in syntax["findings"]] == ["SYNTAX"]
    print("Installed scanner coverage: 5/5 synthetic cases passed.")


def verify_local_wheel(version, root, env, command):
    """If the build's wheel is present, exercise the reviewed offline installer."""
    source = Path(__file__).resolve().parents[1]
    wheel = source / "dist" / f"rossellforge_configward-{version}-py3-none-any.whl"
    if not wheel.is_file():
        print("Local build wheel not present; separate installer smoke not run.")
        return
    digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
    dest = root / "verified-wheel"
    args = [sys.executable, "-I", str(source / "scripts" / "install.py"),
            "--dest", str(dest), "--wheel", str(wheel), "--sha256", digest, "--verify-source"]
    subprocess.run([*args, "--dry-run"], cwd=root, env=env, timeout=120, check=True)
    assert not dest.exists(), "Dry run created the environment."
    subprocess.run(args, cwd=root, env=env, timeout=120, check=True)
    launcher = dest / ("Scripts/configward.exe" if os.name == "nt" else "bin/configward")
    assert command(str(launcher), "--version").strip() == version
    coverage_smoke(lambda *a, **kw: command(str(launcher), *a, **kw), root / "fresh-coverage")
    print(f"Reviewed wheel installed in a fresh environment: SHA256 {digest}")


def verify(version):
    dist = importlib.metadata.distribution("rossellforge-configward")
    assert dist.version == version, (dist.version, version)
    expected = {"configward", *("configward-" + name for name in TOOLS if name != "scan")}
    actual = {ep.name for ep in dist.entry_points if ep.group == "console_scripts"}
    assert actual == expected, (actual, expected)
    with tempfile.TemporaryDirectory(prefix="configward-installed-") as directory:
        root = Path(directory)
        home = root / "home"
        home.mkdir()
        project = root / "project"
        project.mkdir()
        skill = project / "skills" / "demo"
        skill.mkdir(parents=True)
        skill.joinpath("SKILL.md").write_bytes(
            b"---\nname: demo\ndescription: Synthetic fixture.\n---\nReview the example.\n"
        )
        project.joinpath("AGENTS.md").write_bytes(b"Run the relevant checks.\n")
        config = project / ".mcp.json"
        config.write_bytes(b'{"mcpServers":{"demo":{"command":"demo-server","args":[]}}}')
        env = os.environ.copy()
        env.pop("PYTHONPATH", None)
        env.update(HOME=str(home), USERPROFILE=str(home), PYTHONUTF8="1")

        def command(name, *args, data=None, expected_code=0):
            exe = shutil.which(name)
            assert exe, "Missing installed entry point: " + name
            result = subprocess.run([exe, *map(str, args)], input=data, capture_output=True,
                                    cwd=root, env=env, timeout=30, check=False)
            if result.returncode != expected_code:
                raise RuntimeError(f"Synthetic smoke failed: {name} ({result.returncode}): "
                                   + result.stderr.decode("utf-8", errors="replace")[:2000])
            return result.stdout.decode("utf-8")

        def tool(name, *args, data=None):
            return command("configward", "--tool", name, *args, data=data)

        def report(name, *args, data=None):
            return json.loads(tool(name, *args, data=data))

        assert command("configward", "--version").strip() == version
        assert all(name in command("configward", "--tools") for name in TOOLS)
        for name in sorted(expected):
            command(name, "--help")
        scanner = report("scan", project, "--strict", "--json")
        assert scanner["files_checked"] == 3 and not scanner["findings"]
        assert scanner == json.loads(command("configward", project, "--strict", "--json"))
        coverage_smoke(lambda *a, **kw: command("configward", *a, **kw), root / "coverage")
        verify_local_wheel(version, root, env, command)
        assert not report("doctor", project, "--json")["diagnostics"]
        converted = tomllib.loads(tool("convert", "--from", "claude", "--to", "codex", config))
        assert converted["mcp_servers"]["demo"]["command"] == "demo-server"
        target = root / "comparison.toml"
        target.write_bytes(tool("convert", "--from", "claude", "--to", "codex", config).encode("utf-8"))
        compared = report("compare", "--from", "claude", "--to", "codex", config, target)
        assert compared["status"] == "match" and compared["summary"]["matching"] == 1
        assert compared == json.loads(command("configward-compare", "--from", "claude", "--to", "codex", config, target))
        review = root / "review"
        review.mkdir()
        candidate = review / target.name
        target.write_bytes(b'[mcp_servers.demo]\ncommand = "old-demo"\n')
        preview = report("migrate", "preview", config, target, candidate)
        digest = preview["approval_sha256"]
        assert preview["status"] == "ready-for-review" and not candidate.exists()
        assert report("migrate", "export", config, target, candidate, "--approve", digest)["status"] == "verified-copy"
        assert json.loads(command("configward-migrate", "verify", config, target, candidate, "--approve", digest))["status"] == "verified-copy"
        assert tomllib.loads(candidate.read_text(encoding="utf-8"))["mcp_servers"]["demo"]["command"] == "demo-server"
        assert not report("risk", project, "--fail-on", "medium", "--json")["findings"]
        request = root / "assist.json"
        request.write_text(json.dumps({"format": "configward-assist-request-v1", "goal": "review",
                                       "file": str(config.resolve()), "checks": "both"}), encoding="utf-8")
        assisted = report("assist", request)
        assert assisted["status"] == "clear-within-scope" and assisted["tools"] == ["doctor", "risk"]
        assert assisted == json.loads(command("configward-assist", request))
        skill_report = report("skills", project, "--strict", "--json")
        assert skill_report["skills_checked"] == 1 and skill_report["coverage_complete"]
        assert report("optimize", project, "--strict", "--json")["summary"]["files_reviewed"] == 2

        added = report("memory", "--project", project, "add", "--kind", "decision",
                       "--title", "Test decision", "--stdin", data=b"Use synthetic tests.")
        memory = report("memory", "--project", project, "context", "--budget", "12000")
        assert memory["included"] == 1 and memory["records"][0]["id"] == added["id"]
        plan = root / "workflow.json"
        plan.write_bytes(tool("workflow", "init", "--title", "Synthetic task",
                              "--accept", "Review the example.").encode("utf-8"))
        progress = report("workflow", "status", plan, "--json")
        assert progress["summary"]["ready"] == 1
        assignments = report("agents", "schedule", plan)
        assert assignments["proposals"][0]["role"] == "planner"
        summary = report("dashboard", project, "--skills", "--workflow", plan, "--strict", "--json")
        assert not summary["review_incomplete"] and not summary["has_findings"]
        assert "<title>ConfigWard Dashboard</title>" in tool("dashboard", project)
        result = report("benchmark", "run", "--require-exact")
        assert result["overall"]["exact_matches"] == result["overall"]["cases"] == 52
        # The explicit memory command writes outside the project. Analysis and
        # planning commands must leave the fixture tree unchanged.
        assert sorted(p.relative_to(project).as_posix() for p in project.rglob("*") if p.is_file()) == [
            ".mcp.json", "AGENTS.md", "skills/demo/SKILL.md"
        ]
    print(f"Installed ConfigWard {version}: all 15 tools passed synthetic smoke tests.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", required=True, help="Expected distribution version")
    verify(parser.parse_args().version)
