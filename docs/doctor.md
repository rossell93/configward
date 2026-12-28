# ConfigWard Doctor (development preview)

Doctor is an offline, read-only diagnostic and repair-planning command. It adds
actionable explanations to the existing scanner without running configured
commands, contacting servers, calling an AI model, or modifying files.

## Diagnose a configuration

Use the verified [0.5.1a7 GitHub pre-release](https://github.com/rossell93/configward/releases/tag/v0.5.1a7)
wheel or install a reviewed development checkout with `python -m pip install .`.

~~~sh
configward-doctor .
configward-doctor .mcp.json --json
configward-doctor . --strict
configward --tool doctor . --require-coverage --json
configward-doctor --rule JSON_DUPLICATE_KEY
configward-doctor --list-rules
~~~

Doctor was not included in Python v0.3.0. Published v0.4.0 and the
GitHub v0.5.1a3 pre-release include Doctor. The opt-in Doctor coverage
flag described here is included in the published GitHub v0.5.1a4, v0.5.1a5,
v0.5.1a6 and v0.5.1a7 pre-releases;
older releases require a separate Scanner coverage check.

Every diagnostic includes a static rule explanation, likely cause, and review
action. The JSON report includes the existing path, rule ID, severity and line,
plus a summary and repair plans. The exit code is 0 for no errors, 1 for errors
(or warnings with --strict), and 2 for invalid arguments.

A text diagnosis of zero supported files warns on stderr. Without the new
opt-in `--require-coverage` flag, its legacy exit code, stdout and JSON report
remain unchanged. In a reviewed checkout containing the flag, Doctor reports
coverage using the same single-pass snapshots as Scanner. Exit 2 takes
precedence when discovery or reads are incomplete; otherwise the usual
finding and `--strict` exit codes apply. The report adds `coverage_complete`,
`coverage.files_checked`, `coverage.files_read`, and relative-path `incomplete`
reasons, without rereading files or writing repairs. It is not a security
verdict. The flag cannot be combined with rule lookup.

The published GitHub v0.5.1a7 pre-release and current development source
can explicitly review one regular file whose name is a custom exported
fragment, for example:

~~~sh
configward-doctor review-fragment.json --input-kind mcp-json --require-coverage --json
~~~

See [the explicit input kind options](tools.md#review-a-new-configuration-fragment-by-explicit-input-kind).
This read-only option does not change recognized filename discovery. It is
absent from the earlier 0.5.1a6 wheel and recorded PyPI 0.4.0 CLI. Manual comma
coordinates may be reported for a strict JSON fragment, but a custom filename
does not expand the supported names
or approval requirements of the separate Heal export. The text report does
not suggest Heal when the same inspected file's resolved filename is
unsupported. Explicit input kind cannot be
combined with rule lookup.

## Repair planning

The first automated proposal is deliberately narrow: removing trailing commas
in strict MCP JSON. For example, with synthetic input:

~~~json
{"mcpServers":{"demo":{"command":"demo",},},}
~~~

Doctor identifies the comma deletion coordinates, constructs a candidate
in memory, then checks the complete candidate again. If syntax is still
invalid, keys are duplicated, the input contains recognized credential
patterns or ambiguous syntax, no automatic proposal is emitted. It never
automatically chooses between conflicting transports, duplicate keys,
permissions, credentials, or command arguments. If the candidate still has
structural findings, their rule codes appear in `remaining_codes`.

Coordinates use 1-based physical lines and Unicode code-point columns,
excluding a UTF-8 BOM. The earlier published 0.5.1a6 alpha uses LF/CRLF line
breaks; the published 0.5.1a7 GitHub alpha and current source also count
lone CR in CR-only and mixed-newline text. JSON and JSONC syntax findings
use the same physical line boundaries. They
refer to the inspected snapshot, not a live editor.
Review the original text before making a change; rerun Doctor if the file
has changed. Plans contain only comma deletion coordinates, not source values
or a raw diff. Doctor has no apply mode. You can manually edit and recheck,
or separately request a [Heal copy preview](self-healing.md) for a selected
strict JSON file. For a candidate with no remaining Doctor checks, the
development text report points to `python -m configward_heal preview SOURCE
DESTINATION` (replace the placeholders with a file and an unused matching
filename in an existing trusted review directory). Heal independently checks
configuration and risk, may refuse the copy, and requires separate explicit
approval before creating a new file. Doctor never writes or grants approval;
its JSON report and exit codes are unchanged.

Editor-managed .vscode/mcp.json already accepts supported JSONC syntax, so
valid trailing commas do not require repair. Other syntax errors, TOML and
Markdown issues receive guidance rather than speculative edits.

## Security and scope

The same bounded file reads and checks are used by the scanner and Doctor.
Credential checks remain heuristic; a clean report is not proof of security.
Reports may contain filenames and rule metadata, so review them before sharing.
Use trusted local directories. The tool does not resolve variables or verify
whether executables or remote MCP endpoints are trustworthy or reachable.

## Roadmap

Expand the rule catalog with client-aware diagnostics, structured evidence,
risk-specific checks and editor integration. Add repair types only when their
behavior can be verified without silently changing configuration semantics.


### VS Code editor sandbox settings

For workspace `.vscode/mcp.json` in the editor-managed `servers` format,
Doctor explains invalid sandbox option types identified by Scanner: the
per-server enable switch must be Boolean, sandbox sections must be objects,
and the documented filesystem/network path and domain lists must contain
strings. The checks do not read paths, resolve variables, infer enforcement or
validate a portable Copilot configuration. They never repair or widen access.
See the [VS Code MCP configuration reference](https://code.visualstudio.com/docs/agents/reference/mcp-configuration#sandbox-configuration).
