"""Explicit, bounded sequential advisory batches over ConfigWard Agent Runtime."""

import argparse
import sys

from configward import SECRET
import configward_agents as agents
import configward_quality_gate as gate
import configward_runtime as runtime
import configward_workflow as workflow


SPEC_FORMAT = "configward-runtime-batch-v1"
PREVIEW_FORMAT = "configward-runtime-batch-preview-v1"
RESULT_FORMAT = "configward-runtime-batch-result-v1"
RECOVERY_FORMAT = "configward-runtime-batch-recovery-v1"
MAX_RECOVERY_RESULT_BYTES = 512_000
FAILURE_REASON = "Agent invocation or revalidation failed; inspect locally."
MAX_JOBS = 4
MAX_TOTAL_TIMEOUT = 600
NOTICE = ("Explicit sequential advisory calls only. All jobs must be reviewed together. "
          "Each may transmit task text and selected context to a provider and incur charges. "
          "Requested timeouts are not a spending limit or a guarantee of total wall time. "
          "No automatic retries, inter-agent context sharing, or workflow advancement. "
          "Client restrictions are not an OS sandbox. Outputs require human review.")


def _jobs(spec):
    workflow._fields(spec, ("format", "jobs"), "Runtime batch")
    if spec["format"] != SPEC_FORMAT:
        raise runtime.RuntimeError("Unsupported runtime batch format.")
    if not isinstance(spec["jobs"], list) or not 1 <= len(spec["jobs"]) <= MAX_JOBS:
        raise runtime.RuntimeError("A batch requires 1–4 explicit jobs.")
    seen = set()
    total = 0
    for job in spec["jobs"]:
        workflow._fields(job, ("task", "provider", "executable", "context", "timeout"),
                         "Runtime batch job")
        workflow._id(job["task"])
        if job["provider"] not in ("codex", "claude"):
            raise runtime.RuntimeError("Select codex or claude for every job.")
        if (not isinstance(job["executable"], str) or not job["executable"].strip()
                or len(job["executable"]) > 4096 or SECRET.search(job["executable"])):
            raise runtime.RuntimeError("Invalid reviewed executable path.")
        context = job["context"]
        if context is not None and (not isinstance(context, str) or not context.strip()
                                    or len(context) > 4096 or SECRET.search(context)):
            raise runtime.RuntimeError("Invalid selected context path.")
        if type(job["timeout"]) is not int or not 1 <= job["timeout"] <= 600:
            raise runtime.RuntimeError("Each timeout must be between 1 and 600 seconds.")
        key = (job["task"], job["provider"])
        if key in seen:
            raise runtime.RuntimeError("Repeated task/provider pair; review one job per pair.")
        seen.add(key)
        total += job["timeout"]
    if total > MAX_TOTAL_TIMEOUT:
        raise runtime.RuntimeError("Combined requested timeouts must not exceed 600 seconds.")
    return spec["jobs"], total


def _options(job):
    return {job["provider"]: job["executable"],
            "context_path": job["context"], "timeout": job["timeout"]}


def _requests(plan, jobs):
    # The validated plan and role assignments are shared only within this
    # preview. Each request still checks its own executable and context.
    # Run/preflight deliberately rebuild individual previews before launch.
    packets = agents._handoffs(plan, [job["task"] for job in jobs])
    return [runtime._preview_packet(packet, **_options(job))
            for job, packet in zip(jobs, packets)]


def preview(plan, spec):
    """Validate all jobs and show the exact ordered requests, without launching."""
    jobs, total = _jobs(spec)
    requests = _requests(plan, jobs)
    result = {"format": PREVIEW_FORMAT, "execution": "sequential-stop-on-error",
              "requested_timeout_seconds": total, "job_count": len(jobs),
              "requests": requests, "notice": NOTICE}
    # Include the exact spec (paths and order) in the digest without echoing
    # context filenames separately. Per-job requests already bind content.
    result["approval_sha256"] = agents._digest({"preview": result, "spec": spec})
    return result


def run(plan, spec, *, approval):
    """Revalidate the whole batch, then recheck each request immediately before launch."""
    reviewed = preview(plan, spec)
    if approval != reviewed["approval_sha256"]:
        raise runtime.RuntimeError("Approval does not match the current batch preview.")
    jobs, _ = _jobs(spec)
    rows = []
    stopped = False
    for job, request in zip(jobs, reviewed["requests"]):
        row = {"task": job["task"], "provider": job["provider"],
               "ticket": request["ticket"]}
        if stopped:
            row["status"] = "not-started"
        else:
            try:
                result = runtime.run(plan, job["task"], approval=request["approval_sha256"],
                                     **_options(job))
                if (not isinstance(result, dict)
                        or result.get("format") != runtime.RESULT_FORMAT
                        or result.get("status") != "needs-human-review"
                        or any(result.get(key) != request[key] for key in
                               ("task", "provider", "phase", "snapshot", "ticket",
                                "approval_sha256"))):
                    raise runtime.RuntimeError("Result does not match the reviewed invocation.")
            except (runtime.RuntimeError, workflow.WorkflowError, OSError, ValueError,
                    UnicodeError, RecursionError, TypeError):
                # Do not expose paths, subprocess output, or possibly private error text.
                row["status"] = "failed"
                row["reason"] = FAILURE_REASON
                stopped = True
            else:
                row["status"] = "needs-human-review"
                row["result"] = result
        rows.append(row)
    return {"format": RESULT_FORMAT, "approval_sha256": reviewed["approval_sha256"],
            "status": "stopped" if stopped else "needs-human-review",
            "results": rows, "notice": NOTICE}


def recovery_preview(plan, spec, previous, *, retry_failed=False):
    """Propose a new batch without repeating review-required prior results."""
    if type(retry_failed) is not bool:
        raise runtime.RuntimeError("Retry selection must be explicit.")
    workflow._fields(previous, ("format", "approval_sha256", "status", "results", "notice"),
                     "Previous batch result")
    if previous["format"] != RESULT_FORMAT or previous["notice"] != NOTICE:
        raise runtime.RuntimeError("Expected a supported sequential batch result.")
    jobs, _ = _jobs(spec)
    rows = previous["results"]
    if not isinstance(rows, list) or len(rows) != len(jobs):
        raise runtime.RuntimeError("Previous batch must contain every result row in order.")
    # Rebuild the original preview. A changed plan, context or observed
    # executable identity is not silently reconciled with previous results.
    reviewed = preview(plan, spec)
    if previous["approval_sha256"] != reviewed["approval_sha256"]:
        raise runtime.RuntimeError("Previous batch no longer matches the original inputs.")
    selected, decisions = [], []
    stopped = False
    bindings = ("task", "provider", "phase", "snapshot", "ticket", "approval_sha256")
    for position, (job, request, row) in enumerate(
            zip(jobs, reviewed["requests"], rows), 1):
        if not isinstance(row, dict):
            raise runtime.RuntimeError("Invalid previous batch result row.")
        base = {"task": job["task"], "provider": job["provider"], "ticket": request["ticket"]}
        if any(row.get(key) != value for key, value in base.items()):
            raise runtime.RuntimeError("Previous result order or assignment differs from the original batch.")
        status = row.get("status")
        fields = (*base, "status")
        if status == "needs-human-review" and not stopped:
            workflow._fields(row, (*fields, "result"), "Prior advisory result")
            result = row["result"]
            workflow._fields(result, (*bindings, "format", "status", "model_output", "notice"),
                             "Prior Runtime result")
            if (result["format"] != runtime.RESULT_FORMAT or result["status"] != status
                    or result["notice"] != request["notice"]
                    or any(result[key] != request[key] for key in bindings)):
                raise runtime.RuntimeError("Prior advisory result does not match the reviewed invocation.")
            runtime._validate_message(result["model_output"])
            decision = "retain-for-human-review"
        elif status == "failed" and not stopped:
            workflow._fields(row, (*fields, "reason"), "Prior failed result")
            if row["reason"] != FAILURE_REASON:
                raise runtime.RuntimeError("Unsupported previous failure record.")
            stopped = True
            decision = "propose-retry" if retry_failed else "inspect-failed-call"
        elif status == "not-started" and stopped:
            workflow._fields(row, fields, "Prior unstarted result")
            decision = "propose-unstarted"
        else:
            raise runtime.RuntimeError("Previous results violate sequential stop-on-error order.")
        if decision in ("propose-retry", "propose-unstarted"):
            selected.append(dict(job))
        decisions.append({"job": position, "task": job["task"], "provider": job["provider"],
                          "previous_status": status, "decision": decision})
    if previous["status"] != ("stopped" if stopped else "needs-human-review"):
        raise runtime.RuntimeError("Previous batch status contradicts its result rows.")
    return {
        "format": RECOVERY_FORMAT,
        "status": "ready-for-review" if selected else "nothing-selected",
        "original_approval_sha256": reviewed["approval_sha256"],
        "previous_result_sha256": agents._digest(previous),
        "retry_failed": retry_failed,
        "decisions": decisions,
        "next_batch": {"format": SPEC_FORMAT, "jobs": selected} if selected else None,
        "notice": ("Read-only recovery proposal based on a caller-supplied result. "
                   "Inspect local process state, failure causes, prior responses and cost "
                   "before retrying or continuing. Retained responses still need human review. "
                   "Result bindings and hashes do not authenticate previous execution. "
                   "No prior output is forwarded; no workflow changes, agent launches, "
                   "automatic retries or permission changes occur. A new normal batch "
                   "preview and explicit approval are required before execution."),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("preview", "run", "recovery-preview"):
        command = commands.add_parser(name)
        command.add_argument("plan", help="Existing validated workflow plan")
        command.add_argument("batch", help="Explicit local runtime batch JSON")
        if name == "run":
            command.add_argument("--approve", required=True, help="Reviewed batch digest")
        if name == "recovery-preview":
            command.add_argument("previous", help="Original sequential result JSON")
            command.add_argument("--retry-failed", action="store_true",
                                 help="Include the failed invocation in the new proposal")
    args = parser.parse_args(argv)
    try:
        plan = workflow.read_plan(args.plan)
        spec = agents._read_document(args.batch)
        if args.command == "recovery-preview":
            previous = gate._json(gate._read(args.previous, MAX_RECOVERY_RESULT_BYTES))
            output = recovery_preview(plan, spec, previous, retry_failed=args.retry_failed)
        else:
            output = (preview(plan, spec) if args.command == "preview"
                      else run(plan, spec, approval=args.approve))
        workflow._write_json(output)
    except (runtime.RuntimeError, workflow.WorkflowError, gate.GateError) as exc:
        print("Runtime batch: " + str(exc), file=sys.stderr)
        return 2
    except (OSError, ValueError, UnicodeError, RecursionError, TypeError):
        print("Runtime batch: could not process the selected input.", file=sys.stderr)
        return 2
    return 1 if output.get("status") == "stopped" else 0


if __name__ == "__main__":
    raise SystemExit(main())
