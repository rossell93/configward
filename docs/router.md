# Adaptive Agent Router (source preview)

The dependency-free router recommends providers for explicitly selected
workflow tasks. It does not launch agents, alter the workflow, select an
actual model revision, read memory, inspect source code or fetch pricing.
It uses caller-declared capability profiles and estimates, not measured
provider performance.

## 1. Declare the routing policy

The following numbers and capability levels are illustrative synthetic
inputs, not real provider prices or comparative quality measurements.
Replace them with estimates and suitability limits you have reviewed.

~~~json
{
  "format": "configward-router-policy-v1",
  "objective": "min-cost",
  "max_estimated_cost_usd_micros": 100000,
  "max_total_timeout_seconds": 300,
  "profiles": [
    {
      "provider": "codex",
      "phases": ["plan", "review", "verify"],
      "max_risk": "medium",
      "max_complexity": "medium",
      "max_context_bytes": 8000,
      "estimated_cost_usd_micros": 20000,
      "estimated_latency_ms": 10000,
      "timeout_seconds": 120
    },
    {
      "provider": "claude",
      "phases": ["plan", "review", "verify"],
      "max_risk": "medium",
      "max_complexity": "medium",
      "max_context_bytes": 8000,
      "estimated_cost_usd_micros": 15000,
      "estimated_latency_ms": 15000,
      "timeout_seconds": 120
    }
  ]
}
~~~

Profiles are explicit, at most one per supported provider (Codex or Claude
Code). Risk and complexity labels are low, medium or high; they express the
caller's suitability judgment, not verified permissions or security guarantees.
The cost unit is one millionth of a US dollar; zero is a declared zero
estimate, not proof of free execution. Latency estimates are milliseconds
per advisory call. Requested timeouts are 1–600 seconds per call and
at most 600 seconds in total, consistent with the Runtime batch limit.

## 2. Declare task requirements

Select existing task IDs, in order of priority. The risk, complexity and
context byte size are explicit caller declarations, not inferred from task
titles. Do not mark sensitive or local-only tasks as externally permitted.

~~~json
{
  "format": "configward-router-request-v1",
  "tasks": [
    {
      "task": "task-1",
      "risk": "medium",
      "complexity": "medium",
      "context_bytes": 4000,
      "allow_external_model": true
    }
  ]
}
~~~

Select one to four distinct tasks. Even with zero extra context bytes, task
instructions and acceptance criteria may be transmitted by a later model
invocation, so external-model permission must be explicit. The router
does not transfer anything. Context size is not independently checked
against a file; review the actual context before a Runtime preview.

## 3. Generate recommendations

~~~sh
python -m configward_router workflow.json router-policy.json router-request.json
~~~

The router validates the current workflow and uses the same default role
assignment as the advisory Runtime. Completed tasks, dependency-blocked
tasks, tasks without a current Runtime assignment, non-advisory phases and
tasks without external-model permission receive explicit reasons rather
than an execution proposal.

For ready advisory tasks, profiles must satisfy the declared phase,
risk, complexity, context and individual budget constraints. The router
enumerates the bounded combinations of eligible providers or no assignment.
It maximizes the number of proposed tasks, then prefers tasks earlier in the
request order, and then minimizes total declared cost or latency according
to the policy's objective. Secondary resource, requested timeout and
provider-name tie-breakers are deterministic. It never uses the provider
name as a proxy for quality.

The report includes candidate rejection reasons, selected providers, role,
phase, existing handoff tickets, estimated totals and a digest of the plan,
policy and request. Exit 0 means every requested task received a proposal;
exit 1 means partial or unrouted; exit 2 means invalid input. A proposal is
not an approval, signature, authenticated measurement or executable batch.

### Optional budget diagnostics

Add `--explain-budget` to the command to include a read-only
`budget_diagnostics` section. It enumerates cost/timeout budget pairs for
covering every currently compatible task, ignoring only the two caller-set
budget constraints during this additional calculation. It preserves all
phase, risk, complexity, context, permission and current assignment checks.
Tasks failing those checks appear separately in `excluded_tasks`.

The frontier lists nondominated pairs of minimum estimated cost budget
and minimum summed requested timeout budget, sorted by cost. Each pair
indicates whether it fits the current policy. Alternatives cannot exceed
the Router's hard maximum policy cost or the Runtime's 600-second total
timeout limit. An empty frontier distinguishes no compatible tasks from
compatible tasks that cannot all fit within these hard limits.
The normal route, selected providers, snapshot and exit code remain
unchanged. This diagnostic is not an approval, spending recommendation,
measurement of elapsed time or provider quality comparison.

## 4. Review and invoke separately

To act on a proposal, explicitly choose a reviewed executable and context,
and use the existing [Runtime](runtime.md) preview and approval procedure.
The router's digest and ticket do not replace Runtime approval. If any
input changes, regenerate the route and preview. Model selection and
credentials remain in the reviewed CLI configuration. There are no
automatic retries, fallbacks or switches between providers.

Estimated cost and requested timeout constraints do not enforce a real
provider spending limit or guarantee wall-clock duration. The current
Runtime requests advisory plan, review and verify work only; implementation
and test execution still require a separately controlled process. Use
measured results from a fair comparative study to improve profiles over
time; the router does not learn from the benchmark automatically.
