"""ConfigWard: local, read-only checks for AI agent configuration files."""
import argparse
import json
import os
import re
import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path

__version__ = "0.2.0"
MARKDOWN = {"AGENTS.md", "CLAUDE.md", "GEMINI.md", "SKILL.md"}
JSON_CONFIG = {".mcp.json", "mcp.json", "mcp_config.json", "mcp-config.json", "claude_desktop_config.json"}
SKIP = {".git", "node_modules", ".venv", "venv", "__pycache__", "build", "dist"}
LIMIT = 1_000_000
SECRET = re.compile(r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----|\b(?:ghp_|github_pat_|sk-ant-|sk-proj-)[A-Za-z0-9_-]{20,}")


@dataclass(frozen=True)
class Finding:
    path: str
    code: str
    severity: str
    message: str
    line: int = 0


class DuplicateJSONKey(ValueError):
    """JSON object contains an ambiguous repeated member."""


def _unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise DuplicateJSONKey
        result[key] = value
    return result


def _reject_json_constant(_value):
    raise ValueError("Non-standard JSON constant")


def _check_json_depth(content, limit=128):
    """Bound nesting independently of the Python interpreter recursion limit."""
    depth = 0
    in_string = False
    escaped = False
    for char in content:
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
        elif char == '"':
            in_string = True
        elif char in "[{":
            depth += 1
            if depth > limit:
                raise ValueError("JSON nesting exceeds inspection limit")
        elif char in "]}":
            depth -= 1


def audit(root):
    root = Path(root).resolve()
    if not root.is_dir():
        raise ValueError("Expected an existing directory")
    checked = 0
    findings = []
    for folder, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d not in SKIP and not (Path(folder) / d).is_symlink())
        for name in sorted(names):
            path = Path(folder) / name
            is_toml = name == "config.toml" and path.parent.name == ".codex"
            is_gemini = name == "settings.json" and path.parent.name == ".gemini"
            if name not in MARKDOWN | JSON_CONFIG and not (is_toml or is_gemini):
                continue
            if path.is_symlink() or not path.is_file():
                continue
            checked += 1
            rel = path.relative_to(root).as_posix()

            def add(code, message, line=0, severity="error"):
                findings.append(Finding(rel, code, severity, message, line))

            try:
                with path.open("rb") as handle:
                    data = handle.read(LIMIT + 1)
                if len(data) > LIMIT:
                    add("SIZE", "File exceeds inspection limit.", severity="warning")
                    continue
                content = data.decode("utf-8-sig")
            except (OSError, UnicodeError):
                add("READ", "Could not read UTF-8 file.")
                continue
            if not content.strip():
                add("EMPTY", "Configuration is empty.")
                continue
            for i, line in enumerate(content.splitlines(), 1):
                if SECRET.search(line):
                    add("SECRET", "Possible embedded credential; review and rotate if real.", i)
            if name == "SKILL.md":
                lines = content.splitlines()
                end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
                if lines[0].strip() != "---" or end is None:
                    add("SKILL_HEADER", "Expected delimited front matter.")
                else:
                    header = "\n".join(lines[1:end])
                    for field in ("name", "description"):
                        if not re.search(r"^" + field + r":[ \t]*\S", header, re.M):
                            add("SKILL_FIELD", "Expected nonempty " + field + " field.")
            if name in JSON_CONFIG or is_toml or is_gemini:
                try:
                    if not is_toml:
                        _check_json_depth(content)
                    config = tomllib.loads(content) if is_toml else json.loads(
                        content, object_pairs_hook=_unique_json_object,
                        parse_constant=_reject_json_constant,
                    )
                except DuplicateJSONKey:
                    add("JSON_DUPLICATE_KEY", "Repeated JSON object key; remove the ambiguity.")
                    continue
                except (ValueError, RecursionError):
                    add("SYNTAX", "Invalid or excessively nested JSON or TOML configuration.")
                    continue
                if not isinstance(config, dict):
                    add("OBJECT", "Expected a configuration object.")
                    continue
                if not is_toml and "mcpServers" in config and "servers" in config:
                    add("SERVER_MAP_CONFLICT", "Multiple MCP server mappings; choose the intended client format.")
                    continue
                keys = ("mcp_servers",) if is_toml else ("mcpServers", "servers")
                present = next((key for key in keys if key in config), None)
                if present is None and (is_toml or is_gemini):
                    continue
                servers = config.get(present)
                if not isinstance(servers, dict):
                    add("SERVERS", "No supported MCP server mapping found.", severity="warning")
                    continue
                for server in servers.values():
                    if not isinstance(server, dict):
                        add("ENTRY", "MCP server entry must be an object.")
                        continue
                    transport_keys = ("command", "url", "httpUrl")
                    invalid = [key for key in transport_keys if key in server and (
                        not isinstance(server[key], str) or not server[key].strip()
                    )]
                    for key in invalid:
                        add("TRANSPORT_VALUE", "MCP " + key + " must be a nonempty string.")
                    if not invalid and not any(
                        isinstance(server.get(key), str) and server[key].strip()
                        for key in transport_keys
                    ):
                        add("TRANSPORT", "No recognized command or URL; check client format.", severity="warning")
                    if "args" in server and (not isinstance(server["args"], list) or not all(isinstance(arg, str) for arg in server["args"])):
                        add("ARGS", "MCP args must be an array of strings.")
                    for field in ("env", "headers", "http_headers"):
                        if field in server and not isinstance(server[field], dict):
                            add("MAPPING", "MCP " + field + " must be an object.")
                    if sum(isinstance(server.get(key), str) and bool(server[key].strip()) for key in ("command", "url", "httpUrl")) > 1:
                        add("MULTI_TRANSPORT", "Multiple transports defined; check client precedence.", severity="warning")
    return checked, findings


def to_sarif(findings):
    from urllib.parse import quote
    results = []
    for finding in findings:
        location = {"artifactLocation": {"uri": quote(finding.path, safe="/"), "uriBaseId": "%SRCROOT%"}}
        if finding.line > 0:
            location["region"] = {"startLine": finding.line}
        results.append({"ruleId": finding.code, "level": finding.severity,
                        "message": {"text": finding.message},
                        "locations": [{"physicalLocation": location}]})
    rules = [{"id": code} for code in sorted({f.code for f in findings})]
    return {"$schema": "https://json.schemastore.org/sarif-2.1.0.json", "version": "2.1.0",
            "runs": [{"tool": {"driver": {"name": "ConfigWard", "version": __version__, "rules": rules}},
                      "results": results}]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", default=".")
    formats = parser.add_mutually_exclusive_group()
    formats.add_argument("--json", action="store_true", help="Machine-readable findings")
    formats.add_argument("--sarif", action="store_true", help="SARIF 2.1.0 report")
    parser.add_argument("--strict", action="store_true", help="Fail on warnings too")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)
    try:
        checked, findings = audit(args.path)
    except ValueError as exc:
        parser.error(str(exc))
    if args.sarif:
        print(json.dumps(to_sarif(findings), indent=2))
    elif args.json:
        print(json.dumps({"version": __version__, "files_checked": checked, "findings": [asdict(f) for f in findings]}, indent=2))
    else:
        for f in findings:
            print(f"{f.severity.upper()} {f.code} {f.path}:{f.line}: {f.message}")
        print(f"{checked} file(s) checked; {len(findings)} finding(s).")
    return int(any(f.severity == "error" or args.strict for f in findings))


if __name__ == "__main__":
    raise SystemExit(main())
