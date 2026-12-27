"""Supervised, copy-only repair of strict JSON configuration trailing commas."""

import argparse
import hashlib
import os
from pathlib import Path
import sys
import tempfile

import configward as core
import configward_doctor as doctor
import configward_quality_gate as gate
import configward_risk as risk
import configward_workflow as workflow


FORMAT = "configward-repair-preview-v1"
RESULT_FORMAT = "configward-repair-result-v1"
BOM = b"\xef\xbb\xbf"
NOTICE = ("Supported repair: remove only trailing commas outside strings in strict JSON. "
          "Candidates must pass supported configuration checks and complete MCP risk review "
          "without findings. These static checks do not prove safety or client compatibility. "
          "Only an explicitly approved new copy may be created; the original is never changed. "
          "No commands, agents, network requests or MCP servers are launched. "
          "Use trusted local directories and review the copy before any manual installation.")


class RepairError(ValueError):
    """Expected repair error without paths or source values."""


def _digest(raw):
    return hashlib.sha256(raw).hexdigest()


def _paths(source, destination):
    def canonical(path):
        item = Path(path).absolute()
        try:
            parent = item.parent.resolve(strict=True)
        except RuntimeError:
            # Python 3.11/3.12 report cyclic ancestors as RuntimeError.
            # Preserve the redacted repair error boundary (also used by Assist).
            raise RepairError("Select an existing trusted parent directory.") from None
        if not parent.is_dir():
            raise RepairError("Select an existing trusted parent directory.")
        return parent / item.name

    original = canonical(source)
    target = canonical(destination)
    kind = core._configuration_kind(original)
    if kind not in ("json", "gemini"):
        raise RepairError("Select a supported strict JSON configuration file.")
    if target.name != original.name or core._configuration_kind(target) != kind:
        raise RepairError("The new copy must have the same supported filename and configuration kind.")
    if os.path.normcase(str(original)) == os.path.normcase(str(target)):
        raise RepairError("Select a separate destination, never the original file.")
    return original, target, kind


def _inspection(path, kind, text):
    findings = tuple(core._inspect_content(text, path.name, kind, path.name))
    return core._Inspection(path.name, kind, findings, text)


def _codes(inspection):
    return sorted({finding.code for finding in inspection.findings})


def _risk(inspection):
    """Project the shared Risk report for a single exact in-memory snapshot."""
    return risk._review_inspections([inspection], codes_only=True)


def _build(source, destination):
    original, target, kind = _paths(source, destination)
    raw = gate._read(original, core.LIMIT)
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeError:
        raise RepairError("Expected UTF-8 configuration.") from None
    initial = _inspection(original, kind, text)
    initial_codes = _codes(initial)
    report = {
        "format": FORMAT,
        "operation": "remove_trailing_commas",
        "filename": original.name,
        "kind": kind,
        "source_sha256": _digest(raw),
        "source_bytes": len(raw),
        "source_codes": initial_codes,
        "status": "blocked",
        "reasons": [],
        "edits": [],
        "candidate_sha256": None,
        "candidate_bytes": None,
        "candidate_codes": [],
        "risk_review": None,
        "approval_sha256": None,
        "notice": NOTICE,
    }

    def blocked(reason):
        report["reasons"].append(reason)
        return report, None, target

    if "SECRET" in initial_codes:
        return blocked("possible-credential")
    if initial_codes != ["SYNTAX"]:
        if not initial_codes:
            report["risk_review"] = _risk(initial)
            if (report["risk_review"]["coverage_complete"]
                    and not report["risk_review"]["codes"]):
                report["status"] = "no-repair-needed"
                return report, None, target
        return blocked("manual-review-required")

    # Reuse Doctor's narrowly scoped candidate detection. Never try to fix
    # ambiguous duplicate keys, comments or missing values by guessing.
    offsets = doctor._trailing_comma_offsets(text)
    if not offsets:
        return blocked("no-supported-repair")
    try:
        repaired, coordinates = doctor._apply_comma_offsets(text, offsets)
    except ValueError:
        raise RepairError("Invalid repair coordinates.") from None
    candidate = (BOM if raw.startswith(BOM) else b"") + repaired.encode("utf-8")
    if len(raw) - len(candidate) != len(offsets):
        raise RepairError("Candidate violates the comma-only repair invariant.")

    report["edits"] = [{"line": line, "column": column}
                       for line, column in coordinates]
    checked = _inspection(target, kind, repaired)
    report["candidate_codes"] = _codes(checked)
    report["risk_review"] = _risk(checked)
    report["candidate_sha256"] = _digest(candidate)
    report["candidate_bytes"] = len(candidate)
    if report["candidate_codes"]:
        return blocked("candidate-has-configuration-findings")
    if not report["risk_review"]["coverage_complete"]:
        return blocked("candidate-risk-review-incomplete")
    if report["risk_review"]["codes"]:
        return blocked("candidate-has-risk-findings")

    report["status"] = "ready-for-review"
    # Exact paths are included only in the local digest, not displayed.
    report["approval_sha256"] = _digest(workflow._encode({
        "source": str(original), "destination": str(target), "preview": report,
    }, canonical=True).encode("ascii"))
    return report, candidate, target


def _destination_check(output):
    """Observe only a directory entry, without following the final symlink.

    Advisory outside the approval digest; export independently publishes
    exclusively, and verification may legitimately use an occupied path.
    """
    try:
        output.lstat()
    except FileNotFoundError:
        return "not-present"
    except OSError:
        return "unknown"
    return "occupied"


def preview(source, destination):
    report, _, target = _build(source, destination)
    report["destination_check"] = _destination_check(target)
    return report


def _approved(source, destination, approval):
    report, candidate, target = _build(source, destination)
    if (report["status"] != "ready-for-review"
            or approval != report["approval_sha256"]):
        raise RepairError("No matching approved repair; review a fresh preview.")
    return report, candidate, target


def _result(report, operation):
    return {
        "format": RESULT_FORMAT,
        "operation": operation,
        "status": "verified-copy",
        "approval_sha256": report["approval_sha256"],
        "source_sha256": report["source_sha256"],
        "candidate_sha256": report["candidate_sha256"],
        "candidate_bytes": report["candidate_bytes"],
        "removed_commas": len(report["edits"]),
        "notice": NOTICE,
    }


def _verify_bytes(target, candidate):
    observed = gate._read(target, core.LIMIT)
    if observed != candidate:
        raise RepairError("Selected copy differs from the approved candidate.")


def _publish_copy(target, candidate):
    """Stage, verify and publish exact bytes without replacing an existing file."""
    fd, name = tempfile.mkstemp(prefix=".configward-heal-", dir=target.parent)
    staged = Path(name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(candidate)
            stream.flush()
            os.fsync(stream.fileno())
        _verify_bytes(staged, candidate)
        try:
            if os.name == "nt":
                # Windows rename refuses an existing destination.
                os.rename(staged, target)
            else:
                # The new directory entry becomes visible only if its name is free.
                os.link(staged, target)
        except FileExistsError:
            raise RepairError("Destination already exists; choose a new copy path.") from None
    finally:
        # After POSIX publication, remove the staging link before the
        # single-link reader verifies the published file. Windows moved it.
        staged.unlink(missing_ok=True)
    _verify_bytes(target, candidate)


def export(source, destination, *, approval):
    """Create only a new, exclusive output file after revalidating the approval."""
    report, candidate, target = _approved(source, destination, approval)
    _publish_copy(target, candidate)
    return _result(report, "export")


def verify(source, destination, *, approval):
    """Rebuild the approved candidate from current input and verify the copy."""
    report, candidate, target = _approved(source, destination, approval)
    _verify_bytes(target, candidate)
    return _result(report, "verify")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    help_text = {
        "preview": "Read-only preview; writes no files.",
        "export": "Create a new copy only after explicit approval.",
        "verify": "Read-only verification of the approved copy.",
    }
    for name, summary in help_text.items():
        command = commands.add_parser(name, help=summary, description=summary)
        command.add_argument("source", help="Explicit supported strict JSON configuration")
        command.add_argument("destination", help={
            "preview": "Proposed separate copy path, same configuration filename; no write",
            "export": "New copy path, same configuration filename; must not exist",
            "verify": "Existing approved copy, same configuration filename; no write",
        }[name])
        if name != "preview":
            command.add_argument("--approve", required=True, help="Reviewed repair preview digest")
    args = parser.parse_args(argv)
    try:
        if args.command == "preview":
            report = preview(args.source, args.destination)
        elif args.command == "export":
            report = export(args.source, args.destination, approval=args.approve)
        else:
            report = verify(args.source, args.destination, approval=args.approve)
        workflow._write_json(report)
    except (RepairError, gate.GateError) as exc:
        print("Self-healing: " + str(exc), file=sys.stderr)
        return 2
    except (OSError, ValueError, UnicodeError, RecursionError, TypeError):
        print("Self-healing: could not process the selected input or verify the new copy.", file=sys.stderr)
        return 2
    return int(report["status"] == "blocked")


if __name__ == "__main__":
    raise SystemExit(main())
