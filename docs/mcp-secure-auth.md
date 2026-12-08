# Secure Engine: offline access-token policy preview

This is the next development step after [local content review](mcp-content-review.md).
It is an offline JWT access-token verifier, not an OAuth authorization server,
HTTP middleware, deployed MCP tool, or production-ready authentication service.
The anonymous synthetic pilot remains unchanged. Do not send private content to it.

## Explicit policy

Use the reviewed source checkout in an isolated Python 3.11+ environment with
PyJWT's crypto support (`PyJWT[crypto]>=2.13,<3`). No new core engine dependency
or CLI entry point is introduced. `scripts.mcp_secure_auth.TokenPolicy` requires
an operator-supplied exact HTTPS issuer, exact HTTPS resource URL ending in
`/mcp`, pinned key ID and RSA public key (at least 2048 bits), plus explicit
nonempty allowlists of subject IDs and OAuth client IDs. No keys are fetched
or loaded from token-provided locations. There is no default permissive policy.

The preview deliberately supports a narrow JWT access-token profile:

- RS256 signatures only, with the configured key ID, and `at+jwt` or
  `application/at+jwt` type. No embedded or remote key headers.
- Required issuer, single exact audience, subject, client ID, scope, issued-at,
  expiration and token ID; expiry and not-before checks, no clock tolerance.
- The exact `configward:review` permission, explicit caller allowlists,
  integer time claims and a maximum 900-second token lifetime.
- Compact tokens capped at 8192 characters. Invalid tokens return `None`;
  accepted tokens return only a minimal principal, not the token or claims map.

Signature and time checks use PyJWT, not custom cryptography. No requests,
key discovery, token issuance, logging or storage are implemented here.
The token ID is required for this profile but is not a replay cache. Bearer
tokens can be replayed until expiry; revocation, key rotation and provider
compatibility still need review. The strict profile intentionally rejects
other valid provider-specific formats, including multi-audience tokens.

## Verify before any transport integration

~~~sh
python -m pip install 'PyJWT[crypto]>=2.13,<3'
python -m unittest tests.test_mcp_secure_auth -v
~~~

Tests generate ephemeral RSA keys and synthetic tokens in memory, covering
wrong signatures, issuer, audience, identity, client, scope, time claims,
malformed inputs and absent configuration. The dedicated CI job installs and
imports the required crypto libraries before running the focused suite.
No external identity provider or real user account is involved.

The separate [authenticated HTTP transport preview](mcp-secure-http.md)
connects this policy to the SDK for isolated tests, not production hosting.

## Next security gate

Use an actual reviewed OAuth 2.1 identity provider, verify issuer discovery,
registration/client compatibility, key rotation and revocation policy, and
bind the verified identity to the SDK's HTTP authorization boundary. Require
resource metadata, scopes and denial before content parsing, plus request
and concurrency limits, privacy/logging review, and real MCP client tests.
Keep synthetic and authenticated services separate. The verifier alone
cannot establish that any endpoint is protected or that a user has logged in.

References: [MCP Python SDK authorization](https://py.sdk.modelcontextprotocol.io/run/authorization/)
and [OpenAI plugin authentication](https://developers.openai.com/plugins/build/auth).
