# ConfigWard 0.4.0 command reference

Run commands in the intended trusted project, with paths replaced by the
actual user-selected paths. The CLI must already be installed. Quote paths
according to the active shell; these examples use ordinary relative paths.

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

## Compare MCP settings (optional source preview)

If `compare` appears in the reviewed CLI's tool listing, use the reference first and the current target second:

~~~sh
configward --tool compare --from claude --to codex .mcp.json .codex/config.toml
~~~

Use `--allow-target-extra` only when additional target servers are intentionally out of scope. Exit 0 means matching supported literal fields within scope, 1 means drift, and 2 means invalid or incomplete comparison. Do not copy private values, guess unsupported settings or interpret a match as proof of safety. The command is absent from the published 0.4.0 package.

## Prepare a verified portable migration (optional source preview)

If `migrate` is listed, use it when the task requires a portable Claude-to-Codex migration into an existing target. Select a separate review directory and preview first:

~~~sh
configward --tool migrate preview .mcp.json .codex/config.toml review/config.toml
~~~

Review the proposal and obtain the required explicit approval before export. Use the reviewed digest with `export` and `verify`, as documented in the migration guide. Do not use it to bypass authorization or overwrite the original. Unsupported fields and ambiguous layouts need manual review. This command is absent from the published 0.4.0 package.

## Unified task selection (optional source preview)

If `assist` is listed and an explicit request JSON has been prepared with the intended paths and goal, run `configward --tool assist request.json`. For combined diagnosis and risk review, the same file snapshot is used. Reconcile selects comparison or a portable migration preview based on the requested copy; repair, advisory and quality require explicit inputs. Never infer permission from a successful preview. See the source checkout's `docs/assist.md` for the request schema. No automatic memory reads, agent runs, exports or evidence sealing occur.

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
