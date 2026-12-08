"""Deterministic, budget-aware advisory routing over the existing Workflow."""

import argparse
from itertools import product
import sys

import configward_agents as agents
import configward_runtime as runtime
import configward_runtime_batch as runtime_batch
import configward_workflow as workflow


POLICY_FORMAT = "configward-router-policy-v1"
REQUEST_FORMAT = "configward-router-request-v1"
REPORT_FORMAT = "configward-router-report-v1"
PROVIDERS = ("claude", "codex")
LEVELS = ("low", "medium", "high")
OBJECTIVES = ("min-cost", "min-latency")
MAX_ESTIMATE = 10**12
NOTICE = ("Routing proposals only; no agents, models, commands or network requests launched. "
          "Capabilities, risk labels, context sizes, cost and latency estimates are supplied "
          "by the caller, not measured provider quality or verified prices. Estimated cost "
          "and timeout budgets are planning constraints, not billing or execution guarantees. "
          "The current Runtime supports advisory phases only. Review each selected provider, "
          "actual context and explicit Runtime preview before any invocation.")


class RouterError(ValueError):
    """Expected invalid routing input."""


def _integer(value, low, high, label):
    if type(value) is not int or not low <= value <= high:
        raise RouterError(label + " is outside its integer range.")
    return value


def _choice(value, choices, label):
    if not isinstance(value, str) or value not in choices:
        raise RouterError("Unsupported " + label + ".")
    return value


def validate_policy(policy):
    workflow._fields(policy, ("format", "objective", "max_estimated_cost_usd_micros",
                              "max_total_timeout_seconds", "profiles"), "Router policy")
    if policy["format"] != POLICY_FORMAT:
        raise RouterError("Unsupported router policy format.")
    _choice(policy["objective"], OBJECTIVES, "routing objective")
    _integer(policy["max_estimated_cost_usd_micros"], 0, MAX_ESTIMATE, "Cost budget")
    _integer(policy["max_total_timeout_seconds"], 1, runtime_batch.MAX_TOTAL_TIMEOUT,
             "Requested timeout budget")
    profiles = policy["profiles"]
    if not isinstance(profiles, list) or not 1 <= len(profiles) <= len(PROVIDERS):
        raise RouterError("Provide one or two explicit provider profiles.")
    seen = set()
    for profile in profiles:
        workflow._fields(profile, ("provider", "phases", "max_risk", "max_complexity",
                                  "max_context_bytes", "estimated_cost_usd_micros",
                                  "estimated_latency_ms", "timeout_seconds"),
                         "Provider profile")
        provider = _choice(profile["provider"], PROVIDERS, "provider")
        if provider in seen:
            raise RouterError("Repeated provider profile.")
        seen.add(provider)
        phases = profile["phases"]
        if (not isinstance(phases, list) or not 1 <= len(phases) <= len(runtime.PHASES)
                or any(not isinstance(phase, str) or phase not in runtime.PHASES
                       for phase in phases) or len(set(phases)) != len(phases)):
            raise RouterError("Provider phases must be unique supported advisory phases.")
        _choice(profile["max_risk"], LEVELS, "declared risk suitability")
        _choice(profile["max_complexity"], LEVELS, "declared complexity suitability")
        _integer(profile["max_context_bytes"], 0, runtime.MAX_CONTEXT, "Provider context limit")
        _integer(profile["estimated_cost_usd_micros"], 0, MAX_ESTIMATE, "Estimated cost")
        _integer(profile["estimated_latency_ms"], 0, MAX_ESTIMATE, "Estimated latency")
        _integer(profile["timeout_seconds"], 1, 600, "Requested timeout")
    return policy


def validate_request(request):
    workflow._fields(request, ("format", "tasks"), "Router request")
    if request["format"] != REQUEST_FORMAT:
        raise RouterError("Unsupported router request format.")
    tasks = request["tasks"]
    if not isinstance(tasks, list) or not 1 <= len(tasks) <= runtime_batch.MAX_JOBS:
        raise RouterError("Select one to four explicit tasks.")
    seen = set()
    for task in tasks:
        workflow._fields(task, ("task", "risk", "complexity", "context_bytes",
                                "allow_external_model"), "Task requirements")
        identifier = workflow._id(task["task"])
        if identifier in seen:
            raise RouterError("Repeated selected task.")
        seen.add(identifier)
        _choice(task["risk"], LEVELS, "task risk label")
        _choice(task["complexity"], LEVELS, "task complexity label")
        _integer(task["context_bytes"], 0, runtime.MAX_CONTEXT, "Declared context bytes")
        if type(task["allow_external_model"]) is not bool:
            raise RouterError("Explicit external model permission must be a boolean.")
    return request


def _profile_reasons(profile, requirement, phase, policy):
    reasons = []
    if phase not in profile["phases"]:
        reasons.append("phase-not-supported")
    for field in ("risk", "complexity"):
        if LEVELS.index(requirement[field]) > LEVELS.index(profile["max_" + field]):
            reasons.append(field + "-exceeds-profile")
    if requirement["context_bytes"] > profile["max_context_bytes"]:
        reasons.append("context-exceeds-profile")
    if profile["estimated_cost_usd_micros"] > policy["max_estimated_cost_usd_micros"]:
        reasons.append("cost-exceeds-batch-budget")
    if profile["timeout_seconds"] > policy["max_total_timeout_seconds"]:
        reasons.append("timeout-exceeds-batch-budget")
    return reasons


def _best_combination(choices, policy):
    """Enumerate at most 3**4 options; optimize feasible count, then request order."""
    best = None
    best_key = None
    for selection in product(*choices):
        selected = [profile for profile in selection if profile is not None]
        cost = sum(profile["estimated_cost_usd_micros"] for profile in selected)
        latency = sum(profile["estimated_latency_ms"] for profile in selected)
        timeout = sum(profile["timeout_seconds"] for profile in selected)
        if (cost > policy["max_estimated_cost_usd_micros"]
                or timeout > policy["max_total_timeout_seconds"]):
            continue
        resources = (cost, latency) if policy["objective"] == "min-cost" else (latency, cost)
        # A task earlier in the explicit request wins a coverage tie. The
        # final tie-break is a fixed provider ordering, not a quality ranking.
        key = (-len(selected), tuple(profile is None for profile in selection),
               *resources, timeout,
               tuple(profile["provider"] if profile is not None else "" for profile in selection))
        if best_key is None or key < best_key:
            best, best_key = (selection, cost, latency, timeout), key
    # All-none is always feasible for a validated nonnegative budget.
    return best


def _budget_diagnostics(rows, policy):
    """Minimum cost/timeout trade-offs for currently compatible tasks only."""
    budget_reasons = {"cost-exceeds-batch-budget", "timeout-exceeds-batch-budget"}
    targets, excluded, choices = [], [], []
    for row in rows:
        candidates = [candidate for candidate in row["candidates"]
                      if set(candidate["reasons"]) <= budget_reasons]
        if candidates:
            targets.append(row["task"])
            choices.append(candidates)
        else:
            excluded.append(row["task"])
    pairs = set()
    if choices:
        for combination in product(*choices):
            cost = sum(p["estimated_cost_usd_micros"] for p in combination)
            timeout = sum(p["timeout_seconds"] for p in combination)
            if cost <= MAX_ESTIMATE and timeout <= runtime_batch.MAX_TOTAL_TIMEOUT:
                pairs.add((cost, timeout))
    frontier = []
    best_timeout = runtime_batch.MAX_TOTAL_TIMEOUT + 1
    for cost, timeout in sorted(pairs):
        if timeout >= best_timeout:
            continue
        best_timeout = timeout
        frontier.append({
            "min_estimated_cost_budget_usd_micros": cost,
            "min_requested_timeout_budget_seconds": timeout,
            "within_current_budget": (
                cost <= policy["max_estimated_cost_usd_micros"]
                and timeout <= policy["max_total_timeout_seconds"]),
        })
    return {
        "target_tasks": targets, "excluded_tasks": excluded,
        "status": ("available" if frontier else
                   "unattainable-within-router-limits" if targets else
                   "no-compatible-tasks"),
        "frontier": frontier,
        "notice": ("Planning alternatives for the listed compatible tasks only, "
                   "not approvals or measured costs or elapsed time. All other "
                   "constraints and hard Router limits remain unchanged."),
    }


def route(plan, policy, request, *, explain_budget=False):
    """Return read-only proposals tied to the exact plan, policy and requirements."""
    validate_policy(policy)
    validate_request(request)
    report = workflow.status(plan)
    schedule = agents._schedule_from_status(plan, report)  # Same fresh validated plan.
    state = {item["task"]: item for item in report["tasks"]}
    available = {item["task"]: item for item in schedule["proposals"]}
    profiles = sorted(policy["profiles"], key=lambda item: item["provider"])
    rows, choices = [], []
    for requirement in request["tasks"]:
        identifier = requirement["task"]
        if identifier not in state:
            raise RouterError("Selected task is absent from the workflow.")
        item = state[identifier]
        phase = item["next_phase"]
        row = {"task": identifier, "phase": phase,
               "role": agents.PHASE_ROLES[phase] if phase is not None else None,
               "candidates": [], "reasons": [], "selected": None}
        eligible = []
        if item["state"] == "recorded-complete":
            row["reasons"].append("already-recorded-complete")
        elif item["state"] == "blocked":
            row["reasons"].append("workflow-dependency-blocked")
        elif phase not in runtime.PHASES:
            row["reasons"].append("manual-phase-required")
        elif not requirement["allow_external_model"]:
            row["reasons"].append("external-model-not-permitted")
        elif identifier not in available:
            row["reasons"].append("no-current-runtime-assignment")
        else:
            for profile in profiles:
                reasons = _profile_reasons(profile, requirement, phase, policy)
                row["candidates"].append({
                    "provider": profile["provider"], "eligible": not reasons, "reasons": reasons,
                    "estimated_cost_usd_micros": profile["estimated_cost_usd_micros"],
                    "estimated_latency_ms": profile["estimated_latency_ms"],
                    "timeout_seconds": profile["timeout_seconds"],
                })
                if not reasons:
                    eligible.append(profile)
            if not eligible:
                row["reasons"].append("no-eligible-profile")
        rows.append(row)
        choices.append([None, *eligible])

    selection, cost, latency, timeout = _best_combination(choices, policy)
    for row, profile, options in zip(rows, selection, choices):
        if profile is not None:
            row["status"] = "proposed"
            row["selected"] = {
                "provider": profile["provider"],
                "estimated_cost_usd_micros": profile["estimated_cost_usd_micros"],
                "estimated_latency_ms": profile["estimated_latency_ms"],
                "timeout_seconds": profile["timeout_seconds"],
                "ticket": available[row["task"]]["ticket"],
            }
        else:
            row["status"] = "unrouted"
            if len(options) > 1:
                row["reasons"].append("batch-budget-or-request-priority")
    count = sum(row["status"] == "proposed" for row in rows)
    result = {
        "format": REPORT_FORMAT,
        "snapshot_sha256": agents._digest({"plan": plan, "policy": policy, "request": request}),
        "workflow_schedule_snapshot": schedule["snapshot"],
        "status": "proposed" if count == len(rows) else "partial" if count else "unrouted",
        "objective": policy["objective"],
        "selected_tasks": count,
        "requested_tasks": len(rows),
        "estimated_cost_usd_micros": cost,
        "estimated_sequential_latency_ms": latency,
        "requested_total_timeout_seconds": timeout,
        "max_estimated_cost_usd_micros": policy["max_estimated_cost_usd_micros"],
        "max_total_timeout_seconds": policy["max_total_timeout_seconds"],
        "tasks": rows,
        "notice": NOTICE,
    }
    if explain_budget:
        result["budget_diagnostics"] = _budget_diagnostics(rows, policy)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", help="Existing validated workflow JSON")
    parser.add_argument("policy", help="Explicit reviewed routing policy JSON")
    parser.add_argument("request", help="Explicit task requirements JSON, in priority order")
    parser.add_argument("--explain-budget", action="store_true",
                        help="Show minimal estimated budget trade-offs; no policy changes")
    args = parser.parse_args(argv)
    try:
        plan = workflow.read_plan(args.plan)
        result = route(plan, agents._read_document(args.policy), agents._read_document(args.request),
                       explain_budget=args.explain_budget)
        workflow._write_json(result)
    except (RouterError, workflow.WorkflowError) as exc:
        print("Router: " + str(exc), file=sys.stderr)
        return 2
    except (OSError, ValueError, UnicodeError, RecursionError, TypeError):
        print("Router: could not process the selected input.", file=sys.stderr)
        return 2
    return int(result["status"] != "proposed")


if __name__ == "__main__":
    raise SystemExit(main())
