"""Read-only comparison of selected literal MCP server definitions."""

import argparse
import json
from pathlib import Path
import sys
import tomllib

import configward as core
import configward_convert as convert
import configward_quality_gate as gate


FORMAT = "configward-mcp-comparison-v1"
FORMATS = ("claude", "codex", "vscode")
ROOTS = {"claude": "mcpServers", "codex": "mcp_servers", "vscode": "servers"}
MAX_SERVERS = 256
MAX_NAME = 128
NOTICE = ("Compares only supported literal MCP fields in two explicitly selected files. "
          "Other top-level settings and client runtime behavior are not assessed. "
          "Unsupported selected entries are unassessed, never matches. "
          "Server names may be sensitive; values and map keys are not displayed. "
          "No configuration is rewritten, resolved, activated or executed; no network access.")


class CompareError(ValueError):
    """Invalid or ambiguous comparison input."""


class EntryError(ValueError):
    """Unsupported selected entry; message is a fixed reason code."""


def _load(text, kind):
    if not isinstance(kind, str) or kind not in ROOTS:
        raise CompareError("Unsupported client format.")
    if not isinstance(text, str):
        raise CompareError("Expected configuration text.")
    try:
        if len(text.encode("utf-8")) > core.LIMIT:
            raise CompareError("Configuration exceeds the size limit.")
    except UnicodeError:
        raise CompareError("Configuration must be valid UTF-8.") from None
    if core.SECRET.search(text):
        raise CompareError("Possible credential pattern; review the files locally.")
    try:
        if kind == "codex":
            config = tomllib.loads(text)
        else:
            normalized = core._normalize_jsonc(text) if kind == "vscode" else text
            config = core._parse_strict_json(normalized)
    except (ValueError, RecursionError):
        raise CompareError("Invalid or ambiguous configuration syntax.") from None
    root = ROOTS[kind]
    if (not isinstance(config, dict) or root not in config
            or not isinstance(config[root], dict)
            or any(other in config for other in set(ROOTS.values()) - {root})):
        raise CompareError("Expected exactly one supported MCP server mapping.")
    # Scope exclusions do not override the credential screen. Otherwise an
    # escaped recognized marker could turn the raw-file refusal into a match.
    if core._contains_decoded_secret({key: value for key, value in config.items() if key != root}):
        raise CompareError("Possible credential pattern; review the files locally.")
    servers = config[root]
    if len(servers) > MAX_SERVERS:
        raise CompareError("Server count exceeds the comparison limit.")
    for name in servers:
        if (not isinstance(name, str) or len(name) > MAX_NAME
                or not convert.SERVER_NAME.fullmatch(name) or core.SECRET.search(name)):
            raise CompareError("Unsupported or potentially sensitive server name.")
    return servers, len(config) - 1


def _string_map(entry, field):
    value = entry.get(field, {})
    if not isinstance(value, dict):
        raise EntryError("invalid-string-map")
    # Keep keys and values in memory only. Do not equate different literal
    # environment or header key spellings or try to resolve placeholders.
    return {convert._portable_text(key): convert._portable_text(item, allow_empty=True)
            for key, item in value.items()}


def _entry(entry, kind):
    if not isinstance(entry, dict):
        raise EntryError("invalid-server-entry")
    command, url = "command" in entry, "url" in entry
    if command == url:
        raise EntryError("ambiguous-transport")
    transport = "stdio" if command else "http"
    header_field = "http_headers" if kind == "codex" else "headers"
    allowed = {"command", "args", "env"} if command else {"url", header_field}
    if kind != "codex":
        allowed.add("type")
        # Claude's existing portable converter recognizes implicit stdio.
        # VS Code comparison requires an explicit transport.
        declared = entry.get("type", "stdio" if kind == "claude" else None)
        if declared != transport:
            raise EntryError("unsupported-or-mismatched-transport")
    if set(entry) - allowed:
        raise EntryError("unsupported-client-specific-fields")
    try:
        if command:
            args = entry.get("args", [])
            if not isinstance(args, list):
                raise EntryError("invalid-arguments")
            return {"transport": transport,
                    "command": convert._portable_text(entry["command"]),
                    "args": [convert._portable_text(arg, allow_empty=True) for arg in args],
                    "env": _string_map(entry, "env")}
        return {"transport": transport, "url": convert._http_url(entry["url"]),
                "headers": _string_map(entry, header_field)}
    except convert.ConversionError:
        raise EntryError("unsupported-literal-value") from None


def compare(reference, target, source_kind, target_kind, *, allow_target_extra=False):
    """Compare normalized literal fields, without returning their actual values."""
    if type(allow_target_extra) is not bool:
        raise CompareError("Extra-target-server option must be a boolean.")
    source, source_other = _load(reference, source_kind)
    destination, target_other = _load(target, target_kind)
    rows = []
    for name in sorted(source.keys() | destination.keys()):
        row = {"server": name, "status": None, "fields": [], "issues": []}
        if name not in source:
            if core._contains_decoded_secret(destination[name]):
                raise CompareError("Possible credential pattern; review the files locally.")
            row["status"] = "ignored-extra" if allow_target_extra else "extra-target"
            rows.append(row)
            continue
        normalized = {}
        for side, entries, kind in (("reference", source, source_kind),
                                     ("target", destination, target_kind)):
            if name in entries:
                try:
                    normalized[side] = _entry(entries[name], kind)
                except EntryError as exc:
                    row["issues"].append({"side": side, "reason": str(exc)})
        if row["issues"]:
            row["status"] = "unassessed"
        elif name not in destination:
            row["status"] = "missing-target"
        else:
            left, right = normalized["reference"], normalized["target"]
            # Comparing command with URL would be misleading. A transport
            # change alone is a sufficient, explicit difference.
            if left["transport"] != right["transport"]:
                row["fields"] = ["transport"]
            else:
                row["fields"] = [field for field in ("command", "args", "env", "url", "headers")
                                 if field in left and left[field] != right[field]]
            row["status"] = "different" if row["fields"] else "matching"
        rows.append(row)

    summary = {status.replace("-", "_"): sum(row["status"] == status for row in rows)
               for status in ("matching", "different", "missing-target", "extra-target",
                              "ignored-extra", "unassessed")}
    complete = summary["unassessed"] == 0
    drift = any(summary[key] for key in ("different", "missing_target", "extra_target"))
    return {"format": FORMAT,
            "status": "incomplete" if not complete else "drift" if drift else "match",
            "coverage_complete": complete, "has_confirmed_drift": drift,
            "scope": "reference-server-subset" if allow_target_extra else "exact-server-set",
            "reference_client": source_kind, "target_client": target_kind,
            "reference_servers": len(source), "target_servers": len(destination),
            "ignored_top_level_settings": {"reference": source_other, "target": target_other},
            "summary": summary, "servers": rows, "notice": NOTICE}


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__)
    parser.add_argument("--from", dest="source_kind", choices=FORMATS, required=True,
                        help="Client format of the desired reference")
    parser.add_argument("--to", dest="target_kind", choices=FORMATS, required=True,
                        help="Client format of the current target")
    parser.add_argument("--allow-target-extra", action="store_true",
                        help="Compare only reference server names; report target-only names as ignored")
    parser.add_argument("reference", help="Explicit desired UTF-8 configuration")
    parser.add_argument("target", help="Explicit current UTF-8 configuration")
    args = parser.parse_args(argv)
    try:
        # Keep raw path spellings until both selections pass the lexical
        # Windows boundary; even a target refusal must precede reference I/O.
        if (core._explicit_windows_namespace(args.reference)
                or core._explicit_windows_namespace(args.target)):
            raise CompareError("Choose local input files for comparison.")
        reference = gate._read(Path(args.reference), core.LIMIT).decode("utf-8-sig")
        target = gate._read(Path(args.target), core.LIMIT).decode("utf-8-sig")
        result = compare(reference, target, args.source_kind, args.target_kind,
                         allow_target_extra=args.allow_target_extra)
    except (CompareError, gate.GateError) as exc:
        print("ConfigWard compare: " + str(exc), file=sys.stderr)
        return 2
    except (OSError, UnicodeError, RecursionError, ValueError):
        print("ConfigWard compare: could not read or compare the selected files.", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return {"match": 0, "drift": 1, "incomplete": 2}[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
