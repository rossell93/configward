"""Signed-token and real SDK transport contracts for the isolated preview."""
import importlib.util
import json
import time
import unittest
from unittest.mock import patch

from scripts import mcp_secure_auth as auth
from scripts import mcp_secure_http as secure
from scripts import mcp_content_review as review
import configward_mcp as local


CRYPTO = bool(importlib.util.find_spec("jwt") and importlib.util.find_spec("cryptography"))
SDK = bool(importlib.util.find_spec("mcp"))


class SignedTokens:
    @classmethod
    def setUpClass(cls):
        import jwt
        from cryptography.hazmat.primitives.asymmetric import rsa
        cls.jwt = jwt
        cls.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def setUp(self):
        self.issuer = "https://identity.example.invalid/"
        self.resource = "https://review.example.invalid/mcp"
        self.policy = auth.TokenPolicy(self.issuer, self.resource, "key-1", self.key.public_key(),
                                       frozenset({"owner"}), frozenset({"client"}))

    def sign(self, **changes):
        now = int(time.time())
        claims = {"iss": self.issuer, "aud": self.resource, "sub": "owner", "client_id": "client",
                  "scope": auth.REQUIRED_SCOPE, "iat": now - 1, "exp": now + 300, "jti": "synthetic-id"}
        claims.update(changes)
        return self.jwt.encode(claims, self.key, algorithm="RS256", headers={"typ": "at+jwt", "kid": "key-1"})


@unittest.skipUnless(CRYPTO, "Optional crypto dependencies not installed")
class BoundaryTests(SignedTokens, unittest.TestCase):
    def test_denial_precedes_content_review(self):
        with patch.object(review, "inspect_content", side_effect=AssertionError("Unexpected review")):
            for token in (None, "invalid", self.sign(aud="https://other.invalid/mcp"),
                          self.sign(scope="configward:write"), self.sign(sub="stranger"),
                          self.sign(exp=int(time.time()) - 1)):
                with self.assertRaisesRegex(local.ScopeError, "Authentication required"):
                    secure.review_with_token(self.policy, token, "mcp-json", "{}", "scan")

    def test_signed_review_does_not_echo_input_or_identity(self):
        token = self.sign()
        content = '{"mcpServers":{"synthetic-name":{"command":"synthetic-value",},},}'
        result = secure.review_with_token(self.policy, token, "mcp-json", content, "doctor")
        self.assertEqual(result["input_scope"], "authenticated-content-preview")
        self.assertEqual(len(result["repair_preview"]["edits"]), 3)
        for value in (token, "synthetic-name", "synthetic-value", self.issuer, self.resource, "synthetic-id"):
            self.assertNotIn(value, json.dumps(result))

    def test_input_limit_survives_authorization(self):
        with self.assertRaises(local.ScopeError):
            secure.review_with_token(self.policy, self.sign(), "instructions", "x" * (review.MAX_CONTENT_BYTES + 1), "context")

    def test_app_and_review_require_explicit_policy(self):
        with self.assertRaises(TypeError):
            secure.create_app(None)
        with self.assertRaises(TypeError):
            secure.review_with_token(None, self.sign(), "mcp-json", "{}", "scan")


@unittest.skipUnless(CRYPTO and SDK, "Optional crypto or MCP SDK not installed")
class HttpTests(SignedTokens, unittest.TestCase):
    def test_http_discovery_auth_and_review(self):
        from starlette.testclient import TestClient

        token = self.sign()
        app = secure.create_app(self.policy)
        headers = {"Accept": "application/json, text/event-stream", "Authorization": "Bearer " + token}
        with TestClient(app, base_url="https://review.example.invalid") as client:
            def rpc(method, params=None, *, auth_headers=None):
                body = {"jsonrpc": "2.0", "id": 1, "method": method}
                if params is not None:
                    body["params"] = params
                return client.post("/mcp", json=body, headers=headers if auth_headers is None else auth_headers)

            metadata = client.get("/.well-known/oauth-protected-resource/mcp")
            self.assertEqual(metadata.status_code, 200)
            self.assertEqual(metadata.json()["resource"], self.resource)
            self.assertEqual(metadata.json()["authorization_servers"], [self.issuer])
            self.assertEqual(metadata.json()["scopes_supported"], [auth.REQUIRED_SCOPE])
            with patch.object(review, "inspect_content", side_effect=AssertionError("Unexpected review")):
                denied = client.post("/mcp", content=b"not-json", headers={"Content-Type": "application/json"})
                self.assertEqual(denied.status_code, 401)
                self.assertIn("resource_metadata=", denied.headers["WWW-Authenticate"])
                for invalid in ("invalid", self.sign(scope="other"), self.sign(aud="https://other.invalid/mcp"), self.sign(sub="stranger")):
                    denied = rpc("tools/call", {"name": secure.TOOL_NAME, "arguments": {}},
                                 auth_headers={**headers, "Authorization": "Bearer " + invalid})
                    self.assertEqual(denied.status_code, 401)

            init = rpc("initialize", {"protocolVersion": "2025-11-25", "capabilities": {},
                                      "clientInfo": {"name": "secure-preview-test", "version": "1"}})
            self.assertEqual(init.status_code, 200, init.text)
            self.assertNotIn("Mcp-Session-Id", init.headers)
            headers["MCP-Protocol-Version"] = init.json()["result"]["protocolVersion"]
            notification = client.post("/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"}, headers=headers)
            self.assertEqual(notification.status_code, 202)
            tools = rpc("tools/list").json()["result"]["tools"]
            self.assertEqual([tool["name"] for tool in tools], [secure.TOOL_NAME])
            self.assertTrue(tools[0]["annotations"]["readOnlyHint"])
            self.assertFalse(tools[0]["annotations"]["openWorldHint"])
            self.assertEqual(tools[0]["_meta"]["securitySchemes"], [{"type": "oauth2", "scopes": [auth.REQUIRED_SCOPE]}])
            args = {"kind": "mcp-json", "content": '{"mcpServers":{"demo":{"command":"demo",},},}', "operation": "doctor"}
            params = {"name": secure.TOOL_NAME, "arguments": args}
            called = rpc("tools/call", params).json()["result"]
            self.assertFalse(called.get("isError", False), called)
            self.assertEqual(len(called["structuredContent"]["repair_preview"]["edits"]), 3)
            with patch.object(review, "inspect_content", side_effect=AssertionError("Unexpected review")):
                self.assertEqual(rpc("tools/call", params, auth_headers={"Accept": headers["Accept"]}).status_code, 401)
                self.assertEqual(rpc("tools/call", params, auth_headers={**headers, "Host": "evil.invalid"}).status_code, 421)
                self.assertEqual(rpc("tools/call", params, auth_headers={**headers, "Origin": "https://evil.invalid"}).status_code, 403)
                oversized = rpc("tools/call", {"name": secure.TOOL_NAME, "arguments": {**args, "content": "x" * secure.MAX_REQUEST_BYTES}})
                self.assertGreaterEqual(oversized.status_code, 400)
            too_large = rpc("tools/call", {"name": secure.TOOL_NAME, "arguments": {**args, "content": "x" * (review.MAX_CONTENT_BYTES + 1)}}).json()["result"]
            self.assertTrue(too_large.get("isError"))
