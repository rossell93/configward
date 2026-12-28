# ConfigWard tool reference

This checkout uses the experimental **0.5.1a7 alpha source** Python version. This source candidate is not a published package. The [published 0.5.1a6 GitHub pre-release](https://github.com/rossell93/configward/releases/tag/v0.5.1a6) and earlier 0.5.x pre-releases include the unified tool set. This checkout may differ from the frozen package.
The [installation guide](installation.md#versions-and-recorded-release-status)
distinguishes it from the documented 0.4.0 PyPI release. The published 0.3.0
package predates the unified launcher. Check the installed version and tool
listing before using development examples.

Install from a reviewed checkout with `python -m pip install ".[skills]"`.
The optional extra enables advanced YAML parsing; the core tools need only
the Python standard library. See the [documentation index](README.md) for
guides grouped by task.

## Unified commands

| Tool | Standalone command | Purpose |
| --- | --- | --- |
| [scan](#scanner-quick-start) | configward | Supported file syntax and shape checks |
| [doctor](doctor.md) | configward-doctor | Guidance and review-only repair coordinates |
| [convert](conversion.md) | configward-convert | Conservative MCP review fragments for Claude/Codex; explicit VS Code editor source in development |
| [compare (0.5.0)](compare.md) | configward-compare | Read-only literal MCP comparison for Claude, Codex and VS Code |
| [migrate (0.5.0)](migration.md) | configward-migrate | Approved verified portable Claude-to-Codex copy |
| [risk](risk.md) | configward-risk | Heuristic static risk review |
| [skills](skills.md) | configward-skills | Optional bounded YAML and reference validation |
| [optimize](optimize.md) | configward-optimize | Context inventory and exact duplicate review |
| [memory](memory.md) | configward-memory | Explicit per-project local SQLite notebook |
| [workflow](workflow.md) | configward-workflow | Dependency-aware plans and evidence recording |
| [agents](agents.md) | configward-agents | Proposed role assignments and result intake |
| [orchestrate (0.5.0)](orchestrator.md) | configward-orchestrate | All-or-nothing advisory routing, context and Runtime approval |
| [assist (0.5.0)](assist.md) | configward-assist | Explicit goal-based local checks and supervised previews |
| [dashboard](dashboard.md) | configward-dashboard | Static local HTML and JSON reports |
| [benchmark](benchmark.md) | configward-benchmark | Labeled synthetic evaluation |

From a reviewed 0.5.0, 0.5.1a1, 0.5.1a2, 0.5.1a3, 0.5.1a4, 0.5.1a5, 0.5.1a6 or 0.5.1a7 source checkout and its matching installed CLI:

~~~sh
configward --tools
configward --tool doctor . --json
configward --tool risk . --fail-on medium
configward --tool dashboard . --skills > configward-report.html
configward --tool benchmark run --require-exact
~~~

Use `configward --tool NAME --help` for the module's actual options.
Arguments after NAME are forwarded unchanged and the module's exit
code is preserved. The dispatcher imports only a fixed known module;
it does not dynamically execute configured commands or arbitrary code.
Existing command names and scanner paths remain supported. `--tool NAME`
is an explicit prefix, not automatic interpretation of project paths.
Compare, migrate, orchestrate and assist were introduced in 0.5.0 and are
not included in 0.4.0.

## Scanner quick start

Start with the [synthetic examples](../examples/README.md). From a repository
checkout with the CLI installed, this command should check two files with no
findings. Placeholder server commands and endpoints are never executed:

~~~sh
configward examples/portable --strict
~~~

Review a selected trusted project, make warnings fail the check, or export
machine-readable findings:

~~~sh
configward /path/to/project --json
configward . --strict
configward . --sarif > report.sarif
~~~

Example output from a synthetic project with an empty instruction file:

~~~text
ERROR EMPTY AGENTS.md:0: Configuration is empty.
1 file(s) checked; 1 finding(s).
~~~

A text scan that checks zero supported files warns on stderr; its legacy
exit code and stdout remain unchanged. Use `--require-coverage` when a
zero-file or incomplete assessment must fail. JSON/SARIF schemas are unchanged.

### Supported files and checks

| Files | Checks |
| --- | --- |
| AGENTS.md, CLAUDE.md, GEMINI.md | Empty files, selected possible credentials |
| SKILL.md | Basic front matter and required fields |
| .mcp.json, mcp.json, mcp_config.json, mcp-config.json, claude_desktop_config.json | JSON syntax, MCP server entries, argument and mapping shapes, transport ambiguity |
| .codex/config.toml | TOML syntax and selected MCP settings, including policy field types |
| .gemini/settings.json | Optional MCP server mapping |

In the reviewed development checkout, Scanner and Doctor locate selected
entry-specific diagnostics in valid, unambiguous JSON and editor-managed
JSONC at the physical line of the direct server key in the selected root
mapping. This matches the browser checker's 1-based entry convention (the
VS Code extension uses equivalent zero-based editor positions) and supplies
SARIF start lines. Comments, escaped keys and nested unrelated objects do
not displace the location. No server name or value is added to the report;
unlocated root-level or TOML findings retain line 0. Existing rules,
severity, findings order, count and coverage semantics are unchanged.

For Codex MCP server entries, Scanner checks that `enabled`, `required`, and
`supports_parallel_tool_calls` are booleans and that `enabled_tools` and
`disabled_tools` are arrays of strings. See the [Codex configuration reference](https://developers.openai.com/codex/config-reference).
A `CODEX_OPTION_TYPE` finding reports the field, not its value. This is a
selected type check, not a complete schema or permission verification.
Scanner also checks string values in Codex `env`, `http_headers`, and
`env_http_headers` tables, and string types for `bearer_token_env_var` and
`http_headers_helper`. For `env_vars`, the selected check requires an array
of strings or tables with a string name and, when provided, a source of
`local` or `remote`. It does not check the execution environment or variable
availability. `CODEX_CONNECTION_TYPE` reports only the field, not its keys or
values. The checks never resolve environment variables or run a
header helper, and do not verify credentials or connectivity.

The development CLI also accepts a supported file directly, for example
`configward .vscode/mcp.json`. See the [MCP compatibility matrix](mcp-compatibility.md)
for discovery scope, client examples and limitations. Files outside supported
names are not discovered or selected by default. Reads are bounded, common dependency directories are
ignored, and discovered linked directories and Windows reparse-point
directories (including junctions) are not traversed in any discovery mode.
An explicitly selected symlink or reparse-point root is rejected before
resolving that root. Scanner, Doctor and Risk share a guarded regular-file
snapshot reader with the Quality Gate: a hardlinked or changing selected
file is not inspected; the scanner reports `READ`, while an initially
oversized regular file reports `SIZE`. These checks apply to discovered
directory entries and selected leaves in trusted local directories, not
arbitrary ancestors or a hostile filesystem sandbox.

#### Review a new configuration fragment by explicit input kind

In the current reviewed development source, select the existing parser for
**one** regular file with a custom review filename, without renaming it to a
client's live configuration name. For example, inspect the fragments created
by the [portable converter](conversion.md):

~~~sh
configward codex-mcp-preview.toml --input-kind codex-toml --require-coverage --json
configward claude-mcp-preview.json --input-kind mcp-json --require-coverage --json
configward --tool doctor codex-mcp-preview.toml --input-kind codex-toml --require-coverage --json
configward --tool risk codex-mcp-preview.toml --input-kind codex-toml --json
~~~

| Input kind | Existing parser and checks |
| --- | --- |
| `mcp-json` | Strict JSON; recognized MCP server mappings |
| `vscode-jsonc` | JSONC, with the existing VS Code-shaped checks |
| `codex-toml` | TOML, with the existing selected Codex MCP checks |
| `gemini-json` | Strict JSON, with the existing optional Gemini MCP mapping |

The flag only selects an existing parser for a single explicit file; it does
not infer a client, broaden discovery, certify full schema compatibility,
or activate anything. A recognized filename cannot be reinterpreted with a
conflicting kind. Directories, linked/reparse selected leaves and explicit
Windows network/device namespaces are refused; the usual guarded size and
read limits remain. Use trusted local parent directories. The existing
TOML and Gemini checks allow valid files without an MCP mapping; no findings
do not establish that servers exist or work. Report schemas, exit codes,
normal filename-based discovery, and the separate Heal/Migrate write scope
are unchanged. This option is not in the published 0.5.1a6 pre-release or
recorded PyPI 0.4.0 package.

Findings include relative paths, rule IDs and severity. Human-readable paths
with nonprinting characters or characters the output encoding cannot represent
are quoted and escaped. This avoids terminal controls and keeps findings visible
when output is redirected to a legacy-encoded console. JSON retains the exact relative path; SARIF
percent-encodes path bytes, including undecodable POSIX filename bytes. A SARIF
viewer may not resolve a filename that is not valid Unicode. JSON and SARIF 2.1.0
are available for CI integrations. Scanner exit code 0 means no errors;
1 means errors, or warnings with `--strict`; invalid path arguments return 2.
Other tools have their own documented result and exit semantics.

For CI that must reject incomplete discovery or input reads, opt in:

~~~sh
configward . --strict --require-coverage --json
~~~

`--require-coverage` adds `coverage_complete`, `coverage.files_checked`,
`coverage.files_read`, and relative-path `incomplete` reasons to JSON (SARIF
run properties or a text summary in other formats). Exit 2 takes precedence
when discovery/read coverage is incomplete: no supported files, unreadable
directories or supported files, linked/nonregular supported leaves, linked
directories (including Windows junctions), or the byte limit. Ignored dependency directories and unsupported
filenames are intentionally outside scope. Counts describe attempted/read
files, not the unknown contents of an inaccessible directory. A read file
with invalid syntax has a finding and can still count as read; coverage is
not a security verdict, complete client schema, or filesystem sandbox.
Without the flag, the original scanner and `--strict` reports and exit
semantics remain unchanged. Review [Risk](risk.md) separately for static
MCP risks and its own completeness gate.

### Validation availability by version

The 0.3.0 Python CLI rejects duplicate JSON object keys and nonstandard JSON
constants, detects competing MCP server mappings, and checks that provided
transport values are nonempty strings. These are configuration-shape checks,
not complete client-specific schemas.

The 0.4.0 source adds duplicate-key checks in the browser and extension,
comments and trailing commas for editor-managed `.vscode/mcp.json`, and
syntax line numbers in CLI JSON reports. Other JSON filenames remain strict.
These changes are not in the older 0.3.0 Python package or 0.1.0 VSIX. The
published converter continues to require strict Claude JSON or Codex TOML.
The reviewed development CLI also accepts an explicit
[server-only VS Code editor JSONC source](conversion.md#explicit-vs-code-editor-source-development-checkout)
for Claude/Codex output; no other JSON input mode or browser converter changes.
The converter command is available
from 0.3.0; Doctor and Risk are available from 0.4.0. Extension and Python
package versions are separate.

## Advanced modules in the 0.5 series

Use `python -m MODULE --help` for the actual arguments. These are not
all entries in the unified launcher; the Python module interface is intentional.

| Module | Purpose | Extra |
| --- | --- | --- |
| [configward_mcp](mcp-server.md) | Five read-only local stdio MCP tools | mcp |
| [configward_runtime](runtime.md) | Single approved advisory provider invocation | Reviewed external CLI |
| [configward_runtime_batch](runtime.md#supervised-sequential-batches-development-preview) | Bounded sequential advisory calls | Reviewed external CLI |
| [configward_runtime_parallel](runtime.md#supervised-parallel-batches-development-preview) | Bounded parallel advisory waves | Reviewed external CLI |
| [configward_router](router.md) | Deterministic provider proposals | None |
| [configward_semantic](memory.md#optional-semantic-retrieval-development-preview) | Explicit local embedding retrieval | semantic, reviewed local model |
| [configward_token_pack](optimize.md#measured-token-packing-development-preview) | Exact local tokenizer packing | tokens |
| [configward_context](context.md) | Task-bound memory and prompt preparation | tokens; semantic optionally |
| [configward_quality_gate](quality-gate.md) | Revision-bound test evidence evaluation | None |
| [configward_heal](self-healing.md) | Approved strict JSON repair copy | None |
| [configward_learning](learning.md) | Verified repair history | None |
| [configward_agent_benchmark](benchmark.md#paired-development-agent-comparison-source-preview) | Frozen paired observation scoring | None |

The optional extras can be installed from the reviewed checkout with
`python -m pip install ".[skills,mcp,tokens]"`; install the semantic extra
separately when required. Real external CLIs and reviewed local models are
not bundled. The benchmark fixtures, competitive study design, installer
and agent skill resources are supplied in the source archive; they are not
separate console entry points or automatic installations from the wheel.

## What this release does not do

Core analysis commands do not require API keys, make network calls or launch
configured MCP servers. Explicit Memory writes affect the separate local store.
The optional supervised Runtime can invoke separately installed external CLIs;
review its [approval, cost and security boundaries](runtime.md#boundaries).

No model or external agent is launched by the planner. Workflow evidence
is user-attested, not proof of actual successful tests. The converter
does not silently migrate unsupported authentication or permissions.
Memory writes require explicit commands and the database is not encrypted.
Dashboard is a static report; review its filenames before sharing.
Optimize uses a rough byte-based token proxy, not measured billing data;
the separate token-pack module measures only its documented local payload.
Benchmark's 52 cases are internal regression examples, not proof of
superiority over other projects.

This alpha is not a full security scanner, YAML parser or complete client
schema validator. Credential heuristics can miss secrets or flag synthetic
examples; matched credential values are not printed. Raw credential patterns
are reported at most once per 1-based physical LF, CRLF or CR line, consistent
with the browser checker and source coordinates. Other Unicode separators
inside source text do not create new physical lines. In the current
development source, after a valid full JSON or JSONC parse, escaped string
values and keys are also checked at their physical source lines. Raw
findings are reported first, then decoded-only lines, with at most one
credential-pattern finding per physical line. JSONC comments are masked
before decoded string inspection; invalid or ambiguous full input does
not receive decoded findings. TOML retains its existing aggregate
decoded-marker policy, with no claimed token line. This does not resolve
variables, verify credentials, or establish
that an otherwise clean configuration is secret-free. Use only on trusted local
directories and review findings manually. A clean run does not establish
security or compatibility. See the [security policy](../SECURITY.md) and each
module guide for its limits and privacy boundaries.
