"""Exercise the installed v3 gate against an already generated JUnit report."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify(report, revision):
    # The caller selects an existing trusted CI report. This helper never runs tests.
    report = report.absolute()
    require(not report.is_symlink() and report.is_file() and
            report.stat().st_size <= 1_000_000,
            "Expected a bounded regular JUnit report")
    report_digest = digest(report)
    with tempfile.TemporaryDirectory(prefix="configward-input-gate-") as directory:
        root = Path(directory)
        policy = root / "policy.json"
        config = root / "synthetic-config.json"
        evidence = root / "evidence.json"
        original = b'{"mcpServers":{"fixture":{"command":"fixture-one"}}}\n'
        changed = b'{"mcpServers":{"fixture":{"command":"fixture-two"}}}\n'
        policy.write_text(json.dumps({
            "format": "configward-quality-policy-v3",
            "require_workflow_complete": False,
            "required_inputs": ["mcp-config"],
            "checks": [{"id": "unit", "min_passed": 15, "max_skipped": 0,
                        "required_passed_cases": []}],
        }), encoding="utf-8")
        config.write_bytes(original)

        def gate(command, expected=0, selected=True):
            argv = [sys.executable, "-I", "-m", "configward_quality_gate",
                    command, str(policy)]
            if command == "check":
                argv.append(str(evidence))
            argv += ["--revision", revision, "--report", f"unit={report}"]
            if selected:
                argv += ["--input", f"mcp-config={config}"]
            result = subprocess.run(argv, cwd=root, capture_output=True,
                                    text=True, timeout=30, check=False)
            require(result.returncode == expected,
                    f"{command}: expected exit {expected}, got {result.returncode}")
            return json.loads(result.stdout)

        manifest = gate("seal")
        require(manifest["format"] == "configward-quality-evidence-v2",
                "Expected an input-bound evidence manifest")
        require(manifest["inputs"] == [
            {"id": "mcp-config", "sha256": hashlib.sha256(original).hexdigest()}
        ], "Manifest did not bind selected config bytes")
        evidence.write_text(json.dumps(manifest), encoding="utf-8")
        evidence_digest, policy_digest = digest(evidence), digest(policy)

        passed = gate("check")
        require(passed["status"] == "passed" and
                passed["checks"][0]["counts"]["passed"] >= 15,
                "Unchanged selected input did not pass")

        def blocked(reason, selected=True):
            result = gate("check", expected=1, selected=selected)
            require(result["status"] == "blocked" and result["reasons"] == [reason]
                    and len(result["checks"]) == 1
                    and result["checks"][0]["status"] == "blocked"
                    and result["checks"][0]["counts"] is None,
                    f"Expected fail-closed input binding: {reason}")

        config.write_bytes(changed)
        blocked("input-digest-mismatch")
        blocked("input-missing", selected=False)
        config.write_bytes(original)
        require(gate("check") == passed, "Restored input did not restore original report")
        require(digest(report) == report_digest and digest(evidence) == evidence_digest
                and digest(policy) == policy_digest and config.read_bytes() == original,
                "The original report, evidence, policy or restored input changed")

        return {
            "status": "passed",
            "junit_passed": passed["checks"][0]["counts"]["passed"],
            "changed_input_exit": 1,
            "missing_input_exit": 1,
            "restored_input_exit": 0,
            "report_and_evidence_unchanged": True,
            "scope": "Explicit input digest consistency; not proof tests used the config.",
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--revision", required=True)
    args = parser.parse_args()
    print(json.dumps(verify(args.report, args.revision), indent=2))


if __name__ == "__main__":
    main()
