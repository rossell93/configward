"""ConfigWard: local, read-only checks for AI agent configuration files."""
import argparse
import importlib
import sys
import json
import os
import re
import stat
import tomllib
from bisect import bisect_right
from dataclasses import asdict, dataclass, field
from pathlib import Path

__version__ = "0.5.1a6"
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

def _parse_strict_json(content):
    """Reuse the same depth, duplicate-key and nonstandard-constant checks.

    Callers retain their own byte limits, secret screening, client schema and
    JSONC normalization rules. This helper does not read files.
    """
    _check_json_depth(content)
    return json.loads(content, object_pairs_hook=_unique_json_object,
                      parse_constant=_reject_json_constant)


def _physical_line_starts(raw):
    """Index physical LF, CRLF and CR lines without changing text offsets."""
    return [0] + [match.end() for match in re.finditer(r"\r\n|\r|\n", raw)]


def _position_at(line_starts, offset):
    """Return one-based physical line and Unicode code-point column."""
    line = bisect_right(line_starts, offset)
    return line, offset - line_starts[line - 1] + 1


class JSONCError(ValueError):
    """Invalid comment in editor-managed JSONC."""

    def __init__(self, line):
        super().__init__("Unterminated JSONC block comment")
        self.line = line


def _normalize_jsonc(raw):
    """Mask comments and trailing commas outside strings, preserving offsets."""
    chars = list(raw)
    i = 0
    in_string = False
    while i < len(raw):
        char = raw[i]
        if in_string:
            if char == "\\":
                i += 2
                continue
            if char == '"':
                in_string = False
        elif char == '"':
            in_string = True
        elif raw.startswith("//", i):
            while i < len(raw) and raw[i] not in "\r\n":
                chars[i] = " "
                i += 1
            continue
        elif raw.startswith("/*", i):
            end = raw.find("*/", i + 2)
            if end < 0:
                raise JSONCError(_position_at(_physical_line_starts(raw), i)[0])
            for pos in range(i, end + 2):
                if raw[pos] not in "\r\n":
                    chars[pos] = " "
            i = end + 2
            continue
        i += 1

    in_string = False
    previous = ""
    i = 0
    while i < len(chars):
        char = chars[i]
        if in_string:
            if char == "\\":
                i += 2
                continue
            if char == '"':
                in_string = False
                previous = '"'
        elif char == '"':
            in_string = True
        elif char not in " \t\r\n":
            if char == "," and previous and previous not in "[{,:":
                following = i + 1
                while following < len(chars) and chars[following] in " \t\r\n":
                    following += 1
                if following < len(chars) and chars[following] in "]}":
                    chars[i] = " "
            # Retain the original token to avoid forgiving repeated commas.
            previous = char
        i += 1
    return "".join(chars)


def _explicit_windows_namespace(value, *, windows=None):
    """Recognize explicit Windows network/device namespaces without filesystem I/O."""
    if windows is None:
        windows = sys.platform == "win32"
    return windows and value.replace("/", "\\").startswith(("\\\\", "\\??\\"))


class _InputKindError(ValueError):
    """Invalid explicit single-file selection; static message only."""


INPUT_KINDS = {
    "mcp-json": "json",
    "vscode-jsonc": "jsonc",
    "codex-toml": "toml",
    "gemini-json": "gemini",
}


def _configuration_kind(path):
    if path.name in MARKDOWN:
        return "markdown"
    if path.name == "config.toml" and path.parent.name == ".codex":
        return "toml"
    if path.name == "settings.json" and path.parent.name == ".gemini":
        return "gemini"
    if path.name == "mcp.json" and path.parent.name == ".vscode":
        return "jsonc"
    if path.name in JSON_CONFIG:
        return "json"
    return None


def _linked_or_reparse(info):
    """Recognize a linked leaf or Windows reparse point from lstat metadata."""
    return (stat.S_ISLNK(info.st_mode)
            or bool(getattr(info, "st_file_attributes", 0)
                    & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)))


def _walk_files(root, *, incomplete=None):
    def report_error(exc):
        # Do not expose the raw exception or an absolute path in reports.
        try:
            relative = Path(exc.filename).relative_to(root).as_posix()
        except (TypeError, ValueError):
            relative = "."
        incomplete.append({"path": relative, "reason": "directory_read_error"})

    onerror = report_error if incomplete is not None else None
    for folder, dirs, names in os.walk(root, followlinks=False, onerror=onerror):
        kept = []
        for name in sorted(dirs):
            if name in SKIP:
                continue
            child = Path(folder) / name
            relative = child.relative_to(root).as_posix()
            try:
                info = child.lstat()
            except OSError:
                if incomplete is not None:
                    incomplete.append({"path": relative, "reason": "directory_read_error"})
                continue
            # Exclude linked directories and Windows reparse-point directories
            # (e.g. junctions) in every discovery mode, without following them.
            if _linked_or_reparse(info):
                if incomplete is not None:
                    incomplete.append({"path": relative, "reason": "linked_directory"})
            elif not stat.S_ISDIR(info.st_mode):
                if incomplete is not None:
                    incomplete.append({"path": relative, "reason": "directory_read_error"})
            else:
                if incomplete is not None and _configuration_kind(child) is not None:
                    # A supported configuration name is present, but not a file.
                    incomplete.append({"path": relative, "reason": "linked_or_nonregular_file"})
                kept.append(name)
        dirs[:] = kept
        for name in sorted(names):
            yield Path(folder) / name


@dataclass(frozen=True)
class _Inspection:
    path: str
    kind: str
    findings: tuple
    # Keep source content out of repr and all public report serialization.
    content: str | None = field(default=None, repr=False, compare=False)
    # Explicit reviews retain the resolved filename's recognized kind only
    # for private UI guidance, never as new repair/write eligibility.
    filename_kind: str | None = field(default=None, repr=False, compare=False)


def _contains_decoded_secret(config):
    """Recognize the same credential marker heuristic in parsed strings/keys.

    Iterative bounded traversal of already parsed local configuration; never
    resolve values, report their text, or claim complete secret detection.
    """
    pending = [config]
    while pending:
        value = pending.pop()
        if isinstance(value, str):
            if SECRET.search(value):
                return True
        elif isinstance(value, dict):
            pending.extend(value.keys())
            pending.extend(value.values())
        elif isinstance(value, list):
            pending.extend(value)
    return False


def _decoded_json_secret_lines(text, raw_lines, *, mapping=None, entry_lines=None):
    """Locate escaped markers and optionally index direct server entry keys.

    Normalized JSONC masks comments without shifting offsets or physical
    lines. Walk the valid token stream once; decode only escaped strings
    (including keys), and reuse that decoded key for entry locations.
    Ordinary keys are already literal Unicode text. Names stay in the
    optional local index, never in findings. Both lookups share one lazy
    physical line index and ordered cursor; token spans are disjoint.
    """
    if mapping is None and "\\" not in text:
        return
    seen = set(raw_lines)
    line_starts = None
    line_index = 0

    def locate(offset):
        nonlocal line_starts, line_index
        if line_starts is None:
            line_starts = _physical_line_starts(text)
        while line_index + 1 < len(line_starts) and line_starts[line_index + 1] <= offset:
            line_index += 1
        return line_index + 1

    depth = 0
    in_mapping = False
    i = 0
    while i < len(text):
        char = text[i]
        if char in "{[":
            depth += 1
        elif char in "}]":
            if in_mapping and depth == 2:
                in_mapping = False
            depth -= 1
        if char != '"':
            i += 1
            continue
        start = i
        i += 1
        escaped = False
        while i < len(text):
            char = text[i]
            i += 1
            if char == "\\":
                escaped = True
                i += 1  # Skip the escaped character; validity was checked.
            elif char == '"':
                break
        decoded = json.loads(text[start:i]) if escaped else None
        if escaped and SECRET.search(decoded):
            line = locate(start)
            if line not in seen:
                seen.add(line)
                yield line
        if mapping is None or not (depth == 1 or (in_mapping and depth == 2)):
            continue
        colon = i
        while colon < len(text) and text[colon] in " \t\r\n":
            colon += 1
        if text[colon:colon + 1] != ":":
            continue
        key = decoded if escaped else text[start + 1:i - 1]
        if depth == 1 and key == mapping:
            value = colon + 1
            while value < len(text) and text[value] in " \t\r\n":
                value += 1
            in_mapping = text[value:value + 1] == "{"
        elif in_mapping and depth == 2:
            entry_lines[key] = locate(start)


def _inspect_content(content, name, kind, rel):
    """Check a decoded, bounded file snapshot without accessing the filesystem."""
    findings = []
    is_toml = kind == "toml"
    is_gemini = kind == "gemini"

    def add(code, message, line=0, severity="error"):
        findings.append(Finding(rel, code, severity, message, line))

    if not content.strip():
        add("EMPTY", "Configuration is empty.")
        return findings
    # Use the same physical CRLF/CR/LF boundaries as JSON coordinates
    # and the browser checker. Unicode separators can be literal text.
    raw_secret_lines = set()
    for i, line in enumerate(re.split(r"\r\n|\r|\n", content), 1):
        if SECRET.search(line):
            raw_secret_lines.add(i)
            add("SECRET", "Possible embedded credential; review and rotate if real.", i)
    if kind == "markdown" and name == "SKILL.md":
        lines = content.splitlines()
        end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
        if lines[0].strip() != "---" or end is None:
            add("SKILL_HEADER", "Expected delimited front matter.")
        else:
            header = "\n".join(lines[1:end])
            for field in ("name", "description"):
                if not re.search(r"^" + field + r":[ \t]*\S", header, re.M):
                    add("SKILL_FIELD", "Expected nonempty " + field + " field.")
    if kind in ("json", "jsonc", "toml", "gemini"):
        try:
            parsed_text = _normalize_jsonc(content) if kind == "jsonc" else content
            config = tomllib.loads(parsed_text) if is_toml else _parse_strict_json(parsed_text)
        except DuplicateJSONKey:
            add("JSON_DUPLICATE_KEY", "Repeated JSON object key; remove the ambiguity.")
            return findings
        except JSONCError as exc:
            add("SYNTAX", "Unterminated JSONC block comment.", exc.line)
            return findings
        except json.JSONDecodeError as exc:
            # JSONC masking preserves character offsets. The stdlib line
            # number counts LF only; use the original physical line breaks.
            line, _ = _position_at(_physical_line_starts(content), exc.pos)
            add("SYNTAX", "Invalid JSON configuration.", line)
            return findings
        except (ValueError, RecursionError):
            add("SYNTAX", "Invalid or excessively nested JSON or TOML configuration.")
            return findings
        # Select the same root mapping before walking valid JSON tokens;
        # ambiguous or invalid mappings still get the existing credential
        # screen, but never receive guessed entry locations.
        is_object = isinstance(config, dict)
        conflicting_maps = (is_object and not is_toml
                            and "mcpServers" in config and "servers" in config)
        keys = ("mcp_servers",) if is_toml else ("mcpServers", "servers")
        present = (next((key for key in keys if key in config), None)
                   if is_object and not conflicting_maps else None)
        servers = config.get(present) if is_object else None
        server_lines = {}
        if is_toml:
            # TOML has different string forms; retain its existing aggregate
            # decoded marker policy without inventing token locations.
            if not raw_secret_lines and _contains_decoded_secret(config):
                add("SECRET", "Possible embedded credential in decoded configuration; review and rotate if real.")
        else:
            mapping = present if isinstance(servers, dict) and servers else None
            for line in _decoded_json_secret_lines(parsed_text, raw_secret_lines,
                                                   mapping=mapping, entry_lines=server_lines):
                add("SECRET", "Possible embedded credential in decoded configuration; review and rotate if real.", line)
        if not is_object:
            add("OBJECT", "Expected a configuration object.")
            return findings
        if conflicting_maps:
            add("SERVER_MAP_CONFLICT", "Multiple MCP server mappings; choose the intended client format.")
            return findings
        if present is None and (is_toml or is_gemini):
            return findings
        if not isinstance(servers, dict):
            add("SERVERS", "No supported MCP server mapping found.", severity="warning")
            return findings
        # Only the explicitly recognized VS Code workspace JSONC format uses
        # these editor-managed sandbox fields. Check shapes, never resolve
        # paths, infer enforcement, or apply this schema to portable clients.
        is_vscode = kind == "jsonc" and present == "servers"
        # If the lexical index ever disagrees with the validated mapping,
        # retain unknown locations rather than guess or use partial results.
        if not is_toml and server_lines.keys() != servers.keys():
            server_lines = {}

        def check_vscode_sandbox(entry, line=0):
            if "sandbox" not in entry:
                return
            sandbox = entry["sandbox"]
            if not isinstance(sandbox, dict):
                add("VSCODE_SANDBOX_TYPE", "VS Code MCP sandbox must be an object.", line)
                return
            fields = {
                "filesystem": ("allowWrite", "denyRead", "denyWrite"),
                "network": ("allowedDomains", "deniedDomains"),
            }
            for section, names in fields.items():
                if section not in sandbox:
                    continue
                group = sandbox[section]
                if not isinstance(group, dict):
                    add("VSCODE_SANDBOX_TYPE", "VS Code MCP sandbox." + section + " must be an object.", line)
                    continue
                for field in names:
                    if field in group and (not isinstance(group[field], list)
                            or not all(isinstance(item, str) for item in group[field])):
                        add("VSCODE_SANDBOX_TYPE", "VS Code MCP sandbox." + section + "." + field
                            + " must be an array of strings.", line)

        if is_vscode:
            check_vscode_sandbox(config)
        for server_name, server in servers.items():
            line = server_lines.get(server_name, 0)
            if not isinstance(server, dict):
                add("ENTRY", "MCP server entry must be an object.", line)
                continue
            if is_vscode:
                if "sandboxEnabled" in server and type(server["sandboxEnabled"]) is not bool:
                    add("VSCODE_SANDBOX_TYPE", "VS Code MCP sandboxEnabled must be a boolean.", line)
                check_vscode_sandbox(server, line)
            transport_keys = ("command", "url", "httpUrl")
            invalid = [key for key in transport_keys if key in server and (
                not isinstance(server[key], str) or not server[key].strip()
            )]
            for key in invalid:
                add("TRANSPORT_VALUE", "MCP " + key + " must be a nonempty string.", line)
            if not invalid and not any(
                isinstance(server.get(key), str) and server[key].strip()
                for key in transport_keys
            ):
                add("TRANSPORT", "No recognized command or URL; check client format.", line, severity="warning")
            if "args" in server and (not isinstance(server["args"], list) or not all(isinstance(arg, str) for arg in server["args"])):
                add("ARGS", "MCP args must be an array of strings.", line)
            for field in ("env", "headers", "http_headers"):
                if field in server and not isinstance(server[field], dict):
                    add("MAPPING", "MCP " + field + " must be an object.", line)
            if is_toml:
                # These documented Codex MCP policy fields have strict types.
                # Do not echo values or apply one client's schema to other clients.
                for field in ("enabled", "required", "supports_parallel_tool_calls"):
                    if field in server and type(server[field]) is not bool:
                        add("CODEX_OPTION_TYPE", "Codex MCP " + field + " must be a boolean.")
                for field in ("enabled_tools", "disabled_tools"):
                    if field in server and (not isinstance(server[field], list)
                            or not all(isinstance(item, str) for item in server[field])):
                        add("CODEX_OPTION_TYPE", "Codex MCP " + field + " must be an array of strings.")
                # Codex connection fields contain references or strings, not
                # arbitrary JSON-like values. Do not resolve credentials or run helpers.
                for field in ("env", "http_headers", "env_http_headers"):
                    if field not in server:
                        continue
                    value = server[field]
                    if isinstance(value, dict):
                        if not all(isinstance(item, str) for item in value.values()):
                            add("CODEX_CONNECTION_TYPE", "Codex MCP " + field + " must map names to strings.")
                    elif field == "env_http_headers":
                        add("CODEX_CONNECTION_TYPE", "Codex MCP " + field + " must map names to strings.")
                if "env_vars" in server:
                    value = server["env_vars"]
                    if not isinstance(value, list) or not all(
                        isinstance(item, str) or (
                            isinstance(item, dict)
                            and isinstance(item.get("name"), str)
                            and item.get("source", "local") in ("local", "remote")
                        ) for item in value
                    ):
                        add("CODEX_CONNECTION_TYPE", "Codex MCP env_vars must be an array of names or name/source tables.")
                for field in ("bearer_token_env_var", "http_headers_helper"):
                    if field in server and not isinstance(server[field], str):
                        add("CODEX_CONNECTION_TYPE", "Codex MCP " + field + " must be a string.")
            if sum(isinstance(server.get(key), str) and bool(server[key].strip()) for key in ("command", "url", "httpUrl")) > 1:
                add("MULTI_TRANSPORT", "Multiple transports defined; check client precedence.", line, severity="warning")
    return findings


class _SnapshotReadError(ValueError):
    """A selected file could not be read as a stable regular-file snapshot."""


class _SnapshotSizeError(_SnapshotReadError):
    """The initially selected regular file exceeds the byte limit."""


def _regular(info):
    return (stat.S_ISREG(info.st_mode) and info.st_nlink == 1
            and not _linked_or_reparse(info))


def _identity(info):
    return info.st_dev, info.st_ino


def _snapshot(info):
    return (*_identity(info), info.st_size, info.st_mtime_ns,
            info.st_ctime_ns)


def _same_leaf(before, opened, *, windows):
    # Windows path metadata can lag the information obtained from an
    # opened handle, especially after a write. Compare object identities
    # across those APIs, then compare full snapshots on the same handle.
    # An absent inode cannot establish object identity.
    if not before.st_ino or not opened.st_ino:
        return False
    if not _regular(before) or not _regular(opened):
        return False
    if windows:
        return _identity(before) == _identity(opened)
    return _snapshot(before) == _snapshot(opened)


def _read_snapshot(path, maximum):
    """Bound reads and refuse linked/nonregular leaves in a stable trusted directory."""
    selected = Path(path)
    before = selected.lstat()
    if not _regular(before):
        raise _SnapshotReadError("Selected artifact is linked, nonregular or oversized.")
    if before.st_size > maximum:
        raise _SnapshotSizeError("Selected artifact is linked, nonregular or oversized.")
    flags = (os.O_RDONLY | getattr(os, "O_BINARY", 0)
             | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    fd = os.open(selected, flags)
    try:
        with os.fdopen(fd, "rb", closefd=False) as stream:
            opened = os.fstat(fd)
            windows = os.name == "nt"
            if (not _same_leaf(before, opened, windows=windows)
                    or opened.st_size > maximum
                    or not _same_leaf(selected.lstat(), opened, windows=windows)):
                raise _SnapshotReadError("Selected artifact changed before reading.")
            raw = stream.read(maximum + 1)
            after = os.fstat(fd)
            if (len(raw) > maximum or len(raw) != opened.st_size
                    or not _regular(after) or _snapshot(after) != _snapshot(opened)
                    or not _same_leaf(selected.lstat(), after, windows=windows)):
                raise _SnapshotReadError("Selected artifact changed or exceeded its limit.")
    finally:
        os.close(fd)
    return raw


def _inspect_files(root, *, incomplete=None, input_kind=None):
    """Yield one bounded snapshot at a time; callers must not log its content."""
    selected_kind = resolved_kind = None
    requested = Path(root)
    try:
        if input_kind is not None:
            if not isinstance(input_kind, str) or input_kind not in INPUT_KINDS:
                raise _InputKindError("Unsupported explicit input kind")
            selected_kind = INPUT_KINDS[input_kind]
            if _explicit_windows_namespace(str(root)):
                raise _InputKindError("Select one local configuration file")
            requested = requested.absolute()
            if _explicit_windows_namespace(str(requested)):
                raise _InputKindError("Select one local configuration file")
            known = _configuration_kind(requested)
            if known is not None and known != selected_kind:
                raise _InputKindError("Explicit input kind conflicts with the supported filename")
        # Check the explicitly selected leaf before resolving it; junctions
        # are not necessarily reported by Path.is_symlink().
        try:
            info = requested.lstat()
        except FileNotFoundError:
            raise ValueError("Expected an existing configuration file or directory") from None
        if _linked_or_reparse(info):
            raise ValueError("Expected a non-symlink, non-reparse file or directory")
        try:
            if selected_kind is not None:
                if not stat.S_ISREG(info.st_mode):
                    raise _InputKindError("Explicit input kind requires one regular file, not a directory")
                # Resolve only the trusted parent, not the selected leaf. A
                # renamed/replaced leaf must still pass the guarded reader.
                root = requested.parent.resolve(strict=True) / requested.name
                if _explicit_windows_namespace(str(root)):
                    raise _InputKindError("Select one local configuration file")
                resolved_kind = _configuration_kind(root)
                if resolved_kind is not None and resolved_kind != selected_kind:
                    raise _InputKindError("Explicit input kind conflicts with the supported filename")
                resolved = root.lstat()
                if (not stat.S_ISREG(resolved.st_mode) or _linked_or_reparse(resolved)
                        or _identity(resolved) != _identity(info)):
                    raise _InputKindError("Selected configuration file changed before inspection")
            else:
                root = requested.resolve()
        except RuntimeError:
            # Python 3.11/3.12 raise RuntimeError for cyclic ancestors.
            raise ValueError("Expected an accessible configuration file or directory") from None
        if selected_kind is not None:
            paths, base = (root,), root.parent
        elif root.is_file():
            if _configuration_kind(root) is None:
                raise ValueError("Unsupported configuration filename")
            paths, base = (root,), root.parent
        elif root.is_dir():
            paths, base = _walk_files(root, incomplete=incomplete), root
        else:
            raise ValueError("Expected an existing configuration file or directory")
    except OSError:
        # Root metadata/resolution is an input failure, not a file finding.
        raise ValueError("Expected an accessible configuration file or directory") from None
    for path in paths:
        kind = selected_kind if selected_kind is not None else _configuration_kind(path)
        if kind is None:
            continue
        rel = path.relative_to(base).as_posix()
        if selected_kind is not None:
            # A single explicitly selected regular file is an attempt, not
            # discovery. The guarded reader rechecks its leaf and limits.
            pass
        elif incomplete is None:
            if path.is_symlink() or not path.is_file():
                continue
        else:
            try:
                info = path.lstat()
            except OSError:
                incomplete.append({"path": rel, "reason": "unreadable_file"})
                continue
            if not stat.S_ISREG(info.st_mode) or _linked_or_reparse(info):
                incomplete.append({"path": rel, "reason": "linked_or_nonregular_file"})
                continue
        try:
            content = _read_snapshot(path, LIMIT).decode("utf-8-sig")
        except _SnapshotSizeError:
            yield _Inspection(rel, kind, (Finding(rel, "SIZE", "warning", "File exceeds inspection limit."),))
            continue
        except (OSError, UnicodeError, _SnapshotReadError):
            yield _Inspection(rel, kind, (Finding(rel, "READ", "error", "Could not read a stable regular UTF-8 file."),))
            continue
        findings = tuple(_inspect_content(content, path.name, kind, rel))
        yield _Inspection(rel, kind, findings, content, filename_kind=resolved_kind)


def audit(root, *, input_kind=None):
    checked = 0
    findings = []
    for inspection in _inspect_files(root, input_kind=input_kind):
        checked += 1
        findings.extend(inspection.findings)
    return checked, findings


def _inspections_with_coverage(root, coverage, *, input_kind=None):
    """Stream the same snapshots and populate coverage when fully consumed."""
    checked = read = 0
    incomplete = []
    for inspection in _inspect_files(root, incomplete=incomplete, input_kind=input_kind):
        checked += 1
        if inspection.content is not None:
            read += 1
        else:
            reason = "size_limit" if any(f.code == "SIZE" for f in inspection.findings) else "unreadable_file"
            incomplete.append({"path": inspection.path, "reason": reason})
        yield inspection
    if checked == 0 and not incomplete:
        incomplete.append({"path": ".", "reason": "no_supported_files"})
    coverage.update({
        "coverage_complete": not incomplete,
        "coverage": {"files_checked": checked, "files_read": read},
        "incomplete": incomplete,
    })


def _audit_with_coverage(root, *, input_kind=None):
    """Collect discovery/read completeness, independently of syntax findings."""
    findings, coverage = [], {}
    for inspection in _inspections_with_coverage(root, coverage, input_kind=input_kind):
        findings.extend(inspection.findings)
    return coverage["coverage"]["files_checked"], findings, coverage


def to_sarif(findings):
    from urllib.parse import quote

    def path_uri(path):
        # Preserve POSIX undecodable filename bytes as percent escapes.
        # Other isolated surrogates (e.g. a platform filename) are encoded
        # without dropping the path; ordinary Unicode remains unchanged.
        try:
            return quote(path, safe="/", errors="surrogateescape")
        except UnicodeEncodeError:
            return quote(path, safe="/", errors="surrogatepass")

    results = []
    for finding in findings:
        location = {"artifactLocation": {"uri": path_uri(finding.path), "uriBaseId": "%SRCROOT%"}}
        if finding.line > 0:
            location["region"] = {"startLine": finding.line}
        results.append({"ruleId": finding.code, "level": finding.severity,
                        "message": {"text": finding.message},
                        "locations": [{"physicalLocation": location}]})
    rules = [{"id": code} for code in sorted({f.code for f in findings})]
    return {"$schema": "https://json.schemastore.org/sarif-2.1.0.json", "version": "2.1.0",
            "runs": [{"tool": {"driver": {"name": "ConfigWard", "version": __version__, "rules": rules}},
                      "results": results}]}


TOOLS = {
    "scan": (None, "Validate supported configuration files"),
    "doctor": ("configward_doctor", "Explain diagnostics and preview repairs"),
    "convert": ("configward_convert", "Convert a portable MCP subset"),
    "compare": ("configward_compare", "Compare literal MCP server definitions"),
    "migrate": ("configward_migrate", "Prepare a verified portable Codex MCP copy"),
    "risk": ("configward_risk", "Review static MCP risk indicators"),
    "skills": ("configward_skills", "Validate Agent Skills metadata (optional extra)"),
    "optimize": ("configward_optimize", "Review instruction size and repetition"),
    "memory": ("configward_memory", "Manage explicit local project notes"),
    "workflow": ("configward_workflow", "Plan tasks and record evidence"),
    "agents": ("configward_agents", "Propose role-based task assignments"),
    "orchestrate": ("configward_orchestrator", "Review and coordinate approved advisory batches"),
    "assist": ("configward_assist", "Select local checks or supervised previews by explicit goal"),
    "dashboard": ("configward_dashboard", "Generate local HTML or JSON reports"),
    "benchmark": ("configward_benchmark", "Evaluate normalized findings on labeled cases"),
}

# Presentation groups only: the existing 15 tool names, import targets,
# standalone commands and runtime behavior are intentionally unchanged.
# This is a user-facing discovery map, not a feature-maturity certification.
TOOL_GROUPS = {
    "Core": ("scan", "doctor", "convert", "compare", "migrate", "risk", "skills"),
    "Workflow": ("optimize", "workflow", "assist", "dashboard"),
    "Labs": ("memory", "agents", "orchestrate", "benchmark"),
}



def main(argv=None):
    """Keep the original scanner CLI; opt into modules with an explicit prefix."""
    args = list(sys.argv[1:] if argv is None else argv)
    if args == ["--tools"]:
        print("ConfigWard " + __version__ + " tools:")
        for group, names in TOOL_GROUPS.items():
            print(f"  {group}:")
            for name in names:
                _, description = TOOLS[name]
                print(f"    {name:12} {description}")
        print("Usage: configward --tool NAME [tool arguments]")
        return 0
    if args[:1] == ["--tool"]:
        if len(args) < 2 or args[1] not in TOOLS:
            parser = argparse.ArgumentParser(prog="configward")
            parser.error("--tool requires a recognized name; use --tools to list names")
        module, _ = TOOLS[args[1]]
        # The nested parser should show the same explicit route the caller used.
        # Pass it locally rather than mutating process-wide sys.argv.
        prog = f"{Path(sys.argv[0]).name} --tool {args[1]}"
        if module is None:
            return _scan_main(args[2:], prog=prog)
        return importlib.import_module(module).main(args[2:], prog=prog)
    return _scan_main(args)


def _stdout_can_encode(value):
    """Check the current stream without changing its encoding or error policy."""
    encoding = getattr(sys.stdout, "encoding", None)
    if not encoding:
        return True
    try:
        value.encode(encoding)
    except UnicodeEncodeError:
        return False
    return True


def _scan_main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(
        prog=prog, description=__doc__,
        epilog="List all modules with --tools; use --tool NAME before module arguments."
    )
    parser.add_argument("path", nargs="?", default=".", help="Supported configuration file or directory")
    parser.add_argument("--input-kind", choices=INPUT_KINDS,
                        help="Explicit parser for one selected file; never expands directory discovery")
    formats = parser.add_mutually_exclusive_group()
    formats.add_argument("--json", action="store_true", help="Machine-readable findings")
    formats.add_argument("--sarif", action="store_true", help="SARIF 2.1.0 report")
    parser.add_argument("--strict", action="store_true", help="Fail on warnings too")
    parser.add_argument("--require-coverage", action="store_true",
                        help="Report discovery/read completeness and fail with exit 2 if incomplete")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)
    coverage = None
    options = {"input_kind": args.input_kind} if args.input_kind is not None else {}
    try:
        if args.require_coverage:
            checked, findings, coverage = _audit_with_coverage(args.path, **options)
        else:
            checked, findings = audit(args.path, **options)
    except ValueError as exc:
        parser.error(str(exc))
    except OSError:
        if not args.require_coverage:
            raise
        parser.error("Expected an accessible configuration file or directory")
    if args.sarif:
        report = to_sarif(findings)
        if coverage is not None:
            report["runs"][0]["properties"] = coverage
        print(json.dumps(report, indent=2))
    elif args.json:
        report = {"version": __version__, "files_checked": checked, "findings": [asdict(f) for f in findings]}
        if coverage is not None:
            report.update(coverage)
        print(json.dumps(report, indent=2))
    else:
        for f in findings:
            path = (f.path if f.path.isprintable() and _stdout_can_encode(f.path)
                    else json.dumps(f.path))
            print(f"{f.severity.upper()} {f.code} {path}:{f.line}: {f.message}")
        print(f"{checked} file(s) checked; {len(findings)} finding(s).")
        if coverage is None and checked == 0:
            print("No supported files checked; this is not a clean scan. "
                  "Use --require-coverage to report incomplete coverage.",
                  file=sys.stderr)
        if coverage is not None:
            state = "complete" if coverage["coverage_complete"] else "incomplete"
            print(f"Coverage {state}: {coverage['coverage']['files_read']}/{checked} attempted file(s) read.")
            for issue in coverage["incomplete"]:
                print("UNASSESSED " + json.dumps(issue["path"]) + ": " + issue["reason"])
    if coverage is not None and not coverage["coverage_complete"]:
        return 2
    return int(any(f.severity == "error" or args.strict for f in findings))


if __name__ == "__main__":
    raise SystemExit(main())
