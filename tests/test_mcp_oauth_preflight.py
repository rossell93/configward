"""Offline discovery metadata checks, using synthetic public OAuth fixtures."""
import io
import json
import unittest
from contextlib import redirect_stdout, redirect_stderr
from unittest.mock import patch

from scripts import mcp_secure_auth as auth
from scripts import mcp_oauth_preflight as preflight


class MetadataTests(unittest.TestCase):
    def setUp(self):
        self.issuer = "https://identity.example.invalid/"
        self.resource = "https://review.example.invalid/mcp"
        self.authorization = {
            "issuer": self.issuer,
            "authorization_endpoint": self.issuer + "authorize",
            "token_endpoint": self.issuer + "oauth/token",
            "jwks_uri": self.issuer + ".well-known/jwks.json",
            "response_types_supported": ["code"],
            "grant_types_supported": ["authorization_code", "refresh_token"],
            "code_challenge_methods_supported": ["S256"],
            "token_endpoint_auth_methods_supported": ["none", "client_secret_basic"],
            "authorization_response_iss_parameter_supported": True,
            "scopes_supported": [auth.REQUIRED_SCOPE],
        }
        self.protected = {"resource": self.resource, "authorization_servers": [self.issuer],
                          "scopes_supported": [auth.REQUIRED_SCOPE], "bearer_methods_supported": ["header"]}

    def check(self):
        return preflight.check_metadata(self.issuer, self.resource, self.authorization, self.protected)

    def test_predefined_public_client_metadata(self):
        report = self.check()
        self.assertTrue(report["metadata_passed"])
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["warnings"], [])
        self.assertEqual(report["callback_mode"], "stable-issuer-identification")
        self.assertFalse(report["ready_for_private_data"])

    def test_exact_issuer_resource_and_single_authorization_server(self):
        self.authorization["issuer"] = self.issuer.rstrip("/")
        self.protected["resource"] += "/"
        self.protected["authorization_servers"] += ["https://other.invalid/"]
        self.assertEqual(set(self.check()["errors"]), {"ISSUER_MISMATCH", "RESOURCE_MISMATCH", "AUTHORIZATION_SERVERS_MISMATCH"})

    def test_missing_pkce_code_flow_or_public_client_method(self):
        self.authorization["code_challenge_methods_supported"] = ["plain"]
        self.authorization["response_types_supported"] = ["token"]
        self.authorization["grant_types_supported"] = ["client_credentials"]
        self.authorization["token_endpoint_auth_methods_supported"] = ["client_secret_basic"]
        self.assertEqual(set(self.check()["errors"]), {"PKCE_S256_REQUIRED", "CODE_RESPONSE_REQUIRED", "AUTHORIZATION_CODE_REQUIRED", "PUBLIC_CLIENT_METHOD_REQUIRED"})

    def test_metadata_does_not_accept_unsafe_endpoint_values(self):
        self.authorization["authorization_endpoint"] = "http://identity.example.invalid/authorize"
        self.authorization["token_endpoint"] = "https://user:secret@identity.example.invalid/token"
        self.authorization["jwks_uri"] = "https://identity.example.invalid/jwks?private=value"
        report = self.check()
        self.assertEqual(set(report["errors"]), {"AUTHORIZATION_ENDPOINT_INVALID", "TOKEN_ENDPOINT_INVALID", "JWKS_URI_INVALID"})
        self.assertNotIn("secret", json.dumps(report))
        self.assertNotIn("example.invalid", json.dumps(report))

    def test_scope_and_bearer_method(self):
        self.protected["scopes_supported"] = ["configward:write"]
        self.protected["bearer_methods_supported"] = ["query"]
        self.assertEqual(set(self.check()["errors"]), {"RESOURCE_REVIEW_SCOPE_REQUIRED", "BEARER_HEADER_REQUIRED"})

    def test_optional_provider_metadata_is_not_proof_of_login(self):
        for field in ("grant_types_supported", "authorization_response_iss_parameter_supported", "scopes_supported"):
            self.authorization.pop(field)
        self.protected.pop("bearer_methods_supported")
        report = self.check()
        self.assertTrue(report["metadata_passed"])
        self.assertIn("PROVIDER_REVIEW_SCOPE_UNCONFIRMED", report["warnings"])
        self.assertEqual(report["callback_mode"], "connection-specific")
        self.assertFalse(report["ready_for_private_data"])

    def test_malformed_metadata_and_invalid_expected_identity(self):
        self.authorization["authorization_response_iss_parameter_supported"] = "true"
        self.authorization["code_challenge_methods_supported"] = "S256"
        self.assertEqual(set(self.check()["errors"]), {"ISSUER_IDENTIFICATION_INVALID", "PKCE_S256_REQUIRED"})
        for arguments in (("http://identity.invalid", self.resource, {}, {}),
                          (self.issuer, self.resource + "?secret=value", {}, {}),
                          (self.issuer, self.resource, [], {})):
            with self.subTest(arguments=arguments), self.assertRaises(ValueError):
                preflight.check_metadata(*arguments)

    def test_no_external_effects(self):
        deny = AssertionError("Unexpected external effect")
        with patch("socket.getaddrinfo", side_effect=deny), patch("socket.socket.connect", side_effect=deny), \
             patch("builtins.open", side_effect=deny), patch("subprocess.Popen", side_effect=deny):
            self.assertTrue(self.check()["metadata_passed"])

    def test_bounded_cli_and_duplicate_keys(self):
        document = {"issuer": self.issuer, "resource": self.resource,
                    "authorization_metadata": self.authorization, "resource_metadata": self.protected}
        class Input:
            def __init__(self, value):
                self.buffer = io.BytesIO(value)
        for data, expected in ((json.dumps(document).encode(), 0), (b'{"issuer":1,"issuer":2}', 2),
                               (b"\xff", 2), (b" " * (preflight.MAX_METADATA_BYTES + 1), 2)):
            with self.subTest(expected=expected), patch("sys.stdin", Input(data)):
                out, err = io.StringIO(), io.StringIO()
                with redirect_stdout(out), redirect_stderr(err):
                    status = preflight.main([])
                self.assertEqual(status, expected)
                if expected == 0:
                    self.assertTrue(json.loads(out.getvalue())["metadata_passed"])
                    self.assertEqual(err.getvalue(), "")
                else:
                    self.assertEqual(out.getvalue(), "")
                    self.assertIn("Invalid or oversized metadata input.", err.getvalue())

    def test_cli_nonpassing_report_exits_one(self):
        document = {"issuer": self.issuer, "resource": self.resource,
                    "authorization_metadata": {}, "resource_metadata": {}}
        class Input:
            buffer = io.BytesIO(json.dumps(document).encode())
        out = io.StringIO()
        with patch("sys.stdin", Input()), redirect_stdout(out):
            self.assertEqual(preflight.main([]), 1)
        self.assertFalse(json.loads(out.getvalue())["metadata_passed"])


if __name__ == "__main__":
    unittest.main()
