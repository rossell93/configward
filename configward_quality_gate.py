"""Fail-closed quality gate for explicitly selected revision-bound test artifacts."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

from configward import (
    _identity, _parse_strict_json, _read_snapshot, _regular, _same_leaf,
    _snapshot, _SnapshotReadError,
)
import configward_workflow as workflow


POLICY_FORMAT = "configward-quality-policy-v1"
REQUIRED_CASE_POLICY_FORMAT = "configward-quality-policy-v2"
INPUT_POLICY_FORMAT = "configward-quality-policy-v3"
EVIDENCE_FORMAT = "configward-quality-evidence-v1"
INPUT_EVIDENCE_FORMAT = "configward-quality-evidence-v2"
REPORT_FORMAT = "configward-quality-gate-v1"
MAX_CHECKS = 16
MAX_INPUTS = 16
MAX_INPUT_BYTES = 1_000_000
MAX_METADATA_BYTES = 256_000
MAX_REPORT_BYTES = 1_000_000
MAX_TESTS = 10_000
MAX_REQUIRED_CASES = 128
MAX_CASE_IDENTITY_BYTES = 512
NOTICE = ("Gate verifies selected artifact bytes, supported JUnit structure and declared "
          "thresholds. Revision and evidence provenance are caller-supplied; a digest is "
          "not a signature or proof that tests ran. Workflow completion is user-attested. "
          "Use trusted CI-produced reports, a separately controlled policy and revision. "
          "No commands, agents or merges are executed.")


class GateError(ValueError):
    """Expected input error; never includes selected file contents or paths."""


class _JUnitTreeBuilder(ET.TreeBuilder):
    """Reject actual DTD declarations while preserving data-only log text."""

    def doctype(self, name, pubid, system):
        raise GateError("JUnit DTD and entity declarations are not allowed.")


def _fields(value, expected, label):
    if not isinstance(value, dict) or set(value) != set(expected):
        raise GateError(label + " has missing or unexpected fields.")


def _hex(value, lengths, label):
    if (not isinstance(value, str) or len(value) not in lengths
            or not re.fullmatch(r"[a-f0-9]+", value)):
        raise GateError(label + " must be a complete lowercase hexadecimal digest.")
    return value


def _id(value):
    try:
        return workflow._id(value)
    except workflow.WorkflowError:
        raise GateError("Invalid quality check ID.") from None


def _integer(value, low, high, label):
    if type(value) is not int or not low <= value <= high:
        raise GateError(label + " is outside its integer range.")
    return value


def _digest(raw):
    return hashlib.sha256(raw).hexdigest()


def _read(path, maximum):
    """Keep Quality Gate's error contract while sharing Core's guarded reader."""
    try:
        return _read_snapshot(path, maximum)
    except _SnapshotReadError as exc:
        raise GateError(str(exc)) from None


def _json(raw):
    try:
        content = raw.decode("utf-8-sig")
        return _parse_strict_json(content)
    except (ValueError, RecursionError):
        raise GateError("Invalid, ambiguous or excessively nested JSON.") from None


def _case_identity(case):
    """Validate an explicit, literal JUnit identity without echoing its text."""
    _fields(case, ("suite", "classname", "name"), "Required testcase")
    identity = tuple(case[key] for key in ("suite", "classname", "name"))
    for value in identity:
        if not isinstance(value, str):
            raise GateError("Required testcase identity fields must be strings.")
        try:
            size = len(value.encode("utf-8"))
        except UnicodeError:
            raise GateError("Required testcase identity must be valid UTF-8.") from None
        if size > MAX_CASE_IDENTITY_BYTES or any(ord(char) < 32 or ord(char) == 127
                                                  for char in value):
            raise GateError("Invalid required testcase identity field.")
    if not identity[2].strip():
        raise GateError("Required testcase name must not be empty.")
    return identity


def _required_cases(cases):
    if not isinstance(cases, list) or len(cases) > MAX_REQUIRED_CASES:
        raise GateError("Provide at most 128 required testcase identities per check.")
    identities = set()
    for case in cases:
        identity = _case_identity(case)
        if identity in identities:
            raise GateError("Repeated required testcase identity.")
        identities.add(identity)
    return identities


def validate_policy(policy):
    fields = ("format", "require_workflow_complete", "checks")
    if isinstance(policy, dict) and policy.get("format") == INPUT_POLICY_FORMAT:
        fields += ("required_inputs",)
    _fields(policy, fields, "Policy")
    if (policy["format"] not in (POLICY_FORMAT, REQUIRED_CASE_POLICY_FORMAT, INPUT_POLICY_FORMAT)
            or type(policy["require_workflow_complete"]) is not bool):
        raise GateError("Unsupported policy format or workflow option.")
    if policy["format"] == INPUT_POLICY_FORMAT:
        inputs = policy["required_inputs"]
        if not isinstance(inputs, list) or not 1 <= len(inputs) <= MAX_INPUTS:
            raise GateError("Policy requires 1–16 distinct input IDs.")
        if len(set(map(_id, inputs))) != len(inputs):
            raise GateError("Repeated input ID.")
    checks = policy["checks"]
    if not isinstance(checks, list) or not 1 <= len(checks) <= MAX_CHECKS:
        raise GateError("Policy requires 1–16 test checks.")
    seen = set()
    for check in checks:
        fields = ("id", "min_passed", "max_skipped")
        if policy["format"] in (REQUIRED_CASE_POLICY_FORMAT, INPUT_POLICY_FORMAT):
            fields += ("required_passed_cases",)
        _fields(check, fields, "Check")
        identifier = _id(check["id"])
        if identifier in seen:
            raise GateError("Repeated check ID.")
        seen.add(identifier)
        _integer(check["min_passed"], 1, MAX_TESTS, "Minimum passed")
        _integer(check["max_skipped"], 0, MAX_TESTS, "Maximum skipped")
        if policy["format"] in (REQUIRED_CASE_POLICY_FORMAT, INPUT_POLICY_FORMAT):
            _required_cases(check["required_passed_cases"])
    return policy


def _policy(raw):
    return validate_policy(_json(raw))


def _selected(policy, reports, plan_path):
    known = {check["id"] for check in policy["checks"]}
    if not isinstance(reports, dict) or not set(reports) <= known:
        raise GateError("Unexpected report check ID.")
    if not policy["require_workflow_complete"] and plan_path is not None:
        raise GateError("The selected policy does not request workflow evidence.")


def _input_paths(policy, inputs):
    known = set(policy.get("required_inputs", ()))
    if inputs is None:
        inputs = {}
    if not isinstance(inputs, dict) or not set(inputs) <= known:
        raise GateError("Unexpected input ID or input policy not enabled.")
    return inputs


def _input_manifest(manifest, policy):
    entries = manifest["inputs"]
    known = set(policy["required_inputs"])
    if not isinstance(entries, list) or len(entries) != len(known):
        raise GateError("Evidence must include all required input IDs exactly once.")
    result = {}
    for item in entries:
        _fields(item, ("id", "sha256"), "Evidence input")
        identifier = _id(item["id"])
        if identifier not in known or identifier in result:
            raise GateError("Unknown or repeated evidence input ID.")
        result[identifier] = _hex(item["sha256"], (64,), "Input digest")
    return result


def seal(policy_raw, revision, reports, *, plan_path=None, inputs=None):
    """Bind selected files without certifying provenance, pass status or execution."""
    policy = _policy(policy_raw)
    _hex(revision, (40, 64), "Revision")
    _selected(policy, reports, plan_path)
    inputs = _input_paths(policy, inputs)
    result = {
        "format": EVIDENCE_FORMAT,
        "revision": revision,
        "policy_sha256": _digest(policy_raw),
        "workflow_sha256": (_digest(_read(plan_path, workflow.MAX_BYTES))
                            if plan_path is not None else None),
        "reports": [{"id": item["id"], "sha256": _digest(
            _read(reports[item["id"]], MAX_REPORT_BYTES))}
            for item in policy["checks"] if item["id"] in reports],
    }

    if policy["format"] == INPUT_POLICY_FORMAT:
        if set(inputs) != set(policy["required_inputs"]):
            raise GateError("Seal requires every declared input.")
        result["format"] = INPUT_EVIDENCE_FORMAT
        result["inputs"] = [{"id": identifier, "sha256": _digest(_read(inputs[identifier], MAX_INPUT_BYTES))}
                            for identifier in policy["required_inputs"]]
    return result


def _manifest(data, policy):
    fields = ("format", "revision", "policy_sha256", "workflow_sha256", "reports")
    bound = policy["format"] == INPUT_POLICY_FORMAT
    _fields(data, fields + (("inputs",) if bound else ()), "Evidence manifest")
    if data["format"] != (INPUT_EVIDENCE_FORMAT if bound else EVIDENCE_FORMAT):
        raise GateError("Unsupported evidence manifest.")
    _hex(data["revision"], (40, 64), "Revision")
    _hex(data["policy_sha256"], (64,), "Policy digest")
    if data["workflow_sha256"] is not None:
        _hex(data["workflow_sha256"], (64,), "Workflow digest")
        if not policy["require_workflow_complete"]:
            raise GateError("Unexpected workflow digest.")
    entries = data["reports"]
    if not isinstance(entries, list) or len(entries) > MAX_CHECKS:
        raise GateError("Invalid evidence report list.")
    known = {item["id"] for item in policy["checks"]}
    result = {}
    for item in entries:
        _fields(item, ("id", "sha256"), "Evidence report")
        identifier = _id(item["id"])
        if identifier not in known or identifier in result:
            raise GateError("Unknown or repeated evidence check ID.")
        result[identifier] = _hex(item["sha256"], (64,), "Report digest")
    return result


def _counts():
    return dict.fromkeys(("tests", "passed", "failures", "errors", "skipped"), 0)


def _totals(element, actual):
    # Some JUnit producers omit aggregate counters. If present, require them
    # to agree with the actual testcase elements; never rely on claims alone.
    for name in actual:
        if name not in element.attrib:
            continue
        value = element.attrib[name]
        if (not re.fullmatch(r"[0-9]{1,6}", value)
                or int(value) != actual[name]):
            raise GateError("JUnit declared counts do not match testcases.")
    if actual["tests"] > MAX_TESTS:
        raise GateError("JUnit testcase limit exceeded.")
    if element.attrib.get("disabled", "0") != "0":
        raise GateError("Disabled JUnit tests are not supported; report them as skipped.")


def _metadata(element):
    # These are data-only JUnit elements, not alternative test containers.
    if element.tag == "properties":
        if any(child.tag != "property" or len(child) for child in element):
            raise GateError("Unsupported JUnit properties structure.")
    elif len(element):
        raise GateError("Nested JUnit log elements are not supported.")


def _junit_details(raw):
    """Inspect a bounded, deliberately strict subset of JUnit XML."""
    if len(raw) > MAX_REPORT_BYTES:
        raise GateError("JUnit report exceeds its byte limit.")
    try:
        content = raw.decode("utf-8-sig")
        # A text search also matches harmless declarations printed by tests
        # inside CDATA or XML comments. Reject DTDs at the parser boundary,
        # before their entities can be used, rather than altering the report.
        root = ET.fromstring(content, parser=ET.XMLParser(target=_JUnitTreeBuilder()))
    except (UnicodeError, ET.ParseError, ValueError) as exc:
        if isinstance(exc, GateError):
            raise
        raise GateError("Invalid JUnit XML.") from None

    metadata = {"properties", "system-out", "system-err"}
    if root.tag == "testsuite":
        suites = [root]
    elif root.tag == "testsuites":
        if any(child.tag not in metadata | {"testsuite"} for child in root):
            raise GateError("Unsupported JUnit suite structure.")
        for child in root:
            if child.tag in metadata:
                _metadata(child)
        suites = [child for child in root if child.tag == "testsuite"]
    else:
        raise GateError("Expected JUnit testsuite or testsuites.")
    if not suites or len(suites) > MAX_TESTS:
        raise GateError("Invalid JUnit suite count.")

    total, outcomes_by_identity = _counts(), {}
    for suite in suites:
        counts = _counts()
        for case in suite:
            if case.tag in metadata:
                _metadata(case)
                continue
            if case.tag != "testcase":
                raise GateError("Unsupported nested or non-testcase JUnit element.")
            if set(case.attrib) - {"name", "classname", "time", "file", "line",
                                   "url", "assertions"}:
                raise GateError("Unsupported JUnit testcase attributes.")
            name = case.attrib.get("name")
            classname = case.attrib.get("classname", "")
            identity = (suite.attrib.get("name", ""), classname, name)
            if (not name or not name.strip() or identity in outcomes_by_identity
                    or len(outcomes_by_identity) >= MAX_TESTS):
                raise GateError("Unnamed, repeated or excessive JUnit testcases.")
            for child in case:
                if child.tag in metadata:
                    _metadata(child)
                elif len(child):
                    raise GateError("Nested JUnit outcome elements are not supported.")
            outcomes = [child.tag for child in case if child.tag not in metadata]
            if (len(outcomes) > 1
                    or any(tag not in ("failure", "error", "skipped") for tag in outcomes)):
                raise GateError("Ambiguous or unsupported JUnit testcase outcome.")
            outcome = {"failure": "failures", "error": "errors",
                       "skipped": "skipped"}.get(outcomes[0], "passed") if outcomes else "passed"
            outcomes_by_identity[identity] = outcome
            counts["tests"] += 1
            counts[outcome] += 1
        _totals(suite, counts)
        for key in total:
            total[key] += counts[key]
    _totals(root, total)
    return total, outcomes_by_identity


def junit_counts(raw):
    """Return only recounted outcomes; testcase identities remain internal."""
    return _junit_details(raw)[0]


def compare(baseline_raw, candidate_raw, *, baseline_revision, candidate_revision,
            baseline_sha256, candidate_sha256):
    """Compare two explicit, digest-bound JUnit reports without exposing names."""
    for revision in (baseline_revision, candidate_revision):
        _hex(revision, (40, 64), "Revision")
    for expected in (baseline_sha256, candidate_sha256):
        _hex(expected, (64,), "Expected report digest")
    if len(baseline_raw) > MAX_REPORT_BYTES or len(candidate_raw) > MAX_REPORT_BYTES:
        raise GateError("JUnit report exceeds its byte limit.")
    if (_digest(baseline_raw) != baseline_sha256
            or _digest(candidate_raw) != candidate_sha256):
        raise GateError("Selected report digest does not match expected evidence.")

    baseline_counts, baseline = _junit_details(baseline_raw)
    candidate_counts, candidate = _junit_details(candidate_raw)
    if not baseline_counts["passed"]:
        raise GateError("Regression comparison requires a baseline with passing tests.")

    previous_passes = dict.fromkeys(("passed", "failures", "errors", "skipped", "missing"), 0)
    for identity, outcome in baseline.items():
        if outcome == "passed":
            previous_passes[candidate.get(identity, "missing")] += 1
    added = _counts()
    newly_failed = 0
    for identity, outcome in candidate.items():
        if identity not in baseline:
            added["tests"] += 1
            added[outcome] += 1
        if outcome in ("failures", "errors") and baseline.get(identity) not in ("failures", "errors"):
            newly_failed += 1
    lost = baseline_counts["passed"] - previous_passes["passed"]
    return {
        "format": "configward-quality-regression-v1",
        "status": "regression-detected" if lost or newly_failed else "no-regression-detected",
        "baseline": {"revision": baseline_revision, "report_sha256": baseline_sha256,
                     "counts": baseline_counts},
        "candidate": {"revision": candidate_revision, "report_sha256": candidate_sha256,
                      "counts": candidate_counts},
        "previously_passed": previous_passes,
        "lost_passing_cases": lost,
        "newly_failed_or_errored_cases": newly_failed,
        "added_cases": added,
        "removed_cases": len(baseline.keys() - candidate.keys()),
        "notice": ("Comparison of declared report identities and outcomes only; "
                   "revision and digest provenance are caller-supplied. Existing "
                   "failures and newly skipped tests may remain even when no "
                   "regression is detected. Require comparable test environments, "
                   "trusted evidence and a separate quality gate; no tests, agents "
                   "or commands are executed."),
    }


def _block(identifier, reasons, counts=None):
    return {"id": identifier, "status": "blocked", "reasons": reasons, "counts": counts}


def check(policy_raw, manifest, revision, reports, *, plan_path=None, inputs=None):
    """Evaluate the exact selected bytes; invalid or missing required checks block."""
    policy = _policy(policy_raw)
    _hex(revision, (40, 64), "Revision")
    expected = _manifest(manifest, policy)
    _selected(policy, reports, plan_path)
    inputs = _input_paths(policy, inputs)
    bound = policy["format"] == INPUT_POLICY_FORMAT
    expected_inputs = _input_manifest(manifest, policy) if bound else {}
    reasons = []
    if manifest["revision"] != revision:
        reasons.append("revision-mismatch")
    if manifest["policy_sha256"] != _digest(policy_raw):
        reasons.append("policy-digest-mismatch")

    if not reasons and bound:
        for identifier in policy["required_inputs"]:
            if identifier not in inputs:
                reason = "input-missing"
            else:
                try:
                    reason = ("input-digest-mismatch" if _digest(_read(inputs[identifier], MAX_INPUT_BYTES))
                              != expected_inputs[identifier] else None)
                except (OSError, ValueError, RecursionError, TypeError):
                    reason = "input-invalid"
            if reason and reason not in reasons:
                reasons.append(reason)

    rows = []
    plan_status = "not-requested"
    if reasons:
        rows = [_block(item["id"], ["binding-mismatch"]) for item in policy["checks"]]
        if policy["require_workflow_complete"]:
            plan_status = "not-assessed"
    else:
        if policy["require_workflow_complete"]:
            plan_status = "blocked"
            if plan_path is None or manifest["workflow_sha256"] is None:
                reasons.append("workflow-missing")
            else:
                try:
                    raw = _read(plan_path, workflow.MAX_BYTES)
                    if _digest(raw) != manifest["workflow_sha256"]:
                        reasons.append("workflow-digest-mismatch")
                    elif not workflow.status(_json(raw))["recorded_complete"]:
                        reasons.append("workflow-incomplete")
                    else:
                        plan_status = "recorded-complete"
                except (OSError, ValueError, RecursionError, TypeError):
                    reasons.append("workflow-invalid")
        for item in policy["checks"]:
            identifier = item["id"]
            if identifier not in reports or identifier not in expected:
                rows.append(_block(identifier, ["report-missing"]))
                continue
            try:
                raw = _read(reports[identifier], MAX_REPORT_BYTES)
                if _digest(raw) != expected[identifier]:
                    rows.append(_block(identifier, ["report-digest-mismatch"]))
                    continue
                counts, outcomes = _junit_details(raw)
            except (OSError, ValueError, RecursionError, TypeError):
                rows.append(_block(identifier, ["report-invalid"]))
                continue
            failures = []
            if counts["failures"] or counts["errors"]:
                failures.append("test-failure-or-error")
            if counts["passed"] < item["min_passed"]:
                failures.append("insufficient-passed")
            if counts["skipped"] > item["max_skipped"]:
                failures.append("skip-limit-exceeded")
            if policy["format"] in (REQUIRED_CASE_POLICY_FORMAT, INPUT_POLICY_FORMAT):
                required = _required_cases(item["required_passed_cases"])
                if required - outcomes.keys():
                    failures.append("required-case-missing")
                if any(outcomes[identity] != "passed" for identity in required & outcomes.keys()):
                    failures.append("required-case-not-passed")
            rows.append(_block(identifier, failures, counts) if failures else
                        {"id": identifier, "status": "passed", "reasons": [], "counts": counts})
    passed = not reasons and all(row["status"] == "passed" for row in rows)
    return {"format": REPORT_FORMAT, "revision": revision, "policy_sha256": _digest(policy_raw),
            "status": "passed" if passed else "blocked", "reasons": reasons,
            "workflow": plan_status, "checks": rows, "notice": NOTICE + (
                " Required input binding covers only explicitly selected snapshots; "
                "it does not establish that the tests used them or that they remain unchanged. "
                "Keep manifests local; digests can disclose equality or permit guesses of known inputs."
                if bound else "")}


DIAGNOSIS_FORMAT = "configward-quality-diagnosis-v1"
# Fixed guidance, not inferred root causes. Binding and evidence checks take
# precedence over outcome interpretation and workflow completion.
_DIAGNOSTIC_ACTIONS = {
    "revision-mismatch": (0, "binding", "Locate trusted evidence for the intended revision; do not relabel an older report."),
    "input-digest-mismatch": (0, "binding", "Selected input changed; recover trusted matching evidence or rerun authorized checks."),
    "input-missing": (1, "evidence", "Select every declared input before evaluating the gate."),
    "input-invalid": (1, "evidence", "Inspect input availability and file safety; never reseal to suppress an unexpected mismatch."),
    "policy-digest-mismatch": (0, "binding", "Recover the reviewed policy and its matching trusted evidence; investigate unexpected changes."),
    "binding-mismatch": (0, "binding", "Resolve the global revision or policy mismatch before assessing this check."),
    "report-digest-mismatch": (1, "evidence", "Recover the original trusted report or rerun the authorized checks for the intended revision."),
    "report-missing": (1, "evidence", "Collect the missing required report and its trusted manifest entry."),
    "report-invalid": (1, "evidence", "Inspect report availability, file safety, format and declared counts; an invalid report does not establish a test failure."),
    "workflow-digest-mismatch": (1, "evidence", "Recover the matching reviewed workflow artifact; do not reseal unexpected changes."),
    "workflow-missing": (1, "evidence", "Collect the required workflow artifact and matching trusted digest."),
    "workflow-invalid": (1, "evidence", "Inspect the workflow artifact and its validation errors before proceeding."),
    "test-failure-or-error": (2, "test-outcome", "Inspect the trusted failure details, reproduce the relevant failure and distinguish code defects from environment problems."),
    "required-case-not-passed": (2, "test-outcome", "Review the required testcase outcome and restore a genuine passing result."),
    "required-case-missing": (3, "coverage", "Check test selection, renames and removed cases against the reviewed required identities."),
    "insufficient-passed": (3, "coverage", "Check collection, failures and omissions against the required passing threshold."),
    "skip-limit-exceeded": (3, "coverage", "Investigate skipped tests and their prerequisites without weakening the reviewed threshold."),
    "workflow-incomplete": (4, "workflow", "Review the outstanding phases and record actual evidence in dependency order."),
}


def diagnose(policy_raw, manifest, revision, reports, *, plan_path=None, inputs=None):
    """Classify a fresh gate evaluation and suggest bounded next review actions."""
    quality = check(policy_raw, manifest, revision, reports, plan_path=plan_path, inputs=inputs)
    actions = []

    def add(reason, check_id):
        priority, category, guidance = _DIAGNOSTIC_ACTIONS.get(
            reason, (0, "unclassified", "Inspect the unsupported diagnostic condition locally before proceeding."))
        # Never pass through unknown reason text or report content.
        code = reason if reason in _DIAGNOSTIC_ACTIONS else "unclassified-condition"
        actions.append((priority, {"check_id": check_id, "reason": code,
                                   "category": category, "guidance": guidance}))

    for reason in quality["reasons"]:
        add(reason, None)
    for row in quality["checks"]:
        for reason in row["reasons"]:
            add(reason, row["id"])
    actions.sort(key=lambda item: item[0])
    return {
        "format": DIAGNOSIS_FORMAT,
        "status": quality["status"],
        "quality_gate": quality,
        "actions": [action for _, action in actions],
        "notice": ("Guidance is deterministic and based on observed gate reason codes, "
                   "not a verified root cause or permission to change source, policy or "
                   "evidence. Review the trusted artifacts and rerun the checks after "
                   "an authorized correction. No commands, tests, agents or repairs are executed."),
    }


ACCEPTANCE_MAP_FORMAT = "configward-acceptance-map-v1"
ACCEPTANCE_REPORT_FORMAT = "configward-acceptance-report-v1"
MAX_CASES_PER_CRITERION = 8


def acceptance_template(plan, policy_raw, revision):
    """Emit an unfilled mapping bound to the reviewed definition and policy."""
    workflow.validate(plan)
    policy = _policy(policy_raw)
    _hex(revision, (40, 64), "Revision")
    if policy["format"] != REQUIRED_CASE_POLICY_FORMAT:
        raise GateError("Acceptance mapping requires a v2 quality policy.")
    if policy["require_workflow_complete"]:
        raise GateError("Use a separate workflow completion gate after acceptance review.")
    return {
        "format": ACCEPTANCE_MAP_FORMAT,
        "definition_sha256": workflow._definition_digest(plan),
        "policy_sha256": _digest(policy_raw),
        "revision": revision,
        "criteria": [{"task": task["id"], "criterion_index": index, "cases": []}
                     for task in plan["tasks"]
                     for index in range(1, len(task["acceptance"]) + 1)],
    }


def check_acceptance(plan, policy_raw, manifest, revision, reports, mapping):
    """Check explicit criterion-to-required-test mappings using the quality gate."""
    template = acceptance_template(plan, policy_raw, revision)
    _fields(mapping, tuple(template), "Acceptance mapping")
    if any(mapping[key] != template[key] for key in template if key != "criteria"):
        raise GateError("Acceptance mapping does not match the definition, revision or policy.")
    entries = mapping["criteria"]
    expected = [(row["task"], row["criterion_index"]) for row in template["criteria"]]
    if not isinstance(entries, list) or len(entries) != len(expected):
        raise GateError("Acceptance mapping must contain every criterion exactly once.")
    allowed = {item["id"]: _required_cases(item["required_passed_cases"])
               for item in _policy(policy_raw)["checks"]}
    references = {}
    for entry in entries:
        _fields(entry, ("task", "criterion_index", "cases"), "Mapped criterion")
        key = (_id(entry["task"]), _integer(entry["criterion_index"], 1,
                                             workflow.MAX_CRITERIA, "Criterion index"))
        if key not in expected or key in references:
            raise GateError("Unknown or repeated mapped criterion.")
        cases = entry["cases"]
        if not isinstance(cases, list) or len(cases) > MAX_CASES_PER_CRITERION:
            raise GateError("Map at most eight required testcases per criterion.")
        refs = set()
        for case in cases:
            _fields(case, ("check", "suite", "classname", "name"), "Mapped testcase")
            check_id = _id(case["check"])
            identity = _case_identity({key: case[key] for key in ("suite", "classname", "name")})
            ref = (check_id, identity)
            if check_id not in allowed or identity not in allowed[check_id] or ref in refs:
                raise GateError("Mapped testcase must be unique and required by the named check.")
            refs.add(ref)
        references[key] = refs
    if len(workflow._encode(mapping).encode("ascii")) > MAX_METADATA_BYTES:
        raise GateError("Acceptance mapping exceeds its size limit.")

    quality = check(policy_raw, manifest, revision, reports)
    outcomes = {row["id"]: row["status"] for row in quality["checks"]}
    rows = []
    for task, index in expected:
        refs = references[(task, index)]
        check_ids = sorted({check_id for check_id, _ in refs})
        status = ("unmapped" if not refs else "blocked"
                  if any(outcomes[check_id] != "passed" for check_id in check_ids)
                  else "supported-by-reports")
        rows.append({"task": task, "criterion_index": index,
                     "status": status, "check_ids": check_ids,
                     "required_case_count": len(refs)})
    supported = sum(row["status"] == "supported-by-reports" for row in rows)
    return {
        "format": ACCEPTANCE_REPORT_FORMAT,
        "status": "supported-by-reports" if supported == len(rows) and quality["status"] == "passed" else "blocked",
        "revision": revision, "definition_sha256": template["definition_sha256"],
        "policy_sha256": template["policy_sha256"],
        "mapping_sha256": _digest(workflow._encode(mapping, canonical=True).encode("ascii")),
        "criteria_count": len(rows), "supported_criteria": supported,
        "criteria": rows, "quality_gate": quality,
        "notice": ("Explicit reviewer-authored mappings and selected test reports only. "
                   "This does not establish that a mapped testcase proves the criterion, "
                   "that tests ran, or that a revision or evidence producer is authentic. "
                   "Non-test requirements need separate review. No tests, agents, "
                   "commands or workflow changes are executed."),
    }


def _report_paths(values, *, option="report"):
    result = {}
    for value in values:
        identifier, separator, path = value.partition("=")
        if not separator or not path or _id(identifier) in result:
            raise GateError("Use one --report CHECK_ID=PATH per selected check."
                            if option == "report" else "Use one --input INPUT_ID=PATH per selected input.")
        result[identifier] = path
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("seal", "check", "diagnose"):
        cmd = commands.add_parser(name)
        cmd.add_argument("policy", help="Separately controlled quality policy JSON")
        if name in ("check", "diagnose"):
            cmd.add_argument("evidence", help="Trusted producer's evidence manifest")
        cmd.add_argument("--revision", required=True, help="Expected complete Git revision")
        cmd.add_argument("--report", action="append", default=[], metavar="CHECK_ID=PATH")
        cmd.add_argument("--workflow", help="Explicit workflow plan required by policy")
        cmd.add_argument("--input", action="append", default=[], metavar="INPUT_ID=PATH",
                         help="Explicit caller-selected input required by a v3 policy")
    comparison = commands.add_parser("compare", help="Compare trusted baseline and candidate JUnit reports")
    comparison.add_argument("baseline", help="Baseline JUnit report")
    comparison.add_argument("candidate", help="Candidate JUnit report")
    for side in ("baseline", "candidate"):
        comparison.add_argument("--" + side + "-revision", required=True,
                                help="Complete Git revision recorded by the trusted producer")
        comparison.add_argument("--" + side + "-sha256", required=True,
                                help="Expected complete SHA-256 from trusted evidence")
    for name in ("acceptance-template", "acceptance-check"):
        command = commands.add_parser(name, help="Prepare or check explicit acceptance-to-test mappings")
        command.add_argument("plan", help="Reviewed workflow plan")
        command.add_argument("policy", help="Separately controlled v2 quality policy")
        command.add_argument("--revision", required=True, help="Expected complete Git revision")
        if name == "acceptance-check":
            command.add_argument("mapping", help="Reviewed criterion-to-test mapping")
            command.add_argument("evidence", help="Trusted producer's evidence manifest")
            command.add_argument("--report", action="append", default=[], metavar="CHECK_ID=PATH")
    args = parser.parse_args(argv)
    try:
        if args.command in ("acceptance-template", "acceptance-check"):
            plan = _json(_read(args.plan, workflow.MAX_BYTES))
            raw = _read(args.policy, MAX_METADATA_BYTES)
            if args.command == "acceptance-template":
                report = acceptance_template(plan, raw, args.revision)
            else:
                report = check_acceptance(
                    plan, raw, _json(_read(args.evidence, MAX_METADATA_BYTES)),
                    args.revision, _report_paths(args.report),
                    _json(_read(args.mapping, MAX_METADATA_BYTES)))
        elif args.command == "compare":
            report = compare(
                _read(args.baseline, MAX_REPORT_BYTES),
                _read(args.candidate, MAX_REPORT_BYTES),
                baseline_revision=args.baseline_revision,
                candidate_revision=args.candidate_revision,
                baseline_sha256=args.baseline_sha256,
                candidate_sha256=args.candidate_sha256)
        else:
            raw = _read(args.policy, MAX_METADATA_BYTES)
            paths = _report_paths(args.report)
            inputs = _report_paths(args.input, option="input")
            if args.command == "seal":
                report = seal(raw, args.revision, paths, plan_path=args.workflow, inputs=inputs)
            else:
                evaluate = diagnose if args.command == "diagnose" else check
                report = evaluate(raw, _json(_read(args.evidence, MAX_METADATA_BYTES)),
                                  args.revision, paths, plan_path=args.workflow, inputs=inputs)
        workflow._write_json(report)
    except GateError as exc:
        print("Quality gate: " + str(exc), file=sys.stderr)
        return 2
    except (OSError, ValueError, UnicodeError, RecursionError, TypeError):
        print("Quality gate: could not process the selected input.", file=sys.stderr)
        return 2
    return int((args.command in ("check", "diagnose") and report["status"] != "passed")
               or (args.command == "compare" and report["status"] == "regression-detected")
               or (args.command == "acceptance-check" and report["status"] != "supported-by-reports"))


if __name__ == "__main__":
    raise SystemExit(main())
