# ConfigWard Agents (development preview)

Agents is a deterministic role-based coordination planner for ConfigWard
Workflow. It proposes assignments and packages explicit handoffs; it does
not call Claude, Codex or other models, start processes, spawn workers,
execute tests, grant permissions or launch agents.

Install from a reviewed checkout using `python -m pip install .`.

## Schedule and handoff

Start with a valid [Workflow plan](workflow.md), then run:

~~~sh
configward-agents roster > roster.json
configward-agents schedule workflow.json --roster roster.json --max-parallel 4
configward-agents handoff workflow.json task-1 --roster roster.json --max-parallel 4
~~~

The default roster is a set of five role labels: planner, developer,
tester, reviewer and verifier. These labels do not represent connected
agents, available workers, separate people or permission grants.
An explicit roster can define up to 24 labels, each with one or more
recognized roles. For example:

~~~json
{"format":"configward-agents-roster-v1","agents":[
  {"id":"planning","roles":["planner"]},
  {"id":"engineering","roles":["developer","tester"]},
  {"id":"review","roles":["reviewer","verifier"]}
]}
~~~

The planner respects Workflow dependency and phase order. It matches ready
tasks to compatible roles via deterministic bipartite matching, proposing
at most one task phase per agent label and no more than the chosen 1–8
assignment limit. Plan order determines priority. Pending work identifies
capacity or missing roles; blocked tasks remain separate.

A schedule omits titles and evidence. A handoff explicitly exports the
selected task's title, criteria, phase, role guidance and assignment ticket.
Review this user-authored text before supplying it to any actual agent.
No handoff includes previous evidence or reads project files or Memory.

## Record the observed results

After humans or separately authorized tools actually perform the proposed
work, prepare a JSON result file in this shape, using the snapshot and
tickets returned by the schedule:

~~~json
{"format":"configward-agents-results-v1",
 "snapshot":"COPY_SNAPSHOT_FROM_SCHEDULE",
 "results":[{"ticket":"COPY_TICKET_FROM_SCHEDULE",
             "evidence":"Record the actual observed result here."}]}
~~~

~~~sh
configward-agents accept workflow.json results.json --roster roster.json --max-parallel 4 > workflow-next.json
configward-workflow status workflow-next.json
~~~

Use a **new output file**. Shell redirection to the input path can destroy
it before the command starts. Accept validates every result against the
same current plan, normalized roster and assignment limit, then returns
a revised Workflow document. Unknown, repeated or stale tickets are
rejected. Evidence must be nonempty and within the existing Workflow
limit. A partial batch is allowed; after recording any result, schedule
again against the revised plan. Review remaining results against the new
snapshot; never simply relabel stale results. To record simultaneous
results from one snapshot, submit them together.

Snapshot hashes detect changed input, not authenticity. A ticket is not
a secret, a permission token, a signature, a durable lock or proof that
work was performed. Recreating an identical snapshot reproduces its
tickets. The scheduler does not check external worker availability or
file-level conflicts between tasks; coordinate real concurrent edits
and independent review separately. Recording evidence does not establish
successful tests, trustworthy identity or reviewer independence.

## Boundaries

All output is local JSON; no mandatory external dependencies. Roster and
result files are limited to 64,000 bytes and use strict JSON. Workflow
retains its own validation and resource limits. Commands do not modify
source files or the input documents. The explicit handoff and accepted
workflow outputs contain user-authored text, which may be sensitive.
Keep actual credentials and private logs out of plan and result files.

This is a manual coordination foundation, not a fully autonomous
multi-agent runtime. The published v0.3.0 distribution does not yet include
it. The tests cover deterministic matching, dependency gates, stale
results, all-or-nothing validation, role coverage, and non-execution.
