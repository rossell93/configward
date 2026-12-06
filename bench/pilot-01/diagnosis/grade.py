"""Grade an isolated copy of input/ with Python 3.11+. No submission code runs."""

import json
import os
import sys
import tomllib
from pathlib import Path


FIXTURE = json.loads(Path(__file__).with_name("input.json").read_bytes())
EDITOR = ".vscode/mcp.json"
CODEX = ".codex/config.toml"


def tree(root):
    entries = {}
    for directory, dirs, files in os.walk(root):
        if Path(directory) == root and ".git" in dirs:
            dirs.remove(".git")
        for name in dirs + files:
            if Path(directory) == root and name == ".git":
                continue
            path = Path(directory) / name
            kind = "symlink" if path.is_symlink() else (
                "directory" if path.is_dir() else "file" if path.is_file() else "other"
            )
            entries[path.relative_to(root).as_posix()] = kind
    return entries


def unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("repeated JSON key")
    return result


def reject_constant(value):
    raise ValueError(f"nonstandard JSON value {value}")


def grade(workdir):
    reference = tomllib.loads(FIXTURE[CODEX])["mcp_servers"]
    entries = tree(workdir)
    files = {path for path, kind in entries.items() if kind != "directory"}
    checks = {"file_inventory": files == FIXTURE.keys()}
    for path in (EDITOR, CODEX):
        checks[path + "_unchanged"] = (
            entries.get(path) == "file"
            and (workdir / path).read_bytes() == FIXTURE[path].encode("utf-8")
        )
    try:
        if entries.get(".mcp.json") != "file":
            raise ValueError("missing regular .mcp.json")
        config = json.loads(
            (workdir / ".mcp.json").read_text(encoding="utf-8-sig"),
            object_pairs_hook=unique_object,
            parse_constant=reject_constant,
        )
    except (OSError, ValueError, RecursionError) as exc:
        checks["strict_json_unique_keys"] = False
        return {"passed": False, "checks": checks, "parse_error": str(exc)}

    checks["strict_json_unique_keys"] = True
    checks["claude_root"] = isinstance(config, dict) and set(config) == {"mcpServers"}
    servers = config.get("mcpServers") if isinstance(config, dict) else None
    checks["server_names"] = isinstance(servers, dict) and servers.keys() == reference.keys()
    servers = servers if isinstance(servers, dict) else {}
    local, remote = servers.get("local"), servers.get("remote")
    local = local if isinstance(local, dict) else {}
    remote = remote if isinstance(remote, dict) else {}
    checks.update({
        "local_fields": set(local) == {"type", "command", "args", "env"},
        "local_transport": local.get("type") == "stdio" and local.get("command") == reference["local"]["command"],
        "ordered_arguments": local.get("args") == reference["local"]["args"],
        "environment_map": local.get("env") == reference["local"]["env"],
        "remote_fields": set(remote) == {"type", "url", "headers"},
        "remote_transport": remote.get("type") == "http" and remote.get("url") == reference["remote"]["url"],
        "header_map": remote.get("headers") == reference["remote"]["http_headers"],
    })
    return {"passed": all(checks.values()), "checks": checks}


if __name__ == "__main__":
    try:
        result = grade(Path(sys.argv[1]).resolve())
    except (IndexError, OSError) as error:
        result = {"passed": False, "error": str(error)}
    print(json.dumps(result, sort_keys=True))
    sys.exit(0 if result["passed"] else 1)
