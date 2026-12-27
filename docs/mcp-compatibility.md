# MCP client compatibility (v0.3.0)

ConfigWard checks selected files under the directory you pass to it. It does
not ask a client where its configuration is, connect to MCP servers, or prove
that a client accepts a configuration. Treat these checks as syntax and shape
hints, not a compatibility guarantee.

## Client matrix

| Client | Client configuration and official docs | What ConfigWard v0.3.0 scans | Important limits |
| --- | --- | --- | --- |
| Claude Code | Project `.mcp.json`; user configuration may be in `~/.claude.json`. See [Claude Code MCP docs](https://code.claude.com/docs/en/mcp). | A file named `.mcp.json` anywhere under the scan root. Checks JSON and selected `mcpServers`/`servers` entry shapes. | Does not discover `~/.claude.json`, evaluate Claude scopes or approvals, or validate `type`, variable expansion, authentication or connectivity. |
| Codex | Project `.codex/config.toml`; user `~/.codex/config.toml`. See the [Codex configuration reference](https://developers.openai.com/codex/config-reference/). | `config.toml` whose immediate parent is `.codex`, if under the scan root. Parses TOML and looks for `mcp_servers`. | Does not locate user configuration automatically, merge configuration layers, or validate profiles, policy, field semantics or connectivity. |
| Gemini CLI | Project `.gemini/settings.json`; user `~/.gemini/settings.json`. See [Gemini CLI MCP docs](https://geminicli.com/docs/tools/mcp-server/). | `settings.json` whose immediate parent is `.gemini`, if under the scan root. Checks JSON and an optional `mcpServers` mapping. | Does not locate user settings automatically or validate Gemini-specific MCP options, environment expansion, OAuth or connectivity. |
| VS Code / GitHub Copilot | Current Copilot workspace `.mcp.json`; user `$COPILOT_HOME/mcp-config.json` (default `~/.copilot/mcp-config.json`). See the [VS Code MCP configuration reference](https://code.visualstudio.com/docs/agents/reference/mcp-configuration). | Files named `.mcp.json` and `mcp-config.json` anywhere under the scan root. Checks JSON and selected `mcpServers`/`servers` entry shapes. | Does not distinguish Copilot from other clients or validate Copilot-specific fields, inputs, authentication or connectivity. The legacy `.vscode/mcp.json` `servers` format is recognized by filename, but that does not mean current Copilot reads it directly. |

The scanner recursively walks the supplied directory, excluding common
dependency/build directories and symlinks. Its MCP JSON filename allowlist is
`.mcp.json`, `mcp.json`, `mcp_config.json`, `mcp-config.json`, and
`claude_desktop_config.json`. TOML and Gemini settings are selected by the
parent-directory rules in the table. A user-level file is considered only if
it happens to be beneath the directory being scanned; ConfigWard does not
search home directories or client-specific locations for you.

For JSON, v0.3.0 looks for a top-level `mcpServers` or `servers` object and
checks only a few entry properties: `command`, `url`, `httpUrl`, string-array
`args`, and mapping-shaped `env`, `headers`, or `http_headers`. For Codex TOML
it looks for `mcp_servers`. The v0.3.0 CLI also rejects duplicate JSON keys, nonstandard JSON constants and conflicting MCP server maps, and flags malformed transport values. This is not a full client schema validator:
unsupported properties and client-specific rules can pass without findings,
and recognized entries can still fail when a client loads or connects to them.

The [portable MCP converter](conversion.md) supports a narrower subset of Claude Code JSON and Codex TOML. It is not a general migration tool for other clients. The VS Code extension checks only selected open JSON and instruction files; it does not parse TOML or full JSONC. The [synthetic examples](../examples/README.md) can be checked without running any servers.

## Development changes (not yet in the 0.3.0 package)

The CLI can also inspect one supported file directly. Editor-managed `.vscode/mcp.json` accepts JSONC comments and trailing commas in the development CLI and extension; native Copilot `.mcp.json`, `mcp-config.json`, and other JSON files remain strict. This does not imply the native Copilot harness reads editor-managed files directly. The browser checker has an explicit JSONC switch. Duplicate object keys remain errors, including in JSONC. The published converter remains Claude/Codex only. The reviewed development CLI can explicitly accept a server-only VS Code editor JSONC source for conservative Claude or Codex review fragments; it rejects all extra editor settings rather than stripping them. See the [converter's development source mode](conversion.md#explicit-vs-code-editor-source-development-checkout) and [VS Code JSON language documentation](https://code.visualstudio.com/docs/languages/json). This is not a native Copilot migration.

## Synthetic examples

These snippets illustrate configuration shapes only. `demo-server` is a
placeholder executable; ConfigWard does not run it. They contain no credentials.

Claude Code project `.mcp.json`:

~~~json
{
  "mcpServers": {
    "demo": {
      "type": "stdio",
      "command": "demo-server",
      "args": []
    }
  }
}
~~~

Codex project `.codex/config.toml`:

~~~toml
[mcp_servers.demo]
command = "demo-server"
args = []
~~~

Gemini CLI project `.gemini/settings.json`:

~~~json
{
  "mcpServers": {
    "demo": {
      "command": "demo-server",
      "args": []
    }
  }
}
~~~

VS Code / Copilot workspace `.mcp.json`:

~~~json
{
  "mcpServers": {
    "demo": {
      "type": "stdio",
      "command": "demo-server",
      "args": []
    }
  }
}
~~~

For client-specific requirements and configuration destinations, use the
official documentation linked in the matrix.
