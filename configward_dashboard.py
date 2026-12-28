"""Local HTML and JSON dashboard for ConfigWard review modules."""

import argparse
from html import escape
import hashlib
import json
import re
from pathlib import Path
import stat
import sys

from configward import __version__, _parse_strict_json
import configward_agents as agents
import configward_doctor as doctor
import configward_quality_gate as gate
import configward_optimize as optimize
import configward_risk as risk
import configward_skills as skills
import configward_workflow as workflow


FORMAT = "configward-dashboard-v1"
MAX_ROWS = 100
MAX_ARTIFACT_BYTES = 512_000
STATES = {
    "reviewed": "Supported checks completed",
    "incomplete": "Review incomplete",
    "not-applicable": "No applicable inputs",
    "not-requested": "Not requested",
    "unavailable": "Could not run",
}
NOTICE = ("Independent, sequential module reviews of local files; not an atomic snapshot. "
          "Findings can overlap between modules. Absence of findings does not establish safety or compatibility. "
          "Review actual checks and source changes independently.")
CONTEXT_MESSAGES = {
    "CONTEXT_FILE_BUDGET": "File exceeds the configured byte budget.",
    "CONTEXT_CORPUS_BUDGET": "Corpus exceeds the configured byte budget.",
    "CONTEXT_EMPTY": "Instruction file is empty.",
    "CONTEXT_DUPLICATE_PARAGRAPHS": "Matching paragraphs need scope and precedence review.",
}


def _row(level, code, location="", message="", action=""):
    return {"level": level, "code": code, "location": location,
            "message": message, "action": action}


def _location(item):
    path = item.get("path") or ""
    if item.get("server_ordinal"):
        path += " / server #" + str(item["server_ordinal"])
    if item.get("line"):
        path += ":" + str(item["line"])
    return path


def _section(title, state, metrics, rows, note, *, findings=0):
    return {"title": title, "state": state, "metrics": metrics,
            "finding_count": findings, "rows": rows[:MAX_ROWS],
            "omitted_rows": max(0, len(rows) - MAX_ROWS), "note": note}


def _unavailable(title, note):
    return _section(title, "unavailable", {}, [], note)


def _doctor(root):
    try:
        result = doctor.diagnose(root, require_coverage=True)
    except (OSError, ValueError):
        return _unavailable("Diagnostics", "Could not access a supported scan input.")
    summary = result["summary"]
    rows = [_row(d["severity"], d["code"], _location(d), d["message"],
                 d["guidance"]["action"]) for d in result["diagnostics"]]
    for plan in result["repair_plans"]:
        # Report coordinates only, not a source diff or replacement content.
        coordinates = ", ".join("line " + str(e["line"]) + ", column " + str(e["column"])
                                for e in plan["edits"][:8])
        if len(plan["edits"]) > 8:
            coordinates += " (additional edits omitted)"
        rows.append(_row("preview", plan["operation"], plan["path"], coordinates,
                         "Use configward-doctor for the full review-only repair plan."))
    rows.extend(_row("unassessed", item["reason"], _location(item),
                     "Input could not be fully inspected.") for item in result["incomplete"])
    return _section("Diagnostics", "reviewed" if result["coverage_complete"] else "incomplete",
                    {"Files checked": result["files_checked"],
                     "Files read": result["coverage"]["files_read"], "Errors": summary["errors"],
                     "Warnings": summary["warnings"], "Repair previews": summary["repair_plans"]},
                    rows, "Structural checks, read coverage and conservative, non-destructive repair proposals.",
                    findings=len(result["diagnostics"]))


def _risk(root):
    try:
        result = risk.review(root)
    except (OSError, ValueError):
        return _unavailable("MCP risk review", "Could not complete the supported risk review.")
    rows = [_row(d["severity"], d["code"], _location(d), d["message"], d["review"])
            for d in result["findings"]]
    rows.extend(_row("unassessed", d["reason"], _location(d),
                     "Input could not be fully assessed.") for d in result["incomplete"])
    coverage = result["coverage"]
    return _section("MCP risk review", "reviewed" if result["coverage_complete"] else "incomplete",
                    {"MCP files": coverage["mcp_files"],
                     "MCP files analyzed": coverage["mcp_files_analyzed"],
                     "Servers analyzed": coverage["servers_analyzed"],
                     "High": result["summary"]["high"], "Medium": result["summary"]["medium"],
                     "Low": result["summary"]["low"]},
                    rows, "Heuristic risk indicators, not verified vulnerabilities or a safety score.",
                    findings=len(result["findings"]))


def _optimize(root):
    try:
        result = optimize.review(root)
    except (OSError, ValueError):
        return _unavailable("Context inventory", "Could not complete the supported context review.")
    summary = result["summary"]
    rows = [_row(d["severity"], d["code"], _location(d), CONTEXT_MESSAGES.get(d["code"], "Review context."))
            for d in result["findings"]]
    for item in result["incomplete"]:
        message = (str(item["count"]) + " additional directory omissions not listed."
                   if item["reason"] == "directory_omission_limit" else "")
        rows.append(_row("unassessed", item["reason"], _location(item), message))
    for item in result["files"]:
        rows.append(_row("inventory", "INSTRUCTION_FILE", item["path"],
                         str(item["bytes"]) + " bytes; rough token proxy " + str(item["token_proxy"])))
    for group in result["duplicate_groups"]:
        for item in group["occurrences"]:
            rows.append(_row("review", "DUPLICATE_LOCATION",
                             item["path"] + ":" + str(item["line_start"]) + "-" + str(item["line_end"]),
                             "Matching paragraph; no automatic deletion proposed."))
    state = "reviewed" if result["coverage_complete"] else "incomplete"
    if not summary["files_reviewed"] and {x["reason"] for x in result["incomplete"]} == {"no_readable_instruction_files"}:
        state = "not-applicable"
    return _section("Context inventory", state,
                    {"Instruction files": summary["files_reviewed"], "UTF-8 bytes": summary["bytes"],
                     "Rough token proxy": summary["token_proxy"], "Duplicate groups": summary["duplicate_groups"],
                     "Within-file repeated bytes": summary["within_file_redundant_bytes"],
                     "Cross-file repeated bytes": summary["cross_file_repeated_bytes"]},
                    rows, "The token proxy is not measured model usage or guaranteed savings.",
                    findings=len(result["findings"]))


def _skills(root, requested):
    if not requested:
        return _section("Agent Skills", "not-requested", {}, [],
                        "Use --skills to enable optional advanced YAML validation.")
    try:
        result = skills.review(root)
    except RuntimeError:
        return _unavailable("Agent Skills", "Optional skills dependency unavailable. Install the skills extra.")
    except (OSError, ValueError):
        return _unavailable("Agent Skills", "Could not complete the requested skill review.")
    rows = [_row(d["severity"], d["code"], _location(d), d["message"], d["action"])
            for d in result["findings"]]
    state = "reviewed" if result["coverage_complete"] else "incomplete"
    if not result["skills_checked"] and not result["discovery_errors"]:
        state = "not-applicable"
    return _section("Agent Skills", state,
                    {"Skills checked": result["skills_checked"],
                     "Skills reviewed": result["skills_fully_reviewed"],
                     "Errors": result["summary"]["error"], "Warnings": result["summary"]["warning"],
                     "Simple links examined": result["simple_links_examined"]},
                    rows, "Bounded metadata and simple-link review; scripts are never executed.",
                    findings=len(result["findings"]))


def _workflow(plan_path):
    if plan_path is None:
        return _section("Workflow and Agents", "not-requested", {}, [],
                        "Select an explicit local plan with --workflow. Memory contents are never loaded.")
    try:
        plan = workflow.read_plan(plan_path)
        result = workflow.status(plan)
        batch = agents.schedule(plan)
    except (OSError, ValueError):
        return _unavailable("Workflow and Agents", "Invalid or inaccessible workflow plan.")
    rows = [_row(t["state"], t["next_phase"] or "RECORDED_COMPLETE", t["task"],
                 t["next_guidance"] or "Required evidence is recorded.")
            for t in result["tasks"]]
    rows.extend(_row("proposal", p["phase"], p["task"],
                     "Proposed role: " + p["role"] + " / label: " + p["agent"])
                for p in batch["proposals"])
    rows.extend(_row("pending", p["phase"], p["task"], p["reason"]) for p in batch["pending"])
    summary = result["summary"]
    return _section("Workflow and Agents", "reviewed",
                    {"Tasks": summary["tasks"], "Recorded complete": summary["recorded_complete"],
                     "Ready": summary["ready"], "Blocked": summary["blocked"],
                     "Recorded phases": summary["recorded_phases"],
                     "Required phases": summary["required_phases"],
                     "Assignment proposals": len(batch["proposals"])},
                    rows, "Evidence is user-attested, not independently verified. No agents or tests launched.")


def _artifact(path):
    # Reuse the Core's stable, bounded read and strict JSON policy instead of
    # maintaining a second file-opening and parser implementation.
    raw = gate._read(path, MAX_ARTIFACT_BYTES)
    data = _parse_strict_json(raw.decode("utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError("Expected an artifact object.")
    return data


def _count(value, maximum=10_000_000):
    if type(value) is not int or not 0 <= value <= maximum:
        raise ValueError("Invalid reported count.")
    return value


def _hex(value, size=64):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{%d}" % size, value):
        raise ValueError("Invalid digest or record ID.")
    return value


def _single_runtime(data):
    if (not isinstance(data, dict)
            or data.get("format") != "configward-runtime-result-v1"
            or data.get("status") != "needs-human-review"
            or data.get("provider") not in ("codex", "claude")
            or data.get("phase") not in ("plan", "review", "verify")
            or not isinstance(data.get("model_output"), str)):
        raise ValueError("Invalid runtime result.")
    workflow._id(data.get("task"))
    for name in ("ticket", "snapshot", "approval_sha256"):
        _hex(data.get(name))
    return data


def _parallel_runtime_jobs(data):
    _hex(data.get("approval_sha256"))
    jobs = data.get("results")
    workers = data.get("workers")
    if (data.get("execution") != "parallel-waves-stop-on-error"
            or not isinstance(jobs, list) or type(workers) is not int
            or not 2 <= workers <= len(jobs) <= 4):
        raise ValueError("Invalid parallel runtime configuration.")
    waves = [list(range(start + 1, min(start + workers, len(jobs)) + 1))
             for start in range(0, len(jobs), workers)]
    actual_waves = data.get("waves")
    if (not isinstance(actual_waves, list)
            or any(not isinstance(group, list) or any(type(pos) is not int for pos in group)
                   for group in actual_waves)
            or actual_waves != waves):
        raise ValueError("Unexpected parallel wave schedule.")
    seen = set()
    failed = False
    for wave, positions in enumerate(waves, start=1):
        states = []
        reasons = []
        for position in positions:
            item = jobs[position - 1]
            if (not isinstance(item, dict) or type(item.get("job")) is not int
                    or type(item.get("wave")) is not int
                    or item["job"] != position or item["wave"] != wave):
                raise ValueError("Invalid parallel job position.")
            task = workflow._id(item.get("task"))
            provider = item.get("provider")
            if provider not in ("codex", "claude") or (task, provider) in seen:
                raise ValueError("Invalid or repeated parallel job.")
            seen.add((task, provider))
            _hex(item.get("ticket"))
            state, reason = item.get("status"), item.get("reason")
            if state == "needs-human-review":
                result = _single_runtime(item.get("result"))
                if reason is not None or any(result[key] != item[key]
                                             for key in ("task", "provider", "ticket")):
                    raise ValueError("Mismatched parallel job result.")
            elif state in ("failed", "not-started"):
                if "result" in item:
                    raise ValueError("Unexpected result for an uncompleted job.")
            else:
                raise ValueError("Unexpected parallel job status.")
            states.append(state)
            reasons.append(reason)
        if failed:
            if any(state != "not-started" or reason != "previous-wave-failed"
                   for state, reason in zip(states, reasons)):
                raise ValueError("Unexpected job after a failed wave.")
        elif "wave-preflight-failed" in reasons:
            if ("failed" not in states
                    or any(state not in ("failed", "not-started")
                           or reason != "wave-preflight-failed"
                           for state, reason in zip(states, reasons))):
                raise ValueError("Invalid preflight failure wave.")
            failed = True
        else:
            if any(state == "not-started"
                   or (state == "failed" and reason not in
                       ("invocation-or-revalidation-failed", "result-binding-mismatch"))
                   for state, reason in zip(states, reasons)):
                raise ValueError("Invalid execution wave.")
            failed = "failed" in states
    if data.get("status") != ("stopped" if failed else "needs-human-review"):
        raise ValueError("Inconsistent parallel batch status.")
    return jobs, failed, {"Concurrent workers": workers, "Waves": len(waves)}


def _runtime_result(path):
    data = _artifact(path)
    failed = False
    extra_metrics = {}
    if data.get("format") == "configward-runtime-result-v1":
        jobs = [_single_runtime(data)]
    elif data.get("format") == "configward-runtime-batch-result-v1":
        _hex(data.get("approval_sha256"))
        jobs = data.get("results")
        if not isinstance(jobs, list) or not 1 <= len(jobs) <= 4:
            raise ValueError("Invalid batch size.")
        seen = set()
        for item in jobs:
            if not isinstance(item, dict):
                raise ValueError("Invalid runtime job.")
            task = workflow._id(item.get("task"))
            provider = item.get("provider")
            if provider not in ("codex", "claude") or (task, provider) in seen:
                raise ValueError("Invalid or repeated job.")
            seen.add((task, provider))
            _hex(item.get("ticket"))
            state = item.get("status")
            if failed:
                if state != "not-started" or "result" in item:
                    raise ValueError("Unexpected job after failure.")
            elif state == "failed":
                if "result" in item:
                    raise ValueError("Unexpected failed result.")
                failed = True
            elif state == "needs-human-review":
                result = _single_runtime(item.get("result"))
                if any(result[key] != item[key] for key in ("task", "provider", "ticket")):
                    raise ValueError("Mismatched job result.")
            else:
                raise ValueError("Unexpected job status.")
        if data.get("status") != ("stopped" if failed else "needs-human-review"):
            raise ValueError("Inconsistent batch status.")
    elif data.get("format") == "configward-runtime-parallel-result-v1":
        jobs, failed, extra_metrics = _parallel_runtime_jobs(data)
    else:
        raise ValueError("Unsupported runtime artifact.")
    rows = [_row(j["status"], j["provider"], j["task"],
                 ("Wave " + str(j["wave"]) + ". " if extra_metrics else "") +
                 "Reported status; inspect original artifact privately.") for j in jobs]
    return _section("Agent Runtime results", "incomplete" if failed else "reviewed",
                    {"Reported jobs": len(jobs),
                     "Awaiting human review": sum(j["status"] == "needs-human-review" for j in jobs),
                     "Failed": sum(j["status"] == "failed" for j in jobs),
                     "Not started": sum(j["status"] == "not-started" for j in jobs),
                     **extra_metrics},
                    rows, "Imported status only; not verified execution or evidence of implementation. "
                    "No prompts, model output or approval digests displayed.")


def _record_ids(records, expected):
    if not isinstance(records, list) or len(records) != expected or expected > 100:
        raise ValueError("Inconsistent record count.")
    if any(not isinstance(item, dict) for item in records):
        raise ValueError("Invalid record.")
    ids = {_hex(item.get("id"), 32) for item in records}
    if len(ids) != expected:
        raise ValueError("Repeated record ID.")
    return ids


def _memory_result(path):
    data = _artifact(path)
    semantic = data.get("format") in ("configward-semantic-context-v1",
                                     "configward-semantic-search-v1")
    if not semantic and data.get("format") != "configward-memory-context-v1":
        raise ValueError("Unsupported memory artifact.")
    matched, included, omitted = (_count(data.get(k), 512)
                                  for k in ("matched", "included", "omitted"))
    _record_ids(data.get("records"), included)
    if matched != included + omitted:
        raise ValueError("Inconsistent memory counts.")
    metrics = {"Matched": matched, "Included": included, "Omitted": omitted}
    if semantic:
        considered = _count(data.get("considered"), 512)
        if considered < matched:
            raise ValueError("Inconsistent semantic counts.")
        metrics = {"Considered": considered, **metrics}
    return _section("Memory retrieval", "reviewed", metrics, [],
                    "Imported " + ("semantic" if semantic else "literal") +
                    " retrieval counts only; no record contents or IDs displayed. "
                    "Relevance and freshness are not independently verified.")


def _token_result(path):
    data = _artifact(path)
    if data.get("format") != "configward-token-pack-report-v1":
        raise ValueError("Expected a complete token pack report.")
    budget = _count(data.get("budget_tokens"), 262144)
    baseline = _count(data.get("baseline_tokens"))
    packed = _count(data.get("packed_tokens"))
    saved = _count(data.get("saved_tokens"))
    if not budget or packed > budget or packed + saved != baseline:
        raise ValueError("Inconsistent token counts.")
    payload = data.get("payload")
    if not isinstance(payload, dict) or payload.get("format") != "configward-token-pack-v1":
        raise ValueError("Invalid packed payload.")
    wire = (json.dumps(payload, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
            + "\n").encode("ascii")
    if (len(wire) != _count(data.get("payload_bytes"), MAX_ARTIFACT_BYTES)
            or hashlib.sha256(wire).hexdigest() != _hex(data.get("payload_sha256"))):
        raise ValueError("Payload digest or length mismatch.")
    _hex(data.get("tokenizer_sha256"))
    matched, supplied, upstream, included, omitted = (
        _count(payload.get(k), 512) for k in
        ("source_matched", "source_included", "source_omitted", "included", "omitted"))
    selected = _record_ids(payload.get("records"), included)
    if matched != supplied + upstream or supplied != included + omitted or supplied > 100:
        raise ValueError("Inconsistent packed record counts.")

    def identifiers(key):
        items = data.get(key)
        if not isinstance(items, list) or len(items) > 100:
            raise ValueError("Invalid record IDs.")
        unique = {_hex(item, 32) for item in items}
        if len(unique) != len(items):
            raise ValueError("Repeated record ID.")
        return unique

    mandatory = identifiers("mandatory_ids")
    excluded = identifiers("omitted_ids")
    if not mandatory <= selected or selected & excluded or len(excluded) != omitted:
        raise ValueError("Inconsistent record selection.")
    return _section("Token optimization", "reviewed",
                    {"Reported baseline tokens": baseline, "Reported packed tokens": packed,
                     "Reported tokens saved": saved, "Token budget": budget,
                     "Included records": included, "Omitted by packing": omitted,
                     "Omitted upstream": upstream}, [],
                    "Payload byte length and digest checked; token counts imported, not recounted. "
                    "Counts exclude provider framing, tool schemas and billing. No note contents displayed.")


def _optional_artifact(path, title, reader):
    try:
        return reader(path)
    except (OSError, ValueError, UnicodeError, RecursionError, TypeError, KeyError):
        return _unavailable(title, "Invalid, unsupported or inaccessible selected artifact.")


def build_report(path, *, include_skills=False, plan_path=None, runtime_path=None,
                 memory_path=None, token_path=None):
    """Build a bounded-display report without opening the Memory database."""
    root = Path(path).absolute()
    info = root.lstat()
    if not stat.S_ISDIR(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    ):
        raise ValueError("Expected a regular, nonlinked project directory")
    sections = [_doctor(root), _risk(root), _optimize(root), _skills(root, include_skills),
                _workflow(plan_path)]
    for selected, title, reader in ((runtime_path, "Agent Runtime results", _runtime_result),
                                    (memory_path, "Memory retrieval", _memory_result),
                                    (token_path, "Token optimization", _token_result)):
        if selected is not None:
            sections.append(_optional_artifact(selected, title, reader))
    return {"format": FORMAT, "version": __version__,
            "review_incomplete": any(s["state"] in {"incomplete", "unavailable"} for s in sections),
            "has_findings": any(s["finding_count"] for s in sections),
            "sections": sections, "notice": NOTICE}


CSS = """
:root { color-scheme: light; font-family: system-ui, sans-serif; color: #18243a; background: #edf2f7; }
* { box-sizing: border-box; }
body { margin: 0; }
header { background: #10233c; color: #f5f8fc; padding: 2rem max(1.25rem, calc((100% - 1120px)/2)); }
header p { color: #d3e2f2; max-width: 62ch; }
.eyebrow { font-size: .75rem; font-weight: 700; text-transform: uppercase; letter-spacing: .13em; }
h1 { margin: .4rem 0; font-size: clamp(2rem,4vw,3rem); }
main { max-width: 1160px; margin: auto; padding: 1.25rem; }
.notice { padding: 1rem 1.2rem; background: #fff; border-left: 4px solid #53677e; border-radius: 6px; margin: 0 0 1.25rem; }
.panel { background: #fff; padding: 1.25rem; margin-bottom: 1rem; border: 1px solid #d5dfe9; border-radius: 12px; }
.panel h2 { margin: 0 0 .4rem; font-size: 1.25rem; }
.status { font-weight: 600; color: #46576c; }
.metrics { display: grid; grid-template-columns: repeat(auto-fit,minmax(125px,1fr)); gap: .75rem; margin: 1rem 0; }
.metric { border-top: 2px solid #88a6bf; padding: .7rem; background: #f4f7fa; }
.metric dt { font-size: .82rem; color: #46576c; }
.metric dd { margin: .25rem 0 0; font-size: 1.45rem; font-weight: 700; font-variant-numeric: tabular-nums; }
.table-wrap { overflow-x: auto; }
table { border-collapse: collapse; width: 100%; font-size: .87rem; }
th,td { padding: .65rem .5rem; border-bottom: 1px solid #dce5ed; text-align: left; vertical-align: top; overflow-wrap: anywhere; }
th { background: #edf2f7; color: #34445a; }
td small { display: block; color: #46576c; margin-top: .35rem; }
td:first-child { font-weight: 600; }
.note,footer { color: #46576c; font-size: .88rem; line-height: 1.5; }
summary { cursor: pointer; font-weight: 600; padding: .7rem 0; }
summary:focus-visible { outline: 2px solid #23486c; outline-offset: 3px; }
@media print { :root { background: white; } header { background: white; color: #18243a; padding: 0; } header p { color: #46576c; } .panel { break-inside: avoid-page; } main { padding: 0; } }
"""


def render_html(report):
    """Render self-contained HTML with native disclosure controls, no scripts."""
    def e(value, *, location=False):
        text = str(value)
        if location and text and not text.isprintable():
            text = json.dumps(text)
        # HTML must remain valid UTF-8 even when a displayed value contains
        # an isolated surrogate (for example a decoded filesystem name).
        return escape(text.encode("utf-8", "backslashreplace").decode("utf-8"), quote=True)

    parts = ['<!doctype html><html lang="en"><head><meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width,initial-scale=1">',
             '<meta http-equiv="Content-Security-Policy" content="default-src &#39;none&#39;; style-src &#39;unsafe-inline&#39;; base-uri &#39;none&#39;; form-action &#39;none&#39;">',
             '<title>ConfigWard Dashboard</title><style>', CSS,
             '</style></head><body><header><div class="eyebrow">RossellForge / local development preview</div>',
             '<h1>ConfigWard Dashboard</h1><p>Configuration, risk, context, workflow and explicitly imported results.</p></header><main>']
    overall = "One or more requested reviews are incomplete." if report["review_incomplete"] else "Requested supported reviews completed."
    parts.extend(['<p class="notice"><strong>', e(overall), '</strong> ', e(report["notice"]), '</p>'])
    for section in report["sections"]:
        parts.extend(['<section class="panel"><h2>', e(section["title"]), '</h2><p class="status">',
                      e(STATES[section["state"]]), '</p><p class="note">', e(section["note"]), '</p>'])
        if section["metrics"]:
            parts.append('<dl class="metrics">')
            for label, value in section["metrics"].items():
                parts.extend(['<div class="metric"><dt>', e(label), '</dt><dd>', e(value), '</dd></div>'])
            parts.append('</dl>')
        if section["rows"]:
            parts.append('<details open><summary>Review details (' + str(len(section["rows"])) +
                         ' rows)</summary><div class="table-wrap"><table><thead><tr><th scope="col">Level</th><th scope="col">Rule / phase</th><th scope="col">Location</th><th scope="col">Review details</th></tr></thead><tbody>')
            for row in section["rows"]:
                parts.extend(['<tr><td>', e(row["level"]), '</td><td>', e(row["code"]),
                              '</td><td>', e(row["location"], location=True), '</td><td>', e(row["message"]),
                              '<small>', e(row["action"]), '</small></td></tr>'])
            parts.append('</tbody></table></div></details>')
        if section["omitted_rows"]:
            parts.extend(['<p class="note">', e(section["omitted_rows"]),
                          ' additional rows omitted; use the individual CLI for details.</p>'])
        parts.append('</section>')
    parts.extend(['<footer>ConfigWard ', e(report["version"]),
                  ' / Local report. Filenames and task identifiers may be sensitive.</footer></main></body></html>'])
    return "".join(parts) + "\n"


def _write(output):
    binary = getattr(sys.stdout, "buffer", None)
    if binary is None:
        sys.stdout.write(output)
    else:
        binary.write(output.encode("utf-8"))


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("path", nargs="?", default=".", help="Existing project directory")
    parser.add_argument("--skills", action="store_true", help="Request optional advanced skills review")
    parser.add_argument("--workflow", help="Explicit local workflow plan to summarize")
    parser.add_argument("--runtime-result", help="Explicit single or batch Runtime result JSON")
    parser.add_argument("--memory-result", help="Explicit Memory context or semantic retrieval JSON")
    parser.add_argument("--token-report", help="Explicit complete token pack report JSON")
    parser.add_argument("--json", action="store_true", help="Emit JSON instead of HTML")
    parser.add_argument("--strict", action="store_true", help="Return 1 if any review reports findings")
    args = parser.parse_args(argv)
    try:
        report = build_report(args.path, include_skills=args.skills, plan_path=args.workflow,
                              runtime_path=args.runtime_result, memory_path=args.memory_result,
                              token_path=args.token_report)
        _write(json.dumps(report, ensure_ascii=True, indent=2) + "\n" if args.json else render_html(report))
    except (OSError, ValueError, UnicodeError):
        print("Dashboard: could not read the selected project or write the report.", file=sys.stderr)
        return 2
    if report["review_incomplete"]:
        return 2
    return int(bool(args.strict and report["has_findings"]))


if __name__ == "__main__":
    raise SystemExit(main())
