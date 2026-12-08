"""Explicit bounded parallel advisory calls in stop-between-waves batches."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import sys

import configward_agents as agents
import configward_quality_gate as gate
import configward_runtime as runtime
import configward_runtime_batch as sequential
import configward_workflow as workflow


PREVIEW_FORMAT = "configward-runtime-parallel-preview-v1"
RESULT_FORMAT = "configward-runtime-parallel-result-v1"
RECOVERY_FORMAT = "configward-runtime-parallel-recovery-v1"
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
    requests = sequential._requests(plan, jobs)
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


def _validate_recovery_row(row, job, request, position, wave):
    base = _row(job, request, position, wave)
    if (not isinstance(row, dict) or type(row.get("job")) is not int
            or type(row.get("wave")) is not int
            or any(row.get(key) != value for key, value in base.items())):
        raise runtime.RuntimeError("Previous parallel result order or assignment differs.")
    fields = (*base, "status")
    status = row.get("status")
    if status == "needs-human-review":
        workflow._fields(row, (*fields, "result"), "Prior advisory result")
        result = row["result"]
        bindings = ("task", "provider", "phase", "snapshot", "ticket", "approval_sha256")
        workflow._fields(result, (*bindings, "format", "status", "model_output", "notice"),
                         "Prior Runtime result")
        if (result["format"] != runtime.RESULT_FORMAT or result["status"] != status
                or result["notice"] != request["notice"]
                or any(result[key] != request[key] for key in bindings)):
            raise runtime.RuntimeError("Prior advisory result does not match the reviewed invocation.")
        runtime._validate_message(result["model_output"])
    elif status in ("failed", "not-started"):
        workflow._fields(row, (*fields, "reason"), "Prior incomplete result")
        allowed = (("wave-preflight-failed", "invocation-or-revalidation-failed",
                    "result-binding-mismatch") if status == "failed"
                   else ("wave-preflight-failed", "previous-wave-failed"))
        if row["reason"] not in allowed:
            raise runtime.RuntimeError("Unsupported previous parallel failure record.")
    else:
        raise runtime.RuntimeError("Unsupported previous parallel result status.")


def recovery_preview(plan, spec, previous, *, retry_failed=False):
    """Propose remaining parallel work without launching or forwarding responses."""
    if type(retry_failed) is not bool:
        raise runtime.RuntimeError("Retry selection must be explicit.")
    workflow._fields(previous, ("format", "approval_sha256", "execution", "workers",
                                "waves", "status", "results", "notice"),
                     "Previous parallel result")
    if previous["format"] != RESULT_FORMAT or previous["notice"] != NOTICE:
        raise runtime.RuntimeError("Expected a supported parallel batch result.")
    jobs, _ = sequential._jobs(spec)
    workers = _workers(previous["workers"], len(jobs))
    rows = previous["results"]
    if not isinstance(rows, list) or len(rows) != len(jobs):
        raise runtime.RuntimeError("Previous batch must contain every result row in order.")
    reviewed = preview(plan, spec, workers=workers)
    waves = previous["waves"]
    if (previous["approval_sha256"] != reviewed["approval_sha256"]
            or previous["execution"] != reviewed["execution"]
            or not isinstance(waves, list)
            or any(not isinstance(wave, list)
                   or any(type(position) is not int for position in wave) for wave in waves)
            or waves != reviewed["waves"]):
        raise runtime.RuntimeError("Previous parallel batch no longer matches the original inputs.")

    selected, decisions = [], []
    stopped = False
    for wave, positions in enumerate(reviewed["waves"], 1):
        wave_rows = [rows[position - 1] for position in positions]
        for position, row in zip(positions, wave_rows):
            _validate_recovery_row(row, jobs[position - 1], reviewed["requests"][position - 1],
                                   position, wave)
        if stopped:
            valid = all(row["status"] == "not-started"
                        and row["reason"] == "previous-wave-failed" for row in wave_rows)
        elif any(row.get("reason") == "wave-preflight-failed" for row in wave_rows):
            # A preflight failure launches no calls in this wave.
            valid = (any(row["status"] == "failed" for row in wave_rows)
                     and all(row["status"] in ("failed", "not-started")
                             and row["reason"] == "wave-preflight-failed" for row in wave_rows))
            stopped = True
        else:
            # Once submitted, every job in a wave must return or fail.
            valid = all(row["status"] in ("failed", "needs-human-review") for row in wave_rows)
            stopped = any(row["status"] == "failed" for row in wave_rows)
        if not valid:
            raise runtime.RuntimeError("Previous results violate parallel stop-between-waves order.")

        for position, row in zip(positions, wave_rows):
            status = row["status"]
            if status == "needs-human-review":
                decision = "retain-for-human-review"
            elif status == "failed":
                decision = "propose-retry" if retry_failed else "inspect-failed-call"
            else:
                decision = "propose-unstarted"
            if decision in ("propose-retry", "propose-unstarted"):
                selected.append(dict(jobs[position - 1]))
            decisions.append({"job": position, "wave": wave, "task": row["task"],
                              "provider": row["provider"], "previous_status": status,
                              "decision": decision})
    if previous["status"] != ("stopped" if stopped else "needs-human-review"):
        raise runtime.RuntimeError("Previous parallel status contradicts its result rows.")
    next_workers = min(workers, len(selected)) if selected else None
    return {
        "format": RECOVERY_FORMAT,
        "status": "ready-for-review" if selected else "nothing-selected",
        "original_approval_sha256": reviewed["approval_sha256"],
        "previous_result_sha256": agents._digest(previous),
        "retry_failed": retry_failed,
        "decisions": decisions,
        "next_batch": {"format": sequential.SPEC_FORMAT, "jobs": selected} if selected else None,
        "next_workers": next_workers,
        "next_execution": ("sequential" if next_workers == 1 else "parallel" if selected else None),
        "notice": ("Read-only recovery proposal based on caller-supplied results, not proof "
                   "of execution. Inspect process state, prior outputs, failure causes and "
                   "costs before proceeding. No model output is forwarded, no tasks are "
                   "launched and no workflow changes occur. A fresh ordinary batch preview "
                   "and explicit authorization are required; single-job proposals use the "
                   "sequential Runtime. Existing responses still require human review."),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("preview", "run", "recovery-preview"):
        command = commands.add_parser(name)
        command.add_argument("plan", help="Existing validated workflow JSON")
        command.add_argument("batch", help="Explicit local runtime batch JSON")
        if name != "recovery-preview":
            command.add_argument("--workers", type=int, default=2,
                                 help="Concurrent jobs per wave, two to job count")
        if name == "run":
            command.add_argument("--approve", required=True, help="Reviewed parallel preview digest")
        if name == "recovery-preview":
            command.add_argument("previous", help="Original parallel result JSON")
            command.add_argument("--retry-failed", action="store_true",
                                 help="Include failed calls in the new proposal")
    args = parser.parse_args(argv)
    try:
        plan = workflow.read_plan(args.plan)
        spec = agents._read_document(args.batch)
        if args.command == "recovery-preview":
            previous = gate._json(gate._read(args.previous, sequential.MAX_RECOVERY_RESULT_BYTES))
            output = recovery_preview(plan, spec, previous, retry_failed=args.retry_failed)
        else:
            output = (preview(plan, spec, workers=args.workers) if args.command == "preview"
                      else run(plan, spec, approval=args.approve, workers=args.workers))
        workflow._write_json(output)
    except (runtime.RuntimeError, workflow.WorkflowError, gate.GateError) as exc:
        print("Parallel runtime: " + str(exc), file=sys.stderr)
        return 2
    except (OSError, ValueError, UnicodeError, RecursionError, TypeError):
        print("Parallel runtime: could not process the selected input.", file=sys.stderr)
        return 2
    return int(output.get("status") == "stopped")


if __name__ == "__main__":
    raise SystemExit(main())
