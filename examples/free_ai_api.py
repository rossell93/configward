#!/usr/bin/env python3
"""Opt-in example: one bounded chat request with explicit free-API failover.

This is NOT part of ConfigWard's supervised Runtime or provider Router.
By default it only previews selected, fixed providers; no network calls occur.
A real request requires --execute. Sending the same text to a second vendor
also requires --allow-fallback. Free quotas and vendor policies can change.
Never submit customer information or private configuration without reviewing
the provider's current data and commercial terms.
"""

import argparse
import http.client
import json
import os
import ssl
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass


MAX_PROMPT_BYTES = 4096
MAX_REPLY_BYTES = 65536
MAX_KEY_LENGTH = 4096
MAX_COMPLETION_TOKENS = 256
TIMEOUT_SECONDS = 20


@dataclass(frozen=True)
class Provider:
    name: str
    endpoint: str
    model: str
    key_variable: str


# Explicit HTTPS allowlist, checked against provider docs in December 2026.
# Do not auto-import catalog URLs/models: unreviewed changes are not approvals.
PROVIDERS = (
    Provider("groq", "https://api.groq.com/openai/v1/chat/completions",
             "openai/gpt-oss-120b", "GROQ_API_KEY"),
    Provider("openrouter", "https://openrouter.ai/api/v1/chat/completions",
             "google/gemma-4-31b-it:free", "OPENROUTER_API_KEY"),
)


class ApiDemoError(ValueError):
    """Expected invalid input, vendor failure or missing authorization."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Avoid forwarding prompts or authorization headers to redirect targets."""

    def redirect_request(self, request, fp, code, message, headers, new_url):
        return None


def _safe_urlopen(request, *, timeout):
    return urllib.request.build_opener(_NoRedirect).open(request, timeout=timeout)


def _prompt_bytes(prompt):
    if not isinstance(prompt, str) or not prompt.strip():
        raise ApiDemoError("A nonempty text prompt is required.")
    try:
        size = len(prompt.encode("utf-8"))
    except UnicodeError:
        raise ApiDemoError("The prompt must be valid UTF-8.") from None
    if size > MAX_PROMPT_BYTES:
        raise ApiDemoError("The example prompt exceeds its 4096-byte limit.")
    return size


def _available(environ):
    configured = []
    for provider in PROVIDERS:
        key = environ.get(provider.key_variable)
        if not isinstance(key, str) or not key.strip():
            continue
        # HTTP header values must be nonempty visible ASCII, not whitespace,
        # control characters or unbounded input. Never echo a rejected value.
        if len(key) > MAX_KEY_LENGTH or any(not 33 <= ord(c) <= 126 for c in key):
            raise ApiDemoError("A configured provider key has an invalid format.")
        configured.append((provider, key))
    return configured


def preview(prompt, *, environ=None):
    """Return redacted, read-only preparation metadata; never call an API."""
    size = _prompt_bytes(prompt)
    env = os.environ if environ is None else environ
    available = [p.name for p, _ in _available(env)]
    return {
        "status": "preview",
        "prompt_bytes": size,
        "available_providers": available,
        "default_provider": available[0] if available else None,
        "notice": ("No request made. Execute only after checking vendor terms, "
                   "data-handling rules and account billing. Fallback to another "
                   "vendor is disabled unless separately approved."),
    }


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON field.")
        result[key] = value
    return result


def _reject_json_constant(_):
    raise ValueError("Nonstandard JSON constant.")


def _one_call(provider, prompt, key, *, urlopen):
    body = json.dumps({
        "model": provider.model,
        "messages": [{"role": "user", "content": prompt}],
        "max_completion_tokens": MAX_COMPLETION_TOKENS,
    }, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        provider.endpoint, data=body, method="POST",
        headers={"Authorization": "Bearer " + key,
                 "Content-Type": "application/json",
                 "Accept": "application/json"},
    )
    with urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        raw = response.read(MAX_REPLY_BYTES + 1)
    if len(raw) > MAX_REPLY_BYTES:
        raise ApiDemoError("Provider reply exceeded the example's size limit.")
    try:
        parsed = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_pairs,
                            parse_constant=_reject_json_constant)
        text = parsed["choices"][0]["message"]["content"]
    except (ValueError, UnicodeError, KeyError, IndexError, TypeError, RecursionError):
        raise ApiDemoError("Provider returned an unusable reply.") from None
    if not isinstance(text, str) or not text.strip():
        raise ApiDemoError("Provider returned an empty reply.")
    try:
        # JSON may contain escaped lone surrogates even after decoding UTF-8.
        text.encode("utf-8")
    except UnicodeError:
        raise ApiDemoError("Provider returned an unusable reply.") from None
    return {"status": "ok", "provider": provider.name,
            "model": provider.model, "text": text}


def run(prompt, *, environ=None, consent=False, allow_fallback=False, urlopen=None):
    """Execute only with explicit consent and configured keys.

    Failed authentication, malformed responses and most 4xx errors never cause
    cross-provider disclosure. Only 429, 5xx and network failures are eligible
    for one attempt at the next provider, if explicitly approved.
    """
    _prompt_bytes(prompt)
    if consent is not True:
        raise ApiDemoError("External API calls require explicit --execute approval.")
    if type(allow_fallback) is not bool:
        raise ApiDemoError("Fallback permission must be a boolean.")
    env = os.environ if environ is None else environ
    configured = _available(env)
    if not configured:
        raise ApiDemoError("No supported provider key is set in the environment.")
    chosen = configured if allow_fallback else configured[:1]
    transport = _safe_urlopen if urlopen is None else urlopen
    for provider, key in chosen:
        try:
            return _one_call(provider, prompt, key, urlopen=transport)
        except urllib.error.HTTPError as error:
            if error.code != 429 and not 500 <= error.code < 600:
                raise ApiDemoError("Provider refused the request; no fallback attempted.") from None
        except ssl.SSLError:
            raise ApiDemoError("TLS validation failed; no fallback attempted.") from None
        except urllib.error.URLError as error:
            if isinstance(error.reason, ssl.SSLError):
                raise ApiDemoError("TLS validation failed; no fallback attempted.") from None
            if (isinstance(error.reason, (PermissionError, ValueError))
                    or (isinstance(error.reason, http.client.HTTPException)
                        and not isinstance(error.reason, (http.client.IncompleteRead, ConnectionError)))):
                raise ApiDemoError("Transport could not be opened safely; no fallback attempted.") from None
            pass
        except (TimeoutError, ConnectionError, http.client.IncompleteRead):
            pass
        except ApiDemoError:
            raise
        except (http.client.HTTPException, OSError, ValueError):
            raise ApiDemoError("Transport could not complete safely; no fallback attempted.") from None
    raise ApiDemoError("No approved provider could complete the request.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prompt", help="Short, non-private text; never put API keys here")
    parser.add_argument("--execute", action="store_true",
                        help="Authorize external API transmission (may incur charges)")
    parser.add_argument("--allow-fallback", action="store_true",
                        help="Also authorize sending the prompt to another vendor after 429/5xx/network errors")
    args = parser.parse_args(argv)
    try:
        result = (run(args.prompt, consent=True, allow_fallback=args.allow_fallback)
                  if args.execute else preview(args.prompt))
    except ApiDemoError as error:
        print("Free API example: " + str(error), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
