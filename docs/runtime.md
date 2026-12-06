# ConfigWard Agent Runtime (development preview)

The first runtime adapter connects a ready Workflow task to an explicitly
selected, already-installed Codex CLI via its documented non-interactive
mode. It is intentionally advisory: it supports plan, review and verify
phases, not autonomous implementation or test execution. The caller must
review the model output and independently verify evidence before advancing
a plan. The published 0.4.0 wheel does not contain this adapter.

Install from a reviewed development checkout with `python -m pip install .`.
Install and authenticate the official Codex CLI separately. Review its
configuration, permissions, hooks and MCP servers before use. The adapter
does not install a CLI, provision credentials or log in.

## Preview, then explicitly invoke

Prepare a valid Workflow plan as described in [Workflow](workflow.md).
Select one ready task and the absolute path of a reviewed native Codex
executable. On Windows, select the actual .exe, not a .cmd/.bat wrapper.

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

Use the same inputs and timeout. The digest binds the current handoff,
prompt, executable path and observed metadata, and options. A changed
input requires a new preview. It is not a signature, executable content
attestation, or single-use authorization token. Review again before every
invocation. The run can incur model usage costs.

## Boundaries

The adapter runs one foreground Codex invocation with fixed arguments,
no shell interpolation, read-only sandbox requested, ephemeral session
requested and an empty temporary working directory. It does not expose a
project checkout as the working directory or automatically read project
files, Memory or prior workflow evidence. The prompt requests advisory
analysis using the supplied context only.

The adapter is **not a security sandbox**. Codex uses the user's reviewed
installation, authentication and configuration; configured hooks and MCP
servers may have effects outside command sandboxing. The prompt is not a
permission boundary. Use an appropriately isolated trusted environment
with least privilege and no unnecessary secrets or integrations. No
approval or sandbox bypass flags, arbitrary configured commands, automatic
retries, writes to the workflow, or parallel agent execution are provided.

The timeout defaults to 120 seconds (1–600 configurable), captured stdout
is capped at 512,000 bytes, stderr is discarded, and the final agent text
is capped at 12,000 bytes. Process termination is best effort. A live POSIX process group is signaled when permitted, with a direct-child fallback. An already exited child is not signaled. Descendant cleanup is not guaranteed on any platform. These limits are not
a cap on billing or all resources consumed by the external executable.

Only one completed JSONL turn with a final agent message is accepted.
Failed, malformed, oversized or known-secret-containing output is refused.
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

References: [Codex non-interactive mode](https://developers.openai.com/codex/noninteractive)
and [CLI reference](https://developers.openai.com/codex/cli/reference).
