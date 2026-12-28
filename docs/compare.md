# Cross-client MCP comparison (source preview)

The first paired maintenance pilot found a gap: a valid Codex configuration
with an obsolete URL passed strict scanning. Syntax and shape checks are
not comparisons against the intended settings. The dependency-free,
read-only comparison command detects literal field drift between two
explicitly selected MCP files.

### Source checkout quick check

To try the known-matching, repository-authored Claude/Codex samples without
installing any package (Python 3.11+):

~~~sh
python configward_compare.py --from claude --to codex examples/portable/.mcp.json examples/portable/.codex/config.toml
~~~

Expect JSON `status: "match"`, two matching servers and exit code 0. This
tests literal agreement, **not** runtime client compatibility or security.
The [safe first-run guide](../examples/README.md#compare-two-existing-configurations-without-editing-either)
also explains how to observe drift using a disposable synthetic copy.

### Installed development CLI (0.5.0 alpha checkout)

~~~sh
configward --tool compare --from claude --to codex .mcp.json .codex/config.toml
# If the target intentionally has client-only servers:
configward-compare --from claude --to codex --allow-target-extra .mcp.json .codex/config.toml
# Compare the editor's JSONC file with the same reference:
configward-compare --from claude --to vscode .mcp.json .vscode/mcp.json
~~~

Use the verified [0.5.1a7 GitHub pre-release](https://github.com/rossell93/configward/releases/tag/v0.5.1a7)
wheel or install from a reviewed development checkout; the recorded PyPI 0.4.0
distribution does not include this command. Both entry points return the
same JSON report. Either side can use Claude strict JSON, Codex TOML or
VS Code JSONC; same-client comparison is also supported. The first input
is the desired reference and the second the current target. Select these
explicitly; the command does not discover a source of truth automatically.

## VS Code and native Copilot

Native Copilot's portable `mcpServers` files are not a supported comparison
client merely because they share a JSON root name with Claude. Static
scanning can read them; it does not assess migration equivalence. See the
[read-only Copilot MCP migration preflight](copilot-migration-preflight.md)
for current provider guidance, boundary checks and reproducible synthetic
observations.

## Supported comparison

Only the literal MCP server mapping is compared. Other top-level
settings are not assessed; their counts appear in the report. Names are
matched exactly (ASCII letters, digits, hyphens and underscores; up to
128 characters). Inputs are bounded to 1,000,000 bytes and 256 servers
per file. Both files must parse unambiguously; duplicate keys, competing
server maps and recognized raw credential patterns fail the comparison.
Recognized credential markers decoded in ignored top-level settings or
target-only entries also fail the comparison, even under
`--allow-target-extra`. This is a bounded local screen, not an audit of
the excluded fields. Selected unsupported values remain unassessed.

- Local stdio: transport, command, ordered string arguments and literal
  string-valued environment map. Omitted arguments/maps equal empty
  arguments/maps in this supported subset.
- Remote HTTP: transport, literal absolute HTTP(S) URL and literal
  string-valued header map. Codex's http_headers and the JSON clients'
  headers map to the same comparison field. Omitted maps equal empty
  maps. URL values and map keys/values are compared exactly, including
  header-name capitalization; no normalization of URLs or shell commands.
- Codex transport is inferred from exactly one command or URL. Claude
  may omit the stdio type; Claude HTTP and VS Code transports must be
  explicit. SSE, inherited environment options, client-specific fields,
  dynamic placeholders and unsupported or invalid literal values are
  unassessed for selected entries. Identical unsupported entries never
  count as matching.

The normal scope requires exactly the same server names. The explicit
--allow-target-extra option compares reference names only and reports
target-only names as ignored (their entry fields are not assessed).
It does not delete or approve these entries. Unrelated settings and
ignored target-only servers can contain their own risks.

The report contains server names, counts, known differing field categories
and fixed omission reasons. It does not disclose command, argument,
URL, environment or header values, map keys, raw configuration text or
file paths. Server names themselves may be private. Keep reports local
until reviewed. Recognized credential heuristics are not comprehensive;
do not use sensitive real data for public examples. Comparing literal maps
does not authorize copying them to another client. The converter continues
to refuse nonempty environment and header maps.

Exit 0: all selected supported entries match within the chosen scope.
Exit 1: complete comparison found missing, additional or differing entries.
Exit 2: invalid input or incomplete comparison. When selected entries are
unassessed, a JSON report still preserves other confirmed drift; malformed
root documents instead produce a generic error. Do not interpret exit 2
as equality. A match is not a security verdict, effective-settings
comparison or proof that either client accepts the file.

The command does not write or execute files, launch a server, expand
variables, resolve authentication, inspect network endpoints or migrate
client permissions. In the published 0.5.1a7 GitHub alpha and reviewed
development checkout, both raw input paths are checked for explicit Windows UNC and device namespace spellings
before either file is accessed. This lexical check does not identify mapped
drives, mounted network shares or linked parent directories. Use separately
selected trusted local files and directories; bounded reads reject
linked/nonregular leaves but are not an OS sandbox.
Use Risk or Doctor separately when the user's task requires them. Use
the converter only for its documented portable subset, then review and
compare the proposed result before any manual installation.
