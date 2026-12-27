"""Read-only diagnostic guidance and conservative repair plans for ConfigWard."""

import argparse
from dataclasses import asdict, dataclass
import json
import sys
from pathlib import PurePosixPath

from configward import (INPUT_KINDS, __version__, _InputKindError,
                        _inspect_content, _inspect_files, _inspections_with_coverage,
                        _physical_line_starts, _position_at, _stdout_can_encode)


@dataclass(frozen=True)
class Rule:
    title: str
    cause: str
    action: str


RULES = {
    "SIZE": Rule("Inspection limit", "The file exceeds the 1 MB inspection limit.",
                 "Inspect the full file locally with an appropriate tool. Do not truncate a configuration to pass this check."),
    "READ": Rule("Unreadable configuration", "The file could not be read as a stable regular UTF-8 file.",
                 "Check file permissions, encoding and whether the file is linked or changing. Use a reviewed stable UTF-8 copy; do not broaden permissions unnecessarily."),
    "EMPTY": Rule("Empty configuration", "There is no non-whitespace content.",
                  "Restore the intended content from version control or write the minimal configuration required by your client."),
    "SECRET": Rule("Possible embedded credential", "A recognized credential pattern was found.",
                   "Do not share the value. If real, rotate it using the provider's official process and use supported secret references."),
    "SKILL_HEADER": Rule("Missing skill front matter", "The required opening or closing delimiter was not recognized.",
                         "Review the Agent Skills format. Add the intended front matter between delimiter lines and retain the instructions."),
    "SKILL_FIELD": Rule("Missing skill metadata", "A required name or description appears empty or missing.",
                        "Provide a meaningful skill name and description. Review the client's metadata requirements; do not invent a description automatically."),
    "JSON_DUPLICATE_KEY": Rule("Ambiguous JSON object key", "A JSON object defines the same decoded key more than once.",
                                "Compare the repeated values and retain the intended one after review. Do not automatically choose the first or last value."),
    "SYNTAX": Rule("Invalid configuration syntax", "The JSON, JSONC or TOML could not be parsed within the inspection limits.",
                   "Inspect the reported location and use the correct client format. A comma-only repair plan may be available for strict JSON."),
    "OBJECT": Rule("Invalid top-level value", "The parsed configuration is not an object or TOML table.",
                   "Restore the object/table expected by the target client. Do not guess where existing values belong."),
    "SERVER_MAP_CONFLICT": Rule("Conflicting MCP mappings", "Both recognized JSON server-map keys appear at the root.",
                                "Identify the correct mapping for the intended client. Compare entries manually; never discard one map blindly."),
    "SERVERS": Rule("Missing or invalid server map", "The recognized MCP server mapping is absent or not an object.",
                    "Check the target client's configuration schema and use its expected mapping. Preserve unrelated settings."),
    "ENTRY": Rule("Invalid server entry", "A server entry is not an object/table.",
                  "Replace the malformed entry with the intended server definition from trusted documentation."),
    "TRANSPORT_VALUE": Rule("Invalid transport value", "A command or URL is not a nonempty string.",
                            "Supply the intended executable or endpoint as a string. Verify it independently before enabling the server."),
    "TRANSPORT": Rule("Missing recognized transport", "No supported nonempty command or URL was found.",
                      "Consult the client's supported transport options. Select the intended transport; do not run unknown commands to discover it."),
    "ARGS": Rule("Invalid argument list", "The args property is not an array of strings.",
                 "Review each intended argument. Use a string array; do not blindly stringify numbers or split a shell command."),
    "MAPPING": Rule("Invalid mapping shape", "An environment or header field is not an object/table.",
                    "Use the client-supported key/value mapping. Keep credentials outside shared configuration where supported."),
    "CODEX_OPTION_TYPE": Rule("Invalid Codex MCP policy option", "A documented Codex MCP boolean or tool list has the wrong type.",
                              "Review the named field in the Codex configuration reference. Use TOML booleans or arrays of strings as appropriate; do not broaden tool access to make a scan pass."),
    "CODEX_CONNECTION_TYPE": Rule("Invalid Codex MCP connection option", "A documented environment or HTTP connection field has the wrong type.",
                                  "Review the named field in the Codex configuration reference. Use the documented string, string-valued table, or environment name/source list for the reported field; do not resolve credentials, run helpers, or automatically convert values."),
    "VSCODE_SANDBOX_TYPE": Rule("Invalid VS Code MCP sandbox option", "A recognized editor sandbox setting has the wrong type.",
                               "Review the named field in the VS Code MCP configuration reference. Preserve the intended restrictions; do not broaden access or infer that the sandbox is enforced."),
    "MULTI_TRANSPORT": Rule("Ambiguous transport", "More than one recognized transport was specified.",
                            "Choose the intended transport using client documentation. Check related arguments and authentication before removing fields."),
}

UNKNOWN = Rule("Unclassified diagnostic", "This diagnostic has no registered explanation.",
               "Review the rule and client documentation manually.")
MAX_EDITS = 100


def _trailing_comma_offsets(raw):
    """Find only candidate trailing commas outside strings in strict JSON.

    Refuse comments and excessive edits. A separate complete parser check
    decides whether deleting these commas produces a valid candidate.
    """
    offsets = []
    previous = ""
    in_string = False
    i = 0
    while i < len(raw):
        char = raw[i]
        if in_string:
            if char == "\\":
                i += 2
                continue
            if char == '"':
                in_string = False
                previous = '"'
        elif char == '"':
            in_string = True
        elif raw.startswith("//", i) or raw.startswith("/*", i):
            return ()
        elif char not in " \t\r\n":
            if char == "," and previous and previous not in "[{,:":
                following = i + 1
                while following < len(raw) and raw[following] in " \t\r\n":
                    following += 1
                if following < len(raw) and raw[following] in "]}":
                    offsets.append(i)
                    if len(offsets) > MAX_EDITS:
                        return ()
            previous = char
        i += 1
    return tuple(offsets) if not in_string else ()


def _apply_comma_offsets(raw, offsets):
    """Apply distinct ordered comma offsets and return character coordinates.

    This is only a text operation. Its callers retain separate candidate
    parsing, risk, approval and publication policies.
    """
    chunks = []
    previous = 0
    for offset in offsets:
        if (type(offset) is not int or not previous <= offset < len(raw)
                or raw[offset] != ","):
            raise ValueError("Invalid repair coordinates.")
        chunks.append(raw[previous:offset])
        previous = offset + 1
    chunks.append(raw[previous:])
    line_starts = _physical_line_starts(raw)
    coordinates = [_position_at(line_starts, offset) for offset in offsets]
    return "".join(chunks), coordinates


def _repair_plan(inspection):
    """Return coordinates only, never raw input, values, or a full-file diff."""
    raw = inspection.content
    codes = {f.code for f in inspection.findings}
    if inspection.kind not in ("json", "gemini") or raw is None:
        return None
    if "SYNTAX" not in codes or "SECRET" in codes:
        return None
    offsets = _trailing_comma_offsets(raw)
    if not offsets:
        return None
    try:
        candidate, coordinates = _apply_comma_offsets(raw, offsets)
    except ValueError:
        return None
    remaining = _inspect_content(candidate, PurePosixPath(inspection.path).name,
                                 inspection.kind, inspection.path)
    remaining_codes = {f.code for f in remaining}
    if remaining_codes & {"SYNTAX", "JSON_DUPLICATE_KEY", "OBJECT", "SECRET"}:
        return None
    edits = [{"line": line, "column": column, "remove": ",", "replacement": ""}
             for line, column in coordinates]
    return {
        "path": inspection.path,
        "operation": "remove_trailing_commas",
        "status": "preview_only",
        "edits": edits,
        "remaining_codes": sorted(remaining_codes),
        "note": "The candidate passed syntax checks. Review the original text, remove only these commas, then rescan. Other findings may remain.",
    }


def diagnose(path, *, require_coverage=False, input_kind=None):
    """Inspect one snapshot per file; never expose or modify source content."""
    return _diagnose_path(path, require_coverage=require_coverage, input_kind=input_kind)


def _diagnose_path(path, *, require_coverage=False, input_kind=None, heal_hints=None):
    options = {} if heal_hints is None else {"heal_hints": heal_hints}
    if not require_coverage:
        return _diagnose_inspections(_inspect_files(path, input_kind=input_kind), **options)
    coverage = {}
    report = _diagnose_inspections(_inspections_with_coverage(path, coverage, input_kind=input_kind), **options)
    report.update(coverage)
    return report


def _diagnose_inspections(inspections, *, heal_hints=None):
    """Build the same report from explicitly supplied fresh snapshots."""
    diagnostics = []
    plans = []
    checked = 0
    for inspection in inspections:
        checked += 1
        for finding in inspection.findings:
            item = asdict(finding)
            item["guidance"] = asdict(RULES.get(finding.code, UNKNOWN))
            diagnostics.append(item)
        plan = _repair_plan(inspection)
        if plan is not None:
            plans.append(plan)
            if heal_hints is not None:
                # The hint is private presentation state, not a report field
                # or a decision to allow publication. Use the same resolved
                # snapshot's recognized filename, without another path probe.
                heal_hints.append(inspection.filename_kind in {"json", "gemini"}
                                  and not plan["remaining_codes"])
    return {
        "version": __version__,
        "files_checked": checked,
        "summary": {
            "errors": sum(d["severity"] == "error" for d in diagnostics),
            "warnings": sum(d["severity"] == "warning" for d in diagnostics),
            "repair_plans": len(plans),
        },
        "diagnostics": diagnostics,
        "repair_plans": plans,
    }


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__)
    parser.add_argument("path", nargs="?", help="Supported configuration file or directory (default: current directory)")
    parser.add_argument("--input-kind", choices=INPUT_KINDS,
                        help="Explicit parser for one selected file; never expands directory discovery")
    rule_modes = parser.add_mutually_exclusive_group()
    rule_modes.add_argument("--rule", choices=sorted(RULES), help="Explain one diagnostic code")
    rule_modes.add_argument("--list-rules", action="store_true", help="List all diagnostic explanations")
    parser.add_argument("--json", action="store_true", help="Machine-readable report")
    parser.add_argument("--strict", action="store_true", help="Fail on warnings as well as errors")
    parser.add_argument("--require-coverage", action="store_true",
                        help="Report discovery/read completeness and fail with exit 2 if incomplete")
    args = parser.parse_args(argv)
    if args.rule or args.list_rules:
        if args.input_kind is not None:
            parser.error("Rule lookup cannot be combined with --input-kind")
        if args.path is not None or args.strict or args.require_coverage:
            parser.error("Rule lookup cannot be combined with a path, --strict or --require-coverage")
        codes = [args.rule] if args.rule else sorted(RULES)
        entries = [{"code": code, **asdict(RULES[code])} for code in codes]
        if args.json:
            print(json.dumps({"rules": entries}, indent=2))
        else:
            delimiter = " — " if _stdout_can_encode(" — ") else " - "
            for entry in entries:
                print(entry["code"] + delimiter + entry["title"])
                print("  Why: " + entry["cause"])
                print("  Review: " + entry["action"])
        return 0
    heal_hints = []
    try:
        if args.input_kind is not None:
            report = _diagnose_path(args.path or ".", require_coverage=args.require_coverage,
                                    input_kind=args.input_kind, heal_hints=heal_hints)
        else:
            report = (diagnose(args.path or ".", require_coverage=True) if args.require_coverage
                      else diagnose(args.path or "."))
    except _InputKindError as exc:
        parser.error(str(exc))
    except (ValueError, OSError) as exc:
        # Filesystem exception strings may reveal absolute paths or input.
        parser.error("Expected an accessible supported file or directory")
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        for item in report["diagnostics"]:
            path = json.dumps(item["path"])
            print(f'{item["severity"].upper()} {item["code"]} {path}:{item["line"]}: {item["message"]}')
            print("  Why: " + item["guidance"]["cause"])
            print("  Review: " + item["guidance"]["action"])
        for plan in report["repair_plans"]:
            print("PREVIEW ONLY " + json.dumps(plan["path"]) + ": remove trailing commas at:")
            for edit in plan["edits"]:
                print(f'  line {edit["line"]}, column {edit["column"]}')
            if plan["remaining_codes"]:
                print("  Remaining checks: " + ", ".join(plan["remaining_codes"]))
            print("  " + plan["note"])
        # Explicit review of an arbitrary filename does not extend Heal's
        # supported-name and approval-bound export scope.
        heal_name_supported = args.input_kind is None or any(heal_hints)
        if (heal_name_supported and report.get("coverage_complete", True)
                and any(not plan["remaining_codes"] for plan in report["repair_plans"])):
            print("Optional separate-copy review: python -m configward_heal preview SOURCE DESTINATION")
            print("  Select one strict JSON file and a separate trusted existing review directory; "
                  "use the matching filename. Heal rechecks the candidate and risk and may refuse. "
                  "This Doctor plan is not approval.")
        summary = report["summary"]
        print(f'{report["files_checked"]} file(s); {summary["errors"]} error(s), '
              f'{summary["warnings"]} warning(s), {summary["repair_plans"]} repair plan(s). No files modified.')
        if args.require_coverage:
            state = "complete" if report["coverage_complete"] else "incomplete"
            print(f"Coverage {state}: {report['coverage']['files_read']}/{report['files_checked']} attempted file(s) read.")
            for issue in report["incomplete"]:
                print("UNASSESSED " + json.dumps(issue["path"]) + ": " + issue["reason"])
        elif report["files_checked"] == 0:
            print("No supported files checked; this is not a diagnosis. "
                  "Use configward --require-coverage on the same scope to check coverage.",
                  file=sys.stderr)
    if args.require_coverage and not report["coverage_complete"]:
        return 2
    return int(bool(report["summary"]["errors"] or (args.strict and report["summary"]["warnings"])))


if __name__ == "__main__":
    raise SystemExit(main())
