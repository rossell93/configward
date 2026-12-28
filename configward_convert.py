"""Convert a conservative MCP configuration subset, without launching servers."""

import argparse
import json
import os
import re
import stat
import sys
import tomllib
from pathlib import Path, PureWindowsPath
from urllib.parse import urlsplit

from configward import (
    LIMIT, SECRET, _contains_decoded_secret, _explicit_windows_namespace,
    _linked_or_reparse, _normalize_jsonc, _parse_strict_json,
)

FORMATS = ("claude", "codex")
SOURCE_FORMATS = (*FORMATS, "vscode")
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
        if source == "vscode":
            config = _parse_strict_json(_normalize_jsonc(content))
        else:
            config = _parse_strict_json(content) if source == "claude" else tomllib.loads(content)
    except (ValueError, RecursionError):
        raise ConversionError("Invalid, ambiguous, or excessively nested source configuration.") from None
    if source == "vscode":
        if _contains_decoded_secret(config):
            raise ConversionError("Possible embedded credential; remove it before converting.")
        if not isinstance(config, dict) or not isinstance(config.get("servers"), dict):
            raise ConversionError("Expected the VS Code editor MCP server mapping.")
        # Editor inputs and policies can affect server behavior. Never
        # discard any extra root field, even when --mcp-only was supplied.
        if set(config) != {"servers"}:
            raise ConversionError("VS Code review fragments must contain only servers; other settings require manual review.")
        return config["servers"]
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
    if source == "vscode":
        allowed = {"type", "command", "args"} if has_command else {"type", "url"}
        if entry.get("type") != kind:
            raise ConversionError("Unsupported or mismatched VS Code transport; stdio and HTTP must be explicit.")
    elif source == "claude":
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
    if source == "vscode":
        if target not in FORMATS:
            raise ConversionError("Choose claude or codex as the output format for VS Code review fragments.")
    elif source not in FORMATS or target not in FORMATS or source == target:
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


def _validate_windows_output(value):
    """Lexical checks only; do not resolve or probe Windows aliases."""
    path = PureWindowsPath(value)
    if (_explicit_windows_namespace(value, windows=True)
            or (path.anchor and not path.is_absolute())
            or not path.name or value.replace("\\", "/").rsplit("/", 1)[-1] in ("", ".", "..")
            or ".." in path.parts):
        raise ConversionError("Choose a local new output filename without traversal or namespace aliases.")
    components = path.parts[1:] if path.anchor else path.parts
    for part in components:
        stem = part.split(".", 1)[0].rstrip(" ").upper()
        if (part.endswith((" ", "."))
                or any(ch in '<>:"|?*' or ord(ch) < 32 for ch in part)
                or stem in {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
                or re.fullmatch(r"(?:COM|LPT)[0-9¹²³]", stem)):
            raise ConversionError("Choose a local new output filename without traversal or namespace aliases.")


def _output_path(value):
    if not value or "\x00" in value or _explicit_windows_namespace(value):
        raise ConversionError("Choose a local new output filename.")
    if os.name == "nt":
        _validate_windows_output(value)
    path = Path(value)
    if (not path.name or value.rsplit("/", 1)[-1] in ("", ".", "..")
            or ".." in path.parts):
        raise ConversionError("Choose a new output filename without parent traversal.")
    absolute = path.absolute()
    # Relative paths inherit the current directory; refuse a namespace
    # introduced by making the selection absolute before any lstat.
    if _explicit_windows_namespace(str(absolute)):
        raise ConversionError("Choose a local new output filename.")
    if os.name == "nt":
        _validate_windows_output(str(absolute))
    return absolute


def _output_parent(target, *, expected=None):
    """Check a real, stable trusted parent chain and a currently vacant leaf.

    This is not a sandbox against concurrent hostile directory replacement.
    Exclusive publication separately protects the destination name.
    """
    identities = []
    try:
        # lstat top-down, before resolve: do not follow a linked component.
        for directory in reversed(target.parents):
            info = directory.lstat()
            if (not stat.S_ISDIR(info.st_mode) or _linked_or_reparse(info)
                    or not info.st_ino):
                raise ConversionError("Output requires an existing real parent directory without linked components.")
            identities.append((info.st_dev, info.st_ino))
        if target.parent.resolve(strict=True) != target.parent:
            raise ConversionError("Output requires an existing real parent directory without linked components.")
        identities = tuple(identities)
        if expected is not None and identities != expected:
            raise ConversionError("Output parent changed; select a stable trusted directory.")
        try:
            target.lstat()
        except FileNotFoundError:
            pass
        else:
            raise ConversionError("Output already exists; choose a different new filename.")
    except (OSError, RuntimeError):
        raise ConversionError("Could not check the new output in a trusted directory.") from None
    return identities


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__)
    parser.add_argument("--from", dest="source", choices=SOURCE_FORMATS, required=True)
    parser.add_argument("--to", dest="target", choices=FORMATS, required=True)
    parser.add_argument("--mcp-only", action="store_true",
                        help="Explicitly omit unrelated top-level settings (Claude/Codex sources only).")
    parser.add_argument("--output", metavar="NEW_FILE",
                        help="Create a new UTF-8 review fragment; never overwrite (default: stdout).")
    parser.add_argument("input", help="Local UTF-8 configuration file")
    args = parser.parse_args(argv)
    # Share Compare's bounded, link-refusing snapshot reader; do not
    # maintain a second ad-hoc file-reading security policy.
    import configward_quality_gate as gate
    try:
        # Check raw spellings before constructing selected Paths or accessing
        # metadata, including in the default stdout-only conversion.
        if args.output is None:
            if _explicit_windows_namespace(args.input):
                raise ConversionError("Choose a local input file for conversion.")
        elif (_explicit_windows_namespace(args.input)
              or _explicit_windows_namespace(args.output)):
            raise ConversionError("Choose local input and output paths for new-file output.")
        selected_input = Path(args.input)
        if args.output is not None:
            selected_input = selected_input.absolute()
            if _explicit_windows_namespace(str(selected_input)):
                raise ConversionError("Choose a local input file for new-file output.")
            target = _output_path(args.output)
            parents = _output_parent(target)
        if not selected_input.is_file():
            raise ConversionError("Expected an existing regular input file.")
        data = gate._read(selected_input, LIMIT)
        output = convert_config(data.decode("utf-8-sig"), args.source, args.target,
                                mcp_only=args.mcp_only)
    except (ConversionError, gate.GateError) as exc:
        print("ConfigWard: " + str(exc), file=sys.stderr)
        return 2
    except (OSError, UnicodeError):
        print("ConfigWard: could not read UTF-8 configuration.", file=sys.stderr)
        return 2
    if args.output is not None:
        # The existing staged publisher is approval-agnostic. Heal and
        # Migrate still enforce their own approval-bound exports; Convert
        # writes only the explicitly requested new fragment.
        import configward_heal as heal
        try:
            candidate = output.encode("utf-8")
            if len(candidate) > LIMIT:
                raise ConversionError("Converted fragment exceeds the new-file size limit.")
            _output_parent(target, expected=parents)
        except ConversionError as exc:
            print("ConfigWard: " + str(exc), file=sys.stderr)
            return 2
        try:
            heal._publish_copy(target, candidate)
        except (OSError, ValueError, RuntimeError):
            # Failure after publication may leave an unverified new file.
            # Never remove or retry a final name whose contents are uncertain.
            print("ConfigWard: could not confirm new-file output; inspect the destination before retrying. It may already exist.",
                  file=sys.stderr)
            return 2
        print("ConfigWard: wrote a new UTF-8 review fragment.", file=sys.stderr)
    if args.mcp_only:
        print("ConfigWard: MCP-only output; unrelated settings are not converted.", file=sys.stderr)
    print("ConfigWard: review commands, credentials and client permissions before using this fragment.",
          file=sys.stderr)
    if args.output is None:
        buffer = getattr(sys.stdout, "buffer", None)
        if buffer is None:
            sys.stdout.write(output)
        else:
            buffer.write(output.encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
