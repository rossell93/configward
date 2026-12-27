"""Static MCP risk review. Never execute commands, resolve DNS or contact servers."""

import argparse
from dataclasses import asdict, dataclass
import ipaddress
import json
import re
import tomllib
from urllib.parse import urlsplit

from configward import (
    INPUT_KINDS, __version__, _InputKindError, _inspect_files, _normalize_jsonc, _parse_strict_json,
)


@dataclass(frozen=True)
class RiskRule:
    severity: str
    message: str
    review: str


RULES = {
    "CREDENTIAL_PATTERN": RiskRule("high", "Recognized possible credential pattern.",
        "If real, rotate the credential and use supported secret references."),
    "MCP_LITERAL_ENV": RiskRule("high", "A sensitive environment field contains a nonempty literal.",
        "Review whether this is a credential; use the client's supported secret reference mechanism."),
    "MCP_LITERAL_AUTH": RiskRule("high", "A sensitive HTTP header contains a nonempty literal.",
        "Review the authentication mechanism and avoid storing actual credentials in shared files."),
    "MCP_URL_USERINFO": RiskRule("high", "An endpoint contains URL user information.",
        "Remove embedded authentication data and review a supported authentication mechanism."),
    "MCP_HTTP_REMOTE": RiskRule("medium", "An HTTP endpoint is not a literal loopback address.",
        "Prefer HTTPS for remote endpoints; review network trust and authentication."),
    "MCP_SHELL_COMMAND": RiskRule("medium", "A shell is configured with a command execution option.",
        "Review the full command independently. Prefer a direct executable and explicit arguments where practical."),
    "MCP_UNPINNED_PACKAGE": RiskRule("medium", "A recognized package runner uses a package without a conservative exact-version pin.",
        "Review the package identity and pin a trusted version; version pins alone do not prove integrity."),
    "MCP_PRIVILEGED_CONTAINER": RiskRule("high", "A recognized container invocation requests privileged mode.",
        "Review the need for elevated container permissions and use least privilege."),
    "MCP_DYNAMIC_COMMAND": RiskRule("low", "The executable contains a variable reference.",
        "Resolve the intended executable in a trusted environment before enabling it."),
    "MCP_ENDPOINT_REVIEW": RiskRule("low", "An endpoint is dynamic, non-HTTP(S), or not a recognized absolute URL.",
        "Review the endpoint with the intended client's supported transport and substitution rules."),
    "MCP_WILDCARD_ENV": RiskRule("medium", "An environment inheritance list contains a wildcard-like value.",
        "Verify client semantics and restrict inherited environment values to the minimum needed."),
}

LEVELS = {"low": 1, "medium": 2, "high": 3}
SENSITIVE_ENV = re.compile(
    r"(?:^|[_-])(?:TOKEN|PASSWORD|PASSWD|SECRET|API[_-]?KEY|ACCESS[_-]?KEY|PRIVATE[_-]?KEY)$",
    re.IGNORECASE,
)
SENSITIVE_HEADERS = {
    "authorization", "proxy-authorization", "x-api-key", "api-key",
    "x-auth-token", "x-access-token", "cookie", "x-token",
}
REFERENCE = re.compile(r"(?:Bearer[ \t]+|Basic[ \t]+)?\$\{[^{}\r\n]+\}", re.IGNORECASE)
VARIABLE = re.compile(r"\$\{[^{}\r\n]+\}|%[A-Za-z_][A-Za-z0-9_]*%")
NPM_NAME = r"(?:@[a-zA-Z0-9._-]+/)?[a-zA-Z0-9][a-zA-Z0-9._-]*"
NPM_SPEC = re.compile(NPM_NAME + r"(?:@[A-Za-z0-9._*^~+<>=-]+)?")
NPM_PIN = re.compile(NPM_NAME + r"@[0-9]+\.[0-9]+\.[0-9]+(?:-[A-Za-z0-9.-]+)?(?:\+[A-Za-z0-9.-]+)?")
UV_SPEC = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*(?:\[[A-Za-z0-9_,.-]+\])?(?:[<>=!~][A-Za-z0-9.*<>=!~,+-]+)?")
UV_PIN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*(?:\[[A-Za-z0-9_,.-]+\])?==[0-9]+(?:\.[0-9]+)*(?:[A-Za-z0-9.+-]*)?")
PARSER_BLOCKERS = {"SYNTAX", "JSON_DUPLICATE_KEY", "OBJECT", "SERVER_MAP_CONFLICT", "SERVERS", "EMPTY"}


def _literal(value):
    return isinstance(value, str) and bool(value.strip()) and not REFERENCE.fullmatch(value.strip())


def _exe(command):
    name = command.strip().replace("\\", "/").rsplit("/", 1)[-1].lower()
    for extension in (".exe", ".cmd", ".bat"):
        if name.endswith(extension):
            return name[:-len(extension)]
    return name


def _shell(executable, args):
    if executable in {"sh", "bash", "zsh", "dash", "ksh", "fish"}:
        return any(re.fullmatch(r"-[ilrsxvce]*c[ilrsxvce]*", a) for a in args)
    if executable == "cmd":
        return any(a.lower() in {"/c", "/k"} for a in args)
    if executable in {"powershell", "pwsh"}:
        return any(a.lower() in {"-c", "-command", "-e", "-enc", "-encodedcommand", "-commandwithargs"} for a in args)
    return False


def _package_unpinned(executable, args):
    # Handle a documented narrow form only; do not guess the meaning of
    # options that consume another value, URLs, paths or package aliases.
    if executable not in {"npx", "uvx"}:
        return False
    known = {"-y", "--yes", "-q", "--quiet"} if executable == "npx" else {"-q", "--quiet"}
    for i, arg in enumerate(args):
        if arg in known:
            continue
        if arg == "--":
            arg = args[i + 1] if i + 1 < len(args) else ""
        elif arg.startswith("-"):
            return False
        if executable == "npx":
            return bool(NPM_SPEC.fullmatch(arg) and not NPM_PIN.fullmatch(arg))
        return bool(UV_SPEC.fullmatch(arg) and not UV_PIN.fullmatch(arg))
    return False


def _privileged_container(executable, args):
    if executable not in {"docker", "podman"} or not args:
        return False
    # Docker's documented container subcommand is also a literal entry point.
    if executable == "docker" and args[0] == "container":
        args = args[1:]
    if not args or args[0] not in {"run", "create"}:
        return False
    # Recognize simple leading flags and literal container names only. A
    # named option consumes its value; never mistake it for another flag or
    # inspect application arguments after the image. Other flags remain
    # conservative stopping points, not proof that the invocation is safe.
    flags = {"--rm", "-i", "-t", "-it", "-ti", "-d", "--interactive", "--tty", "--detach",
             "--privileged=false"}
    i = 1
    while i < len(args):
        arg = args[i]
        if arg in {"--privileged", "--privileged=true"}:
            return True
        if arg in flags:
            i += 1
            continue
        if arg == "--name" or arg.startswith("--name="):
            if arg == "--name":
                i += 1
                if i == len(args):
                    return False
                name = args[i]
            else:
                name = arg.partition("=")[2]
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", name):
                return False
            i += 1
            continue
        return False
    return False


def _loopback(host):
    if host.lower().rstrip(".") == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _endpoint_codes(value):
    if not isinstance(value, str) or not value.strip():
        return ()
    dynamic = bool(VARIABLE.search(value))
    try:
        parts = urlsplit(value)
        host = parts.hostname
        _ = parts.port
    except ValueError:
        return ("MCP_ENDPOINT_REVIEW",)
    if dynamic:
        # A variable in the path/query/fragment must not hide risk that is
        # already observable in a literal, parseable HTTP(S) authority.
        # Dynamic or malformed authorities remain manual-review cases.
        result = ["MCP_ENDPOINT_REVIEW"]
        if (parts.scheme in {"http", "https"} and host and not VARIABLE.search(parts.netloc)
                and not any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in value)
                and "\\" not in value):
            if parts.username is not None or parts.password is not None:
                result.append("MCP_URL_USERINFO")
            if parts.scheme == "http" and not _loopback(host):
                result.append("MCP_HTTP_REMOTE")
        return tuple(result)
    result = []
    if parts.username is not None or parts.password is not None:
        result.append("MCP_URL_USERINFO")
    if (parts.scheme not in {"http", "https"} or not host or
            any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in value) or "\\" in value):
        result.append("MCP_ENDPOINT_REVIEW")
    elif parts.scheme == "http" and not _loopback(host):
        result.append("MCP_HTTP_REMOTE")
    return tuple(result)


def _entry_codes(entry, *, codex=False):
    codes = set()
    command = entry.get("command")
    raw_args = entry.get("args", [])
    args = raw_args if isinstance(raw_args, list) and all(isinstance(a, str) for a in raw_args) else []
    if isinstance(command, str) and command.strip():
        executable = _exe(command)
        if VARIABLE.search(command):
            codes.add("MCP_DYNAMIC_COMMAND")
        if _shell(executable, args):
            codes.add("MCP_SHELL_COMMAND")
        if _package_unpinned(executable, args):
            codes.add("MCP_UNPINNED_PACKAGE")
        if _privileged_container(executable, args):
            codes.add("MCP_PRIVILEGED_CONTAINER")
    env = entry.get("env")
    if isinstance(env, dict) and any(SENSITIVE_ENV.search(k) and _literal(v) for k, v in env.items()):
        codes.add("MCP_LITERAL_ENV")
    for key in ("headers", "http_headers"):
        headers = entry.get(key)
        if isinstance(headers, dict) and any(k.lower() in SENSITIVE_HEADERS and _literal(v) for k, v in headers.items()):
            codes.add("MCP_LITERAL_AUTH")
    inherited = entry.get("env_vars")
    if isinstance(inherited, list) and any(
        (isinstance(item, str) and "*" in item)
        or (codex and isinstance(item, dict)
            and isinstance(item.get("name"), str)
            and item.get("source", "local") in ("local", "remote")
            and "*" in item["name"])
        for item in inherited
    ):
        # The structured form is supported by Scanner for Codex TOML.
        # Extra fields do not alter its selected name/source shape check;
        # never inspect their text or claim that a wildcard is expanded.
        codes.add("MCP_WILDCARD_ENV")
    for key in ("url", "httpUrl"):
        codes.update(_endpoint_codes(entry.get(key)))
    return sorted(codes)


def _server_map(inspection):
    """Parse the same bounded snapshot. Return None if no reliable map is available."""
    raw = inspection.content
    if raw is None or any(f.code in PARSER_BLOCKERS for f in inspection.findings):
        return None
    try:
        if inspection.kind == "toml":
            config = tomllib.loads(raw)
            keys = ("mcp_servers",)
        else:
            if inspection.kind == "jsonc":
                raw = _normalize_jsonc(raw)
            config = _parse_strict_json(raw)
            keys = ("mcpServers", "servers")
    except (ValueError, RecursionError):
        return None
    if not isinstance(config, dict):
        return None
    present = [key for key in keys if key in config]
    if not present and inspection.kind in {"toml", "gemini"}:
        return {}
    if len(present) != 1 or not isinstance(config[present[0]], dict):
        return None
    return config[present[0]]


def review(path, *, input_kind=None):
    """Assess supported files without revealing source values or server names."""
    discovery_issues = []
    return _review_inspections(_inspect_files(path, incomplete=discovery_issues, input_kind=input_kind),
                               discovery_issues=discovery_issues)


def _review_inspections(inspections, *, discovery_issues=None, codes_only=False):
    """Review fresh snapshots; optionally project only the conservative copy-policy codes."""
    findings, incomplete = [], []
    codes = set()
    coverage = {"files_checked": 0, "mcp_files": 0, "mcp_files_analyzed": 0,
                "servers_analyzed": 0, "invalid_entries": 0}

    def add(inspection, code, *, server=0, line=0):
        if codes_only:
            codes.add(code)
            return
        rule = RULES[code]
        findings.append({"path": inspection.path, "code": code, "server_ordinal": server,
                         "line": line, **asdict(rule)})

    def mark_incomplete(item):
        if not codes_only or not incomplete:
            incomplete.append(item)

    for inspection in inspections:
        coverage["files_checked"] += 1
        for finding in inspection.findings:
            if finding.code == "SECRET":
                add(inspection, "CREDENTIAL_PATTERN", line=finding.line)
        if inspection.kind == "markdown":
            if inspection.content is None:
                mark_incomplete({"path": inspection.path, "reason": "unreadable_or_oversized"})
            continue
        coverage["mcp_files"] += 1
        servers = _server_map(inspection)
        if servers is None:
            mark_incomplete({"path": inspection.path, "reason": "no_reliable_server_mapping"})
            continue
        coverage["mcp_files_analyzed"] += 1
        # A compact candidate cannot be approved if any entry is unassessed.
        # Avoid rendering or analyzing partial mappings whose codes are omitted.
        if codes_only and any(not isinstance(entry, dict) for entry in servers.values()):
            mark_incomplete({"path": inspection.path, "reason": "invalid_server_entry"})
            continue
        for ordinal, entry in enumerate(servers.values(), 1):
            if not isinstance(entry, dict):
                coverage["invalid_entries"] += 1
                mark_incomplete({"path": inspection.path, "reason": "invalid_server_entry",
                                   "server_ordinal": ordinal})
                continue
            coverage["servers_analyzed"] += 1
            for code in _entry_codes(entry, codex=inspection.kind == "toml"):
                add(inspection, code, server=ordinal)
    if discovery_issues:
        if codes_only:
            mark_incomplete(discovery_issues[0])
        else:
            incomplete.extend(discovery_issues)
    if coverage["files_checked"] == 0 and not incomplete:
        mark_incomplete({"path": ".", "reason": "no_supported_files"})
    complete = coverage["files_checked"] > 0 and not incomplete
    if codes_only:
        if not complete:
            codes.intersection_update({"CREDENTIAL_PATTERN"})
        return {"coverage_complete": complete, "codes": sorted(codes)}
    return {"version": __version__, "coverage": coverage, "coverage_complete": complete,
            "incomplete": incomplete,
            "summary": {level: sum(f["severity"] == level for f in findings) for level in LEVELS},
            "findings": findings,
            "notice": "Static heuristics only. No findings does not establish safety, integrity or compatibility."}


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__)
    parser.add_argument("path", nargs="?", help="Supported file or directory (default: current directory)")
    parser.add_argument("--input-kind", choices=INPUT_KINDS,
                        help="Explicit parser for one selected file; never expands directory discovery")
    parser.add_argument("--json", action="store_true", help="Machine-readable report")
    parser.add_argument("--fail-on", choices=("low", "medium", "high", "none"), default="high",
                        help="Minimum risk severity that fails the check (default: high)")
    parser.add_argument("--list-rules", action="store_true", help="List static risk rules")
    args = parser.parse_args(argv)
    if args.list_rules:
        if args.input_kind is not None:
            parser.error("--list-rules cannot be combined with --input-kind")
        if args.path is not None or args.fail_on != "high":
            parser.error("--list-rules cannot be combined with a path or nondefault --fail-on")
        entries = [{"code": key, **asdict(rule)} for key, rule in sorted(RULES.items())]
        if args.json:
            print(json.dumps({"rules": entries}, indent=2))
        else:
            for rule in entries:
                print(rule["severity"].upper() + " " + rule["code"] + ": " + rule["message"])
                print("  Review: " + rule["review"])
        return 0
    options = {"input_kind": args.input_kind} if args.input_kind is not None else {}
    try:
        report = review(args.path or ".", **options)
    except _InputKindError as exc:
        parser.error(str(exc))
    except (OSError, ValueError):
        parser.error("Expected an accessible supported file or directory")
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        for item in report["findings"]:
            location = json.dumps(item["path"])
            if item["server_ordinal"]:
                location += " server #" + str(item["server_ordinal"])
            elif item["line"]:
                location += ":" + str(item["line"])
            print(item["severity"].upper() + " " + item["code"] + " " + location + ": " + item["message"])
            print("  Review: " + item["review"])
        for item in report["incomplete"]:
            print("UNASSESSED " + json.dumps(item["path"]) + ": " + item["reason"])
        print("Coverage: " + str(report["coverage"]["mcp_files_analyzed"]) + "/" +
              str(report["coverage"]["mcp_files"]) + " MCP file(s) analyzed.")
        if not report["coverage_complete"]:
            print("Review incomplete: some inputs could not be assessed, or no supported files were found.")
        print(report["notice"])
    if not report["coverage_complete"]:
        return 2
    if args.fail_on == "none":
        return 0
    return int(any(LEVELS[f["severity"]] >= LEVELS[args.fail_on] for f in report["findings"]))


if __name__ == "__main__":
    raise SystemExit(main())
