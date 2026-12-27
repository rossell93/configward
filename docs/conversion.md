# Portable MCP configuration conversion

The 0.3.0 converter supports a conservative subset of Claude Code
project JSON and Codex TOML MCP entries in either direction. It does not
install or launch MCP servers, call APIs, modify the input file, merge into
existing client settings, or verify connectivity.

## Browser preview

Try the [interactive converter](https://rossell93.github.io/configward/#converter) with synthetic examples. It has a deliberately narrower scope than the Python CLI: MCP-only input, no environment or header settings (even empty ones), and only bare MCP TOML tables with single-line double-quoted strings or arrays of strings. Blank lines and whole-line comments are accepted; inline comments, quoted table names, trailing commas and multiline TOML values are not supported. Use the Python CLI for broader TOML parsing. Conversion runs locally in the browser and never launches servers or sends input to a remote endpoint.

## Quick start

Install the published version with `python -m pip install rossellforge-configward==0.3.0`, or install a reviewed source checkout with `python -m pip install .`. Version 0.2.0 does not include this command. See the [synthetic examples](../examples/README.md) for a safe first conversion.

~~~sh
configward-convert --from claude --to codex .mcp.json > codex-mcp-preview.toml
configward-convert --from codex --to claude codex-mcp-preview.toml > claude-mcp-preview.json
~~~

Always redirect to a **new** file. Shell redirection can truncate an existing
file before the converter runs, including the input file if the same path
is used. The recorded PyPI 0.4.0 and GitHub 0.5.1a6 pre-release retain
the stdout-only interface.

### Create an exclusive new fragment (development checkout)

In this reviewed development checkout, opt into writing a **new** UTF-8
review fragment directly, without terminal redirection. This is not
available in the previously published distributions.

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
are refused. This tightens earlier converter CLI behavior; the in-memory
`convert_config` API and portable subset are unchanged. Review output manually before copying the MCP fragment into either
client's configuration. A conversion error exits with code 2, emits no
converted output, and does not print the source configuration.

## Supported subset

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
