# ConfigWard MCP server (development preview)

For the separate stateless HTTP experiment using fixed synthetic examples only,
see the [MCP HTTP pilot](mcp-http-demo.md). Do not expose this project-scoped
local server to the Internet.

The optional native MCP server exposes five local tools using the official
Python SDK v2 and the stdio transport. The host launches a local process;
no HTTP listener, network endpoint, or model API is created.

Install from a reviewed development checkout (the published 0.4.0 wheel
does not include this server):

~~~sh
python -m pip install ".[mcp]"
python -m configward_mcp --help
~~~

The optional extra requires `mcp>=2.2,<3`. If startup reports that the
required SDK API is unavailable, install the extra with the same dedicated
Python interpreter that the client will launch. A different or incompatible SDK
already installed elsewhere does not satisfy this requirement. The startup
error is printed to stderr, returns exit code 2 and does not start the server.

Configure the client to launch the installed Python interpreter with
arguments `-m configward_mcp --project ABSOLUTE_PROJECT_PATH`. The process
requires one explicit, absolute, trusted project directory, not the home
directory or filesystem root.

## Example local configuration

For a compatible JSON MCP client, review and add the following server entry
to the existing configuration. Substitute the absolute paths for the
actual interpreter (with the development package installed) and project.
Do not overwrite other server entries or modify client permissions.

~~~json
{
  "mcpServers": {
    "configward": {
      "command": "/absolute/path/to/venv/bin/python",
      "args": ["-m", "configward_mcp", "--project", "/absolute/path/to/project"]
    }
  }
}
~~~

For Codex TOML:

~~~toml
[mcp_servers.configward]
command = "/absolute/path/to/venv/bin/python"
args = ["-m", "configward_mcp", "--project", "/absolute/path/to/project"]
~~~

On Windows, use the actual Python executable path (JSON requires escaped
backslashes). Consult the host documentation and review any startup or tool
approval prompts. These examples do not install or activate a server in the
user's client automatically.

## Tools

| Name | Input | Result |
| --- | --- | --- |
| configward_scan | path | Syntax/shape diagnostics for one file |
| configward_doctor | path | Explanations and review-only repair coordinates |
| configward_risk | path | Static risk indicators and coverage |
| configward_context | path | Instruction file bytes and repetition counts |
| configward_explain_rule | code | Static Doctor or Risk rule guidance |

Paths use forward slashes and are relative to the configured project.
No recursive scans, wildcard paths, generic file reads, memory access,
permission changes, subprocess execution or writes are exposed. File types
follow the existing scanner allowlist. The context tool accepts only
supported Markdown instruction files. Advanced YAML skill validation and
cross-file context analysis remain available through the CLI.

Each file read is limited to 128,000 bytes. Diagnostic displays are capped
at 40 rows and a 48,000-byte ASCII-JSON representation, with full finding
counts and omitted-row counts. Repair coordinates are capped separately.
The full protocol message may be larger because the SDK provides both
text and structured content. Risk reports retain explicit incomplete
coverage. Errors do not print the source value or absolute path.

## Trust boundary

The server rejects absolute and traversing tool paths, excluded directories,
unsupported names, symbolic links, Windows reparse points, hard-linked
files and nonregular files. POSIX uses directory-relative no-follow opens;
the portable fallback checks directory and file metadata and compares the
opened file identity. The root is fixed when the server starts. This is
defense in depth, not an OS sandbox; concurrent hostile filesystem changes,
mounts, or an adversary with the same process privileges are outside the
guarantees. Run only on a trusted stable checkout under restricted OS
permissions. Do not expose it to untrusted remote clients.

Reports do not include raw configuration values or source instructions.
Relative filenames and rule metadata may still be sensitive. The client
may send tool output to its model provider. Do not equate local processing
with an entirely local conversation. Read-only MCP annotations are hints,
not an authorization mechanism.

The SDK tests use an in-memory client and a real local stdio subprocess,
including discovery, structured output and refusal of path traversal.
They do not certify every MCP host or demonstrate live Claude Code/Codex
compatibility. Verify client discovery and approvals in a real session.

References: [official Python SDK](https://py.sdk.modelcontextprotocol.io/),
[tool schemas and annotations](https://py.sdk.modelcontextprotocol.io/servers/tools/),
[structured results](https://py.sdk.modelcontextprotocol.io/servers/structured-output/).
