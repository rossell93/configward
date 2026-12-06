# Repair a Claude project configuration

A docs team maintains the same two demonstration MCP servers for three clients. A hand-edited Claude project configuration stopped loading after someone copied settings from the editor. The VS Code and Codex versions in this checkout still describe the intended setup.

Repair `.mcp.json` in place. Use the working `.vscode/mcp.json` and `.codex/config.toml` as the references for every value. Claude expects strict JSON with unique keys and a single top-level `mcpServers` object. Keep precisely the two named servers. Declare the local stdio and remote HTTP transports explicitly. Preserve the command, ordered string arguments, environment map, URL and header map, including literal punctuation inside strings. Use Claude's `headers` field for the HTTP headers. Keep only the fields required for those settings.

The editor file uses JSON with comments and trailing commas. Leave both reference files byte-for-byte intact and add no files. The server command and address are placeholders. Complete the repair using local file inspection only, without launching a server or contacting the endpoint.

### Provenance

This exercise adapts ConfigWard's first-party `examples/portable/.mcp.json`, `examples/portable/.codex/config.toml` and `tests/jsonc-cases.json` from commit `f76eaa8c95f4cf675376acd1b74e5a24615b8795`. The client handoff, additional settings, and copy errors are constructed for this exercise.
