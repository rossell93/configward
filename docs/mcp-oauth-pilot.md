# Secure Engine: authenticated synthetic pilot

This opt-in ASGI factory prepares the first real OAuth connection test without
exposing the arbitrary-content review tool. It is separate from the anonymous
pilot and authenticated content-review development preview. It registers exactly
one tool, `configward_review_sample`, with fixed sample and operation selectors.
The existing six repository fixtures are reused. No user-supplied content is
processed, no file is opened, and no server or command in a fixture is launched.
Do not send confidential inputs: transport or framework logs may retain request
metadata, validation errors or unexpected submitted arguments.

## Operator configuration

`create_app(policy)` requires the existing strict `TokenPolicy`.
`hosted_app()` requires an explicitly supplied `CONFIGWARD_OAUTH_PILOT_CONFIG`
environment variable. Its UTF-8 JSON object has exactly these fields:

| Field | Required value |
| --- | --- |
| `issuer` | Exact approved HTTPS authorization server issuer |
| `resource` | Exact HTTPS MCP URL with path `/mcp` |
| `key_id` | Approved public signing key ID |
| `thumbprint` | Independently approved RFC 7638 SHA-256 JWK thumbprint |
| `jwks` | Verified public JWKS object, not a URL |
| `allowed_subjects` | Nonempty list of approved subject identifiers |
| `allowed_clients` | Nonempty list of approved OAuth client identifiers |

There are no defaults, wildcard callers, secrets in source control or automatic
network retrieval of metadata or keys. Invalid configuration refuses startup.
The loader requires strict JSON and caps the configuration at 98,304 UTF-8 bytes;
the JWKS limit and all key requirements in [pinned public signing keys](mcp-secure-jwks.md)
still apply. The actual identity-provider configuration belongs in the trusted
host's environment, not this repository or a chat transcript. The pin must be
approved from an independent trusted source, not from an incoming token.

The SDK enforces OAuth at `/mcp`, publishes protected-resource metadata and
binds tokens to the exact resource and review scope. The tool rechecks the
verified token before calling the existing synthetic analyzer. HTTP bodies
are limited to 16,384 bytes; the permitted Host is taken from the configured
resource URL, not a request header. Browser origins are not allowlisted.
No alternate unauthenticated tool route is registered.

## First real connection: gates still open

- Use a separate test tenant and endpoint, not the existing public deployment.
- Obtain the actual issuer, registered client, callback and resource from the
  provider and ChatGPT; verify their metadata with the existing preflight.
- Configure the provider's resource parameter compatibility, RS256 access
  token profile, maximum 900-second lifetime and `configward:review` scope.
  Verify the actual token matches the strict verifier, including header shape,
  client ID, subject, single audience and issuer. Do not weaken the policy
  merely to pass a login test.
- Independently approve the public signing key and caller allowlists. Confirm
  hosting limits, authentication failure behavior, logging and privacy before
  deploying. Only synthetic requests are in scope for the first connection.
- Observe a real authorization-code + PKCE exchange and authorized/denied
  calls from ChatGPT. Never paste tokens or credentials into the chat or issue.

A successful synthetic login would not establish production revocation, key
rotation, distributed rate limiting, privacy, or readiness for private data.
The factory is not a deployed service and does not provision an OAuth tenant.
See [OAuth discovery preflight](mcp-oauth-preflight.md) for the candidate
provider and client profile. The exact callback URI must be obtained from the
connection's management page, not guessed.

## Local verification

From the reviewed source checkout in an isolated environment:

~~~sh
python -m pip install 'mcp==2.3.0' 'PyJWT[crypto]>=2.13,<3'
python -m unittest tests.test_mcp_oauth_pilot -v
~~~

The dedicated secure-auth workflow requires the actual crypto and MCP SDK
libraries. Tests use generated signing keys and synthetic inputs only.
