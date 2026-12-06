"""Release smoke test for the installed ConfigWard distribution.

Run with a clean interpreter/environment containing the installed wheel and
the optional skills dependency. All commands are fixed and use synthetic data.
"""
import argparse
import importlib.metadata
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import tomllib


TOOLS = ("scan", "doctor", "convert", "compare", "migrate", "risk", "skills", "optimize",
         "memory", "workflow", "agents", "orchestrate", "assist", "dashboard", "benchmark")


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

        def command(name, *args, data=None):
            exe = shutil.which(name)
            assert exe, "Missing installed entry point: " + name
            result = subprocess.run([exe, *map(str, args)], input=data, capture_output=True,
                                    cwd=root, env=env, timeout=30, check=False)
            if result.returncode:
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
