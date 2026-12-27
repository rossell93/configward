"""Convert a conservative MCP configuration subset, without launching servers."""

import argparse
import json
import re
import sys
import tomllib
from pathlib import Path
from urllib.parse import urlsplit

from configward import LIMIT, SECRET, _contains_decoded_secret, _parse_strict_json

FORMATS = ("claude", "codex")
SERVER_NAME = re.compile(r"[A-Za-z0-9_-]+", re.ASCII)


class ConversionError(ValueError):
    """A configuration cannot be represented without an unsafe assumption."""


def _portable_text(value, *, allow_empty=False):
    if not isinstance(value, str) or (not allow_empty and not value.strip()):
        raise ConversionError("Expected a nonempty string, or a string argument.")
    if any(ord(ch) < 32 or ord(ch) == 127 or 0xD800 <= ord(ch) <= 0xDFFF for ch in value):
        raise ConversionError("Control characters and invalid Unicode are not supported.")
    if "$" + "{" in value or SECRET.search(value):
        raise ConversionError("Variable expansion or a possible credential requires manual migration.")
    return value


def _http_url(value):
    value = _portable_text(value)
    try:
        parts = urlsplit(value)
        # Accessing port also validates a malformed or out-of-range port.
        _ = parts.port
        valid = (
            parts.scheme in ("http", "https")
            and bool(parts.hostname)
            and parts.username is None
            and parts.password is None
            and not parts.query
            and not parts.fragment
            and "?" not in value
            and "#" not in value
            and "\\" not in value
            and not any(ch.isspace() for ch in value)
        )
    except ValueError:
        valid = False
    if not valid:
        raise ConversionError("Expected an absolute HTTP(S) URL without credentials, query, or fragment.")
    return value


def _load(content, source, mcp_only):
    if not isinstance(content, str):
        raise ConversionError("Expected configuration text.")
    try:
        if len(content.encode("utf-8")) > LIMIT:
            raise ConversionError("Configuration exceeds the size limit.")
    except UnicodeError:
        raise ConversionError("Configuration must be valid UTF-8.") from None
    if SECRET.search(content):
        raise ConversionError("Possible embedded credential; remove it before converting.")
    try:
        config = _parse_strict_json(content) if source == "claude" else tomllib.loads(content)
    except (ValueError, RecursionError):
        raise ConversionError("Invalid, ambiguous, or excessively nested source configuration.") from None
    root_key = "mcpServers" if source == "claude" else "mcp_servers"
    other_key = "mcp_servers" if source == "claude" else "mcpServers"
    if not isinstance(config, dict) or root_key not in config or not isinstance(config[root_key], dict):
        raise ConversionError("Expected the source client's MCP server mapping.")
    if other_key in config or "servers" in config:
        raise ConversionError("Competing server mappings require manual migration.")
    if set(config) != {root_key} and not mcp_only:
        raise ConversionError("Other settings are present; use --mcp-only to explicitly extract only MCP entries.")
    # Explicit extraction still screens settings outside the selected map;
    # escapes must not bypass the existing raw-file credential refusal.
    if _contains_decoded_secret({key: value for key, value in config.items() if key != root_key}):
        raise ConversionError("Possible embedded credential; remove it before converting.")
    return config[root_key]


def _portable_entry(name, entry, source):
    if not isinstance(name, str) or not SERVER_NAME.fullmatch(name) or SECRET.search(name):
        raise ConversionError("Unsupported server name; use letters, numbers, hyphens, and underscores.")
    if not isinstance(entry, dict):
        raise ConversionError("Each MCP server must be an object.")
    has_command = "command" in entry
    has_url = "url" in entry
    if has_command == has_url:
        raise ConversionError("Each portable server must have exactly one command or URL.")
    kind = "stdio" if has_command else "http"
    allowed = {"command", "args", "env"} if has_command else {"url"}
    if source == "claude":
        allowed.add("type")
        if not has_command:
            allowed.add("headers")
        declared = entry.get("type", "stdio")
        if declared != kind:
            raise ConversionError("Unsupported or mismatched Claude transport; HTTP must be explicit.")
    else:
        if has_command:
            allowed.add("env_vars")
        else:
            allowed.update(("http_headers", "env_http_headers"))
    if set(entry) - allowed:
        raise ConversionError("Client-specific options require manual migration; no partial output was produced.")
    for key in ("env", "headers", "http_headers", "env_http_headers"):
        if key in entry and entry[key] != {}:
            raise ConversionError("Environment values or HTTP headers require manual credential migration.")
    if "env_vars" in entry and entry["env_vars"] != []:
        raise ConversionError("Environment inheritance requires manual migration.")
    if has_command:
        args = entry.get("args", [])
        if not isinstance(args, list):
            raise ConversionError("Command arguments must be an array of strings.")
        return {"type": "stdio", "command": _portable_text(entry["command"]),
                "args": [_portable_text(arg, allow_empty=True) for arg in args]}
    return {"type": "http", "url": _http_url(entry["url"])}


def convert_config(content, source, target, *, mcp_only=False):
    """Return a new config fragment; reject unsupported entries instead of dropping them."""
    if source not in FORMATS or target not in FORMATS or source == target:
        raise ConversionError("Choose different source and target formats: claude and codex.")
    servers = _load(content, source, mcp_only)
    portable = {name: _portable_entry(name, entry, source)
                for name, entry in sorted(servers.items())}
    if target == "claude":
        return json.dumps({"mcpServers": portable}, ensure_ascii=False, indent=2) + "\n"
    return _render_codex(portable)


def _render_codex(portable):
    """Render already-validated portable entries; not an input validator."""
    if not portable:
        return "[mcp_servers]\n"
    blocks = []
    for name, entry in portable.items():
        lines = ["[mcp_servers." + name + "]"]
        for key in ("command", "args", "url"):
            if key in entry:
                lines.append(key + " = " + json.dumps(entry[key], ensure_ascii=False))
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks) + "\n"


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__)
    parser.add_argument("--from", dest="source", choices=FORMATS, required=True)
    parser.add_argument("--to", dest="target", choices=FORMATS, required=True)
    parser.add_argument("--mcp-only", action="store_true",
                        help="Explicitly omit unrelated top-level settings.")
    parser.add_argument("input", type=Path, help="Local UTF-8 configuration file")
    args = parser.parse_args(argv)
    # Share Compare's bounded, link-refusing snapshot reader; do not
    # maintain a second ad-hoc file-reading security policy.
    import configward_quality_gate as gate
    try:
        if not args.input.is_file():
            raise ConversionError("Expected an existing regular input file.")
        data = gate._read(args.input, LIMIT)
        output = convert_config(data.decode("utf-8-sig"), args.source, args.target,
                                mcp_only=args.mcp_only)
    except (ConversionError, gate.GateError) as exc:
        print("ConfigWard: " + str(exc), file=sys.stderr)
        return 2
    except (OSError, UnicodeError):
        print("ConfigWard: could not read UTF-8 configuration.", file=sys.stderr)
        return 2
    if args.mcp_only:
        print("ConfigWard: MCP-only output; unrelated settings are not converted.", file=sys.stderr)
    print("ConfigWard: review commands, credentials and client permissions before using this fragment.",
          file=sys.stderr)
    buffer = getattr(sys.stdout, "buffer", None)
    if buffer is None:
        sys.stdout.write(output)
    else:
        buffer.write(output.encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
