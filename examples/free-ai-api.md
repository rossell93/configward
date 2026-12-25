# Optional free AI API demo (not installed or active)

This example is a **separate, opt-in proof of concept**, not a change to
ConfigWard's Core scanner, Router, supervised Runtime, MCP server, packaged
Skill or CLI. It does not configure ChatGPT or connect to a user's hosting.

## What it uses

Reviewed public example routes (snapshot: 2026-12-11):

| Priority | Provider | Model ID | Environment key |
| --- | --- | --- | --- |
| 1 | [Groq](https://console.groq.com/docs/rate-limits) | `openai/gpt-oss-120b` | `GROQ_API_KEY` |
| 2 | [OpenRouter](https://openrouter.ai/collections/free-models) | `google/gemma-4-31b-it:free` | `OPENROUTER_API_KEY` |

The repository [awesome-free-ai-apis](https://github.com/RitOnchain/awesome-free-ai-apis)
is a discovery/reference source; **no executable source is copied from it**.
Groq's rate-limit guide lists 1,000 requests/day for GPT-OSS 120B as a
reference, and OpenRouter's free variants have a 50-request/day cap for
unfunded accounts. Real account quotas, available models, data retention,
commercial terms and billing can change. Inspect both providers' official
terms *before* enabling a live call.

## Safe local workflow

Requires Python 3.11+ and **no third-party dependencies**.

```sh
# Default: preview only, no network and no API keys needed.
python examples/free_ai_api.py "Reply with a short greeting"

# Set the environment variables securely, outside the repository.
# Never add values to this file, commits, tickets, terminal screenshots,
# support messages, prompts, or ChatGPT conversations.
# GROQ_API_KEY and OPENROUTER_API_KEY must be configured locally.

# This explicitly transmits the text to Groq (or OpenRouter if Groq
# has no configured key). Account usage may incur charges.
python examples/free_ai_api.py "A harmless synthetic test" --execute

# Separate permission to send the same text to the second provider
# after HTTP 429, 5xx, or a network failure:
python examples/free_ai_api.py "A harmless synthetic test" --execute --allow-fallback
```

With a key for only one provider, no cross-provider fallback can happen.
The script makes at most **one call per configured provider**, uses a
20-second request timeout, a 4,096-byte prompt bound, a 256-token generation
limit and a 64 KiB response bound. No telemetry or persisted requests are
added. HTTP redirects are not followed. It never automatically retries
with another vendor after a malformed key, an HTTP redirect, TLS validation
failure, other 4xx responses or a malformed reply. Keys are checked for a
bounded visible-ASCII HTTP-header format without echoing their values; duplicate
JSON fields, nonstandard constants, invalid UTF-8 and excessive nesting are
rejected. Only explicitly approved fallback can follow ordinary connection
interruptions (including an incomplete read). Other transport/protocol failures
are redacted and stop without fallback. The default preview contains **only
metadata**, not the prompt or keys.

**Important:** command-line prompt arguments may appear in shell history or
local process listings. Use *only synthetic/public text* in this demo.
Using real customer or private business data would require a separately
reviewed input channel, vendor privacy terms, GDPR assessment, consent and
account configuration. Free API access does **not** make a service private.

## Verify with synthetic tests

```sh
python -B -m unittest -v tests.test_free_ai_api_example
```

Tests inject fake transports and do not call providers. The suite also checks
redirect refusal and route limits, the exact response-byte boundary, TLS and
protocol failure handling, malformed key headers and ambiguous reply JSON.
Live requests, vendor terms and real quotas have **not** been validated by these
tests.

## Why this is not wired into the main Runtime

The existing ConfigWard Router supports specifically the `codex` and
`claude` advisory CLI profiles. Its explicit approval and no-fallback
boundaries must be preserved. Silently mapping REST APIs onto those profiles,
or replacing the Runtime's approved subprocess contract, would misrepresent
what was tested. The isolated demo lets us validate request/response behavior
and safe fallback before designing a separately reviewed integration.
