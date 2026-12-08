# ConfigWard MCP HTTP pilot

This opt-in experiment reuses the actual ConfigWard 0.5.0 static diagnostic
functions over the official MCP Python SDK's stateless Streamable HTTP
transport. The existing project-scoped stdio server is unchanged.

## Deliberate scope

The HTTP pilot accepts **only six repository-authored synthetic samples** and
static diagnostic rule codes. It does not accept a file path, user-provided
configuration, arbitrary URL, command, credential or project identifier. The
adapter never reads project files, contacts configured servers, executes
commands, writes files or makes provider/model calls. It does not store input
or provide an authenticated private review service. Its public-facing tools
are named `configward_scan_sample`, `configward_doctor_sample`,
`configward_risk_sample`, `configward_context_sample` and
`configward_explain_rule`. Reports explicitly say `synthetic-only`.

Do not send confidential inputs to this pilot. HTTP infrastructure may log
request metadata and SDK errors; this pilot is not a private processing
boundary. A future remote service for real projects requires a reviewed
input/access model, authentication, rate limits, privacy and logging policy,
and explicit authorization for hosting costs. Do not expose the existing
local project server to the Internet.

For a separate **local-only** preview that reviews explicitly supplied UTF-8
text without exposing it through the public MCP transport, see
[local content review](mcp-content-review.md).

## Run locally

From a reviewed checkout in a dedicated environment with Python 3.11+:

~~~sh
python -m pip install ".[mcp]"
python -m uvicorn scripts.mcp_http_demo:create_app --factory --host 127.0.0.1 --port 8000
~~~

Use `http://127.0.0.1:8000/mcp` with a compatible MCP client. `/health` is a
liveness endpoint, not evidence of tool discovery or successful invocation.
The SDK handles the MCP protocol, including initialization, list and call
operations. Transport settings use stateless JSON responses, a 16,384-byte
request limit and explicit Host/Origin checks. No browser origins are allowed
by default. The `hosted_app` factory requires an explicit allowlist or verified
provider-assigned hostnames; it never trusts an incoming Host as configuration.
Use TLS at the hosting boundary. A hostname allowlist is not authentication.

## Checks and deployment gate

~~~sh
python -m unittest discover -s tests -p test_mcp_http_demo.py -v
~~~

The seven core tests run without the optional SDK; the HTTP test requires it
and must pass before hosting or connecting a plugin. It exercises initialization,
tool discovery, actual calls, invalid sample refusal, Host/Origin checks and the
request size limit. Verify the actual hosted endpoint and native client tool
availability separately. Do not register an invented, local-only or unverified
URL in the private plugin. Keep the existing skill-only plugin usable until the
remote connection is verified. Public plugin submission is a separate process.

For an anonymous development deployment use only the synthetic sample pilot,
with the provider's cost/usage limits reviewed. A free personal plan must not
be used for commercial workloads. An ASGI entrypoint may call `hosted_app()`
from the reviewed source. Package the actual needed engine modules and SDK,
not local project files, credentials, the user's home or a whole working tree.
Record exact source revision and dependency versions, then test the live MCP
endpoint. Neither source checks nor a successful build prove a native plugin
connection.
