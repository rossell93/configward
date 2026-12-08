# ConfigWard Agent Runtime (development preview)

The runtime connects a ready Workflow task to exactly one explicitly
selected, already-installed Codex CLI or Claude Code CLI using its documented
non-interactive mode. It is intentionally advisory: it supports plan, review and verify
phases, not autonomous implementation or test execution. The caller must
review the model output and independently verify evidence before advancing
a plan. The published 0.4.0 wheel does not contain this adapter.

Install from a reviewed development checkout with `python -m pip install .`.
Install and authenticate the official Codex or Claude Code CLI separately.
Review its configuration, permissions, hooks and MCP servers before use.
Claude bare mode uses provider credentials rather than subscription OAuth;
configure these separately using the official instructions. Never pass an API
key as an argument or include it in the plan or context. The adapter
does not install a CLI, provision credentials or log in.

## Preview, then explicitly invoke

Prepare a valid Workflow plan as described in [Workflow](workflow.md).
Select one ready task and the absolute path of a reviewed native agent
executable. Use exactly one of `--codex` or `--claude`. On Windows, select the actual .exe, not a .cmd/.bat wrapper.

~~~sh
python -m configward_runtime preview workflow.json task-1 --codex /absolute/path/to/codex --context review-context.txt
~~~

The optional context is a user-selected UTF-8 text file, at most 16 KB.
Do not include credentials, private logs, personal data or content the
user has not authorized sending to a model. Preview prints the precise
prompt, executable arguments, timeout and approval digest, without
launching a process or contacting a model.

Review the output before invoking:

~~~sh
python -m configward_runtime run workflow.json task-1 --codex /absolute/path/to/codex --context review-context.txt --approve COPY_PREVIEW_DIGEST
~~~

For Claude Code, use the same preview/approval procedure with the other
provider flag:

~~~sh
python -m configward_runtime preview workflow.json task-1 --claude /absolute/path/to/claude --context review-context.txt
python -m configward_runtime run workflow.json task-1 --claude /absolute/path/to/claude --context review-context.txt --approve COPY_CLAUDE_PREVIEW_DIGEST
~~~

Use a reviewed Claude CLI supporting all flags shown in the preview. The
adapter never falls back to another provider or relaxes restrictions if the
CLI rejects an option. No automatic provider detection or invocation occurs.
Existing Codex previews must be regenerated because provider identity is
now explicit in the digest.

Use the same inputs, provider and timeout. The digest binds the current handoff,
prompt, executable path and observed metadata, and options. A changed
input requires a new preview. It is not a signature, executable content
attestation, or single-use authorization token. Review again before every
invocation. The run can incur model usage costs.

## Supervised sequential batches (development preview)

Use `python -m configward_runtime_batch` to prepare up to four explicitly
selected advisory calls in one reviewed batch. They execute in the listed
order, not concurrently. Each job specifies a ready assigned task, a
provider, its reviewed native executable, optional selected context, and
timeout. The existing default Workflow/Agents role assignment limits
apply: not every ready task necessarily has an assignment in the same
snapshot. A task may be reviewed by both providers, but the same
task/provider pair may appear only once.

Example batch.json (substitute real reviewed absolute executable paths):

~~~json
{
  "format": "configward-runtime-batch-v1",
  "jobs": [
    {
      "task": "task-1",
      "provider": "codex",
      "executable": "/absolute/path/to/codex",
      "context": null,
      "timeout": 60
    },
    {
      "task": "task-1",
      "provider": "claude",
      "executable": "/absolute/path/to/claude",
      "context": null,
      "timeout": 60
    }
  ]
}
~~~

Use `null` for no context, or a path to one explicitly selected nonsecret
UTF-8 file. Relative context paths resolve against the invoking directory.
The batch refuses more than four jobs and more than 600 seconds in summed
requested timeouts. Neither limit guarantees elapsed time or billing.

~~~sh
python -m configward_runtime_batch preview workflow.json batch.json
python -m configward_runtime_batch run workflow.json batch.json --approve COPY_BATCH_DIGEST
~~~

Review all prompts, executable paths, settings, provider identities and
cost implications before authorizing. The digest binds the complete spec,
ordered previews, plan snapshot and selected content. It is not a
single-use token or a signature. The command validates all jobs before
launching any and revalidates each against its approved request
immediately before invocation. Returned results must match the approved task,
provider, phase, snapshot, ticket and approval digest, and report the expected
format and review-required status. A mismatch fails without retaining its
output. On the first failure it stops, retains
successful earlier results in its output, and labels later jobs
`not-started`; inspect the local environment before retrying. Exit codes:
0 for a completed batch requiring human review, 1 for a stopped batch,
2 for invalid input or approval. No automatically forwarded model output,
retries, permission escalation or workflow writes occur. Two provider
answers are useful for comparison but do not establish reviewer
independence or verified implementation. The batch is not an OS sandbox.
Use trusted, separately authenticated installations.


### Review recovery of a stopped sequential batch

Preserve the original plan, batch specification and complete result file.
Use the same reviewed checkout, executable identities and context files;
the original preview digest must still match. Inspect local process state
and the failure before considering further model calls.

~~~sh
python -m configward_runtime_batch recovery-preview workflow.json batch.json previous-result.json
~~~

The command checks every result row in original order, including the
sequential stop-on-error pattern and the task/provider/ticket/phase/snapshot
and per-call approval bindings of retained responses. It proposes a
`next_batch` containing only jobs that were not started. To explicitly
include the failed call in the proposal, add `--retry-failed`. Existing
review-required model responses remain in the original result file and
are not copied into the proposed batch. If no jobs are selected, the
report contains `next_batch: null`.

Review the proposal and copy its `next_batch` object into a **new** batch
specification file. Use the normal `preview` and explicit `run --approve`
commands on that file. A recovery report does not authorize an invocation.
A stale original plan, context, executable identity or mismatched prior
result is refused; changed inputs need a separately reviewed new batch
rather than automatic reconciliation. A failed call may already have
incurred costs or left descendant processes, and proceeding with unstarted
calls does not resolve the failure. No provider fallback, automatic retry,
workflow advancement or previous response forwarding is performed.

The recovery command supports only sequential batch results and returns
0 for a valid proposal (including no selected jobs), or 2 for invalid
inputs. The selected result file is bounded to 512,000 bytes. Keep it
private. The result is caller-supplied, not signed proof of execution or
quality; matching hashes and fields only check consistency.

## Supervised parallel batches (development preview)

The separate `configward_runtime_parallel` module accepts the same explicit
batch JSON and supports 2–4 total jobs and 2–4 workers (not more workers
than jobs). The sum of requested job timeouts is still limited to 600
seconds. Existing single-task and sequential commands remain unchanged.

~~~sh
python -m configward_runtime_parallel preview workflow.json batch.json --workers 2
python -m configward_runtime_parallel run workflow.json batch.json --workers 2 --approve COPY_PARALLEL_DIGEST
~~~

Review the exact prompts, provider configurations, executable paths, timeout
limits and wave schedule before authorizing. The parallel approval digest
also binds worker count, order and wave membership. A sequential approval
digest cannot authorize parallel execution.

The implementation divides the ordered jobs into fixed waves containing at
most the selected worker count. A worker runs the existing advisory Runtime
with its own temporary directory and per-invocation approval. The whole
batch is prevalidated, and every wave is revalidated before any job in
that wave starts. Each worker then revalidates its own request immediately
before invoking the reviewed client.

- If wave preflight fails, no jobs in that wave are launched; invalid jobs
  are labeled failed and remaining jobs not-started.
- If an invocation fails, already submitted calls in its current wave are
  allowed to finish or reach their existing Runtime limits. No later wave
  starts. This is intentionally not immediate cross-process cancellation.
- Results preserve the original job order and include the wave number.
  No model output is automatically forwarded to another invocation.
- A successful batch still requires human review. The Runtime does not
  automatically implement changes, execute tests or advance workflows.

The parallel result format is distinct from sequential results. Import it
explicitly with `configward-dashboard . --runtime-result parallel-result.json`
to see wave and status counts without exposing prompts or responses.

Use separately reviewed installations in a trusted, appropriately isolated
environment. The temporary directories do not isolate credentials, global
client settings, hooks, caches, network access or other host resources.
Concurrency may amplify usage charges and resource contention. Worker limits
bound the number of submitted jobs, not arbitrary descendants. Requested
timeouts are not guarantees of elapsed time or spending. On interruption,
the foreground executor may wait for active workers to finish; inspect
local process state before retrying. No automatic retries or provider
fallbacks are performed. Exit codes remain 0 (review required), 1 (stopped)
and 2 (invalid input or approval).

The regression suite includes a test in which two real synthetic Python
children must rendezvous before either returns. It verifies concurrent
subprocesses and separate working directories without launching real
agents or calling external model providers.

### Review recovery of a stopped parallel batch

Preserve the original plan, batch specification and complete parallel
result. With the original reviewed context files and executable identities,
use the read-only command:

~~~sh
python -m configward_runtime_parallel recovery-preview workflow.json batch.json previous-parallel-result.json
~~~

The original worker count and wave schedule must match a freshly rebuilt
preview. Every row must match its original job, wave, task, provider and
ticket; retained responses must also match phase, snapshot and per-call
approval. The command distinguishes a failed preflight (no calls submitted
in that wave), a failed invocation in a submitted wave, and later waves
that never started. It refuses contradictory result sequences.

By default, the proposal contains only `not-started` jobs in original
order. Review failed calls and add `--retry-failed` only if you want to
include them. Successful advisory responses remain in the original result
file for independent human review, even if another call in their wave
failed. No response text is copied into the proposed batch.

Copy the `next_batch` object into a new private batch JSON file. If
`next_execution` is `parallel`, use the normal parallel preview and run
commands with the proposed `next_workers` (the smaller of the original
worker count and remaining job count). If it is `sequential`, use the
sequential batch commands for the single remaining job. If nothing is
selected, all three next-batch fields are null. In either execution mode,
review the exact new preview and explicitly authorize it before running.
The recovery command itself never executes anything or grants approval.

As with sequential recovery, changed original inputs are refused rather
than automatically reconciled. A context change that caused the original
preflight failure therefore needs a separately reviewed new batch unless
the exact original inputs are restored. Inspect local process state, usage
charges and failure details before continuing. A failed call can already
have incurred costs. The previous result is caller-supplied, not signed
proof of execution. This command supports the parallel result format
only, accepts a result file up to 512,000 bytes, and returns 0 for a valid
proposal or 2 for invalid inputs. It does not forward model responses,
modify workflows or automatically retry providers.

## Boundaries

The adapter runs one foreground invocation with fixed arguments, no shell
interpolation and an empty temporary working directory. Codex requests a
read-only sandbox and ephemeral session. Claude Code requests bare mode,
no built-in tools, a wildcard tool deny rule, strict empty MCP configuration,
non-interactive denial of unapproved tools, no Chrome integration, no session
persistence and a one-turn limit. These are client flags, not independent
security enforcement. It does not expose a
project checkout as the working directory or automatically read project
files, Memory or prior workflow evidence. The prompt requests advisory
analysis using the supplied context only.

The adapter is **not a security sandbox**. Both providers use the user's reviewed installation, authentication and
configuration. Codex hooks and MCP servers may have effects outside command
sandboxing; Claude bare mode reduces automatic discovery but managed settings,
provider configuration, CLI behavior and the host environment remain trust
boundaries. Neither adapter guarantees that the process cannot access the host. The prompt is not a
permission boundary. Use an appropriately isolated trusted environment
with least privilege and no unnecessary secrets or integrations. No
approval or sandbox bypass flags, arbitrary configured commands, automatic
retries or writes to the workflow are provided. Parallel advisory calls
are available only through the separate explicitly approved batch module.

The timeout defaults to 120 seconds (1–600 configurable), captured stdout
is capped at 512,000 bytes, stderr is discarded, and the final agent text
is capped at 12,000 bytes. Process termination is best effort. A live POSIX process group is signaled when permitted, with a direct-child fallback. An already exited child is not signaled. Descendant cleanup is not guaranteed on any platform. These limits are not
a cap on billing or all resources consumed by the external executable.

Codex accepts a single completed JSONL turn with final agent text. Claude
requires a single JSON result with success subtype, false error flag, one
turn, no reported permission denials, and no reported incomplete termination.
Failed, malformed, oversized or known-secret-containing output is refused.
These checks validate reported output, not proof that no tools ran.
Successful invocation is not evidence that the suggested work was performed.
The result includes the snapshot and ticket, but is deliberately not a
Workflow result batch; a human must review and independently confirm
actual evidence before recording anything. No raw event trace is printed.
Model text can contain sensitive data or misleading instructions; treat it
as untrusted.

The tests exercise the actual local subprocess capture using synthetic
Python fixtures, mocked Codex adapter responses, approval binding and
failure handling. They do not authenticate to Codex or make paid model
calls in public CI. Real model/client behavior remains to be validated.

References: [Codex non-interactive mode](https://developers.openai.com/codex/noninteractive),
[Codex CLI reference](https://developers.openai.com/codex/cli/reference),
[Claude Code programmatic mode](https://code.claude.com/docs/en/headless),
and [Claude Code CLI reference](https://code.claude.com/docs/en/cli-reference).

Batch previews share one fresh workflow schedule across their requests.
Every job still independently reads its selected context and checks its
executable. The existing per-job (and parallel-wave) fresh preflight checks
remain in place at execution. No cross-operation cache or stored approval
shortcut is used.
