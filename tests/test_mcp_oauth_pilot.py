"""Authenticated synthetic-pilot contracts, with generated signing keys."""
import importlib.util
import json
import time
import unittest
from unittest.mock import patch

from scripts import mcp_oauth_pilot as pilot
from scripts import mcp_secure_auth as auth
from scripts import mcp_http_demo as demo
from tests.test_mcp_secure_jwks import key_document, fingerprint
import configward_mcp as local


CRYPTO = bool(importlib.util.find_spec("jwt") and importlib.util.find_spec("cryptography"))
SDK = bool(importlib.util.find_spec("mcp"))


@unittest.skipUnless(CRYPTO, "Optional crypto dependencies not installed")
class PilotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import jwt
        from cryptography.hazmat.primitives.asymmetric import rsa
        cls.jwt = jwt
        cls.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def setUp(self):
        key = key_document(self.key, "approved")
        self.configuration = {
            "issuer": "https://identity.example.invalid/",
            "resource": "https://review.example.invalid/mcp",
            "key_id": "approved", "thumbprint": fingerprint(key),
            "jwks": {"keys": [key]}, "allowed_subjects": ["owner"],
            "allowed_clients": ["client"],
        }

    def config_bytes(self, **changes):
        return json.dumps({**self.configuration, **changes}).encode("utf-8")

    def token(self, **changes):
        now = int(time.time())
        claims = {"iss": self.configuration["issuer"], "aud": self.configuration["resource"],
                  "sub": "owner", "client_id": "client", "scope": auth.REQUIRED_SCOPE,
                  "iat": now - 1, "exp": now + 300, "jti": "synthetic-id"}
        claims.update(changes)
        return self.jwt.encode(claims, self.key, algorithm="RS256",
                               headers={"typ": "at+jwt", "kid": "approved"})

    def test_operator_configuration_loads_pinned_policy(self):
        policy = pilot.load_policy(self.config_bytes())
        self.assertIsInstance(policy, auth.TokenPolicy)
        self.assertEqual(policy.verify(self.token()).subject, "owner")

    def test_configuration_rejects_bad_keys_or_caller_lists(self):
        for changes in ({"thumbprint": "A" * 43}, {"allowed_subjects": []},
                        {"allowed_subjects": "owner"}, {"allowed_subjects": ["owner", "owner"]},
                        {"allowed_clients": [None]}, {"allowed_clients": ["x"] * 101},
                        {"issuer": "http://identity.invalid"}, {"extra": True},
                        {"jwks": {"keys": []}}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                pilot.load_policy(self.config_bytes(**changes))

    def test_configuration_limits_and_strict_json(self):
        for data in (b"", b"\xff", b"{}", b'{"issuer":1,"issuer":2}',
                     b'{"issuer":NaN}', b" " * (pilot.MAX_CONFIG_BYTES + 1), "not-bytes"):
            with self.subTest(kind=type(data).__name__), self.assertRaises(ValueError):
                pilot.load_policy(data)

    def test_hosting_requires_explicit_configuration(self):
        with patch.dict("os.environ", {}, clear=True), self.assertRaises(ValueError):
            pilot.hosted_app()
        with patch.dict("os.environ", {pilot.CONFIG_ENV: self.config_bytes().decode()}, clear=True), \
             patch.object(pilot, "create_app", side_effect=lambda policy: policy):
            policy = pilot.hosted_app()
            self.assertIsNotNone(policy.verify(self.token()))

    def test_authorized_review_uses_only_fixed_samples(self):
        policy = pilot.load_policy(self.config_bytes())
        result = pilot.review_sample_with_token(policy, self.token(), "broken-json", "doctor")
        self.assertEqual(result["input_scope"], "authenticated-synthetic-only")
        self.assertEqual(result["sample"], "broken-json")
        self.assertEqual(len(result["repair_preview"]["edits"]), 3)
        self.assertEqual(pilot.review_sample_with_token(policy, self.token(), "repeated-instructions", "context")["duplicate_groups"], 1)

    def test_denial_precedes_review_and_arbitrary_inputs_are_refused(self):
        policy = pilot.load_policy(self.config_bytes())
        with patch.object(demo, "inspect_sample", side_effect=AssertionError("Unexpected review")):
            for token in (None, "invalid", self.token(sub="other"), self.token(scope="other")):
                with self.assertRaises(local.ScopeError):
                    pilot.review_sample_with_token(policy, token, "clean-json", "scan")
            for sample, op in (("/etc/passwd", "scan"), ('{"custom":true}', "doctor"),
                               ([], "scan"), ("clean-json", "execute"),
                               ("clean-json", "context"), ("repeated-instructions", "risk")):
                with self.assertRaises(local.ScopeError):
                    pilot.review_sample_with_token(policy, self.token(), sample, op)

    @unittest.skipUnless(SDK, "Optional MCP SDK not installed")
    def test_real_sdk_exposes_only_authenticated_sample_tool(self):
        from starlette.testclient import TestClient

        policy = pilot.load_policy(self.config_bytes())
        headers = {"Accept": "application/json, text/event-stream", "Authorization": "Bearer " + self.token()}
        with TestClient(pilot.create_app(policy), base_url="https://review.example.invalid") as client:
            def rpc(method, params=None, *, extra=None):
                body = {"jsonrpc": "2.0", "id": 1, "method": method}
                if params is not None:
                    body["params"] = params
                return client.post("/mcp", json=body, headers={**headers, **(extra or {})})

            meta = client.get("/.well-known/oauth-protected-resource/mcp")
            self.assertEqual(meta.status_code, 200)
            self.assertEqual(meta.json()["resource"], self.configuration["resource"])
            denied = client.post("/mcp", content=b"not-json", headers={"Content-Type": "application/json"})
            self.assertEqual(denied.status_code, 401)
            self.assertIn("resource_metadata=", denied.headers["WWW-Authenticate"])
            init = rpc("initialize", {"protocolVersion": "2025-11-25", "capabilities": {},
                                      "clientInfo": {"name": "synthetic-pilot-test", "version": "1"}})
            self.assertEqual(init.status_code, 200, init.text)
            headers["MCP-Protocol-Version"] = init.json()["result"]["protocolVersion"]
            notification = client.post("/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"}, headers=headers)
            self.assertEqual(notification.status_code, 202)
            listed = rpc("tools/list").json()["result"]["tools"]
            self.assertEqual([tool["name"] for tool in listed], [pilot.TOOL_NAME])
            self.assertEqual(set(listed[0]["inputSchema"]["properties"]), {"sample", "operation"})
            self.assertTrue(listed[0]["annotations"]["readOnlyHint"])
            self.assertEqual(listed[0]["_meta"]["securitySchemes"], [{"type": "oauth2", "scopes": [auth.REQUIRED_SCOPE]}])
            params = {"name": pilot.TOOL_NAME, "arguments": {"sample": "broken-json", "operation": "doctor"}}
            result = rpc("tools/call", params).json()["result"]
            self.assertFalse(result.get("isError", False), result)
            self.assertEqual(result["structuredContent"]["input_scope"], "authenticated-synthetic-only")
            self.assertEqual(len(result["structuredContent"]["repair_preview"]["edits"]), 3)
            self.assertEqual(rpc("tools/call", params, extra={"Authorization": "Bearer invalid"}).status_code, 401)
            self.assertEqual(rpc("tools/call", params, extra={"Host": "evil.invalid"}).status_code, 421)
            self.assertEqual(rpc("tools/call", params, extra={"Origin": "https://evil.invalid"}).status_code, 403)
            invalid = rpc("tools/call", {"name": pilot.TOOL_NAME, "arguments": {"sample": "private-text", "operation": "doctor"}}).json()
            self.assertTrue("error" in invalid or invalid.get("result", {}).get("isError"))
            oversized = rpc("tools/call", {"name": pilot.TOOL_NAME, "arguments": {"sample": "x" * pilot.MAX_REQUEST_BYTES, "operation": "scan"}})
            self.assertGreaterEqual(oversized.status_code, 400)
