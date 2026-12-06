"""Explicit bounded parallel advisory calls in stop-between-waves batches."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import sys

import configward_agents as agents
import configward_runtime as runtime
import configward_runtime_batch as sequential
import configward_workflow as workflow


PREVIEW_FORMAT = "configward-runtime-parallel-preview-v1"
RESULT_FORMAT = "configward-runtime-parallel-result-v1"
NOTICE = ("Explicit parallel advisory calls, in bounded waves. Every job and the worker limit "
          "must be reviewed together. Each invocation may transmit task text and selected "
          "context to a provider and incur charges. A failed preflight prevents its entire "
          "wave from starting; a failed invocation stops subsequent waves, not already "
          "submitted jobs in the current wave. Requested timeouts are not billing or wall "
          "clock limits. Each Runtime invocation uses a separate temporary working directory; "
          "client configuration, credentials, hooks and OS resources may still be shared. "
          "No OS sandbox, automatic retries, inter-agent context sharing or workflow advancement "
          "is provided. Review all outputs independently.")


def _workers(value, count):
    if type(value) is not int or not 2 <= value <= count <= sequential.MAX_JOBS:
        raise runtime.RuntimeError("Parallel batches require two to four jobs and two to job-count workers.")
    return value


def preview(plan, spec, *, workers=2):
    """Reuse sequential batch validation, bind wave membership and concurrency."""
    jobs, total = sequential._jobs(spec)
    _workers(workers, len(jobs))
    requests = [runtime.preview(plan, job["task"], **sequential._options(job))
                for job in jobs]
    waves = [list(range(start + 1, min(start + workers, len(jobs)) + 1))
             for start in range(0, len(jobs), workers)]
    result = {
        "format": PREVIEW_FORMAT,
        "execution": "parallel-waves-stop-on-error",
        "workers": workers,
        "job_count": len(jobs),
        "requested_timeout_seconds": total,
        "waves": waves,
        "requests": requests,
        "notice": NOTICE,
    }
    result["approval_sha256"] = agents._digest({"preview": result, "spec": spec})
    return result


def _row(job, request, position, wave):
    return {"job": position, "wave": wave, "task": job["task"],
            "provider": job["provider"], "ticket": request["ticket"]}


def _failed(row, reason):
    return {**row, "status": "failed", "reason": reason}


def _not_started(row, reason):
    return {**row, "status": "not-started", "reason": reason}


def _preflight(plan, job, request):
    try:
        current = runtime.preview(plan, job["task"], **sequential._options(job))
        return current["approval_sha256"] == request["approval_sha256"]
    except Exception:
        # Do not expose private paths, source text or integration errors.
        return False


def _invoke(plan, job, request, row):
    try:
        result = runtime.run(plan, job["task"], approval=request["approval_sha256"],
                             **sequential._options(job))
        # Bind every returned result to the corresponding approved invocation.
        if (result.get("format") != runtime.RESULT_FORMAT
                or result.get("status") != "needs-human-review"
                or any(result.get(key) != request[key] for key in
                       ("task", "provider", "phase", "snapshot", "ticket", "approval_sha256"))):
            return _failed(row, "result-binding-mismatch")
        return {**row, "status": "needs-human-review", "result": result}
    except Exception:
        # A failed worker must not be interpreted as a success or launch a
        # subsequent wave. Runtime retains its own subprocess cleanup.
        return _failed(row, "invocation-or-revalidation-failed")


def run(plan, spec, *, approval, workers=2):
    """Run only the exact approved wave schedule; preserve input result order."""
    reviewed = preview(plan, spec, workers=workers)
    if approval != reviewed["approval_sha256"]:
        raise runtime.RuntimeError("Approval does not match the current parallel preview.")
    jobs, _ = sequential._jobs(spec)
    requests = reviewed["requests"]
    results = []
    stopped = False
    # Nothing is submitted to the executor until the corresponding wave
    # passes all of its preflight checks. No unapproved jobs are synthesized.
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for wave, positions in enumerate(reviewed["waves"], start=1):
            entries = [(jobs[i - 1], requests[i - 1],
                        _row(jobs[i - 1], requests[i - 1], i, wave))
                       for i in positions]
            if stopped:
                results.extend(_not_started(row, "previous-wave-failed")
                               for _, _, row in entries)
                continue
            valid = [_preflight(plan, job, request) for job, request, _ in entries]
            if not all(valid):
                results.extend(_not_started(row, "wave-preflight-failed") if ok
                               else _failed(row, "wave-preflight-failed")
                               for (_, _, row), ok in zip(entries, valid))
                stopped = True
                continue
            futures = [pool.submit(_invoke, plan, job, request, row)
                       for job, request, row in entries]
            # Do not cancel or retry submitted jobs. Drain the current wave;
            # even a later-finishing failure prevents another wave.
            batch_results = [future.result() for future in futures]
            results.extend(batch_results)
            stopped = any(row["status"] != "needs-human-review" for row in batch_results)
    return {
        "format": RESULT_FORMAT,
        "approval_sha256": reviewed["approval_sha256"],
        "execution": reviewed["execution"],
        "workers": workers,
        "waves": reviewed["waves"],
        "status": "stopped" if stopped else "needs-human-review",
        "results": results,
        "notice": NOTICE,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("preview", "run"):
        command = commands.add_parser(name)
        command.add_argument("plan", help="Existing validated workflow JSON")
        command.add_argument("batch", help="Explicit local runtime batch JSON")
        command.add_argument("--workers", type=int, default=2,
                             help="Concurrent jobs per wave, two to job count")
        if name == "run":
            command.add_argument("--approve", required=True, help="Reviewed parallel preview digest")
    args = parser.parse_args(argv)
    try:
        plan = workflow.read_plan(args.plan)
        spec = agents._read_document(args.batch)
        output = (preview(plan, spec, workers=args.workers) if args.command == "preview"
                  else run(plan, spec, approval=args.approve, workers=args.workers))
        workflow._write_json(output)
    except (runtime.RuntimeError, workflow.WorkflowError) as exc:
        print("Parallel runtime: " + str(exc), file=sys.stderr)
        return 2
    except (OSError, ValueError, UnicodeError, RecursionError, TypeError):
        print("Parallel runtime: could not process the selected input.", file=sys.stderr)
        return 2
    return int(output.get("status") == "stopped")


if __name__ == "__main__":
    raise SystemExit(main())
