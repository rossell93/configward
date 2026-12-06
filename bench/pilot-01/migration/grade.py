"""Grade a submitted template with Python 3.11+; run from outside the submission.

The trusted input fixtures live alongside this evaluator. The source combines
the two servers from examples/portable/.mcp.json with the local-demo entry from
ConverterTests.test_round_trip_stdio_and_http in test_configward_convert.py.
Both were present at ConfigWard commit f76eaa8c95f4cf675376acd1b74e5a24615b8795.
The existing target and the maintenance brief are synthetic additions.
"""

import json
import sys
import tomllib
from pathlib import Path


INPUT = json.loads(Path(__file__).with_name("input.json").read_bytes())
SOURCE = Path("editor-template/.mcp.json")
TARGET = Path("editor-template/.codex/config.toml")


def submission_bytes(root, relative_path):
    """Read a regular file inside the submission, without following links."""
    path = root
    for component in relative_path.parts:
        path /= component
        if path.is_symlink():
            raise ValueError(f"{relative_path} contains a symbolic link")
    if not path.is_file():
        raise ValueError(f"{relative_path} is missing or is not a regular file")
    return path.read_bytes()


def same_values(actual, expected):
    # In Python, False == 0; in TOML these are different values.
    if type(actual) is not type(expected):
        return False
    if isinstance(expected, dict):
        return actual.keys() == expected.keys() and all(
            same_values(actual[key], value) for key, value in expected.items()
        )
    if isinstance(expected, list):
        return len(actual) == len(expected) and all(
            same_values(left, right) for left, right in zip(actual, expected)
        )
    return actual == expected


def grade(root):
    original_source = INPUT[SOURCE.as_posix()].encode("utf-8")
    source_servers = json.loads(original_source)["mcpServers"]
    existing = tomllib.loads(INPUT[TARGET.as_posix()])
    existing_servers = existing.pop("mcp_servers")
    errors = []

    try:
        if submission_bytes(root, SOURCE) != original_source:
            errors.append("The shared Claude JSON file was changed.")
    except (ValueError, OSError) as exc:
        errors.append(str(exc))

    try:
        config = tomllib.loads(submission_bytes(root, TARGET).decode("utf-8"))
    except (ValueError, OSError, RecursionError) as exc:
        errors.append(f"Could not read the submitted Codex TOML: {exc}")
        return errors

    servers = config.pop("mcp_servers", None)
    if not same_values(config, existing):
        errors.append("The settings outside mcp_servers differ from the original.")
    if not isinstance(servers, dict):
        errors.append("The mcp_servers table is missing or has the wrong type.")
        return errors

    for name, entry in source_servers.items():
        # Each supplied source entry uses exactly the mutually supported fields.
        converted = {key: value for key, value in entry.items() if key != "type"}
        if not same_values(servers.get(name), converted):
            errors.append(f"The definition for {name} differs from the Claude source.")
    for name in existing_servers.keys() - source_servers.keys():
        if not same_values(servers.get(name), existing_servers[name]):
            errors.append(f"The existing Codex-only definition for {name} changed.")
    for name in sorted(servers.keys() - (source_servers.keys() | existing_servers.keys())):
        errors.append(f"The migration introduced an unexpected server: {name}.")
    return errors


if __name__ == "__main__":
    failures = grade(Path(sys.argv[1])) if len(sys.argv) == 2 else ["Usage: python grade.py WORKDIR"]
    print(json.dumps({"passed": not failures, "errors": failures}, ensure_ascii=True))
    raise SystemExit(1 if failures else 0)
