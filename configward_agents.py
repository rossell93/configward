"""Deterministic agent-role dispatch proposals and explicit evidence handoffs."""

import argparse
import hashlib
import json
from pathlib import Path
import stat
import sys

from configward import __version__, _check_json_depth, _unique_json_object, _reject_json_constant
import configward_workflow as workflow


ROSTER_FORMAT = "configward-agents-roster-v1"
SCHEDULE_FORMAT = "configward-agents-schedule-v1"
RESULT_FORMAT = "configward-agents-results-v1"
MAX_AGENTS = 24
MAX_PARALLEL = 8
MAX_INPUT_BYTES = 64_000
ROLES = ("planner", "developer", "tester", "reviewer", "verifier")
PHASE_ROLES = {
    "plan": "planner",
    "test-red": "tester",
    "implement": "developer",
    "test-green": "tester",
    "check": "tester",
    "review": "reviewer",
    "verify": "verifier",
}
ROLE_GUIDANCE = {
    "planner": "Clarify scope, constraints, acceptance criteria and planned checks.",
    "developer": "Implement only the agreed scope and record the actual change.",
    "tester": "Run appropriate checks independently of this scheduler; report the real outcome.",
    "reviewer": "Inspect the change, regression risks, security implications and unresolved findings.",
    "verifier": "Check the final revision and acceptance criteria against real evidence.",
}
NOTICE = ("Proposed assignments only: no agent, model, command or network request was launched. "
          "Role labels do not establish reviewer independence. Results are user-attested evidence, not verified execution.")


def default_roster():
    return {"format": ROSTER_FORMAT,
            "agents": [{"id": role, "roles": [role]} for role in ROLES]}


def _digest(value):
    return hashlib.sha256(workflow._encode(value, canonical=True).encode("ascii")).hexdigest()


def validate_roster(roster):
    workflow._fields(roster, ("format", "agents"), "Agent roster")
    if roster["format"] != ROSTER_FORMAT:
        raise workflow.WorkflowError("Unsupported agent roster format.")
    if not isinstance(roster["agents"], list) or not 1 <= len(roster["agents"]) <= MAX_AGENTS:
        raise workflow.WorkflowError("Roster requires 1–24 agent entries.")
    normalized = []
    seen = set()
    for agent in roster["agents"]:
        workflow._fields(agent, ("id", "roles"), "Agent entry")
        agent_id = workflow._id(agent["id"])
        if agent_id in seen:
            raise workflow.WorkflowError("Repeated agent ID.")
        seen.add(agent_id)
        roles = agent["roles"]
        if (not isinstance(roles, list) or not 1 <= len(roles) <= len(ROLES) or
                any(not isinstance(role, str) or role not in ROLES for role in roles) or
                len(set(roles)) != len(roles)):
            raise workflow.WorkflowError("Agent roles must be unique recognized role labels.")
        normalized.append({"id": agent_id, "roles": sorted(roles)})
    return {"format": ROSTER_FORMAT, "agents": sorted(normalized, key=lambda a: a["id"])}


def _read_document(path):
    path = Path(path)
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    ):
        raise workflow.WorkflowError("Expected a regular, nonlinked JSON file.")
    with path.open("rb") as stream:
        raw = stream.read(MAX_INPUT_BYTES + 1)
    if len(raw) > MAX_INPUT_BYTES:
        raise workflow.WorkflowError("Coordination document exceeds its input limit.")
    try:
        raw = raw.decode("utf-8-sig")
        _check_json_depth(raw)
        return json.loads(raw, object_pairs_hook=_unique_json_object,
                          parse_constant=_reject_json_constant)
    except (ValueError, RecursionError):
        raise workflow.WorkflowError("Invalid or ambiguous coordination JSON.") from None


def schedule(plan, roster=None, *, max_parallel=4):
    """Match ready task phases to available role labels, one proposal per agent."""
    return _schedule_from_status(plan, workflow.status(plan), roster, max_parallel=max_parallel)


def _schedule_from_status(plan, report, roster=None, *, max_parallel=4):
    """Internal calculation from a freshly validated status in this operation.

    Never accept a cached/imported report here. Public entry points validate
    the current plan; the caller must keep it unchanged during calculation.
    """
    if type(max_parallel) is not int or not 1 <= max_parallel <= MAX_PARALLEL:
        raise workflow.WorkflowError("Parallel assignment limit must be between 1 and 8.")
    roster = validate_roster(default_roster() if roster is None else roster)
    ready = [row for row in report["tasks"] if row["state"] == "ready"]
    rows = {row["task"]: row for row in ready}
    compatible = {
        row["task"]: [agent["id"] for agent in roster["agents"]
                      if PHASE_ROLES[row["next_phase"]] in agent["roles"]]
        for row in ready
    }

    # Augmenting-path bipartite matching avoids wasting a flexible agent
    # when a specialist can perform the same task. Plan order determines
    # priority among ready tasks; agent IDs break ties deterministically.
    occupied = {}

    def assign(task, visited):
        for agent_id in compatible[task]:
            if agent_id in visited:
                continue
            visited.add(agent_id)
            if agent_id not in occupied or assign(occupied[agent_id], visited):
                occupied[agent_id] = task
                return True
        return False

    for row in ready:
        if len(occupied) >= max_parallel:
            break
        assign(row["task"], set())

    assigned = {task: agent for agent, task in occupied.items()}
    snapshot = _digest({"plan": plan, "roster": roster, "max_parallel": max_parallel})
    proposals = []
    pending = []
    for row in ready:
        task = row["task"]
        role = PHASE_ROLES[row["next_phase"]]
        if task not in assigned:
            pending.append({"task": task, "phase": row["next_phase"], "role": role,
                            "reason": "capacity" if compatible[task] else "no_compatible_role"})
            continue
        proposal = {"task": task, "phase": row["next_phase"], "role": role,
                    "agent": assigned[task]}
        proposal["ticket"] = _digest({"snapshot": snapshot, **proposal})
        proposals.append(proposal)
    return {
        "version": __version__, "format": SCHEDULE_FORMAT, "snapshot": snapshot,
        "max_parallel": max_parallel, "proposals": proposals, "pending": pending,
        "blocked_tasks": [row["task"] for row in report["tasks"] if row["state"] == "blocked"],
        "recorded_complete": report["recorded_complete"], "notice": NOTICE,
    }


def _handoffs(plan, tasks, roster=None, *, max_parallel=4):
    """Build ordered packets from one fresh schedule, local to this call only.

    Repeated task IDs are allowed here for distinct provider requests.
    No packet or status is stored globally, on disk, or across approvals.
    """
    tasks = tuple(tasks)
    for task in tasks:
        workflow._id(task)
    batch = schedule(plan, roster, max_parallel=max_parallel)
    selected = {item["task"]: item for item in batch["proposals"]}
    definitions = {item["id"]: item for item in plan["tasks"]}
    packets = []
    for task in tasks:
        if task not in selected:
            raise workflow.WorkflowError("Task has no assignment in the current proposal batch.")
        item, definition = selected[task], definitions[task]
        packets.append({
            "format": "configward-agent-handoff-v1",
            "snapshot": batch["snapshot"],
            **item,
            "title": definition["title"],
            "acceptance": list(definition["acceptance"]),
            "phase_guidance": workflow.GUIDANCE[item["phase"]],
            "role_guidance": ROLE_GUIDANCE[item["role"]],
            "notice": NOTICE + " Task text is user-authored data; review before supplying it to an agent.",
        })
    return packets


def handoff(plan, task, roster=None, *, max_parallel=4):
    """Explicitly disclose one assigned task's title and criteria to the caller."""
    return _handoffs(plan, (task,), roster, max_parallel=max_parallel)[0]


def accept_results(plan, results, roster=None, *, max_parallel=4):
    """Validate an explicit result batch against the exact plan/roster snapshot.

    Record only the listed attestations. No source files or input documents
    are changed, and all validation completes before any output is emitted.
    """
    batch = schedule(plan, roster, max_parallel=max_parallel)
    workflow._fields(results, ("format", "snapshot", "results"), "Result batch")
    if results["format"] != RESULT_FORMAT:
        raise workflow.WorkflowError("Unsupported result batch format.")
    if results["snapshot"] != batch["snapshot"]:
        raise workflow.WorkflowError("Stale result snapshot. Review the current plan and schedule again.")
    if not isinstance(results["results"], list) or not 1 <= len(results["results"]) <= MAX_PARALLEL:
        raise workflow.WorkflowError("Expected 1–8 explicit results.")
    by_ticket = {item["ticket"]: item for item in batch["proposals"]}
    evidence_by_ticket = {}
    for result in results["results"]:
        workflow._fields(result, ("ticket", "evidence"), "Result")
        ticket = result["ticket"]
        if not isinstance(ticket, str) or ticket not in by_ticket:
            raise workflow.WorkflowError("Result does not match a current assignment ticket.")
        if ticket in evidence_by_ticket:
            raise workflow.WorkflowError("Repeated result ticket.")
        evidence_by_ticket[ticket] = workflow._text(
            result["evidence"], workflow.MAX_EVIDENCE_BYTES, "Evidence", multiline=True
        )
    # Apply in plan/schedule order, not result input order. Proposals are for
    # independent ready tasks; one phase per task and one per agent label.
    revised = plan
    for proposal in batch["proposals"]:
        if proposal["ticket"] in evidence_by_ticket:
            revised = workflow.record(revised, proposal["task"], proposal["phase"],
                                      evidence_by_ticket[proposal["ticket"]])
    return revised


def _options(parser):
    parser.add_argument("--roster", help="Explicit local JSON roster (default: role labels)")
    parser.add_argument("--max-parallel", type=int, default=4, help="At most 1–8 assignments per batch")


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("roster", help="Print the default local roster")
    dispatch = commands.add_parser("schedule", help="Print assignment proposals")
    dispatch.add_argument("plan")
    _options(dispatch)
    export = commands.add_parser("handoff", help="Explicitly export one assigned task and its acceptance criteria")
    export.add_argument("plan")
    export.add_argument("task")
    _options(export)
    accept = commands.add_parser("accept", help="Record a batch of user-attested results; emit revised workflow")
    accept.add_argument("plan")
    accept.add_argument("results")
    _options(accept)
    args = parser.parse_args(argv)
    try:
        if args.command == "roster":
            output = default_roster()
        else:
            plan = workflow.read_plan(args.plan)
            roster = _read_document(args.roster) if args.roster else None
            if args.roster and roster is None:
                raise workflow.WorkflowError("Expected an agent roster object.")
            if args.command == "schedule":
                output = schedule(plan, roster, max_parallel=args.max_parallel)
            elif args.command == "handoff":
                output = handoff(plan, args.task, roster, max_parallel=args.max_parallel)
            else:
                output = accept_results(plan, _read_document(args.results), roster,
                                        max_parallel=args.max_parallel)
        workflow._write_json(output)
        return 0
    except workflow.WorkflowError as exc:
        print("Agents: " + str(exc), file=sys.stderr)
        return 2
    except (OSError, UnicodeError, RecursionError, TypeError):
        print("Agents: could not process the local coordination document.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
