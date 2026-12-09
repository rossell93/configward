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

## Observed native ChatGPT connection (2026-12-09)

An isolated hosted synthetic pilot from source revision
[`e6fd723`](https://github.com/rossell93/configward/commit/e6fd72317d8fcba2690cce05198d79f9fde49221)
was connected to ChatGPT through OAuth. The operator-approved connection
advertised `configward:review`, and actual calls returned the
`authenticated-synthetic-only` scope. The same source revision passed
19/19 [GitHub checks](https://github.com/rossell93/configward/actions/runs/48191419372)
(across its CI workflows). An earlier connection attempt exchanged an
authorization code successfully but granted no API scope; explicit
per-application authorization of `configward:review` resolved that observed
failure. No credentials, account identifiers or private logs are recorded here.

A live parity check made 18 calls to each of the public and authenticated
pilots, covering six predefined samples with three supported operations each.
All 18 report pairs matched exactly after removing only `input_scope` and
`pilot_notice`; both expected scope markers and sample names were also checked.
The comparison is an operator observation, not an independent accuracy,
latency, security or agent-performance study. Both pilots use the same
underlying analyzer. No comparative agent sessions are counted by this check.

| Sample | Operations | Matching pairs |
| --- | --- | ---: |
| clean-json | scan, doctor, risk | 3/3 |
| broken-json | scan, doctor, risk | 3/3 |
| risk-json | scan, doctor, risk | 3/3 |
| codex-toml | scan, doctor, risk | 3/3 |
| vscode-jsonc | scan, doctor, risk | 3/3 |
| repeated-instructions | scan, doctor, context | 3/3 |

## Use with the standalone workflow

When the task explicitly concerns a built-in synthetic example and the host
exposes the authenticated tool, select `configward_review_sample` with a
supported sample and operation. Verify the actual response and its scope
marker; if authentication fails, report that rather than silently using the
anonymous tool as an authenticated substitute. Never submit the user's
configuration, credentials, project contents or other private text. For real
files use the separately authorized local workflow when available. Do not
invoke a remote diagnostic merely because the skill is active or a task
needs a different kind of artifact. The skill does not install or activate
this connector, and this tool does not alter model reasoning or memory.

Check risk coverage as well as finding counts: a broken JSON fixture returns
zero risk findings with `coverage_complete: false`, not a clean bill of
health. A Doctor repair remains a preview, not an applied change. Keep
independent comparative evaluation under the existing
[competitive study protocol](../bench/competitive-01/README.md).

The [native routing acceptance evaluation](native-routing-evaluation.md)
provides twelve fixed tool-selection and result-interpretation scenarios and
an offline grader. It does not yet contain independent skill trials and does
not change the installed workflow or hosted pilot.

## Requirements for repeating the connection and remaining gates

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
The source factory itself does not provision an OAuth tenant or hosting; a
separate operator deployment was exercised as described above.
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
