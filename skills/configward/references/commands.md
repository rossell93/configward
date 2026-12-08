# ConfigWard 0.5.0 command reference

Run commands in the intended trusted project, with paths replaced by the
actual user-selected paths. The CLI must already be installed. Quote paths
according to the active shell; these examples use ordinary relative paths.
Use the Python interpreter belonging to the reviewed CLI environment for
`python -m` examples (substitute its actual path when necessary). Some
development revisions share the same 0.5.0 version string. Verify the
required command or subcommand with `--help` before choosing it; a missing
route or optional dependency means use host tools or report the limitation,
not install packages, download models or switch providers automatically.

## Diagnose and review

~~~sh
configward --version
configward --tools
configward --tool scan . --json
configward --tool doctor . --json
configward --tool risk . --fail-on medium --json
configward --tool skills ./skills --strict --json
configward --tool optimize . --json
configward --tool dashboard . --skills --json
~~~

Scanner and Doctor return 1 for blocking findings (or warnings in strict
mode). Risk returns 1 for findings meeting the threshold and 2 for
incomplete coverage. Skills and Optimize distinguish review warnings from
incomplete coverage. Dashboard may emit a report even with exit 2.
Check the relevant module's report and exit code; do not assume the absence
of a reported error means all inputs were assessed.

Use Skills only on the intended directory, with the optional YAML extra
installed. Do not expand a review to unrelated paths to avoid an incomplete
status. Use Doctor's repair coordinates only against the reviewed source.

## Convert MCP configuration

~~~sh
configward --tool convert --from claude --to codex .mcp.json
~~~

This prints a portable subset to standard output. Review unsupported
fields and compare the candidate against the intended client schema.
Do not overwrite the source or silently discard authentication or policy.

## Compare MCP settings (0.5.0)

If `compare` appears in the reviewed CLI's tool listing, use the reference first and the current target second:

~~~sh
configward --tool compare --from claude --to codex .mcp.json .codex/config.toml
~~~

Use `--allow-target-extra` only when additional target servers are intentionally out of scope. Exit 0 means matching supported literal fields within scope, 1 means drift, and 2 means invalid or incomplete comparison. Do not copy private values, guess unsupported settings or interpret a match as proof of safety. The command is included in 0.5.0, not in 0.4.0.

## Prepare a verified portable migration (0.5.0)

If `migrate` is listed, use it when the task requires a portable Claude-to-Codex migration into an existing target. Select a separate review directory and preview first:

~~~sh
configward --tool migrate preview .mcp.json .codex/config.toml review/config.toml
~~~

Review the proposal and obtain the required explicit approval before export. Use the reviewed digest with `export` and `verify`, as documented in the migration guide. Do not use it to bypass authorization or overwrite the original. Unsupported fields and ambiguous layouts need manual review. This command is absent from the published 0.4.0 package.

## Unified task selection (0.5.0)

If `assist` is listed, use a strict JSON request for the user's selected goal
and files. The following two requests work with the installed skill alone.
Replace the example paths with the actual selected absolute local paths.
On Windows, use paths such as `C:/project/.mcp.json`; forward slashes avoid
JSON backslash escaping. Paths inside the request must be absolute on the
current operating system. The request filename on the CLI may be relative.
Keep every field shown for that goal; unknown fields are rejected.

For diagnosis and static risk review of one supported configuration file:

~~~json
{
  "format": "configward-assist-request-v1",
  "goal": "review",
  "file": "/absolute/project/.mcp.json",
  "checks": "both"
}
~~~

`checks` accepts `diagnosis`, `risk` or `both`. Select one configuration file,
not a directory or an arbitrary source file. Supported inputs include Claude
`.mcp.json`, VS Code `.vscode/mcp.json`, Codex `.codex/config.toml` and Gemini
`.gemini/settings.json`. Combined review uses the same captured file for
Doctor and Risk; it does not execute configured commands or contact endpoints.

For comparison only, with target-only servers intentionally outside scope:

~~~json
{
  "format": "configward-assist-request-v1",
  "goal": "reconcile",
  "reference": "/absolute/project/.mcp.json",
  "target": "/absolute/project/.codex/config.toml",
  "from": "claude",
  "to": "codex",
  "allow_target_extra": true,
  "copy": null
}
~~~

`from` and `to` accept `claude`, `codex` or `vscode`. Set
`allow_target_extra` to `true` only when the user intends to exclude additional
target servers from comparison; otherwise use `false`. Keep `copy: null`
for comparison without migration preparation. Comparison checks supported
MCP definitions, not preservation of unrelated settings, and changes no file.
A non-null absolute `copy` path selects a migration preview instead; that
route supports only Claude to Codex with `allow_target_extra: true`.

Save the selected request as `request.json`, then run:

~~~sh
configward --tool assist request.json
~~~

Read `tools`, `status` and the nested `result`, as well as the exit code:

| Exit | Meaning |
| --- | --- |
| 0 | Clear within the requested checks, or a preview ready for review |
| 1 | Findings or a blocked operation |
| 2 | Incomplete review or invalid input |

A ready preview does not authorize an export or model call. No automatic
memory reads, agent runs, exports or evidence sealing occur. For the other
goals (`repair`, `advisory`, `quality`), consult the reviewed
[full request reference](https://github.com/rossell93/configward/blob/main/docs/assist.md)
before preparing their additional inputs.

## Workflow and role coordination

The following is a synthetic POSIX shell example. Replace the title and
acceptance criteria with the actual requirements and use new output files.
Do not run the illustrative evidence command without performing the work
it describes.

~~~sh
configward --tool workflow init --title "Add a parser check" --task-id parser-check --accept "Add a regression test." > workflow.json
configward --tool workflow status workflow.json --json
configward --tool agents schedule workflow.json
configward --tool agents handoff workflow.json parser-check
~~~

After actually reviewing scope and acceptance criteria, record the
observation explicitly. The following text is only an example:

~~~sh
printf '%s\n' 'Reviewed the synthetic plan.' | configward --tool workflow record workflow.json parser-check plan --stdin > workflow-next.json
configward --tool workflow status workflow-next.json
~~~

Use a new output file. Never redirect output to the same file used as
input. For other phases, use the next phase reported by Workflow and
the real observed result. A recorded-complete plan is not a CI result.

## Select only relevant skills

Use this route only when the user has selected a root and a set of candidate
SKILL.md files. Check that `--recommend` appears in the reviewed engine:

~~~sh
configward --tool skills --help
configward --tool skills ./skills --recommend "review test risks" --candidate configward/SKILL.md --max-selected 3 --byte-budget 16000
~~~

Repeat `--candidate` for additional selected files (up to 64). Read the
`selected` list, candidate decisions and coverage counts. Findings or
ambiguous duplicate names require manual review, not automatic loading.
An empty proposal is a valid result. The byte budget counts only selected
SKILL.md files, not linked resources or provider tokens. Lexical matches are
not proof of semantic relevance, equivalent capabilities or safe execution.

## Diagnose and compare actual test evidence

Only use a separately controlled policy, a trusted existing manifest and
original JUnit reports from the intended revision. Replace `REVISION` with
the actual independently observed full Git revision. Repeat `--report` for
all required checks; include `--workflow` only when the policy requires it.

~~~sh
python -m configward_quality_gate --help
python -m configward_quality_gate diagnose --help
python -m configward_quality_gate diagnose policy.json evidence.json --revision REVISION --report unit=unit.xml
~~~

`diagnose` preserves the quality gate outcome and orders review actions by
binding, evidence, test outcomes, coverage and workflow completeness.
Exit 0 means passed, 1 means blocked, and 2 means invalid input. It does
not determine root causes, execute tests or authenticate evidence. Inspect
the real failure and retain the original reports. For specific acceptance
cases, report comparison and reviewer-authored mappings, consult the
[quality gate guide](https://github.com/rossell93/configward/blob/main/docs/quality-gate.md)
for the reviewed revision; the `compare` and `acceptance-check` routes have
different meanings. Never generate a new seal simply to hide a failure.

## Learn from explicitly verified configuration repairs

This optional route is limited to supported strict JSON/Gemini trailing-comma
repairs and the selected local project. It is not generic artifact learning or
model training. Check the reviewed interpreter's module and subcommand help;
use it only if the required capability and authorization are present. History
and recommendation do not create a store or repair a file.

For a user-selected project containing a supported source, with an existing
separate review directory (these paths are illustrative):

~~~sh
python -m configward_learning --help
python -m configward_learning --project project history
python -m configward_learning --project project recommend project/.mcp.json review/.mcp.json
python -m configward_heal preview project/.mcp.json review/.mcp.json
~~~

Read `status`, `preview_status`, and `verified_examples`: `no-history` means
no verified examples of the current supported kind; `previously-verified`
means one; `recurring` means multiple distinct inputs; `no-match` means the
current preview is clean or blocked. A fresh preview takes precedence over
historical examples. Only a reviewed ready preview is eligible for export.
After explicit approval of that preview, substitute its actual digest for
`DIGEST`; the destination must be a separate new copy with the same supported
filename and configuration kind, in an existing directory. Verify the copy:

~~~sh
python -m configward_heal export project/.mcp.json review/.mcp.json --approve DIGEST
python -m configward_heal verify project/.mcp.json review/.mcp.json --approve DIGEST
~~~

Only if the user separately authorizes recording the verified repair, use:

~~~sh
python -m configward_learning --project project record project/.mcp.json review/.mcp.json --approve DIGEST
~~~

`record` rechecks the current source, approval and exact copy bytes before
saving a distinct fingerprint. Repeating identical source content in the same
kind/project does not increase the count. The local history is bounded and
project-scoped; changed input or output needs fresh review. The optional store
is unencrypted. Do not read it, record, or transfer it automatically. Never
reuse an earlier digest for a different repair, overwrite the source, or infer
runtime compatibility from static repair verification. See the reviewed
[Learning guide](https://github.com/rossell93/configward/blob/main/docs/learning.md).

## Recover a supervised advisory batch

This route is only for an existing explicit sequential or parallel Runtime
batch and its complete prior result, with original plan, spec, executable
identities and context unchanged. Preserve the prior result privately.
Check the appropriate module's recovery help, then preview only:

~~~sh
python -m configward_runtime_batch recovery-preview --help
python -m configward_runtime_batch recovery-preview workflow.json batch.json previous-result.json
python -m configward_runtime_parallel recovery-preview --help
python -m configward_runtime_parallel recovery-preview workflow.json batch.json previous-parallel-result.json
~~~

Use just the command matching the original result format. Inspect
`decisions` and `next_batch`; responses already returned remain available
for review and are not forwarded. By default only unstarted calls are
proposed. Include `--retry-failed` only when the user explicitly wants failed
calls in the proposal after reviewing process state, failure and cost. A
parallel recovery proposal includes `next_execution` and `next_workers`;
a single remaining job uses the sequential module. If `next_batch` is null,
there is nothing selected. Changed original inputs need a separately
reviewed new batch, not a bypass. For any proposed invocation, save the
selected next batch separately and use the normal preview and explicit
approval flow in the [Runtime guide](https://github.com/rossell93/configward/blob/main/docs/runtime.md).
Recovery does not authorize or launch calls; even retained responses need
human review. Do not start a provider or incur charges just to check the skill.

## Prepare a task-bound context under explicit budgets

Only when a ready advisory task, the selected local memory project and a
reviewed local tokenizer already exist, inspect the context module help.
The following examples use a user-selected query, task and tokenizer:

~~~sh
python -m configward_context prepare --help
python -m configward_context prepare workflow.json task-1 --project /path/to/project --query "review test risks" --tokenizer /absolute/path/to/tokenizer.json --prompt-budget 2500 --context-budget 16000 --prefer-coverage > context-report.json
python -m configward_context extract workflow.json task-1 context-report.json --tokenizer /absolute/path/to/tokenizer.json > task-context.json
~~~

Use new output files, never redirect into an input file. Review selected
records, mandatory records, omission reasons and the measured prompt before
extracting; use the exact reviewed plan and tokenizer. The optional tokenizer
extra must already be installed. No automatic memory read, external model
call or provider billing estimate is authorized by this example. The report
and extracted context contain private record text. Keep them local; review
again before any external transmission. A token budget covers the measured
ConfigWard prompt, not the host's full context or a provider's usage bill.

## Explicit memory and reports

~~~sh
configward --tool memory list
configward --tool memory context --kind decision --budget 12000
configward --tool benchmark run --require-exact
~~~

Memory is optional; do not access or modify it automatically. Its SQLite
store is unencrypted. Context output contains full selected note bodies.
Titles, file paths and task IDs in reports can also be sensitive.
Keep private outputs local; do not include raw logs or secrets in a
hosted agent conversation or public issue.

Benchmark compares finding-code presence on project-authored synthetic
cases, not independent product performance.

See the individual ConfigWard guides for complete CLI and security limits.
