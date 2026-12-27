"""Select the smallest applicable local review or supervised preview."""

import argparse
from pathlib import Path
import sys

import configward as core
import configward_quality_gate as gate
import configward_workflow as workflow


SPEC_FORMAT = "configward-assist-request-v1"
REPORT_FORMAT = "configward-assist-report-v1"
MAX_REQUEST_BYTES = 64_000
CLIENTS = ("claude", "codex", "vscode")
KINDS = ("json", "jsonc", "toml", "gemini")
FIELDS = {
    "review": ("file", "checks"),
    "reconcile": ("reference", "target", "from", "to", "allow_target_extra", "copy"),
    "repair": ("file", "copy"),
    "advisory": ("plan", "policy", "spec"),
    "quality": ("policy", "evidence", "revision", "reports", "workflow"),
}
NOTICE = ("Explicit goal selection, not free-text intent inference or autonomous development. "
          "Only the selected local checks or supervised preview run. No model invocation, "
          "memory retrieval, source edit, copy export, evidence sealing, test execution or "
          "workflow advancement occurs. A clear result covers only the requested checks. "
          "Nested reports retain their original scope, limits and approval requirements. "
          "Advisory previews include private task text, context and executable paths; "
          "other reports may include server names, filenames or check IDs. Review locally.")


class AssistError(ValueError):
    """Invalid or unsupported request without private input values."""


def _path(value):
    if (not isinstance(value, str) or not value.strip() or len(value) > 4096
            or "\x00" in value or core.SECRET.search(value)
            or core._explicit_windows_namespace(value)
            or not Path(value).is_absolute()):
        raise AssistError("Use explicit absolute local paths in the request.")
    return Path(value)


def _choice(value, choices, label):
    if not isinstance(value, str) or value not in choices:
        raise AssistError("Unsupported " + label + ".")
    return value


def validate(request):
    if not isinstance(request, dict) or request.get("format") != SPEC_FORMAT:
        raise AssistError("Unsupported task request format.")
    goal = _choice(request.get("goal"), FIELDS, "goal")
    fields = ("format", "goal", *FIELDS[goal])
    if goal == "review" and "input_kind" in request:
        fields += ("input_kind",)
    workflow._fields(request, fields, "Task request")
    if goal == "review":
        _path(request["file"])
        _choice(request["checks"], ("diagnosis", "risk", "both"), "review scope")
        if "input_kind" in request:
            _choice(request["input_kind"], core.INPUT_KINDS, "explicit input kind")
    elif goal == "reconcile":
        _path(request["reference"])
        _path(request["target"])
        _choice(request["from"], CLIENTS, "reference client")
        _choice(request["to"], CLIENTS, "target client")
        if type(request["allow_target_extra"]) is not bool:
            raise AssistError("Choose whether additional target servers are out of scope.")
        if request["copy"] is not None:
            _path(request["copy"])
    elif goal == "repair":
        _path(request["file"])
        _path(request["copy"])
    elif goal == "advisory":
        for key in ("plan", "policy", "spec"):
            _path(request[key])
    elif goal == "quality":
        _path(request["policy"])
        _path(request["evidence"])
        gate._hex(request["revision"], (40, 64), "Revision")
        reports = request["reports"]
        if not isinstance(reports, dict) or len(reports) > gate.MAX_CHECKS:
            raise AssistError("Select up to sixteen named test reports.")
        for identifier, path in reports.items():
            gate._id(identifier)
            _path(path)
        if request["workflow"] is not None:
            _path(request["workflow"])
    return goal


def _report(goal, tools, reason, status, result=None):
    return {"format": REPORT_FORMAT, "goal": goal, "tools": tools,
            "reason": reason, "status": status, "result": result, "notice": NOTICE}


def _copy_report(goal, tools, reason, status, result):
    """Expose the next supervised step without changing the native report."""
    report = _report(goal, tools, reason, status, result)
    if status == "ready-for-review":
        report["next_step"] = {
            "not-present": "review-candidate",
            "occupied": "choose-new-path-or-verify-approved-copy",
        }.get(result.get("destination_check"), "check-destination-access")
    elif status == "clear-within-scope":
        report["next_step"] = "no-copy-needed"
    else:
        report["next_step"] = "manual-review"
    return report


def _blocked_copy_report(goal, reason, next_step):
    report = _report(goal, [], reason, "blocked")
    report["next_step"] = next_step
    return report


def _inspection(path, *, input_kind=None):
    if input_kind is not None:
        # Keep the explicit selection, resolved-name checks and guarded read
        # shared with Scanner/Doctor/Risk. Never fall back to discovery or
        # use an unreadable snapshot as a clear diagnosis.
        try:
            inspections = tuple(core._inspect_files(path, input_kind=input_kind))
        except (ValueError, OSError):
            raise AssistError("Select one accessible local configuration file with a matching input kind.") from None
        if len(inspections) != 1 or inspections[0].content is None:
            raise AssistError("Selected configuration file could not be read.")
        return inspections[0]
    kind = core._configuration_kind(path)
    if kind not in KINDS:
        raise AssistError("Select one supported configuration file, not a directory.")
    raw = gate._read(path, core.LIMIT)
    text = raw.decode("utf-8-sig")
    findings = tuple(core._inspect_content(text, path.name, kind, path.name))
    return core._Inspection(path.name, kind, findings, text)


def _review(request):
    inspection = _inspection(_path(request["file"]), input_kind=request.get("input_kind"))
    checks = request["checks"]
    results, tools = {}, []
    findings, incomplete = False, False
    if checks in ("diagnosis", "both"):
        import configward_doctor as doctor
        report = doctor._diagnose_inspections((inspection,))
        results["diagnosis"] = report
        tools.append("doctor")
        findings = bool(report["diagnostics"])
    if checks in ("risk", "both"):
        import configward_risk as risk
        report = risk._review_inspections((inspection,))
        results["risk"] = report
        tools.append("risk")
        findings = findings or bool(report["findings"])
        incomplete = not report["coverage_complete"]
    # Preserve parse/shape findings when risk alone was requested. They are
    # prerequisite diagnostics, not another scanner invocation.
    if checks == "risk":
        results["prerequisite_codes"] = sorted({f.code for f in inspection.findings})
        findings = findings or bool(inspection.findings)
    status = "incomplete" if incomplete else "findings" if findings else "clear-within-scope"
    return _report("review", tools, "one-selected-file-snapshot", status, results)


def _reconcile(request):
    if request["copy"] is not None:
        # A migration always preserves target-only entries, and does not
        # implement arbitrary cross-client conversion or deletion.
        if (request["from"], request["to"]) != ("claude", "codex"):
            return _blocked_copy_report("reconcile", "unsupported-copy-direction",
                                        "request-comparison-only")
        if not request["allow_target_extra"]:
            return _blocked_copy_report("reconcile", "copy-requires-preserving-target-extras",
                                        "preserve-target-extras-or-compare")
        import configward_migrate as migration
        report = migration.preview(_path(request["reference"]), _path(request["target"]),
                                   _path(request["copy"]))
        status = ("ready-for-review" if report["status"] == "ready-for-review"
                  else "clear-within-scope" if report["status"] == "no-change" else "blocked")
        return _copy_report("reconcile", ["migrate"], "portable-copy-requested", status, report)
    import configward_compare as comparison
    ref = gate._read(_path(request["reference"]), core.LIMIT).decode("utf-8-sig")
    target = gate._read(_path(request["target"]), core.LIMIT).decode("utf-8-sig")
    report = comparison.compare(ref, target, request["from"], request["to"],
                                allow_target_extra=request["allow_target_extra"])
    status = {"match": "clear-within-scope", "drift": "findings",
              "incomplete": "incomplete"}[report["status"]]
    return _report("reconcile", ["compare"], "reference-comparison-only", status, report)


def _repair(request):
    path = _path(request["file"])
    if core._configuration_kind(path) not in ("json", "gemini"):
        return _blocked_copy_report("repair", "unsupported-repair-format",
                                    "choose-supported-repair-or-review")
    import configward_heal as heal
    report = heal.preview(path, _path(request["copy"]))
    status = {"ready-for-review": "ready-for-review",
              "no-repair-needed": "clear-within-scope", "blocked": "blocked"}[report["status"]]
    return _copy_report("repair", ["heal"], "supported-copy-repair-requested", status, report)


def _advisory(request):
    import configward_orchestrator as orchestrator
    # The orchestrator validates the plan and all requested tasks itself.
    plan = gate._json(gate._read(_path(request["plan"]), workflow.MAX_BYTES))
    policy = gate._json(gate._read(_path(request["policy"]), MAX_REQUEST_BYTES))
    spec = gate._json(gate._read(_path(request["spec"]), MAX_REQUEST_BYTES))
    report = orchestrator.preview(plan, policy, spec, reject_windows_namespaces=True)
    status = "ready-for-review" if report["status"] == "ready-for-review" else "blocked"
    return _report("advisory", ["orchestrate"], "explicit-advisory-preview", status, report)


def _quality(request):
    raw = gate._read(_path(request["policy"]), gate.MAX_METADATA_BYTES)
    evidence = gate._json(gate._read(_path(request["evidence"]), gate.MAX_METADATA_BYTES))
    report = gate.check(raw, evidence, request["revision"],
                        {key: _path(value) for key, value in request["reports"].items()},
                        plan_path=(_path(request["workflow"]) if request["workflow"] is not None else None))
    status = "clear-within-scope" if report["status"] == "passed" else "blocked"
    return _report("quality", ["quality-gate"], "explicit-test-evidence-check", status, report)


def assist(request):
    """Evaluate one explicitly selected goal; never fall back to another goal."""
    goal = validate(request)
    return {"review": _review, "reconcile": _reconcile, "repair": _repair,
            "advisory": _advisory, "quality": _quality}[goal](request)


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__)
    parser.add_argument("request", help="Explicit local task request JSON")
    args = parser.parse_args(argv)
    try:
        # Check the raw argument before Path normalizes its spelling or any read occurs.
        # The request itself may still use a relative local path.
        if core._explicit_windows_namespace(args.request):
            raise AssistError("Use a conventional local request path, not a Windows network or device namespace.")
        request = gate._json(gate._read(Path(args.request), MAX_REQUEST_BYTES))
        report = assist(request)
        workflow._write_json(report)
    except AssistError as exc:
        print("ConfigWard assist: " + str(exc), file=sys.stderr)
        return 2
    except (OSError, ValueError, UnicodeError, RecursionError, TypeError):
        # Do not echo arbitrary filenames, configuration values or model prompts.
        print("ConfigWard assist: selected inputs could not be assessed; "
              "review the relevant tool and its requirements locally.", file=sys.stderr)
        return 2
    return {"clear-within-scope": 0, "ready-for-review": 0, "findings": 1,
            "blocked": 1, "incomplete": 2}[report["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
