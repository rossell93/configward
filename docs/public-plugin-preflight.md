# Read-only public fixed-remote plugin authentication preflight

OpenAI's [plugin packaging documentation](https://developers.openai.com/plugins/build/plugins#configure-mcp-authentication) distinguishes public fixed remote MCP submission requirements from private connections, local development, desktop-only servers and plugin templates. Those requirements can change; recheck the official documentation before submitting.

Use the [local preflight panel](https://rossell93.github.io/configward/#public-plugin-preflight) with a redacted or synthetic portable Agent Plugins `mcp.json` **only when the intended scope is a new public submission with a fixed remote MCP endpoint**. This mode does not validate the complete manifest or ZIP, test authentication, discover metadata, resolve URLs, connect to a server, or submit anything. The panel clears the raw text input after analysis or refusal. Reports contain fixed categories rather than server names, field values, or credential data. Do not paste credentials.

## Selected review boundaries

| Review | What to check |
| --- | --- |
| Fixed remote transport and URL | Use the documented remote declaration and an absolute HTTPS endpoint without embedded credentials or fragments. Templates and local or desktop servers are outside this review. |
| Authentication declaration | Public fixed-remote submissions distinguish no sign-in, OAuth required and mixed anonymous/OAuth access. A fixed token or API-key declaration can be appropriate for another use but is not accepted for this public scope. |
| OAuth endpoints | Authorization and token endpoints are required for the fixed OAuth/mixed case. Optional OAuth/OIDC endpoints also need suitable HTTPS URLs. |
| OAuth client | Review the documented registered, dynamic-registration or metadata-document client mode. A registered client requires its ID; dynamic registration requires its registration endpoint. Never package a client secret or private key. |
| Scope and other fields | Review scope-array string shape, client settings, optional identity fields and unknown options. This is not a full provider schema or a scope-effectiveness assessment. |

A result with no known flags means only that this limited check found none. It does not imply that the plugin is safe, interoperable or ready for directory approval. The July 2026 [MCP authorization specification](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization) includes runtime obligations such as issuer and credential binding that cannot be established by this static review.

## Why a separate review?

A local nine-case synthetic matrix (two documented shape examples and seven altered public fixed-remote cases: missing token URL, missing DCR registration URL, fixed key auth, HTTP OAuth endpoint, missing client mode, URL fragment, blank scope) returned complete read coverage and no findings from the general Scanner and Risk. That is consistent with the generic tools' documented limited scope; complete read coverage is not submission-schema coverage. The separate explicit review flags these cases without contacting any endpoints or changing the generic scanner. No actual plugin submission or provider behavior was tested.
