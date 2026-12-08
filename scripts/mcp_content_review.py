"""Local-only, bounded text review. Not a network service or an MCP tool."""

import argparse
import json
from pathlib import PurePosixPath
import sys
from types import MappingProxyType

import configward as core
import configward_doctor as doctor
import configward_mcp as local
import configward_risk as risk


MAX_CONTENT_BYTES = 16_384
FORMATS = MappingProxyType({
    "mcp-json": ".mcp.json",
    "codex-toml": ".codex/config.toml",
    "vscode-jsonc": ".vscode/mcp.json",
    "instructions": "AGENTS.md",
})
OPERATIONS = ("scan", "doctor", "risk", "context")
NOTICE = ("Local-only static review. Output excludes source text, server names and values. "
          "Findings and counts can still reveal information; absence of findings is not a safety guarantee.")


class _ContentScope:
    def __init__(self, path, content, size):
        self._path = path
        self._content = content
        self._size = size

    def read(self, path):
        if path != self._path:
            raise local.ScopeError("Only the selected in-memory content is available.")
        relative = PurePosixPath(self._path)
        return relative, core._configuration_kind(relative), self._content, self._size


def _code(value, catalog):
    if value not in catalog:
        raise local.ScopeError("Review returned an unrecognized diagnostic code.")
    return value


def inspect_content(kind, content, operation):
    """Review explicitly supplied UTF-8 text; never interpret it as a path or URL."""
    if not isinstance(kind, str) or kind not in FORMATS:
        raise local.ScopeError("Select a supported content format.")
    if not isinstance(operation, str) or operation not in OPERATIONS:
        raise local.ScopeError("Select a supported review operation.")
    if (operation == "context" and kind != "instructions" or
            operation == "risk" and kind == "instructions"):
        raise local.ScopeError("This operation is not supported for the selected format.")
    if not isinstance(content, str) or len(content) > MAX_CONTENT_BYTES:
        raise local.ScopeError("Invalid or oversized local input.")
    try:
        size = len(content.encode("utf-8"))
    except UnicodeError:
        raise local.ScopeError("Invalid or oversized local input.") from None
    if size > MAX_CONTENT_BYTES:
        raise local.ScopeError("Invalid or oversized local input.")

    path = FORMATS[kind]
    scope = _ContentScope(path, content, size)
    result = {"input_scope": "local-content-only", "format": kind,
              "operation": operation, "bytes": size, "notice": NOTICE}
    if operation == "context":
        report = local.review_context(scope, path)
        for field in ("characters", "lines", "token_proxy", "duplicate_groups", "repeated_paragraph_bytes"):
            result[field] = report[field]
        return result

    if operation == "risk":
        report = local.review_risk(scope, path)
        catalog = risk.RULES
        result.update(coverage_complete=report["coverage_complete"],
                      servers_analyzed=report["servers_analyzed"])
    else:
        report = local.scan(scope, path, explain=operation == "doctor")
        catalog = doctor.RULES
    # Project an explicit result schema; never forward engine messages, raw
    # paths, guidance, or a future string-valued report field by default.
    result.update(finding_count=report["finding_count"],
                  omitted_findings=report["omitted_findings"],
                  summary={key: report["summary"][key] for key in
                           (risk.LEVELS if operation == "risk" else ("errors", "warnings"))},
                  findings=[{"code": _code(row["code"], catalog),
                             "severity": row["severity"], "line": row["line"],
                             **({"server_ordinal": row["server_ordinal"]} if operation == "risk" else {})}
                            for row in report["findings"]])
    if operation == "doctor":
        plan = report["repair_preview"]
        result["repair_preview"] = None if plan is None else {
            "operation": "remove_trailing_commas", "status": "preview_only",
            "edits": [{"line": edit["line"], "column": edit["column"]} for edit in plan["edits"]],
            "omitted_edits": plan["omitted_edits"],
            "remaining_codes": [_code(code, doctor.RULES) for code in plan["remaining_codes"]],
        }
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("format", choices=tuple(FORMATS))
    parser.add_argument("operation", choices=OPERATIONS)
    args = parser.parse_args(argv)
    try:
        data = sys.stdin.buffer.read(MAX_CONTENT_BYTES + 1)
        if len(data) > MAX_CONTENT_BYTES:
            raise local.ScopeError("Invalid or oversized local input.")
        result = inspect_content(args.format, data.decode("utf-8"), args.operation)
    except (OSError, UnicodeError, ValueError, RecursionError):
        print("ConfigWard content review: Invalid or oversized local input.", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=True, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
