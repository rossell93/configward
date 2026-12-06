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
retries, writes to the workflow, or parallel agent execution are provided.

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
