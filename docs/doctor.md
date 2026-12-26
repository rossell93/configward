# ConfigWard Doctor (development preview)

Doctor is an offline, read-only diagnostic and repair-planning command. It adds
actionable explanations to the existing scanner without running configured
commands, contacting servers, calling an AI model, or modifying files.

## Diagnose a configuration

From a reviewed development checkout, install with `python -m pip install .`.

~~~sh
configward-doctor .
configward-doctor .mcp.json --json
configward-doctor . --strict
configward-doctor --rule JSON_DUPLICATE_KEY
configward-doctor --list-rules
~~~

The published Python v0.3.0 package does not yet include Doctor.

Every diagnostic includes a static rule explanation, likely cause, and review
action. The JSON report includes the existing path, rule ID, severity and line,
plus a summary and repair plans. The exit code is 0 for no errors, 1 for errors
(or warnings with --strict), and 2 for invalid arguments.

A text diagnosis of zero supported files warns on stderr. Its legacy exit
code and stdout, and JSON report, remain unchanged. Run the scanner with
`--require-coverage` on the same scope when incomplete discovery must fail.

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

Coordinates use 1-based lines (LF/CRLF) and Unicode code-point columns,
excluding a UTF-8 BOM. They refer to the inspected snapshot, not a live editor.
Review the original text before making a change; rerun Doctor if the file
has changed. Plans contain only comma deletion coordinates, not source values
or a raw diff. No apply mode exists yet. The user must edit and recheck.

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
