"""Separate OAuth pilot with only fixed synthetic samples and approved caller IDs."""

import json
import os
from typing import Any, Literal
from urllib.parse import urlsplit

import configward as core
import configward_mcp as local
from scripts import mcp_http_demo as demo
from scripts.mcp_oauth_preflight import _invalid_constant, _unique_pairs
from scripts.mcp_secure_auth import REQUIRED_SCOPE, TokenPolicy, _identifier
from scripts.mcp_secure_http import PolicyTokenVerifier
from scripts.mcp_secure_jwks import policy_from_jwks


CONFIG_ENV = "CONFIGWARD_OAUTH_PILOT_CONFIG"
MAX_CONFIG_BYTES = 98_304
MAX_REQUEST_BYTES = 16_384
TOOL_NAME = "configward_review_sample"
Operation = Literal["scan", "doctor", "risk", "context"]
NOTICE = ("Authenticated synthetic-only pilot. Select repository-authored examples only. "
          "Never send real configurations, credentials or other private content.")
_FIELDS = {"issuer", "resource", "key_id", "thumbprint", "jwks", "allowed_subjects", "allowed_clients"}
_ERROR = "Missing or invalid approved OAuth pilot configuration."


def _allowlist(values):
    if (not isinstance(values, list) or not 1 <= len(values) <= 100 or
            not all(_identifier(value) for value in values) or len(set(values)) != len(values)):
        raise ValueError(_ERROR)
    return frozenset(values)


def load_policy(data):
    """Use explicit operator-approved JSON; never discover identity from a request."""
    try:
        if not isinstance(data, bytes) or not 1 <= len(data) <= MAX_CONFIG_BYTES:
            raise ValueError(_ERROR)
        config = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_pairs,
                            parse_constant=_invalid_constant)
        if not isinstance(config, dict) or set(config) != _FIELDS:
            raise ValueError(_ERROR)
        snapshot = json.dumps(config["jwks"], ensure_ascii=True, separators=(",", ":"),
                              allow_nan=False).encode("ascii")
        return policy_from_jwks(snapshot, issuer=config["issuer"], resource=config["resource"],
                                key_id=config["key_id"], thumbprint=config["thumbprint"],
                                allowed_subjects=_allowlist(config["allowed_subjects"]),
                                allowed_clients=_allowlist(config["allowed_clients"]))
    except (ValueError, TypeError, RecursionError, OverflowError):
        raise ValueError(_ERROR) from None


def review_sample_with_token(policy, token, sample, operation):
    """Recheck authorization before evaluating a fixed repository fixture."""
    if not isinstance(policy, TokenPolicy) or policy.verify(token) is None:
        raise local.ScopeError("Authentication required.")
    if (not isinstance(sample, str) or sample not in demo.SAMPLES or
            not isinstance(operation, str) or operation not in ("scan", "doctor", "risk", "context") or
            (operation == "context" and sample != "repeated-instructions") or
            (operation == "risk" and sample == "repeated-instructions")):
        raise local.ScopeError("Select a supported synthetic example and operation.")
    return {**demo.inspect_sample(sample, operation), "input_scope": "authenticated-synthetic-only",
            "pilot_notice": NOTICE}


def create_app(policy):
    """Only the synthetic tool is registered; no anonymous fallback."""
    if not isinstance(policy, TokenPolicy):
        raise TypeError(_ERROR)
    from mcp.server import MCPServer
    from mcp.server.auth.settings import AuthSettings
    from mcp.server.auth.middleware.auth_context import get_access_token
    from mcp.server.mcpserver.exceptions import ToolError
    from mcp.server.transport_security import TransportSecuritySettings
    from mcp.types import ToolAnnotations

    settings = AuthSettings(issuer_url=policy.issuer, resource_server_url=policy.resource,
                            required_scopes=[REQUIRED_SCOPE], validate_token_resource=True)
    if str(settings.issuer_url) != policy.issuer or str(settings.resource_server_url) != policy.resource:
        raise ValueError("Use exact canonical issuer and resource URLs.")
    server = MCPServer("ConfigWard OAuth Synthetic Pilot", version=core.__version__,
                       instructions=NOTICE, token_verifier=PolicyTokenVerifier(policy),
                       auth=settings, log_level="WARNING")

    @server.tool(name=TOOL_NAME,
                 annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False),
                 meta={"securitySchemes": [{"type": "oauth2", "scopes": [REQUIRED_SCOPE]}]})
    def review_sample(sample: demo.SampleName, operation: Operation) -> dict[str, Any]:
        """Run an authenticated review of a predefined synthetic example only."""
        access = get_access_token()
        try:
            return review_sample_with_token(policy, access.token if access is not None else None,
                                            sample, operation)
        except (ValueError, RecursionError):
            raise ToolError("Synthetic review refused the request.") from None

    security = TransportSecuritySettings(enable_dns_rebinding_protection=True,
                                         allowed_hosts=[urlsplit(policy.resource).netloc],
                                         allowed_origins=[])
    return server.streamable_http_app(streamable_http_path="/mcp", stateless_http=True,
                                     json_response=True, max_request_body_size=MAX_REQUEST_BYTES,
                                     transport_security=security)


def hosted_app():
    """Opt-in factory; missing configuration fails closed, not to the public pilot."""
    try:
        data = os.environ.get(CONFIG_ENV, "").encode("utf-8")
    except UnicodeError:
        raise ValueError(_ERROR) from None
    return create_app(load_policy(data))
