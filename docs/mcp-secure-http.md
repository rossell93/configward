# Secure Engine: authenticated HTTP transport preview

This source-checkout-only preview connects the existing [offline token
policy](mcp-secure-auth.md) and [local content reviewer](mcp-content-review.md)
to the official MCP SDK's stateless Streamable HTTP resource server.
It is separate from the anonymous synthetic pilot. Do not deploy it or send
confidential inputs yet; all verification uses synthetic data and ephemeral keys.

## Boundary

`scripts.mcp_secure_http.create_app(policy)` requires an explicit reviewed
`TokenPolicy`. There is no default key, caller allowlist, environment-derived
host or anonymous fallback. The SDK publishes OAuth protected-resource metadata
and requires a valid bearer token on `/mcp`, including discovery and calls.
The adapter pins the expected issuer, resource and review scope. The SDK
verifier maps a validated principal to minimal access-token metadata, and the
review tool verifies the token again before invoking the content reviewer.
The second check also denies a direct tool invocation without an authenticated
HTTP context and handles expiry between routing and execution.

The app registers exactly one read-only tool, `configward_review_content`,
with OAuth scope metadata. Its arguments are `kind`, `content`, and
`operation`; no paths, URLs to fetch, commands, or writes are accepted.
The HTTP envelope is limited to 131,072 bytes to allow JSON escaping of the
existing 16,384-byte UTF-8 content limit. DNS-rebinding protection allows
only the configured resource host, with no browser origins allowed by
default. The canonical issuer and resource must match the token policy exactly.
The report excludes source text, tokens and principal identifiers; it may
still disclose counts, locations and other sensitive metadata.

The server does not issue tokens, authenticate users itself, refresh keys,
revoke access, implement replay protection or establish a production privacy
boundary. Framework and hosting errors may log request information. It is not
a complete OAuth deployment, a ChatGPT login test, or a distributed resource
limiter. An independent review of provider metadata, client registration,
PKCE, resource binding, key lifecycle, resource limits and log redaction is
required before any remote private-data operation. The existing public pilot
and installed plugins are unchanged.

The separate [OAuth discovery preflight](mcp-oauth-preflight.md) checks public
metadata for a proposed predefined public-client profile without contacting
a provider or establishing a real login.

## Tests

From the reviewed source checkout in an isolated Python environment:

~~~sh
python -m pip install 'mcp==2.3.0' 'PyJWT[crypto]>=2.13,<3'
python -m unittest tests.test_mcp_secure_auth tests.test_mcp_secure_http -v
~~~

The local boundary tests use actual signed tokens and actual review functions.
The SDK integration test uses its ASGI application and a test client without
opening a listener. It checks metadata, unauthenticated and unauthorized
requests, authenticated initialization and tool discovery, a real tool call,
Host/Origin checks and the HTTP and content limits. The dedicated CI job
requires both the crypto and SDK dependencies and runs the transport test.

References: [MCP Python SDK authorization](https://py.sdk.modelcontextprotocol.io/run/authorization/)
and [OpenAI plugin authentication](https://developers.openai.com/plugins/build/auth).
