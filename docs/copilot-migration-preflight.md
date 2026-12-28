# Read-only Copilot MCP migration preflight

Microsoft's [MCP configuration reference](https://code.visualstudio.com/docs/agents/reference/mcp-configuration) and [migration guide](https://code.visualstudio.com/docs/agent-customization/migrate-customizations) describe a transition from the old VS Code Local harness to the native Copilot configuration. As of 26 December 2026, the reference announces removal of Local in February 2027. Recheck the official documentation before migrating.

## What ConfigWard can and cannot tell you

The editor-managed `.vscode/mcp.json` uses a `servers` mapping; Copilot's native workspace-root `.mcp.json` and user `mcp-config.json` use `mcpServers`. ConfigWard recognizes these filenames for static scanning. **Read coverage is not compatibility coverage.** The current comparison accepts Claude, Codex and VS Code only; it has no Copilot client mode. The converter supports only its documented conservative Claude/Codex subset. Do not select `claude` for a native Copilot file merely because both use a similarly named JSON mapping.

On disposable, synthetic copies, from a reviewed source checkout, run:

```sh
python configward.py --require-coverage ./review/editor/.vscode/mcp.json
python configward.py --require-coverage ./review/native/mcp-config.json
python configward_risk.py ./review/editor/.vscode/mcp.json
python configward_risk.py ./review/native/mcp-config.json
```

The scanner and Risk inspect local selected inputs only. Neither starts servers, resolves variables, reads secret storage or proves a new runtime will accept the old configuration. Use the original provider editor and review the destination manually. Never paste actual credentials into shared files or public examples.

## Optional browser boundary review

The [local browser preflight panel](https://rossell93.github.io/configward/#copilot-preflight)
accepts one editor JSONC and one native Copilot JSON input. Use synthetic or
redacted copies only. It displays fixed review categories without server
names, field names from your configuration, or values. The pane clears both
raw input fields after analysis. It performs no network request or migration.
For shared server names, the review also detects changes in explicitly
declared, unambiguous stdio or HTTP(S) literal transports, commands, ordered
arguments and URLs. Omitted arguments and an explicit empty array are a
declaration difference, not evidence of different effective arguments.
URLs are compared literally, not normalized. Dynamic, ambiguous or
unsupported selected fields (including native aliases or legacy SSE,
and URLs with user information, queries or fragments) are marked
unassessed for this comparison. Additional policy settings remain separate
review flags; it does not infer default or effective tool selection.
A report with no known flags still does not establish client compatibility,
literal or permission equivalence or approval to run a server.

## Manual boundary checks

| Editor or native feature | Review before migration |
| --- | --- |
| Input prompts and command-derived values | Distinguish references from actual secrets. Native Copilot does not reproduce the editor's prompt/command secret mechanism. Choose an authorized authentication method; never substitute literal secrets. |
| Environment references and files | Syntax and host environment differ. Verify on the actual execution host; do not copy `envFile` or assume a variable from another machine exists. |
| Sandbox and development controls | Review both per-server and top-level controls. A portable entry does not automatically retain editor-specific sandbox rules. Check the destination session and server permissions. |
| OAuth settings and working directory | Native and editor forms differ. Follow provider authentication guidance; verify required paths on the destination host. |
| Native `tools` selection | Recheck tool scope and approvals. A matching command/URL does not establish equivalent available tools or permission boundaries. |

Keep the original file and verify the intended server in the correct client under approved credentials and permissions before removing it. Do not treat successful static checks or identical literal fields as authorization to run a server.

## Reproducible boundary evidence

A six-case local synthetic matrix (native tool selection, password input, per-server sandbox, top-level sandbox, environment file, OAuth) exercised existing scanner/Risk/compare commands on neutral placeholder files. All six cases had complete static read coverage and no findings at the default Risk threshold. The unsupported `copilot` comparison argument refused with exit 2. A deliberately mislabeled `claude` target was tested solely to expose a misuse: five cases were unassessed (exit 2), and the top-level sandbox-only case reported literal equality while explicitly counting one ignored source root setting. This demonstrates why users must not mislabel formats or infer permission equivalence. No source was modified, no endpoint connected, and no server was launched. These are synthetic observations, not proof of actual client migration or independent adoption.

For example, the following disposable editor configuration contains a
root-level sandbox rule. Its server command is a placeholder and must not
be started:

```json
{
  "servers": {"sample": {"type": "stdio", "command": "example-placeholder", "args": []}},
  "sandbox": {"filesystem": {"allowWrite": ["${workspaceFolder}"]}}
}
```

A native file with only the literal server definition omits that control:

```json
{
  "mcpServers": {"sample": {"type": "stdio", "command": "example-placeholder", "args": []}}
}
```

Both can pass static read checks; the omitted boundary still needs review.
This example is intentionally not a proposed migrated configuration.
