# Local-only content review preview

This developer preview is an intermediate step toward a separately reviewed,
authenticated MCP service. It reuses ConfigWard's existing static inspection
engine without opening a project or accepting a caller-selected filename.
It is **not registered as an MCP tool**, does not start a listener, and is not
part of the existing anonymous [HTTP pilot](mcp-http-demo.md).

From the reviewed source checkout, use Python 3.11+ and pipe an explicitly
selected UTF-8 input into the local process:

~~~sh
printf '%s' '{"mcpServers":{"demo":{"command":"demo",},},}' | python -m scripts.mcp_content_review mcp-json doctor
~~~

Formats: `mcp-json`, `codex-toml`, `vscode-jsonc`, `instructions` (AGENTS.md
paragraph semantics). Operations: `scan`, `doctor`, `risk` (configuration
formats only), and `context` (instructions only). The UTF-8 input is capped
at 16,384 bytes; oversized or invalid input is refused, not truncated.
The CLI consumes stdin, not a path or URL argument. The Python entry point
is `inspect_content(kind, content, operation)` in the same module.

The result uses an explicit field projection: diagnostic codes and severities,
line numbers, full finding counts and omitted-row counts; risk coverage and
server ordinals; optional comma-removal coordinates and remaining codes; or
context metrics. It excludes original text, paths, server names, arguments,
credential values, URLs, full diffs and dynamically generated guidance.
The repair preview does not edit anything. Token proxy is approximate.
Exit 0 means the review ran (findings may still be present); exit 2 means
invalid or unsupported input. No remote calls or model calls are made.

The report is not anonymization or a guarantee of safety: counts and locations
can still be sensitive, static rules can miss problems, and the calling host
may retain input and output. Use a trusted local environment; do not send
private configurations to the anonymous pilot. No production service,
authentication, persistence guarantee, or new host-native tool is provided.

A future private transport needs an independent access model and review,
verified client-compatible authentication and authorization, bounded request
and resource budgets, a reviewed logging/privacy policy, and denial-path
and real-client integration tests before it accepts real data. Deployment,
paid services and plugin updates remain separate decisions.

The separate [offline access-token policy preview](mcp-secure-auth.md)
implements an initial JWT verification boundary, not a protected transport.

Run the focused checks from the source checkout:

~~~sh
python -m unittest tests.test_mcp_content_review -v
~~~
