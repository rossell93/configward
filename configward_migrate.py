"""Prepare and verify a new Codex TOML copy from a portable Claude MCP reference."""

import argparse
import copy
import hashlib
import math
import os
from pathlib import Path
import re
import sys
import tomllib

import configward as core
import configward_compare as comparison
import configward_convert as convert
import configward_heal as heal
import configward_quality_gate as gate
import configward_workflow as workflow


PREVIEW_FORMAT = "configward-migration-preview-v1"
RESULT_FORMAT = "configward-migration-result-v1"
HEADER = re.compile(r"^[ \t]*\[mcp_servers\.([A-Za-z0-9_-]+)\][ \t]*(?:#[^\r\n]*)?\r?\n?$")
NOTICE = ("Portable Claude-to-Codex MCP migration only. Other source settings are ignored; "
          "target-only server definitions and unrelated target settings must remain unchanged. "
          "Only supported reference entries may be added or replaced. No credentials, permissions "
          "or inherited environment settings are migrated. Changed flat tables may be reformatted; "
          "their internal comments may be removed. Reports omit configuration values, but server "
          "names and exported copies may be sensitive. No original is overwritten or server run. "
          "Static checks do not prove security or actual client compatibility. Review before use.")


class MigrationError(ValueError):
    """Expected invalid or unsupported migration; no private data in errors."""


def _digest(raw):
    return hashlib.sha256(raw).hexdigest()


def _same(left, right):
    """TOML semantic equality with explicit type identity (bool is not int)."""
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(_same(left[k], right[k]) for k in left)
    if isinstance(left, list):
        return len(left) == len(right) and all(_same(a, b) for a, b in zip(left, right))
    if isinstance(left, float) and math.isnan(left):
        return math.isnan(right) and math.copysign(1.0, left) == math.copysign(1.0, right)
    return left == right


def _parse(text):
    try:
        return tomllib.loads(text)
    except (ValueError, RecursionError):
        raise MigrationError("Unsupported or ambiguous TOML layout.") from None


def _paths(reference, target, destination):
    def canonical(path):
        item = Path(path).absolute()
        try:
            parent = item.parent.resolve(strict=True)
        except RuntimeError:
            # Python 3.11/3.12 report cyclic ancestors as RuntimeError.
            raise MigrationError("Select existing trusted parent directories.") from None
        if not parent.is_dir():
            raise MigrationError("Select existing trusted parent directories.")
        return parent / item.name

    paths = tuple(canonical(path) for path in (reference, target, destination))
    if len({os.path.normcase(str(path)) for path in paths}) != 3:
        raise MigrationError("Reference, target and new copy must be separate paths.")
    if paths[2].name != paths[1].name:
        raise MigrationError("Use the existing target filename in a separate review directory.")
    return paths


def _lines(text):
    parts = text.split("\n")
    return [part + "\n" for part in parts[:-1]] + ([parts[-1]] if parts[-1] else [])


def _line_ending(text):
    return "\r\n" if "\r\n" in text and "\n" not in text.replace("\r\n", "") else "\n"


def _block(name, original_entry, replacement, lines, headers):
    """Locate one flat, unquoted server table; verify its isolated parsed meaning."""
    positions = [pos for pos, server in headers if server == name]
    if len(positions) != 1:
        raise MigrationError("Changed server requires a unique flat bare-name TOML table.")
    start = positions[0]
    # Conservative boundaries: any bracket-starting line is a possible
    # table. Unsupported multiline layouts fail isolated/full parse checks.
    end = next((pos for pos in range(start + 1, len(lines))
                if lines[pos].lstrip(" \t").startswith("[")), len(lines))
    # Preserve blank lines and comments at the boundary with the next table.
    while end > start + 1:
        line = lines[end - 1].strip()
        if line and not line.startswith("#"):
            break
        end -= 1
    original = _parse("".join(lines[start:end]))
    if not _same(original, {"mcp_servers": {name: original_entry}}):
        raise MigrationError("Changed server table is not an isolated supported flat table.")
    newline = "\r\n" if lines[start].endswith("\r\n") else "\n"
    return start, end, replacement.replace("\n", newline)


def candidate_text(reference, target):
    """Return a redacted report and candidate text without touching any files."""
    # The comparator and converter share strict, bounded parsing and the
    # portable conversion policy. Nonempty env/header maps remain prohibited.
    before = _parse(target)
    comparison_target = target
    if "mcp_servers" not in before:
        # Represent a fresh Codex file as an empty mapping for this migration
        # comparison only. The standalone comparer still requires a mapping.
        newline = _line_ending(target)
        comparison_target = target + newline * 2 + "[mcp_servers]" + newline
        expected_empty = copy.deepcopy(before)
        expected_empty["mcp_servers"] = {}
        if not _same(_parse(comparison_target), expected_empty):
            raise MigrationError("Could not isolate an empty target MCP mapping.")
    initial = comparison.compare(reference, comparison_target, "claude", "codex",
                                 allow_target_extra=True)
    if not initial["coverage_complete"]:
        raise MigrationError("Selected server comparison is incomplete; manual review required.")
    current = before.get("mcp_servers", {})
    converted = _parse(convert.convert_config(reference, "claude", "codex",
                                               mcp_only=True))["mcp_servers"]
    # Replacing a target entry must not silently remove settings beyond
    # the existing converter's portable subset.
    for name in converted.keys() & current.keys():
        convert._portable_entry(name, current[name], "codex")

    changes = [row for row in initial["servers"]
               if row["status"] in ("missing-target", "different")]
    report = {
        "format": PREVIEW_FORMAT,
        "status": "no-change" if not changes else "ready-for-review",
        "changes": [{"server": row["server"],
                     "action": "add" if row["status"] == "missing-target" else "replace",
                     "fields": row["fields"]} for row in changes],
        "matching_servers": initial["summary"]["matching"],
        "preserved_target_only_servers": initial["summary"]["ignored_extra"],
        "ignored_source_settings": initial["ignored_top_level_settings"]["reference"],
        "preserved_target_settings": initial["ignored_top_level_settings"]["target"],
        "notice": NOTICE,
    }
    if not changes:
        return report, target

    # Refuse ambiguous multiline string boundaries anywhere in a file that
    # will be spliced. Even a delimiter in a comment can conservatively block.
    if '"""' in target or "'''" in target:
        raise MigrationError("Multiline TOML string delimiters require manual migration.")

    lines = _lines(target)
    headers = [(pos, match.group(1)) for pos, line in enumerate(lines)
               if (match := HEADER.fullmatch(line))]
    expected = copy.deepcopy(before)
    expected.setdefault("mcp_servers", {})
    replacements, additions = [], []
    for row in changes:
        name = row["server"]
        # The complete converter already validated every reference entry.
        # Reuse its parsed output and renderer rather than re-encoding each
        # source entry and invoking the parser/converter again.
        fragment = convert._render_codex({name: converted[name]})
        expected["mcp_servers"][name] = converted[name]
        if name in current:
            replacements.append(_block(name, current[name], fragment, lines, headers))
        else:
            additions.append(fragment)
    last = len(lines)
    for start, end, replacement in sorted(replacements, reverse=True):
        if end > last:
            raise MigrationError("Overlapping changed server tables require manual migration.")
        lines[start:end] = [replacement]
        last = start
    candidate = "".join(lines)
    if additions:
        newline = _line_ending(target)
        if candidate and not candidate.endswith("\n"):
            candidate += newline
        if candidate and not candidate.endswith(newline * 2):
            candidate += newline
        candidate += ("\n".join(additions)).replace("\n", newline)

    if len(candidate.encode("utf-8")) > core.LIMIT:
        raise MigrationError("Prepared candidate exceeds the configuration size limit.")
    # Parse the complete output and require exactly the expected full
    # document, not merely a match of selected server fields.
    if not _same(_parse(candidate), expected):
        raise MigrationError("Candidate would change unrelated TOML values or is ambiguous.")
    verified = comparison.compare(reference, candidate, "claude", "codex",
                                  allow_target_extra=True)
    if verified["status"] != "match":
        raise MigrationError("Candidate does not match the portable reference.")
    findings = core._inspect_content(candidate, "config.toml", "toml", "config.toml")
    if findings:
        raise MigrationError("Candidate has supported configuration findings; review manually.")
    report["verification"] = {"reference_matches": verified["summary"]["matching"],
                              "full_toml_values_preserved_except_changes": True,
                              "configuration_findings": 0}
    return report, candidate


def _build(reference, target, destination):
    reference, target, destination = _paths(reference, target, destination)
    ref_raw = gate._read(reference, core.LIMIT)
    target_raw = gate._read(target, core.LIMIT)
    try:
        report, text = candidate_text(ref_raw.decode("utf-8-sig"), target_raw.decode("utf-8-sig"))
    except UnicodeError:
        raise MigrationError("Expected UTF-8 input files.") from None
    candidate = (heal.BOM if target_raw.startswith(heal.BOM) else b"") + text.encode("utf-8")
    if len(candidate) > core.LIMIT:
        raise MigrationError("Prepared candidate exceeds the configuration size limit.")
    report.update(reference_sha256=_digest(ref_raw), target_sha256=_digest(target_raw),
                  candidate_sha256=_digest(candidate), candidate_bytes=len(candidate),
                  approval_sha256=None)
    if report["status"] == "ready-for-review":
        report["approval_sha256"] = _digest(workflow._encode({
            "reference": str(reference), "target": str(target), "destination": str(destination),
            "preview": report,
        }, canonical=True).encode("ascii"))
    return report, candidate, destination


def preview(reference, target, destination):
    report, _, output = _build(reference, target, destination)
    # A point-in-time directory-entry observation only: do not read an
    # existing output or follow its final symlink. Keep this advisory outside
    # the approval digest so the approved copy can be verified after export.
    try:
        output.lstat()
    except FileNotFoundError:
        report["destination_check"] = "not-present"
    except OSError:
        report["destination_check"] = "unknown"
    else:
        report["destination_check"] = "occupied"
    return report


def _approved(reference, target, destination, approval):
    report, candidate, output = _build(reference, target, destination)
    if report["status"] != "ready-for-review" or report["approval_sha256"] != approval:
        raise MigrationError("No matching approved migration; review a fresh preview.")
    return report, candidate, output


def _result(report, action):
    return {"format": RESULT_FORMAT, "operation": action, "status": "verified-copy",
            "approval_sha256": report["approval_sha256"],
            "reference_sha256": report["reference_sha256"],
            "target_sha256": report["target_sha256"],
            "candidate_sha256": report["candidate_sha256"],
            "candidate_bytes": report["candidate_bytes"],
            "changed_servers": len(report["changes"]), "notice": NOTICE}


def export(reference, target, destination, *, approval):
    report, candidate, output = _approved(reference, target, destination, approval)
    heal._publish_copy(output, candidate)
    return _result(report, "export")


def verify(reference, target, destination, *, approval):
    report, candidate, output = _approved(reference, target, destination, approval)
    heal._verify_bytes(output, candidate)
    return _result(report, "verify")


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    help_text = {
        "preview": "Read-only preview; writes no files.",
        "export": "Create a new copy only after explicit approval.",
        "verify": "Read-only verification of the approved copy.",
    }
    for action, summary in help_text.items():
        command = sub.add_parser(action, help=summary, description=summary)
        command.add_argument("reference", type=Path, help="Desired portable Claude strict JSON")
        command.add_argument("target", type=Path, help="Existing Codex TOML")
        command.add_argument("destination", type=Path, help={
            "preview": "Proposed separate copy path, same target filename; no write",
            "export": "New copy path, same target filename; must not exist",
            "verify": "Existing approved copy, same target filename; no write",
        }[action])
        if action != "preview":
            command.add_argument("--approve", required=True, help="Reviewed migration preview digest")
    args = parser.parse_args(argv)
    try:
        paths = (args.reference, args.target, args.destination)
        if args.action == "preview":
            report = preview(*paths)
        elif args.action == "export":
            report = export(*paths, approval=args.approve)
        else:
            report = verify(*paths, approval=args.approve)
        workflow._write_json(report)
    except (MigrationError, comparison.CompareError, convert.ConversionError,
            gate.GateError, heal.RepairError) as exc:
        print("ConfigWard migrate: " + str(exc), file=sys.stderr)
        return 2
    except (OSError, UnicodeError, ValueError, RecursionError, TypeError):
        print("ConfigWard migrate: could not process the selected migration.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
