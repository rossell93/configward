# Secure Engine: OAuth discovery preflight

This source-checkout-only helper checks explicitly supplied, public OAuth
metadata before a future provider integration. It never fetches a URL, opens a
listener, obtains an access token or tests an actual login. It does not change
the authenticated HTTP preview, the anonymous pilot or any installed plugin.

## Selected initial client profile

The proposed first private integration uses a predefined public OAuth client
with authorization-code + PKCE S256 and token endpoint method `none`. This
keeps the existing explicit client-ID allowlist and avoids maintaining a
client secret or enabling automatic client registration for this first test.
CIMD, DCR and confidential-client modes are separate future profiles, not
implicitly supported by this checker. The exact redirect URI must be obtained
from the actual ChatGPT connection management page and registered with the
provider; do not guess a callback ID.

Supply the expected issuer and canonical HTTPS MCP resource URL (path `/mcp`)
plus the two public JSON documents. The offline checks cover exact issuer and
resource matching, the single expected authorization server, HTTPS authorize,
token and JWKS URLs without credentials, fragments or query strings, S256,
authorization-code support, explicit public-client authentication support,
the resource review scope and header bearer transport. These are deliberately
narrow ConfigWard requirements, not a general OAuth conformance validator.
The provider's review scope may be absent from discovery metadata, which
produces a warning instead of proving that the provider cannot grant it.
The callback mode is a prediction from the advertised issuer-identification
flag; a real callback must still be verified.

Run from the reviewed checkout:

~~~sh
python -m scripts.mcp_oauth_preflight < public-metadata.json
~~~

Example input (fictional metadata; not proof of a functioning provider):

~~~json
{
  "issuer": "https://identity.example.invalid/",
  "resource": "https://review.example.invalid/mcp",
  "authorization_metadata": {
    "issuer": "https://identity.example.invalid/",
    "authorization_endpoint": "https://identity.example.invalid/authorize",
    "token_endpoint": "https://identity.example.invalid/oauth/token",
    "jwks_uri": "https://identity.example.invalid/.well-known/jwks.json",
    "response_types_supported": ["code"],
    "grant_types_supported": ["authorization_code"],
    "code_challenge_methods_supported": ["S256"],
    "token_endpoint_auth_methods_supported": ["none"],
    "authorization_response_iss_parameter_supported": true,
    "scopes_supported": ["configward:review"]
  },
  "resource_metadata": {
    "resource": "https://review.example.invalid/mcp",
    "authorization_servers": ["https://identity.example.invalid/"],
    "scopes_supported": ["configward:review"],
    "bearer_methods_supported": ["header"]
  }
}
~~~

The CLI reads at most 65,537 bytes to enforce a 65,536-byte UTF-8 input limit,
rejects duplicate JSON keys, and prints static diagnostic codes rather than
input metadata values. Exit 0 means the selected metadata checks passed;
exit 1 means they did not; exit 2 means invalid input. Every report has
`ready_for_private_data: false`, even when `metadata_passed` is true. Do not
include tokens, secrets, private logs, or personal identifiers in this input.
No network, filesystem writes, provider accounts or model calls are needed.

## Candidate provider: Auth0 (not provisioned or verified)

Auth0 documents MCP resource-parameter compatibility and the RFC 9068 token
profile, making it a candidate for this particular preview. Its published
support is not proof of compatibility with our actual tenant or strict token
policy. Verify current account entitlements, region, retention, cost and
provider configuration before provisioning. No provider has been activated by
this change.

For a separate synthetic-only test tenant, after authorization to provision:

1. Register the exact future private MCP URL as the API identifier, enable
   resource-parameter compatibility, and verify that the authorization and
   token requests preserve the intended audience.
2. Select RFC 9068 access tokens with RS256, configure the main API token
   expiration to at most 900 seconds, and authorize only `configward:review`.
   Do not assume the default token profile or expiry matches our verifier.
3. Register a dedicated public authorization-code/PKCE client and its exact
   ChatGPT callback; restrict allowed users and API grants. Keep the existing
   explicit subject/client allowlists. Do not enable DCR or CIMD for this
   first selected profile.
4. Review the provider's actual public discovery documents and the resource
   server's actual metadata with the preflight. Verify the JWKS and choose the
   trusted signing key out of band. Do not accept keys supplied by a token.
5. Independently validate a real authorization-code exchange: PKCE, callback
   issuer when advertised, exact audience, approved subject/client, scope,
   lifetime, and the strict access-token header and claims profile. Do not
   relax the verifier merely to accommodate a failed login. Tokens or secrets
   must stay out of chat transcripts, source control and diagnostic output.
6. Review rotation/revocation, resource and concurrency limits, privacy and
   logging, and ChatGPT linking/error behavior; exercise authorized and denied
   calls with synthetic content only. A passing metadata preflight does not
   establish any of these properties or authorize deployment with real data.

References reviewed 2026-12-08:

- [OpenAI plugin authentication](https://developers.openai.com/plugins/build/auth)
- [Auth0 MCP authentication general availability](https://auth0.com/blog/auth0-auth-for-mcp-servers-generally-available/)
- [Auth0 resource parameter compatibility guidance](https://support.auth0.com/center/s/article/mcp-audience-error-with-auth0)
- [Auth0 RFC 9068 access token profiles](https://auth0.com/blog/jwt-access-tokens-profiles-now-in-ga/)
- [Auth0 expiration setting for authorization-code PKCE](https://support.auth0.com/center/s/article/How-to-use-Token-Expiration-For-Browser-Flows-Seconds-field-in-API)

See [pinned public signing keys](mcp-secure-jwks.md) for the separate offline
key-selection and policy construction step.

## Tests

~~~sh
python -m unittest tests.test_mcp_oauth_preflight -v
~~~
