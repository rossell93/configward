"""Explicit, bounded sequential advisory batches over ConfigWard Agent Runtime."""

import argparse
import sys

from configward import SECRET
import configward_agents as agents
import configward_runtime as runtime
import configward_workflow as workflow


SPEC_FORMAT = "configward-runtime-batch-v1"
PREVIEW_FORMAT = "configward-runtime-batch-preview-v1"
RESULT_FORMAT = "configward-runtime-batch-result-v1"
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
                row["reason"] = "Agent invocation or revalidation failed; inspect locally."
                stopped = True
            else:
                row["status"] = "needs-human-review"
                row["result"] = result
        rows.append(row)
    return {"format": RESULT_FORMAT, "approval_sha256": reviewed["approval_sha256"],
            "status": "stopped" if stopped else "needs-human-review",
            "results": rows, "notice": NOTICE}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("preview", "run"):
        command = commands.add_parser(name)
        command.add_argument("plan", help="Existing validated workflow plan")
        command.add_argument("batch", help="Explicit local runtime batch JSON")
        if name == "run":
            command.add_argument("--approve", required=True, help="Reviewed batch digest")
    args = parser.parse_args(argv)
    try:
        plan = workflow.read_plan(args.plan)
        spec = agents._read_document(args.batch)
        output = (preview(plan, spec) if args.command == "preview"
                  else run(plan, spec, approval=args.approve))
        workflow._write_json(output)
    except (runtime.RuntimeError, workflow.WorkflowError) as exc:
        print("Runtime batch: " + str(exc), file=sys.stderr)
        return 2
    except (OSError, ValueError, UnicodeError, RecursionError, TypeError):
        print("Runtime batch: could not process the selected input.", file=sys.stderr)
        return 2
    return 1 if output.get("status") == "stopped" else 0


if __name__ == "__main__":
    raise SystemExit(main())
