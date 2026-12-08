"""Isolated authenticated MCP HTTP development preview; not a hosted service."""

from typing import Any
from urllib.parse import urlsplit

import configward as core
import configward_mcp as local
from scripts import mcp_content_review as review
from scripts.mcp_secure_auth import REQUIRED_SCOPE, TokenPolicy


MAX_REQUEST_BYTES = 131_072
TOOL_NAME = "configward_review_content"
NOTICE = ("Authenticated transport development preview. Use synthetic input only. "
          "Reports exclude source text and identity values, but can reveal metadata. "
          "No files are changed and no commands or remote servers are contacted.")


def _require_policy(policy):
    if not isinstance(policy, TokenPolicy):
        raise TypeError("An explicit secure review token policy is required.")


def review_with_token(policy, token, kind, content, operation):
    """Check authorization again at the tool boundary, before reviewing content."""
    _require_policy(policy)
    if policy.verify(token) is None:
        raise local.ScopeError("Authentication required.")
    report = review.inspect_content(kind, content, operation)
    return {**report, "input_scope": "authenticated-content-preview", "notice": NOTICE}


class PolicyTokenVerifier:
    """Adapt the offline signed-token policy to the official SDK protocol."""

    def __init__(self, policy):
        _require_policy(policy)
        self._policy = policy

    async def verify_token(self, token: str):
        principal = self._policy.verify(token)
        if principal is None:
            return None
        from mcp.server.auth.provider import AccessToken

        return AccessToken(token=token, client_id=principal.client_id,
                           subject=principal.subject, scopes=[REQUIRED_SCOPE],
                           resource=self._policy.resource, expires_at=principal.expires_at,
                           claims={"iss": self._policy.issuer})


def create_app(policy):
    """Build only a separate stateless ASGI app with a required reviewed policy."""
    _require_policy(policy)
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
    server = MCPServer("ConfigWard Secure Engine Preview", version=core.__version__,
                       instructions=NOTICE, token_verifier=PolicyTokenVerifier(policy),
                       auth=settings, log_level="WARNING")

    @server.tool(name=TOOL_NAME,
                 annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False),
                 meta={"securitySchemes": [{"type": "oauth2", "scopes": [REQUIRED_SCOPE]}]})
    def review_content(kind: str, content: str, operation: str) -> dict[str, Any]:
        """Review a selected synthetic text fixture using the authenticated preview."""
        access = get_access_token()
        try:
            return review_with_token(policy, access.token if access is not None else None,
                                     kind, content, operation)
        except (ValueError, RecursionError):
            raise ToolError("Secure review refused the request.") from None

    security = TransportSecuritySettings(enable_dns_rebinding_protection=True,
                                         allowed_hosts=[urlsplit(policy.resource).netloc],
                                         allowed_origins=[])
    return server.streamable_http_app(streamable_http_path="/mcp", stateless_http=True,
                                     json_response=True, max_request_body_size=MAX_REQUEST_BYTES,
                                     transport_security=security)
