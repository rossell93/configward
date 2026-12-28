# Portable MCP configuration conversion

The 0.3.0 converter supports a conservative subset of Claude Code
project JSON and Codex TOML MCP entries in either direction. The reviewed
development source also has an explicit, narrower VS Code editor JSONC
source mode described below. It does not
install or launch MCP servers, call APIs, modify the input file, merge into
existing client settings, or verify connectivity.

## Browser preview

Try the [interactive converter](https://rossell93.github.io/configward/#converter) with synthetic examples. It has a deliberately narrower scope than the Python CLI: MCP-only input, no environment or header settings (even empty ones), and only bare MCP TOML tables with single-line double-quoted strings or arrays of strings. Blank lines and whole-line comments are accepted; inline comments, quoted table names, trailing commas and multiline TOML values are not supported. Use the Python CLI for broader TOML parsing. Conversion runs locally in the browser and never launches servers or sends input to a remote endpoint.

## Quick start

Install the verified [0.5.1a7 GitHub pre-release](https://github.com/rossell93/configward/releases/tag/v0.5.1a7) wheel using the [installation guide](installation.md#install-the-051a7-github-pre-release), or install a reviewed source checkout with `python -m pip install .`. The separately recorded PyPI 0.4.0 release supports the original stdout-only conversion; conversion was introduced in 0.3.0 and is absent from 0.2.0. See the [synthetic examples](../examples/README.md) for a safe first conversion.

~~~sh
configward-convert --from claude --to codex .mcp.json > codex-mcp-preview.toml
configward-convert --from codex --to claude codex-mcp-preview.toml > claude-mcp-preview.json
~~~

Always redirect to a **new** file. Shell redirection can truncate an existing
file before the converter runs, including the input file if the same path
is used. The recorded PyPI 0.4.0 and GitHub 0.5.1a6 pre-release retain
the stdout-only interface.

### Create an exclusive new fragment (development checkout)

The published 0.5.1a7 GitHub alpha and this reviewed development checkout
can write a **new** UTF-8 review fragment directly, without terminal
redirection. This option is absent from the earlier 0.5.1a6 wheel and recorded
PyPI 0.4.0 release. To use the commands below with an installed a7 wheel,
replace `python configward_convert.py` with `configward-convert`.

~~~sh
python configward_convert.py --from claude --to codex .mcp.json --output codex-mcp-preview.toml
python configward_convert.py --from codex --to claude codex-mcp-preview.toml --output claude-mcp-preview.json
~~~

Both destination names must be new. The converter validates the complete
fragment and bounds its UTF-8 output (including the final newline) to 1 MB
before staging it. It verifies staged bytes and publishes exclusively, then
verifies the new file. Existing names, including the input, directories,
links and dangling links, are refused. No output is published for invalid
conversion or oversized fragments. The default stdout interface is unchanged.

Choose an existing real local output directory with stable, trusted parent
components. Linked/reparse parent components, traversal, and explicit Windows
network/device namespaces are refused. This is not a sandbox against hostile
concurrent ancestor replacement; the exclusive leaf publication protects
against another writer claiming the destination name. If publication or final
readback fails, exit code 2 reports an unconfirmed output: inspect the
destination before retrying, because a new file may already exist. The tool
does not delete an uncertain final file. It never activates the fragment or
merges client settings. Heal and Migrate still require their separate reviewed
approval-bound export procedures.

The CLI reads only an explicitly selected regular, unlinked local file using
the same bounded snapshot reader as the Compare command. Symbolic links,
hard-linked inputs, nonregular files, oversized files and changed-file races
are refused. In the published 0.5.1a7 GitHub alpha and reviewed development
checkout, explicit Windows UNC and device namespace input spellings are refused before selected file
metadata access in both stdout and new-file modes. This lexical check does
not identify mapped drives, mounted network shares or linked parent
directories; choose trusted local paths. The original Claude/Codex
portable subset and stdout bytes for supported local files are unchanged.
Review output manually before copying the MCP fragment into either
client's configuration. A conversion error exits with code 2, emits no
converted output, and does not print the source configuration.

## Explicit VS Code editor source (development checkout)

Convert one explicitly selected, server-only editor JSONC review fragment to
the existing Claude JSON or Codex TOML output. The published GitHub 0.5.1a7
pre-release includes this mode; the earlier GitHub 0.5.1a6 and recorded PyPI
0.4.0 packages do not. The browser converter continues to support only the
original two formats. With an installed a7 wheel, use `configward-convert`
instead of `python configward_convert.py`.

For a **synthetic** input named `editor-review-fragment.jsonc`:

~~~jsonc
{
  // Placeholder for shape review only; never executed.
  "servers": {
    "demo": {
      "type": "stdio",
      "command": "placeholder",
      "args": [],
    },
  },
}
~~~

~~~sh
python configward_convert.py --from vscode --to claude editor-review-fragment.jsonc --output claude-editor-preview.json
python configward_convert.py --from vscode --to codex editor-review-fragment.jsonc --output codex-editor-preview.toml
~~~

For a bundled synthetic input and a reproducible temporary-output workflow
that scans, converts, reviews and compares both output formats without
installing or launching servers, see the
[development checkout review example](../examples/README.md#review-a-synthetic-vs-code-editor-fragment-from-a-checkout).

Comments and trailing commas are accepted, but duplicate keys, invalid JSONC
and ambiguous maps are rejected. The root must contain **only** the
`servers` mapping. Every entry requires an explicit `stdio` or `http`
type matching its transport: command and optional string arguments for
stdio, or a literal absolute HTTP(S) URL for HTTP. The existing portable
text and URL checks still apply.

No other root or entry fields are accepted, even when empty or when
`--mcp-only` is supplied. This includes editor inputs, environment and
header maps, working directories, environment files, sandbox rules,
permissions/tool lists, OAuth and development options. The converter will
not strip those settings; use independent client-specific review when they
are present. Credential-pattern screening includes literal source text
and parsed strings/keys. An unsupported entry makes the whole conversion
fail with no converted stdout or new file.

The output is a review fragment, not a native Copilot migration or
certification that another client accepts the definition. VS Code's
[configuration reference](https://code.visualstudio.com/docs/agents/reference/mcp-configuration)
distinguishes editor and native portable files. See the
[provider migration guidance](https://code.visualstudio.com/docs/agent-customization/migrate-customizations)
for options that do not transfer. The conversion never edits the source,
installs servers or activates settings. `--to vscode` remains unsupported.

## Supported subset (original Claude/Codex formats)

| Claude Code JSON | Codex TOML | Supported |
| --- | --- | --- |
| mcpServers | mcp_servers | Server map |
| type: stdio (or implicit stdio), command, args | command, args | Local process definition |
| type: http, url | url | Basic HTTP(S) endpoint |
| empty env or headers | empty corresponding mapping | No values to migrate |

Server names use ASCII letters, numbers, underscores, and hyphens.
For HTTP URLs, user information, query strings, and fragments are refused.
Nonempty environment variables, authentication headers, OAuth options,
permission/tool allowlists, disabled servers, timeouts, SSE, WebSocket,
client-specific options, and variable expansion are not converted.
Unsupported entries cause the whole conversion to fail rather than being
silently omitted. Empty argument strings and Unicode text are preserved.

If the source has unrelated top-level settings (for example a full Codex
configuration), explicitly opt into extracting an MCP-only fragment with
`--mcp-only`. The converter still refuses unsupported options inside MCP
entries. The fragment must never be treated as a full replacement for the
source or target client's settings.

The converter screens for a few recognized credential patterns, including
decoded markers in unrelated settings excluded by `--mcp-only`. This
is not a guarantee of secret-free output. Commands, arguments and URLs
can still contain sensitive information. Never paste real configuration
into a public issue or CI log. Review each executable and client approval
policy before enabling a converted server.

## References

- [Claude Code MCP configuration](https://code.claude.com/docs/en/mcp)
- [Codex MCP configuration](https://developers.openai.com/codex/mcp/)

This is not an official integration or endorsement by either provider.
