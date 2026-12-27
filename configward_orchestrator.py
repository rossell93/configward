"""Coordinate explicit advisory tasks, reviewed context, routing and Runtime approval."""

import argparse
import hashlib
from pathlib import Path
import sys

from configward import SECRET, _explicit_windows_namespace
import configward_agents as agents
import configward_context as context
import configward_memory as memory
import configward_quality_gate as gate
import configward_router as router
import configward_runtime as runtime
import configward_runtime_batch as sequential
import configward_runtime_parallel as parallel
import configward_workflow as workflow


SPEC_FORMAT = "configward-orchestrator-spec-v1"
PREVIEW_FORMAT = "configward-orchestrator-preview-v1"
RESULT_FORMAT = "configward-orchestrator-result-v1"
NOTICE = ("Explicit advisory orchestration, not autonomous development. A blocked or partial "
          "route never receives execution approval. Only explicitly selected context files are "
          "read; no automatic memory retrieval. A prepared report is optional and its extraction "
          "can be revalidated with the selected local tokenizer. Context size is measured on "
          "decoded UTF-8 bytes, not provider tokens or full billing context. Profiles and resource "
          "estimates are caller-supplied. A ready preview contains private task text, context and "
          "executable paths: review locally before approving. Approved calls may transmit data "
          "and incur charges. No automatic fallback, retries, workflow advancement or quality "
          "certification. Use trusted local directories and reviewed client installations.")


class OrchestratorError(ValueError):
    """Expected input or approval error without private values."""


def _path(value, *, reject_windows_namespaces=False):
    if (not isinstance(value, str) or not value.strip() or len(value) > 4096
            or "\x00" in value or SECRET.search(value)
            or (reject_windows_namespaces and _explicit_windows_namespace(value))
            or not Path(value).is_absolute()):
        raise OrchestratorError("Select an absolute reviewed local path.")
    return value


def _validate(policy, spec, *, reject_windows_namespaces=False):
    router.validate_policy(policy)
    workflow._fields(spec, ("format", "workers", "executables", "tasks"), "Orchestration spec")
    if spec["format"] != SPEC_FORMAT:
        raise OrchestratorError("Unsupported orchestration format.")
    tasks = spec["tasks"]
    if not isinstance(tasks, list) or not 1 <= len(tasks) <= sequential.MAX_JOBS:
        raise OrchestratorError("Select one to four explicit tasks.")
    if type(spec["workers"]) is not int or not 1 <= spec["workers"] <= len(tasks):
        raise OrchestratorError("Worker count must be between one and the task count.")
    providers = {p["provider"] for p in policy["profiles"]}
    executables = spec["executables"]
    if not isinstance(executables, dict) or set(executables) != providers:
        raise OrchestratorError("Provide exactly one reviewed executable path per policy provider.")
    for value in executables.values():
        _path(value, reject_windows_namespaces=reject_windows_namespaces)
    requests = []
    for task in tasks:
        workflow._fields(task, ("task", "risk", "complexity", "allow_external_model", "context"),
                         "Orchestration task")
        selected = task["context"]
        if selected is not None:
            workflow._fields(selected, ("file", "report", "tokenizer"), "Selected context")
            _path(selected["file"], reject_windows_namespaces=reject_windows_namespaces)
            if (selected["report"] is None) != (selected["tokenizer"] is None):
                raise OrchestratorError("Select both a prepared report and its tokenizer, or neither.")
            if selected["report"] is not None:
                _path(selected["report"], reject_windows_namespaces=reject_windows_namespaces)
                _path(selected["tokenizer"], reject_windows_namespaces=reject_windows_namespaces)
        requests.append({key: task[key] for key in
                         ("task", "risk", "complexity", "allow_external_model")})
        requests[-1]["context_bytes"] = 0
    request = {"format": router.REQUEST_FORMAT, "tasks": requests}
    router.validate_request(request)
    return request


def _digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _measure(plan, task, packet):
    selected = task["context"]
    identifier = task["task"]
    meta = {"task": identifier, "mode": "none", "context_bytes": 0,
            "context_sha256": _digest(""), "prepared_report_sha256": None,
            "tokenizer_sha256": None, "prompt_tokens": None}
    text = ""
    if selected is not None:
        raw = gate._read(selected["file"], runtime.MAX_CONTEXT)
        text = raw.decode("utf-8-sig")
        meta.update(mode="text", context_bytes=len(text.encode("utf-8")), context_sha256=_digest(text))
        if selected["report"] is not None:
            report = context._read_report(selected["report"])
            extracted = context.extract(plan, identifier, report, selected["tokenizer"])
            if text != extracted:
                raise OrchestratorError("Selected context differs from the verified prepared report.")
            meta.update(mode="prepared-verified", prepared_report_sha256=agents._digest(report),
                        tokenizer_sha256=report["tokenizer_sha256"],
                        prompt_tokens=report["prompt_tokens"])
    prompt = runtime._build_prompt(packet, text)
    meta["prompt_sha256"] = _digest(prompt)
    return meta


def _blocked(route, measurements, basis):
    return {"format": PREVIEW_FORMAT, "status": "blocked",
            "routing_basis": basis, "routing": route, "contexts": measurements,
            "batch": None, "runtime_preview": None, "approval_sha256": None,
            "notice": NOTICE}


def preview(plan, policy, spec, *, reject_windows_namespaces=False):
    """Return one reviewable all-or-nothing proposal without launching agents."""
    request = _validate(policy, spec, reject_windows_namespaces=reject_windows_namespaces)
    # Zero is a lower bound: context can only reduce provider eligibility.
    # If even this request is infeasible, do not open any selected context.
    # In particular, denied or manually handled tasks never disclose it.
    route = router.route(plan, policy, request)
    if route["status"] != "proposed":
        return _blocked(route, [], "zero-byte-lower-bound")

    packets = agents._handoffs(plan, [task["task"] for task in spec["tasks"]])
    measurements = [_measure(plan, task, packet) for task, packet in zip(spec["tasks"], packets)]
    for requirement, item in zip(request["tasks"], measurements):
        requirement["context_bytes"] = item["context_bytes"]
    if any(item["context_bytes"] for item in measurements):
        route = router.route(plan, policy, request)
    if route["status"] != "proposed":
        return _blocked(route, measurements, "measured-context")

    jobs = []
    for task, row in zip(spec["tasks"], route["tasks"]):
        selected = row["selected"]
        provider = selected["provider"]
        jobs.append({"task": task["task"], "provider": provider,
                     "executable": spec["executables"][provider],
                     "context": task["context"]["file"] if task["context"] is not None else None,
                     "timeout": selected["timeout_seconds"]})
    batch = {"format": sequential.SPEC_FORMAT, "jobs": jobs}
    workers = spec["workers"]
    reviewed = (sequential.preview(plan, batch) if workers == 1
                else parallel.preview(plan, batch, workers=workers))
    # The Runtime reads the selected files again. Require the exact prompt
    # to equal the one measured before routing; do not approve a size check
    # for one context snapshot and an invocation for another.
    for meta, row, invocation in zip(measurements, route["tasks"], reviewed["requests"]):
        if (invocation["task"] != meta["task"]
                or invocation["ticket"] != row["selected"]["ticket"]
                or invocation["snapshot"] != route["workflow_schedule_snapshot"]
                or invocation["provider"] != row["selected"]["provider"]
                or _digest(invocation["prompt"]) != meta["prompt_sha256"]):
            raise OrchestratorError("Runtime preview differs from the measured routing inputs.")
    result = {"format": PREVIEW_FORMAT, "status": "ready-for-review",
              "routing_basis": "measured-context", "routing": route,
              "contexts": measurements, "batch": batch, "runtime_preview": reviewed,
              "notice": NOTICE}
    result["approval_sha256"] = agents._digest({"plan": plan, "policy": policy,
                                               "spec": spec, "preview": result})
    return result


def run(plan, policy, spec, *, approval):
    """Rebuild the combined proposal and invoke only the approved Runtime batch."""
    reviewed = preview(plan, policy, spec)
    if reviewed["status"] != "ready-for-review" or approval != reviewed["approval_sha256"]:
        raise OrchestratorError("No matching approved orchestration; review a fresh preview.")
    batch = reviewed["batch"]
    child_approval = reviewed["runtime_preview"]["approval_sha256"]
    if spec["workers"] == 1:
        result = sequential.run(plan, batch, approval=child_approval)
        expected = sequential.RESULT_FORMAT
    else:
        result = parallel.run(plan, batch, approval=child_approval, workers=spec["workers"])
        expected = parallel.RESULT_FORMAT
    if (result.get("format") != expected or result.get("approval_sha256") != child_approval
            or result.get("status") not in ("stopped", "needs-human-review")):
        raise OrchestratorError("Runtime returned an inconsistent result; inspect locally.")
    return {"format": RESULT_FORMAT, "approval_sha256": reviewed["approval_sha256"],
            "routing_snapshot_sha256": reviewed["routing"]["snapshot_sha256"],
            "status": result["status"], "runtime_result": result, "notice": NOTICE}


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("preview", "run"):
        command = commands.add_parser(action)
        command.add_argument("plan", help="Existing validated workflow JSON")
        command.add_argument("policy", help="Reviewed router policy JSON")
        command.add_argument("spec", help="Explicit orchestration spec JSON")
        if action == "run":
            command.add_argument("--approve", required=True, help="Reviewed orchestration digest")
    args = parser.parse_args(argv)
    try:
        plan = workflow.read_plan(args.plan)
        policy = agents._read_document(args.policy)
        spec = agents._read_document(args.spec)
        output = (preview(plan, policy, spec) if args.action == "preview"
                  else run(plan, policy, spec, approval=args.approve))
        workflow._write_json(output)
    except (OrchestratorError, router.RouterError, workflow.WorkflowError,
            runtime.RuntimeError, memory.StoreError, gate.GateError) as exc:
        print("Orchestrator: " + str(exc), file=sys.stderr)
        return 2
    except (OSError, ValueError, UnicodeError, RecursionError, TypeError):
        print("Orchestrator: could not process the selected input.", file=sys.stderr)
        return 2
    return int(output["status"] in ("blocked", "stopped"))


if __name__ == "__main__":
    raise SystemExit(main())
