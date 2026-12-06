# Intelligent Orchestrator (source preview)

The orchestrator connects the existing Workflow, Adaptive Agent Router,
Context Intelligence and sequential/parallel advisory Runtime in one
explicit preview/approval flow. It does not infer a user's task from free
text, execute implementation or tests, or automatically read memory.
The separately controlled Quality Gate remains the place to evaluate
trusted test evidence; advisory model output never satisfies it by itself.

Install from a reviewed source checkout. The published 0.4.0 package
does not include this command. Use an existing workflow plan and the
explicit provider profiles described in the [Router guide](router.md).
The policy's cost/latency estimates and capabilities are caller-supplied,
not measured rankings or spending guarantees.

Create an orchestration specification, for example:

~~~json
{
  "format": "configward-orchestrator-spec-v1",
  "workers": 1,
  "executables": {
    "codex": "/absolute/reviewed/path/to/codex",
    "claude": "/absolute/reviewed/path/to/claude"
  },
  "tasks": [
    {
      "task": "task-1",
      "risk": "low",
      "complexity": "low",
      "allow_external_model": true,
      "context": null
    }
  ]
}
~~~

Provide exactly one absolute executable path per provider in the policy
and one to four distinct explicit tasks. Workers must be one through
the task count. One uses sequential execution; more than one uses the
existing parallel waves and their stop-between-waves behavior. The
workflow must already have current advisory assignments for every
selected task; implementation/test phases remain manual. The same
provider may be selected for multiple different tasks. No fallback is
performed if an installation is absent.

For explicitly reviewed context, replace null with an object:

~~~json
{
  "file": "/absolute/path/to/context.txt",
  "report": null,
  "tokenizer": null
}
~~~

Both optional fields must either be null or be absolute local paths to
a prepared Context Intelligence report and its reviewed tokenizer.
For the latter case, create the context artifact with the separate
[Context Intelligence prepare and extract procedure](context.md).
Install the tokens extra for this revalidation. The orchestrator reruns
extraction, checks the exact selected context text and prompt digest,
and includes the measured prompt tokens and report/tokenizer digests.
It never queries the memory database on its own. Without the report
and tokenizer, the selected file is ordinary reviewed text context;
the Runtime still checks recognized task-context bindings.

## Preview

~~~sh
configward --tool orchestrate preview workflow.json router-policy.json orchestration.json
~~~

First the Router tests feasibility at a zero-byte lower bound. If not
all selected tasks are viable even with no context, the entire proposal
is blocked and no context files are opened. No executable is launched.
For viable tasks, selected context files are read with bounded checks
and their decoded UTF-8 byte lengths are measured (the UTF-8 BOM, if
present, is not part of transmitted text). If context is nonempty,
reroute using these actual sizes. All requested tasks must receive an
assignment; a partial result is not approved or executed.

Only then create the existing Runtime batch preview with the chosen
providers and worker count. Check that the exact prompts match the
ones measured before routing. This protects against a context change
between those stages. The output shows assignments, rejection reasons,
context measurements, exact batch inputs and Runtime requests. A
ready preview includes private task text, context and executable
paths; do not publish it. It is not a signature, and the declared
external-model permission must be reviewed by the user.

## Run after review

~~~sh
configward --tool orchestrate run workflow.json router-policy.json orchestration.json --approve COPY_ORCHESTRATION_DIGEST
~~~

The approval binds the current plan, policy, spec, selected context
and reviewed Runtime preview. Run recomputes all of it and requires the
same digest, then delegates to the existing Runtime with its own
underlying approval. Runtime revalidates the batch and each job before
invocation. A failed or changed job stops subsequent jobs/waves as
documented in the [Runtime guide](runtime.md). Already submitted
parallel jobs may finish. There is no automatic retry or provider
switch, inter-agent context sharing or workflow update.

Exit 0: a complete preview is ready for review, or Runtime output
requires human review. Exit 1: a route was blocked or execution stopped.
Exit 2: invalid input, stale approval or inconsistent validation.
The nested runtime_result can be extracted for the existing Dashboard
import; the wrapper is not itself a Dashboard artifact.

This module does not claim that explicit profile estimates reflect
provider quality, price, latency or actual usage. A byte count limits
the selected context, not the full provider context window. Optional
local token measurements exclude provider framing, tools and billing.
Approval checks are consistency checks, not authorization or an OS
sandbox. Use trusted local directories and separate reviewed agent
installations; permissions, credentials, hooks and host resources
remain subject to client and environment configuration. A live call
may transmit the task/context and incur costs. CI uses synthetic
responses and an actual locally trained tokenizer; it makes no live
provider calls or independent performance claims.

## Planning efficiency

The Router reuses the freshly computed workflow status in its schedule.
The orchestrator builds the selected task packets from one fresh schedule
per measurement pass, and the Runtime batch uses one schedule for all its
preview requests. These are operation-local calculations, not a persistent
cache. Each new route, preview, approval and invocation still validates the
current inputs; context and executable checks remain per request. Prepared
context extraction retains its own independent validation. The performance
regressions measure validation call counts, not real provider latency.
