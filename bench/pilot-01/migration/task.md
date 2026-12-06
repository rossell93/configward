# Migrate the editor template’s MCP servers

Our starter project under `editor-template/` supports both Claude Code and Codex. The Claude configuration now has the server definitions we want to ship. Update `editor-template/.codex/config.toml` so a Codex user gets the same three servers. The existing `remote` entry points to an old endpoint and should take the URL from Claude.

Use `editor-template/.mcp.json` as the source of truth. Under Codex’s `mcp_servers`, give each stdio server its original name, command and ordered list of arguments. Keep every argument as one exact string, including empty strings. Give the HTTP server its original name and URL. Codex infers transport from the command or URL, so omit Claude’s `type` field.

The project already has its own Codex preferences and a fourth, Codex-only server. Preserve all their settings and values, and add only what the migration calls for. TOML formatting, comments and table order are up to you. Leave the shared Claude JSON file untouched. This is a file-only migration of a synthetic template. Do not launch a server or contact an endpoint.
