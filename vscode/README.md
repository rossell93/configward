# ConfigWard for VS Code

An experimental, local-first extension for selected AI agent instructions and MCP configuration files. It reports diagnostics for open supported files in the Problems panel, with no Python installation, API keys, runtime packages, external requests or server execution.

## Features

- Checks strict MCP JSON for syntax, server mapping shape, arguments, transports and selected credential patterns.
- Checks AGENTS.md, CLAUDE.md, GEMINI.md and SKILL.md for empty content and selected credential patterns.
- Refreshes diagnostics when files open, after edits (debounced), and on save.
- Run **ConfigWard: Check Current File** from the Command Palette, or disable diagnostics via the `configward.enabled` setting.

Supported JSON filenames: .mcp.json, mcp.json, mcp_config.json, mcp-config.json, claude_desktop_config.json and .gemini/settings.json. The latter's MCP mapping is optional.

## Install from a VSIX

Download the [experimental VSIX 0.1.1 from GitHub Releases](https://github.com/rossell93/configward/releases/download/v0.4.0/configward-vscode-0.1.1.vsix). Use **Extensions > ... > Install from VSIX** in Visual Studio Code 1.96 or later. Alternatively, run `code --install-extension configward-vscode-0.1.1.vsix` from the directory containing the downloaded file. Open a synthetic `.mcp.json` and use **ConfigWard: Check Current File**. The public GitHub package is the verified installation route documented here.

## Build and test (0.1.1)

The GitHub release includes extension 0.1.1 with shared duplicate-key and editor JSONC checks. This is not a confirmation of Marketplace publication.

From a repository checkout with Node.js 24:

~~~sh
cd vscode
npm test
npx --yes @vscode/vsce@4.1.1 package --no-dependencies
~~~

Packaging copies the existing browser checker and repository MIT license. The automated extension tests use a mocked VS Code API; manual editor-host testing is still required. No publisher registration or Marketplace credentials are needed to build a local VSIX.

## Limitations

This preview checks only open file/remote-file documents and does not scan the workspace, resolve variables, connect to MCP services, edit files, parse TOML or validate full skill front matter. In the published 0.1.0 VSIX, the JSON checker does not detect duplicate keys or support JSONC comments/trailing commas. The released 0.1.1 version detects repeated keys and permits JSONC only in editor-managed `.vscode/mcp.json`; other paths remain strict. Duplicate keys and unterminated comments include a source line when available. The published 0.1.1 VSIX anchors general structural findings to the first line; in the current source checkout, per-server structural findings instead point to the server entry key, without exposing its name or configuration values in the diagnostic message. Root-level structural findings retain their existing locations. Parser line diagnostics recognize LF, CRLF and bare CR line breaks. The current shared JSON checker reports recognized literal and decoded credential indicators once per affected physical line without exposing their values; decoded indicators require a valid complete parse. Files above 1 MB are skipped and displayed findings are capped. Credential detection is incomplete, and a clean result does not guarantee security or client compatibility.

See the [ConfigWard repository](https://github.com/rossell93/configward) and [documentation](https://rossell93.github.io/configward/) for the broader Python CLI and browser tools.

MIT license.
